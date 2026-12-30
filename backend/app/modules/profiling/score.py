"""Quality policy. Reweighting and target changes only need stored summaries."""

from typing import Annotated

from pydantic import BaseModel, Field

from app.core.http import Problem

Points = Annotated[int, Field(strict=True, ge=0, le=100)]


class Weights(BaseModel, extra="forbid"):
    missing: Points = 30
    duplicates: Points = 20
    constant: Points = 10
    near_constant: Points = 5
    high_cardinality: Points = 0
    potential_id: Points = 0
    invalid: Points = 15
    variants: Points = 10
    outliers: Points = 5
    correlations: Points = 5
    imbalance: Points = 5


class Options(BaseModel, extra="forbid"):
    target: Annotated[int, Field(strict=True, ge=0)] | None = None
    weights: Weights = Field(default_factory=Weights)


def score(data, options):
    cols = data["columns"]
    rows = data["rows"]
    weights = options.weights.model_dump()
    checks = []

    def add(
        key, title, rule, action, hits, total, unit, affected, reason, sample=False
    ):
        checks.append(
            {
                "key": key,
                "title": title,
                "rule": rule,
                "action": action,
                "hits": hits,
                "total": total,
                "unit": unit,
                "affected": sorted(affected),
                "reason": None if total else reason,
                "sampled": sample and data["sample_size"] < rows,
                "weight": weights[key],
            }
        )

    def flagged(key):
        return [c["index"] for c in cols if c[key]]

    add(
        "missing",
        "Missing values",
        "Null cells across all rows and columns.",
        "Check why values are absent before deciding whether to impute or exclude them.",
        data["missing"],
        rows * len(cols),
        "cells",
        flagged("missing"),
        "No cells.",
    )
    add(
        "duplicates",
        "Duplicate records",
        "Repeated rows after the first identical record, including matching null positions.",
        "Check whether repeated records represent distinct events before removing any.",
        data["duplicates"],
        rows if rows > 1 else 0,
        "rows",
        [],
        "Needs at least two rows.",
    )
    observed = [c for c in cols if c["valid"]]
    text = [c for c in observed if c["dtype"] in ("string", "large_string")]
    add(
        "constant",
        "Constant columns",
        "One distinct non-null value.",
        "Verify the source and consider excluding these columns from modeling.",
        len(flagged("constant")),
        len(observed),
        "observed columns",
        flagged("constant"),
        "No observed values.",
    )
    add(
        "near_constant",
        "Near-constant columns",
        "One value accounts for at least 95% of observed values in a varying column.",
        "Check whether rare values carry useful information.",
        len(flagged("near_constant")),
        sum(c["distinct"] > 1 for c in cols),
        "varying columns",
        flagged("near_constant"),
        "No varying columns.",
    )
    add(
        "high_cardinality",
        "High cardinality",
        "At least 50 distinct labels and at least 50% distinct per observed text entry.",
        "Review encoding choices and check for free text.",
        len(flagged("high_cardinality")),
        len(text),
        "text columns",
        flagged("high_cardinality"),
        "No observed text.",
    )
    candidates = [
        c
        for c in observed
        if c["valid"] >= 10
        and (
            c["dtype"] in ("string", "large_string")
            or c["dtype"].startswith(("int", "uint"))
        )
    ]
    add(
        "potential_id",
        "Possible identifiers",
        "At least 98% distinct per observed entry in integer or text columns with at least 10 observations.",
        "Confirm keys and exclude identifiers that could leak identity into models.",
        len(flagged("potential_id")),
        len(candidates),
        "candidate columns",
        flagged("potential_id"),
        "Needs ten observed integers or strings in a column.",
    )
    inferred = [c for c in text if c["inferred"]]
    add(
        "invalid",
        "Possible type mismatches",
        "Text entries outside a numeric or ISO date pattern shared by at least 80% of five or more observed entries.",
        "Verify expected formats, locale and placeholder values before converting.",
        sum(c["invalid"] for c in inferred),
        sum(c["checked"] for c in inferred),
        "tested entries",
        flagged("invalid"),
        "No dominant numeric or date pattern in text.",
        True,
    )
    add(
        "variants",
        "Inconsistent labels",
        "Distinct labels match after case folding and normalizing whitespace.",
        "Compare label variants with the source terminology before grouping them.",
        len(flagged("variants")),
        len(text),
        "text columns",
        flagged("variants"),
        "No observed text.",
    )
    eligible = [
        c for c in cols if c["numbers"] and c["numbers"]["outliers"] is not None
    ]
    add(
        "outliers",
        "Potential outliers",
        "Values strictly outside Q1 − 1.5 × IQR to Q3 + 1.5 × IQR.",
        "Review units, valid ranges and rare events before filtering extremes.",
        sum(c["numbers"]["outliers"] for c in eligible),
        sum(c["valid"] for c in eligible),
        "numeric entries",
        [c["index"] for c in eligible if c["numbers"]["outliers"]],
        "Needs a varying numeric column with four observations.",
    )
    pairs = data["correlations"]
    add(
        "correlations",
        "Strong correlations",
        f"Absolute Pearson correlation of at least {data['correlation_limit']} with three or more paired observations.",
        "Check for redundant features or information that reveals a future target.",
        len(pairs),
        data["tested_pairs"],
        "pairs",
        {p[k] for p in pairs for k in ("a", "b")},
        "No numeric pair with sufficient shared variation.",
        True,
    )
    target = options.target
    selected = cols[target] if target is not None else None
    applicable = (
        selected and selected["kind"] != "datetime" and 2 <= selected["distinct"] <= 100
    )
    imbalanced = bool(
        applicable and selected["frequencies"][0]["count"] >= 4 * selected["minority"]
    )
    add(
        "imbalance",
        "Class imbalance",
        "Largest observed class is at least four times the smallest. Only select a classification target.",
        "Review class coverage and plan stratified evaluation with per-class metrics.",
        int(imbalanced),
        int(bool(applicable)),
        "targets",
        [target] if imbalanced else [],
        "Select a classification target."
        if selected is None
        else "Needs 2–100 observed classes in a non-temporal column.",
    )

    active_weight = sum(c["weight"] for c in checks if c["total"])
    if not active_weight:
        raise Problem(
            422, "weights", "Give at least one applicable check a positive weight."
        )
    # Allocate hundredths by largest remainder so displayed deductions reconcile.
    amounts = [
        10000 * c["weight"] * c["hits"] / c["total"] / active_weight
        if c["total"]
        else 0
        for c in checks
    ]
    cents = [int(a) for a in amounts]
    order = sorted(
        range(len(checks)), key=lambda i: amounts[i] - cents[i], reverse=True
    )
    total = round(sum(amounts))
    for i in order[: total - sum(cents)]:
        cents[i] += 1
    for check, amount in zip(checks, cents, strict=True):
        check["deduction"] = amount / 100
    return {
        "score": (10000 - total) / 100,
        "active_weight": active_weight,
        "checks": checks,
        "target": target,
        "weights": weights,
        "defaults": Weights().model_dump(),
    }
