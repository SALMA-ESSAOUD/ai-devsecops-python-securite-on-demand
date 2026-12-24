import * as WebBrowser from 'expo-web-browser';

import { saveTokens } from '../api/token';
import {
  attendreConfirmation,
  cheminSuivant,
  commandesAPayer,
  creerPaiement,
  listerRecus,
  lireRecu,
} from '../payments/api';
import { ouvrirPagePaiement, RETOUR_APP, urlPagePaiement } from '../payments/navigateur';

jest.mock('../config/api', () => ({ API_BASE_URL: 'https://api.test' }));
jest.mock('expo-secure-store', () => {
  const coffre = new Map<string, string>();
  return {
    WHEN_UNLOCKED_THIS_DEVICE_ONLY: 'appareil',
    getItemAsync: jest.fn(async (c: string) => coffre.get(c) ?? null),
    setItemAsync: jest.fn(async (c: string, v: string) => void coffre.set(c, v)),
    deleteItemAsync: jest.fn(async (c: string) => void coffre.delete(c)),
  };
});
jest.mock('expo-web-browser', () => ({ openAuthSessionAsync: jest.fn() }));

const CMD = '1d16298d-e014-4024-a334-40bef7f529fe';
// Valeur factice au format Hyperswitch, assemblée ici pour ne pas ressembler
// à un vrai secret dans le dépôt (Gitleaks).
const SECRET = ['pay', 'factice1', 'secret', 'factice2'].join('_');

type Appel = { url: string; chemin: string; corps: any };
let appels: Appel[];

function serveur(repondre: (a: Appel) => [number, unknown?]) {
  globalThis.fetch = jest.fn(async (url: string, init: any) => {
    const appel = {
      url,
      chemin: url.replace('https://api.test', ''),
      corps: init.body ? JSON.parse(init.body) : null,
    };
    appels.push(appel);
    const [status, corps] = repondre(appel);
    return { status, ok: status < 400, json: async () => corps };
  }) as any;
}

beforeEach(async () => {
  appels = [];
  await saveTokens('acces', 'refresh');
});

describe('page de paiement (navigateur du système)', () => {
  it('met le client_secret dans le fragment, jamais dans le chemin ou la requête', () => {
    const url = urlPagePaiement(CMD, SECRET, 650000, 'mad');
    const [avant, fragment] = url.split('#');
    expect(avant).toBe(`https://api.test/paiement-mobile/${CMD}`);
    expect(avant).not.toContain('secret');
    const params = new URLSearchParams(fragment);
    expect(params.get('cs')).toBe(SECRET);
    expect(params.get('m')).toBe('650000');
    expect(params.get('d')).toBe('MAD');
  });

  it('refuse un client_secret au format inattendu (aucune injection dans l’URL)', () => {
    expect(() => urlPagePaiement(CMD, 'pay_x_secret_y&cs=autre', 1, 'MAD')).toThrow();
    expect(() => urlPagePaiement(CMD, 'javascript:alert(1)', 1, 'MAD')).toThrow();
  });

  it('refuse un identifiant de commande qui n’est pas un UUID', () => {
    expect(() => urlPagePaiement('../admin', SECRET, 1, 'MAD')).toThrow('Identifiant invalide');
  });

  it('attend le retour sur l’adresse fixe de l’app', async () => {
    (WebBrowser.openAuthSessionAsync as jest.Mock).mockResolvedValue({ type: 'success', url: 'x' });
    await expect(ouvrirPagePaiement('https://api.test/p')).resolves.toBe('retour');
    expect(WebBrowser.openAuthSessionAsync).toHaveBeenCalledWith('https://api.test/p', RETOUR_APP);
    (WebBrowser.openAuthSessionAsync as jest.Mock).mockResolvedValue({ type: 'cancel' });
    await expect(ouvrirPagePaiement('https://api.test/p')).resolves.toBe('annule');
  });
});

describe('API de paiement', () => {
  it('n’envoie que le numéro de commande : le serveur fixe le montant', async () => {
    serveur(() => [201, { client_secret: SECRET, payment_id: 'pay_1' }]);
    await creerPaiement(CMD);
    expect(appels[0].chemin).toBe('/api/payments/create-payment-intent/');
    expect(appels[0].corps).toEqual({ commande_id: CMD });
  });

  it('ne propose que les commandes en attente de paiement', async () => {
    serveur(() => [
      200,
      {
        next: null,
        results: [
          { id: 'a', etat: 'en_attente_paiement' },
          { id: 'b', etat: 'payee' },
        ],
      },
    ]);
    expect((await commandesAPayer()).map((c) => c.id)).toEqual(['a']);
  });

  it('ne suit pas un lien « page suivante » vers un autre serveur (le jeton y partirait)', () => {
    expect(cheminSuivant('https://api.test/api/payments/recus/?page=2')).toBe(
      '/api/payments/recus/?page=2',
    );
    expect(cheminSuivant('https://pirate.test/vol?page=2')).toBeNull();
    expect(cheminSuivant('//pirate.test/vol')).toBeNull();
    expect(cheminSuivant(null)).toBeNull();
  });

  it('charge toutes les pages de reçus, et seulement chez notre API', async () => {
    serveur((a) =>
      a.chemin.includes('page=2')
        ? [200, { next: 'https://pirate.test/x', results: [{ id: 'r2' }] }]
        : [200, { next: 'https://api.test/api/payments/recus/?page=2', results: [{ id: 'r1' }] }],
    );
    expect((await listerRecus()).map((r) => r.id)).toEqual(['r1', 'r2']);
    expect(appels.every((a) => a.url.startsWith('https://api.test/'))).toBe(true);
  });

  it('refuse un identifiant de reçu qui n’est pas un UUID', () => {
    expect(() => lireRecu('../../admin')).toThrow('Identifiant invalide');
  });

  it('après le retour, relit la commande jusqu’à la confirmation par le webhook', async () => {
    let lectures = 0;
    serveur(() => {
      lectures += 1;
      return [200, { id: CMD, etat: lectures < 3 ? 'en_attente_paiement' : 'payee' }];
    });
    const commande = await attendreConfirmation(CMD, { essais: 5, delaiMs: 0 });
    expect(commande.etat).toBe('payee');
    expect(lectures).toBe(3);
  });

  it('s’arrête après le nombre d’essais si le webhook n’est pas encore arrivé', async () => {
    serveur(() => [200, { id: CMD, etat: 'en_attente_paiement' }]);
    const commande = await attendreConfirmation(CMD, { essais: 3, delaiMs: 0 });
    expect(commande.etat).toBe('en_attente_paiement');
    expect(appels).toHaveLength(3);
  });
});
