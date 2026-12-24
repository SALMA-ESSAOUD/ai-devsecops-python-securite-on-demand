import * as SecureStore from 'expo-secure-store';

import { ApiError, apiFetch, ecouterSessionExpiree } from '../api/client';
import { clearTokens, saveTokens } from '../api/token';
import { connexion, connexionMfa, deconnexion, messageErreur } from '../auth/api';

jest.mock('../config/api', () => ({ API_BASE_URL: 'https://api.test' }));
jest.mock('expo-secure-store', () => {
  const coffre = new Map<string, string>();
  return {
    WHEN_UNLOCKED_THIS_DEVICE_ONLY: 'appareil',
    coffre,
    getItemAsync: jest.fn(async (c: string) => coffre.get(c) ?? null),
    setItemAsync: jest.fn(async (c: string, v: string) => void coffre.set(c, v)),
    deleteItemAsync: jest.fn(async (c: string) => void coffre.delete(c)),
  };
});

const { coffre } = SecureStore as unknown as { coffre: Map<string, string> };
const contenu = () => Object.fromEntries(coffre);

type Appel = { chemin: string; jeton: string | null; corps: any };
let appels: Appel[];

/** Faux serveur : chaque requête est notée puis confiée à `repondre`. */
function serveur(repondre: (a: Appel) => [number, unknown?] | Promise<[number, unknown?]>) {
  globalThis.fetch = jest.fn(async (url: string, init: any) => {
    const appel = {
      chemin: url.replace('https://api.test', ''),
      jeton: init.headers.Authorization?.replace('Bearer ', '') ?? null,
      corps: init.body ? JSON.parse(init.body) : null,
    };
    appels.push(appel);
    const [status, corps] = await repondre(appel);
    return { status, ok: status < 400, json: async () => corps };
  }) as any;
}

/** API avec rotation : un refresh ne sert qu'une fois, comme en production. */
function apiAvecRotation() {
  let n = 1;
  serveur(({ chemin, jeton, corps }) => {
    if (chemin === '/api/auth/refresh/') {
      if (corps.refresh !== `r${n}`) return [401];
      n += 1;
      return [200, { access: `a${n}`, refresh: `r${n}` }];
    }
    if (n === 1 || jeton !== `a${n}`) return [401];
    return chemin === '/api/auth/deconnexion/' ? [204] : [200, { chemin }];
  });
}

const nbRefresh = () => appels.filter((a) => a.chemin === '/api/auth/refresh/').length;

beforeEach(() => {
  coffre.clear();
  appels = [];
});

test('les jetons vont dans le stockage sécurisé, liés à cet appareil (M9)', async () => {
  await saveTokens('a1', 'r1');
  expect(contenu()).toEqual({ access_token: 'a1', refresh_token: 'r1' });
  for (const [, , options] of jest.mocked(SecureStore.setItemAsync).mock.calls) {
    expect(options).toEqual({ keychainAccessible: 'appareil' });
  }
});

test('jeton expiré : rafraîchi puis requête rejouée', async () => {
  await saveTokens('a1', 'r1');
  apiAvecRotation();
  await expect(apiFetch('/api/commandes/')).resolves.toEqual({ chemin: '/api/commandes/' });
  expect(contenu()).toEqual({ access_token: 'a2', refresh_token: 'r2' });
});

test('requêtes parallèles : un seul rafraîchissement, aucune déconnexion', async () => {
  await saveTokens('a1', 'r1');
  apiAvecRotation();
  const expiree = jest.fn();
  const arreter = ecouterSessionExpiree(expiree);
  await Promise.all([apiFetch('/a'), apiFetch('/b'), apiFetch('/c')]);
  arreter();
  expect(nbRefresh()).toBe(1);
  expect(expiree).not.toHaveBeenCalled();
});

test('refresh refusé : jetons effacés et retour à la connexion', async () => {
  await saveTokens('a1', 'r1');
  serveur(() => [401]);
  const expiree = jest.fn();
  const arreter = ecouterSessionExpiree(expiree);
  await expect(apiFetch('/x')).rejects.toMatchObject({ status: 401 });
  arreter();
  expect(contenu()).toEqual({});
  expect(expiree).toHaveBeenCalledTimes(1);
});

test.each([429, 503])('refresh en erreur %i : la session est conservée', async (status) => {
  await saveTokens('a1', 'r1');
  serveur(({ chemin }) => [chemin === '/api/auth/refresh/' ? status : 401]);
  await expect(apiFetch('/x')).rejects.toMatchObject({ status });
  expect(contenu()).toEqual({ access_token: 'a1', refresh_token: 'r1' });
});

test('déconnexion pendant un rafraîchissement : la session ne revient pas', async () => {
  await saveTokens('a1', 'r1');
  serveur(async ({ chemin }) => {
    if (chemin !== '/api/auth/refresh/') return [401];
    await clearTokens();
    return [200, { access: 'a2', refresh: 'r2' }];
  });
  await expect(apiFetch('/x')).rejects.toBeInstanceOf(ApiError);
  expect(contenu()).toEqual({});
});

test.each(['https://pirate.test/x', '//pirate.test/x'])(
  'le jeton ne part jamais vers un autre serveur : %s',
  async (chemin) => {
    await saveTokens('a1', 'r1');
    serveur(() => [200, {}]);
    await expect(apiFetch(chemin)).rejects.toThrow('Chemin API invalide');
    expect(appels).toEqual([]);
  },
);

test('MFA : rien n’est enregistré avant le code (M3)', async () => {
  serveur(({ chemin }) =>
    chemin === '/api/auth/connexion/'
      ? [200, { mfa_requis: true, mfa_jeton: 'ticket' }]
      : [200, { access: 'a1', refresh: 'r1' }],
  );
  await expect(connexion('a@b.c', 'mdp')).resolves.toBe('ticket');
  expect(contenu()).toEqual({});
  await connexionMfa('ticket', '123456');
  expect(appels[1].corps).toEqual({ mfa_jeton: 'ticket', code: '123456' });
  expect(contenu()).toEqual({ access_token: 'a1', refresh_token: 'r1' });
});

test('le mot de passe n’est jamais enregistré (M1)', async () => {
  serveur(() => [200, { access: 'a1', refresh: 'r1' }]);
  await connexion('a@b.c', 'MotDePasseSecret');
  expect(JSON.stringify(contenu())).not.toContain('MotDePasseSecret');
});

test('déconnexion : révoque le refresh courant, même après une rotation', async () => {
  await saveTokens('a1', 'r1');
  apiAvecRotation();
  await deconnexion();
  expect(appels.at(-1)).toEqual({
    chemin: '/api/auth/deconnexion/',
    jeton: 'a2',
    corps: { refresh: 'r2' },
  });
  expect(contenu()).toEqual({});
});

test('déconnexion hors ligne : les jetons sont quand même effacés', async () => {
  await saveTokens('a1', 'r1');
  globalThis.fetch = jest.fn().mockRejectedValue(new TypeError('Network request failed'));
  await deconnexion();
  expect(contenu()).toEqual({});
});

test('les messages d’erreur ne révèlent rien de technique', () => {
  expect(messageErreur(new ApiError(400, 'x'), 'motdepasse')).toBe('Identifiants incorrects.');
  expect(messageErreur(new ApiError(429, 'x'), 'motdepasse')).toContain('15 minutes');
  expect(messageErreur(new ApiError(400, 'x'), 'code')).toBe('Code incorrect.');
  expect(messageErreur(new ApiError(401, 'x'), 'code')).toContain('expirée');
  expect(messageErreur(new TypeError('ECONNREFUSED 10.0.0.1'), 'code')).not.toContain('10.0.0.1');
});
