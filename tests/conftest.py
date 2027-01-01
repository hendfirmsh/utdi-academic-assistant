"""Shared pytest fixtures: isolated test database and API client."""
import os
import sys
import tempfile
from pathlib import Path

import pytest

PROJECT_ROOT = Path(__file__).resolve().parent.parent
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

# Point the application's global engine at a throwaway database BEFORE importing
# core modules, so tests never touch database/academic_assistant.db.
_TEST_DB_DIR = Path(tempfile.mkdtemp(prefix="utdi-assistant-test-"))
os.environ["DATABASE_URL"] = f"sqlite:///{(_TEST_DB_DIR / 'test.db').as_posix()}"
os.environ.setdefault("BROWSER_HEADLESS", "true")


@pytest.fixture()
def temp_engine(tmp_path):
    from sqlalchemy import create_engine, event
    from sqlalchemy.orm import sessionmaker
    from core.database.db import Base
    from core.database import models  # noqa: F401 - registers ORM models

    db_file = tmp_path / "test.db"
    engine = create_engine(
        f"sqlite:///{db_file.as_posix()}",
        connect_args={"check_same_thread": False},
    )

    @event.listens_for(engine, "connect")
    def _fk_pragma(dbapi_connection, connection_record):
        cursor = dbapi_connection.cursor()
        cursor.execute("PRAGMA foreign_keys=ON")
        cursor.close()

    Base.metadata.create_all(bind=engine)
    Session = sessionmaker(autocommit=False, autoflush=False, bind=engine)
    try:
        yield engine, Session
    finally:
        engine.dispose()


@pytest.fixture()
def db_session(temp_engine):
    _engine, Session = temp_engine
    session = Session()
    try:
        yield session
    finally:
        session.close()


@pytest.fixture()
def client(temp_engine):
    from fastapi.testclient import TestClient
    from main import app
    from core.database.db import get_db

    _engine, Session = temp_engine

    def override_get_db():
        session = Session()
        try:
            yield session
        finally:
            session.close()

    app.dependency_overrides[get_db] = override_get_db
    try:
        with TestClient(app) as test_client:
            yield test_client
    finally:
        app.dependency_overrides.clear()
