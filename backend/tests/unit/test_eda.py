import json

import numpy as np
import pandas as pd
import pytest

from app.engines.eda.charts import render
from app.engines.eda.schema import Chart, Filter, Hypothesis
from app.engines.eda.statistics import filtered, summary
from app.engines.eda.statistics import test_result as evaluate
from app.engines.eda.worker import dashboard
from app.engines.tabular.sources import Invalid


@pytest.fixture
def data():
    return pd.DataFrame(
        {
            "a": [1, 2, 3, 4, 5, 6],
            "b": [2, 4, 6, 8, 10, 12],
            "group": ["A"] * 3 + ["B"] * 3,
            "when": pd.to_datetime(["2024-02-01", "2024-01-05", "2024-01-12"] * 2),
            "choice": ["t", "t", "f", "f", "f", "t"],
        }
    )


@pytest.mark.parametrize(
    "kind",
    [
        "histogram",
        "bar",
        "line",
        "area",
        "scatter",
        "bubble",
        "violin",
        "box",
        "pie",
        "heatmap",
        "pair",
        "missing",
    ],
)
def test_all_charts(data, kind):
    chart = Chart(kind=kind, x="a", y="b", size="b", columns=["a", "b"])
    result = render(data, chart)
    assert result["series"] and result["rows"] == 6
    json.dumps(result, allow_nan=False)
    if kind == "histogram":
        assert sum(result["series"][0]["y"]) == 6
    elif kind == "heatmap":
        assert result["series"][0]["z"][1][0] == pytest.approx(1)
    elif kind == "bubble":
        assert result["series"][0]["sizes"] == data.b.tolist()


def test_summary_recommendations_and_empty(data):
    data.loc[0, "choice"] = None
    s = summary(data.a)
    assert s["mean"] == 3.5 and s["quantiles"] == pytest.approx(
        [1, 1.25, 2.25, 3.5, 4.75, 5.75, 6]
    )
    assert s["std"] == pytest.approx(3.5**0.5)
    result = dashboard(data, [])
    assert {"line", "bar", "missing", "histogram", "heatmap", "scatter"} == {
        c["config"]["kind"] for c in result["automatic"]
    }
    assert dashboard(data.iloc[:0], [])["automatic"] == []
    nulls = pd.DataFrame({"empty": [None] * 5})
    assert dashboard(nulls, [])["automatic"][0]["config"]["kind"] == "missing"


def test_group_trend_filters_and_crosstab(data):
    view = filtered(
        data,
        [
            Filter(column="b", op="gt", value="2"),
            Filter(column="group", op="contains", value="B"),
        ],
    )
    result = render(
        view, Chart(kind="line", x="when", y="a", period="month", aggregation="mean")
    )
    assert result["series"][0]["y"] == [5.5, 4]
    grouped = render(data, Chart(kind="bar", color="choice", x="group"))
    assert grouped["series"][0]["y"] == [2, 1]
    assert (
        render(
            data,
            Chart(
                kind="bar", x="group", filters=[Filter(column="a", op="lt", value="4")]
            ),
        )["rows"]
        == 3
    )


def test_sampling_caps_counts_and_rank():
    data = pd.DataFrame({"x": range(13000), "y": np.arange(13000) ** 2})
    for kind, cap in (
        ("scatter", 1200),
        ("pair", 350),
        ("missing", 200),
        ("bar", 30),
        ("line", 300),
    ):
        result = render(data, Chart(kind=kind, x="x", y="y"))
        assert result["notes"]
        assert len(result["series"][0]["y" if kind == "missing" else "x"]) == cap
    rank = render(data, Chart(kind="heatmap", method="spearman"))
    assert rank["series"][0]["z"][1][0] == pytest.approx(1)
    assert rank["series"][0]["counts"][1][0] == 10000
    assert sum(render(data, Chart(kind="histogram", x="x"))["series"][0]["y"]) == 13000


def test_group_tests(data):
    welch = evaluate(data, Hypothesis(method="welch", x="a", y="group"))
    assert welch["effect"]["value"] == -3
    assert welch["p"] == pytest.approx(0.0213116411)
    assert [g["n"] for g in welch["groups"]] == [3, 3]
    anova = evaluate(data, Hypothesis(method="anova", x="a", y="group"))
    assert anova["statistic"] == pytest.approx(13.5)
    assert anova["effect"]["value"] == pytest.approx(13.5 / 17.5)
    chi = evaluate(data, Hypothesis(method="chi2", x="group", y="choice"))
    assert chi["effect"]["value"] == pytest.approx(1 / 3) and len(chi["warnings"]) == 2


@pytest.mark.parametrize("method", ["shapiro", "normaltest"])
def test_normality_and_invalid(method):
    data = pd.DataFrame({"n": list(range(6000)) + [None]})
    result = evaluate(data, Hypothesis(method=method, x="n"))
    assert result["n"] == (5000 if method == "shapiro" else 6000)
    assert result["excluded"] == 1 and 0 <= result["p"] <= 1 and result["assumptions"]
    with pytest.raises(Invalid):
        evaluate(data.iloc[:2], Hypothesis(method=method, x="n"))


def test_invalid_columns_and_levels(data):
    for spec in [
        Chart(kind="scatter", x="a", y="group"),
        Chart(kind="missing", columns=["x"]),
        Chart(kind="pair", columns=["a", "a"]),
    ]:
        with pytest.raises(Invalid):
            render(data, spec)
    with pytest.raises(Invalid):
        filtered(data, [Filter(column="a", op="gt", value="oops")])
    with pytest.raises(Invalid):
        evaluate(data, Hypothesis(method="welch", x="a", y="b"))


def test_parquet_decimals_dates_and_boolean(tmp_path):
    from datetime import date
    from decimal import Decimal

    import pyarrow as pa
    import pyarrow.parquet as pq

    from app.engines.eda.worker import execute

    path = tmp_path / "table.parquet"
    pq.write_table(
        pa.table(
            {
                "cost": [Decimal("2.25"), Decimal("1.75")],
                "ordered": [date(2024, 1, 1), date(2024, 1, 2)],
                "paid": [True, False],
            }
        ),
        path,
    )
    result = execute(path, {"action": "board", "body": {}, "charts": []})
    assert result["stats"][0]["mean"] == pytest.approx(2)
    assert result["stats"][1]["kind"] == "date"
    assert result["stats"][2]["kind"] == "category"
    assert "line" in {c["config"]["kind"] for c in result["automatic"]}
    json.dumps(result, allow_nan=False)
