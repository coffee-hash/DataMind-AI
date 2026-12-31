"""Fold-local training. Only the validation winner sees the final partition."""

import time

import joblib
import numpy as np
import pandas as pd
from sklearn import cluster, dummy, ensemble, metrics, neighbors, svm, tree
from sklearn import linear_model as linear
from sklearn import model_selection as ms
from sklearn.mixture import GaussianMixture
from sklearn.naive_bayes import GaussianNB
from sklearn.pipeline import Pipeline
from sklearn.preprocessing import LabelEncoder
from sklearn.utils.validation import has_fit_parameter
from xgboost import XGBClassifier, XGBRegressor

from app.engines.preprocessing.pipeline import fit_fold, recommend
from app.engines.preprocessing.schema import Config, Step
from app.engines.tabular.sources import Invalid

from .spec import ALGORITHMS, CLASSIFIERS, REGRESSORS


def estimator(name, p):
    seed = p.seed
    if p.task == "clustering":
        k = p.clusters
        return dict(
            zip(
                ALGORITHMS[p.task],
                [
                    cluster.KMeans(k, random_state=seed, n_init=5),
                    cluster.DBSCAN(),
                    cluster.AgglomerativeClustering(k),
                    GaussianMixture(k, random_state=seed),
                ],
                strict=True,
            )
        )[name]
    xgb = {"n_estimators": 60, "max_depth": 4, "n_jobs": 1, "random_state": seed}
    if p.task == "regression":
        if name == "Mean baseline":
            return dummy.DummyRegressor()
        return dict(
            zip(
                REGRESSORS,
                [
                    linear.LinearRegression(),
                    linear.Ridge(),
                    linear.Lasso(),
                    tree.DecisionTreeRegressor(random_state=seed),
                    ensemble.RandomForestRegressor(n_estimators=60, random_state=seed),
                    XGBRegressor(**xgb),
                    neighbors.KNeighborsRegressor(),
                    svm.SVR(),
                    ensemble.GradientBoostingRegressor(random_state=seed),
                ],
                strict=True,
            )
        )[name]
    if name == "Majority baseline":
        return dummy.DummyClassifier(strategy="most_frequent")
    return dict(
        zip(
            CLASSIFIERS,
            [
                linear.LogisticRegression(max_iter=1000),
                tree.DecisionTreeClassifier(random_state=seed),
                ensemble.RandomForestClassifier(n_estimators=60, random_state=seed),
                XGBClassifier(**xgb),
                neighbors.KNeighborsClassifier(),
                svm.SVC(),
                GaussianNB(),
                ensemble.GradientBoostingClassifier(random_state=seed),
            ],
            strict=True,
        )
    )[name]


def partitions(df, p, recipe):
    if len(df) < 12:
        raise Invalid("Use at least 12 rows.")
    if p.target and df[p.target].isna().any():
        raise Invalid("Target values must be complete.")
    idx = np.arange(len(df))
    cutoff = int(len(df) * (100 - p.test_percent) / 100)
    if p.task == "forecast":
        dates = df[p.time]
        if not pd.api.types.is_numeric_dtype(dates):
            dates = pd.to_datetime(dates, utc=True, format="mixed", errors="coerce")
        if dates.isna().any() or not dates.is_unique:
            raise Invalid("Choose unique, complete timestamps.")
        ordered = np.argsort(dates.to_numpy(), kind="stable")
        dev, test = ordered[:cutoff], ordered[cutoff:]
        splits = ms.TimeSeriesSplit(p.folds).split(dev)
    else:
        classification = p.task in ("binary", "multiclass")
        y = df[p.target] if classification else None
        if classification and (
            y.nunique() != 2 if p.task == "binary" else not 3 <= y.nunique() <= 100
        ):
            raise Invalid("The target class count does not match the task.")
        group = recipe.get("group")
        groups = (
            df[group]
            if group
            else pd.util.hash_pandas_object(df[p.features], index=False)
        )
        if group or groups.duplicated().any():
            if groups.isna().any():
                raise Invalid("Grouping keys must be complete.")
            dev, test = next(
                ms.GroupShuffleSplit(
                    1, test_size=p.test_percent / 100, random_state=p.seed
                ).split(idx, groups=groups)
            )
            splitter = (
                ms.StratifiedGroupKFold(p.folds, shuffle=True, random_state=p.seed)
                if classification
                else ms.GroupKFold(p.folds)
            )
            splits = splitter.split(
                dev, y.iloc[dev] if classification else None, groups.iloc[dev]
            )
        else:
            dev, test = ms.train_test_split(
                idx, test_size=p.test_percent / 100, random_state=p.seed, stratify=y
            )
            if classification and y.iloc[dev].value_counts().min() < p.folds:
                raise Invalid("Reduce folds or add examples per class.")
            splitter = (ms.StratifiedKFold if classification else ms.KFold)(
                p.folds, shuffle=True, random_state=p.seed
            )
            splits = splitter.split(dev, y.iloc[dev] if classification else None)
    return dev, test, [(dev[a], dev[b]) for a, b in splits]


def fit_forecast(name, y, seed, params):
    history = list(np.asarray(y, dtype=float))
    model = None
    if name == "ARIMA":
        from statsmodels.tsa.arima.model import ARIMA

        model = ARIMA(history, order=(params.get("order_p", 1), 1, 0)).fit()
        return {"model": model}
    lag = params.get("window", 5)
    if name == "Lag XGBoost":
        if len(y) <= lag:
            raise Invalid(
                "Lag XGBoost needs more than five observations in every training window."
            )
        windows = np.lib.stride_tricks.sliding_window_view(np.array(history), lag + 1)
        model = XGBRegressor(n_estimators=60, n_jobs=1, random_state=seed, **params)
        if params and len(windows) >= 30:
            cut = int(0.85 * len(windows))
            stop_rounds(
                model,
                windows[:cut, :-1],
                windows[:cut, -1],
                windows[cut:, :-1],
                windows[cut:, -1],
            )
        model.fit(windows[:, :-1], windows[:, -1])
    return {"history": history[-lag:], "model": model, "window": lag}


def forecast(name, bundle, horizon):
    model = bundle["model"]
    if name in ("ARIMA", "LSTM"):
        return model.forecast(horizon)
    history = bundle["history"].copy()
    lag = bundle.get("window", 5)
    for _ in range(horizon):
        if model is not None:
            value = model.predict(np.array([history[-lag:]]))[0]
        elif name == "Moving average":
            value = np.mean(history[-lag:])
        else:
            value = history[-1]
        history.append(value)
    return np.array(history[-horizon:])


def prepare(train, p, recipe):
    if recipe:
        cfg = Config.model_validate({**recipe, "seed": p.seed})
    elif p.task == "clustering":
        numeric = list(train.select_dtypes(include="number"))
        other = [col for col in train if col not in numeric]
        steps = [
            Step(op=op, columns=cols)
            for cols, ops in [
                (numeric, ("median", "standard")),
                (other, ("mode", "frequency")),
            ]
            if cols
            for op in ops
        ]
        cfg = Config(steps=steps)
    else:
        cfg = Config(
            mode="predict",
            target=p.target,
            task="regression" if p.task == "regression" else "classification",
            seed=p.seed,
        )
        cfg.steps = [
            Step(**s)
            for s in recommend(train, cfg, impute_all=True)["steps"]
            if s["op"] != "class_weight"
        ]
    return fit_fold(train, cfg)


def stop_rounds(model, X, y, valid, truth):
    # Calibrate boosting length inside training only, then refit on the full fold.
    model.set_params(early_stopping_rounds=6)
    model.fit(X, y, eval_set=[(valid, truth)], verbose=False)
    model.set_params(n_estimators=model.best_iteration + 1, early_stopping_rounds=None)


def calibrate(model, train, p, recipe):
    try:
        a, b, _ = partitions(
            train, p.model_copy(update={"test_percent": 15, "folds": 2}), recipe
        )
    except ValueError:
        return
    inner, valid = train.iloc[a], train.iloc[b]
    if (
        p.task != "regression"
        and inner[p.target].nunique() != train[p.target].nunique()
    ):
        return
    prepared = prepare(inner, p, recipe)
    X = prepared.pipeline.transform(valid[prepared.inputs]).to_numpy(dtype=float)
    stop_rounds(
        model,
        prepared.X.to_numpy(dtype=float),
        prepared.y.to_numpy(),
        X,
        valid[p.target].to_numpy(),
    )


def fit(name, train, p, recipe, params=None):
    params = params or {}
    if p.task == "forecast":
        return fit_forecast(name, train[p.target], p.seed, params)
    if name in {"DBSCAN", "Agglomerative", "SVR", "SVM"} and len(train) > 10000:
        raise Invalid("This algorithm supports up to 10,000 training rows.")
    classification = p.task in ("binary", "multiclass")
    encoder = None
    if classification:
        train = train.copy()
        encoder = LabelEncoder()
        train[p.target] = encoder.fit_transform(train[p.target].to_numpy())
    model = estimator(name, p).set_params(**params)
    if isinstance(model, (dummy.DummyClassifier, dummy.DummyRegressor)):
        # A reference model must see the original fold distribution, even
        # when candidate recipes resample or weight the training labels.
        inputs = train[p.features]
        pipeline = Pipeline([("identity", "passthrough")]).fit(inputs)
        model.fit(inputs, train[p.target].to_numpy())
        return {
            "pipeline": pipeline,
            "inputs": p.features,
            "encoder": encoder,
            "model": model,
        }
    if name == "XGBoost" and params and len(train) >= 30:
        calibrate(model, train, p, recipe)
    prepared = prepare(train, p, recipe)
    X = prepared.X.to_numpy(dtype=float)
    if not np.isfinite(X).all():
        raise Invalid("Preprocessing must produce complete numeric features.")
    bundle = {
        "pipeline": prepared.pipeline,
        "resolved_recipe": prepared.config.model_dump(mode="json"),
        "inputs": prepared.inputs,
        "encoder": encoder,
        "model": model,
    }
    if p.task == "clustering":
        labels = model.fit_predict(X)
        if not hasattr(model, "predict"):
            bundle["assigner"] = neighbors.KNeighborsClassifier(1).fit(X, labels)
    else:
        kwargs = {}
        if prepared.weights:
            if not has_fit_parameter(model, "sample_weight"):
                raise Invalid("This algorithm does not support class weights.")
            kwargs["sample_weight"] = prepared.y.map(prepared.weights).to_numpy()
        model.fit(X, prepared.y.to_numpy(), **kwargs)
    return bundle


def predict(name, bundle, held, p):
    if p.task == "forecast":
        return None, forecast(name, bundle, len(held))
    X = bundle["pipeline"].transform(held[bundle["inputs"]])
    if not isinstance(bundle["model"], (dummy.DummyClassifier, dummy.DummyRegressor)):
        X = X.to_numpy(dtype=float)
    pred = bundle.get("assigner", bundle["model"]).predict(X)
    if bundle["encoder"] is not None:
        pred = bundle["encoder"].inverse_transform(pred.astype(int))
    return X, pred


def evaluate(name, bundle, held, p):
    X, pred = predict(name, bundle, held, p)
    if p.task == "clustering":
        valid = pred != -1
        if valid.sum() < len(pred) / 2:
            raise Invalid("Over half the evaluation rows were marked noise.")
        X, pred = X[valid], pred[valid]
        if not 2 <= len(np.unique(pred)) < len(pred):
            raise Invalid("Cluster scores require two or more populated clusters.")
        value = (
            metrics.silhouette_score(
                X, pred, sample_size=min(2000, len(pred)), random_state=p.seed
            )
            if p.metric == "silhouette"
            else metrics.calinski_harabasz_score(X, pred)
        )
        return float(value)
    score = {
        "accuracy": metrics.accuracy_score,
        "macro F1": lambda a, b: metrics.f1_score(
            a, b, average="macro", zero_division=0
        ),
        "balanced accuracy": metrics.balanced_accuracy_score,
        "RMSE": metrics.root_mean_squared_error,
        "MAE": metrics.mean_absolute_error,
        "R²": metrics.r2_score,
    }[p.metric](held[p.target].to_numpy(), pred)
    if not np.isfinite(score):
        raise Invalid("Metric undefined on this partition.")
    return float(score)


def run(df, p, recipe, folder, emit):
    dev, test, folds = partitions(df, p, recipe)
    names = list(p.algorithms)
    if p.task != "clustering":
        names.insert(
            0,
            {"regression": "Mean baseline", "forecast": "Naive baseline"}.get(
                p.task, "Majority baseline"
            ),
        )
    totals = len(names) * (p.folds + 1) + 1
    winner = None
    best = None
    best_rank = -np.inf
    for i, name in enumerate(names):
        start = time.monotonic()
        try:
            values = []
            for j, (a, b) in enumerate(folds):
                emit(
                    {
                        "stage": f"{name} · fold {j + 1}/{p.folds}",
                        "progress": int(98 * (i * (p.folds + 1) + j) / totals),
                    }
                )
                score = evaluate(name, fit(name, df.iloc[a], p, recipe), df.iloc[b], p)
                if not np.isfinite(score):
                    raise Invalid("Undefined validation metric.")
                values.append(score)
            bundle = fit(name, df.iloc[dev], p, recipe)
            filename = f"model-{i}.joblib"
            joblib.dump(
                {
                    **bundle,
                    "algorithm": name,
                    "config": p.model_dump(mode="json"),
                    "recipe": recipe,
                    "development": dev,
                    "test": test,
                },
                folder / filename,
                compress=3,
            )
            validation = float(np.mean(values))
            rank = -validation if p.metric in ("MAE", "RMSE") else validation
            if rank > best_rank:
                best_rank, winner, best = rank, name, bundle
            event = {"artifact": filename, "validation": validation}
        except Exception as exc:  # noqa: BLE001 - isolate estimator and worker failures
            event = {
                "error": str(exc)
                if isinstance(exc, Invalid)
                else "Fit failed. Check class support, numeric inputs and preprocessing."
            }
        emit({"algorithm": name, "duration": time.monotonic() - start, **event})
    if winner is None:
        raise Invalid("No candidate completed validation.")
    emit({"stage": "Final holdout · " + winner, "progress": 98})
    score = evaluate(winner, best, df.iloc[test], p)
    if not np.isfinite(score):
        raise Invalid("Undefined holdout metric.")
    emit({"winner": winner, "test": score, "rows": len(test)})
