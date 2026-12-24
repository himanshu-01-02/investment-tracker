/**
 * Lightweight typed API client for the FastAPI backend.
 *
 * The short-lived access token is kept in memory only (never localStorage), so
 * it is not readable by XSS. The long-lived refresh token lives in an httpOnly
 * cookie set by the backend; call `bootstrapSession()` on app load to exchange
 * it for a fresh access token, and `request()` transparently refreshes on 401.
 */

import { decLoading, incLoading } from "./loading";

const API_BASE_URL = process.env.NEXT_PUBLIC_API_BASE_URL || "http://localhost:8000";

export class ApiError extends Error {
  constructor(public status: number, message: string, public detail?: unknown) {
    super(message);
    this.name = "ApiError";
  }
}

// In-memory access token (module scope). Cleared on logout / hard reload.
let accessToken: string | null = null;

export function getToken(): string | null {
  return accessToken;
}

export function setToken(token: string | null): void {
  accessToken = token;
}

/** Exchange the httpOnly refresh cookie for a new access token. */
export async function bootstrapSession(): Promise<boolean> {
  try {
    const resp = await fetch(`${API_BASE_URL}/api/v1/auth/refresh`, {
      method: "POST",
      credentials: "include",
    });
    if (!resp.ok) {
      accessToken = null;
      return false;
    }
    const body = (await resp.json()) as TokenResponse;
    accessToken = body.access_token;
    return true;
  } catch {
    accessToken = null;
    return false;
  }
}

async function request<T>(path: string, init: RequestInit = {}, retry = true): Promise<T> {
  incLoading();
  try {
    const headers = new Headers(init.headers);
    if (!headers.has("Content-Type") && init.body) {
      headers.set("Content-Type", "application/json");
    }
    const token = getToken();
    if (token) headers.set("Authorization", `Bearer ${token}`);

    const resp = await fetch(`${API_BASE_URL}/api/v1${path}`, {
      ...init,
      headers,
      credentials: "include",
    });

    // Transparently refresh once on 401 (but never for auth endpoints).
    if (resp.status === 401 && retry && !path.startsWith("/auth/")) {
      if (await bootstrapSession()) {
        return request<T>(path, init, false);
      }
    }

    if (resp.status === 204) return undefined as T;

    const contentType = resp.headers.get("Content-Type") || "";
    const body = contentType.includes("application/json") ? await resp.json() : await resp.text();

    if (!resp.ok) {
      const detail =
        typeof body === "object" && body !== null && "detail" in body
          ? (body as { detail: unknown }).detail
          : body;
      const message =
        typeof detail === "string" ? detail : `Request failed with status ${resp.status}`;
      throw new ApiError(resp.status, message, detail);
    }

    return body as T;
  } finally {
    decLoading();
  }
}

// ----- Auth types & calls -----

export type TokenResponse = {
  access_token: string;
  token_type: string;
  expires_in: number;
};

export type UserPublic = {
  id: number;
  email: string;
  is_active: boolean;
  is_admin: boolean;
  created_at: string;
};

// ----- Phase 2 domain types -----

export type BrokerType =
  | "zerodha_demat"
  | "zerodha_coin"
  | "external_mf"
  | "ppf"
  | "physical_gold"
  | "vested"
  | "other";

export type AssetClass =
  | "equity_in"
  | "equity_us"
  | "etf_in"
  | "etf_us"
  | "mf_equity"
  | "mf_debt"
  | "mf_hybrid"
  | "gold_etf"
  | "reit";

export type Currency = "INR" | "USD";

export type TransactionType =
  | "BUY"
  | "SELL"
  | "SIP"
  | "DIVIDEND"
  | "INTEREST"
  | "BONUS"
  | "SPLIT";

export type PpfEntryKind = "DEPOSIT" | "INTEREST";

export type GoldForm = "coin" | "bar" | "jewellery" | "biscuit";

export type Account = {
  id: number;
  name: string;
  broker_type: BrokerType;
  currency: Currency;
  notes: string | null;
  last_imported_at: string | null;
  created_at: string;
  updated_at: string;
};
export type AccountCreate = {
  name: string;
  broker_type: BrokerType;
  currency?: Currency;
  notes?: string | null;
};
export type AccountUpdate = Partial<Pick<AccountCreate, "name" | "currency" | "notes">>;

export type Asset = {
  id: number;
  isin: string | null;
  ticker: string | null;
  name: string;
  asset_class: AssetClass;
  exchange: string | null;
  currency: Currency;
  excluded_from_portfolio: boolean;
  created_at: string;
  updated_at: string;
};
export type AssetCreate = {
  name: string;
  asset_class: AssetClass;
  isin?: string | null;
  ticker?: string | null;
  exchange?: string | null;
  currency?: Currency;
};

export type Transaction = {
  id: number;
  account_id: number;
  asset_id: number;
  type: TransactionType;
  trade_date: string; // YYYY-MM-DD
  qty: string;
  price_native: string;
  amount_native: string;
  fees_native: string;
  native_currency: Currency;
  external_ref: string | null;
  import_id: number | null;
  notes: string | null;
  created_at: string;
  updated_at: string;
};
export type TransactionCreate = {
  account_id: number;
  asset_id: number;
  type: TransactionType;
  trade_date: string;
  qty?: string;
  price_native?: string;
  amount_native?: string;
  fees_native?: string;
  native_currency?: Currency;
  external_ref?: string | null;
  notes?: string | null;
};

export type PpfEntry = {
  id: number;
  account_id: number;
  entry_date: string;
  kind: PpfEntryKind;
  amount: string;
  fy: string;
  notes: string | null;
  created_at: string;
  updated_at: string;
};
export type PpfEntryCreate = {
  account_id: number;
  entry_date: string;
  kind: PpfEntryKind;
  amount: string;
  fy?: string | null;
  notes?: string | null;
};

export type GoldHolding = {
  id: number;
  account_id: number;
  form: GoldForm;
  grams: string;
  purity: string;
  purchase_date: string;
  purchase_price_inr: string;
  making_charges_inr: string;
  gst_inr: string;
  notes: string | null;
  created_at: string;
  updated_at: string;
};
export type GoldHoldingCreate = {
  account_id: number;
  form: GoldForm;
  grams: string;
  purity?: string;
  purchase_date: string;
  purchase_price_inr: string;
  making_charges_inr?: string;
  gst_inr?: string;
  notes?: string | null;
};

export type Holding = {
  asset_id: number;
  asset_name: string;
  ticker: string | null;
  isin: string | null;
  asset_class: AssetClass;
  currency: Currency;
  qty: string;
  avg_cost_native: string;
  total_cost_native: string;
  realized_pnl_native: string;
  dividends_received_native: string;
  latest_price_native: string | null;
  latest_price_as_of: string | null;
  manual_price: boolean;
  excluded_from_portfolio: boolean;
};
export type HoldingsResponse = { items: Holding[] };

export type ImportSummary = {
  rows_processed: number;
  assets_created: number;
  transactions_created: number;
  transactions_skipped: number;
  warnings?: string[];
};
export type ImportResult = {
  id: number;
  source: string;
  file_hash: string;
  created_at: string;
  reverted_at: string | null;
  summary: ImportSummary;
  duplicate: boolean;
};
export type ImportListItem = {
  id: number;
  source: string;
  file_hash: string;
  created_at: string;
  reverted_at: string | null;
  summary: ImportSummary | null;
};
export type OverdueAccount = {
  account_id: number;
  name: string;
  broker_type: BrokerType;
  last_imported_at: string | null;
  days_since: number | null;
};
export type RemindersResponse = {
  threshold_days: number;
  overdue: OverdueAccount[];
};
export type MfcentralManualEntry = {
  folio: string;
  scheme: string;
  invested: string; // decimals as strings to preserve precision
  units: string;
  nav: string;
  nav_date: string; // YYYY-MM-DD
  isin?: string | null;
  scheme_code?: string | null;
};
export type MfcentralManualRequest = {
  as_of?: string; // YYYY-MM-DD
  entries: MfcentralManualEntry[];
};

// ----- Phase 5/6 analytics, tax, goals -----

export type PortfolioSummary = {
  total_invested_inr: string;
  total_value_inr: string;
  unrealized_pnl_inr: string;
  realized_pnl_inr: string;
  dividends_inr: string;
  fx_inr_used: string | null;
  missing_prices: number;
  xirr: string | null;
  tradable_value_inr: string;
  ppf_balance_inr: string;
  gold_value_inr: string;
  gold_grams: string;
  gold_spot_per_gram_inr: string | null;
  gold_uses_cost_basis: boolean;
  gold_spot_source: "manual" | "auto" | null;
  gold_spot_updated_at: string | null;
};

export type UserSettings = {
  gold_price_per_gram_inr: string | null;
};

export type AllocationBucket = {
  key: string;
  label: string;
  value_inr: string;
};
export type AllocationResponse = {
  dimension: string;
  total_inr: string;
  buckets: AllocationBucket[];
};

export type AssetXirr = {
  asset_id: number;
  asset_name: string;
  xirr: string | null;
};

// ----- Advisor bot -----

export type AdvisorIntent =
  | "bad_investment_review"
  | "allocation_advice"
  | "market_movers"
  | "next_surge_ideas";

export type AdvisorVerdict =
  | "KEEP"
  | "REVIEW"
  | "TRIM"
  | "EXIT_CANDIDATE"
  | "INFO";

export type AdvisorFinding = {
  title: string;
  verdict: AdvisorVerdict;
  asset_ref: number | null;
  why: string;
  evidence: string[];
  next_step: string;
};

export type AdvisorResponse = {
  intent: AdvisorIntent | "refusal";
  summary: string;
  findings: AdvisorFinding[];
  questions_for_user: string[];
  disclaimer: string;
};

export type AdvisorConfig = {
  llm_configured: boolean;
  news_configured: boolean;
  llm_model: string;
  daily_call_limit: number;
};

export type AdvisorProfile = {
  age?: number | null;
  investment_horizon_years?: number | null;
  risk_tolerance?: "low" | "moderate" | "high" | null;
  monthly_sip_capacity_inr?: number | null;
};

export type AdvisorAskRequest = {
  intent: AdvisorIntent;
  question: string;
  profile?: AdvisorProfile | null;
};

export type CGainRow = {
  asset_id: number;
  asset_name: string;
  ticker: string | null;
  asset_class: AssetClass;
  sale_date: string;
  purchase_date: string;
  holding_days: number;
  qty: string;
  cost_basis: string;
  proceeds: string;
  gain: string;
  bucket: "STCG" | "LTCG";
};
export type CGainReport = {
  fy: string;
  rows: CGainRow[];
  stcg_total: string;
  ltcg_total: string;
};

export type Goal = {
  id: number;
  name: string;
  target_amount_inr: string;
  target_date: string;
  asset_class_filter: AssetClass[] | null;
  notes: string | null;
  created_at: string;
  updated_at: string;
};
export type GoalCreate = {
  name: string;
  target_amount_inr: string;
  target_date: string;
  asset_class_filter?: AssetClass[] | null;
  notes?: string | null;
};
export type GoalProgress = {
  goal: Goal;
  current_value_inr: string;
  progress_pct: string;
  remaining_inr: string;
  days_remaining: number;
};

export type RefreshResult = {
  source: string;
  status: "ok" | "error";
  detail?: string;
  prices_upserted?: number;
  fx_upserted?: number;
  note?: string;
};
export type ProviderStatus = {
  source: string;
  last_ok: string | null;
  age_seconds: number | null;
  is_stale: boolean;
  threshold_seconds: number;
  in_progress: boolean;
};
export type RefreshStatusResponse = {
  now: string;
  providers: ProviderStatus[];
};
export type AutoRefreshResponse = {
  triggered: string[];
  skipped: string[];
  in_progress: string[];
};
export type LatestPriceRow = {
  asset_id: number;
  as_of: string;
  close_native: string;
  currency: Currency;
};
export type LatestFxRow = { pair: string; as_of: string; rate: string };

export type MarketIndexRow = {
  symbol: string;
  label: string;
  value: string | null;
  change_pct: number | null;
  currency: string;
};

export type ManualPriceRequest = {
  asset_id: number;
  close_native: string;
  as_of?: string;
};
export type ManualPriceResponse = {
  asset_id: number;
  as_of: string;
  close_native: string;
  currency: Currency;
};

function qs(params: Record<string, string | number | boolean | null | undefined>): string {
  const usp = new URLSearchParams();
  for (const [k, v] of Object.entries(params)) {
    if (v === undefined || v === null || v === "") continue;
    usp.set(k, String(v));
  }
  const s = usp.toString();
  return s ? `?${s}` : "";
}

export const api = {
  health: () => request<{ status: string }>("/health"),
  login: (email: string, password: string) =>
    request<TokenResponse>("/auth/login", {
      method: "POST",
      body: JSON.stringify({ email, password }),
    }),
  register: (email: string, password: string) =>
    request<UserPublic>("/auth/register", {
      method: "POST",
      body: JSON.stringify({ email, password }),
    }),
  googleLogin: (idToken: string) =>
    request<TokenResponse>("/auth/google", {
      method: "POST",
      body: JSON.stringify({ id_token: idToken }),
    }),
  logout: () => request<void>("/auth/logout", { method: "POST" }),
  me: () => request<UserPublic>("/auth/me"),

  // Accounts
  listAccounts: () => request<Account[]>("/accounts"),
  createAccount: (body: AccountCreate) =>
    request<Account>("/accounts", { method: "POST", body: JSON.stringify(body) }),
  updateAccount: (id: number, body: AccountUpdate) =>
    request<Account>(`/accounts/${id}`, { method: "PATCH", body: JSON.stringify(body) }),
  deleteAccount: (id: number) =>
    request<void>(`/accounts/${id}`, { method: "DELETE" }),

  // Assets
  listAssets: (q?: string) => request<Asset[]>(`/assets${qs({ q })}`),
  createAsset: (body: AssetCreate) =>
    request<Asset>("/assets", { method: "POST", body: JSON.stringify(body) }),
  updateAsset: (id: number, body: Partial<AssetCreate> & { excluded_from_portfolio?: boolean }) =>
    request<Asset>(`/assets/${id}`, { method: "PATCH", body: JSON.stringify(body) }),
  deleteAsset: (id: number) => request<void>(`/assets/${id}`, { method: "DELETE" }),

  // Transactions
  listTransactions: (params: { account_id?: number; asset_id?: number } = {}) =>
    request<Transaction[]>(`/transactions${qs(params)}`),
  createTransaction: (body: TransactionCreate) =>
    request<Transaction>("/transactions", { method: "POST", body: JSON.stringify(body) }),
  deleteTransaction: (id: number) =>
    request<void>(`/transactions/${id}`, { method: "DELETE" }),

  // PPF
  listPpfEntries: (params: { account_id?: number; fy?: string } = {}) =>
    request<PpfEntry[]>(`/ppf/entries${qs(params)}`),
  createPpfEntry: (body: PpfEntryCreate) =>
    request<PpfEntry>("/ppf/entries", { method: "POST", body: JSON.stringify(body) }),
  deletePpfEntry: (id: number) =>
    request<void>(`/ppf/entries/${id}`, { method: "DELETE" }),

  // Gold
  listGoldHoldings: (params: { account_id?: number } = {}) =>
    request<GoldHolding[]>(`/gold/holdings${qs(params)}`),
  createGoldHolding: (body: GoldHoldingCreate) =>
    request<GoldHolding>("/gold/holdings", { method: "POST", body: JSON.stringify(body) }),
  deleteGoldHolding: (id: number) =>
    request<void>(`/gold/holdings/${id}`, { method: "DELETE" }),

  // Holdings (derived)
  getHoldings: (params: { account_id?: number; include_closed?: boolean } = {}) =>
    request<HoldingsResponse>(`/holdings${qs(params)}`),

  // Imports
  importZerodha: (account_id: number, file: File) =>
    uploadFile<ImportResult>(`/imports/zerodha?account_id=${account_id}`, file),
  importZerodhaDividends: (account_id: number, file: File) =>
    uploadFile<ImportResult>(`/imports/zerodha/dividends?account_id=${account_id}`, file),
  importVested: (account_id: number, file: File) =>
    uploadFile<ImportResult>(`/imports/vested?account_id=${account_id}`, file),
  importCas: async (password: string, file: File) => {
    incLoading();
    try {
      const headers = new Headers();
      const token = getToken();
      if (token) headers.set("Authorization", `Bearer ${token}`);
      const fd = new FormData();
      if (password) {
        fd.append("password", password);
      }
      fd.append("file", file);
      const resp = await fetch(`${API_BASE_URL}/api/v1/imports/cas`, {
        method: "POST",
        headers,
        body: fd,
        credentials: "include",
      });
      const contentType = resp.headers.get("Content-Type") || "";
      const body = contentType.includes("application/json") ? await resp.json() : await resp.text();
      if (!resp.ok) {
        const detail =
          typeof body === "object" && body !== null && "detail" in body
            ? (body as { detail: unknown }).detail
            : body;
        const message =
          typeof detail === "string" ? detail : `Upload failed with status ${resp.status}`;
        throw new ApiError(resp.status, message, detail);
      }
      return body as ImportResult;
    } finally {
      decLoading();
    }
  },
  importMfcentral: async (password: string, file: File) => {
    incLoading();
    try {
      const headers = new Headers();
      const token = getToken();
      if (token) headers.set("Authorization", `Bearer ${token}`);
      const fd = new FormData();
      if (password) {
        fd.append("password", password);
      }
      fd.append("file", file);
      const resp = await fetch(`${API_BASE_URL}/api/v1/imports/mfcentral`, {
        method: "POST",
        headers,
        body: fd,
        credentials: "include",
      });
      const contentType = resp.headers.get("Content-Type") || "";
      const body = contentType.includes("application/json") ? await resp.json() : await resp.text();
      if (!resp.ok) {
        const detail =
          typeof body === "object" && body !== null && "detail" in body
            ? (body as { detail: unknown }).detail
            : body;
        const message =
          typeof detail === "string" ? detail : `Upload failed with status ${resp.status}`;
        throw new ApiError(resp.status, message, detail);
      }
      return body as ImportResult;
    } finally {
      decLoading();
    }
  },
  importMfcentralManual: (payload: MfcentralManualRequest) =>
    request<ImportResult>("/imports/mfcentral/manual", {
      method: "POST",
      body: JSON.stringify(payload),
    }),
  listImports: () => request<ImportListItem[]>("/imports"),
  revertImport: (id: number) =>
    request<ImportListItem>(`/imports/${id}/revert`, { method: "POST" }),
  reminders: (days?: number) =>
    request<RemindersResponse>(`/imports/reminders${qs({ days })}`),

  // Analytics
  summary: () => request<PortfolioSummary>("/analytics/summary"),
  allocation: (dimension: "asset_class" | "account" = "asset_class") =>
    request<AllocationResponse>(`/analytics/allocation${qs({ dimension })}`),
  xirrPerAsset: () => request<AssetXirr[]>("/analytics/xirr"),

  // Tax
  cgains: (fy?: string) => request<CGainReport>(`/tax/cgains${qs({ fy })}`),

  // Goals
  listGoals: () => request<Goal[]>("/goals"),
  createGoal: (body: GoalCreate) =>
    request<Goal>("/goals", { method: "POST", body: JSON.stringify(body) }),
  updateGoal: (id: number, body: Partial<GoalCreate>) =>
    request<Goal>(`/goals/${id}`, { method: "PATCH", body: JSON.stringify(body) }),
  deleteGoal: (id: number) => request<void>(`/goals/${id}`, { method: "DELETE" }),
  goalProgress: (id: number) => request<GoalProgress>(`/goals/${id}/progress`),

  // Admin (price refresh)
  refreshSource: (source: string) =>
    request<RefreshResult>(`/admin/refresh/${source}`, { method: "POST" }),
  refreshAuto: () =>
    request<AutoRefreshResponse>("/admin/refresh/auto", { method: "POST" }),
  refreshStatus: () => request<RefreshStatusResponse>("/admin/refresh/status"),
  getSettings: () => request<UserSettings>("/admin/settings"),
  updateSettings: (body: Partial<UserSettings>) =>
    request<UserSettings>("/admin/settings", { method: "PATCH", body: JSON.stringify(body) }),
  latestPrices: () => request<LatestPriceRow[]>("/admin/prices/latest"),
  latestFx: () => request<LatestFxRow[]>("/admin/fx/latest"),
  marketIndices: () => request<MarketIndexRow[]>("/admin/market/indices"),
  setManualPrice: (body: ManualPriceRequest) =>
    request<ManualPriceResponse>("/admin/prices/manual", {
      method: "POST",
      body: JSON.stringify(body),
    }),
  clearManualPrice: (asset_id: number) =>
    request<void>(`/admin/prices/manual/${asset_id}`, { method: "DELETE" }),

  // Advisor bot
  advisorConfig: () => request<AdvisorConfig>("/advisor/config"),
  advisorAsk: (body: AdvisorAskRequest) =>
    request<AdvisorResponse>("/advisor/ask", {
      method: "POST",
      body: JSON.stringify(body),
    }),
};

async function uploadFile<T>(path: string, file: File): Promise<T> {
  incLoading();
  try {
    const headers = new Headers();
    const token = getToken();
    if (token) headers.set("Authorization", `Bearer ${token}`);
    const fd = new FormData();
    fd.append("file", file);
    // Don't set Content-Type — browser provides multipart boundary.
    const resp = await fetch(`${API_BASE_URL}/api/v1${path}`, {
      method: "POST",
      headers,
      body: fd,
      credentials: "include",
    });
    const contentType = resp.headers.get("Content-Type") || "";
    const body = contentType.includes("application/json") ? await resp.json() : await resp.text();
    if (!resp.ok) {
      const detail =
        typeof body === "object" && body !== null && "detail" in body
          ? (body as { detail: unknown }).detail
          : body;
      const message =
        typeof detail === "string" ? detail : `Upload failed with status ${resp.status}`;
      throw new ApiError(resp.status, message, detail);
    }
    return body as T;
  } finally {
    decLoading();
  }
}
