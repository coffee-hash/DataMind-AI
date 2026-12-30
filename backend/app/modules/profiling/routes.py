from uuid import UUID

from fastapi import APIRouter, Request
from sqlalchemy import select

from app.core.http import Problem
from app.db.models import DatasetProfile
from app.modules.auth.security import DB, Active
from app.modules.datasets.ingest import parse, project, slots
from app.modules.datasets.routes import resolve
from app.modules.profiling.score import Options, Weights, score

router = APIRouter(tags=["Profiling"])
PATH = "/projects/{project_id}/datasets/{dataset_id}/versions/{version_id}/profile"


def saved(db, version_id):
    return db.scalar(
        select(DatasetProfile)
        .where(DatasetProfile.version_id == version_id)
        .execution_options(populate_existing=True)
    )


def response(profile):
    return {
        "version_id": profile.version_id,
        "digest": profile.digest,
        "created_at": profile.created_at,
        "report": profile.report,
    }


@router.get(PATH)
def read(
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
    profile = saved(db, version_id)
    return response(profile) if profile else None


@router.post(PATH)
def profile_version(
    project_id: UUID,
    dataset_id: UUID,
    version_id: UUID,
    options: Options,
    request: Request,
    db: DB,
    active: Active,
):
    uid = active.user_id
    root = request.app.state.settings.storage_root
    path, version = resolve(db, uid, project_id, dataset_id, version_id, root)
    if options.target is not None and options.target >= version.column_count:
        raise Problem(422, "target", "Choose a column in this version.")
    profile = saved(db, version_id)
    if profile and not options.model_fields_set:
        return response(profile)
    db.commit()
    stats = None
    if profile is None:
        if not slots.acquire(blocking=False):
            raise Problem(
                429, "busy", "Local data workers are busy. Try again shortly."
            )
        try:
            stats = parse(path.parent, "profile", {})
        finally:
            slots.release()

    # Recheck ownership and existence after CPU work. Serialize with deletion and
    # concurrent first views without holding a connection during analysis.
    project(db, uid, project_id, lock=True)
    _, version = resolve(db, uid, project_id, dataset_id, version_id, root)
    profile = saved(db, version_id)
    if profile:
        if not options.model_fields_set:
            return response(profile)
        stats = profile.report
        if "weights" not in options.model_fields_set:
            options.weights = Weights.model_validate(stats["weights"])
        if "target" not in options.model_fields_set:
            options.target = stats["target"]
    else:
        profile = DatasetProfile(version_id=version_id, digest=version.sha256)
        db.add(profile)
    profile.report = {**stats, **score(stats, options)}
    db.flush()
    result = response(profile)
    db.commit()
    return result
