"""Run trusted fitted predictors with their original ordered raw schema."""

import csv
import hashlib
import io
import math
from pathlib import Path

import joblib
import numpy as np
import pandas as pd
import pyarrow.parquet as pq

from app.engines.ml.engine import forecast, predict
from app.engines.ml.spec import Plan
from app.engines.tabular.sources import Invalid
from app.storage.artifacts import verified


def scalar(v):
    if pd.isna(v):
        return None
    if isinstance(v, np.generic):
        v = v.item()
    if isinstance(v, (bool, int, float, str)):
        return v
    return str(v)


def csv_rows(text):
    stream = csv.reader(io.StringIO(text.lstrip("\ufeff"), newline=""), strict=True)
    header = next(stream, [])
    if not header or len(set(header)) != len(header) or len(header) > 256:
        raise Invalid("Use a CSV header with unique feature names.")
    rows = []
    for i, row in enumerate(stream, 2):
        if len(row) != len(header) or len(rows) >= 1000:
            raise Invalid(
                f"Check CSV row {i}. Use up to 1,000 data rows with matching widths."
            )
        rows.append(dict(zip(header, row, strict=True)))
    if not rows:
        raise Invalid("Include at least one data row.")
    return rows


def field_type(dtype):
    if pd.api.types.is_bool_dtype(dtype):
        return "boolean"
    if pd.api.types.is_integer_dtype(dtype):
        return "integer"
    if pd.api.types.is_numeric_dtype(dtype):
        return "number"
    if pd.api.types.is_datetime64_any_dtype(dtype):
        return "datetime"
    return "text"


def convert(value, kind):
    if value is None or value == "":
        return np.nan
    if len(str(value)) > 2048 or "\x00" in str(value):
        raise ValueError
    if kind == "text":
        return str(value)
    if kind == "datetime":
        stamp = pd.Timestamp(value)
        if pd.isna(stamp):
            raise ValueError
        return stamp
    if kind == "boolean":
        return {"true": True, "1": True, "false": False, "0": False}[str(value).lower()]
    if isinstance(value, bool):
        raise TypeError
    if kind == "integer":
        if isinstance(value, float) and not value.is_integer():
            raise ValueError
        number = int(value)
        if not -(2**63) <= number < 2**64:
            raise ValueError
        return number
    number = float(value)
    if not math.isfinite(number):
        raise ValueError
    return number


def validate(rows, fields):
    if not rows or any(set(row) != set(fields) for row in rows):
        raise Invalid(
            "Supply exactly the listed feature names, including missing fields."
        )
    output = []
    for i, row in enumerate(rows, 1):
        values = {}
        for key, kind in fields.items():
            try:
                values[key] = convert(row[key], kind)
            except (ValueError, TypeError, KeyError, OverflowError) as exc:
                raise Invalid(f"Record {i}, {key}: expected {kind}.") from exc
        output.append(values)
    return pd.DataFrame(output, columns=list(fields))


class Runtime:
    def __init__(self, req):
        folder = Path(req["folder"])
        try:
            files = dict(verified(folder, req["artifact"], req["checksums"]))
        except (ValueError, OSError) as exc:
            raise Invalid(
                "The model failed integrity checks. Retrain the model."
            ) from exc
        neural = "best.pt" in files
        self.bundle = joblib.load(
            io.BytesIO(files.pop("preprocessing.joblib" if neural else req["artifact"]))
        )
        self.plan = p = Plan.model_validate(self.bundle["config"])
        if neural:
            from app.engines.dl.model import restore

            self.bundle["model"] = restore(io.BytesIO(files.pop("best.pt")))
            self.name = p.network.architecture
        else:
            self.name = self.bundle["algorithm"]
        self.model = self.bundle["model"]
        self.encoder = self.bundle.get("encoder")
        self.task = p.task
        if self.task == "forecast":
            self.fields = {"horizon": "integer"}
            self.reference = pd.DataFrame({"horizon": np.arange(1, 17)})
            return
        if self.bundle["inputs"] != p.features:
            raise Invalid("Saved pipeline and training schema disagree.")
        path = folder.parent / "data.parquet"
        if path.is_symlink():
            raise Invalid("Invalid dataset path.")
        with path.open("rb") as stream:
            if hashlib.file_digest(stream, "sha256").hexdigest() != req["digest"]:
                raise Invalid("Training data changed.")
        df = (
            pq.ParquetFile(path)
            .read(
                columns=p.features + ([p.target] if p.target else []), use_threads=False
            )
            .to_pandas()
        )
        self.fields = {c: field_type(df[c].dtype) for c in p.features}
        indices = self.bundle["development"]
        sample = np.random.default_rng(p.seed).choice(
            indices, min(48, len(indices)), replace=False
        )
        self.reference = df.iloc[sample][p.features].reset_index(drop=True)
        self.truth = df.iloc[sample][p.target].to_numpy() if p.target else None

    def schema(self):
        fields = []
        for name, kind in self.fields.items():
            values = self.reference[name].dropna().unique()
            examples = [scalar(x) for x in values[:12]]
            fields.append(
                {
                    "name": name,
                    "kind": kind,
                    "examples": examples,
                    "value": examples[0] if examples else None,
                }
            )
        return {
            "fields": fields,
            "recipe": self.bundle.get("resolved_recipe", {}),
            "parameters": self.bundle.get("params", {}),
            "classes": [str(x) for x in self.encoder.classes_] if self.encoder else [],
        }

    def infer(self, df):
        if self.task == "forecast":
            h = df["horizon"].to_numpy()
            if (
                not np.isfinite(h).all()
                or h.min() < 1
                or h.max() > 365
                or np.any(h != np.floor(h))
            ):
                raise Invalid("Use a forecast horizon from 1 to 365 steps.")
            values = forecast(self.name, self.bundle, int(h.max()))
            return values[h.astype(int) - 1], None
        x, pred = predict(self.name, self.bundle, df, self.plan)
        probabilities = None
        if self.encoder is not None and hasattr(self.model, "predict_proba"):
            probabilities = self.model.predict_proba(x)
        return pred, probabilities

    def records(self, df):
        pred, probs = self.infer(df)
        rows = []
        for i, values in enumerate(df.itertuples(index=False, name=None)):
            inputs = {k: scalar(v) for k, v in zip(self.fields, values, strict=True)}
            distribution = (
                None
                if probs is None
                else {
                    str(label): float(prob)
                    for label, prob in zip(self.encoder.classes_, probs[i], strict=True)
                }
            )
            rows.append(
                {
                    "inputs": inputs,
                    "prediction": scalar(pred[i]),
                    "probabilities": distribution,
                }
            )
        return rows
