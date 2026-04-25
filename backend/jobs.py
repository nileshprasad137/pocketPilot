"""
Cron job entry points — called by Railway cron commands.
Each function fetches all connected users and runs the agent for each.
"""

from db import supabase_admin
from routes.gmail import sync_gmail as _sync_gmail
from agents.weekly_digest import run_weekly_digest
from agents.monthly_review import run_monthly_review


def _all_user_ids() -> list[str]:
    rows = supabase_admin.table("gmail_tokens").select("user_id").execute().data
    return list({r["user_id"] for r in rows})  # dedupe — multiple accounts per user


def run_gmail_sync_all() -> None:
    for uid in _all_user_ids():
        try:
            result = _sync_gmail(uid)
            print(f"[gmail-sync] {uid}: {result}")
        except Exception as e:
            print(f"[gmail-sync] {uid} ERROR: {e}")


def run_weekly_digest_all() -> None:
    for uid in _all_user_ids():
        try:
            run_weekly_digest(uid)
            print(f"[weekly-digest] {uid}: done")
        except Exception as e:
            print(f"[weekly-digest] {uid} ERROR: {e}")


def run_monthly_review_all() -> None:
    for uid in _all_user_ids():
        try:
            run_monthly_review(uid)
            print(f"[monthly-review] {uid}: done")
        except Exception as e:
            print(f"[monthly-review] {uid} ERROR: {e}")
