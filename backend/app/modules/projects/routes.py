from datetime import datetime
from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Query, Request
from pydantic import BaseModel, StringConstraints, model_validator
from sqlalchemy import select, tuple_
from sqlalchemy.exc import IntegrityError

from app.core.http import Problem
from app.db.models import Project
from app.modules.auth.security import DB, Active
from app.storage.datasets import delete_tree

router = APIRouter(prefix="/projects", tags=["Projects"])
Name = Annotated[
    str,
    StringConstraints(
        strip_whitespace=True, min_length=1, max_length=100, pattern=r"^[^\x00-\x1f]+$"
    ),
]
Description = Annotated[
    str,
    StringConstraints(strip_whitespace=True, max_length=1000, pattern=r"^[^\x00]*$"),
]


class Create(BaseModel, extra="forbid"):
    name: Name
    description: Description = ""


class Edit(BaseModel, extra="forbid"):
    name: Name | None = None
    description: Description | None = None

    @model_validator(mode="after")
    def validate_fields(self):
        if (
            not self.model_fields_set
            or None in self.model_dump(exclude_unset=True).values()
        ):
            raise ValueError("Provide a name or description")
        return self


class View(Create, from_attributes=True):
    id: UUID
    created_at: datetime
    updated_at: datetime


def owned(db, owner, project_id):
    project = db.scalar(
        select(Project).where(Project.owner_id == owner, Project.id == project_id)
    )
    if not project:
        raise Problem(404, "missing", "Project not found.")
    return project


def save(db, project):
    db.add(project)
    try:
        db.commit()
    except IntegrityError as exc:
        raise Problem(
            409, "duplicate_name", "Choose a different project name."
        ) from exc
    return View.model_validate(project)


@router.post("", status_code=201)
def create(data: Create, db: DB, active: Active) -> View:
    return save(db, Project(owner_id=active.user_id, **data.model_dump()))


@router.get("")
def listing(
    db: DB,
    active: Active,
    limit: Annotated[int, Query(ge=1, le=100)] = 25,
    cursor: UUID | None = None,
):
    query = select(Project).where(Project.owner_id == active.user_id)
    if cursor:
        last = owned(db, active.user_id, cursor)
        query = query.where(
            tuple_(Project.created_at, Project.id) < tuple_(last.created_at, last.id)
        )
    rows = db.scalars(
        query.order_by(Project.created_at.desc(), Project.id.desc()).limit(limit + 1)
    ).all()
    return {
        "items": [View.model_validate(row) for row in rows[:limit]],
        "next_cursor": rows[limit - 1].id if len(rows) > limit else None,
    }


@router.get("/{project_id}")
def detail(project_id: UUID, db: DB, active: Active) -> View:
    return View.model_validate(owned(db, active.user_id, project_id))


@router.patch("/{project_id}")
def edit(project_id: UUID, data: Edit, db: DB, active: Active) -> View:
    project = owned(db, active.user_id, project_id)
    for field, value in data.model_dump(exclude_unset=True).items():
        setattr(project, field, value)
    return save(db, project)


@router.delete("/{project_id}", status_code=204)
def remove(project_id: UUID, db: DB, active: Active, request: Request):
    item = owned(db, active.user_id, project_id)
    db.refresh(item, with_for_update=True)
    delete_tree(
        db, item, request.app.state.settings.storage_root, active.user_id, project_id
    )
