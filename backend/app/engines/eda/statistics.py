"""Numeric summaries and hypothesis tests on the filtered population."""

import math

import numpy as np
import pandas as pd

from app.engines.tabular.profiling import display, finite
from app.engines.tabular.sources import Invalid


def is_number(series):
    return pd.api.types.is_numeric_dtype(series) and not pd.api.types.is_bool_dtype(
        series
    )


def require(frame, column, numeric=False):
    if not column or column not in frame:
        raise Invalid("Choose an existing column for each required field.")
    if numeric and not is_number(frame[column]):
        raise Invalid("Choose a numeric measure.")
    return frame[column]


def filtered(frame, filters):
    for rule in filters:
        series = require(frame, rule.column)
        if rule.op == "missing":
            mask = series.isna()
        elif rule.op == "present":
            mask = series.notna()
        elif rule.op == "contains":
            mask = series.astype("string").str.contains(
                rule.value, regex=False, case=False, na=False
            )
        else:
            value = rule.value
            try:
                if is_number(series):
                    value = pd.to_numeric(value)
                    if not np.isfinite(value):
                        raise ValueError
                elif pd.api.types.is_datetime64_any_dtype(series):
                    value = pd.Timestamp(value)
                    if series.dt.tz and value.tz is None:
                        value = value.tz_localize(series.dt.tz)
                else:
                    series = series.astype("string")
                mask = {"equals": series.eq, "gt": series.gt, "lt": series.lt}[rule.op](
                    value
                ) & series.notna()
            except (ValueError, TypeError, OverflowError) as exc:
                raise Invalid("Use a filter value matching the column type.") from exc
        frame = frame.loc[mask.fillna(False)]
    return frame


def summary(series):
    obs = series.dropna()
    n = len(obs)
    unique = int(obs.nunique())
    kind = (
        "numeric"
        if is_number(series)
        else "date"
        if pd.api.types.is_datetime64_any_dtype(series)
        else "category"
    )
    result = {
        "name": series.name,
        "kind": kind,
        "n": n,
        "unique": unique,
        "missing": len(series) - n,
    }
    if n:
        counts = obs.value_counts()
        result.update(mode=display(counts.index[0]), frequency=int(counts.iloc[0]))
        if kind == "numeric":
            x = obs.astype(float)
            scale = float(x.abs().max()) or 1
            scaled = x / scale
            result.update(
                mean=finite(scaled.mean() * scale),
                std=finite(scaled.std() * scale) if n > 1 else None,
                quantiles=[
                    finite(v * scale)
                    for v in scaled.quantile([0, 0.05, 0.25, 0.5, 0.75, 0.95, 1])
                ],
            )
        if kind == "date":
            result.update(start=display(obs.min()), end=display(obs.max()))
    return result


def test_result(frame, test):
    from scipy import stats

    method = test.method
    normal = method in ("shapiro", "normaltest")
    require(frame, test.x, method != "chi2")
    if not normal:
        require(frame, test.y)
        if test.x == test.y:
            raise Invalid("Choose two different columns.")
    data = frame[[test.x] if normal else [test.x, test.y]].dropna()
    n = len(data)
    group_sizes = []
    effect = None
    warnings = [
        "Exploratory p-values are unadjusted for multiple comparisons. Statistical association alone cannot establish cause."
    ]
    assumptions = ["Independent observations and a representative sample."]
    if normal:
        values = data[test.x].astype(float)
        minimum = 3 if method == "shapiro" else 8
        if n < minimum or values.nunique() < 2:
            raise Invalid(f"Use at least {minimum} nonconstant observations.")
        if method == "shapiro":
            if n > 5000:
                values = values.sample(5000, random_state=42)
                warnings.append(
                    "Shapiro–Wilk uses 5,000 rows sampled without replacement with seed 42."
                )
            statistic, p = stats.shapiro(values)
            label = "Shapiro–Wilk W"
        else:
            statistic, p = stats.normaltest(values)
            label = "D’Agostino–Pearson K²"
            if n < 20:
                warnings.append(
                    "The kurtosis approximation is less reliable below 20 observations."
                )
        assumptions.append(
            "Continuous measurements. The null hypothesis is a normal distribution."
        )
        warnings.append(
            "Small samples may miss deviations and large samples can detect minor ones. No standardized effect size is reported."
        )
        n = len(values)
    elif method == "chi2":
        dims = data.nunique()
        if dims.min() < 2 or dims.max() > 40:
            raise Invalid("Chi-square requires 2–40 observed levels on each axis.")
        counts = pd.crosstab(data[test.x], data[test.y])
        statistic, p, df, expected = stats.chi2_contingency(counts, correction=False)
        label = f"Pearson χ² ({df} df)"
        assumptions.append(
            "Counts in mutually exclusive categories. Expected counts should generally be at least five."
        )
        if (expected < 5).any():
            warnings.append(
                f"{int((expected < 5).sum())} of {expected.size} expected counts are below five. The asymptotic p-value may be unreliable."
            )
        effect = {
            "name": "Cramér’s V",
            "value": math.sqrt(statistic / (n * (min(counts.shape) - 1))),
        }
    else:
        k = data[test.y].nunique()
        if not 2 <= k <= 30 or method == "welch" and k != 2:
            raise Invalid(
                "Welch’s t-test needs exactly two groups. ANOVA supports 2–30 groups."
            )
        groups = []
        for key, part in data.groupby(test.y, sort=False, observed=True):
            values = part[test.x].astype(float).to_numpy()
            if len(values) < 2:
                raise Invalid("Each group needs at least two complete observations.")
            group_sizes.append(
                {"name": display(key), "n": len(values), "mean": finite(values.mean())}
            )
            groups.append(values)
        if not any(np.ptp(g) > 0 for g in groups):
            raise Invalid("The groups have no within-group variation.")
        assumptions.append(
            "Numeric response with approximately normal within-group residuals. Check outliers and skew."
        )
        if method == "welch":
            label = "Welch t · two-sided"
            statistic, p = stats.ttest_ind(*groups, equal_var=False)
            effect = {
                "name": "Mean difference (first − second)",
                "value": float(groups[0].mean() - groups[1].mean()),
            }
            assumptions.append(
                "The null is equal means. Equal variance is unnecessary."
            )
        else:
            label = "One-way ANOVA F"
            statistic, p = stats.f_oneway(*groups)
            mean = data[test.x].astype(float).mean()
            between = sum(len(g) * (g.mean() - mean) ** 2 for g in groups)
            effect = {
                "name": "Eta squared (η²)",
                "value": float(between / sum(((g - mean) ** 2).sum() for g in groups)),
            }
            assumptions.append("Common group variance. The null is equal group means.")
            warnings.append("The omnibus test does not identify which groups differ.")
    if not all(
        np.isfinite(v) for v in (statistic, p, effect["value"] if effect else 0)
    ):
        raise Invalid("The statistic is undefined for these values.")
    return {
        "label": label,
        "statistic": float(statistic),
        "p": float(p),
        "effect": effect,
        "n": n,
        "excluded": len(frame) - len(data),
        "groups": group_sizes,
        "assumptions": assumptions,
        "warnings": warnings,
    }
