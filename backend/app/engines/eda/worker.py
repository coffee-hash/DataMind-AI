import pandas as pd
import pyarrow as pa
import pyarrow.parquet as pq

from app.engines.tabular.sources import Invalid

from .charts import render
from .schema import Chart, Hypothesis, Preview, Scope
from .statistics import filtered, summary, test_result


def recommendations(stats):
    nums = [s["name"] for s in stats if s["kind"] == "numeric" and s["unique"] > 1]
    dates = [s["name"] for s in stats if s["kind"] == "date" and s["unique"] > 1]
    cats = [
        s["name"]
        for s in stats
        if s["n"] and 1 < s["unique"] <= 12 and s["kind"] == "category"
    ]
    plans = []
    if nums:
        plans.append(
            Chart(kind="histogram", x=nums[0], title=f"Distribution of {nums[0]}"[:120])
        )
    if cats:
        plans.append(
            Chart(
                kind="bar",
                x=cats[0],
                color=cats[1] if len(cats) > 1 else None,
                title=f"Counts by {cats[0]}"[:120],
            )
        )
    if dates:
        plans.append(
            Chart(
                kind="line",
                x=dates[0],
                y=nums[0] if nums else None,
                aggregation="mean" if nums else "count",
                title=f"Trend over {dates[0]}"[:120],
            )
        )
    if len(nums) >= 2:
        plans.append(
            Chart(kind="heatmap", columns=nums[:8], title="Pearson correlations")
        )
        plans.append(
            Chart(
                kind="scatter",
                x=nums[0],
                y=nums[1],
                color=cats[0] if cats else None,
                title=f"{nums[1]} vs {nums[0]}"[:120],
            )
        )
    elif nums and cats:
        plans.append(
            Chart(
                kind="box",
                x=nums[0],
                color=cats[0],
                title=f"{nums[0]} by {cats[0]}"[:120],
            )
        )
    gaps = sorted((s for s in stats if s["missing"]), key=lambda s: -s["missing"])
    if gaps:
        plans.append(
            Chart(
                kind="missing",
                columns=[s["name"] for s in gaps[:24]],
                title="Missing value patterns",
            )
        )
    if not plans:
        first = next((s for s in stats if s["n"]), None)
        if first:
            plans.append(
                Chart(kind="bar", x=first["name"], title="Most frequent values")
            )
    return plans


def dashboard(frame, charts):
    stats = [summary(frame[c]) for c in frame]
    insights = []
    if len(frame):
        most = max(stats, key=lambda s: s["missing"])
        if most["missing"]:
            insights.append(
                f"{most['name']} has {most['missing']:,} missing {'value' if most['missing'] == 1 else 'values'} ({most['missing'] / len(frame):.1%} of rows)."
            )
        num = next((s for s in stats if s.get("quantiles")), None)
        if num:
            q = num["quantiles"]
            insights.append(
                f"{num['name']} has a median of {q[3]:.5g}. Its 25th and 75th percentiles are {q[2]:.5g} and {q[4]:.5g}."
            )
        cat = next(
            (s for s in stats if s["kind"] == "category" and s.get("frequency", 0) > 1),
            None,
        )
        if cat:
            insights.append(
                f"“{cat['mode']}” occurs in {cat['frequency']:,} of {cat['n']:,} observed {cat['name']} values."
            )
        if not insights:
            insights.append(
                f"{stats[0]['name']} has {stats[0]['unique']:,} distinct observed values."
            )

    def card(config):
        try:
            return render(frame, config)
        except Invalid as exc:
            return {
                "config": config.model_dump(),
                "rows": 0,
                "notes": [str(exc)],
                "series": [],
            }

    automatic = [card(c) for c in recommendations(stats)] if len(frame) else []
    return {
        "rows": len(frame),
        "stats": stats,
        "insights": insights,
        "automatic": [c for c in automatic if c["series"]],
        "saved": [
            {"id": item["id"], **card(Chart.model_validate(item["config"]))}
            for item in charts
        ],
    }


def execute(path, options):
    table = pq.ParquetFile(path).read(use_threads=False)
    frame = table.to_pandas(
        date_as_object=False,
        types_mapper=lambda t: (
            pd.ArrowDtype(t)
            if pa.types.is_integer(t)
            or pa.types.is_decimal(t)
            or pa.types.is_boolean(t)
            else None
        ),
    )
    frame = frame.reset_index(drop=True)
    # Recognize complete ISO date columns without parsing arbitrary labels as dates.
    for name in frame:
        if pd.api.types.is_string_dtype(frame[name]) and frame[name].notna().any():
            values = frame[name].dropna()
            if values.str.match(r"^\d{4}-\d\d-\d\d(?:$|[ T])").all():
                parsed = pd.to_datetime(
                    frame[name], format="mixed", errors="coerce", utc=True
                )
                if parsed.count() == len(values):
                    frame[name] = parsed
    action = options["action"]
    model = {"board": Scope, "test": Hypothesis, "preview": Preview}[action]
    req = model.model_validate(options["body"])
    view = filtered(frame, req.filters)
    if action == "test":
        return test_result(view, req)
    if action == "preview":
        return render(view, req.chart)
    return dashboard(view, options["charts"])
