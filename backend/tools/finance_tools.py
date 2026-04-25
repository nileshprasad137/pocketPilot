import calendar
from datetime import date
from dateutil.relativedelta import relativedelta

from db import supabase_admin

# ── Tool definitions (passed to Claude) ───────────────────────────────────────

TOOLS = [
    {
        "name": "get_monthly_summary",
        "description": "Get total income, total spending, and breakdown by category for a given month",
        "input_schema": {
            "type": "object",
            "properties": {
                "month": {"type": "string", "description": "YYYY-MM format, e.g. 2026-04"}
            },
            "required": ["month"],
        },
    },
    {
        "name": "get_category_trend",
        "description": "Get spending in a specific category over the last N months",
        "input_schema": {
            "type": "object",
            "properties": {
                "category": {"type": "string"},
                "months": {"type": "integer", "description": "How many months back to look"},
            },
            "required": ["category", "months"],
        },
    },
    {
        "name": "get_merchant_breakdown",
        "description": "Get all transactions at a specific merchant with total and frequency",
        "input_schema": {
            "type": "object",
            "properties": {
                "merchant": {"type": "string"},
                "months": {"type": "integer", "default": 1},
            },
            "required": ["merchant"],
        },
    },
    {
        "name": "get_top_merchants",
        "description": "Get top N merchants by spend for a given month",
        "input_schema": {
            "type": "object",
            "properties": {
                "month": {"type": "string"},
                "limit": {"type": "integer", "default": 10},
            },
            "required": ["month"],
        },
    },
    {
        "name": "get_transactions",
        "description": "Get raw transactions filtered by date range, category, or merchant",
        "input_schema": {
            "type": "object",
            "properties": {
                "from_date": {"type": "string", "description": "YYYY-MM-DD"},
                "to_date":   {"type": "string", "description": "YYYY-MM-DD"},
                "category":  {"type": "string"},
                "merchant":  {"type": "string"},
                "type":      {"type": "string", "enum": ["debit", "credit"]},
            },
        },
    },
    {
        "name": "get_recurring_charges",
        "description": "Detect recurring/subscription charges by finding merchants that appear every month",
        "input_schema": {
            "type": "object",
            "properties": {
                "months_back": {"type": "integer", "default": 3}
            },
        },
    },
    {
        "name": "compare_months",
        "description": "Compare spending between two months across all categories",
        "input_schema": {
            "type": "object",
            "properties": {
                "month_a": {"type": "string", "description": "YYYY-MM"},
                "month_b": {"type": "string", "description": "YYYY-MM"},
            },
            "required": ["month_a", "month_b"],
        },
    },
    {
        "name": "get_budget_status",
        "description": "Get current month spend vs budget limits for all categories",
        "input_schema": {"type": "object", "properties": {}},
    },
    {
        "name": "get_goals",
        "description": "Get savings goals and calculate if user is on track based on current savings rate",
        "input_schema": {"type": "object", "properties": {}},
    },
    {
        "name": "calculate",
        "description": (
            "Evaluate a simple arithmetic expression and return the result. "
            "Use this whenever you need to add, subtract, multiply, or divide numbers — "
            "never do arithmetic in your head. "
            "Example: '25822 + 20432 + 6223 + 8875' or '(4311 + 52477 + 2986) / 3'"
        ),
        "input_schema": {
            "type": "object",
            "properties": {
                "expression": {
                    "type": "string",
                    "description": "A valid Python arithmetic expression using only numbers and + - * / ( )",
                }
            },
            "required": ["expression"],
        },
    },
    {
        "name": "summarize_date_range",
        "description": (
            "Sum all transactions (debit and credit) within an arbitrary date range. "
            "Use for trip cost analysis, event spending, or any query that spans a custom date range rather than a full month. "
            "Returns total_debit, total_credit, net, and every transaction."
        ),
        "input_schema": {
            "type": "object",
            "properties": {
                "from_date": {"type": "string", "description": "YYYY-MM-DD (inclusive)"},
                "to_date":   {"type": "string", "description": "YYYY-MM-DD (inclusive)"},
            },
            "required": ["from_date", "to_date"],
        },
    },
    {
        "name": "get_unusual_transactions",
        "description": "Find transactions that are statistical outliers — unusually large amounts at a merchant",
        "input_schema": {
            "type": "object",
            "properties": {
                "month": {"type": "string", "description": "YYYY-MM"}
            },
            "required": ["month"],
        },
    },
]


# ── Helpers ────────────────────────────────────────────────────────────────────

def _month_range(month: str) -> tuple[str, str]:
    """Return (start_date, end_date) strings for a YYYY-MM month string."""
    year, m = map(int, month.split("-"))
    last_day = calendar.monthrange(year, m)[1]
    return f"{month}-01", f"{month}-{last_day:02d}"


# ── Tool executor ──────────────────────────────────────────────────────────────

def execute_tool(name: str, inputs: dict, user_id: str) -> dict:

    if name == "get_monthly_summary":
        start, end = _month_range(inputs["month"])
        rows = (
            supabase_admin.table("transactions")
            .select("*")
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
        return {
            "total_spent":       sum(float(r["amount"]) for r in debits),
            "total_income":      sum(float(r["amount"]) for r in credits),
            "by_category":       by_cat,
            "transaction_count": len(rows),
        }

    elif name == "get_category_trend":
        category = inputs["category"]
        months   = int(inputs.get("months", 3))
        result   = []
        today    = date.today().replace(day=1)
        for i in range(months - 1, -1, -1):
            target   = today - relativedelta(months=i)
            month_str = target.strftime("%Y-%m")
            start, end = _month_range(month_str)
            rows = (
                supabase_admin.table("transactions")
                .select("amount")
                .eq("user_id", user_id)
                .eq("category", category)
                .eq("type", "debit")
                .gte("date", start)
                .lte("date", end)
                .execute()
                .data
            )
            result.append({"month": month_str, "amount": sum(float(r["amount"]) for r in rows)})
        return {"category": category, "trend": result}

    elif name == "get_merchant_breakdown":
        merchant = inputs["merchant"]
        months   = int(inputs.get("months", 1))
        start_dt = date.today().replace(day=1) - relativedelta(months=months - 1)
        rows = (
            supabase_admin.table("transactions")
            .select("amount, date, type")
            .eq("user_id", user_id)
            .ilike("merchant", f"%{merchant}%")
            .gte("date", start_dt.isoformat())
            .order("date", desc=True)
            .execute()
            .data
        )
        total = sum(float(r["amount"]) for r in rows if r["type"] == "debit")
        return {"merchant": merchant, "total": total, "count": len(rows), "transactions": rows}

    elif name == "get_top_merchants":
        start, end = _month_range(inputs["month"])
        rows = (
            supabase_admin.table("transactions")
            .select("merchant, amount")
            .eq("user_id", user_id)
            .eq("type", "debit")
            .gte("date", start)
            .lte("date", end)
            .execute()
            .data
        )
        merchants: dict[str, float] = {}
        for r in rows:
            key = r.get("merchant") or "Unknown"
            merchants[key] = merchants.get(key, 0) + float(r["amount"])
        limit = int(inputs.get("limit", 10))
        sorted_m = sorted(merchants.items(), key=lambda x: x[1], reverse=True)[:limit]
        return {"merchants": [{"merchant": k, "total": v} for k, v in sorted_m]}

    elif name == "get_transactions":
        query = (
            supabase_admin.table("transactions")
            .select("*")
            .eq("user_id", user_id)
        )
        if inputs.get("from_date"): query = query.gte("date", inputs["from_date"])
        if inputs.get("to_date"):   query = query.lte("date", inputs["to_date"])
        if inputs.get("category"):  query = query.eq("category", inputs["category"])
        if inputs.get("merchant"):  query = query.ilike("merchant", f"%{inputs['merchant']}%")
        if inputs.get("type"):      query = query.eq("type", inputs["type"])
        rows = query.order("date", desc=True).limit(100).execute().data
        total_debit  = sum(float(r["amount"]) for r in rows if r["type"] == "debit")
        total_credit = sum(float(r["amount"]) for r in rows if r["type"] == "credit")
        return {
            "transactions": rows,
            "count":        len(rows),
            "total_debit":  round(total_debit, 2),
            "total_credit": round(total_credit, 2),
            "net":          round(total_credit - total_debit, 2),
        }

    elif name == "get_recurring_charges":
        months_back = int(inputs.get("months_back", 3))
        merchant_months: dict[str, dict] = {}
        today = date.today().replace(day=1)
        for i in range(months_back):
            target    = today - relativedelta(months=i)
            month_str = target.strftime("%Y-%m")
            start, end = _month_range(month_str)
            rows = (
                supabase_admin.table("transactions")
                .select("merchant, amount")
                .eq("user_id", user_id)
                .eq("type", "debit")
                .gte("date", start)
                .lte("date", end)
                .execute()
                .data
            )
            for r in rows:
                m = r.get("merchant") or "Unknown"
                if m not in merchant_months:
                    merchant_months[m] = {"count": 0, "amounts": []}
                merchant_months[m]["count"] += 1
                merchant_months[m]["amounts"].append(float(r["amount"]))
        recurring = {k: v for k, v in merchant_months.items() if v["count"] >= months_back - 1}
        return {
            "recurring": [
                {
                    "merchant":    k,
                    "monthly_avg": sum(v["amounts"]) / len(v["amounts"]),
                    "months_seen": v["count"],
                }
                for k, v in recurring.items()
            ]
        }

    elif name == "compare_months":
        results: dict[str, dict] = {}
        for month in [inputs["month_a"], inputs["month_b"]]:
            start, end = _month_range(month)
            rows = (
                supabase_admin.table("transactions")
                .select("category, amount, type")
                .eq("user_id", user_id)
                .gte("date", start)
                .lte("date", end)
                .execute()
                .data
            )
            by_cat: dict[str, float] = {}
            for r in rows:
                if r["type"] == "debit":
                    cat = r.get("category") or "other"
                    by_cat[cat] = by_cat.get(cat, 0) + float(r["amount"])
            results[month] = by_cat
        return {"comparison": results}

    elif name == "get_budget_status":
        budgets = (
            supabase_admin.table("budgets")
            .select("*")
            .eq("user_id", user_id)
            .execute()
            .data
        )
        month = date.today().strftime("%Y-%m")
        start, end = _month_range(month)
        txns = (
            supabase_admin.table("transactions")
            .select("category, amount")
            .eq("user_id", user_id)
            .eq("type", "debit")
            .gte("date", start)
            .lte("date", end)
            .execute()
            .data
        )
        spent_by_cat: dict[str, float] = {}
        for r in txns:
            cat = r.get("category") or "other"
            spent_by_cat[cat] = spent_by_cat.get(cat, 0) + float(r["amount"])
        result = []
        for b in budgets:
            cat   = b["category"]
            spent = spent_by_cat.get(cat, 0)
            limit = float(b["limit_amount"])
            pct   = (spent / limit * 100) if limit else 0
            result.append({
                "category": cat,
                "limit":    limit,
                "spent":    spent,
                "pct":      round(pct, 1),
                "alert_at": b["alert_at_pct"],
            })
        return {"budgets": result}

    elif name == "get_goals":
        goals = (
            supabase_admin.table("goals")
            .select("*")
            .eq("user_id", user_id)
            .execute()
            .data
        )
        month = date.today().strftime("%Y-%m")
        start, end = _month_range(month)
        rows = (
            supabase_admin.table("transactions")
            .select("amount, type")
            .eq("user_id", user_id)
            .gte("date", start)
            .lte("date", end)
            .execute()
            .data
        )
        income = sum(float(r["amount"]) for r in rows if r["type"] == "credit")
        spent  = sum(float(r["amount"]) for r in rows if r["type"] == "debit")
        savings = income - spent
        return {
            "goals":               goals,
            "this_month_savings":  savings,
            "savings_rate":        round((savings / income * 100) if income else 0, 1),
        }

    elif name == "get_unusual_transactions":
        start, end = _month_range(inputs["month"])
        rows = (
            supabase_admin.table("transactions")
            .select("*")
            .eq("user_id", user_id)
            .eq("type", "debit")
            .gte("date", start)
            .lte("date", end)
            .execute()
            .data
        )
        # Group amounts per merchant to compute average
        by_merchant: dict[str, list[float]] = {}
        for r in rows:
            m = r.get("merchant") or "Unknown"
            by_merchant.setdefault(m, []).append(float(r["amount"]))

        unusual = []
        for r in rows:
            m      = r.get("merchant") or "Unknown"
            avg    = sum(by_merchant[m]) / len(by_merchant[m])
            amount = float(r["amount"])
            # Flag if more than 2× the merchant's own average (and at least ₹500 over)
            if amount > avg * 2 and amount - avg > 500:
                unusual.append({**r, "merchant_avg": round(avg, 2)})

        return {"unusual": unusual, "count": len(unusual)}

    elif name == "calculate":
        expr = inputs.get("expression", "")
        # Allow only digits, operators, parentheses, spaces, and decimal points
        import re as _re
        if not _re.fullmatch(r"[\d\s\+\-\*\/\(\)\.]+", expr):
            return {"error": "Expression contains disallowed characters"}
        try:
            result = eval(expr, {"__builtins__": {}}, {})  # noqa: S307
            return {"expression": expr, "result": round(float(result), 2)}
        except Exception as exc:
            return {"error": str(exc)}

    elif name == "summarize_date_range":
        rows = (
            supabase_admin.table("transactions")
            .select("*")
            .eq("user_id", user_id)
            .gte("date", inputs["from_date"])
            .lte("date", inputs["to_date"])
            .order("date", desc=False)
            .execute()
            .data
        )
        total_debit  = sum(float(r["amount"]) for r in rows if r["type"] == "debit")
        total_credit = sum(float(r["amount"]) for r in rows if r["type"] == "credit")
        by_category: dict[str, float] = {}
        for r in rows:
            if r["type"] == "debit":
                cat = r.get("category") or "other"
                by_category[cat] = by_category.get(cat, 0) + float(r["amount"])
        return {
            "from_date":    inputs["from_date"],
            "to_date":      inputs["to_date"],
            "total_debit":  round(total_debit, 2),
            "total_credit": round(total_credit, 2),
            "net":          round(total_credit - total_debit, 2),
            "by_category":  {k: round(v, 2) for k, v in sorted(by_category.items(), key=lambda x: x[1], reverse=True)},
            "transactions": rows,
            "count":        len(rows),
        }

    return {"error": f"Unknown tool: {name}"}
