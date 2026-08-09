"""
Database engine and session management for SQLite.

Uses SQLModel (SQLAlchemy 2.0 + Pydantic bridge) with SQLite.
check_same_thread=False is required for FastAPI's async model — safe because
we are single-writer (the cron job is the only writer, API is read-only).

WAL (Write-Ahead Logging) mode is enabled for non-blocking concurrent reads
during background cron writes.
"""

from contextlib import contextmanager

from sqlmodel import Session, SQLModel, create_engine, text

from app.config import settings

# SQLite-specific: check_same_thread=False for async FastAPI compatibility
_connect_args = {}
if settings.DATABASE_URL.startswith("sqlite"):
    _connect_args["check_same_thread"] = False

engine = create_engine(
    settings.DATABASE_URL,
    echo=False,
    connect_args=_connect_args,
)

# Enable WAL mode for SQLite — allows concurrent reads during writes
if settings.DATABASE_URL.startswith("sqlite"):
    with engine.connect() as conn:
        conn.execute(text("PRAGMA journal_mode=WAL;"))
        conn.commit()


def create_db_and_tables() -> None:
    """Create all tables defined in SQLModel metadata. Safe to call multiple times."""
    SQLModel.metadata.create_all(engine)


@contextmanager
def get_session():
    """Yield a database session. Use as a context manager:

    with get_session() as session:
        session.exec(...)
    """
    session = Session(engine)
    try:
        yield session
    finally:
        session.close()
