"""Project-scoped immutable recipes and version-specific previews."""

from typing import Literal
from uuid import UUID

from fastapi import APIRouter, Query, Request
from pydantic import BaseModel
from sqlalchemy import select

from app.core.http import Problem
from app.db.models import Dataset, DatasetVersion, Recipe
from app.engines.preprocessing.schema import Config
from app.modules.auth.security import DB, Active
from app.modules.datasets.ingest import ingest, parse, project, slots
from app.modules.datasets.routes import resolve
from app.modules.projects.routes import Name

router = APIRouter(prefix="/projects/{project_id}/datasets", tags=["Preprocessing"])
BASE = "/{dataset_id}/versions/{version_id}/preprocessing"


class Save(BaseModel, extra="forbid"):
    name: Name
    config: Config


def entry(recipe):
    return {
        "id": recipe.id,
        "name": recipe.name,
        "config": recipe.config,
        "created_at": recipe.created_at,
        "version_id": recipe.version_id,
        "digest": recipe.digest,
    }


@router.get("/recipes/history")
def history(
    project_id: UUID, db: DB, active: Active, offset: int = Query(0, ge=0, le=1000000)
):
    project(db, active.user_id, project_id)
    records = db.execute(
        select(Recipe, Dataset.name, DatasetVersion.number)
        .join(DatasetVersion, DatasetVersion.id == Recipe.version_id)
        .join(Dataset, Dataset.id == DatasetVersion.dataset_id)
        .where(Dataset.project_id == project_id)
        .order_by(Recipe.created_at.desc(), Recipe.id.desc())
        .offset(offset)
        .limit(21)
    ).all()
    return {
        "items": [
            {**entry(recipe), "dataset": name, "number": number}
            for recipe, name, number in records[:20]
        ],
        "more": len(records) > 20,
    }


def run(request, db, uid, pid, did, vid, config, kind):
    path, version = resolve(
        db, uid, pid, did, vid, request.app.state.settings.storage_root
    )
    if config.mode == "predict" and version.source == "clean":
        raise Problem(
            422,
            "lineage",
            "Use an original version for predictive preprocessing. Exploratory outputs may contain full-data statistics.",
        )
    db.commit()
    if not slots.acquire(blocking=False):
        raise Problem(429, "busy", "Local workers are busy. Please retry shortly.")
    try:
        return parse(
            path.parent,
            kind,
            {"config": config.model_dump(), "path": str(path.resolve())},
        )
    finally:
        slots.release()


@router.post(BASE + "/inspect")
def inspect_recipe(
    project_id: UUID,
    dataset_id: UUID,
    version_id: UUID,
    config: Config,
    request: Request,
    db: DB,
    active: Active,
    action: Literal["suggest", "preview"] = "preview",
):
    return run(
        request, db, active.user_id, project_id, dataset_id, version_id, config, action
    )


@router.post(BASE + "/save")
def save(
    project_id: UUID,
    dataset_id: UUID,
    version_id: UUID,
    body: Save,
    request: Request,
    db: DB,
    active: Active,
):
    uid = active.user_id
    stats = run(
        request, db, uid, project_id, dataset_id, version_id, body.config, "preview"
    )
    project(db, uid, project_id, lock=True)
    _, version = resolve(
        db,
        uid,
        project_id,
        dataset_id,
        version_id,
        request.app.state.settings.storage_root,
    )
    recipe = Recipe(
        version_id=version_id,
        digest=version.sha256,
        name=body.name,
        config=body.config.model_dump(),
    )
    db.add(recipe)
    db.flush()
    response = {"recipe": entry(recipe), "comparison": stats}
    db.commit()
    return response


@router.post(BASE + "/apply/{recipe_id}")
def apply(
    project_id: UUID,
    dataset_id: UUID,
    version_id: UUID,
    recipe_id: UUID,
    request: Request,
    db: DB,
    active: Active,
):
    uid = active.user_id
    path, version = resolve(
        db,
        uid,
        project_id,
        dataset_id,
        version_id,
        request.app.state.settings.storage_root,
    )
    recipe = db.scalar(
        select(Recipe).where(Recipe.version_id == version_id, Recipe.id == recipe_id)
    )
    if recipe is None or recipe.digest != version.sha256:
        raise Problem(404, "missing", "Recipe not found for this version.")
    if recipe.config["mode"] != "explore":
        raise Problem(
            422, "lineage", "Only exploratory cleaning produces a downloadable version."
        )
    options = {
        "config": recipe.config,
        "path": str(path.resolve()),
        "lineage": {"parent": str(version_id), "recipe": str(recipe_id)},
    }
    return ingest(
        request, db, uid, project_id, "clean", options, recipe.name, did=dataset_id
    )
