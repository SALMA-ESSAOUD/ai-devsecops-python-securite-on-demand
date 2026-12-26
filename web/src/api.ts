/**
 * Client HTTP minimal pour les appels à l'API Django REST.
 *
 * - Stocke access/refresh dans sessionStorage : effacés à la fermeture de
 *   l'onglet et propres à lui (Keychain/Keystore sur mobile — ENF-S11).
 * - Rafraîchit automatiquement l'access token expiré (rotation).
 * - N'expose jamais les tokens dans les logs ni les URLs.
 */

const BASE = "/api";

// ── Stockage des tokens ───────────────────────────────────────────────────────

// Anciennes versions : jetons laissés dans localStorage, à effacer.
localStorage.removeItem("access");
localStorage.removeItem("refresh");

export function getAccessToken(): string | null {
  return sessionStorage.getItem("access");
}

export function getRefreshToken(): string | null {
  return sessionStorage.getItem("refresh");
}

export function saveTokens(access: string, refresh: string): void {
  sessionStorage.setItem("access", access);
  sessionStorage.setItem("refresh", refresh);
}

export function clearTokens(): void {
  sessionStorage.removeItem("access");
  sessionStorage.removeItem("refresh");
}

// ── Rafraîchissement automatique ──────────────────────────────────────────────

async function refreshAccessToken(): Promise<string | null> {
  const refresh = getRefreshToken();
  if (!refresh) return null;
  const res = await fetch(`${BASE}/auth/refresh/`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ refresh }),
  });
  if (!res.ok) {
    clearTokens();
    return null;
  }
  const data = (await res.json()) as { access: string; refresh: string };
  saveTokens(data.access, data.refresh);
  return data.access;
}

// ── Requête authentifiée (retry sur 401) ─────────────────────────────────────

export async function apiFetch(
  path: string,
  options: RequestInit = {}
): Promise<Response> {
  const token = getAccessToken();
  const headers = new Headers(options.headers ?? {});
  // FormData (dépôt de fichier) : le navigateur fixe lui-même le
  // Content-Type multipart avec sa frontière ; ne pas l'écraser.
  if (!(options.body instanceof FormData)) {
    headers.set("Content-Type", "application/json");
  }
  if (token) headers.set("Authorization", `Bearer ${token}`);

  let res = await fetch(`${BASE}${path}`, { ...options, headers });

  // Si 401 → on tente un refresh puis on réessaie une fois
  if (res.status === 401) {
    const newToken = await refreshAccessToken();
    if (newToken) {
      headers.set("Authorization", `Bearer ${newToken}`);
      res = await fetch(`${BASE}${path}`, { ...options, headers });
    }
  }
  return res;
}

// ── Appels nommés ─────────────────────────────────────────────────────────────

export async function apiInscription(email: string, password: string) {
  return fetch(`${BASE}/auth/inscription/`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ email, password }),
  });
}

export async function apiConnexion(email: string, password: string) {
  return fetch(`${BASE}/auth/connexion/`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ email, password }),
  });
}

export async function apiConnexionMfa(mfaJeton: string, code: string) {
  return fetch(`${BASE}/auth/mfa/connexion/`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ mfa_jeton: mfaJeton, code }),
  });
}

export async function apiDeconnexion() {
  const refresh = getRefreshToken();
  return apiFetch("/auth/deconnexion/", {
    method: "POST",
    body: JSON.stringify({ refresh }),
  });
}

export async function apiChangerMotDePasse(password: string, newPassword: string) {
  return apiFetch("/auth/mot-de-passe/", {
    method: "POST",
    body: JSON.stringify({ password, new_password: newPassword }),
  });
}

export async function apiChangerEmail(password: string, email: string) {
  return apiFetch("/auth/email/", {
    method: "POST",
    body: JSON.stringify({ password, email }),
  });
}

export async function apiConfirmerEmail(jeton: string) {
  return fetch(`${BASE}/auth/email/confirmer/`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ jeton }),
  });
}

export async function apiMoi() {
  return apiFetch("/auth/moi/");
}
