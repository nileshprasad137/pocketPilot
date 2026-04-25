import os
import base64
import json
import re
import urllib.parse
from html.parser import HTMLParser
from datetime import datetime, timezone

from fastapi import APIRouter, HTTPException
from google.oauth2.credentials import Credentials
from google_auth_oauthlib.flow import Flow
from googleapiclient.discovery import build
from anthropic import Anthropic

from db import supabase_admin

router = APIRouter()
claude = Anthropic()

GMAIL_CLIENT_ID     = os.environ.get("GMAIL_CLIENT_ID", "")
GMAIL_CLIENT_SECRET = os.environ.get("GMAIL_CLIENT_SECRET", "")
GMAIL_REDIRECT_URI  = os.environ.get("GMAIL_REDIRECT_URI", "")
SCOPES              = ["https://www.googleapis.com/auth/gmail.readonly"]

# ── Email discovery strategy ───────────────────────────────────────────────────
# Instead of a hardcoded sender list, we search Gmail broadly by subject
# keywords, then apply two filters before parsing:
#   1. Skip personal email domains (Gmail, Yahoo, etc.)
#   2. Skip obvious non-transaction subjects (OTP, newsletter, etc.)
# _parse_email() is the final arbiter — regex + Claude decide if it's a txn.

# Gmail query: any email that LOOKS like a bank transaction alert
GMAIL_TXN_QUERY = (
    'subject:("debited" OR "credited" OR "debit" OR "credit" OR '
    '"UPI" OR "transaction" OR "account alert" OR "payment" OR '
    '"debit intimation" OR "credit intimation" OR "instaalert" OR '
    '"account update")'
)

# Personal/consumer email domains — never bank alerts
_PERSONAL_DOMAINS = {
    "gmail.com", "yahoo.com", "yahoo.in", "hotmail.com", "outlook.com",
    "live.com", "icloud.com", "me.com", "protonmail.com", "proton.me",
    "rediffmail.com", "aol.com", "zoho.com",
}

# Subjects that are definitely NOT completed transactions
_SKIP_SUBJECT_RE = re.compile(
    r"\b(one.?time.?password|otp\b|password\s+reset|kyc|"
    r"newsletter|unsubscribe|promotional|special\s+offer|"
    r"is\s+due\s+on|payment\s+reminder|upcoming\s+due)\b",
    re.I,
)

# Subject must contain at least one of these for us to bother parsing
_TXN_SUBJECT_RE = re.compile(
    r"\b(debit|credit|debited|credited|upi\s+txn|transaction|"
    r"account\s+(update|alert)|intimation|instaalert|payment)\b",
    re.I,
)


# ── OAuth helpers ──────────────────────────────────────────────────────────────

def _oauth_flow() -> Flow:
    client_config = {
        "web": {
            "client_id": GMAIL_CLIENT_ID,
            "client_secret": GMAIL_CLIENT_SECRET,
            "auth_uri": "https://accounts.google.com/o/oauth2/auth",
            "token_uri": "https://oauth2.googleapis.com/token",
            "redirect_uris": [GMAIL_REDIRECT_URI],
        }
    }
    flow = Flow.from_client_config(client_config, scopes=SCOPES)
    flow.redirect_uri = GMAIL_REDIRECT_URI
    return flow


@router.get("/auth")
def gmail_auth(user_id: str):
    """
    Step 1: Return the Google OAuth URL.
    State encodes user_id so the callback knows who to store tokens for.
    Google will ask the user to pick/confirm which Gmail account to connect.
    """
    flow = _oauth_flow()
    auth_url, _ = flow.authorization_url(
        access_type="offline",
        include_granted_scopes="true",
        prompt="consent",
        state=user_id,
    )
    return {"auth_url": auth_url}


@router.get("/callback")
def gmail_callback(code: str, state: str):
    """
    Step 2: Exchange code for tokens, discover which Gmail address was
    authorised, and store everything keyed by (user_id, email).
    """
    user_id = state
    flow = _oauth_flow()
    flow.fetch_token(code=code)
    creds = flow.credentials

    # Find out which Gmail address the user just authorised
    from googleapiclient.discovery import build as _build
    profile = _build("gmail", "v1", credentials=creds, cache_discovery=False) \
                .users().getProfile(userId="me").execute()
    email = profile.get("emailAddress", "unknown")

    supabase_admin.table("gmail_tokens").upsert({
        "user_id":       user_id,
        "email":         email,
        "access_token":  creds.token,
        "refresh_token": creds.refresh_token,
        "token_expiry":  creds.expiry.isoformat() if creds.expiry else None,
        "updated_at":    datetime.now(timezone.utc).isoformat(),
    }, on_conflict="user_id,email").execute()

    return {"status": "connected", "email": email}


# ── Gmail service helpers ──────────────────────────────────────────────────────

def _get_all_gmail_accounts(user_id: str) -> list[dict]:
    """Return all connected Gmail accounts for this user."""
    rows = supabase_admin.table("gmail_tokens") \
        .select("*").eq("user_id", user_id).execute()
    if not rows.data:
        raise HTTPException(status_code=404, detail="No Gmail accounts connected for this user")
    return rows.data


def _service_from_token(t: dict):
    creds = Credentials(
        token=t["access_token"],
        refresh_token=t["refresh_token"],
        token_uri="https://oauth2.googleapis.com/token",
        client_id=GMAIL_CLIENT_ID,
        client_secret=GMAIL_CLIENT_SECRET,
    )
    return build("gmail", "v1", credentials=creds, cache_discovery=False)


# ── HTML → plain text ─────────────────────────────────────────────────────────

class _HTMLTextExtractor(HTMLParser):
    def __init__(self):
        super().__init__()
        self._parts: list[str] = []
        self._skip = False

    def handle_starttag(self, tag, attrs):
        if tag in ("script", "style"):
            self._skip = True

    def handle_endtag(self, tag):
        if tag in ("script", "style"):
            self._skip = False

    def handle_data(self, data):
        if not self._skip:
            stripped = data.strip()
            if stripped:
                self._parts.append(stripped)

    def text(self) -> str:
        return " ".join(self._parts)


def _html_to_text(html: str) -> str:
    parser = _HTMLTextExtractor()
    try:
        parser.feed(html)
        text = parser.text()
    except Exception:
        # Fallback: crude tag strip
        text = re.sub(r"<[^>]+>", " ", html)
    # Collapse whitespace
    return re.sub(r"\s{2,}", " ", text).strip()


# ── Email body extraction ──────────────────────────────────────────────────────

def _extract_body(msg: dict) -> str:
    """Return plain text from a Gmail message, stripping HTML if needed."""
    payload = msg.get("payload", {})

    def _decode(data: str) -> str:
        return base64.urlsafe_b64decode(data).decode("utf-8", errors="ignore")

    def _from_parts(parts, target_mime):
        for part in parts:
            if part.get("mimeType") == target_mime:
                data = part.get("body", {}).get("data", "")
                if data:
                    return _decode(data)
            # Recurse into nested multipart
            sub = part.get("parts", [])
            if sub:
                found = _from_parts(sub, target_mime)
                if found:
                    return found
        return ""

    # Single-part
    body_data = payload.get("body", {}).get("data", "")
    if body_data:
        raw = _decode(body_data)
        mime = payload.get("mimeType", "")
        return _html_to_text(raw) if "html" in mime else raw

    parts = payload.get("parts", [])

    # Read both plain and HTML, concatenate — some banks (DCB) put the
    # disclaimer in text/plain and the actual transaction only in text/html.
    plain = _from_parts(parts, "text/plain")
    html  = _from_parts(parts, "text/html")
    html_text = _html_to_text(html) if html else ""

    # Prefer HTML when it contains monetary amounts that plain text doesn't
    HAS_AMOUNT = re.compile(r"(?:Rs\.?|INR|₹)\s*[\d,]+", re.I)
    if html_text and not HAS_AMOUNT.search(plain or "") and HAS_AMOUNT.search(html_text):
        return html_text

    combined = "\n".join(filter(None, [plain, html_text]))
    return combined.strip()


# ── Universal Claude parser ────────────────────────────────────────────────────

def _parse_with_regex(text: str) -> dict | None:
    """
    Fast regex parser for standard Indian bank alert formats.
    Covers HDFC UPI, debit/credit card, and net banking alerts.
    Returns None if no pattern matches — Claude fallback handles the rest.
    """
    # Normalise: collapse whitespace
    t = re.sub(r"\s+", " ", text)

    MONTH_ABBR = {
        "jan":"01","feb":"02","mar":"03","apr":"04","may":"05","jun":"06",
        "jul":"07","aug":"08","sep":"09","oct":"10","nov":"11","dec":"12",
    }

    # ── Date parser — handles multiple Indian bank formats ─────────────────────
    def _parse_date(raw: str) -> str | None:
        # DD-MM-YY or DD-MM-YYYY  e.g. 17-04-26, 19-04-2026
        m = re.search(r"(\d{1,2})-(\d{2})-(\d{2,4})", raw)
        if m:
            d, mo, y = m.group(1).zfill(2), m.group(2), m.group(3)
            if len(y) == 2:
                y = "20" + y
            return f"{y}-{mo}-{d}"
        # DD Mon, YYYY  e.g. "07 Apr, 2026"  or "07 Apr 2026"
        m = re.search(r"(\d{1,2})\s+([A-Za-z]{3}),?\s+(\d{4})", raw)
        if m:
            d  = m.group(1).zfill(2)
            mo = MONTH_ABBR.get(m.group(2).lower(), "01")
            y  = m.group(3)
            return f"{y}-{mo}-{d}"
        # DD-MON-YYYY e.g. 01-APR-2026
        m = re.search(r"(\d{1,2})-([A-Za-z]{3})-(\d{2,4})", raw)
        if m:
            d  = m.group(1).zfill(2)
            mo = MONTH_ABBR.get(m.group(2).lower(), "01")
            y  = m.group(3) if len(m.group(3)) == 4 else "20" + m.group(3)
            return f"{y}-{mo}-{d}"
        return None

    # ── Account last 4 ────────────────────────────────────────────────────────
    def _last4(raw: str) -> str | None:
        m = re.search(r"(?:\*{2}|[Xx]{4})(\d{4})|account\s+(\d{4})\b", raw, re.I)
        if m:
            return m.group(1) or m.group(2)
        return None

    # ── Merchant from VPA ─────────────────────────────────────────────────────
    def _merchant_from_vpa(vpa: str) -> str:
        # "playstore1.bd@axisbank" → "Google Play" is too specific; return cleaned VPA
        brand = vpa.split("@")[0]           # e.g. "playstore1.bd"
        brand = re.sub(r"[\d\-_\.]+", " ", brand).strip().title()
        return brand or vpa

    # ── Category guess ────────────────────────────────────────────────────────
    def _category(merchant: str) -> str:
        m = merchant.lower()
        if any(k in m for k in ["swiggy", "zomato", "food", "restaurant", "cafe", "starbucks", "dominos", "mcdonalds"]):
            return "food"
        if any(k in m for k in ["uber", "ola", "rapido", "metro", "irctc", "railway", "flight", "indigo", "makemytrip"]):
            return "transport"
        if any(k in m for k in ["amazon", "flipkart", "myntra", "ajio", "meesho", "nykaa", "shop"]):
            return "shopping"
        if any(k in m for k in ["netflix", "spotify", "prime", "hotstar", "youtube", "play", "game"]):
            return "entertainment"
        if any(k in m for k in ["electricity", "water", "gas", "bill", "jio", "airtel", "bsnl", "broadband"]):
            return "utilities"
        if any(k in m for k in ["hospital", "pharmacy", "medical", "doctor", "health", "apollo", "1mg"]):
            return "health"
        if any(k in m for k in ["salary", "payroll", "neft", "nsl", "employer"]):
            return "salary"
        return "transfer"

    amount = None
    txn_type = None
    merchant = None
    currency = "INR"
    date_str = _parse_date(t)
    account = _last4(t)

    # ── Currency detection ────────────────────────────────────────────────────
    foreign = re.search(r"\b(USD|EUR|GBP|AED|SGD|AUD|CAD)\s*([\d,]+\.?\d*)", t, re.I)
    if foreign:
        currency = foreign.group(1).upper()

    # Pattern 1 & 2: HDFC UPI — both "credited/debited ... by VPA" and "debited ... to VPA"
    m = re.search(
        r"Rs\.?\s*([\d,]+\.?\d*)\s+(?:is\s+successfully\s+|has\s+been\s+)(credited|debited)"
        r".*?(?:by|to|from)\s+VPA\s+(\S+)\s+([A-Za-z][A-Za-z0-9 &.\-]{1,40}?)"
        r"(?:\s+on\s+\d|\s+Your\s|\s*\.\s|\s*$)",
        t, re.I
    )
    if m:
        amount   = float(m.group(1).replace(",", ""))
        txn_type = "credit" if "credit" in m.group(2).lower() else "debit"
        name     = m.group(4).strip()
        merchant = name.title() if name else _merchant_from_vpa(m.group(3))

    # Pattern 3: Generic "Rs.X / INR X / $X / USD X debited/credited" with no VPA
    if not amount:
        m = re.search(
            r"(?:Rs\.?|INR|₹|USD|EUR|GBP|AED)\s*([\d,]+\.?\d*)\s+(?:has been\s+)?(debited|credited|deducted|added)",
            t, re.I
        )
        if m:
            amount   = float(m.group(1).replace(",", ""))
            txn_type = "debit" if re.search(r"debit|deduct", m.group(2), re.I) else "credit"

    # Pattern 4: DCB / generic INR format
    # "Account ***NNNN was debited with INR 1000.00 ... at VS/.../MERCHANT/"
    if not amount:
        m = re.search(r"(debited|credited)\s+with\s+INR\s+([\d,]+\.?\d*)", t, re.I)
        if m:
            txn_type = "debit" if "debit" in m.group(1).lower() else "credit"
            amount   = float(m.group(2).replace(",", ""))

    # Pattern 5: "INR X.XX debited/credited"
    if not amount:
        m = re.search(r"INR\s+([\d,]+\.?\d*)\s+(?:has been\s+)?(debited|credited)", t, re.I)
        if m:
            amount   = float(m.group(1).replace(",", ""))
            txn_type = "debit" if "debit" in m.group(2).lower() else "credit"

    # Pattern 6: HDFC Credit Card
    # "Rs.3041.00 is debited from your HDFC Bank Credit Card ending 2000 towards MERCHANT on 07 Apr, 2026"
    if not amount:
        m = re.search(
            r"Rs\.?\s*([\d,]+\.?\d*)\s+is\s+(debited|credited)\s+from\s+your\s+HDFC\s+Bank\s+Credit\s+Card\s+ending\s+(\d+)\s+towards\s+(.+?)\s+on\s+\d",
            t, re.I
        )
        if m:
            amount   = float(m.group(1).replace(",", ""))
            txn_type = "debit" if "debit" in m.group(2).lower() else "credit"
            account  = m.group(3)[-4:]
            merchant = m.group(4).strip().title()

    # Pattern 7: HDFC Account added (salary / NEFT inward)
    # "Rs.INR 50000 has been successfully added to your account ending XXNNNN from SOURCE"
    if not amount:
        m = re.search(
            r"Rs\.?\s*INR\s+([\d,]+\.?\d*)\s+has\s+been\s+successfully\s+added.*?from\s+([A-Z0-9][A-Z0-9 \-]{2,}?)(?:\s+on\s|\s+The\s|\s*$)",
            t, re.I
        )
        if m:
            amount   = float(m.group(1).replace(",", ""))
            txn_type = "credit"
            merchant = m.group(2).strip().title()

    # Pattern 8: HDFC Account deducted (RD / internal transfer)
    # "Rs. INR 65,000.00 is deducted from your account ending XXNNNN"
    if not amount:
        m = re.search(r"Rs\.?\s*INR\s+([\d,]+\.?\d*)\s+is\s+deducted\s+from", t, re.I)
        if m:
            amount   = float(m.group(1).replace(",", ""))
            txn_type = "debit"
            merchant = merchant or "HDFC Transfer"

    # Merchant from DCB's slash-delimited at-field: "at VS/XXXXXXX/HH:MM:SS/MERCHANTNAME/"
    if not merchant:
        m = re.search(r"\bat\s+\w+/[\w]+/[\d:]+/([A-Z][A-Z0-9 _\-]{2,})/", t)
        if m:
            merchant = m.group(1).strip().title()

    if amount is None:
        return None

    if not merchant:
        merchant = "Bank Transfer"

    # Annotate foreign currency in merchant name so it's visible in UI
    if currency != "INR":
        merchant = f"{merchant} ({currency})"

    return {
        "amount":        amount,
        "type":          txn_type,
        "merchant":      merchant,
        "category":      _category(merchant),
        "bank":          None,   # Claude fallback sets bank; regex keeps it generic
        "date":          date_str,
        "account_last4": account,
    }


# Patterns that indicate an OTP / authorisation request — NOT a completed transaction.
# An OTP email mentions a pending amount but money has NOT moved yet.
_OTP_BODY_RE = re.compile(
    r"\b(one.?time.?password|otp\b.*\bauthoris|is\s+to\s+be\s+used\s+to\s+authoris"
    r"|please\s+use\s+the\s+otp\s+within|do\s+not\s+share\s+it\s+with\s+anyone)\b",
    re.I,
)

# Patterns that are reminders / notices — NOT completed transactions.
_REMINDER_BODY_RE = re.compile(
    r"\b(is\s+due\s+on|please\s+ensure\s+sufficient\s+balance"
    r"|payment\s+reminder|upcoming\s+instalment|kyc\s+update"
    r"|your\s+account\s+has\s+been\s+(blocked|suspended|frozen))\b",
    re.I,
)


def _parse_email(email_body: str) -> dict | None:
    """
    Two-stage parser:
    1. Hard reject OTP / reminder emails regardless of amounts mentioned.
    2. Fast universal regex — handles 90% of Indian bank formats.
    3. Claude Sonnet fallback — for anything regex misses.
    """
    # Reject OTPs and reminders at the body level — amount may appear but no money moved
    if _OTP_BODY_RE.search(email_body):
        return None
    if _REMINDER_BODY_RE.search(email_body):
        return None

    result = _parse_with_regex(email_body)
    if result:
        return result
    return _parse_with_claude(email_body)


def _parse_with_claude(email_body: str) -> dict | None:
    prompt = f"""You are extracting transaction data from Indian bank alert emails.

TASK: Read the email and return a JSON object. The email may be from ANY bank (HDFC, DCB, ICICI, SBI, Axis, Kotak, HSBC, Yes Bank, IndusInd, etc.)

RULES:
1. If the email records money moving INTO or OUT OF an account → it IS a transaction, extract it.
2. Return null for: OTP/one-time-password emails (money NOT moved yet — just an auth code), payment reminders (amount due but not debited), KYC notices, newsletters, promotional emails, balance enquiries. Even if an OTP email mentions a USD or INR amount — that amount is PENDING, not a completed transaction.
3. An OTP email for a transaction is NOT the transaction itself — return null for OTPs.
4. USD/foreign currency charges on an Indian card ARE valid transactions.

EXTRACTION GUIDE:
- Amount: strip Rs., Rs, INR, ₹, commas. Just the number.
- Type: any debit/debited/withdrawn/paid/deducted → "debit". credited/received/added/deposited → "credit"
- Merchant:
    • UPI VPA like "amazon.pay@icici" → "Amazon Pay"; "swiggy@axl" → "Swiggy"
    • DCB slash format "VS/123456/18:41/MERCHANT/" → cleaned merchant name
    • Credit card "towards HOTEL NAME" → "Hotel Name"
    • NEFT "from COMPANY NAME" → "Company Name"
    • Person-to-person UPI (name like "FIRST LAST NAME") → use the name as merchant, category="transfer"
- Date formats: DD-MM-YY, DD-MM-YYYY, DD Mon YYYY, DD-MON-YYYY, DD/MM/YYYY → always output YYYY-MM-DD
- Account last4: from **1234, ***5678, ending 1234, account 9012 → last 4 digits as string
- Category: food | transport | shopping | utilities | entertainment | health | salary | transfer | other

EXAMPLES:
"Rs.500.00 is debited from your HDFC Bank Credit Card ending 1234 towards SWIGGY on 01 Jan, 2026"
→ {{"amount":500,"type":"debit","merchant":"Swiggy","category":"food","bank":"HDFC","date":"2026-01-01","account_last4":"1234"}}

"Your DCB Account Number ***5678 was debited with INR 299.00 on 15-01-2026 at VS/123456789/10:30:00/NETFLIX/"
→ {{"amount":299,"type":"debit","merchant":"Netflix","category":"entertainment","bank":"DCB","date":"2026-01-15","account_last4":"5678"}}

"We have received credits of ₹ 200.00 on your HSBC credit card ending with 9012 on 20/01/2026"
→ {{"amount":200,"type":"credit","merchant":"HSBC","category":"transfer","bank":"HSBC","date":"2026-01-20","account_last4":"9012"}}

"Rs.INR 50,000.00 has been successfully added to your account ending XXNNNN from EMPLOYER NAME"
→ {{"amount":50000,"type":"credit","merchant":"Employer Name","category":"salary","bank":"HDFC","date":null,"account_last4":"NNNN"}}

EMAIL TO PARSE:
{email_body[:5000]}

Return JSON object or null. No markdown, no explanation:"""

    response = claude.messages.create(
        model="claude-sonnet-4-6",
        max_tokens=400,
        messages=[{"role": "user", "content": prompt}],
    )
    text = response.content[0].text.strip()
    if text.lower() == "null":
        return None
    try:
        return json.loads(text)
    except json.JSONDecodeError:
        return None


# ── Sync endpoint ──────────────────────────────────────────────────────────────

def _sync_one_account(user_id: str, token_row: dict, force: bool, days: int) -> dict:
    """Sync a single connected Gmail account and return per-account stats."""
    from datetime import timedelta

    email   = token_row.get("email", "unknown")
    service = _service_from_token(token_row)

    last_sync: str | None = token_row.get("last_sync")
    if force or not last_sync:
        after_clause = f"newer_than:{days}d"
    else:
        sync_date    = datetime.fromisoformat(last_sync).date() - timedelta(days=1)
        after_clause = f"after:{sync_date.strftime('%Y/%m/%d')}"

    query = f"{GMAIL_TXN_QUERY} {after_clause}"

    # Paginate through all matching emails
    messages: list = []
    page_token = None
    while True:
        kwargs: dict = {"userId": "me", "q": query, "maxResults": 500}
        if page_token:
            kwargs["pageToken"] = page_token
        page = service.users().messages().list(**kwargs).execute()
        messages.extend(page.get("messages", []))
        page_token = page.get("nextPageToken")
        if not page_token:
            break

    imported = 0
    skip_reasons: dict[str, int] = {
        "duplicate": 0, "no_body": 0,
        "personal_sender": 0, "not_transaction": 0,
    }

    for msg_ref in messages:
        msg_id = msg_ref["id"]

        existing = supabase_admin.table("transactions") \
            .select("id").eq("gmail_message_id", msg_id).execute()
        if existing.data:
            skip_reasons["duplicate"] += 1
            continue

        msg = service.users().messages().get(
            userId="me", id=msg_id, format="full"
        ).execute()

        headers = {h["name"]: h["value"]
                   for h in msg.get("payload", {}).get("headers", [])}
        subject = headers.get("Subject", "")
        sender  = headers.get("From", "")

        domain_match = re.search(r"@([\w.\-]+)", sender)
        domain = domain_match.group(1).lower() if domain_match else ""
        if domain in _PERSONAL_DOMAINS:
            skip_reasons["personal_sender"] += 1
            continue

        if _SKIP_SUBJECT_RE.search(subject):
            skip_reasons["not_transaction"] += 1
            continue

        if not _TXN_SUBJECT_RE.search(subject):
            skip_reasons["not_transaction"] += 1
            continue

        body = _extract_body(msg)
        if not body:
            skip_reasons["no_body"] += 1
            continue

        txn = _parse_email(body)
        if not txn:
            skip_reasons["not_transaction"] += 1
            continue

        supabase_admin.table("transactions").insert({
            "user_id":          user_id,
            "date":             txn.get("date") or datetime.now(timezone.utc).date().isoformat(),
            "amount":           txn["amount"],
            "type":             txn["type"],
            "merchant":         txn.get("merchant"),
            "category":         txn.get("category", "other"),
            "bank":             txn.get("bank"),
            "account_last4":    txn.get("account_last4"),
            "gmail_message_id": msg_id,
            "raw_email":        body[:500],
        }).execute()
        imported += 1

    # Update last_sync for this specific account
    now = datetime.now(timezone.utc).isoformat()
    supabase_admin.table("gmail_tokens").update({
        "last_sync":  now,
        "updated_at": now,
    }).eq("user_id", user_id).eq("email", email).execute()

    return {
        "email":        email,
        "imported":     imported,
        "checked":      len(messages),
        "skip_reasons": skip_reasons,
        "gmail_query":  query,
    }


@router.post("/sync/{user_id}")
def sync_gmail(user_id: str, force: bool = False, days: int = 30):
    """
    Pull bank transaction emails for ALL connected Gmail accounts for this user.
    Deduplication is done by gmail_message_id. Safe to call repeatedly.
    Pass ?force=true to reprocess the last `days` days regardless of last_sync.
    """
    accounts = _get_all_gmail_accounts(user_id)

    results = []
    total_imported = 0
    total_checked  = 0

    for token_row in accounts:
        stats = _sync_one_account(user_id, token_row, force, days)
        results.append(stats)
        total_imported += stats["imported"]
        total_checked  += stats["checked"]

    return {
        "imported":       total_imported,
        "checked":        total_checked,
        "accounts_synced": len(accounts),
        "per_account":    results,
    }


@router.get("/status/{user_id}")
def gmail_status(user_id: str):
    """List all connected Gmail accounts and their last sync times."""
    rows = supabase_admin.table("gmail_tokens") \
        .select("email, last_sync, updated_at").eq("user_id", user_id).execute()
    if not rows.data:
        return {"connected": False, "accounts": []}
    return {"connected": True, "accounts": rows.data}


@router.get("/skipped/{user_id}")
def debug_skipped(user_id: str):
    """
    Show emails that would be skipped across ALL connected Gmail accounts.
    Useful for diagnosing parse failures.
    """
    accounts = _get_all_gmail_accounts(user_id)

    skipped = []
    for token_row in accounts:
        account_email = token_row.get("email", "unknown")
        service       = _service_from_token(token_row)

        all_msgs, page_token = [], None
        while True:
            kwargs: dict = {"userId": "me", "q": f"{GMAIL_TXN_QUERY} newer_than:30d", "maxResults": 500}
            if page_token:
                kwargs["pageToken"] = page_token
            page = service.users().messages().list(**kwargs).execute()
            all_msgs.extend(page.get("messages", []))
            page_token = page.get("nextPageToken")
            if not page_token:
                break

        for msg_ref in all_msgs:
            msg_id = msg_ref["id"]
            existing = supabase_admin.table("transactions") \
                .select("id").eq("gmail_message_id", msg_id).execute()
            if existing.data:
                continue
            msg     = service.users().messages().get(userId="me", id=msg_id, format="full").execute()
            headers = {h["name"]: h["value"] for h in msg.get("payload", {}).get("headers", [])}
            subject = headers.get("Subject", "")
            sender  = headers.get("From", "")
            body    = _extract_body(msg)
            parsed  = _parse_email(body) if body else None
            if not parsed:
                domain_match = re.search(r"@([\w.\-]+)", sender)
                domain = domain_match.group(1).lower() if domain_match else ""
                skipped.append({
                    "gmail_account": account_email,
                    "message_id":   msg_id,
                    "subject":      subject,
                    "from":         sender,
                    "domain":       domain,
                    "body_preview": body[:500] if body else None,
                    "regex_result": _parse_with_regex(body) if body else None,
                })

    return {"skipped_count": len(skipped), "skipped": skipped}


@router.get("/debug/{user_id}")
def debug_email(user_id: str, n: int = 1):
    """
    Fetch the first N matching emails from the first connected Gmail account
    and return their body + parse result. Use this to diagnose skipped emails.
    """
    accounts = _get_all_gmail_accounts(user_id)
    token_row = accounts[0]
    service   = _service_from_token(token_row)

    result   = service.users().messages().list(
        userId="me", q=f"{GMAIL_TXN_QUERY} newer_than:30d", maxResults=n
    ).execute()
    messages = result.get("messages", [])

    out = []
    for msg_ref in messages:
        msg     = service.users().messages().get(userId="me", id=msg_ref["id"], format="full").execute()
        body    = _extract_body(msg)
        parsed  = _parse_email(body) if body else None
        headers = {h["name"]: h["value"] for h in msg.get("payload", {}).get("headers", [])}
        out.append({
            "gmail_account": token_row.get("email"),
            "message_id":   msg_ref["id"],
            "subject":      headers.get("Subject", ""),
            "from":         headers.get("From", ""),
            "body_chars":   len(body) if body else 0,
            "body_preview": body[:1000] if body else None,
            "claude_parse": parsed,
        })
    return {"emails": out, "total_matched": len(messages)}
