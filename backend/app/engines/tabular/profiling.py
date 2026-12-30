"""Read-only column summaries. Column positions, not names, identify features."""

import math
import re
from datetime import datetime

import numpy as np
import pandas as pd
import pyarrow as pa
import pyarrow.compute as pc

SAMPLE_ROWS = 10000
SAMPLE_CELLS = 1000000
SEED = 42
CORRELATION_LIMIT = 0.9


def display(value):
    # Keep large integers and decimals exact in JavaScript and cap report size.
    text = str(value).replace("\x00", "\\0")
    return text if len(text) <= 120 else text[:119] + "…"


def finite(value):
    return float(value) if np.isfinite(value) else None


def number_stats(column):
    x = pc.drop_null(column).cast(pa.float64(), safe=False).to_numpy()
    n = len(x)
    if not n:
        return {}
    # Center on a scaled range to avoid overflow in powers and histogram edges.
    # A power of two preserves representable fence boundaries in binary64.
    exponent = math.frexp(float(np.max(np.abs(x))))[1]
    scale = math.ldexp(1.0, exponent - 1)
    scaled = x / scale
    series = pd.Series(scaled)
    q1, median, q3 = np.quantile(scaled, [0.25, 0.5, 0.75])
    spread = q3 - q1
    lo, hi = q1 - 1.5 * spread, q3 + 1.5 * spread
    varying = bool(scaled.min() != scaled.max())
    edges = np.linspace(scaled.min(), scaled.max(), 13 if varying else 2)
    counts, edges = np.histogram(scaled, bins=edges)
    with np.errstate(over="ignore", invalid="ignore"):
        std = series.std() * scale if n > 1 else None
        return {
            "mean": finite(series.mean() * scale),
            "median": finite(median * scale),
            "q1": finite(q1 * scale),
            "q3": finite(q3 * scale),
            "std": finite(std) if std is not None else None,
            "variance": finite(std * std) if std is not None else None,
            "skewness": finite(series.skew()) if varying and n >= 3 else None,
            "kurtosis": finite(series.kurt()) if varying and n >= 4 else None,
            "outliers": int(((scaled < lo) | (scaled > hi)).sum())
            if n >= 4 and varying
            else None,
            "lower": finite(lo * scale),
            "upper": finite(hi * scale),
            "histogram": [
                {
                    "from": float(edges[i] * scale),
                    "to": float(edges[i + 1] * scale),
                    "count": int(count),
                }
                for i, count in enumerate(counts)
            ],
        }


def looks_like_date(value):
    if not re.match(r"^\d{4}-\d\d-\d\d", value):
        return False
    try:
        datetime.fromisoformat(value)
    except ValueError:
        return False
    return True


def text_signals(column, indices):
    # Probe plausible conversions without assigning types or changing any data.
    values = [s.strip() for s in column.take(indices).drop_null().to_pylist()]
    n = len(values)
    if n < 5:
        return None, None, n
    numeric = sum(
        bool(re.fullmatch(r"[+-]?(?:\d+\.?\d*|\.\d+)(?:[eE][+-]?\d+)?", s))
        for s in values
    )
    dates = sum(looks_like_date(s) for s in values)
    if max(numeric, dates) < n * 0.8:
        return None, None, n
    return ("number" if numeric > dates else "date"), n - max(numeric, dates), n


def variant_groups(dictionary):
    # Distinct original labels that collapse under case and whitespace folding.
    first = {}
    groups = {}
    for scalar in dictionary:
        value = scalar.as_py()
        key = " ".join(value.split()).casefold()
        if key not in first:
            first[key] = value
        elif key not in groups:
            groups[key] = [display(first[key]), display(value)]
    return len(groups), list(groups.values())[:3]


def column_summary(col, name, index, indices):
    typ = col.type
    numeric = (
        pa.types.is_integer(typ)
        or pa.types.is_floating(typ)
        or pa.types.is_decimal(typ)
    )
    temporal = pa.types.is_temporal(typ)
    text = pa.types.is_string(typ) or pa.types.is_large_string(typ)
    kind = "numeric" if numeric else "datetime" if temporal else "categorical"
    if pa.types.is_floating(typ):
        # Arrow dictionary keys otherwise distinguish positive and negative zero.
        col = col.cast(pa.float64())
        col = pc.if_else(pc.equal(col, 0.0), 0.0, col)
    if pa.types.is_null(typ):
        col = col.cast(pa.string())
    enc = pc.dictionary_encode(col)
    codes = pc.fill_null(enc.indices, -1).to_numpy()
    valid = len(col) - col.null_count
    distinct = len(enc.dictionary)
    counts = np.bincount(codes[codes >= 0], minlength=distinct)
    top = np.argsort(-counts, kind="stable")[:8]
    # String casts avoid converting extended date ranges to Python datetime.
    labels = pc.cast(enc.dictionary.take(top), pa.string()).to_pylist() if valid else []
    frequencies = [
        {"value": display(value), "count": int(counts[i])}
        for value, i in zip(labels, top, strict=True)
    ]
    dominant = frequencies[0]["count"] if valid else 0
    ratio = distinct / valid if valid else None
    potential_id = valid >= 10 and ratio >= 0.98 and (text or pa.types.is_integer(typ))
    high = bool(text and distinct >= 50 and ratio >= 0.5)
    semantic = "unobserved" if not valid else "date/time" if temporal else "categorical"
    if numeric and valid:
        semantic = "discrete" if pa.types.is_integer(typ) else "continuous"
    if valid and pa.types.is_boolean(typ):
        semantic = "boolean"
    inferred = invalid = None
    checked = variants = 0
    examples = []
    if text and valid:
        inferred, invalid, checked = text_signals(col, indices)
        variants, examples = variant_groups(enc.dictionary)
        if inferred:
            semantic = inferred + "-like text"
        elif high:
            semantic = "text"
    if potential_id:
        semantic = "possible identifier"
    minimum = maximum = None
    if valid:
        bounds = pc.min_max(col)
        minimum, maximum = [
            display(pc.cast(bounds[k], pa.string()).as_py()) for k in ("min", "max")
        ]
    result = {
        "index": index,
        "name": name,
        "dtype": str(typ),
        "kind": kind,
        "semantic": semantic,
        "missing": col.null_count,
        "valid": valid,
        "distinct": distinct,
        "minority": int(counts.min()) if valid else 0,
        "singletons": int(np.count_nonzero(counts == 1)),
        "cardinality": ratio,
        "minimum": minimum,
        "maximum": maximum,
        "mode": frequencies[0]["value"] if valid else None,
        "mode_ties": int(np.count_nonzero(counts == dominant)),
        "frequencies": frequencies,
        "constant": distinct == 1,
        "near_constant": distinct > 1 and dominant / valid >= 0.95,
        "high_cardinality": high,
        "potential_id": potential_id,
        "inferred": inferred,
        "invalid": invalid,
        "checked": checked,
        "variants": variants,
        "examples": examples,
        "numbers": number_stats(col) if numeric and valid else None,
    }
    return result, codes


def analyze(table):
    rows, width = table.shape
    sample_size = min(rows, SAMPLE_ROWS, SAMPLE_CELLS // width)
    indices = (
        np.sort(np.random.default_rng(SEED).choice(rows, sample_size, replace=False))
        if rows > sample_size
        else np.arange(rows)
    )
    columns = []
    numeric = {}
    matrix = np.empty((rows, width), dtype=np.int32)
    for i, name in enumerate(table.column_names):
        col = table.column(i).combine_chunks()
        summary, matrix[:, i] = column_summary(col, name, i, indices)
        columns.append(summary)
        if summary["kind"] == "numeric" and summary["distinct"] > 1:
            x = (
                col.take(indices)
                .cast(pa.float64(), safe=False)
                .to_numpy(zero_copy_only=False)
            )
            if np.isfinite(x).any():
                numeric[i] = x / (np.nanmax(np.abs(x)) or 1.0)
    # Fixed-width dictionary tuples preserve exact equality, including null positions.
    row_keys = matrix.view(np.dtype((np.void, width * 4))).reshape(-1)
    duplicates = int(rows - len(np.unique(row_keys)))
    corr = pd.DataFrame(numeric).corr(min_periods=3)
    pairs = []
    tested = 0
    for j, b in enumerate(corr.columns):
        for a in corr.columns[:j]:
            r = corr.at[a, b]
            if math.isfinite(r):
                tested += 1
                if abs(r) >= CORRELATION_LIMIT:
                    pairs.append({"a": int(a), "b": int(b), "r": float(r)})
    pairs.sort(key=lambda pair: -abs(pair["r"]))
    missing = sum(c["missing"] for c in columns)
    return {
        "rows": rows,
        "width": width,
        "memory": table.nbytes,
        "missing": missing,
        "missing_percent": 100 * missing / (rows * width),
        "duplicate_percent": 100 * duplicates / rows,
        "duplicates": duplicates,
        "columns": columns,
        "sample_size": sample_size,
        "seed": SEED,
        "types": {
            kind: sum(c["kind"] == kind for c in columns)
            for kind in ("numeric", "categorical", "datetime")
        },
        "correlations": pairs,
        "tested_pairs": tested,
        "correlation_limit": CORRELATION_LIMIT,
    }
