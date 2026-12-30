import numpy as np
import pandas as pd
import pytest

from app.engines.ml.engine import partitions, run
from app.engines.ml.spec import ALGORITHMS, METRICS, Plan


@pytest.mark.parametrize("task", list(ALGORITHMS))
def test_candidates(task, tmp_path):
    index = np.arange(120)
    x = index % 3 * 10 + np.random.default_rng(3).normal(0, 0.1, len(index))
    df = pd.DataFrame({"x": x})
    p = Plan(
        task=task,
        metric=METRICS[task][0],
        algorithms=ALGORITHMS[task],
        features=[] if task == "forecast" else ["x"],
        time="x" if task == "forecast" else None,
        target=None if task == "clustering" else "y",
        folds=2,
    )
    if p.target:
        df["y"] = (
            index % 2
            if task == "binary"
            else index % 3
            if task == "multiclass"
            else x**2
        )
    dev, test, folds = partitions(df, p, {})
    assert not set(dev) & set(test)
    for a, b in folds:
        assert not set(a) & set(b)
        assert set(a) | set(b) <= set(dev)
        if task == "forecast":
            assert x[a].max() < x[b].min() and x[b].max() < x[test].min()
    events = []
    run(df, p, {}, tmp_path, events.append)
    assert not [e for e in events if "error" in e]
    assert len(list(tmp_path.glob("*.joblib"))) == len(p.algorithms) + (
        task != "clustering"
    )
    assert np.isfinite(events[-1]["test"])


def test_saved_recipe_isolates_incompatible_weighted_model(tmp_path):
    from app.engines.preprocessing.schema import Config, Step

    plan = Plan(
        task="binary",
        features=["a"],
        target="b",
        algorithms=["KNN", "Decision tree"],
        metric="accuracy",
    )
    df = pd.DataFrame({"a": np.arange(90), "b": np.arange(90) % 2})
    recipe = Config(
        mode="predict",
        target="b",
        steps=[Step(op="standard", columns=["a"]), Step(op="class_weight")],
    ).model_dump()
    events = []
    run(df, plan, recipe, tmp_path, events.append)
    models = {e["algorithm"]: e for e in events if "algorithm" in e}
    assert "error" in models["KNN"]
    assert "validation" in models["Decision tree"]
    assert "test" in events[-1]


def test_unseen_missing_value_uses_training_median():
    from app.engines.ml.engine import fit

    plan = Plan(
        task="regression",
        features=["a"],
        target="b",
        algorithms=["Ridge"],
        metric="MAE",
    )
    df = pd.DataFrame({"a": np.arange(20), "b": np.arange(20)})
    bundle = fit("Ridge", df, plan, {})
    assert bundle["pipeline"].transform(pd.DataFrame({"a": [np.nan]})).iloc[
        0, 0
    ] == pytest.approx(0)
