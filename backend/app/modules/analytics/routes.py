import csv
import io
import json
import subprocess
import sys
import threading
from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, Request, Response
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.orm import defer

from app.core.csv import safe_cell
from app.core.http import Problem
from app.db.models import DatasetColumn, QueryRun, SavedQuery
from app.modules.auth.security import DB, Active
from app.modules.datasets.routes import resolve

from .generation import offline, ollama

router = APIRouter(
    prefix="/projects/{project_id}/datasets/{dataset_id}/versions/{version_id}/analytics",
    tags=["SQL Playground"],
)
slots = threading.BoundedSemaphore(2)


class Statement(BaseModel, extra="forbid", str_strip_whitespace=True):
    sql: str = Field(min_length=1, max_length=24000)


class Bookmark(Statement):
    name: str = Field(min_length=1, max_length=100, pattern=r"^[^\x00]+$")


class Question(BaseModel, extra="forbid", str_strip_whitespace=True):
    question: str = Field(min_length=1, max_length=1000, pattern=r"^[^\x00]+$")


def scope(
    project_id: UUID,
    dataset_id: UUID,
    version_id: UUID,
    request: Request,
    db: DB,
    active: Active,
):
    settings = request.app.state.settings
    path, v = resolve(
        db, active.user_id, project_id, dataset_id, version_id, settings.storage_root
    )
    columns = [
        {"name": c.name, "dtype": c.dtype, "null_count": c.null_count}
        for c in db.scalars(
            select(DatasetColumn)
            .where(DatasetColumn.version_id == v.id)
            .order_by(DatasetColumn.position)
        )
    ]
    return (
        settings,
        version_id,
        columns,
        {
            "path": str(path),
            "digest": v.sha256,
            "columns": [c["name"] for c in columns],
        },
    )


Scope = Annotated[tuple, Depends(scope)]


def execute(ctx, sql, validate=False):
    payload = {**ctx[3], "sql": sql, "validate": validate}
    try:
        proc = subprocess.run(
            [sys.executable, "-m", "app.engines.analytics.worker"],
            input=json.dumps(payload),
            text=True,
            capture_output=True,
            check=True,
            timeout=ctx[0].sql_timeout_seconds,
            env={
                "OMP_NUM_THREADS": "1",
                "OPENBLAS_NUM_THREADS": "1",
                "PYTHONDONTWRITEBYTECODE": "1",
                "PYTHONUTF8": "1",
            },
        )
        result = json.loads(proc.stdout)
    except subprocess.TimeoutExpired as exc:
        raise Problem(408, "timeout", "Query timed out. Simplify the query.") from exc
    except (subprocess.SubprocessError, ValueError) as exc:
        raise Problem(422, "limits", "Query exceeded local worker limits.") from exc
    if "error" in result:
        raise Problem(422, "sql", result["error"])
    return result


def preview(r):
    item = {"id": r.id, "created": r.created_at, "sql": r.sql}
    if isinstance(r, SavedQuery):
        return {**item, "name": r.name}
    return {**item, "question": r.question, "source": r.source}


@router.get("")
def index(ctx: Scope, db: DB):
    runs = (
        select(QueryRun)
        .where(QueryRun.version_id == ctx[1])
        .options(defer(QueryRun.result))
        .order_by(QueryRun.created_at.desc())
        .limit(50)
    )
    saved = (
        select(SavedQuery)
        .where(SavedQuery.version_id == ctx[1])
        .order_by(SavedQuery.created_at.desc())
    )
    return {
        "provider": ctx[0].sql_provider,
        "history": [preview(r) for r in db.scalars(runs)],
        "saved": [preview(r) for r in db.scalars(saved)],
    }


def submit(ctx, db, inputs, validate=False):
    settings, vid, columns, _ = ctx
    db.commit()
    if not slots.acquire(False):
        raise Problem(429, "busy", "Analytics workers are busy. Try again shortly.")
    try:
        question = inputs.question if isinstance(inputs, Question) else None
        source = settings.sql_provider if question else "editor"
        previous = None
        for attempt in range(1, 3):
            if source == "ollama":
                sql = ollama(settings, question, columns, previous)
            elif source == "offline":
                sql = offline(question, columns)
            else:
                sql = inputs.sql
            try:
                data = execute(ctx, sql, validate)
                break
            except Problem as exc:
                if source != "ollama" or attempt == 2 or exc.code != "sql":
                    raise
                previous = {"sql": sql, "reason": exc.message}
        if validate:
            return data
        record = QueryRun(
            version_id=vid,
            question=question,
            sql=data.pop("sql"),
            source=source,
            result={**data, "attempts": attempt},
        )
        db.add(record)
        db.flush()
        output = {**preview(record), **record.result}
        db.commit()
        return output
    finally:
        slots.release()


@router.post("/ask")
def ask(inputs: Question, ctx: Scope, db: DB):
    return submit(ctx, db, inputs)


@router.post("/run")
def run(inputs: Statement, ctx: Scope, db: DB):
    return submit(ctx, db, inputs)


@router.post("/validate")
def validate(inputs: Statement, ctx: Scope, db: DB):
    return submit(ctx, db, inputs, True)


@router.post("/saved")
def bookmark(inputs: Bookmark, ctx: Scope, db: DB):
    checked = submit(ctx, db, inputs, True)
    row = SavedQuery(version_id=ctx[1], name=inputs.name, sql=checked["sql"])
    db.add(row)
    db.flush()
    item = preview(row)
    db.commit()
    return item


def lookup(db, model, vid, uid):
    row = db.scalar(select(model).where(model.version_id == vid, model.id == uid))
    if row is None:
        raise Problem(404, "missing", "Query not found.")
    return row


@router.delete("/saved/{uid}")
def remove(uid: UUID, ctx: Scope, db: DB):
    db.delete(lookup(db, SavedQuery, ctx[1], uid))
    db.commit()
    return {"removed": True}


@router.get("/history/{uid}")
def history(uid: UUID, ctx: Scope, db: DB):
    row = lookup(db, QueryRun, ctx[1], uid)
    return {**preview(row), **row.result}


@router.get("/history/{uid}/download")
def download(uid: UUID, ctx: Scope, db: DB):
    data = lookup(db, QueryRun, ctx[1], uid).result
    buf = io.StringIO()
    writer = csv.writer(buf)
    for row in [data["columns"], *data["rows"]]:
        writer.writerow([safe_cell(value) for value in row])
    return Response(
        buf.getvalue(),
        media_type="text/csv",
        headers={"Content-Disposition": "attachment; filename=query.csv"},
    )
