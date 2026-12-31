import numpy as np
import pandas as pd
import pytest

from app.engines.inference.explain import explain
from app.engines.inference.runtime import csv_rows, validate
from app.engines.tabular.sources import Invalid
from app.storage.artifacts import verified


@pytest.mark.parametrize("text", ["", "x,x\n1,2", "a,b\n1", "a\n" + "1\n" * 1001])
def test_bad_csv(text):
    with pytest.raises(Invalid):
        csv_rows(text)


def test_raw_schema():
    data = validate(
        csv_rows("b,a,t\nfalse,12,2026-01-02"),
        {"a": "integer", "b": "boolean", "t": "datetime"},
    )
    assert list(data) == ["a", "b", "t"]
    assert data.iloc[0].tolist() == [12, False, pd.Timestamp("2026-01-02")]
    with pytest.raises(Invalid):
        validate([{"x": "inf"}], {"x": "number"})


def test_no_unregistered_or_linked_artifacts(tmp_path):
    bad = tmp_path / "model-1.joblib"
    bad.symlink_to(tmp_path / "other")
    for name in ("../model-1.joblib", "model-1.joblib", "upload.pkl"):
        with pytest.raises(ValueError):
            list(verified(tmp_path, name, {name: "digest"}))
    with pytest.raises(ValueError):
        list(verified(tmp_path, bad.name, None))


@pytest.mark.parametrize(
    ("width", "method"), [(6, "SHAP · permutation"), (33, "Ordered replacement")]
)
def test_additive_explanations(width, method):
    class Linear:
        task = "regression"
        encoder = None
        reference = pd.DataFrame(
            np.arange(width * 10).reshape(10, width),
            columns=[str(i) for i in range(width)],
        )
        fields = dict.fromkeys(reference, "integer")
        truth = reference["1"].to_numpy() * 2

        def infer(self, frame):
            return frame["1"].to_numpy() * 2, None

    result = explain(Linear(), Linear.reference.iloc[:2], None, None)
    assert result["method"].startswith(method)
    assert result["feature"] == "1"
    for i, score in enumerate(result["scores"]):
        assert result["base"] + sum(
            f["local"][i] for f in result["features"]
        ) == pytest.approx(score)
    if width == 6:
        assert result["features"][1]["permutation"] > 0
