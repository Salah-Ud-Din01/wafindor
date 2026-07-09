import os

# must be set before the app is imported
os.environ.setdefault("DATABASE_URL", "sqlite://")
os.environ.setdefault("ADMIN_API_KEY", "test-admin-key")

import pytest
from fastapi.testclient import TestClient
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app.db import Base, get_db, make_engine
from app.main import app

ADMIN = {"X-API-Key": "test-admin-key"}


@pytest.fixture
def db_engine():
    url = os.environ["DATABASE_URL"]
    if url.startswith("sqlite"):
        from sqlalchemy import create_engine, event

        engine = create_engine(
            "sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool
        )

        @event.listens_for(engine, "connect")
        def _fk(conn, _):
            conn.execute("PRAGMA foreign_keys=ON")
    else:  # CI runs the tests against real postgres too
        engine = make_engine(url)
    Base.metadata.drop_all(engine)
    Base.metadata.create_all(engine)
    yield engine
    Base.metadata.drop_all(engine)
    engine.dispose()


@pytest.fixture
def client(db_engine):
    TestSession = sessionmaker(bind=db_engine, autoflush=False, expire_on_commit=False)

    def _get_db():
        db = TestSession()
        try:
            yield db
        finally:
            db.close()

    app.dependency_overrides[get_db] = _get_db
    with TestClient(app) as c:
        yield c
    app.dependency_overrides.clear()


@pytest.fixture
def device(client):
    r = client.post("/devices", json={"name": "Pixel 8", "model": "GKWS6"}, headers=ADMIN)
    assert r.status_code == 201
    body = r.json()
    return {"id": body["id"], "headers": {"X-API-Key": body["api_key"]}}


@pytest.fixture
def session(client, device):
    r = client.post("/sessions", json={"name": "hallway"}, headers=device["headers"])
    assert r.status_code == 201
    return r.json()
