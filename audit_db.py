"""Audit DB constraint verification."""
import sqlite3

conn = sqlite3.connect("app.db")

# Check 1: All indexes on workflow table
cursor = conn.execute("SELECT name, sql FROM sqlite_master WHERE type='index' AND tbl_name='workflow';")
indexes = cursor.fetchall()
print("=== INDEXES ON workflow TABLE ===")
for name, sql in indexes:
    print(f"  {name}: {sql}")

# Check 2: Full table schema - look for UNIQUE constraints
cursor = conn.execute("SELECT sql FROM sqlite_master WHERE type='table' AND name='workflow';")
schema = cursor.fetchone()[0]
print()
print("=== Full workflow schema ===")
print(schema)
print()

if "UNIQUE (platform, platform_id)" in schema:
    print("COMPOSITE unique (platform, platform_id) EXISTS in DB")
elif "UNIQUE (platform_id)" in schema:
    print("WARNING: Only platform_id is unique, NOT composite!")
else:
    print("No explicit UNIQUE constraint found in table DDL")

# Check 3: Test actual constraint behavior
print()
print("=== Testing actual constraint behavior ===")
try:
    conn.execute(
        "INSERT INTO workflow (name, platform, platform_id, source_url, popularity_score, country_inferred, first_seen_at, last_updated_at) "
        "VALUES (?, ?, ?, ?, ?, ?, datetime('now'), datetime('now'))",
        ("Test1", "youtube", "__audit_test__", "http://test", 0.0, 1),
    )
    conn.execute(
        "INSERT INTO workflow (name, platform, platform_id, source_url, popularity_score, country_inferred, first_seen_at, last_updated_at) "
        "VALUES (?, ?, ?, ?, ?, ?, datetime('now'), datetime('now'))",
        ("Test2", "github", "__audit_test__", "http://test2", 0.0, 1),
    )
    conn.commit()
    print("Same platform_id, different platform -> ALLOWED (suggests composite or no unique)")
except sqlite3.IntegrityError as e:
    print(f"Same platform_id, different platform -> BLOCKED! Error: {e}")

# Clean up
conn.execute("DELETE FROM workflow WHERE platform_id = '__audit_test__'")
conn.commit()

# Check 4: Grep for the constraint name in indexes
cursor = conn.execute("SELECT name, sql FROM sqlite_master WHERE name LIKE '%platform%';")
results = cursor.fetchall()
print()
print("=== Indexes/constraints matching 'platform' ===")
for name, sql in results:
    print(f"  {name}: {sql}")

conn.close()
