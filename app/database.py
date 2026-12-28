from __future__ import annotations

import logging
from collections.abc import Generator

from sqlalchemy import create_engine
from sqlalchemy.engine import Engine
from sqlalchemy.orm import DeclarativeBase, Session, sessionmaker
from sqlalchemy.pool import StaticPool

from app.config import get_settings

logger = logging.getLogger(__name__)

engine: Engine
SessionLocal: sessionmaker[Session]


class Base(DeclarativeBase):
    pass


def _engine_options(database_url: str) -> dict:
    options: dict = {"echo": False, "future": True}
    if database_url.startswith("sqlite"):
        options["connect_args"] = {"check_same_thread": False}
        if database_url in {"sqlite://", "sqlite:///:memory:"}:
            options["poolclass"] = StaticPool
    return options


def configure_database(database_url: str | None = None) -> None:
    """Create (or recreate) the SQLAlchemy engine and session factory."""
    global engine, SessionLocal

    url = database_url or get_settings().database_url
    engine = create_engine(url, **_engine_options(url))
    SessionLocal = sessionmaker(
        bind=engine,
        autoflush=False,
        autocommit=False,
        future=True,
    )
    logger.debug("Database engine configured")


def get_db() -> Generator[Session, None, None]:
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()


def init_db() -> None:
    from app import models  # noqa: F401

    Base.metadata.create_all(bind=engine)


configure_database()
