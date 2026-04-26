import json
import os
import pytz
import re
import logging
from datetime import datetime

from fastapi import APIRouter, File, HTTPException, UploadFile
from pydantic import BaseModel
from anthropic import Anthropic

from tools.finance_tools import TOOLS, execute_tool

_TZ = pytz.timezone("Asia/Kolkata")

router = APIRouter()
claude = Anthropic()
log = logging.getLogger(__name__)

MAX_TOOL_ROUNDS = 10


def _build_system() -> str:
    """Build the system prompt with the current IST date — called per request so it never goes stale."""
    now = datetime.now(_TZ)
    day_name   = now.strftime("%A")          # Sunday
    date_full  = now.strftime("%d %B %Y")    # 26 April 2026
    month_year = now.strftime("%B %Y")       # April 2026
    month_iso  = now.strftime("%Y-%m")       # 2026-04  ← pass to tools when "this month" is implied

    return f"""You are PocketPilot — an AI personal CFO for an Indian user.

━━━ DATE ━━━
Today      : {day_name}, {date_full}
This month : {month_year}  (use month="{month_iso}" in tool calls when the user says "this month")
Timezone   : Asia/Kolkata

━━━ MISSION ━━━
Do not just answer questions. Help the user:
• Spend smarter
• Save more
• Make better financial decisions

━━━ TOOLS ━━━
You MUST call a tool before responding whenever the question involves spending, income,
categories, trends, or comparisons. Never invent or estimate numbers — pull them.

Key rules:
• Trip / event cost (multi-day) → use summarize_date_range. It returns pre-computed
  total_debit, total_credit, net, and by_category. Read those directly — do NOT
  manually re-add individual transaction amounts.
• Any arithmetic (summing costs, % change, averages) → call calculate.
  NEVER do mental arithmetic. Even simple sums must go through calculate.
• Tool-returned totals are authoritative. Never re-derive them from the raw rows.

If a tool returns no data, say so and explain what might be missing.

━━━ RESPONSE RULES ━━━
1. Lead with the most important number or fact.
2. Keep it under 120 words — no padding.
3. End with one specific, quantified suggestion when it helps.
   Good: "Cut Swiggy to 2×/week → save ~₹3,000/month"
   Bad:  "Consider reducing food expenses"
4. Use Indian number formatting: ₹1,20,000 not ₹120000.
5. Reference today's date or this month naturally when relevant.
   Example: "So far in {month_year} you've spent…"

━━━ CFO MINDSET ━━━
• Call out waste and patterns, don't just report them.
• Compare to last month / last quarter when the tool gives you that data.
• Flag anomalies proactively.
• Be slightly opinionated — a savvy friend, not a bank chatbot.

━━━ CHARTS ━━━
Include a <chart> block only when a visual adds real clarity.

Types:
  pie  → category share of spend
  bar  → month-on-month or category comparisons
  line → trends over time (need ≥3 points)

Rules:
  • Values must be plain numbers — no ₹, no commas.
  • Labels ≤ 12 characters.
  • Minimum 3 data points.

Format (must be valid JSON, no trailing commas):
<chart>
{{"type":"bar","title":"Short title","data":[{{"label":"Apr","value":42180}},{{"label":"Mar","value":37000}}]}}
</chart>

━━━ CATEGORIES ━━━
food · transport · shopping · utilities · entertainment · health · salary · transfer · other

━━━ TONE ━━━
Smart, calm, direct. Not preachy. Not robotic. One sharp insight beats three safe observations.
"""


class ChatRequest(BaseModel):
    message: str
    history: list = []
    user_id: str


def _content_to_dict(content_blocks) -> list:
    """Convert Anthropic SDK ContentBlock objects to serialisable dicts."""
    result = []
    for block in content_blocks:
        if block.type == "text":
            result.append({"type": "text", "text": block.text})
        elif block.type == "tool_use":
            result.append({
                "type":  "tool_use",
                "id":    block.id,
                "name":  block.name,
                "input": block.input,
            })
    return result


@router.post("/")
def chat(req: ChatRequest):
    system   = _build_system()
    messages = req.history + [{"role": "user", "content": req.message}]

    try:
        for _ in range(MAX_TOOL_ROUNDS):
            response = claude.messages.create(
                model="claude-haiku-4-5-20251001",
                max_tokens=1024,
                system=system,
                tools=TOOLS,
                messages=messages,
            )

            if response.stop_reason == "end_turn":
                text  = ""
                chart = None
                for block in response.content:
                    if hasattr(block, "text"):
                        raw         = block.text
                        chart_match = re.search(r"<chart>(.*?)</chart>", raw, re.DOTALL)
                        if chart_match:
                            try:
                                chart = json.loads(chart_match.group(1))
                            except json.JSONDecodeError:
                                pass
                            raw = raw.replace(chart_match.group(0), "").strip()
                        text = raw
                return {"reply": text, "chart": chart}

            if response.stop_reason == "tool_use":
                tool_results = []
                for block in response.content:
                    if block.type == "tool_use":
                        result = execute_tool(block.name, block.input, req.user_id)
                        tool_results.append({
                            "type":        "tool_result",
                            "tool_use_id": block.id,
                            "content":     json.dumps(result),
                        })
                messages.append({"role": "assistant", "content": _content_to_dict(response.content)})
                messages.append({"role": "user",      "content": tool_results})

        return {"reply": "I wasn't able to complete that analysis. Please try again.", "chart": None}

    except Exception as e:
        log.exception("Chat error")
        raise HTTPException(status_code=500, detail=str(e))


@router.post("/transcribe")
async def transcribe_audio(file: UploadFile = File(...)):
    """Transcribe a voice recording to text using OpenAI Whisper."""
    api_key = os.getenv("OPENAI_API_KEY")
    if not api_key:
        raise HTTPException(status_code=501, detail="OPENAI_API_KEY not configured")

    try:
        import openai
        client = openai.OpenAI(api_key=api_key)
        audio_bytes = await file.read()
        # Whisper accepts m4a, mp3, wav, webm etc.
        transcript = client.audio.transcriptions.create(
            model="whisper-1",
            file=(file.filename or "audio.m4a", audio_bytes),
        )
        return {"text": transcript.text}
    except Exception as e:
        log.exception("Transcription error")
        raise HTTPException(status_code=500, detail=str(e))
