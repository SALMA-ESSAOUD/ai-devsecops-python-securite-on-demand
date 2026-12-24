import { API_BASE_URL } from '../config/api';
import { clearTokens, getRefreshToken, getToken, saveTokens } from './token';

export class ApiError extends Error {
  constructor(
    public status: number,
    msg: string,
  ) {
    super(msg);
  }
}

// ── Fin de session ───────────────────────────────────────────────────────────

let surSessionExpiree: (() => void) | null = null;

/** Prévient l'interface quand la session est perdue (retour à la connexion). */
export function ecouterSessionExpiree(rappel: () => void): () => void {
  surSessionExpiree = rappel;
  return () => {
    if (surSessionExpiree === rappel) surSessionExpiree = null;
  };
}

// ── Requêtes ─────────────────────────────────────────────────────────────────

function envoyer(path: string, init: RequestInit, token: string | null): Promise<Response> {
  // Un chemin seulement : « //hote » ou une URL complète enverraient le jeton
  // à un autre serveur.
  if (!path.startsWith('/') || path.startsWith('//')) throw new Error('Chemin API invalide');
  return fetch(`${API_BASE_URL}${path}`, {
    ...init,
    headers: {
      'Content-Type': 'application/json',
      ...(token ? { Authorization: `Bearer ${token}` } : {}),
      ...(init.headers ?? {}),
    },
  });
}

function verifier(res: Response): void {
  if (res.status === 401) throw new ApiError(401, 'Session expirée, reconnectez-vous');
  if (res.status === 429) throw new ApiError(429, 'Trop de requêtes, réessayez plus tard');
  if (!res.ok) throw new ApiError(res.status, `Erreur API ${res.status}`);
}

async function lire<T>(res: Response): Promise<T> {
  verifier(res);
  if (res.status === 204) return undefined as T;
  return res.json() as Promise<T>;
}

// ── Rafraîchissement ─────────────────────────────────────────────────────────

let rafraichissement: Promise<string | null> | null = null;

async function rafraichir(): Promise<string | null> {
  const refresh = await getRefreshToken();
  if (!refresh) return null;
  const res = await envoyer(
    '/api/auth/refresh/',
    { method: 'POST', body: JSON.stringify({ refresh }) },
    null,
  );
  // Seul un refus du jeton met fin à la session. Une panne ou un 429 remonte
  // comme une erreur ordinaire : l'utilisateur garde sa session.
  if (res.status === 400 || res.status === 401) return null;
  const data = await lire<{ access: string; refresh: string }>(res);
  // Déconnexion pendant l'appel : ne pas réenregistrer une session fermée.
  if ((await getRefreshToken()) !== refresh) return null;
  await saveTokens(data.access, data.refresh);
  return data.access;
}

/**
 * Un seul rafraîchissement à la fois. L'API révoque l'ancien refresh à chaque
 * rotation : deux appels parallèles déconnecteraient l'utilisateur.
 */
function rafraichirUneFois(): Promise<string | null> {
  rafraichissement ??= rafraichir().finally(() => {
    rafraichissement = null;
  });
  return rafraichissement;
}

/** Requête authentifiée : sur un 401, rafraîchit le jeton et rejoue une fois. */
async function envoyerAuthentifie(path: string, init: RequestInit): Promise<Response> {
  const token = await getToken();
  const res = await envoyer(path, init, token);
  if (res.status !== 401) return res;

  // Un autre écran a pu rafraîchir le jeton pendant cette requête.
  const actuel = await getToken();
  const nouveau = actuel && actuel !== token ? actuel : await rafraichirUneFois();
  const rejeu = nouveau ? await envoyer(path, init, nouveau) : res;
  if (rejeu.status === 401) {
    await clearTokens();
    surSessionExpiree?.();
  }
  return rejeu;
}

export async function apiFetch<T>(path: string, init: RequestInit = {}): Promise<T> {
  return lire<T>(await envoyerAuthentifie(path, init));
}

/** Télécharge un fichier avec les mêmes contrôles, et refuse un autre type. */
export async function apiFichier(path: string, type: string): Promise<Uint8Array> {
  const res = await envoyerAuthentifie(path, {});
  verifier(res);
  if (!(res.headers.get('Content-Type') ?? '').startsWith(type)) {
    throw new Error('Type de fichier inattendu');
  }
  return new Uint8Array(await res.arrayBuffer());
}

/** Requête sans jeton (connexion, code MFA) : aucun rafraîchissement. */
export async function apiPublic<T>(path: string, corps: unknown): Promise<T> {
  return lire<T>(await envoyer(path, { method: 'POST', body: JSON.stringify(corps) }, null));
}
