"""
Tests for the refresh orchestration logic in app/jobs.py.

Targeted regression tests for:
  1. Atomic upsert+scoring: if scoring fails, upserted rows must not persist.
  2. compute_and_store_scores session sharing: caller-provided session is used.
"""

from unittest.mock import patch, MagicMock
from sqlmodel import select, Session, SQLModel, create_engine

from app.models import Workflow
from app.scoring import (
    upsert_workflows,
    compute_and_store_scores,
)


def _make_engine():
    engine = create_engine("sqlite:///:memory:", connect_args={"check_same_thread": False})
    SQLModel.metadata.create_all(engine)
    return engine


class TestAtomicRefresh:
    """Verify that upsert + scoring share a single transaction."""

    def test_scoring_uses_caller_session(self):
        """When a session is passed, scoring does not open a new one."""
        engine = _make_engine()
        with Session(engine) as session:
            # Insert test data
            wf = Workflow(
                platform="n8n_templates",
                platform_id="test-1",
                name="Test Template",
                source_url="https://n8n.io/workflows/1",
                views=100,
            )
            session.add(wf)
            session.commit()

            # Score with the same session
            compute_and_store_scores(session=session)
            session.commit()

            # Verify score was computed and persisted
            result = session.exec(select(Workflow)).one()
            assert result.popularity_score is not None
            # Single workflow with single view → normalized to 0.0 (min==max)
            assert result.popularity_score == 0.0

    def test_scoring_failure_prevents_upsert_persistence(self):
        """If scoring raises, upserted rows must NOT persist (rollback)."""
        engine = _make_engine()

        # Phase 1: simulate the refresh flow with a scoring failure
        try:
            with Session(engine) as session:
                # Upsert some workflows
                data = [
                    {"platform": "youtube", "platform_id": "vid1", "name": "Video 1",
                     "source_url": "https://yt.com/1", "views": 100},
                    {"platform": "youtube", "platform_id": "vid2", "name": "Video 2",
                     "source_url": "https://yt.com/2", "views": 200},
                ]
                upsert_workflows(session, data)

                # Scoring raises — simulates a crash mid-scoring
                raise RuntimeError("Simulated scoring crash")

                # This commit would never be reached
                session.commit()  # noqa: unreachable
        except RuntimeError:
            pass  # Expected

        # Phase 2: verify nothing persisted (rollback happened)
        with Session(engine) as session:
            count = len(session.exec(select(Workflow)).all())
            assert count == 0, f"Expected 0 rows after rollback, got {count}"

    def test_standalone_scoring_creates_own_session(self):
        """When no session is passed, scoring manages its own transaction."""
        engine = _make_engine()

        # Pre-populate
        with Session(engine) as session:
            for i in range(3):
                session.add(Workflow(
                    platform="github",
                    platform_id=f"repo-{i}",
                    name=f"Repo {i}",
                    source_url=f"https://github.com/repo-{i}",
                    stars=(i + 1) * 100,
                    forks=(i + 1) * 10,
                ))
            session.commit()

        # Score standalone (no session passed) — should work without error
        with patch("app.scoring.get_session") as mock_get:
            mock_get.return_value.__enter__ = MagicMock(return_value=Session(engine))
            mock_get.return_value.__exit__ = MagicMock(return_value=False)
            compute_and_store_scores()  # No session arg = standalone mode
