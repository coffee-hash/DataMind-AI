"""Prepare bounded plotting data. User input never supplies Plotly code or layout."""

import itertools

import numpy as np
import pandas as pd

from app.engines.tabular.profiling import display, finite
from app.engines.tabular.sources import Invalid

from .statistics import filtered, is_number, require


def labels(series):
    if is_number(series):
        return [finite(float(x)) for x in series]
    return [display(x) for x in series]


def subset(data, limit, notes):
    if len(data) <= limit:
        return data
    notes.append(
        f"Sampled {limit:,} of {len(data):,} rows without replacement (seed 42)."
    )
    return data.sample(limit, random_state=42).sort_index()


def matrix(frame, c, notes):
    numeric = c.kind != "missing"
    limit = {"missing": 24, "heatmap": 16, "pair": 4}[c.kind]
    columns = (
        c.columns
        or [name for name in frame if not numeric or is_number(frame[name])][:limit]
    )
    if (
        len(columns) != len(set(columns))
        or not (2 if numeric else 1) <= len(columns) <= limit
    ):
        raise Invalid(
            f"Choose {'2' if numeric else '1'}–{limit} distinct matrix columns."
        )
    for name in columns:
        require(frame, name, numeric)
    data = frame[columns]
    if c.kind == "missing":
        sample = subset(data, 200, notes)
        return [
            {
                "x": columns,
                "y": [int(i) + 1 for i in sample.index],
                "z": sample.isna().astype(int).values.tolist(),
            }
        ]
    if c.kind == "pair":
        complete = data.dropna()
        if len(complete) < 2:
            raise Invalid("Pair plots need at least two complete rows.")
        notes.append(f"{len(complete):,} complete rows across selected columns.")
        sample = subset(complete, 350, notes)
        return [{"name": name, "x": labels(sample[name])} for name in columns]
    sample = subset(data, 10000, notes).astype(float)
    corr = sample.corr(method=c.method, min_periods=3)
    valid = sample.notna().astype(int)
    sizes = valid.T.dot(valid)
    pairs = [
        (abs(corr.iloc[i, j]), i, j)
        for i in range(len(columns))
        for j in range(i)
        if np.isfinite(corr.iloc[i, j])
    ]
    if pairs:
        _, i, j = max(pairs)
        notes.append(
            f"Largest absolute {c.method.title()} correlation shown: {columns[j]} and {columns[i]}, r = {corr.iloc[i, j]:.3f} (n = {sizes.iloc[i, j]:,}). Association does not establish causation."
        )
    notes.append(
        "Pairwise complete observations. Fewer than three pairs or constant values give a blank cell."
    )
    return [
        {
            "x": columns,
            "y": columns,
            "z": [[finite(v) for v in row] for row in corr.values],
            "counts": sizes.values.tolist(),
        }
    ]


def group_parts(data, c):
    if c.color:
        if data[c.color].nunique() > 12:
            raise Invalid("Limit the color grouping to 12 levels using filters.")
        return [
            (display(key), part)
            for key, part in data.groupby(c.color, sort=False, observed=True)
        ]
    return [("", data)]


def aggregate(data, c, notes):
    if c.period != "raw":
        if is_number(data[c.x]):
            raise Invalid("Choose a date column for calendar grouping.")
        dates = pd.to_datetime(data[c.x], format="mixed", errors="coerce", utc=True)
        if dates.isna().any():
            raise Invalid(
                "Some dates could not be parsed. Filter these rows or choose a different axis."
            )
        freq = {"day": "D", "week": "W", "month": "M", "year": "Y"}[c.period]
        data = data.copy()
        data[c.x] = dates.dt.tz_localize(None).dt.to_period(freq).dt.start_time
    series = []
    for name, part in group_parts(data, c):
        if c.aggregation != "count":
            part = part.copy()
            # Avoid integer wraparound on group sums without recasting the grouping key.
            by_values = (
                part[c.y].astype(float).groupby(part[c.x], sort=True, observed=True)
            )
        by = part.groupby(c.x, sort=True, observed=True)
        result = by.size() if c.aggregation == "count" else by_values.agg(c.aggregation)
        limit = 30 if c.kind in {"bar", "pie"} else 300
        if c.kind == "pie" and ((result < 0).any() or result.sum() <= 0):
            raise Invalid("Pie slices need nonnegative values with a positive total.")
        if len(result) > limit:
            if c.kind == "pie":
                raise Invalid(
                    "A pie chart supports up to 30 slices. Filter or use a bar chart."
                )
            if c.kind == "bar":
                result = result.nlargest(limit)
                notes.append(f"Showing the largest {limit} aggregates per series.")
            else:
                result = result.iloc[np.linspace(0, len(result) - 1, limit, dtype=int)]
                notes.append(f"Showing {limit} evenly spaced groups per long series.")
        if not np.isfinite(result.to_numpy(dtype=float)).all():
            raise Invalid("Aggregation overflow. Reduce the numeric range.")
        series.append(
            {
                "name": name,
                "x": labels(result.index.to_series()),
                "y": labels(result),
                "counts": [int(x) for x in by.size().reindex(result.index)],
            }
        )
    return series


def plot(frame, c, notes):
    if c.kind in {"heatmap", "missing", "pair"}:
        return matrix(frame, c, notes)
    require(frame, c.x, c.kind in {"histogram", "box", "violin", "scatter", "bubble"})
    axes = [c.x]
    agg = c.kind in {"bar", "pie", "area", "line"}
    if c.kind in {"scatter", "bubble"} or agg and c.aggregation != "count":
        require(frame, c.y, True)
        axes.append(c.y)
    if c.kind == "bubble":
        require(frame, c.size, True)
        axes.append(c.size)
    if c.color:
        require(frame, c.color)
        if c.kind == "pie" or c.color == c.x:
            raise Invalid("Choose a separate color column for a compatible chart.")
        axes.append(c.color)
    data = frame[list(dict.fromkeys(axes))].dropna()
    if data.empty:
        raise Invalid("No complete observations for this chart.")
    if len(data) < len(frame):
        notes.append(
            f"{len(data):,} complete rows used. Missing plot values were excluded."
        )
    if agg:
        return aggregate(data, c, notes)
    if c.kind == "bubble" and ((data[c.size] < 0).any() or data[c.size].max() == 0):
        raise Invalid(
            "Bubble sizes must be nonnegative with at least one positive value."
        )
    if c.color and data[c.color].nunique() > 12:
        raise Invalid("Choose a color grouping with up to 12 levels.")
    series = []
    if c.kind == "histogram":
        values = data[c.x].astype(float)
        scale = values.abs().max() or 1
        bins = (
            np.linspace(
                values.min() / scale,
                values.max() / scale,
                min(30, int(np.sqrt(len(data))) + 1) + 1,
            )
            * scale
            if values.nunique() > 1
            else [values.min(), values.max()]
        )
        if not np.isfinite(bins).all():
            raise Invalid("Narrow the numeric range to plot a histogram.")
    else:
        data = subset(data, 1200, notes)
    for name, part in group_parts(data, c):
        item = {"name": name, "x": [] if c.kind == "histogram" else labels(part[c.x])}
        if c.kind == "histogram":
            counts, edges = np.histogram(part[c.x].astype(float), bins=bins)
            item.update(
                x=(edges[:-1] / 2 + edges[1:] / 2).tolist(),
                y=counts.tolist(),
                ranges=[f"{a:.6g} – {b:.6g}" for a, b in itertools.pairwise(edges)],
            )
        elif c.kind in {"scatter", "bubble"}:
            item["y"] = labels(part[c.y])
            if c.kind == "bubble":
                item["sizes"] = labels(part[c.size])
        series.append(item)
    return series


def render(frame, chart):
    notes = []
    view = filtered(frame, chart.filters)
    if not len(view):
        raise Invalid("No rows match these filters.")
    series = plot(view, chart, notes)
    return {
        "config": chart.model_dump(),
        "series": series,
        "notes": list(dict.fromkeys(notes)),
        "rows": len(view),
    }
