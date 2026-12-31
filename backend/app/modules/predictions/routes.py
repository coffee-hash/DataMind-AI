import csv
import io
import json
import subprocess
import sys
import tempfile
import threading
import zipfile
from pathlib import Path
from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, Request, Response
from fastapi.responses import StreamingResponse
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.orm import defer
from starlette.background import BackgroundTask

from app.core.http import Problem
from app.db.models import Experiment, Prediction, TrainedModel, TrainingJob
from app.modules.auth.security import DB, Active
from app.modules.datasets.ingest import receive
from app.modules.datasets.routes import resolve
from app.storage.artifacts import verified

router = APIRouter(
    prefix="/projects/{project_id}/datasets/{dataset_id}/versions/{version_id}/predictions",
    tags=["Predictions"],
)
slots = threading.BoundedSemaphore(2)


class Inputs(BaseModel, extra="forbid", allow_inf_nan=False):
    row: dict[str, str | int | float | bool | None] = Field(max_length=256)
    updated: dict[str, str | int | float | bool | None] | None = Field(
        default=None, max_length=256
    )
    feature: str | None = Field(default=None, max_length=255)
    label: str | None = Field(default=None, max_length=2048)


def scope(
    project_id: UUID,
    dataset_id: UUID,
    version_id: UUID,
    request: Request,
    db: DB,
    active: Active,
):
    path, v = resolve(
        db,
        active.user_id,
        project_id,
        dataset_id,
        version_id,
        request.app.state.settings.storage_root,
    )
    return path.parent, v


Scope = Annotated[tuple, Depends(scope)]


def models(v):
    return (
        select(TrainedModel, TrainingJob, Experiment)
        .select_from(TrainedModel)
        .join(TrainingJob, TrainingJob.id == TrainedModel.job_id)
        .join(Experiment, Experiment.id == TrainingJob.experiment_id)
        .where(
            Experiment.version_id == v.id,
            Experiment.digest == v.sha256,
            TrainingJob.state == "completed",
            TrainedModel.error.is_(None),
            TrainedModel.artifact.is_not(None),
        )
        .options(
            defer(TrainedModel.report),
            defer(TrainingJob.epochs),
            defer(TrainingJob.trials),
        )
    )


@router.get("")
def catalog(ctx: Scope, db: DB):
    return {
        "models": [
            {
                "id": m.id,
                "job": j.id,
                "algorithm": m.algorithm,
                "task": e.config["task"],
                "target": e.config["target"],
                "created": j.created_at,
                "selected": j.selected_model == m.id,
                "registered": bool(m.checksums),
            }
            for m, j, e in db.execute(
                models(ctx[1]).order_by(
                    TrainingJob.created_at.desc(), TrainedModel.created_at
                )
            )
        ]
    }


def model_context(model_id: UUID, ctx: Scope, db: DB):
    root, v = ctx
    record = db.execute(models(v).where(TrainedModel.id == model_id)).first()
    if not record:
        raise Problem(404, "missing", "Model not found.")
    m, j, e = record
    if not m.checksums:
        raise Problem(
            409,
            "legacy",
            "This model predates integrity registration. Retrain before prediction.",
        )
    folder = root / str(j.id)
    if folder.is_symlink():
        raise Problem(409, "artifact", "Invalid artifact folder.")
    return {
        "folder": str(folder),
        "artifact": m.artifact,
        "checksums": m.checksums,
        "digest": v.sha256,
    }, {
        "model": str(m.id),
        "algorithm": m.algorithm,
        "version": str(v.id),
        "configuration": e.config,
        "checksums": m.checksums,
    }


Model = Annotated[tuple, Depends(model_context)]


def execute(db, model, mode, **kwargs):
    db.commit()
    if not slots.acquire(False):
        raise Problem(429, "busy", "Prediction workers are busy. Try again shortly.")
    try:
        job = {**model[0], "mode": mode, **kwargs}
        result = subprocess.run(
            [sys.executable, "-m", "app.engines.inference.worker"],
            input=json.dumps(job),
            capture_output=True,
            text=True,
            timeout=75,
            check=True,
            env={
                "OPENBLAS_NUM_THREADS": "1",
                "OMP_NUM_THREADS": "1",
                "MKL_NUM_THREADS": "1",
                "PYTHONUTF8": "1",
            },
        )
        data = json.loads(result.stdout)
        if "error" in data:
            raise Problem(422, "inference", data["error"])
        return data
    except (subprocess.SubprocessError, ValueError) as exc:
        raise Problem(
            422, "worker", "Prediction failed or exceeded local resource limits."
        ) from exc
    finally:
        slots.release()


def summary(record):
    return {
        "id": record.id,
        "created": record.created_at,
        "mode": record.mode,
        "count": record.count,
    }


def preview(record):
    return {**summary(record), **record.result, "rows": record.result["rows"][:50]}


def save(db, model_id, mode, result):
    record = Prediction(
        model_id=model_id, mode=mode, count=len(result["rows"]), result=result
    )
    db.add(record)
    db.flush()
    data = preview(record)
    db.commit()
    return data


@router.get("/{model_id}/schema")
def schema(model: Model, db: DB):
    return execute(db, model, "schema")


@router.post("/{model_id}/run")
def run(model_id: UUID, model: Model, db: DB, inputs: Inputs):
    if inputs.updated is not None:
        raise Problem(422, "inputs", "Use the simulator for a second record.")
    return save(db, model_id, "single", execute(db, model, "single", rows=[inputs.row]))


@router.post("/{model_id}/explain")
def explain(model_id: UUID, model: Model, db: DB, inputs: Inputs):
    rows = [inputs.row]
    if inputs.updated is not None:
        rows.append(inputs.updated)
    mode = "what-if" if len(rows) > 1 else "explain"
    data = execute(
        db, model, mode, rows=rows, feature=inputs.feature, label=inputs.label
    )
    return save(db, model_id, mode, data)


@router.post("/{model_id}/bulk")
def bulk(model_id: UUID, model: Model, request: Request, db: DB):
    if not request.headers.get("x-file-name", "").lower().endswith(".csv"):
        raise Problem(415, "csv", "Upload a UTF-8 CSV file.")
    db.commit()
    with tempfile.TemporaryDirectory(
        dir=request.app.state.settings.storage_root / "tmp"
    ) as tmp:
        path = Path(tmp) / "rows.csv"
        receive(request, path, 1024**2)
        try:
            text = path.read_text(encoding="utf-8-sig")
        except UnicodeError as exc:
            raise Problem(422, "encoding", "CSV must use UTF-8.") from exc
    return save(db, model_id, "bulk", execute(db, model, "bulk", csv=text))


@router.get("/{model_id}/history")
def history(model_id: UUID, model: Model, db: DB):
    records = db.scalars(
        select(Prediction)
        .options(defer(Prediction.result))
        .where(Prediction.model_id == model_id)
        .order_by(Prediction.created_at.desc())
        .limit(50)
    )
    return {"items": [summary(r) for r in records]}


def saved(model_id: UUID, prediction_id: UUID, model: Model, db: DB):
    item = db.scalar(
        select(Prediction).where(
            Prediction.model_id == model_id, Prediction.id == prediction_id
        )
    )
    if not item:
        raise Problem(404, "missing", "Prediction not found.")
    return item


Saved = Annotated[Prediction, Depends(saved)]


@router.get("/{model_id}/history/{prediction_id}")
def read(item: Saved):
    return preview(item)


def safe_cell(value):
    if isinstance(value, str) and value.lstrip().startswith(("=", "+", "-", "@")):
        return "'" + value
    return value


@router.get("/{model_id}/history/{prediction_id}/download")
def download(item: Saved):
    buf = io.StringIO()
    writer = csv.writer(buf)
    first = item.result["rows"][0]
    writer.writerow(
        [
            *["input." + k for k in first["inputs"]],
            "prediction",
            *["probability." + k for k in first["probabilities"] or {}],
        ]
    )
    for row in item.result["rows"]:
        writer.writerow(
            [
                *(safe_cell(v) for v in row["inputs"].values()),
                safe_cell(row["prediction"]),
                *(row["probabilities"] or {}).values(),
            ]
        )
    return Response(
        buf.getvalue(),
        media_type="text/csv",
        headers={"Content-Disposition": "attachment; filename=predictions.csv"},
    )


@router.get("/{model_id}/download")
def export_model(model: Model, db: DB):
    info, metadata = model
    schema = execute(db, model, "schema")
    archive = tempfile.TemporaryFile()  # noqa: SIM115 - response closes after streaming
    try:
        with zipfile.ZipFile(archive, "w") as package:
            for name, data in verified(
                Path(info["folder"]), info["artifact"], info["checksums"]
            ):
                package.writestr(name, data)
            metadata["features"] = [
                {"name": c["name"], "kind": c["kind"]} for c in schema["fields"]
            ]
            metadata["classes"] = schema["classes"]
            metadata["preprocessing"] = schema["recipe"]
            metadata["tuned_parameters"] = schema["parameters"]
            metadata["dataset_sha256"] = info["digest"]
            package.writestr("metadata.json", json.dumps(metadata, indent=2))
        archive.seek(0)
    except (OSError, ValueError) as exc:
        archive.close()
        raise Problem(409, "integrity", "Model files unavailable or changed.") from exc
    return StreamingResponse(
        iter(lambda: archive.read(65536), b""),
        media_type="application/zip",
        headers={"Content-Disposition": "attachment; filename=model.zip"},
        background=BackgroundTask(archive.close),
    )
