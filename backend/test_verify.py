"""
PocketPilot — Phase 1 & 2 verification script.
Run: python test_verify.py

Requires a filled-in .env file. Checks:
  1. Environment variables are set
  2. Supabase connection + all 5 tables exist
  3. FastAPI server is reachable (start it first with: uvicorn main:app --reload)
  4. POST /chat returns a reply
  5. GET /analytics/summary/:user returns data shape
"""

import os, sys, json, urllib.request, urllib.error
from dotenv import load_dotenv

load_dotenv()

PASS = "✅"
FAIL = "❌"
SKIP = "⚠️ "

errors = 0

def check(label: str, ok: bool, detail: str = ""):
    global errors
    icon = PASS if ok else FAIL
    if not ok:
        errors += 1
    suffix = f"  ({detail})" if detail else ""
    print(f"  {icon}  {label}{suffix}")


# ── 1. Env vars ───────────────────────────────────────────────────────────────
print("\n── 1. Environment variables ──────────────────────────────")
REQUIRED_VARS = [
    "ANTHROPIC_API_KEY",
    "SUPABASE_URL",
    "SUPABASE_SERVICE_ROLE_KEY",
    "GMAIL_CLIENT_ID",
    "GMAIL_CLIENT_SECRET",
    "GMAIL_REDIRECT_URI",
]
for var in REQUIRED_VARS:
    val = os.environ.get(var, "")
    check(var, bool(val), "missing" if not val else val[:12] + "…")


# ── 2. Supabase tables ────────────────────────────────────────────────────────
print("\n── 2. Supabase — table existence ─────────────────────────")
try:
    from supabase import create_client
    sb = create_client(os.environ["SUPABASE_URL"], os.environ["SUPABASE_SERVICE_ROLE_KEY"])

    # gmail_tokens uses user_id as PK, not id
    TABLE_COLUMNS = {
        "transactions": "id",
        "budgets": "id",
        "goals": "id",
        "agent_insights": "id",
        "gmail_tokens": "user_id",
    }
    for table, col in TABLE_COLUMNS.items():
        try:
            sb.table(table).select(col).limit(1).execute()
            check(f"table: {table}", True)
        except Exception as e:
            check(f"table: {table}", False, str(e)[:60])
except ImportError:
    print(f"  {SKIP}  supabase package not installed — run: pip install -r requirements.txt")
except Exception as e:
    print(f"  {FAIL}  Supabase connection failed: {e}")
    errors += 1


# ── 3. FastAPI server ────────────────────────────────────────────────────────
print("\n── 3. FastAPI server (localhost:8000) ────────────────────")
BASE = "http://localhost:8000"

def get(path):
    with urllib.request.urlopen(f"{BASE}{path}", timeout=4) as r:
        return json.loads(r.read())

def post(path, body):
    data = json.dumps(body).encode()
    req  = urllib.request.Request(
        f"{BASE}{path}", data=data,
        headers={"Content-Type": "application/json"}, method="POST"
    )
    with urllib.request.urlopen(req, timeout=15) as r:
        return json.loads(r.read())

try:
    health = get("/health")
    check("/health returns {status: ok}", health.get("status") == "ok", str(health))
except Exception as e:
    check("server reachable", False, f"start it first:  uvicorn main:app --reload  ({e})")
    print(f"\n  {SKIP}  Skipping API tests — server not running.\n")
    sys.exit(errors)


# ── 4. Chat endpoint ──────────────────────────────────────────────────────────
print("\n── 4. POST /chat ─────────────────────────────────────────")
# Use a dummy user_id — Supabase RLS will return empty data, but the
# agentic loop should still complete and return a reply.
DUMMY_UID = "00000000-0000-0000-0000-000000000001"
try:
    resp = post("/chat/", {"message": "How much did I spend this month?", "user_id": DUMMY_UID})
    check("returns 'reply' key",   "reply" in resp,              str(resp)[:80])
    check("reply is a string",     isinstance(resp.get("reply"), str))
    check("chart key present",     "chart" in resp)
except Exception as e:
    check("POST /chat/", False, str(e)[:80])


# ── 5. Analytics summary ──────────────────────────────────────────────────────
print("\n── 5. GET /analytics/summary ─────────────────────────────")
try:
    data = get(f"/analytics/summary/{DUMMY_UID}")
    check("has 'month' key",         "month"        in data)
    check("has 'total_spent' key",   "total_spent"  in data)
    check("has 'by_category' key",   "by_category"  in data)
except Exception as e:
    check("GET /analytics/summary", False, str(e)[:80])


# ── 6. Transactions list ──────────────────────────────────────────────────────
print("\n── 6. GET /transactions ──────────────────────────────────")
try:
    data = get(f"/transactions/{DUMMY_UID}")
    check("has 'transactions' key",  "transactions" in data)
    check("has 'count' key",         "count"        in data)
except Exception as e:
    check("GET /transactions", False, str(e)[:80])


# ── Summary ───────────────────────────────────────────────────────────────────
print(f"\n{'─'*52}")
if errors == 0:
    print(f"  {PASS}  All checks passed.\n")
else:
    print(f"  {FAIL}  {errors} check(s) failed. Fix the issues above and re-run.\n")

sys.exit(errors)
