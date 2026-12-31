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
    folder = tmp_path / "job"
    folder.mkdir()
    run(df, p, {}, folder, events.append)
    assert not [e for e in events if "error" in e]
    assert len(list(folder.glob("*.joblib"))) == len(p.algorithms) + (
        task != "clustering"
    )
    assert np.isfinite(events[-1]["test"])
    # Every candidate must predict consistently after a supervised save and reload.
    import hashlib

    from app.engines.inference.runtime import Runtime, validate
    from app.storage.artifacts import checksums

    path = tmp_path / "data.parquet"
    df.to_parquet(path, index=False)
    for file in folder.glob("*.joblib"):
        runtime = Runtime(
            {
                "folder": folder,
                "artifact": file.name,
                "checksums": checksums(folder, file.name),
                "digest": hashlib.sha256(path.read_bytes()).hexdigest(),
            }
        )
        records = (
            [{"horizon": 3}, {"horizon": 1}]
            if task == "forecast"
            else [{"x": x[1]}, {"x": x[0]}]
        )
        frame = validate(records, runtime.fields)
        bulk = runtime.records(frame)
        assert np.isfinite(bulk[0]["prediction"])
        assert bulk[0]["prediction"] == pytest.approx(
            runtime.records(frame.iloc[:1])[0]["prediction"]
        )
        if bulk[0]["probabilities"]:
            assert sum(bulk[0]["probabilities"].values()) == pytest.approx(1)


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


@pytest.mark.parametrize(
    "balance", ["oversample", "undersample", "class_weight", "smote"]
)
def test_majority_uses_original_training_labels(balance):
    from app.engines.ml.engine import evaluate, fit
    from app.engines.preprocessing.schema import Config, Step

    plan = Plan(
        task="binary",
        features=["x"],
        target="y",
        algorithms=["Decision tree"],
        metric="accuracy",
    )
    train = pd.DataFrame({"x": np.arange(80), "y": ["a"] * 10 + ["z"] * 70})
    recipe = Config(
        mode="predict", target="y", steps=[Step(op="standard"), Step(op=balance)]
    ).model_dump()
    bundle = fit("Majority baseline", train, plan, recipe)
    np.testing.assert_allclose(bundle["model"].class_prior_, [0.125, 0.875])
    held = pd.DataFrame({"x": [82, 83, 84, 85], "y": ["z", "z", "a", "z"]})
    assert evaluate("Majority baseline", bundle, held, plan) == 0.75


def test_holdout_does_not_influence_selection_or_fitted_artifacts(tmp_path):
    import joblib

    from app.engines.ml.engine import evaluate

    plan = Plan(
        task="regression",
        target="y",
        features=["x"],
        algorithms=["Ridge", "Decision tree"],
        metric="MAE",
    )
    df = pd.DataFrame({"x": np.arange(100), "y": np.arange(100) * 3.0})
    _, test, _ = partitions(df, plan, {})
    runs = []
    for change in [0, 10000]:
        df.loc[test, "y"] += change
        events = []
        run(df, plan, {}, tmp_path, events.append)
        winner = events[-1]["winner"]
        scores = {e["algorithm"]: e["validation"] for e in events if "validation" in e}
        artifact = next(e["artifact"] for e in events if e.get("algorithm") == winner)
        bundle = joblib.load(tmp_path / artifact)
        np.testing.assert_array_equal(bundle["test"], test)
        assert evaluate(winner, bundle, df.iloc[test], plan) == pytest.approx(
            events[-1]["test"]
        )
        runs.append((winner, scores, events[-1]["test"]))
    assert runs[0][:2] == runs[1][:2]
    assert runs[1][2] > runs[0][2] + 9000
