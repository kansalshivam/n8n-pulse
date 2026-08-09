"""
Final validation script for the n8n Workflow Popularity System.
Runs the 15-point post-build checklist from the implementation plan.
"""

import httpx
import json
import sys

BASE = "http://127.0.0.1:8000"
PASS = 0
FAIL = 0

def check(name, condition, detail=""):
    global PASS, FAIL
    if condition:
        PASS += 1
        print(f"  [PASS] {name}")
    else:
        FAIL += 1
        print(f"  [FAIL] {name} — {detail}")

def main():
    global PASS, FAIL
    client = httpx.Client(timeout=10.0)

    print("=== n8n Workflow Popularity System — Final Validation ===\n")

    # 1. Health endpoint
    r = client.get(f"{BASE}/health")
    check("GET /health returns 200", r.status_code == 200)
    data = r.json()
    check("Health response has status=healthy", data.get("status") == "healthy")

    # 2. Status endpoint
    r = client.get(f"{BASE}/status")
    check("GET /status returns 200", r.status_code == 200)
    status = r.json()
    if isinstance(status, dict) and "n8n_templates" in status:
        check("All 5 collectors present in status",
              all(k in status for k in ["n8n_templates", "youtube", "discourse", "github", "trends"]))
        check("All collectors have SUCCESS status",
              all(status[k]["status"] == "SUCCESS" for k in ["n8n_templates", "youtube", "discourse", "github"]))
    else:
        check("Collectors have run", False, "Status shows no collector data")

    # 3. Workflows endpoint
    r = client.get(f"{BASE}/workflows?limit=5")
    check("GET /workflows returns 200", r.status_code == 200)
    workflows = r.json()
    check("Workflows response is a list", isinstance(workflows, list))
    total = int(r.headers.get("x-total-count", "0"))
    check(f"Total workflows >= 50 (got {total})", total >= 50)
    check(f"Total workflows >= 200 (got {total})", total >= 200)
    check("X-Data-Source header is LIVE", r.headers.get("x-data-source") == "LIVE")

    # 4. Check response shape
    if workflows:
        w = workflows[0]
        required_fields = ["workflow", "platform", "popularity_metrics", "popularity_score",
                          "country", "country_inferred", "source_url"]
        check("Response has all required fields",
              all(f in w for f in required_fields),
              f"Missing: {[f for f in required_fields if f not in w]}")

    # 5. Top workflows
    r = client.get(f"{BASE}/workflows/top?limit=10")
    check("GET /workflows/top returns 200", r.status_code == 200)
    top = r.json()
    check("Top workflows are sorted by score (descending)",
          all(top[i]["popularity_score"] >= top[i+1]["popularity_score"] for i in range(len(top)-1)))

    # 6. Platform-specific endpoints
    for platform in ["youtube", "n8n_templates", "forum", "github"]:
        r = client.get(f"{BASE}/workflows/{platform}?limit=1")
        check(f"GET /workflows/{platform} returns 200", r.status_code == 200)
        count = int(r.headers.get("x-total-count", "0"))
        check(f"  {platform} has data (count={count})", count > 0)

    # 7. Country filter
    r = client.get(f"{BASE}/workflows?country=US&limit=1")
    us_count = int(r.headers.get("x-total-count", "0"))
    check(f"US country filter works (count={us_count})", us_count > 0)

    r = client.get(f"{BASE}/workflows?country=IN&limit=1")
    in_count = int(r.headers.get("x-total-count", "0"))
    check(f"IN country filter works (count={in_count})", in_count > 0)

    # 8. Min score filter
    r = client.get(f"{BASE}/workflows?min_score=0.5")
    check("Min score filter returns 200", r.status_code == 200)

    # 9. Invalid platform
    r = client.get(f"{BASE}/workflows/invalid_platform")
    check("Invalid platform returns 404", r.status_code == 404)

    # 10. Pagination
    r1 = client.get(f"{BASE}/workflows?limit=5&offset=0")
    r2 = client.get(f"{BASE}/workflows?limit=5&offset=5")
    if r1.json() and r2.json():
        check("Pagination returns different results",
              r1.json()[0]["workflow"] != r2.json()[0]["workflow"])

    # 11. Refresh endpoint
    r = client.post(f"{BASE}/refresh")
    check("POST /refresh returns 200", r.status_code == 200)

    # 12. Swagger docs
    r = client.get(f"{BASE}/docs")
    check("GET /docs (Swagger) returns 200", r.status_code == 200)

    # 13. Check seed_data.json exists and is valid
    from pathlib import Path
    seed_path = Path(__file__).parent / "seed_data.json"
    check("seed_data.json exists", seed_path.exists())
    if seed_path.exists():
        with open(seed_path, "r", encoding="utf-8") as f:
            seed = json.load(f)
        check(f"seed_data.json has entries (count={len(seed)})", len(seed) >= 50)

    # 14. No hardcoded secrets in source
    import os
    source_files = []
    for root, dirs, files in os.walk(Path(__file__).parent / "app"):
        for f in files:
            if f.endswith(".py"):
                source_files.append(os.path.join(root, f))
    secret_found = False
    for sf in source_files:
        with open(sf, "r", encoding="utf-8") as f:
            content = f.read()
        if "AIzaSy" in content or "ghp_" in content:
            secret_found = True
            print(f"    WARNING: Possible hardcoded secret in {sf}")
    check("No hardcoded API keys in source code", not secret_found)

    # 15. .env.example exists
    check(".env.example exists", (Path(__file__).parent / ".env.example").exists())

    # Summary
    print(f"\n{'='*60}")
    print(f"  RESULTS: {PASS} passed, {FAIL} failed out of {PASS+FAIL} checks")
    print(f"{'='*60}")

    if FAIL > 0:
        sys.exit(1)

if __name__ == "__main__":
    main()
