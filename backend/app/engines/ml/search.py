"""Search only development rows, with preprocessing recreated per fold."""

import numpy as np
from sklearn.base import BaseEstimator
from sklearn.model_selection import GridSearchCV, RandomizedSearchCV

from .engine import evaluate, fit

SPACES = {
    "Logistic regression": ("alpha", [0.01, 0.1, 0.5, 1.0, 2.0, 5.0, 10.0, 100.0]),
    "Decision tree": ("max_depth", [2, 3, 4, 5, 7, 10, 15, 20]),
    "Random forest": ("max_depth", [3, 5, 8, 12, 16, 22, 30]),
    "XGBoost": ("max_depth", [2, 3, 4, 5, 6, 7, 8]),
    "Lag XGBoost": ("max_depth", [2, 3, 4, 5, 6, 7, 8]),
    "KNN": ("n_neighbors", [1, 3, 5, 7, 9, 11, 15, 21, 31]),
    "SVM": ("C", [0.01, 0.1, 0.5, 1.0, 2.0, 5.0, 10.0, 100.0]),
    "SVR": ("C", [0.01, 0.1, 0.5, 1.0, 2.0, 5.0, 10.0, 100.0]),
    "Naive Bayes": ("var_smoothing", [1e-12, 1e-10, 1e-9, 1e-7, 1e-5, 1e-3]),
    "Gradient boosting": (
        "learning_rate",
        [0.01, 0.03, 0.05, 0.1, 0.15, 0.2, 0.3, 0.5],
    ),
    "Linear regression": ("fit_intercept", [True, False]),
    "Ridge": ("alpha", [0.001, 0.01, 0.1, 0.5, 1.0, 5.0, 10.0, 100.0]),
    "Lasso": ("alpha", [0.0001, 0.001, 0.01, 0.1, 0.5, 1.0, 5.0, 10.0]),
    "K-Means": ("n_clusters", list(range(2, 16))),
    "Agglomerative": ("n_clusters", list(range(2, 16))),
    "Gaussian mixture": ("n_components", list(range(2, 16))),
    "DBSCAN": ("eps", [0.1, 0.2, 0.3, 0.4, 0.5, 0.6, 0.8, 1.0, 1.5, 2.0]),
    "Moving average": ("window", [2, 3, 4, 5, 7, 10, 14, 21, 28]),
    "ARIMA": ("order_p", [0, 1, 2, 3, 4, 5]),
}


def direction(p):
    return -1 if p.metric in ("MAE", "RMSE") else 1


def parameters(name, value):
    params = {SPACES[name][0]: value}
    if name == "Gradient boosting":
        params.update(n_iter_no_change=6, validation_fraction=0.15)
    return params


class Candidate(BaseEstimator):
    def __init__(self, name, plan, recipe, value=None):
        self.name = name
        self.plan = plan
        self.recipe = recipe
        self.value = value

    def fit(self, X, y=None):
        self.bundle_ = fit(
            self.name, X, self.plan, self.recipe, parameters(self.name, self.value)
        )
        return self

    def score(self, X, y=None):
        return direction(self.plan) * evaluate(self.name, self.bundle_, X, self.plan)


def optimize(name, df, p, recipe, splits, options, emit):
    key, values = SPACES[name]
    count = min(options.trials, len(values))
    candidate = Candidate(name, p, recipe)
    history = []

    def record(value, score):
        valid = np.isfinite(score)
        entry = {
            "algorithm": name,
            "parameter": key,
            "value": value,
            "score": float(score) * direction(p) if valid else None,
        }
        history.append(entry)
        emit({"trial": entry, "stage": f"{name} · trial {len(history)}/{count}"})

    if options.method == "optuna":
        import optuna

        optuna.logging.set_verbosity(optuna.logging.WARNING)
        study = optuna.create_study(
            direction="maximize",
            sampler=optuna.samplers.TPESampler(seed=p.seed, n_startup_trials=3),
        )

        def objective(trial):
            value = trial.suggest_categorical(key, values)
            scores = []
            for i, (a, b) in enumerate(splits):
                model = candidate.set_params(value=value).fit(df.iloc[a])
                scores.append(model.score(df.iloc[b]))
                trial.report(float(np.mean(scores)), i)
                if trial.should_prune():
                    raise optuna.TrialPruned()
            return float(np.mean(scores))

        study.optimize(
            objective,
            n_trials=count,
            timeout=options.seconds,
            catch=(ValueError, RuntimeError),
            callbacks=[
                lambda _, t: record(
                    t.params[key],
                    t.value if t.state == optuna.trial.TrialState.COMPLETE else np.nan,
                )
            ],
        )
    else:
        kwargs = {"cv": splits, "refit": False, "n_jobs": 1, "error_score": np.nan}
        if options.method == "grid":
            subset = [
                values[i] for i in np.linspace(0, len(values) - 1, count, dtype=int)
            ]
            search = GridSearchCV(candidate, {"value": subset}, **kwargs)
        else:
            search = RandomizedSearchCV(
                candidate,
                {"value": values},
                n_iter=count,
                random_state=p.seed,
                **kwargs,
            )
        search.fit(df)
        results = search.cv_results_
        for config, score in zip(
            results["params"], results["mean_test_score"], strict=True
        ):
            record(config["value"], score)
    good = [t for t in history if t["score"] is not None]
    if not good:
        raise ValueError("No valid trials")
    best = max(good, key=lambda t: t["score"] * direction(p))
    return parameters(name, best["value"])
