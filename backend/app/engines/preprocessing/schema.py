"""Closed, versioned operation vocabulary. No expressions or executable input."""

from typing import Annotated, Literal

from pydantic import BaseModel, Field, StringConstraints, model_validator

Column = Annotated[
    str, StringConstraints(min_length=1, max_length=255, pattern=r"^[^\x00]+$")
]
Operation = Literal[
    "mean",
    "median",
    "mode",
    "constant",
    "knn",
    "forward",
    "backward",
    "drop_rows",
    "drop_columns",
    "one_hot",
    "ordinal",
    "frequency",
    "label",
    "target_encode",
    "standard",
    "minmax",
    "robust",
    "normalize",
    "iqr",
    "zscore",
    "isolation",
    "winsor",
    "clip",
    "polynomial",
    "datetime",
    "bin",
    "log",
    "sqrt",
    "square",
    "absolute",
    "correlation",
    "variance",
    "kbest",
    "rfe",
    "pca",
    "smote",
    "oversample",
    "undersample",
    "class_weight",
]
BALANCE = {"smote", "oversample", "undersample", "class_weight"}
SUPERVISED = BALANCE | {"kbest", "rfe", "label", "target_encode"}
GLOBAL = BALANCE | {"label"}


class Step(BaseModel, extra="forbid", allow_inf_nan=False):
    op: Operation
    columns: list[Column] = Field(default_factory=list, max_length=256)
    enabled: bool = True
    value: str = Field(default="", max_length=256, pattern=r"^[^\x00]*$")
    k: int = Field(default=2, ge=1, le=256)
    threshold: float = Field(default=0, ge=0, le=1e12)
    lower: float = 0
    upper: float = 1

    @model_validator(mode="after")
    def validate_options(self):
        if len(self.columns) != len(set(self.columns)) or (
            self.columns and self.op in GLOBAL
        ):
            raise ValueError("Invalid column selection")
        if not self.enabled:
            return self
        if self.op == "clip" and self.lower > self.upper:
            raise ValueError("Inverted bounds")
        if self.op in {"winsor", "isolation"} and not 0 < self.threshold < 0.5:
            raise ValueError("Use a fraction below one half")
        if self.op == "correlation" and not 0 < self.threshold <= 1:
            raise ValueError("Use a positive correlation threshold")
        if self.op in {"zscore", "iqr"} and not self.threshold:
            raise ValueError("Use a positive threshold")
        if self.op == "polynomial" and self.k not in (2, 3):
            raise ValueError("Use degree two or three")
        if self.op == "bin" and self.k < 2:
            raise ValueError("Use two or more bins")
        return self


class Config(BaseModel, extra="forbid"):
    schema_version: Literal[1] = 1
    mode: Literal["explore", "predict"] = "explore"
    task: Literal["classification", "regression"] = "classification"
    target: Column | None = None
    time: Column | None = None
    group: Column | None = None
    seed: int = Field(default=42, ge=0, le=2**32 - 1)
    steps: list[Step] = Field(default_factory=list, max_length=48)
