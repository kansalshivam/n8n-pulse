"""Audit verification script - tests edge cases, security, and runtime behavior."""
import json
import sys
sys.path.insert(0, ".")

print("=" * 60)
print("AUDIT VERIFICATION SCRIPT")
print("=" * 60)

# ============================================================
# TEST 1: NaN/Inf edge cases in scoring
# ============================================================
print("\n--- TEST 1: NaN/Inf edge cases in normalize() ---")
from app.scoring import normalize

print(f"normalize(0, 0, 0) = {normalize(0, 0, 0)}")
print(f"normalize(None, 0, 10) = {normalize(None, 0, 10)}")
print(f"normalize(float('inf'), 0, 10) = {normalize(float('inf'), 0, 10)}")
print(f"normalize(-5, 0, 10) = {normalize(-5, 0, 10)}")

# Can inf get INTO the normalize function from real data?
# If a workflow has views=inf (impossible from API but check the clamp)
result = normalize(float('inf'), 0, 100)
print(f"normalize(inf, 0, 100) = {result} (clamped to 1.0? {result == 1.0})")

# ============================================================
# TEST 2: JSON serialization of edge values
# ============================================================
print("\n--- TEST 2: JSON serialization edge cases ---")
# Python's json.dumps allows Infinity by default (non-standard JSON!)
try:
    result = json.dumps({"score": float("inf")})
    print(f"json.dumps(inf) = {result}  <-- THIS IS INVALID JSON!")
except Exception as e:
    print(f"json.dumps(inf) raised: {e}")

try:
    result = json.dumps({"score": float("nan")})
    print(f"json.dumps(nan) = {result}  <-- THIS IS INVALID JSON!")
except Exception as e:
    print(f"json.dumps(nan) raised: {e}")

# ============================================================
# TEST 3: Can ratio calculation produce inf?
# ============================================================
print("\n--- TEST 3: Ratio calculation with views=0 ---")
# From youtube.py lines 96-103
views = 0
likes = 100
like_to_view_ratio = None
if views > 0:
    if likes is not None:
        like_to_view_ratio = likes / views
print(f"views=0, likes=100 -> ratio={like_to_view_ratio}")  # Should be None

# But what if views is a string "0" that gets int() to 0?
views = int("0")
print(f"int('0') > 0 = {views > 0}")  # False, safe

# ============================================================
# TEST 4: Error message leakage check
# ============================================================
print("\n--- TEST 4: Error message leakage ---")
from googleapiclient.errors import HttpError
import httpx

# Simulate a YouTube API error - does it contain the API key?
try:
    from unittest.mock import MagicMock
    resp = MagicMock()
    resp.status = 403
    resp.reason = "Forbidden"
    err = HttpError(resp, b'{"error": {"message": "API key not valid"}}')
    error_str = str(err)[:500]
    print(f"HttpError str: {error_str}")
    print(f"Contains 'AIzaSy'? {'AIzaSy' in error_str}")
except Exception as e:
    print(f"Could not test HttpError: {e}")

# httpx error - does it contain URL (which might have key)?
try:
    # GitHub uses Bearer token in header, not URL - should be safe
    # But check httpx error format
    err = httpx.HTTPStatusError("403 Forbidden", request=httpx.Request("GET", "https://api.github.com/search?q=test"), response=httpx.Response(403))
    error_str = str(err)[:500]
    print(f"httpx error str: {error_str}")
except Exception as e:
    print(f"Could not test httpx error: {e}")

# ============================================================
# TEST 5: Check if google-api-python-client embeds key in error
# ============================================================
print("\n--- TEST 5: Does google-api-python-client embed API key in errors? ---")
try:
    from googleapiclient.discovery import build
    youtube = build('youtube', 'v3', developerKey='FAKE_KEY_FOR_TEST')
    request = youtube.search().list(part='id', type='video', q='test', maxResults=1)
    # The request URL would contain ?key=FAKE_KEY_FOR_TEST
    print(f"Request URI: {request.uri[:100]}...")
    print(f"Contains key in URI? {'FAKE_KEY_FOR_TEST' in request.uri}")
except Exception as e:
    print(f"Error: {e}")

# ============================================================
# TEST 6: WAL mode check
# ============================================================
print("\n--- TEST 6: SQLite WAL mode ---")
import sqlite3
try:
    conn = sqlite3.connect("app.db")
    cursor = conn.execute("PRAGMA journal_mode;")
    mode = cursor.fetchone()[0]
    print(f"Current journal_mode: {mode}")
    print(f"Is WAL? {mode == 'wal'}")
    conn.close()
except Exception as e:
    print(f"Could not check: {e}")

# ============================================================
# TEST 7: Limit parameter validation
# ============================================================
print("\n--- TEST 7: API limit parameter bounds ---")
# Check the Query() definitions in workflows.py
from app.api.workflows import list_workflows, top_workflows
import inspect
sig = inspect.signature(list_workflows)
for name, param in sig.parameters.items():
    if hasattr(param.default, 'ge') or hasattr(param.default, 'le'):
        print(f"  {name}: default={param.default}")
    elif name in ('limit', 'offset', 'min_score'):
        print(f"  {name}: {param}")

# ============================================================
# TEST 8: CORS config check
# ============================================================
print("\n--- TEST 8: CORS configuration ---")
from app.main import app
for middleware in app.user_middleware:
    print(f"Middleware: {middleware}")

# ============================================================
# TEST 9: Schema verification against actual DB
# ============================================================
print("\n--- TEST 9: Actual DB schema ---")
try:
    conn = sqlite3.connect("app.db")
    cursor = conn.execute("SELECT sql FROM sqlite_master WHERE type='table' AND name='workflow';")
    schema = cursor.fetchone()
    if schema:
        print(f"Workflow table schema:\n{schema[0]}")
    cursor = conn.execute("SELECT sql FROM sqlite_master WHERE type='table' AND name='collectorstatus';")
    schema = cursor.fetchone()
    if schema:
        print(f"\nCollectorStatus table schema:\n{schema[0]}")
    conn.close()
except Exception as e:
    print(f"Could not check: {e}")

# ============================================================
# TEST 10: Timeout check on httpx calls
# ============================================================
print("\n--- TEST 10: google-api-python-client timeout behavior ---")
# Does the google API client have default timeouts?
try:
    from googleapiclient.discovery import build
    from googleapiclient.http import HttpRequest
    print(f"HttpRequest has timeout param? {'timeout' in inspect.signature(HttpRequest.__init__).parameters}")
except Exception as e:
    print(f"Could not check: {e}")

print("\n" + "=" * 60)
print("AUDIT VERIFICATION COMPLETE")
print("=" * 60)
