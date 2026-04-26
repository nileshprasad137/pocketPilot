const BASE = process.env.EXPO_PUBLIC_API_URL ?? 'http://localhost:8000';
export const USER_ID = process.env.EXPO_PUBLIC_USER_ID ?? '';

function xhr<T>(method: string, url: string, body?: string): Promise<T> {
  return new Promise((resolve, reject) => {
    const req = new XMLHttpRequest();
    req.open(method, url);
    req.setRequestHeader('Accept', 'application/json');
    if (body) req.setRequestHeader('Content-Type', 'application/json');
    req.onreadystatechange = () => {
      if (req.readyState !== 4) return;
      if (req.status >= 200 && req.status < 300) {
        try { resolve(JSON.parse(req.responseText)); }
        catch { reject(new Error('Invalid JSON')); }
      } else {
        reject(new Error(`${method} ${url} → ${req.status}`));
      }
    };
    req.onerror = () => reject(new Error('Network error'));
    req.send(body ?? null);
  });
}

async function get<T>(path: string): Promise<T> {
  return xhr<T>('GET', `${BASE}${path}`);
}

async function post<T>(path: string, body?: unknown): Promise<T> {
  return xhr<T>('POST', `${BASE}${path}`, body ? JSON.stringify(body) : undefined);
}

// ── Types ────────────────────────────────────────────────────────────────────

export interface Transaction {
  id: string;
  user_id: string;
  amount: number;
  currency: string;
  merchant: string;
  category: string;
  type: 'debit' | 'credit';
  date: string;
  description?: string;
  is_flagged?: boolean;
  created_at: string;
}

export interface GmailAccount {
  email: string;
  last_sync: string | null;
  updated_at: string;
}

export interface Insight {
  id: string;
  title: string;
  body: string;
  type: string;
  is_read: boolean;
  created_at: string;
}

export interface MonthlySummary {
  month: string;
  total_spent: number;
  total_income: number;
  net_saved: number;
  savings_rate: number;
  by_category: Record<string, number>;
}

// ── Gmail ────────────────────────────────────────────────────────────────────

export async function getGmailStatus() {
  return get<{ connected: boolean; accounts: GmailAccount[] }>(
    `/gmail/status/${USER_ID}`
  );
}

export async function getGmailAuthUrl() {
  const url = `${BASE}/gmail/auth?user_id=${USER_ID}`;
  // Returns a redirect — caller opens the raw URL in browser
  return url;
}

export async function syncGmail(force = false) {
  return post<{ synced: number; accounts: unknown[] }>(
    `/gmail/sync/${USER_ID}?force=${force}`
  );
}

// ── Analytics ────────────────────────────────────────────────────────────────

export async function getSummary(month?: string) {
  const q = month ? `?month=${month}` : '';
  return get<MonthlySummary>(`/analytics/summary/${USER_ID}${q}`);
}

export async function getTrends(months = 6) {
  return get<{ trends: Array<{ month: string; spent: number; income: number }> }>(
    `/analytics/trends/${USER_ID}?months=${months}`
  );
}

export async function getInsights(unreadOnly = false) {
  return get<{ insights: Insight[] }>(
    `/analytics/insights/${USER_ID}?unread_only=${unreadOnly}`
  );
}

export async function markInsightRead(insightId: string) {
  return post(`/analytics/insights/${insightId}/read`);
}

// ── Transactions ─────────────────────────────────────────────────────────────

export async function getTransactions(params?: {
  category?: string;
  type?: string;
  limit?: number;
  month?: string;
}) {
  const q = new URLSearchParams();
  if (params?.category) q.set('category', params.category);
  if (params?.type) q.set('type', params.type);
  if (params?.limit) q.set('limit', String(params.limit));
  if (params?.month) q.set('month', params.month);
  const qs = q.toString() ? `?${q}` : '';
  return get<{ transactions: Transaction[]; count: number }>(
    `/transactions/${USER_ID}${qs}`
  );
}

// ── Chat ─────────────────────────────────────────────────────────────────────

export async function sendChat(message: string, history: Array<{ role: string; content: string }> = []) {
  return post<{ reply: string; chart: unknown | null }>('/chat/', {
    user_id: USER_ID,
    message,
    history,
  });
}

export async function transcribeAudio(audioUri: string, mimeType = 'audio/m4a'): Promise<string> {
  const form = new FormData();
  form.append('file', { uri: audioUri, type: mimeType, name: 'recording.m4a' } as any);
  const res = await fetch(`${BASE}/chat/transcribe`, { method: 'POST', body: form });
  if (!res.ok) throw new Error(`Transcription failed: ${res.status}`);
  const data = await res.json();
  return data.text as string;
}

// ── Statements ───────────────────────────────────────────────────────────────

export interface StatementResult {
  imported: number;
  duplicates: number;
  errors: number;
  total: number;
  bank: string;
}

export async function uploadStatement(pdfUri: string, bank = ''): Promise<StatementResult> {
  const form = new FormData();
  form.append('file', { uri: pdfUri, type: 'application/pdf', name: 'statement.pdf' } as any);
  form.append('user_id', USER_ID);
  form.append('bank', bank);
  const res = await fetch(`${BASE}/statements/upload`, { method: 'POST', body: form });
  if (!res.ok) throw new Error(`Upload failed: ${res.status}`);
  return res.json();
}
