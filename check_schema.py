import sqlite3
from app.models import Workflow, CollectorStatus  # Import models FIRST
from app.database import create_db_and_tables

# Force table creation (models must be imported first so SQLModel knows about them)
create_db_and_tables()

conn = sqlite3.connect("app.db")

print("=== All DB objects ===")
rows = conn.execute("SELECT type, name, sql FROM sqlite_master").fetchall()
for typ, name, sql in rows:
    print(f"  [{typ}] {name}")
    if sql:
        print(f"    {sql}")

print(f"\nJournal mode: {conn.execute('PRAGMA journal_mode').fetchone()[0]}")
conn.close()
