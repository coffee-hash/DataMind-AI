import json

import numpy as np
import pandas as pd
import pytest

from app.engines.ml.engine import partitions
from app.engines.ml.review import review
from app.engines.ml.spec import Plan, Review


@pytest.mark.parametrize(
    ("task", "model", "metric", "method"),
    [
        ("binary", "Logistic regression", "accuracy", "grid"),
        ("multiclass", "Decision tree", "macro F1", "optuna"),
        ("regression", "Ridge", "RMSE", "random"),
        ("clustering", "K-Means", "silhouette", "grid"),
        ("forecast", "Moving average", "MAE", "optuna"),
    ],
)
def test_review(task, model, metric, method, tmp_path):
    n = 150
    i = np.arange(n)
    x = i % 3 * 10 + np.random.default_rng(2).normal(0, 0.2, n)
    data = pd.DataFrame({"x": x})
    p = Plan(
        task=task,
        features=[] if task == "forecast" else ["x"],
        target=None if task == "clustering" else "y",
        time="x" if task == "forecast" else None,
        algorithms=[model],
        metric=metric,
        folds=2,
    )
    if p.target:
        data["y"] = (
            i % 2 if task == "binary" else i % 3 if task == "multiclass" else x**2
        )
    events = []
    review(
        data,
        p,
        {},
        tmp_path,
        events.append,
        Review(tune=[model], method=method, trials=2),
    )
    json.dumps(events, allow_nan=False)
    assert not [e for e in events if "error" in e]
    assert len([e for e in events if "trial" in e]) == 2
    assert all("test" not in e for e in events)
    r = next(e["report"] for e in events if e.get("algorithm") == model)
    assert r["size"] > 0 and r["latency"] > 0
    assert len(r["folds"]) == 2
    if task in ("binary", "multiclass"):
        assert "log loss" in r["metrics"] and "ROC-AUC" in r["metrics"]
        assert sum(map(sum, r["plot"]["matrix"])) == r["rows"]
        assert r["plot"]["curves"][0]["pr"]
    if task == "regression":
        assert r["plot"]["residuals"] and r["learning"]
        assert "R²" in r["metrics"]
    if task == "clustering":
        assert "Davies-Bouldin" in r["metrics"]
    if task == "forecast":
        assert "MAPE (%)" in r["metrics"]
        assert len(r["plot"]["times"]) == r["rows"]


def test_search_is_independent_of_holdout(tmp_path):
    df = pd.DataFrame({"x": np.arange(80), "y": np.arange(80) ** 2})
    p = Plan(
        task="regression",
        features=["x"],
        target="y",
        metric="MAE",
        algorithms=["Ridge"],
    )
    _, test, _ = partitions(df, p, {})
    outcomes = []
    for offset in [0, 99999]:
        df.loc[test, "y"] += offset
        events = []
        review(df, p, {}, tmp_path, events.append, Review(tune=["Ridge"], trials=3))
        outcomes.append(
            [
                (e.get("trial"), e.get("validation"), e.get("recommended"))
                for e in events
            ]
        )
    assert outcomes[0] == outcomes[1]


def test_boosting_early_stopping_on_training_data():
    from app.engines.ml.engine import fit

    df = pd.DataFrame({"x": np.arange(140), "y": np.sin(np.arange(140))})
    p = Plan(
        task="regression",
        features=["x"],
        target="y",
        metric="MAE",
        algorithms=["XGBoost"],
    )
    model = fit("XGBoost", df, p, {}, {"max_depth": 2})["model"]
    assert 1 <= model.n_estimators <= 60
    assert model.early_stopping_rounds is None


def test_zero_actual_omits_mape(tmp_path):
    df = pd.DataFrame({"t": np.arange(60), "y": np.zeros(60)})
    plan = Plan(
        task="forecast",
        features=[],
        time="t",
        target="y",
        metric="RMSE",
        algorithms=["Moving average"],
    )
    events = []
    review(df, plan, {}, tmp_path, events.append, Review())
    assert all(
        "MAPE (%)" not in e["report"]["metrics"] for e in events if "report" in e
    )
    assert events[-1]["recommended"] == "Naive baseline"


def test_unavailable_probabilities_do_not_disqualify_svm(tmp_path):
    df = pd.DataFrame({"x": np.arange(120), "y": ["cold", "hot"] * 60})
    plan = Plan(
        task="binary", features=["x"], target="y", metric="accuracy", algorithms=["SVM"]
    )
    events = []
    review(df, plan, {}, tmp_path, events.append, Review())
    result = next(e["report"] for e in events if e.get("algorithm") == "SVM")
    assert "log loss" not in result["metrics"]
    assert "ROC-AUC" in result["metrics"]


def test_search_coverage_and_input_bounds():
    from pydantic import ValidationError

    from app.engines.ml.search import SPACES
    from app.engines.ml.spec import ALGORITHMS

    assert set(SPACES) == set().union(*ALGORITHMS.values())
    for invalid in [{"method": "eval"}, {"seconds": 0}, {"trials": 31}, {"trials": 0}]:
        with pytest.raises(ValidationError):
            Review.model_validate(invalid)
