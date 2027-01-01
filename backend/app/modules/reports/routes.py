import json
import logging
from datetime import UTC, datetime, timedelta
from uuid import UUID

from fastapi import APIRouter, Request, Response
from fastapi.responses import StreamingResponse
from sqlalchemy import delete, select

from app.core.http import Problem
from app.db.models import (
    Dataset,
    DatasetVersion,
    Experiment,
    Report,
    ReportSource,
    TrainedModel,
    TrainingJob,
)
from app.modules.auth.security import DB, Active, current
from app.modules.datasets.ingest import project
from app.modules.exploration.routes import Dashboard, Scope
from app.modules.profiling.routes import Options, profile_version

from .document import SECTIONS, TEMPLATES, Document, Spec
from .exports import formats

router = APIRouter(prefix="/projects/{project_id}/reports", tags=["Reports"])


def versions(pid):
    return (
        select(DatasetVersion, Dataset.name)
        .join(Dataset)
        .where(Dataset.project_id == pid)
        .order_by(DatasetVersion.created_at.desc())
    )


def candidates(pid):
    return (
        select(
            TrainedModel.id,
            TrainedModel.algorithm,
            TrainingJob.id.label("job"),
            Experiment.version_id,
        )
        .select_from(TrainedModel)
        .join(TrainingJob)
        .join(Experiment)
        .join(DatasetVersion)
        .join(Dataset)
        .where(
            Dataset.project_id == pid,
            Experiment.digest == DatasetVersion.sha256,
            TrainingJob.state == "completed",
            TrainedModel.error.is_(None),
        )
        .order_by(TrainingJob.created_at.desc())
    )


@router.get("")
def catalog(project_id: UUID, db: DB, active: Active):
    project(db, active.user_id, project_id)
    history = (
        select(Report.id, Report.title, Report.template, Report.created_at)
        .where(Report.project_id == project_id, Report.saved)
        .order_by(Report.created_at.desc())
    )
    return {
        "templates": TEMPLATES,
        "sections": SECTIONS,
        "versions": [
            {"id": v.id, "name": n, "number": v.number}
            for v, n in db.execute(versions(project_id))
        ],
        "models": db.execute(candidates(project_id)).mappings().all(),
        "history": db.execute(history).mappings().all(),
    }


def emit(event, data):
    return json.dumps({"event": event, "data": data}, allow_nan=False) + "\n"


def payload(report):
    return {"id": str(report.id), "saved": report.saved, "document": report.snapshot}


def sources(db, pid, spec):
    items = db.execute(versions(pid).where(DatasetVersion.id.in_(spec.versions))).all()
    models = db.execute(
        candidates(pid).where(
            TrainedModel.id.in_(spec.models), Experiment.version_id.in_(spec.versions)
        )
    ).all()
    if len(items) != len(spec.versions) or len(models) != len(spec.models):
        raise Problem(404, "source", "Selected versions or models unavailable.")
    return items, models


@router.post("/preview")
def preview(project_id: UUID, spec: Spec, request: Request, db: DB, active: Active):
    uid = active.user_id
    builder = Document(spec, project(db, uid, project_id))
    items, models = sources(db, project_id, spec)
    ids = {str(m.id) for m in models}

    def stream():
        try:
            for i, (v, name) in enumerate(items):
                yield emit(
                    "progress",
                    {
                        "percent": int(i * 90 / len(items)),
                        "stage": f"Profiling {name} · v{v.number}",
                    },
                )
                profile = profile_version(
                    project_id, v.dataset_id, v.id, Options(), request, db, active
                )
                if profile["digest"] != v.sha256:
                    raise Problem(409, "version", "Profile is stale.")
                board = None
                if {"charts", "eda"}.intersection(spec.sections):
                    yield emit(
                        "progress",
                        {
                            "percent": int((i + 0.5) * 90 / len(items)),
                            "stage": "Computing visualizations",
                        },
                    )
                    try:
                        board = Dashboard(
                            db,
                            uid,
                            project_id,
                            v.dataset_id,
                            v.id,
                            request.app.state.settings.storage_root,
                        ).analyze("board", Scope())
                    except Problem as err:
                        if err.status != 422:
                            raise
                builder.dataset(db, name, v, profile["report"], board)
                for job in dict.fromkeys(m.job for m in models if m.version_id == v.id):
                    builder.experiment(db, f"{name} · v{v.number}", v.id, job, ids)
            yield emit("progress", {"percent": 95, "stage": "Preparing preview"})
            doc = builder.finish()
            if not doc["sections"]:
                raise Problem(
                    422,
                    "empty",
                    "No results for those sections. Include an overview or select trained models.",
                )
            if len(json.dumps(doc, allow_nan=False)) > 3_000_000:
                raise Problem(413, "size", "Choose fewer versions, models or sections.")
            current(request, db)
            project(db, uid, project_id, lock=True)
            sources(db, project_id, spec)
            db.execute(
                delete(Report).where(
                    Report.project_id == project_id,
                    ~Report.saved,
                    Report.created_at < datetime.now(UTC) - timedelta(days=1),
                )
            )
            report = Report(
                project_id=project_id,
                title=spec.title,
                template=spec.template,
                snapshot=doc,
            )
            db.add(report)
            db.flush()
            db.add_all(
                ReportSource(report_id=report.id, version_id=vid)
                for vid in spec.versions
            )
            db.commit()
            yield emit("complete", payload(report))
        except Problem as exc:
            db.rollback()
            yield emit("error", exc.message)
        except Exception:
            db.rollback()
            logging.getLogger(__name__).exception("Report generation failed")
            yield emit("error", "Unable to prepare the report.")

    return StreamingResponse(
        stream(),
        media_type="application/x-ndjson",
        headers={"Cache-Control": "no-store"},
    )


def find(db, active, pid, rid, lock=False):
    project(db, active.user_id, pid, lock=lock)
    r = db.scalar(select(Report).where(Report.project_id == pid, Report.id == rid))
    if not r:
        raise Problem(404, "missing", "Report not found.")
    return r


@router.get("/{rid}")
def read(project_id: UUID, rid: UUID, db: DB, active: Active):
    return payload(find(db, active, project_id, rid))


@router.post("/{rid}/save")
def save(project_id: UUID, rid: UUID, db: DB, active: Active):
    r = find(db, active, project_id, rid, True)
    r.saved = True
    db.commit()
    return payload(r)


@router.delete("/{rid}")
def remove(project_id: UUID, rid: UUID, db: DB, active: Active):
    db.delete(find(db, active, project_id, rid, True))
    db.commit()
    return {"deleted": True}


@router.get("/{rid}/download/{ext}")
def download(project_id: UUID, rid: UUID, ext: str, db: DB, active: Active):
    report = find(db, active, project_id, rid)
    if not report.saved or ext not in formats:
        raise Problem(404, "missing", "Saved export unavailable.")
    mime, render = formats[ext]
    doc = report.snapshot
    db.commit()
    return Response(
        render(doc),
        media_type=mime,
        headers={
            "Content-Disposition": f'attachment; filename="report.{ext}"',
            "Cache-Control": "no-store",
            "X-Content-Type-Options": "nosniff",
        },
    )
