import {
  createContext,
  useCallback,
  useContext,
  useEffect,
  useMemo,
  useState,
  type ReactNode,
} from 'react';

import { ecouterSessionExpiree } from '../api/client';
import { clearTokens, getRefreshToken } from '../api/token';
import * as auth from './api';

type Etat = 'chargement' | 'deconnecte' | 'connecte';

type Session = {
  etat: Etat;
  /** Vrai si la session s'est fermée seule : l'écran de connexion l'explique. */
  expiree: boolean;
  /** Renvoie le ticket MFA si un code est attendu, sinon null (connecté). */
  seConnecter: (email: string, password: string) => Promise<string | null>;
  validerCode: (mfaJeton: string, code: string) => Promise<void>;
  seDeconnecter: () => Promise<void>;
};

const Contexte = createContext<Session | null>(null);

/**
 * État de session pour l'affichage uniquement. Les droits sont vérifiés par
 * l'API à chaque requête (OWASP M3) : modifier l'app n'ouvre aucun accès.
 */
export function AuthProvider({ children }: { children: ReactNode }) {
  const [etat, setEtat] = useState<Etat>('chargement');
  const [expiree, setExpiree] = useState(false);

  useEffect(() => {
    const arreter = ecouterSessionExpiree(() => {
      setExpiree(true);
      setEtat('deconnecte');
    });
    getRefreshToken()
      .then((jeton) => setEtat(jeton ? 'connecte' : 'deconnecte'))
      .catch(async () => {
        // Stockage illisible (clé du Keystore invalidée) : on repart de zéro.
        await clearTokens().catch(() => undefined);
        setEtat('deconnecte');
      });
    return arreter;
  }, []);

  const ouvrir = useCallback(() => {
    setExpiree(false);
    setEtat('connecte');
  }, []);

  const session = useMemo<Session>(
    () => ({
      etat,
      expiree,
      seConnecter: async (email, password) => {
        const ticket = await auth.connexion(email, password);
        if (!ticket) ouvrir();
        return ticket;
      },
      validerCode: async (mfaJeton, code) => {
        await auth.connexionMfa(mfaJeton, code);
        ouvrir();
      },
      seDeconnecter: async () => {
        await auth.deconnexion();
        setExpiree(false);
        setEtat('deconnecte');
      },
    }),
    [etat, expiree, ouvrir],
  );

  return <Contexte.Provider value={session}>{children}</Contexte.Provider>;
}

export function useSession(): Session {
  const session = useContext(Contexte);
  if (!session) throw new Error('useSession doit être utilisé dans AuthProvider');
  return session;
}
