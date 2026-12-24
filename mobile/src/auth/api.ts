import { ApiError, apiFetch, apiPublic } from '../api/client';
import { clearTokens, getRefreshToken, saveTokens } from '../api/token';

export type Utilisateur = { id: string; email: string; role: 'client' | 'admin' };

type ReponseConnexion =
  | { mfa_requis: true; mfa_jeton: string }
  | { mfa_requis?: undefined; access: string; refresh: string };

/** Première étape. Renvoie le ticket MFA si un code est attendu, sinon null. */
export async function connexion(email: string, password: string): Promise<string | null> {
  const rep = await apiPublic<ReponseConnexion>('/api/auth/connexion/', { email, password });
  if (rep.mfa_requis) return rep.mfa_jeton;
  await saveTokens(rep.access, rep.refresh);
  return null;
}

/** Deuxième étape : l'API n'émet les jetons qu'ici, si le code est bon. */
export async function connexionMfa(mfaJeton: string, code: string): Promise<void> {
  const rep = await apiPublic<{ access: string; refresh: string }>('/api/auth/mfa/connexion/', {
    mfa_jeton: mfaJeton,
    code,
  });
  await saveTokens(rep.access, rep.refresh);
}

export const moi = () => apiFetch<Utilisateur>('/api/auth/moi/');

/**
 * Révoque le refresh côté serveur, puis efface les jetons du téléphone dans
 * tous les cas : hors ligne, l'utilisateur doit pouvoir se déconnecter.
 */
export async function deconnexion(): Promise<void> {
  try {
    // Un premier appel authentifié renouvelle au besoin le jeton d'accès, donc
    // le refresh : il faut lire le refresh à révoquer APRÈS.
    await moi();
    const refresh = await getRefreshToken();
    await apiFetch('/api/auth/deconnexion/', {
      method: 'POST',
      body: JSON.stringify({ refresh }),
    });
  } catch {
    // Rien à afficher : la session locale est fermée ci-dessous.
  } finally {
    await clearTokens();
  }
}

/** Message affichable, sans détail technique ni indice sur l'existence du compte. */
export function messageErreur(erreur: unknown, etape: 'motdepasse' | 'code'): string {
  if (!(erreur instanceof ApiError)) {
    return 'Impossible de contacter le serveur. Réessayez plus tard.';
  }
  if (erreur.status === 429) {
    return 'Trop de tentatives. Patientez 15 minutes avant de réessayer.';
  }
  if (erreur.status >= 500) return 'Le serveur est indisponible. Réessayez plus tard.';
  if (etape === 'motdepasse') return 'Identifiants incorrects.';
  return erreur.status === 401
    ? 'Session de connexion expirée. Reconnectez-vous.'
    : 'Code incorrect.';
}
