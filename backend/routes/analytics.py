import calendar
from datetime import date

from fastapi import APIRouter
from dateutil.relativedelta import relativedelta

from db import supabase_admin

router = APIRouter()


def _month_range(month: str) -> tuple[str, str]:
    year, m = map(int, month.split("-"))
    return f"{month}-01", f"{month}-{calendar.monthrange(year, m)[1]:02d}"


@router.get("/summary/{user_id}")
def monthly_summary(user_id: str, month: str | None = None):
    """Total income, spending, and per-category breakdown for a month (default: current)."""
    month = month or date.today().strftime("%Y-%m")
    start, end = _month_range(month)

    rows = (
        supabase_admin.table("transactions")
        .select("amount, type, category")
        .eq("user_id", user_id)
        .gte("date", start)
        .lte("date", end)
        .execute()
        .data
    )
    debits  = [r for r in rows if r["type"] == "debit"]
    credits = [r for r in rows if r["type"] == "credit"]
    by_cat: dict[str, float] = {}
    for r in debits:
        cat = r.get("category") or "other"
        by_cat[cat] = by_cat.get(cat, 0) + float(r["amount"])

    total_spent  = sum(float(r["amount"]) for r in debits)
    total_income = sum(float(r["amount"]) for r in credits)

    return {
        "month":        month,
        "total_spent":  total_spent,
        "total_income": total_income,
        "net_saved":    total_income - total_spent,
        "savings_rate": round((total_income - total_spent) / total_income * 100, 1) if total_income else 0,
        "by_category":  by_cat,
    }


@router.get("/trends/{user_id}")
def spending_trends(user_id: str, months: int = 6):
    """Monthly totals for the last N months — used for the bar chart on the dashboard."""
    today  = date.today().replace(day=1)
    result = []
    for i in range(months - 1, -1, -1):
        target    = today - relativedelta(months=i)
        month_str = target.strftime("%Y-%m")
        start, end = _month_range(month_str)
        rows = (
            supabase_admin.table("transactions")
            .select("amount, type")
            .eq("user_id", user_id)
            .gte("date", start)
            .lte("date", end)
            .execute()
            .data
        )
        spent  = sum(float(r["amount"]) for r in rows if r["type"] == "debit")
        income = sum(float(r["amount"]) for r in rows if r["type"] == "credit")
        result.append({"month": month_str, "spent": spent, "income": income})
    return {"trends": result}


@router.get("/weekly/{user_id}")
def weekly_breakdown(user_id: str, month: str | None = None):
    """Per-week spending within a month — used for the weekly bar chart."""
    month = month or date.today().strftime("%Y-%m")
    start, end = _month_range(month)

    rows = (
        supabase_admin.table("transactions")
        .select("amount, date, type")
        .eq("user_id", user_id)
        .eq("type", "debit")
        .gte("date", start)
        .lte("date", end)
        .execute()
        .data
    )

    weeks: dict[int, float] = {1: 0, 2: 0, 3: 0, 4: 0}
    for r in rows:
        day  = int(r["date"].split("-")[2])
        week = min((day - 1) // 7 + 1, 4)
        weeks[week] += float(r["amount"])

    return {
        "month": month,
        "weeks": [{"week": f"W{k}", "amount": v} for k, v in weeks.items()],
    }


@router.get("/insights/{user_id}")
def agent_insights(user_id: str, limit: int = 10, unread_only: bool = False):
    """Latest agent insights for the dashboard insight panel."""
    query = (
        supabase_admin.table("agent_insights")
        .select("*")
        .eq("user_id", user_id)
        .order("created_at", desc=True)
        .limit(limit)
    )
    if unread_only:
        query = query.eq("read", False)
    rows = query.execute().data
    return {"insights": rows}


@router.patch("/insights/{insight_id}/read")
def mark_insight_read(insight_id: str):
    supabase_admin.table("agent_insights").update({"read": True}).eq("id", insight_id).execute()
    return {"status": "ok"}
