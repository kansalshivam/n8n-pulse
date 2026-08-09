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
    _apply_additive_sqlite_migrations()


def _apply_additive_sqlite_migrations() -> None:
    """Apply safe additive columns for SQLite databases created by earlier releases.

    SQLModel's ``create_all`` intentionally does not alter an existing table.
    These nullable evidence fields are backward-compatible, so adding them here
    preserves existing local datasets without requiring a destructive rebuild.
    """
    if not settings.DATABASE_URL.startswith("sqlite"):
        return

    additions = {
        "trend_interest": "FLOAT",
        "trend_momentum": "FLOAT",
        "source_metadata": "JSON",
    }
    with engine.begin() as conn:
        table_exists = conn.execute(
            text("SELECT 1 FROM sqlite_master WHERE type='table' AND name='workflow'")
        ).first()
        if not table_exists:
            # A caller imported the database module before the SQLModel tables.
            # ``create_all`` had no metadata to create yet; a later startup call
            # after model import will create the table and run this migration.
            return
        columns = {
            row[1]
            for row in conn.execute(text("PRAGMA table_info(workflow)"))
        }
        for name, sql_type in additions.items():
            if name not in columns:
                conn.execute(text(f"ALTER TABLE workflow ADD COLUMN {name} {sql_type}"))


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
