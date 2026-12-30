from uuid import uuid4

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import event
from sqlalchemy.schema import CreateSchema, DropSchema

from app.core.config import Settings
from app.db.engine import build_engine
from app.db.models import Base
from app.main import create_app


@pytest.fixture()
def client(tmp_path, monkeypatch):
    settings = Settings(storage_root=tmp_path, secure_cookies=False)
    engine = build_engine(settings)
    schema = "test_" + uuid4().hex
    with engine.begin() as conn:
        conn.execute(CreateSchema(schema))
    engine.dispose()

    @event.listens_for(engine, "connect")
    def use_schema(conn, _):
        conn.autocommit = True
        conn.execute(f'SET search_path TO "{schema}"')
        conn.autocommit = False

    monkeypatch.setattr("app.main.build_engine", lambda _: engine)
    try:
        Base.metadata.create_all(engine)
        with TestClient(
            create_app(settings), headers={"origin": "http://localhost:3000"}
        ) as client:
            yield client
    finally:
        with engine.begin() as conn:
            conn.execute(DropSchema(schema, cascade=True))
        engine.dispose()
