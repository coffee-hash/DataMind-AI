from typing import Literal

from fastapi import APIRouter, HTTPException, Request
from pydantic import BaseModel
from sqlalchemy.exc import SQLAlchemyError

from app.db.engine import probe

router = APIRouter(prefix="/health", tags=["Health"])


class Health(BaseModel):
    status: Literal["ok"] = "ok"
    service: Literal["datamind-api"] = "datamind-api"


class DatabaseHealth(BaseModel):
    status: Literal["ok"] = "ok"
    database: Literal["postgresql"] = "postgresql"


@router.get("")
def health() -> Health:
    return Health()


@router.get("/db", responses={503: {"description": "Database unavailable"}})
def database(request: Request) -> DatabaseHealth:
    try:
        if probe(request.app.state.engine):
            return DatabaseHealth()
    except SQLAlchemyError:
        pass
    raise HTTPException(503)
