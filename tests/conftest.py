"""
Shared test fixtures for the n8n Workflow Popularity System test suite.
"""

import pytest
from sqlmodel import Session, SQLModel, create_engine

from app.models import Workflow, CollectorStatus


@pytest.fixture
def test_engine():
    """Create an in-memory SQLite engine for testing."""
    engine = create_engine("sqlite:///:memory:", connect_args={"check_same_thread": False})
    SQLModel.metadata.create_all(engine)
    return engine


@pytest.fixture
def test_session(test_engine):
    """Provide a clean database session for each test."""
    with Session(test_engine) as session:
        yield session
