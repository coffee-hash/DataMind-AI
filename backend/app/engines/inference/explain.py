"""Model-agnostic inspection in original, untransformed feature space."""

import numpy as np
import pandas as pd
from sklearn.base import BaseEstimator, RegressorMixin
from sklearn.inspection import partial_dependence, permutation_importance

from app.engines.tabular.sources import Invalid

from .runtime import scalar


class Response(RegressorMixin, BaseEstimator):
    """Mask raw values by lookup so SHAP can safely mix strings, dates and numbers."""

    def __init__(self, runtime, table, label):
        self.runtime = runtime
        self.table = table
        self.label = label
        self.n_features_in_ = table.shape[1]
        self.codes = []
        self.lookup = []
        for key in table:
            codes, unique = pd.factorize(table[key], use_na_sentinel=False)
            self.codes.append(codes)
            self.lookup.append(unique)
        self.X_ = np.column_stack(self.codes).astype(float)

    def fit(self, X, y=None):
        return self

    def decode(self, X):
        return pd.DataFrame(
            {
                k: self.lookup[i].take(X[:, i].astype(int))
                for i, k in enumerate(self.table)
            }
        )

    def predict(self, X):
        pred, probs = self.runtime.infer(self.decode(X))
        if self.label is None:
            return np.asarray(pred, dtype=float)
        if probs is None:
            return np.array([float(str(value) == self.label) for value in pred])
        labels = list(map(str, self.runtime.encoder.classes_))
        return probs[:, labels.index(self.label)]

    def score(self, X, y):
        pred, _ = self.runtime.infer(self.decode(X))
        if self.runtime.encoder is not None:
            return float(np.mean(pred == y))
        return -float(np.mean(np.abs(pred - y)))


def attributions(model, background, samples):
    width = samples.shape[1]
    if width <= 24 and model.runtime.task != "forecast":
        try:
            import shap

            method = "exact" if width <= 5 else "permutation"
            explainer = shap.Explainer(
                model.predict, background, algorithm=method, seed=42
            )
            explanation = explainer(
                samples,
                max_evals=2**width if method == "exact" else 3 * (2 * width + 1),
                silent=True,
            )
            if np.isfinite(explanation.values).all() and np.allclose(
                explanation.base_values + explanation.values.sum(axis=1),
                model.predict(samples),
                atol=1e-5,
            ):
                return (
                    explanation.values,
                    float(explanation.base_values[0]),
                    "SHAP · " + method,
                )
        except Exception:  # noqa: BLE001, S110 - use a separately labeled fallback
            pass
    # Ordered path decomposition telescopes to the observed change, unlike
    # independent ablations. Paths depend on training column order.
    base = background[0]
    paths = np.where(np.tri(width, dtype=bool)[None, :, :], samples[:, None, :], base)
    output = model.predict(paths.reshape(-1, width)).reshape(len(samples), width)
    start = float(model.predict(base[None, :])[0])
    return (
        np.diff(output, axis=1, prepend=np.full((len(samples), 1), start)),
        start,
        "Ordered replacement · not SHAP",
    )


def explain(runtime, frame, feature, label):
    prediction, probs = runtime.infer(frame)
    target = "prediction"
    if runtime.encoder is not None or runtime.task == "clustering":
        if label is None:
            label = str(prediction[0])
        if runtime.encoder is not None and label not in map(
            str, runtime.encoder.classes_
        ):
            raise Invalid("Choose a trained class.")
        if runtime.task == "clustering":
            label = str(prediction[0])
        target = (
            "Probability of " if probs is not None else "Membership indicator for "
        ) + label
    else:
        label = None
    reference = runtime.reference
    keys = list(runtime.fields)
    if feature is not None and feature not in keys:
        raise Invalid("Choose a model feature.")
    model = Response(runtime, pd.concat([reference, frame], ignore_index=True), label)
    X = model.X_[: len(reference)]
    local = model.X_[len(reference) :]
    n = min(len(X), 16 if len(keys) <= 24 else 6)
    samples = np.vstack([X[:n], local])
    values, base, method = attributions(model, X[:6], samples)
    scores = model.predict(local)
    importance = np.abs(values[:n]).mean(axis=0)
    column = keys.index(feature) if feature is not None else int(np.argmax(importance))
    permutation = None
    if runtime.task not in ("forecast", "clustering") and len(keys) <= 32:
        try:
            permutation = permutation_importance(
                model, X, runtime.truth, n_repeats=3, random_state=42, n_jobs=1
            ).importances_mean
        except (TypeError, ValueError, RuntimeError):
            permutation = None
    observed = np.unique(X[:, column])
    observed = sorted(observed, key=lambda i: str(model.lookup[column][int(i)]))
    if runtime.fields[keys[column]] in ("number", "integer"):
        observed = sorted(
            observed,
            key=lambda i: (
                float(model.lookup[column][int(i)])
                if pd.notna(model.lookup[column][int(i)])
                else np.inf
            ),
        )
    grid = np.asarray(observed)[
        np.linspace(0, len(observed) - 1, min(12, len(observed)), dtype=int)
    ]
    try:
        pdp = partial_dependence(
            model, X, [column], custom_values={column: grid}, method="brute"
        )["average"][0]
    except (ValueError, TypeError, RuntimeError):

        def average(code):
            modified = X.copy()
            modified[:, column] = code
            return model.predict(modified).mean()

        pdp = [average(v) for v in grid]
    features = []
    for j, key in enumerate(keys):
        features.append(
            {
                "name": key,
                "importance": float(importance[j]),
                "permutation": None if permutation is None else float(permutation[j]),
                "local": values[n:, j].tolist(),
                "summary": values[:n, j].tolist(),
                "observations": [scalar(v) for v in reference[key].iloc[:n]],
            }
        )
    main = int(np.argmax(np.abs(values[n])))
    strongest = values[n, main]
    sentence = f"{target} is {scores[0]:.5g} against a reference of {base:.5g}. "
    sentence += (
        f"{keys[main]} has the largest absolute contribution ({strongest:+.5g})."
        if abs(strongest) > 1e-10
        else "No individual contribution exceeds the numerical tolerance."
    )
    changes = []
    if len(local) == 2:
        changes = [keys[j] for j in range(len(keys)) if local[0, j] != local[1, j]]
        sentence += (
            f" The revised score is {scores[1]:.5g} ({scores[1] - scores[0]:+.5g})."
        )
    return {
        "method": method,
        "target": target,
        "base": base,
        "scores": scores.tolist(),
        "features": features,
        "sample": n,
        "reference": len(X),
        "summary": sentence,
        "changed": changes,
        "permutation": None
        if permutation is None
        else ("Accuracy decrease" if runtime.encoder is not None else "MAE increase"),
        "feature": keys[column],
        "partial": [
            [scalar(model.lookup[column][int(v)]), float(y)]
            for v, y in zip(grid, pdp, strict=True)
        ],
    }
