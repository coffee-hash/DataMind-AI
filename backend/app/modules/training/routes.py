import asyncio
import threading
from uuid import UUID

from fastapi import APIRouter, Request, WebSocket, WebSocketDisconnect
from sqlalchemy import select, update
from sqlalchemy.orm import Session
from starlette.concurrency import run_in_threadpool

from app.core.http import Problem
from app.db.models import (
    DatasetColumn,
    Experiment,
    ModelMetric,
    Recipe,
    TrainedModel,
    TrainingJob,
)
from app.engines.ml.spec import ALGORITHMS, METRICS, Plan
from app.modules.auth.security import DB, Active, current, decode
from app.modules.datasets.routes import resolve

from .jobs import ACTIVE, slot, supervise

router = APIRouter(
    prefix="/projects/{project_id}/datasets/{dataset_id}/versions/{version_id}/training",
    tags=["AutoML"],
)


def snapshot(db, vid, jid, lock=False):
    q = (
        select(TrainingJob, Experiment)
        .join(Experiment)
        .where(TrainingJob.id == jid, Experiment.version_id == vid)
    )
    record = db.execute(q.with_for_update() if lock else q).first()
    if not record:
        raise Problem(404, "missing", "Training job not found.")
    job, experiment = record
    results = {}
    for model, metric in db.execute(
        select(TrainedModel, ModelMetric)
        .outerjoin(ModelMetric)
        .where(TrainedModel.job_id == jid)
        .order_by(TrainedModel.created_at)
    ):
        row = results.setdefault(
            model.id,
            {
                "id": str(model.id),
                "algorithm": model.algorithm,
                "error": model.error,
                "duration": model.duration,
            },
        )
        if metric:
            row[metric.phase] = metric.value
    return {
        "id": str(jid),
        "created": job.created_at.isoformat(),
        "state": job.state,
        "stage": job.stage,
        "progress": job.progress,
        "duration": job.duration,
        "config": experiment.config,
        "results": list(results.values()),
    }


@router.get("")
def history(
    project_id: UUID,
    dataset_id: UUID,
    version_id: UUID,
    request: Request,
    db: DB,
    active: Active,
):
    resolve(
        db,
        active.user_id,
        project_id,
        dataset_id,
        version_id,
        request.app.state.settings.storage_root,
    )
    # In single-process mode a free slot means no local supervisor can own
    # an active job. Reconcile interrupted runs within the authorized version.
    if slot.acquire(False):
        try:
            db.execute(
                update(TrainingJob)
                .where(
                    TrainingJob.experiment_id.in_(
                        select(Experiment.id).where(Experiment.version_id == version_id)
                    ),
                    TrainingJob.state.in_(ACTIVE),
                )
                .values(state="failed", stage="Training interrupted. Start a new run.")
            )
            db.commit()
        finally:
            slot.release()
    jobs = db.scalars(
        select(TrainingJob.id)
        .join(Experiment)
        .where(Experiment.version_id == version_id)
        .order_by(TrainingJob.created_at.desc())
        .limit(30)
    )
    recipes = db.scalars(select(Recipe).where(Recipe.version_id == version_id))
    return {
        "algorithms": ALGORITHMS,
        "metrics": METRICS,
        "jobs": [snapshot(db, version_id, j) for j in jobs],
        "recipes": [{"id": r.id, "name": r.name, "config": r.config} for r in recipes],
    }


@router.post("", status_code=202)
def start(
    project_id: UUID,
    dataset_id: UUID,
    version_id: UUID,
    plan: Plan,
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
    names = set(
        db.scalars(
            select(DatasetColumn.name).where(DatasetColumn.version_id == version_id)
        )
    )
    if (
        v.source == "clean"
        or v.row_count < 12
        or not set(plan.features + [c for c in (plan.target, plan.time) if c]) <= names
    ):
        raise Problem(
            422,
            "source",
            "Use an original version with at least 12 rows and valid columns.",
        )
    recipe = {}
    if plan.recipe_id:
        item = db.scalar(
            select(Recipe).where(
                Recipe.id == plan.recipe_id, Recipe.version_id == version_id
            )
        )
        if not item or item.digest != v.sha256:
            raise Problem(404, "missing", "Recipe not found.")
        recipe = item.config
        cluster = plan.task == "clustering"
        if (
            recipe["target"] != plan.target
            or recipe["time"]
            or recipe["group"] in plan.features
            or recipe["mode"] != ("explore" if cluster else "predict")
            or (
                not cluster
                and recipe["task"]
                != ("regression" if plan.task == "regression" else "classification")
            )
            or any(
                s["enabled"] and s["op"] in ("drop_rows", "forward", "backward")
                for s in recipe["steps"]
            )
        ):
            raise Problem(
                422,
                "recipe",
                "Choose a compatible recipe without row removal or ordered fills. Exclude the grouping key.",
            )
    if not slot.acquire(False):
        raise Problem(
            429, "busy", "The local trainer is busy. Retry after it finishes."
        )
    try:
        config = plan.model_dump(mode="json")
        exp = Experiment(version_id=v.id, digest=v.sha256, config=config)
        db.add(exp)
        db.flush()
        job = TrainingJob(
            experiment_id=exp.id, state="queued", progress=0, stage="Queued", duration=0
        )
        db.add(job)
        db.flush()
        folder = path.parent / str(job.id)
        folder.mkdir(mode=0o700)
        result = snapshot(db, v.id, job.id)
        db.commit()
        threading.Thread(
            target=supervise,
            args=(request.app.state.engine, job.id, path, folder, config, recipe),
            daemon=True,
        ).start()
        return result
    except Exception:
        slot.release()
        raise


@router.get("/{job_id}")
def read(
    project_id: UUID,
    dataset_id: UUID,
    version_id: UUID,
    job_id: UUID,
    request: Request,
    db: DB,
    active: Active,
):
    resolve(
        db,
        active.user_id,
        project_id,
        dataset_id,
        version_id,
        request.app.state.settings.storage_root,
    )
    return snapshot(db, version_id, job_id)


@router.post("/{job_id}/cancel")
def cancel(
    project_id: UUID,
    dataset_id: UUID,
    version_id: UUID,
    job_id: UUID,
    request: Request,
    db: DB,
    active: Active,
):
    resolve(
        db,
        active.user_id,
        project_id,
        dataset_id,
        version_id,
        request.app.state.settings.storage_root,
    )
    result = snapshot(db, version_id, job_id, True)
    if result["state"] in ACTIVE:
        db.get(TrainingJob, job_id).state = "cancelling"
        result["state"] = "cancelling"
        db.commit()
    return result


@router.websocket("/{job_id}/events")
async def events(
    websocket: WebSocket,
    project_id: UUID,
    dataset_id: UUID,
    version_id: UUID,
    job_id: UUID,
):
    app = websocket.app
    if websocket.headers.get("origin") not in app.state.settings.cors_origins:
        await websocket.close(code=1008)
        return

    def fetch():
        with Session(app.state.engine) as db:
            websocket.state.identity = decode(websocket)
            user = current(websocket, db)
            resolve(
                db,
                user.user_id,
                project_id,
                dataset_id,
                version_id,
                app.state.settings.storage_root,
            )
            return snapshot(db, version_id, job_id)

    last = None
    try:
        while True:
            data = await run_in_threadpool(fetch)
            if last is None:
                await websocket.accept()
            if data != last:
                await websocket.send_json(data)
            if data["state"] not in ACTIVE:
                await websocket.close()
                return
            last = data
            await asyncio.sleep(0.4)
    except Problem:
        await websocket.close(code=1008)
    except WebSocketDisconnect:
        return
