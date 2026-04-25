import json
from anthropic import Anthropic
from db import supabase_admin
from tools.finance_tools import TOOLS, execute_tool

claude = Anthropic()

MAX_TOOL_ROUNDS = 5


def run_anomaly_check(user_id: str, transaction: dict) -> None:
    """
    Called after every new transaction insert.
    Uses Claude Haiku (cheap + fast) to decide if the transaction is anomalous.
    If so, writes a 'warn' insight to agent_insights.
    """
    messages = [
        {
            "role": "user",
            "content": f"""A new transaction just arrived for a user:
{json.dumps(transaction, indent=2)}

Investigate whether this is anomalous. Use your tools to check:
1. Is this merchant completely new (never appeared before this month)?
2. Is this amount more than 2× the user's typical spend at this merchant?
3. Does a near-identical transaction exist within the last 24 hours (possible duplicate)?

If you find something suspicious, finish your response with exactly this line:
ANOMALY: <one-sentence plain-English description of what looks wrong>

If everything looks normal, respond only with: ok""",
        }
    ]

    for _ in range(MAX_TOOL_ROUNDS):
        response = claude.messages.create(
            model="claude-haiku-4-5-20251001",
            max_tokens=500,
            tools=TOOLS,
            messages=messages,
        )

        if response.stop_reason == "end_turn":
            for block in response.content:
                if hasattr(block, "text") and "ANOMALY:" in block.text:
                    description = block.text.split("ANOMALY:", 1)[1].strip()
                    supabase_admin.table("agent_insights").insert({
                        "user_id":      user_id,
                        "agent_name":   "Anomaly detective",
                        "insight_text": description,
                        "severity":     "warn",
                    }).execute()
                    # Flag the transaction itself
                    supabase_admin.table("transactions").update({"flagged": True}) \
                        .eq("id", transaction["id"]).execute()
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
