# PocketPilot

An open-source AI-native personal finance help desk. Connect your Gmail, and PocketPilot automatically reads bank transaction emails, parses them into structured data, and gives you a Claude-powered financial assistant that knows your actual numbers.

```
Gmail → Parse → Supabase → Chat UI (Expo)
```

## Screenshots

<p align="center">
  <img src="docs/mockup-dashboard.svg" width="260" alt="Dashboard" />
  &nbsp;&nbsp;
  <img src="docs/mockup-chat.svg" width="260" alt="Chat" />
  &nbsp;&nbsp;
  <img src="docs/mockup-chat-goa.svg" width="260" alt="Trip cost breakdown" />
</p>

---

## What it does

- **Auto-imports transactions** from any bank email (HDFC, ICICI, SBI, Axis, DCB, Kotak, and more)
- **Multi-Gmail support** — connect more than one Gmail account, sync them all
- **AI chat** — ask "how much did I spend in Goa?" and get a real answer from your real data
- **Background agents** — anomaly detector runs daily, weekly digest on Sunday, monthly review on the 1st
- **Expo mobile app** — Dashboard, Chat, Agents, Transactions, Settings tabs

---

## Architecture

```
personal-finance-agent/
├── backend/               # FastAPI (Python)
│   ├── routes/
│   │   ├── gmail.py       # OAuth + email sync + parsing
│   │   ├── chat.py        # Claude-powered agentic chat
│   │   ├── analytics.py   # Summary, trends, insights
│   │   └── transactions.py
│   ├── agents/
│   │   ├── anomaly.py     # Flags unusual transactions
│   │   ├── weekly_digest.py
│   │   └── monthly_review.py
│   ├── tools/
│   │   └── finance_tools.py  # 12 tools Claude can call
│   ├── jobs.py            # APScheduler cron runners
│   └── main.py
├── apps/mobile/           # Expo React Native app
│   ├── app/(tabs)/        # Dashboard, Chat, Agents, Transactions, Settings
│   └── lib/               # API client, theme
└── supabase/
    └── schema.sql         # Full DB schema
```

---

## Stack

| Layer | Tech |
|---|---|
| Backend | Python 3.13, FastAPI, Uvicorn |
| AI | Anthropic Claude (Sonnet for parsing, Haiku for chat) |
| Database | Supabase (PostgreSQL + Auth) |
| Email | Gmail API (OAuth 2.0) |
| Mobile | Expo 52, React Native, Expo Router |
| Deploy | Railway (backend) |

---

## Prerequisites

- Python 3.11+
- Node.js 18+
- A [Supabase](https://supabase.com) project (free tier works)
- An [Anthropic API key](https://console.anthropic.com)
- A Google Cloud project with Gmail API enabled

---

## Backend setup

### 1. Clone and install

```bash
git clone https://github.com/your-username/personal-finance-agent
cd personal-finance-agent/backend
python -m venv .venv
source .venv/bin/activate   # Windows: .venv\Scripts\activate
pip install -r requirements.txt
```

### 2. Set up the database

Open your Supabase project → SQL Editor → paste and run `supabase/schema.sql`.

Then run this migration to enable multi-Gmail support:

```sql
alter table gmail_tokens add column if not exists email text not null default '';
alter table gmail_tokens drop constraint if exists gmail_tokens_pkey;
alter table gmail_tokens add primary key (user_id, email);
```

### 3. Configure environment variables

```bash
cp .env.example .env
```

Edit `.env`:

```env
ANTHROPIC_API_KEY=sk-ant-...
SUPABASE_URL=https://xxxxxxxxxxxx.supabase.co
SUPABASE_SERVICE_ROLE_KEY=eyJ...
GMAIL_CLIENT_ID=xxxxxxxxxxxx.apps.googleusercontent.com
GMAIL_CLIENT_SECRET=GOCSPX-...
GMAIL_REDIRECT_URI=http://localhost:8000/gmail/callback
```

### 4. Google Cloud / Gmail API

1. Go to [Google Cloud Console](https://console.cloud.google.com) → Create project
2. Enable **Gmail API**
3. Create **OAuth 2.0 credentials** (Web application type)
4. Add `http://localhost:8000/gmail/callback` as an authorised redirect URI
5. Download the client ID and secret into your `.env`

### 5. Run

```bash
python main.py
# API at http://localhost:8000
# Docs at http://localhost:8000/docs
```

### 6. Connect Gmail and sync

```bash
# Get the OAuth URL
curl http://localhost:8000/gmail/auth?user_id=YOUR_USER_ID

# Open that URL in a browser, authorise Gmail access
# Then trigger a sync
curl -X POST http://localhost:8000/gmail/sync/YOUR_USER_ID
```

---

## Mobile app setup

```bash
cd apps/mobile
npm install
cp .env.example .env
```

Edit `.env`:

```env
EXPO_PUBLIC_API_URL=http://localhost:8000
EXPO_PUBLIC_USER_ID=your-supabase-user-uuid-here
```

Find your user UUID in Supabase → Authentication → Users after signing up.

Run:

```bash
npx expo start
# Press i for iOS simulator
# Press a for Android emulator
# Scan QR code with Expo Go on your phone
```

---

## Email parsing

Parsing uses a two-stage approach:

1. **Universal regex** — fast, covers ~90% of Indian bank formats (HDFC, ICICI, SBI, Axis, Kotak, DCB, etc.) using amount + debit/credit keyword patterns rather than per-bank templates
2. **Claude Sonnet fallback** — for anything regex misses; more accurate than Haiku for this task

Emails are filtered before parsing:
- Skips OTP, newsletter, and marketing emails
- Requires a transaction signal in the subject line
- Skips personal domains (gmail.com, yahoo.com)

---

## AI agents

Three agents run on a schedule (via APScheduler):

| Agent | Schedule | What it does |
|---|---|---|
| Anomaly detector | Every new transaction | Flags amounts >2× merchant average |
| Weekly digest | Sunday 9am IST | Summarises the week's spending |
| Monthly review | 1st of month, 8am IST | Reviews the previous month |

Insights are stored in `agent_insights` and surfaced in the Agents tab.

---

## Chat tools

Claude has 12 tools it can call during a chat:

| Tool | Description |
|---|---|
| `get_monthly_summary` | Income, spending, category breakdown for a month |
| `get_transactions` | Raw transactions filtered by date, category, merchant |
| `summarize_date_range` | Totals for any date range (trips, events) |
| `get_category_trend` | Category spend over N months |
| `get_merchant_breakdown` | All transactions at a merchant |
| `get_top_merchants` | Top spenders for a month |
| `compare_months` | Month-on-month comparison |
| `get_recurring_charges` | Subscription and recurring payment detection |
| `get_budget_status` | Spend vs budget limits |
| `get_goals` | Savings goals and on-track status |
| `get_unusual_transactions` | Statistical outliers |
| `calculate` | Safe arithmetic — model never does mental math |

---

## API reference

```
GET  /health
GET  /gmail/auth?user_id=         → OAuth URL
GET  /gmail/callback              → OAuth callback (set as redirect URI)
POST /gmail/sync/:user_id         → Sync all connected Gmail accounts
GET  /gmail/status/:user_id       → List accounts + last sync times
GET  /gmail/skipped/:user_id      → Emails that were skipped
GET  /analytics/summary/:user_id  → Monthly summary
GET  /analytics/trends/:user_id   → Spending trends
GET  /analytics/insights/:user_id → Agent insights
POST /chat/                       → Chat message
GET  /transactions/:user_id       → List transactions
POST /transactions/               → Create transaction
```

Full interactive docs at `http://localhost:8000/docs` when running locally.

---

## Deploy to Railway

```bash
# Install Railway CLI
npm install -g @railway/cli
railway login
railway init
railway up
```

Set the same environment variables from `.env` in the Railway dashboard, then update:

```env
GMAIL_REDIRECT_URI=https://your-app.up.railway.app/gmail/callback
```

Update `EXPO_PUBLIC_API_URL` in the mobile app `.env` to point to your Railway URL.

---

## Contributing

Pull requests are welcome. For major changes, open an issue first.

Areas that could use help:
- Web dashboard (Next.js)
- Budget management UI
- More bank email formats
- Push notifications for anomalies
- Cost opimisation

---

## License

MIT
