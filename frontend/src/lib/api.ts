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

async function tryRefreshToken(): Promise<string | null> {
  if (typeof window === "undefined") return null;
  const refreshToken = window.localStorage.getItem("engiai3_refresh_token");
  if (!refreshToken) return null;
  try {
    const res = await fetch(`${API_V1_URL}/auth/refresh`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ refresh_token: refreshToken }),
      cache: "no-store",
    });
    if (!res.ok) return null;
    const data = (await res.json()) as {
      access_token: string;
      refresh_token: string;
    };
    window.localStorage.setItem("engiai3_access_token", data.access_token);
    window.localStorage.setItem("engiai3_refresh_token", data.refresh_token);
    return data.access_token;
  } catch {
    return null;
  }
}

export async function apiFetch<T>(
  path: string,
  init: RequestInit = {},
  retryOnAuth: boolean = true
): Promise<T> {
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

  if (res.status === 401 && retryOnAuth && !path.startsWith("/auth/")) {
    const newToken = await tryRefreshToken();
    if (newToken) {
      return apiFetch<T>(path, init, false);
    }
    clearAuthSession();
    if (typeof window !== "undefined") {
      window.location.replace("/login");
    }
  }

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

export async function openAuthenticatedBlob(
  path: string,
  downloadFilename?: string
): Promise<void> {
  const token = getAuthToken();
  const headers = new Headers();
  if (token) {
    headers.set("Authorization", `Bearer ${token}`);
  }
  const res = await fetch(`${API_V1_URL}${path}`, {
    headers,
    cache: "no-store",
  });
  if (!res.ok) {
    throw new Error(`Failed to fetch file (HTTP ${res.status})`);
  }
  const blob = await res.blob();
  const url = URL.createObjectURL(blob);
  if (downloadFilename) {
    const a = document.createElement("a");
    a.href = url;
    a.download = downloadFilename;
    a.click();
    setTimeout(() => URL.revokeObjectURL(url), 1000);
  } else {
    window.open(url, "_blank", "noopener,noreferrer");
    setTimeout(() => URL.revokeObjectURL(url), 60000);
  }
}
