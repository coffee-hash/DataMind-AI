import asyncio
import threading
from collections import defaultdict
from uuid import UUID

from fastapi import APIRouter, Request, WebSocket, WebSocketDisconnect
from sqlalchemy import select, update
from sqlalchemy.orm import Session, defer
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
from app.engines.ml.spec import ALGORITHMS, METRICS, Plan, Review
from app.modules.auth.security import DB, Active, current, decode
from app.modules.datasets.routes import resolve

from .jobs import ACTIVE, slot, supervise

router = APIRouter(
    prefix="/projects/{project_id}/datasets/{dataset_id}/versions/{version_id}/training",
    tags=["AutoML"],
)


def snapshot(db, vid, jid, lock=False, details=False):
    q = (
        select(TrainingJob, Experiment)
        .join(Experiment)
        .where(TrainingJob.id == jid, Experiment.version_id == vid)
    )
    record = db.execute(q.with_for_update() if lock else q).first()
    if not record:
        raise Problem(404, "missing", "Training job not found.")
    job, experiment = record
    return serialize_job(
        job, experiment, model_results(db, [job.id], details)[job.id], details
    )


def model_results(db, job_ids, details=False):
    results = defaultdict(dict)
    if not job_ids:
        return results
    for model, metric in db.execute(
        select(TrainedModel, ModelMetric)
        .options(*([] if details else [defer(TrainedModel.report)]))
        .outerjoin(ModelMetric)
        .where(TrainedModel.job_id.in_(job_ids))
        .order_by(TrainedModel.created_at)
    ):
        row = results[model.job_id].setdefault(
            model.id,
            {
                "id": str(model.id),
                "algorithm": model.algorithm,
                "error": model.error,
                "duration": model.duration,
            },
        )
        if details and model.report:
            row["report"] = model.report
        if metric:
            row[metric.phase] = metric.value
    return results


def serialize_job(job, experiment, results, details=False):
    return {
        "id": str(job.id),
        "created": job.created_at.isoformat(),
        "state": job.state,
        "stage": job.stage,
        "progress": job.progress,
        "epochs": job.epochs or [],
        "duration": job.duration,
        "config": experiment.config,
        "selected": str(job.selected_model) if job.selected_model else None,
        "trials": job.trials or [] if details else [],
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
    jobs = db.execute(
        select(TrainingJob, Experiment)
        .options(defer(TrainingJob.trials))
        .join(Experiment)
        .where(Experiment.version_id == version_id)
        .order_by(TrainingJob.created_at.desc())
        .limit(30)
    ).all()
    results = model_results(db, [job.id for job, _ in jobs])
    recipes = db.scalars(select(Recipe).where(Recipe.version_id == version_id))
    return {
        "algorithms": ALGORITHMS,
        "metrics": METRICS,
        "jobs": [serialize_job(job, exp, results[job.id]) for job, exp in jobs],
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
    return launch(project_id, dataset_id, version_id, plan, request, db, active)


@router.post("/{job_id}/evaluate", status_code=202)
def evaluate_job(
    project_id: UUID,
    dataset_id: UUID,
    version_id: UUID,
    job_id: UUID,
    review: Review,
    request: Request,
    db: DB,
    active: Active,
):
    _, version = resolve(
        db,
        active.user_id,
        project_id,
        dataset_id,
        version_id,
        request.app.state.settings.storage_root,
    )
    source = snapshot(db, version_id, job_id)
    cfg = source["config"]
    digest = db.scalar(
        select(Experiment.digest).join(TrainingJob).where(TrainingJob.id == job_id)
    )
    if (
        source["state"] != "completed"
        or cfg.get("network")
        or "review" in cfg
        or digest != version.sha256
    ):
        raise Problem(422, "source", "Choose an unchanged completed Phase 8 run.")
    allowed = {r["algorithm"] for r in source["results"] if not r["error"]}
    if len(set(review.tune)) != len(review.tune) or not set(
        review.tune
    ) <= allowed.intersection(cfg["algorithms"]):
        raise Problem(
            422, "tuning", "Select successful non-baseline models from this run."
        )
    plan = Plan.model_validate({**cfg, "seconds": review.seconds})
    return launch(
        project_id, dataset_id, version_id, plan, request, db, active, job_id, review
    )


@router.post("/{job_id}/select/{model_id}")
def select_model(
    project_id: UUID,
    dataset_id: UUID,
    version_id: UUID,
    job_id: UUID,
    model_id: UUID,
    request: Request,
    db: DB,
    active: Active,
):
    path, _ = resolve(
        db,
        active.user_id,
        project_id,
        dataset_id,
        version_id,
        request.app.state.settings.storage_root,
    )
    source = snapshot(db, version_id, job_id, lock=True)
    if (
        source["state"] != "completed"
        or ("review" not in source["config"] and not source["config"].get("network"))
        or not any(
            r["id"] == str(model_id) and "validation" in r for r in source["results"]
        )
    ):
        raise Problem(
            422,
            "selection",
            "Choose a successful candidate in this completed evaluation.",
        )
    artifact = db.get(TrainedModel, model_id).artifact
    directory = path.parent / str(job_id)
    file = directory / (artifact or "")
    pipeline = directory / "preprocessing.joblib"
    missing_pipeline = artifact == "best.pt" and (
        pipeline.is_symlink() or not pipeline.is_file()
    )
    if (
        missing_pipeline
        or directory.is_symlink()
        or file.parent != directory
        or file.is_symlink()
        or not file.is_file()
    ):
        raise Problem(
            409,
            "artifact",
            "The fitted model file is unavailable. Run evaluation again.",
        )
    db.get(TrainingJob, job_id).selected_model = model_id
    db.commit()
    return snapshot(db, version_id, job_id, details=True)


def launch(
    project_id,
    dataset_id,
    version_id,
    plan,
    request,
    db,
    active,
    source=None,
    review=None,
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
        if review:
            config.update(source_job=str(source), review=review.model_dump(mode="json"))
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
            args=(
                request.app.state.engine,
                job.id,
                path,
                folder,
                config,
                recipe,
                v.sha256,
            ),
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
    return snapshot(db, version_id, job_id, details=True)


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
