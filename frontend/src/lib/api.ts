const API_URL = process.env.NEXT_PUBLIC_API_URL ?? "http://localhost:8010";

export type Category = "goods" | "works" | "consulting services" | "non-consulting services";
export type Verdict = "fit" | "maybe" | "no";

export interface Tender {
  id: string;
  source: string;
  url: string;
  title: string;
  notice_type: string;
  category: Category | null;
  method: string | null;
  buyer: string | null;
  country: string | null;
  location: string | null;
  reference: string | null;
  project: string | null;
  published_on: string | null;
  deadline: string | null;
  deadline_note: string | null;
}

export interface TenderPage {
  total: number;
  items: Tender[];
}

export interface ProfileInput {
  name: string;
  description: string;
  keywords: string[];
  exclude: string[];
  categories: Category[];
  regions: string[];
}

export interface Profile extends ProfileInput {
  id: string;
  created_at: string;
  updated_at: string;
}

export interface CreatedProfile extends Profile {
  edit_token: string;
}

export interface Candidate {
  tender: Tender;
  score: number;
  matched: string[];
}

export interface MatchResult {
  tender: Tender;
  verdict: Verdict;
  reason: string;
  score: number;
  matched: string[];
  model: string;
  judged_at: string;
}

export interface MatchRun {
  judged: number;
  fit: number;
  maybe: number;
  no: number;
  left: number;
}

export interface ProfileOptions {
  categories: Category[];
  regions: string[];
}

export class ApiError extends Error {
  constructor(
    public status: number,
    message: string,
  ) {
    super(message);
  }
}

/** A readable message from FastAPI's error bodies (a string, or a list of field errors). */
function messageFrom(body: unknown, status: number): string {
  const detail = (body as { detail?: unknown } | null)?.detail;
  if (typeof detail === "string") return detail;
  if (Array.isArray(detail) && detail.length) {
    return detail
      .map((item: { loc?: (string | number)[]; msg?: string }) => {
        const field = item.loc?.filter((part) => part !== "body").join(" ") ?? "";
        return `${field ? `${field}: ` : ""}${(item.msg ?? "").replace(/^Value error, /, "")}`;
      })
      .join("; ");
  }
  return status >= 500 ? "The server had a problem. Try again in a minute." : `Request failed (${status})`;
}

async function request<T>(path: string, init: RequestInit & { key?: string } = {}): Promise<T> {
  const headers = new Headers(init.headers);
  if (init.body) headers.set("Content-Type", "application/json");
  if (init.key) headers.set("X-Edit-Token", init.key);
  let response: Response;
  try {
    response = await fetch(`${API_URL}${path}`, { ...init, headers });
  } catch {
    throw new ApiError(0, "Could not reach the server. It may be waking up: try again in a minute.");
  }
  if (response.status === 204) return undefined as T;
  const body = await response.json().catch(() => null);
  if (!response.ok) throw new ApiError(response.status, messageFrom(body, response.status));
  return body as T;
}

export const api = {
  options: () => request<ProfileOptions>("/profile-options"),
  tenders: (params: { q?: string; limit?: number } = {}) => {
    const query = new URLSearchParams({ limit: String(params.limit ?? 10) });
    if (params.q) query.set("q", params.q);
    return request<TenderPage>(`/tenders?${query}`);
  },
  createProfile: (input: ProfileInput) =>
    request<CreatedProfile>("/companies", { method: "POST", body: JSON.stringify(input) }),
  profile: (id: string) => request<Profile>(`/companies/${id}`),
  updateProfile: (id: string, key: string, input: ProfileInput) =>
    request<Profile>(`/companies/${id}`, { method: "PUT", key, body: JSON.stringify(input) }),
  deleteProfile: (id: string, key: string) => request<void>(`/companies/${id}`, { method: "DELETE", key }),
  candidates: (id: string) => request<Candidate[]>(`/companies/${id}/candidates?limit=50`),
  matches: (id: string) => request<MatchResult[]>(`/companies/${id}/matches`),
  runMatching: (id: string, key: string) => request<MatchRun>(`/companies/${id}/match`, { method: "POST", key }),
  telegramStatus: (id: string) =>
    request<{ connected: boolean; linked_at: string | null }>(`/companies/${id}/telegram`),
  telegramLink: (id: string, key: string) =>
    request<{ url: string; expires_at: string }>(`/companies/${id}/telegram-link`, { method: "POST", key }),
};
