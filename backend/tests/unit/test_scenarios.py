"""Local reference datasets exercise the same workers as the application."""

import numpy as np
import pandas as pd
import pytest

from app.engines.ml.engine import partitions, run
from app.engines.ml.spec import Plan
from app.engines.tabular.generate import sample
from app.engines.tabular.preview import Filters, preview


@pytest.mark.parametrize(
    ("source", "task", "algorithm", "metric"),
    [
        ("iris", "multiclass", "Decision tree", "accuracy"),
        ("wine", "multiclass", "Logistic regression", "macro F1"),
        ("diabetes", "regression", "Ridge", "RMSE"),
        ("customers", "clustering", "K-Means", "silhouette"),
        ("sales", "forecast", "Moving average", "MAE"),
    ],
)
def test_reference_workload(source, task, algorithm, metric, tmp_path):
    rng = np.random.default_rng(15)
    if source == "customers":
        center = np.repeat([30, 100, 250], 60)
        frame = pd.DataFrame(
            {"spend": rng.normal(center, 3), "visits": rng.normal(center / 10, 1)}
        )
    elif source == "sales":
        frame = (
            pd.DataFrame(
                {
                    "day": pd.date_range("2025-01-01", periods=120),
                    "target": np.arange(120) + rng.normal(0, 1, 120),
                }
            )
            .sample(frac=1, random_state=15)
            .reset_index(drop=True)
        )
    else:
        frame = sample(source).to_pandas()
    plan = Plan(
        task=task,
        metric=metric,
        algorithms=[algorithm],
        features=[c for c in frame if c not in ("target", "day")],
        target=None if task == "clustering" else "target",
        time="day" if task == "forecast" else None,
        seed=15,
        folds=3,
    )
    dev, test, folds = partitions(frame, plan, {})
    assert not set(dev).intersection(test)
    for train, valid in folds:
        assert not set(train).intersection(valid)
        assert set(train).union(valid) <= set(dev)
        if task == "forecast":
            assert (
                frame.day.iloc[train].max()
                < frame.day.iloc[valid].min()
                <= frame.day.iloc[valid].max()
                < frame.day.iloc[test].min()
            )

    def fit(folder):
        folder.mkdir()
        events = []
        run(frame, plan, {}, folder, events.append)
        scores = {r["algorithm"]: r["validation"] for r in events if "validation" in r}
        assert algorithm in scores and np.isfinite(events[-1]["test"])
        assert len(scores) == (1 if task == "clustering" else 2)
        assert scores[events[-1]["winner"]] == (
            min if metric in ("MAE", "RMSE") else max
        )(scores.values())
        return scores

    assert fit(tmp_path / "first") == pytest.approx(fit(tmp_path / "repeat"))


def test_parquet_pages_preserve_source_order(tmp_path):
    data = pd.DataFrame({"index": range(211), "group": np.arange(211) % 3})
    path = tmp_path / "pages.parquet"
    data.to_parquet(path, index=False, row_group_size=17)
    for sort in (None, 1):
        page = preview(
            path,
            2,
            Filters(offset=31, limit=30, column=1, op="gt", value="0", sort=sort),
        )
        expected = data[data.group > 0]
        if sort:
            expected = expected.sort_values("group", kind="stable")
        assert page["total"] == len(expected)
        assert page["rows"] == list(
            expected.iloc[31:61].astype(str).itertuples(index=False, name=None)
        )
