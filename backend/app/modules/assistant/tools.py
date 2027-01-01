"""The complete capability list. Read-only analysis and reviewable training drafts."""

import re
from dataclasses import dataclass, field

from app.core.http import Problem
from app.engines.ml.spec import Plan
from app.modules.analytics.generation import offline
from app.modules.analytics.routes import execute, slots


@dataclass
class Answer:
    text: str
    keys: list[str] = field(default_factory=list)
    table: dict | None = None
    plan: dict | None = None
    sql: str | None = None


def table(columns, rows, kind=None):
    return {
        "columns": columns,
        "rows": rows,
        "chart": {"kind": kind, "x": 0, "y": 1} if kind and rows else None,
    }


def get_dataset_summary(e):
    rows = [
        [c["name"], c["dtype"], c["semantic"], c["distinct"], c["missing"]]
        for c in e.profile["columns"]
    ]
    return Answer(
        e.docs["dataset"].page_content + " " + e.docs["missing"].page_content,
        ["dataset", "missing"],
        table(["Column", "Type", "Meaning", "Distinct", "Missing"], rows),
    )


def get_column_statistics(e, name):
    col = next((c for c in e.profile["columns"] if c["name"] == name), None)
    if not col:
        return Answer(
            "Which column should I analyze? Choose an exact name from the dataset.",
            ["dataset"],
        )
    numbers = col["numbers"] or {}
    rows = [["Distinct", col["distinct"]], ["Missing", col["missing"]]]
    if numbers:
        rows.extend(
            [[k, numbers[k]] for k in ("mean", "median", "std", "q1", "q3", "outliers")]
        )
    return Answer(
        f"{name} is {col['semantic']} with {col['valid']:,} observed values. "
        + (
            f"Mean {numbers['mean']:.6g}, median {numbers['median']:.6g}."
            if numbers and numbers["mean"] is not None and numbers["median"] is not None
            else "See the observed counts below."
        ),
        ["field" + str(col["index"])],
        table(["Statistic", "Value"], rows),
    )


def get_missing_values(e):
    rows = sorted(
        [[c["name"], c["missing"]] for c in e.profile["columns"]], key=lambda r: -r[1]
    )
    return Answer(
        e.docs["missing"].page_content
        + (
            f" The highest count is {rows[0][1]} in {rows[0][0]}." if rows[0][1] else ""
        ),
        ["missing", "dataset"],
        table(["Field", "Missing"], rows, "bar"),
    )


def get_data_quality_report(e):
    rows = [
        [
            c["title"],
            c["hits"],
            c["unit"],
            "Sample" if c["sampled"] else "Full",
            c["action"],
        ]
        for c in e.profile["checks"]
        if c["hits"]
    ]
    return Answer(
        e.docs["quality"].page_content
        + (". Review flagged values before changing them." if rows else "none."),
        ["quality", "missing"],
        table(["Check", "Count", "Unit", "Scope", "Suggested review"], rows),
    )


def recommend_preprocessing(e):
    rows = []
    for c in e.profile["columns"]:
        if c["missing"]:
            advice = (
                "Investigate why all values are missing."
                if not c["valid"]
                else "Try median imputation."
                if c["numbers"]
                else "Review a missing category or mode imputation."
            )
            rows.append([c["name"], c["missing"], advice])
    advice = (
        "Fit imputation inside each training fold. Check missingness patterns first and exclude the target from feature transformations."
        if rows
        else "No missing cells were found. Avoid unnecessary imputation."
    )
    checks = [
        c["action"] for c in e.profile["checks"] if c["hits"] and c["key"] != "missing"
    ]
    return Answer(
        advice + " " + " ".join(checks[:3]),
        ["missing", "quality"],
        table(["Field", "Missing", "Candidate action"], rows),
    )


def compare_models(e):
    if not e.models:
        return Answer(
            "No completed validation run is available. Train candidates on this version first.",
            ["dataset"],
        )
    metric = e.config["metric"]
    direction = "Lower" if metric in ("MAE", "RMSE") else "Higher"
    rows = [[m["algorithm"], m["validation"], m["duration"]] for m in e.models]
    winners = [r[0] for r in rows if r[1] == rows[0][1]]
    text = f"Latest completed run · {e.config['task']}. Best validation {metric}: {rows[0][1]:.6g} for {', '.join(winners)}. {direction} is better. "
    text += (
        "Only one candidate completed validation."
        if len(rows) == 1
        else "These candidates shared evaluation splits. Check generalization before selection."
    )
    return Answer(
        text,
        ["training", "model0"],
        table(["Candidate", metric, "Seconds"], rows, "bar"),
    )


def get_model_metrics(e, question):
    if not e.models:
        return compare_models(e)
    i = next(
        (
            i
            for i, m in enumerate(e.models)
            if m["algorithm"].casefold() in question.casefold()
        ),
        0,
    )
    model = e.models[i]
    report = model.get("report", {})
    keys = ["training", f"model{i}"]
    text = e.docs[keys[1]].page_content.split(". {")[0]
    metrics = report.get("metrics") or {e.config["metric"]: model["validation"]}
    if "param" in question.lower():
        if not report.get("params"):
            return Answer(
                "No saved hyperparameters for this candidate. Run Evaluation for detailed settings.",
                keys,
            )
        return Answer(
            text,
            keys + [f"params{i}"],
            table(
                ["Parameter", "Value"],
                [[k, str(v)] for k, v in report["params"].items()],
            ),
        )
    curve = report.get("learning")
    if "overfit" in question.lower():
        if not curve or curve[-1][1] is None:
            text += ". No paired training and validation scores were recorded, so overfitting cannot be assessed here."
        else:
            _, train, valid = curve[-1]
            metric = e.config["metric"]
            gap = (train - valid) * (-1 if metric in ("MAE", "RMSE") else 1)
            text += f". Largest recorded learning-curve fit · training {train:.5g}, validation {valid:.5g}, training advantage {gap:+.5g}. "
            text += (
                "This gap can signal overfitting. Compare simpler models and check for leakage across folds."
                if gap > 0
                else "This comparison does not show a training advantage."
            ) + " A single gap cannot identify the cause."
    return Answer(
        text,
        keys,
        table(["Validation metric", "Value"], [[k, v] for k, v in metrics.items()]),
    )


def explain_prediction(e):
    a = e.analysis
    if not a:
        return Answer(
            "No saved explanation exists for this version. Use Model explainability in Predictions first.",
            ["dataset"],
        )
    rows = sorted(
        [[f["name"], f["importance"], f["local"][0]] for f in a["features"]],
        key=lambda row: -row[1],
    )
    return Answer(
        f"Latest saved explanation · {a['method']}. {a['summary']} Mean absolute contributions use {a['sample']} reference examples. Associations cannot prove causation.",
        ["explanation"],
        table(
            ["Feature", "Mean absolute contribution", "Local contribution"], rows, "bar"
        ),
    )


def execute_validated_sql(ctx, question, sql):
    statement = sql or offline(question, ctx[2])
    if not slots.acquire(False):
        raise Problem(429, "busy", "SQL workers are busy.")
    try:
        data = execute(ctx, statement)
    finally:
        slots.release()
    text = data["summary"]
    if data["limited"]:
        text += " Limited to 1,000 rows."
    return Answer(
        text,
        ["dataset"],
        {k: data[k] for k in ("columns", "rows", "chart")},
        sql=data["sql"],
    )


def generate_chart(e, ctx, question, sql, column):
    if not sql and not re.search(r"\b(monthly|by|top|per)\b", question, re.IGNORECASE):
        c = next(
            (item for item in e.profile["columns"] if item["name"] == column), None
        )
        if not c:
            return Answer(
                "Which field should I chart? Name a column or ask for a monthly trend.",
                ["dataset"],
            )
        if c["numbers"]:
            bins = c["numbers"]["histogram"]
            rows = [[f"{b['from']:.5g} – {b['to']:.5g}", b["count"]] for b in bins]
            return Answer(
                f"Distribution of {column} across {c['valid']} observed values.",
                ["field" + str(c["index"])],
                table(["Interval", "Count"], rows, "bar"),
            )
        from app.engines.analytics.policy import quoted

        sql = f"SELECT {quoted(column)}, COUNT(*) AS frequency FROM dataset GROUP BY 1 ORDER BY 2 DESC LIMIT 20"
    return execute_validated_sql(ctx, question, sql)


def request_model_training(e, target):
    cols = e.profile["columns"]
    label = next((c for c in cols if c["name"] == target), None)
    if (
        not label
        or label["missing"]
        or label["distinct"] < 2
        or len(cols) < 2
        or e.profile["rows"] < 12
    ):
        return Answer(
            "Name one complete, varying target in a dataset with at least 12 rows and another feature. No training has started.",
            ["dataset"],
        )
    task = (
        "binary"
        if label["distinct"] == 2
        else "regression"
        if label["numbers"] and label["distinct"] > 10
        else "multiclass"
    )
    if task == "multiclass" and label["distinct"] > 100:
        return Answer(
            "This target has too many categories for the quick training plan. Review it in AutoML Studio.",
            ["dataset"],
        )
    plan = Plan(
        task=task,
        features=[c["name"] for c in cols if c != label],
        target=target,
        algorithms=["Decision tree"],
        metric="RMSE" if task == "regression" else "accuracy",
        seconds=120,
    )
    return Answer(
        "Training proposal only. Review the target, task and features for possible leakage. Confirm to fit a decision tree and baseline, or use AutoML Studio to customize.",
        ["dataset", "field" + str(label["index"])],
        plan=plan.model_dump(mode="json"),
    )


def generate_report(e):
    keys = [
        k
        for k in (
            "project",
            "dataset",
            "missing",
            "quality",
            "correlation",
            "recipe0",
            "chart0",
            "training",
            "model0",
            "explanation",
            "query0",
        )
        if k in e.docs
    ]
    text = "**Project brief · selected dataset version**\n\n" + "\n\n".join(
        f"- {e.docs[k].page_content}" for k in keys
    )
    return Answer(text, keys)


def run_tool(call, e, ctx, question):
    tools = {
        "get_dataset_summary": lambda: get_dataset_summary(e),
        "get_missing_values": lambda: get_missing_values(e),
        "get_column_statistics": lambda: get_column_statistics(e, call.column),
        "get_data_quality_report": lambda: get_data_quality_report(e),
        "recommend_preprocessing": lambda: recommend_preprocessing(e),
        "get_model_metrics": lambda: get_model_metrics(e, question),
        "compare_models": lambda: compare_models(e),
        "explain_prediction": lambda: explain_prediction(e),
        "generate_report": lambda: generate_report(e),
        "generate_chart": lambda: generate_chart(
            e, ctx, question, call.sql, call.column
        ),
        "execute_validated_sql": lambda: execute_validated_sql(ctx, question, call.sql),
        "request_model_training": lambda: request_model_training(e, call.column),
    }
    if call.tool == "lookup_evidence" and call.references:
        return Answer(
            "\n\n".join(e.docs[key].page_content for key in call.references),
            call.references,
        )
    if call.tool not in tools:
        return Answer(
            "I cannot support that request from this version’s evidence. Ask about its columns, quality, models or validated analytics."
        )
    return tools[call.tool]()
