-- ============================================================
-- PocketPilot — Supabase schema
-- Run this in the Supabase SQL editor (Dashboard → SQL Editor)
-- ============================================================

-- Enable UUID extension
create extension if not exists "uuid-ossp";

-- ── TRANSACTIONS ─────────────────────────────────────────────
create table transactions (
  id               uuid primary key default uuid_generate_v4(),
  user_id          uuid references auth.users(id) on delete cascade,
  date             date not null,
  amount           numeric(12,2) not null,
  type             text not null check (type in ('debit','credit')),
  merchant         text,
  category         text,
  bank             text,
  account_last4    text,
  gmail_message_id text unique,
  raw_email        text,
  flagged          boolean default false,
  created_at       timestamptz default now()
);

-- ── BUDGETS ──────────────────────────────────────────────────
create table budgets (
  id            uuid primary key default uuid_generate_v4(),
  user_id       uuid references auth.users(id) on delete cascade,
  category      text not null,
  limit_amount  numeric(12,2) not null,
  alert_at_pct  int default 80,
  created_at    timestamptz default now(),
  unique(user_id, category)
);

-- ── GOALS ────────────────────────────────────────────────────
create table goals (
  id             uuid primary key default uuid_generate_v4(),
  user_id        uuid references auth.users(id) on delete cascade,
  title          text not null,
  target_amount  numeric(12,2) not null,
  target_date    date,
  created_at     timestamptz default now()
);

-- ── AGENT INSIGHTS ───────────────────────────────────────────
create table agent_insights (
  id            uuid primary key default uuid_generate_v4(),
  user_id       uuid references auth.users(id) on delete cascade,
  agent_name    text not null,
  insight_text  text not null,
  severity      text default 'info' check (severity in ('info','warn','good')),
  read          boolean default false,
  created_at    timestamptz default now()
);

-- ── GMAIL TOKENS ─────────────────────────────────────────────
create table gmail_tokens (
  user_id       uuid references auth.users(id) on delete cascade,
  email         text not null default '',
  access_token  text,
  refresh_token text not null,
  token_expiry  timestamptz,
  last_sync     timestamptz,
  updated_at    timestamptz default now(),
  primary key (user_id, email)
);

-- ── ROW LEVEL SECURITY ───────────────────────────────────────
alter table transactions    enable row level security;
alter table budgets         enable row level security;
alter table goals           enable row level security;
alter table agent_insights  enable row level security;
alter table gmail_tokens    enable row level security;

create policy "own data only" on transactions    using (auth.uid() = user_id);
create policy "own data only" on budgets         using (auth.uid() = user_id);
create policy "own data only" on goals           using (auth.uid() = user_id);
create policy "own data only" on agent_insights  using (auth.uid() = user_id);
create policy "own data only" on gmail_tokens    using (auth.uid() = user_id);

-- ── INDEXES ──────────────────────────────────────────────────
create index on transactions(user_id, date desc);
create index on transactions(user_id, category);
create index on transactions(gmail_message_id);
create index on agent_insights(user_id, created_at desc);
