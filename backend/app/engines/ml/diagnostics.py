"""Validation diagnostics. Neither scoring nor plots receive final test rows."""

from time import perf_counter

import numpy as np
from sklearn import metrics as m

from .engine import predict


def points(x, y, limit=300):
    idx = np.linspace(0, len(x) - 1, min(limit, len(x)), dtype=int)
    return np.column_stack((x, y))[idx].astype(float).tolist()


def classification(bundle, X, y, pred, plot):
    model = bundle["model"]
    classes = bundle["encoder"].classes_
    labels = np.union1d(classes, y)
    metrics = {
        "accuracy": m.accuracy_score(y, pred),
        "balanced accuracy": m.balanced_accuracy_score(y, pred),
    }
    for key, fn in [
        ("precision", m.precision_score),
        ("recall", m.recall_score),
        ("macro F1", m.f1_score),
    ]:
        metrics[key] = fn(y, pred, average="macro", zero_division=0)
    if plot is not None:
        plot["labels"] = [str(v) for v in labels]
        plot["matrix"] = m.confusion_matrix(y, pred, labels=labels).tolist()
    scores = None
    if hasattr(model, "predict_proba"):
        scores = model.predict_proba(X)
        if np.isin(y, classes).all():
            metrics["log loss"] = m.log_loss(y, scores, labels=classes)
    elif hasattr(model, "decision_function"):
        scores = model.decision_function(X)
        if scores.ndim == 1:
            scores = np.column_stack((-scores, scores))
    if scores is not None and np.array_equal(np.unique(y), classes):
        auc = []
        for i, label in enumerate(classes):
            truth = y == label
            score = scores[:, i]
            auc.append(m.roc_auc_score(truth, score))
            if plot is not None and (
                len(classes) == 2 and i == 1 or len(classes) > 2 and i < 5
            ):
                fpr, tpr, _ = m.roc_curve(truth, score)
                precision, recall, _ = m.precision_recall_curve(truth, score)
                plot.setdefault("curves", []).append(
                    {
                        "label": str(label),
                        "roc": points(fpr, tpr),
                        "pr": points(recall, precision),
                    }
                )
        metrics["ROC-AUC"] = np.mean(auc)
    return metrics


def describe(name, bundle, held, p, plot=None):
    start = perf_counter()
    X, pred = predict(name, bundle, held, p)
    latency = (perf_counter() - start) * 1000 / len(held)
    if p.task == "clustering":
        valid = pred != -1
        X, pred = X[valid], pred[valid]
        if valid.mean() < 0.5 or not 2 <= len(np.unique(pred)) < len(pred):
            raise ValueError("Insufficient clusters")
        scores = {
            "silhouette": m.silhouette_score(
                X, pred, sample_size=min(2000, len(X)), random_state=p.seed
            ),
            "Davies-Bouldin": m.davies_bouldin_score(X, pred),
            "Calinski-Harabasz": m.calinski_harabasz_score(X, pred),
        }
        if plot is not None:
            plot["sizes"] = np.unique(pred, return_counts=True)[1].tolist()
            plot["noise"] = int((~valid).sum())
    elif p.task in ("binary", "multiclass"):
        scores = classification(bundle, X, held[p.target].to_numpy(), pred, plot)
    else:
        y = held[p.target].to_numpy(dtype=float)
        residual = y - pred
        scores = {
            "MAE": m.mean_absolute_error(y, pred),
            "RMSE": m.root_mean_squared_error(y, pred),
        }
        if p.task == "regression":
            scores.update(
                {
                    "MSE": m.mean_squared_error(y, pred),
                    "R²": m.r2_score(y, pred, force_finite=False),
                }
            )
            if plot is not None:
                plot.update(
                    residuals=points(pred, residual),
                    bias=float(residual.mean()),
                    spread=float(residual.std()),
                )
        elif np.all(y != 0):
            scores["MAPE (%)"] = 100 * m.mean_absolute_percentage_error(y, pred)
        if plot is not None:
            plot["actual"] = points(y, pred, 500)
            if p.task == "forecast":
                idx = np.linspace(0, len(y) - 1, min(len(y), 500), dtype=int)
                plot["times"] = held[p.time].iloc[idx].astype(str).tolist()
    return {k: float(v) for k, v in scores.items() if np.isfinite(v)}, latency
