from types import SimpleNamespace

import pandas as pd
import pyarrow as pa
import pyarrow.parquet as pq
import pytest

from app.engines.tabular.generate import synthetic
from app.engines.tabular.sources import Invalid
from app.engines.tabular.worker import convert
from scripts.import_openml import export


def test_optional_download_export(tmp_path, monkeypatch):
    def load(data_id, as_frame, cache):
        assert data_id == 123 and as_frame and not cache
        return SimpleNamespace(frame=pd.DataFrame({"key": pd.Categorical(["a", "b"])}))

    monkeypatch.setattr("sklearn.datasets.fetch_openml", load)
    export(123, tmp_path / "optional.parquet")
    assert pq.read_table(tmp_path / "optional.parquet").to_pydict() == {
        "key": ["a", "b"]
    }
    with pytest.raises(ValueError):
        export(123, tmp_path / "optional.parquet")


def test_synthetic_parameters():
    options = {
        "task": "classification",
        "rows": 500,
        "features": 5,
        "classes": 3,
        "seed": 5,
        "outliers": 5,
        "noise": 0,
        "duplicates": 10,
        "missing": 0,
        "imbalance": 60,
    }
    table = synthetic(options)
    frame = table.to_pandas()
    assert frame.duplicated().sum() == 50
    assert len(frame.columns) == 6
    assert frame.iloc[:, -1].nunique() == 3
    assert frame.iloc[:, -1].value_counts().max() > 300
    assert not synthetic({**options, "seed": 6}).equals(table)
    assert synthetic({**options, "missing": 10}).column(0).null_count > 0


def test_reject_nested_and_duplicate_schema(tmp_path):
    pq.write_table(pa.table({"bad": [[1, 2]]}), tmp_path / "original")
    with pytest.raises(Invalid):
        convert(tmp_path, "parquet", {})
    (tmp_path / "original").write_text('[{"a":0,"a":3}]')
    with pytest.raises(Invalid):
        convert(tmp_path, "json", {})


def test_categorical_parquet_and_nan(tmp_path):
    table = pa.table(
        {
            "kind": pa.array(["A", "B"]).dictionary_encode(),
            "measurement": [1.0, float("nan")],
        }
    )
    pq.write_table(table, tmp_path / "original")
    result = convert(tmp_path, "parquet", {})
    assert result["columns"][1]["null_count"] == 1
    assert pq.read_table(tmp_path / "data.parquet").to_pydict() == {
        "kind": ["A", "B"],
        "measurement": [1.0, None],
    }


def test_csv_inference_and_mismatched_content(tmp_path):
    source = tmp_path / "original"
    source.write_bytes("id\tdate\n1\t2025-03-03\n".encode("utf-16"))
    data = convert(tmp_path, "csv", {})
    assert data["options"] == {"encoding": "utf-16", "delimiter": "\t"}
    assert "date" in data["columns"][1]["dtype"]
    source.write_text('{"a":[1,2]}')
    with pytest.raises(Invalid):
        convert(tmp_path, "csv", {})


def test_dataset_path_blocks_symlink(tmp_path):
    from uuid import uuid4

    from app.core.http import Problem
    from app.storage.datasets import location

    owner = uuid4()
    root = tmp_path / "projects"
    root.mkdir()
    (root / str(owner)).symlink_to(tmp_path, target_is_directory=True)
    with pytest.raises(Problem) as failure:
        location(tmp_path, owner, uuid4())
    assert failure.value.status == 409
