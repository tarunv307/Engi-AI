export const API_V1_URL =
  process.env.NEXT_PUBLIC_API_URL || "http://localhost:8000/api/v1";

export function getAuthToken(): string | null {
  if (typeof window === "undefined") return null;
  return window.localStorage.getItem("engiai3_access_token");
}

export function setAuthSession(accessToken: string, refreshToken: string, user: AuthUser) {
  if (typeof window === "undefined") return;
  window.localStorage.setItem("engiai3_access_token", accessToken);
  window.localStorage.setItem("engiai3_refresh_token", refreshToken);
  window.localStorage.setItem("engiai3_user", JSON.stringify(user));
}

export function clearAuthSession() {
  if (typeof window === "undefined") return;
  window.localStorage.removeItem("engiai3_access_token");
  window.localStorage.removeItem("engiai3_refresh_token");
  window.localStorage.removeItem("engiai3_user");
}

export function getStoredUser(): AuthUser | null {
  if (typeof window === "undefined") return null;
  const raw = window.localStorage.getItem("engiai3_user");
  if (!raw) return null;
  try {
    return JSON.parse(raw) as AuthUser;
  } catch {
    return null;
  }
}

export interface AuthUser {
  id: number;
  email: string;
  full_name: string;
  role_name: string;
}

export async function apiFetch<T>(path: string, init: RequestInit = {}): Promise<T> {
  const token = getAuthToken();
  const headers = new Headers(init.headers);
  if (token) {
    headers.set("Authorization", `Bearer ${token}`);
  }
  if (!(init.body instanceof FormData) && !headers.has("Content-Type")) {
    headers.set("Content-Type", "application/json");
  }

  const res = await fetch(`${API_V1_URL}${path}`, {
    ...init,
    headers,
    cache: "no-store",
  });
  if (!res.ok) {
    const text = await res.text();
    let msg = text;
    try {
      const parsed = JSON.parse(text);
      msg = parsed.detail || text;
    } catch {
      // keep raw text
    }
    throw new Error(msg || `HTTP ${res.status}`);
  }
  return res.json();
}
