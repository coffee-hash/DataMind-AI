import numpy as np
import pandas as pd
import pytest
from pandas.testing import assert_frame_equal

from app.engines.preprocessing.pipeline import fit_fold, recommend, split
from app.engines.preprocessing.schema import Config, Step
from app.engines.tabular.sources import Invalid


def apply(frame, op, **kwargs):
    return fit_fold(frame, Config(steps=[Step(op=op, **kwargs)])).X


@pytest.mark.parametrize(
    ("op", "middle"),
    [
        ("mean", 4),
        ("median", 2),
        ("mode", 1),
        ("constant", 7),
        ("knn", 1.5),
        ("forward", 1),
        ("backward", 2),
    ],
)
def test_fills(op, middle):
    frame = pd.DataFrame({"amount": [1.0, np.nan, 2.0, 9.0], "peer": [0, 1, 2, 8]})
    result = apply(frame, op, value="7")
    assert result.iloc[1, 0] == pytest.approx(middle)
    assert frame.isna().sum().sum() == 1


def test_removal_disabled_and_protected_target():
    frame = pd.DataFrame({"a": [1, None, 3], "j": [3, 4, 5], "class": [0, 1, 2]})
    cfg = Config(
        target="class",
        steps=[
            Step(op="drop_rows"),
            Step(op="drop_columns", columns=["j"]),
            Step(op="standard", enabled=False),
        ],
    )
    result = fit_fold(frame, cfg)
    assert result.X.to_dict("list") == {"a": [1, 3]} and list(result.y) == [0, 2]
    with pytest.raises(Invalid):
        fit_fold(
            frame, Config(target="class", steps=[Step(op="mean", columns=["class"])])
        )


@pytest.mark.parametrize(
    "op",
    [
        "standard",
        "minmax",
        "robust",
        "normalize",
        "iqr",
        "zscore",
        "isolation",
        "winsor",
        "clip",
        "polynomial",
        "bin",
        "log",
        "sqrt",
        "square",
        "absolute",
        "correlation",
        "variance",
        "pca",
    ],
)
def test_numeric_operations(op):
    df = pd.DataFrame({"x": range(30), "y": range(30), "v": [0.1] * 29 + [1000.0]})
    t = {
        "iqr": 1.5,
        "zscore": 2,
        "isolation": 0.1,
        "winsor": 0.1,
        "correlation": 0.95,
    }.get(op, 0)
    result = apply(df, op, threshold=t)
    assert len(result) == 30 and np.isfinite(result).all().all()
    if op in {"iqr", "zscore", "winsor", "clip"}:
        assert result.v.max() < 1000
    if op == "isolation":
        assert set(result.isolation_outlier) == {0, 1}
    if op in {"pca", "correlation"}:
        assert result.shape[1] == 2
    if op == "polynomial":
        assert result.shape[1] == 9


def test_datetime_and_transforms_chain():
    frame = pd.DataFrame({"when": ["2025-03-06", "2024-04-01"], "cat": ["B", "A"]})
    result = apply(frame, "datetime", columns=["when"])
    assert list(result.when_month) == [3, 4]
    assert list(result.when_year) == [2025, 2024]


@pytest.mark.parametrize("op", ["one_hot", "frequency", "ordinal", "target_encode"])
def test_no_leakage_from_unseen_features(op):
    frame = pd.DataFrame(
        {"n": range(100), "s": ["a", "b"] * 50, "label": [1, 1, 1, 0] * 25}
    )
    cfg = Config(
        mode="predict",
        target="label",
        steps=[Step(op=op), Step(op="standard", columns=["n"])],
    )
    train, v, test = split(frame, cfg)
    result = fit_fold(train, cfg)
    assert abs(result.X.n.mean()) < 1e-8
    mutated = test.assign(n=1e8, s="not in train", label=100)
    held = result.transform(mutated)
    assert list(held) == list(result.X) and held.n.min() > 10000
    assert "label" not in held and "not in train" not in str(held.columns)
    assert_frame_equal(result.X, fit_fold(train, cfg).X)
    assert_frame_equal(result.transform(v), result.transform(v.drop(columns="label")))
    if op == "frequency":
        assert held.s.max() == 0
    if op == "ordinal":
        assert held.s.max() == -1


def test_crossfit_unique_categories_and_fold_isolation():
    train = pd.DataFrame({"key": [str(i) for i in range(30)], "target": [1, 0] * 15})
    config = Config(mode="predict", target="target", steps=[Step(op="target_encode")])
    result = fit_fold(train, config)
    assert np.allclose(result.X["key"], 0.5)
    assert not np.allclose(result.X, result.transform(train))
    cfg = Config(
        mode="predict",
        task="regression",
        target="target",
        steps=[Step(op="target_encode")],
    )
    changed = train.copy()
    changed.loc[0, "target"] = 900
    assert fit_fold(train, cfg).X.iloc[0, 0] == pytest.approx(
        fit_fold(changed, cfg).X.iloc[0, 0]
    )


@pytest.mark.parametrize(
    "op", ["smote", "oversample", "undersample", "class_weight", "kbest", "rfe"]
)
def test_supervised_steps(op):
    data = pd.DataFrame(
        {"n": range(80), "m": np.arange(80) % 3, "label": ["x"] * 60 + ["y"] * 20}
    )
    cfg = Config(
        mode="predict", target="label", steps=[Step(op="label"), Step(op=op, k=1)]
    )
    train, v, test = split(data, cfg)
    result = fit_fold(train, cfg)
    assert set(result.y) == {0, 1}
    for other in (v, test):
        assert len(result.transform(other)) == len(other)
    if op == "class_weight":
        assert result.weights[1] == pytest.approx(3 * result.weights[0])
    elif op in ("kbest", "rfe"):
        assert result.X.shape[1] == 1
    else:
        assert result.y.value_counts().nunique() == 1
        assert len(result.X) == (24 if op == "undersample" else 72)


def test_time_guard_and_training_recommendations():
    data = pd.DataFrame({"date": range(50), "x": range(50), "y": range(50)})
    cfg = Config(
        mode="predict",
        task="regression",
        target="y",
        time="date",
        steps=[Step(op="forward"), Step(op="standard")],
    )
    train, v, test = split(data.iloc[::-1], cfg)
    assert train.date.max() < v.date.min() < test.date.min()
    before = recommend(train, cfg)
    changed = data.copy()
    changed.loc[30:, "x"] = np.nan
    again, valid, _ = split(changed, cfg)
    assert before == recommend(again, cfg)
    fitted = fit_fold(again, cfg)
    assert_frame_equal(fitted.X, fit_fold(train, cfg).X)
    assert np.allclose(fitted.transform(valid).x, fitted.X.x.iloc[-1])
    for op in ("backward", "target_encode", "drop_rows", "class_weight"):
        with pytest.raises(Invalid):
            fit_fold(train, cfg.model_copy(update={"steps": [Step(op=op)]}))


def test_groups_and_automatic_recipe():
    df = pd.DataFrame(
        {
            "customer": np.repeat(np.arange(30), 2),
            "x": range(60),
            "y": ["n", "y"] * 30,
            "s": ["A", "B", None] * 20,
        }
    )
    cfg = Config(mode="predict", target="y", group="customer")
    train, valid, test = split(df, cfg)
    assert not set(train.customer) & (set(test.customer) | set(valid.customer))
    auto = Config(**{**cfg.model_dump(), "steps": recommend(train, cfg)["steps"]})
    assert not fit_fold(train, auto).X.isna().any().any()
    grouped = cfg.model_copy(
        update={"steps": [Step(op="target_encode", columns=["s"])]}
    )
    assert len(fit_fold(train, grouped).X) == len(train)


def test_fractional_constant_on_integer_parquet_and_guarded_recommendation():
    frame = pd.DataFrame(
        {"reading": pd.Series([1, None, 3, 4, 4, 4, 300], dtype="int64[pyarrow]")}
    )
    filled = apply(frame, "constant", value="1.5")
    assert filled.reading.iloc[1] == 1.5
    plan = recommend(frame, Config())["steps"]
    assert plan[-1]["op"] == "iqr" and not plan[-1]["enabled"]
    assert frame.reading.isna().sum() == 1


def test_predictive_forward_requires_order():
    frame = pd.DataFrame(
        {"reading": range(10), "target": [0, 1] * 5, "date": range(10)}
    )
    cfg = Config(target="target", mode="predict", steps=[Step(op="forward")])
    with pytest.raises(Invalid):
        fit_fold(frame, cfg)
    with pytest.raises(Invalid):
        fit_fold(frame.iloc[::-1], cfg.model_copy(update={"time": "date"}))
