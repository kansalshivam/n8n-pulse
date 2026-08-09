"""
Seed data generator for the n8n Workflow Popularity System.

Run this script ONCE manually to generate seed_data.json, which serves as a
committed fallback dataset. If the live database is empty (first run, all
collectors failed, or quota exhausted), the API endpoints will serve this
data with an X-Data-Source: CACHED_FALLBACK header.

Usage:
    python seed_generator.py
"""

import json
import sys
from pathlib import Path

# Add project root to path
sys.path.insert(0, str(Path(__file__).parent))

from app.database import get_session, create_db_and_tables
from app.models import Workflow
from sqlmodel import select


def generate_seed_data():
    """Export all workflows from the database to seed_data.json."""
    create_db_and_tables()

    with get_session() as session:
        workflows = session.exec(
            select(Workflow).order_by(Workflow.popularity_score.desc())
        ).all()

    if not workflows:
        print("ERROR: No workflows in database. Run a collection first:")
        print("  uvicorn app.main:app &")
        print("  curl -X POST http://localhost:8000/refresh")
        print("  # Wait for collectors to finish, then run this script again.")
        sys.exit(1)

    seed = []
    for w in workflows:
        entry = {
            "workflow": w.name,
            "platform": w.platform,
            "popularity_metrics": {},
            "popularity_score": round(w.popularity_score, 4),
            "country": w.country,
            "country_inferred": w.country_inferred,
            "country_basis": w.country_basis,
            "source_url": w.source_url,
            "description": w.description,
            "last_updated_at": w.last_updated_at.isoformat() if w.last_updated_at else None,
        }
        # Build metrics dict with only non-null fields
        if w.views is not None:
            entry["popularity_metrics"]["views"] = w.views
        if w.likes is not None:
            entry["popularity_metrics"]["likes"] = w.likes
        if w.comments is not None:
            entry["popularity_metrics"]["comments"] = w.comments
        if w.replies is not None:
            entry["popularity_metrics"]["replies"] = w.replies
        if w.contributors is not None:
            entry["popularity_metrics"]["contributors"] = w.contributors
        if w.stars is not None:
            entry["popularity_metrics"]["stars"] = w.stars
        if w.forks is not None:
            entry["popularity_metrics"]["forks"] = w.forks
        if w.like_to_view_ratio is not None:
            entry["popularity_metrics"]["like_to_view_ratio"] = round(w.like_to_view_ratio, 6)
        if w.comment_to_view_ratio is not None:
            entry["popularity_metrics"]["comment_to_view_ratio"] = round(w.comment_to_view_ratio, 6)
        seed.append(entry)

    output_path = Path(__file__).parent / "seed_data.json"
    with open(output_path, "w", encoding="utf-8") as f:
        json.dump(seed, f, indent=2, ensure_ascii=False)

    print(f"Generated seed_data.json with {len(seed)} workflows.")
    print(f"  Path: {output_path}")

    # Print platform breakdown
    platforms = {}
    for s in seed:
        platforms[s["platform"]] = platforms.get(s["platform"], 0) + 1
    for p, c in sorted(platforms.items()):
        print(f"  {p}: {c}")


if __name__ == "__main__":
    generate_seed_data()
