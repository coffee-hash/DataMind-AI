"""Bounded worker entry point. Never export a full-data fit for prediction."""

import pandas as pd
import pyarrow as pa
import pyarrow.parquet as pq

from app.engines.tabular.sources import Invalid, headers, shape

from .pipeline import fit_fold, recommend, split
from .schema import Config


def display(value):
    return str(value).replace("\x00", "\\0")[:120]


def preview(frame):
    return {
        "rows": len(frame),
        "missing": int(frame.isna().sum().sum()),
        "columns": list(frame),
        "values": [
            [None if pd.isna(v) else display(v) for v in row]
            for row in frame.head(8).itertuples(index=False, name=None)
        ],
    }


def execute(path, kind, options):
    config = Config.model_validate(options["config"])
    table = pq.ParquetFile(path).read(use_threads=False)
    frame = table.to_pandas(
        types_mapper=lambda t: (
            pd.ArrowDtype(t)
            if pa.types.is_integer(t)
            or pa.types.is_boolean(t)
            or pa.types.is_decimal(t)
            else None
        )
    )
    # Use a simple RangeIndex for alignment across estimators.
    frame = frame.reset_index(drop=True)
    parts = split(frame, config)
    train = parts[0]
    if kind == "suggest":
        return recommend(train, config)
    trained = fit_fold(train, config)
    after = trained.X.copy()
    if config.target:
        if config.target in after:
            raise Invalid("A generated feature collides with the target name.")
        after[config.target] = trained.y
    headers(after.columns)
    shape(*after.shape)
    if kind == "clean":
        if config.mode != "explore":
            raise Invalid(
                "Predictive pipelines can only be fitted on training partitions."
            )
        return pa.Table.from_pandas(after, preserve_index=False)
    for held in parts[1:]:
        frozen = trained.transform(held)
        if len(frozen) != len(held) or list(frozen) != list(trained.X):
            raise Invalid(
                "Held-out transformation changed row count or feature schema."
            )
    return {
        "before": preview(train),
        "after": preview(after),
        "sizes": [len(p) for p in parts],
        "weights": [
            [display(label), weight] for label, weight in trained.weights.items()
        ],
        "labels": [display(c) for c in trained.encoder.classes_]
        if trained.encoder
        else [],
    }
