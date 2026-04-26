import io
import json
import logging

from fastapi import APIRouter, File, Form, HTTPException, UploadFile
from anthropic import Anthropic

from db import supabase_admin

log = logging.getLogger(__name__)
router = APIRouter()
claude = Anthropic()


def _extract_pdf_text(pdf_bytes: bytes) -> str:
    import pdfplumber
    parts = []
    with pdfplumber.open(io.BytesIO(pdf_bytes)) as pdf:
        for page in pdf.pages:
            text = page.extract_text()
            if text:
                parts.append(text)
    return "\n\n".join(parts)


def _parse_with_claude(pdf_text: str, bank: str) -> list[dict]:
    prompt = f"""Parse this bank statement and extract every transaction.

Bank: {bank or "Unknown"}

Statement:
{pdf_text[:12000]}

Return a JSON array. Each item:
{{
  "date": "YYYY-MM-DD",
  "amount": <positive number>,
  "type": "debit" or "credit",
  "merchant": "<payee or description>",
  "category": "<food|transport|shopping|utilities|entertainment|health|salary|transfer|other>"
}}

Return ONLY the JSON array, no explanation, no markdown fences."""

    resp = claude.messages.create(
        model="claude-sonnet-4-6",
        max_tokens=4096,
        messages=[{"role": "user", "content": prompt}],
    )
    raw = resp.content[0].text.strip()
    if raw.startswith("```"):
        raw = "\n".join(raw.split("\n")[1:])
        if raw.endswith("```"):
            raw = raw[:-3]
    return json.loads(raw.strip())


def _duplicate_exists(user_id: str, date: str, amount: float, txn_type: str) -> bool:
    """Check for an existing transaction with the same date, amount, and type.
    gmail_message_id UNIQUE only covers email-parsed rows; PDF imports need this app-level check."""
    result = (
        supabase_admin.table("transactions")
        .select("id")
        .eq("user_id", user_id)
        .eq("date", date)
        .eq("amount", amount)
        .eq("type", txn_type)
        .execute()
    )
    return len(result.data) > 0


@router.post("/upload")
async def upload_statement(
    file: UploadFile = File(...),
    user_id: str = Form(...),
    bank: str = Form(""),
):
    if not file.filename.lower().endswith(".pdf"):
        raise HTTPException(status_code=400, detail="Only PDF files are supported")

    pdf_bytes = await file.read()

    try:
        pdf_text = _extract_pdf_text(pdf_bytes)
    except Exception as e:
        raise HTTPException(status_code=400, detail=f"Could not read PDF: {e}")

    if not pdf_text.strip():
        raise HTTPException(
            status_code=400,
            detail="No extractable text found. Scanned/image PDFs are not supported yet.",
        )

    try:
        parsed = _parse_with_claude(pdf_text, bank)
    except Exception as e:
        log.exception("Statement parsing failed")
        raise HTTPException(status_code=500, detail=f"Parsing failed: {e}")

    imported = 0
    duplicates = 0
    errors = 0

    for txn in parsed:
        try:
            date = txn.get("date", "")
            amount = round(float(txn.get("amount", 0)), 2)
            txn_type = txn.get("type", "debit")

            if not date or amount <= 0:
                continue

            if _duplicate_exists(user_id, date, amount, txn_type):
                duplicates += 1
                continue

            supabase_admin.table("transactions").insert({
                "user_id":  user_id,
                "date":     date,
                "amount":   amount,
                "type":     txn_type,
                "merchant": txn.get("merchant", ""),
                "category": txn.get("category", "other"),
                "bank":     bank or txn.get("bank", ""),
                "raw_email": "PDF_IMPORT",  # marker so we know the source
            }).execute()
            imported += 1

        except Exception:
            log.exception("Failed to insert row")
            errors += 1

    return {
        "imported":   imported,
        "duplicates": duplicates,
        "errors":     errors,
        "total":      len(parsed),
        "bank":       bank,
    }
