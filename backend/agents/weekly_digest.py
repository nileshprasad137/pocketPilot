import json
from datetime import date
from anthropic import Anthropic
from db import supabase_admin
from tools.finance_tools import TOOLS, execute_tool

claude = Anthropic()

MAX_TOOL_ROUNDS = 8


def run_weekly_digest(user_id: str) -> None:
    """
    Runs every Sunday at 9 am IST.
    Uses Claude Sonnet to investigate the past 7 days and produce a
    3-bullet insight that is saved to agent_insights.
    """
    today = date.today().isoformat()
    messages = [
        {
            "role": "user",
            "content": f"""Today is {today}. Write a weekly finance digest for this user.

Use your tools to investigate the past 7 days. Find what's interesting —
don't just report totals. Look for spikes, new merchants, unusual patterns.

Then write EXACTLY 3 bullet points, each one specific and data-backed.
Format:
• <bullet 1>
• <bullet 2>
• <bullet 3>

Keep the whole thing under 150 words.""",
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
                if hasattr(block, "text") and len(block.text.strip()) > 30:
                    supabase_admin.table("agent_insights").insert({
                        "user_id":      user_id,
                        "agent_name":   "Weekly digest",
                        "insight_text": block.text.strip(),
                        "severity":     "info",
                    }).execute()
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
