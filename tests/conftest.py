from __future__ import annotations

import os

import pytest
from fastapi.testclient import TestClient


@pytest.fixture
def demo_db(tmp_path, monkeypatch):
    db_path = tmp_path / "eduflow-test.db"
    url = f"sqlite:///{db_path}"
    monkeypatch.setenv("DATABASE_URL", url)
    monkeypatch.setenv("APP_NAME", "EduFlow")
    monkeypatch.setenv("BOT_TOKEN", "")
    monkeypatch.setenv("CURRENCY_SYMBOL", "$")
    monkeypatch.setenv("CAMPUS_NAME", "Main Campus")
    monkeypatch.setenv("ENV", "test")

    from app.config import get_settings

    get_settings.cache_clear()

    from app.database import configure_database

    configure_database(url)

    from app.seed import seed

    seed(reset=True)
    yield url
    get_settings.cache_clear()


@pytest.fixture
def client(demo_db):
    from app.main import app

    with TestClient(app) as test_client:
        yield test_client


@pytest.fixture
def db_session(demo_db):
    from app import database

    session = database.SessionLocal()
    try:
        yield session
    finally:
        session.close()


def pytest_configure() -> None:
    os.environ.setdefault("APP_NAME", "EduFlow")
    os.environ.setdefault("BOT_TOKEN", "")
