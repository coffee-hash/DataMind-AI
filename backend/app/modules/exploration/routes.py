"""Version-bound EDA with project-serialized dashboard mutations."""

from dataclasses import dataclass
from pathlib import Path
from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, Request
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.http import Problem
from app.db.models import Visualization
from app.engines.eda.schema import Chart, Hypothesis, Preview, Scope
from app.modules.auth.security import DB, Active
from app.modules.datasets.ingest import parse, project, slots
from app.modules.datasets.routes import resolve

router = APIRouter(
    prefix="/projects/{project_id}/datasets/{dataset_id}/versions/{version_id}/explore",
    tags=["Exploration"],
)
MAX_CARDS = 12


class Order(BaseModel, extra="forbid"):
    ids: list[UUID] = Field(max_length=MAX_CARDS)


@dataclass
class Dashboard:
    db: Session
    uid: UUID
    pid: UUID
    did: UUID
    vid: UUID
    root: Path

    def source(self, lock=False):
        if lock:
            project(self.db, self.uid, self.pid, lock=True)
        return resolve(self.db, self.uid, self.pid, self.did, self.vid, self.root)[0]

    def items(self):
        return self.db.scalars(
            select(Visualization)
            .where(Visualization.version_id == self.vid)
            .order_by(Visualization.position, Visualization.id)
        ).all()

    def analyze(self, action, body):
        path = self.source()
        charts = (
            [{"id": str(v.id), "config": v.config} for v in self.items()]
            if action == "board"
            else []
        )
        self.db.commit()
        if not slots.acquire(blocking=False):
            raise Problem(429, "busy", "Data workers are busy. Please retry shortly.")
        try:
            return parse(
                path.parent,
                "eda",
                {"action": action, "body": body.model_dump(), "charts": charts},
            )
        finally:
            slots.release()


def context(
    project_id: UUID,
    dataset_id: UUID,
    version_id: UUID,
    db: DB,
    active: Active,
    request: Request,
):
    return Dashboard(
        db,
        active.user_id,
        project_id,
        dataset_id,
        version_id,
        request.app.state.settings.storage_root,
    )


Studio = Annotated[Dashboard, Depends(context)]


@router.post("")
def board(studio: Studio, scope: Scope):
    return studio.analyze("board", scope)


@router.post("/preview")
def preview(studio: Studio, options: Preview):
    return studio.analyze("preview", options)


@router.post("/test")
def hypothesis(studio: Studio, options: Hypothesis):
    return studio.analyze("test", options)


@router.post("/charts", status_code=201)
def save(studio: Studio, chart: Chart):
    studio.analyze("preview", Preview(chart=chart))
    studio.source(lock=True)
    cards = studio.items()
    if len(cards) >= MAX_CARDS:
        raise Problem(
            422, "limit", "Remove a saved chart before adding more than twelve."
        )
    card = Visualization(
        version_id=studio.vid,
        config=chart.model_dump(),
        position=cards[-1].position + 1 if cards else 0,
    )
    studio.db.add(card)
    studio.db.flush()
    result = {"id": card.id}
    studio.db.commit()
    return result


@router.patch("/order")
def reorder(studio: Studio, body: Order):
    studio.source(lock=True)
    cards = {c.id: c for c in studio.items()}
    if len(cards) != len(body.ids) or set(body.ids) != cards.keys():
        raise Problem(
            409, "order", "Dashboard changed. Refresh and reorder all saved cards."
        )
    for i, uid in enumerate(body.ids):
        cards[uid].position = i
    studio.db.commit()
    return body


@router.delete("/charts/{chart_id}", status_code=204)
def remove(studio: Studio, chart_id: UUID):
    studio.source(lock=True)
    card = studio.db.scalar(
        select(Visualization).where(
            Visualization.version_id == studio.vid, Visualization.id == chart_id
        )
    )
    if not card:
        raise Problem(404, "missing", "Chart not found.")
    studio.db.delete(card)
    studio.db.commit()
