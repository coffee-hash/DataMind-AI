"""Validated, JSON-only visualization specifications."""

from typing import Annotated, Literal

from pydantic import BaseModel, Field, StringConstraints

Name = Annotated[
    str, StringConstraints(min_length=1, max_length=255, pattern=r"^[^\x00]+$")
]


class Filter(BaseModel, extra="forbid"):
    column: Name
    op: Literal["equals", "contains", "gt", "lt", "missing", "present"]
    value: str = Field(default="", max_length=255, pattern=r"^[^\x00]*$")


class Scope(BaseModel, extra="forbid"):
    filters: list[Filter] = Field(default_factory=list, max_length=6)


class Chart(Scope):
    kind: Literal[
        "histogram",
        "bar",
        "line",
        "scatter",
        "box",
        "violin",
        "pie",
        "heatmap",
        "pair",
        "area",
        "bubble",
        "missing",
    ]
    x: Name | None = None
    y: Name | None = None
    color: Name | None = None
    size: Name | None = None
    columns: list[Name] = Field(default_factory=list, max_length=24)
    aggregation: Literal["count", "sum", "mean", "median", "min", "max"] = "count"
    period: Literal["raw", "day", "week", "month", "year"] = "raw"
    method: Literal["pearson", "spearman"] = "pearson"
    title: str = Field(default="", max_length=120, pattern=r"^[^\x00-\x1f]*$")
    width: int = Field(default=720, ge=300, le=1600)
    height: int = Field(default=360, ge=240, le=900)


class Preview(Scope):
    chart: Chart


class Hypothesis(Scope):
    method: Literal["welch", "chi2", "anova", "shapiro", "normaltest"]
    x: Name
    y: Name | None = None
