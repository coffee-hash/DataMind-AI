from pathlib import Path
from typing import Annotated, Literal
from urllib.parse import unquote
from uuid import UUID

from fastapi import APIRouter, Header, Query, Request
from fastapi.responses import FileResponse
from pydantic import BaseModel, Field
from sqlalchemy import delete, select

from app.core.http import Problem
from app.db.models import Dataset, DatasetColumn, DatasetVersion, Report, ReportSource
from app.engines.tabular.generate import SAMPLES
from app.engines.tabular.preview import Filters, preview
from app.modules.auth.security import DB, Active
from app.modules.datasets.ingest import FORMATS, ingest, project, scoped
from app.modules.projects.routes import Name
from app.storage.datasets import delete_tree, location

router = APIRouter(prefix="/projects/{project_id}/datasets", tags=["Datasets"])


class Rename(BaseModel, extra="forbid"):
    name: Name


class Sample(BaseModel, extra="forbid"):
    sample: str = Field(max_length=32)
    name: Name | None = None


class Generator(Rename):
    task: Literal["classification", "regression"] = "classification"
    rows: int = Field(default=1000, ge=10, le=100000)
    features: int = Field(default=8, ge=1, le=100)
    classes: int = Field(default=2, ge=2, le=20)
    missing: float = Field(default=0, ge=0, le=90)
    duplicates: float = Field(default=0, ge=0, le=50)
    outliers: float = Field(default=0, ge=0, le=50)
    imbalance: float = Field(default=0, ge=0, le=95)
    noise: float = Field(default=1, ge=0, le=100)
    seed: int = Field(default=42, ge=0, le=2**32 - 1)


def summary(v):
    return {
        "id": v.id,
        "number": v.number,
        "created_at": v.created_at,
        "source": v.source,
        "filename": v.filename,
        "options": v.options,
        "row_count": v.row_count,
        "column_count": v.column_count,
        "parquet_bytes": v.parquet_bytes,
        "original_bytes": v.original_bytes,
        "sha256": v.sha256,
    }


@router.get("")
def listing(project_id: UUID, request: Request, db: DB, active: Active):
    p = project(db, active.user_id, project_id)
    query = (
        select(Dataset, DatasetVersion)
        .join(DatasetVersion)
        .where(
            Dataset.project_id == project_id, DatasetVersion.number == Dataset.latest
        )
        .order_by(DatasetVersion.created_at.desc())
    )
    return {
        "project": p.name,
        "samples": SAMPLES,
        "limit_mb": request.app.state.settings.upload_limit_mb,
        "items": [
            {"id": d.id, "name": d.name, "latest": summary(v)}
            for d, v in db.execute(query)
        ],
    }


@router.post("/upload")
def upload(
    project_id: UUID,
    request: Request,
    db: DB,
    active: Active,
    x_file_name: Annotated[str, Header(max_length=3072)],
    name: Name | None = None,
    selection: Annotated[str | None, Query(max_length=255)] = None,
    dataset_id: UUID | None = None,
):
    filename = unquote(x_file_name)
    if (
        not filename.isprintable()
        or len(filename) > 255
        or "/" in filename
        or "\\" in filename
        or ":" in filename
    ):
        raise Problem(422, "filename", "Choose a plain filename without a directory.")
    kind = FORMATS.get(Path(filename).suffix[1:].lower())
    if not kind:
        raise Problem(415, "format", "Expected CSV, JSON, XLSX, SQLite or Parquet.")
    if selection is not None and kind not in ("sqlite", "xlsx"):
        raise Problem(
            422, "selection", "Only workbooks and databases support selections."
        )
    return ingest(
        request,
        db,
        active.user_id,
        project_id,
        kind,
        {"selection": selection} if selection else {},
        name or Path(filename).stem.strip()[:100] or "Untitled",
        filename,
        dataset_id,
    )


@router.post("/sample")
def sample(project_id: UUID, data: Sample, request: Request, db: DB, active: Active):
    if data.sample not in SAMPLES:
        raise Problem(422, "sample", "Choose an available dataset.")
    return ingest(
        request,
        db,
        active.user_id,
        project_id,
        "sample",
        {"sample": data.sample},
        data.name or SAMPLES[data.sample],
    )


@router.post("/generate")
def generate(
    project_id: UUID, data: Generator, request: Request, db: DB, active: Active
):
    return ingest(
        request,
        db,
        active.user_id,
        project_id,
        "synthetic",
        data.model_dump(exclude={"name"}),
        data.name,
    )


@router.get("/{dataset_id}")
def details(
    project_id: UUID,
    dataset_id: UUID,
    db: DB,
    active: Active,
    version: UUID | None = None,
):
    project(db, active.user_id, project_id)
    data = scoped(db, project_id, dataset_id)
    versions = db.scalars(
        select(DatasetVersion)
        .where(DatasetVersion.dataset_id == dataset_id)
        .order_by(DatasetVersion.number.desc())
    ).all()
    item = next((v for v in versions if version is None or v.id == version), None)
    if not item:
        raise Problem(404, "missing", "Version not found.")
    columns = (
        db.execute(
            select(DatasetColumn.name, DatasetColumn.dtype, DatasetColumn.null_count)
            .where(DatasetColumn.version_id == item.id)
            .order_by(DatasetColumn.position)
        )
        .mappings()
        .all()
    )
    return {
        "id": data.id,
        "name": data.name,
        "versions": [summary(v) for v in versions],
        "selected": summary(item),
        "columns": [dict(c) for c in columns],
    }


@router.patch("/{dataset_id}")
def rename(project_id: UUID, dataset_id: UUID, data: Rename, db: DB, active: Active):
    project(db, active.user_id, project_id, lock=True)
    item = scoped(db, project_id, dataset_id)
    item.name = data.name
    db.commit()
    return {"name": item.name}


@router.delete("/{dataset_id}", status_code=204)
def remove(
    project_id: UUID, dataset_id: UUID, request: Request, db: DB, active: Active
):
    project(db, active.user_id, project_id, lock=True)
    item = scoped(db, project_id, dataset_id)
    # Remove snapshots containing any version of the deleted dataset.
    affected = (
        select(ReportSource.report_id)
        .join(DatasetVersion)
        .where(DatasetVersion.dataset_id == item.id)
    )
    db.execute(
        delete(Report).where(Report.project_id == project_id, Report.id.in_(affected))
    )
    delete_tree(
        db,
        item,
        request.app.state.settings.storage_root,
        active.user_id,
        project_id,
        dataset_id,
    )


def resolve(db, uid, pid, did, vid, root, original=False):
    project(db, uid, pid)
    scoped(db, pid, did)
    v = db.scalar(
        select(DatasetVersion).where(
            DatasetVersion.id == vid, DatasetVersion.dataset_id == did
        )
    )
    if v is None:
        raise Problem(404, "missing", "Version not found.")
    path = location(root, uid, pid, did, vid) / (
        "original" if original else "data.parquet"
    )
    if path.is_symlink() or not path.is_file():
        raise Problem(404, "missing", "File not found.")
    return path, v


@router.get("/{dataset_id}/versions/{version_id}/rows")
def rows(
    project_id: UUID,
    dataset_id: UUID,
    version_id: UUID,
    params: Annotated[Filters, Query()],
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
    return preview(path, v.column_count, params)


@router.get("/{dataset_id}/versions/{version_id}/download")
def download(
    project_id: UUID,
    dataset_id: UUID,
    version_id: UUID,
    request: Request,
    db: DB,
    active: Active,
    format: Literal["original", "parquet"] = "parquet",
):
    path, v = resolve(
        db,
        active.user_id,
        project_id,
        dataset_id,
        version_id,
        request.app.state.settings.storage_root,
        format == "original",
    )
    return FileResponse(
        path,
        filename=v.filename
        if format == "original"
        else f"{dataset_id}-v{v.number}.parquet",
        media_type="application/octet-stream",
        headers={"X-Content-Type-Options": "nosniff"},
    )
