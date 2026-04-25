import json
from datetime import date
from dateutil.relativedelta import relativedelta
from anthropic import Anthropic
from db import supabase_admin
from tools.finance_tools import TOOLS, execute_tool

claude = Anthropic()

MAX_TOOL_ROUNDS = 10


def run_monthly_review(user_id: str) -> None:
    """
    Runs on the 1st of each month.
    Reviews last month vs the month before — finds trends, wins, and warnings.
    Saves up to 3 insights: one 'good', one 'warn', one 'info'.
    """
    today      = date.today()
    last_month = (today - relativedelta(months=1)).strftime("%Y-%m")
    prev_month = (today - relativedelta(months=2)).strftime("%Y-%m")

    messages = [
        {
            "role": "user",
            "content": f"""Today is {today.isoformat()}. Run the monthly finance review for this user.

Last month: {last_month}
Month before: {prev_month}

Use your tools to:
1. Compare total spending between {last_month} and {prev_month}
2. Find the category that grew the most
3. Find the category that shrank the most (a win)
4. Check if the user hit their savings goal
5. Identify any recurring charges that increased

Then produce exactly 3 structured insights in this format:

GOOD: <one sentence about a positive trend or win>
WARN: <one sentence about something that needs attention>
INFO: <one sentence monthly summary stat>

Keep each line under 80 characters.""",
        }
    ]

    for _ in range(MAX_TOOL_ROUNDS):
        response = claude.messages.create(
            model="claude-sonnet-4-6",
            max_tokens=600,
            tools=TOOLS,
            messages=messages,
        )

        if response.stop_reason == "end_turn":
            for block in response.content:
                if not hasattr(block, "text"):
                    continue
                text = block.text.strip()
                for line in text.splitlines():
                    line = line.strip()
                    if line.startswith("GOOD:"):
                        _save_insight(user_id, line[5:].strip(), "good")
                    elif line.startswith("WARN:"):
                        _save_insight(user_id, line[5:].strip(), "warn")
                    elif line.startswith("INFO:"):
                        _save_insight(user_id, line[5:].strip(), "info")
            return

        if response.stop_reason == "tool_use":
            tool_results = []
            for block in response.content:
                if block.type == "tool_use":
                    result = execute_tool(block.name, block.input, user_id)
                    tool_results.append({
                        "type":        "tool_result",
                        "tool_use_id": block.id,
                        "content":     json.dumps(result),
                    })
            messages.append({"role": "assistant", "content": response.content})
            messages.append({"role": "user",      "content": tool_results})


def _save_insight(user_id: str, text: str, severity: str) -> None:
    supabase_admin.table("agent_insights").insert({
        "user_id":      user_id,
        "agent_name":   "Monthly review",
        "insight_text": text,
        "severity":     severity,
    }).execute()
