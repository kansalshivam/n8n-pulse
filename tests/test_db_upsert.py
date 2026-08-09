"""
Tests for database upsert idempotency.

The upsert logic must ensure that running the cron job multiple times
never creates duplicate rows — it should update existing entries.
"""

from sqlmodel import select

from app.models import Workflow
from app.scoring import upsert_workflow


class TestUpsertIdempotency:
    """Verify that upsert_workflow is truly idempotent."""

    def test_upsert_creates_new_entry(self, test_session):
        """First upsert should create a new row."""
        data = {
            "platform": "youtube",
            "platform_id": "abc123",
            "name": "Test Video",
            "source_url": "https://youtube.com/watch?v=abc123",
            "views": 100,
        }
        upsert_workflow(test_session, data)
        test_session.commit()

        count = len(test_session.exec(select(Workflow)).all())
        assert count == 1

    def test_upsert_updates_existing(self, test_session):
        """Second upsert with same platform_id should UPDATE, not INSERT."""
        data = {
            "platform": "youtube",
            "platform_id": "abc123",
            "name": "Test Video",
            "source_url": "https://youtube.com/watch?v=abc123",
            "views": 100,
        }
        upsert_workflow(test_session, data)
        test_session.commit()

        # Upsert again with updated views
        data["views"] = 500
        upsert_workflow(test_session, data)
        test_session.commit()

        rows = test_session.exec(select(Workflow)).all()
        assert len(rows) == 1  # Still one row, not two
        assert rows[0].views == 500  # Views updated

    def test_upsert_different_platforms(self, test_session):
        """Same platform_id but different platforms should create separate entries."""
        data1 = {
            "platform": "youtube",
            "platform_id": "abc123",
            "name": "YouTube Video",
            "source_url": "https://youtube.com/watch?v=abc123",
        }
        data2 = {
            "platform": "github",
            "platform_id": "abc123",
            "name": "GitHub Repo",
            "source_url": "https://github.com/abc123",
        }
        upsert_workflow(test_session, data1)
        upsert_workflow(test_session, data2)
        test_session.commit()

        count = len(test_session.exec(select(Workflow)).all())
        assert count == 2

    def test_double_upsert_no_duplicates(self, test_session):
        """Running the full refresh twice should not create duplicate rows."""
        entries = [
            {"platform": "n8n_templates", "platform_id": "1", "name": "Template 1", "source_url": "https://n8n.io/1", "views": 100},
            {"platform": "n8n_templates", "platform_id": "2", "name": "Template 2", "source_url": "https://n8n.io/2", "views": 200},
            {"platform": "youtube", "platform_id": "vid1", "name": "Video 1", "source_url": "https://yt.com/1", "views": 300},
        ]

        # First run
        for e in entries:
            upsert_workflow(test_session, e)
        test_session.commit()
        assert len(test_session.exec(select(Workflow)).all()) == 3

        # Second run (same data)
        for e in entries:
            upsert_workflow(test_session, e)
        test_session.commit()
        assert len(test_session.exec(select(Workflow)).all()) == 3  # Still 3, not 6
