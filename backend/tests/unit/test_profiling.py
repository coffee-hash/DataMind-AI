import json
from datetime import date, datetime, time
from decimal import Decimal

import pyarrow as pa
import pytest

from app.engines.tabular.profiling import analyze
from app.modules.profiling.score import Options, score


def test_numeric_and_duplicate_statistics():
    table = pa.table(
        {"x": [1, 2, 3, 4, 5, None, None], "inverse": [-2, -4, -6, -8, -10, None, None]}
    )
    data = analyze(table)
    assert data["duplicates"] == 1 and data["duplicate_percent"] == pytest.approx(
        100 / 7
    )
    assert data["missing_percent"] == pytest.approx(200 / 7)
    assert data["memory"] == table.nbytes
    assert data["correlations"][0]["r"] == pytest.approx(-1)
    x = data["columns"][0]
    assert x["mode_ties"] == 5 and x["mode"] == "1" and x["singletons"] == 5
    stats = x["numbers"]
    for key, value in {
        "q1": 2,
        "median": 3,
        "q3": 4,
        "mean": 3,
        "variance": 2.5,
        "std": 2.5**0.5,
        "skewness": 0,
        "kurtosis": -1.2,
        "outliers": 0,
    }.items():
        assert stats[key] == pytest.approx(value)
    assert sum(b["count"] for b in stats["histogram"]) == 5
    policy = score(data, Options())
    assert policy["score"] + sum(
        c["deduction"] for c in policy["checks"]
    ) == pytest.approx(100)
    assert (
        score(
            data, Options(weights={k: int(k == "missing") for k in policy["weights"]})
        )["score"]
        == 71.43
    )


def test_flags_and_target():
    table = pa.table(
        {
            "class": ["a"] * 19 + ["A"],
            "static": [5] * 20,
            "raw": ["1"] * 18 + ["bad", "2"],
            "day": ["2020-01-01"] * 19 + ["2020-02-31"],
            "v": [0] * 19 + [999],
        }
    )
    data = analyze(table)
    assert data["columns"][0]["examples"] == [["a", "A"]]
    assert data["columns"][3]["inferred"] == "date"
    assert data["columns"][4]["numbers"]["outliers"] == 1
    checks = {c["key"]: c for c in score(data, Options(target=0))["checks"]}
    for key, hits in {
        "imbalance": 1,
        "near_constant": 3,
        "constant": 1,
        "invalid": 2,
        "variants": 1,
        "outliers": 1,
    }.items():
        assert checks[key]["hits"] == hits
    assert score(data, Options(target=1))["checks"][-1]["reason"]


def test_sampling_is_reproducible_without_sampling_counts():
    n = 10100
    table = pa.table(
        {"seq": range(n), "label": [str(i) for i in range(n)], "next": range(1, n + 1)}
    )
    data = analyze(table)
    assert data == analyze(table)
    assert data["columns"][1]["checked"] == data["sample_size"] == 10000
    assert data["columns"][1]["distinct"] == n
    checks = {c["key"]: c for c in score(data, Options(target=0))["checks"]}
    assert {key for key, c in checks.items() if c["sampled"]} == {
        "invalid",
        "correlations",
    }
    assert checks["imbalance"]["reason"] and checks["potential_id"]["hits"] == 3
    assert (
        checks["high_cardinality"]["hits"] == 1
        and not checks["high_cardinality"]["deduction"]
    )


def test_null_temporal_boolean_decimal_and_extreme_values():
    table = pa.table(
        {
            "null": [None] * 2,
            "b": [True, False],
            "d": [date.today()] * 2,
            "t": [time(1)] * 2,
            "ts": [datetime(1999, 1, 1)] * 2,
            "decimal": [Decimal("1.50"), None],
            "huge": [-1e308, 1e308],
            "zero": [-0.0, 0.0],
            "adjacent": [1.0, 1.0000000000000002],
        }
    )
    data = analyze(table)
    json.dumps(data, allow_nan=False)
    assert data["types"] == {"numeric": 4, "datetime": 3, "categorical": 2}
    assert data["columns"][0]["distinct"] == 0
    assert data["columns"][5]["numbers"]["std"] is None
    assert data["columns"][7]["distinct"] == 1
    empty = score(analyze(pa.table({"nothing": [None]})), Options())
    assert (
        empty["score"] == 0 and sum(c["reason"] is None for c in empty["checks"]) == 1
    )


def test_fence_is_inclusive_and_constant_histogram_is_nonempty():
    x, y = analyze(pa.table({"varying": [11, 12, 13, 14, 17], "constant": [1] * 5}))[
        "columns"
    ]
    assert x["numbers"]["upper"] == 17 and x["numbers"]["outliers"] == 0
    assert y["numbers"]["histogram"] == [{"from": 1, "to": 1, "count": 5}]
    assert y["numbers"]["outliers"] is None
