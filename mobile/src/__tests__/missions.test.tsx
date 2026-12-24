import { fireEvent, render, screen, waitFor } from '@testing-library/react-native';

import Catalogue from '../../app/catalogue';
import Commandes from '../../app/commandes';
import { saveTokens } from '../api/token';
import { creerCommande, lireCommande, type Rapport } from '../missions/api';
import { erreurPerimetre } from '../missions/perimetre';
import { effacerRapports, telechargerRapport } from '../missions/rapport';

const { createHash } = jest.requireActual('node:crypto');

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

const mockNaviguer = jest.fn();
jest.mock('expo-router', () => {
  const { useEffect } = jest.requireActual('react');
  return {
    useRouter: () => ({ navigate: mockNaviguer }),
    useFocusEffect: (effet: () => void) => useEffect(effet, [effet]),
  };
});

/** Système de fichiers en mémoire : chemin complet → contenu. */
const mockDisque = new Map<string, Uint8Array>();
const mockApercu = jest.fn(async (..._args: unknown[]) => undefined);
jest.mock('expo-file-system', () => {
  const { createHash: hacher } = jest.requireActual('node:crypto');
  const chemin = (p: any[]) => p.map((x) => x.uri ?? x).join('/');
  class Directory {
    uri: string;
    constructor(...p: any[]) {
      this.uri = chemin(p);
    }
    get exists() {
      return [...mockDisque.keys()].some((k) => k.startsWith(`${this.uri}/`));
    }
    create() {}
    delete() {
      for (const k of [...mockDisque.keys()]) if (k.startsWith(`${this.uri}/`)) mockDisque.delete(k);
    }
  }
  class File {
    static canPreview = async () => true;
    static preview = (...args: unknown[]) => mockApercu(...args);
    uri: string;
    constructor(...p: any[]) {
      this.uri = chemin(p);
    }
    get exists() {
      return mockDisque.has(this.uri);
    }
    async write(c: Uint8Array) {
      mockDisque.set(this.uri, c);
    }
    async digest() {
      return hacher('sha256').update(mockDisque.get(this.uri)).digest('hex');
    }
    delete() {
      mockDisque.delete(this.uri);
    }
  }
  return { Directory, File, Paths: { cache: { uri: 'prive-cache' } } };
});

const CMD = '1d16298d-e014-4024-a334-40bef7f529fe';
const OFFRE = '7c0a5c0e-0f0b-4a52-9d53-0d5c1d3f2a11';
const LIEN = `/api/rapports/telecharger/${'a'.repeat(43)}/`;
const PDF = new TextEncoder().encode('%PDF-1.7 contenu factice');
const FICHIER = `prive-cache/rapports/rapport-${CMD}.pdf`;

const offre = {
  id: OFFRE,
  intitule: 'Test d’intrusion',
  description: '<b>Audit</b> externe',
  prix_centimes: 650000,
  devise: 'mad',
  duree_jours: 5,
};
const commande = (etat: string) => ({
  id: CMD,
  offre: { id: OFFRE, intitule: 'Test d’intrusion', duree_jours: 5 },
  montant_centimes: 650000,
  devise: 'mad',
  perimetre_type: 'domaine',
  perimetre_valeur: 'exemple-fictif.com',
  etat,
  etat_libelle: `libellé ${etat}`,
  created_at: '2026-12-24T10:00:00Z',
  payee_le: null,
  demarree_le: null,
  livree_le: null,
  cloturee_le: null,
});
const rapport: Rapport = {
  id: CMD,
  nom_fichier: '../../Download/rapport.pdf',
  empreinte_sha256: createHash('sha256').update(PDF).digest('hex'),
  taille_octets: PDF.length,
  depose_le: '2026-12-24T10:00:00Z',
};

type Appel = { url: string; methode: string; chemin: string; corps: any };
let appels: Appel[];

function serveur(repondre: (a: Appel) => [number, unknown?, string?]) {
  globalThis.fetch = jest.fn(async (url: string, init: any) => {
    const appel = {
      url,
      methode: init.method ?? 'GET',
      chemin: url.replace('https://api.test', ''),
      corps: init.body ? JSON.parse(init.body) : null,
    };
    appels.push(appel);
    const [status, corps, type = 'application/json'] = repondre(appel);
    return {
      status,
      ok: status < 400,
      headers: { get: () => type },
      json: async () => corps,
      arrayBuffer: async () => Uint8Array.from(corps as Uint8Array).buffer,
    };
  }) as any;
}

/** API qui livre un rapport ; chaque réponse peut être remplacée. */
const serveurRapport = ({ url = LIEN, contenu = PDF, type = 'application/pdf' } = {}) =>
  serveur((a) => {
    if (a.chemin.endsWith('/lien/')) return [201, { url, expire_le: 'x' }];
    if (a.chemin === LIEN) return [200, contenu, type];
    if (a.chemin.startsWith('/api/rapports/')) return [200, rapport];
    if (a.chemin === '/api/commandes/') return [200, { next: null, results: [commande('livree')] }];
    return [200, commande('livree')];
  });

beforeEach(async () => {
  appels = [];
  mockDisque.clear();
  await saveTokens('acces', 'refresh');
});

describe('M4 : périmètre validé avant l’envoi', () => {
  it.each([
    ['domaine', 'exemple-fictif.com'],
    ['domaine', ' Sous.Exemple.MA. '],
    ['adresse_ip', '203.0.113.10'],
    ['adresse_ip', '2001:db8::1'],
  ] as const)('accepte %s « %s »', (type, valeur) => {
    expect(erreurPerimetre(type, valeur)).toBeNull();
  });

  it.each([
    ['domaine', ''],
    ['domaine', 'localhost'],
    ['domaine', 'serveur.internal'],
    ['domaine', 'sansextension'],
    ['domaine', '-tiret.com'],
    ['domaine', '<script>alert(1)</script>.com'],
    ['domaine', 'exemple.com; rm -rf /'],
    ['domaine', 'exemple.com\n'],
    ['adresse_ip', '256.1.1.1'],
    ['adresse_ip', '1.2.3'],
    ['adresse_ip', 'exemple.com'],
  ] as const)('refuse %s « %s »', (type, valeur) => {
    expect(erreurPerimetre(type, valeur)).not.toBeNull();
  });
});

describe('M4 : ce qui part vers l’API', () => {
  it('n’envoie que l’offre et le périmètre, jamais le prix ni l’état', async () => {
    serveur(() => [201, commande('en_attente_paiement')]);
    await creerCommande(OFFRE, 'domaine', ' exemple-fictif.com ');
    expect(appels[0].chemin).toBe('/api/commandes/');
    expect(appels[0].corps).toEqual({
      offre: OFFRE,
      perimetre_type: 'domaine',
      perimetre_valeur: 'exemple-fictif.com',
    });
  });

  it('refuse un identifiant qui n’est pas un UUID, sans appel réseau', () => {
    serveur(() => [200, {}]);
    expect(() => lireCommande('../admin')).toThrow('Identifiant invalide');
    expect(() => creerCommande('1', 'domaine', 'exemple.com')).toThrow('Identifiant invalide');
    expect(appels).toHaveLength(0);
  });
});

describe('écran Catalogue', () => {
  const ouvrir = async (reponseCommande: [number, unknown?] = [201, commande('payee')]) => {
    serveur((a) => (a.methode === 'POST' ? reponseCommande : [200, { next: null, results: [offre] }]));
    await render(<Catalogue />);
  };
  const remplir = async (valeur: string) => {
    await fireEvent.press(await screen.findByText('Commander'));
    await fireEvent.changeText(screen.getByLabelText('Périmètre à tester'), valeur);
    await fireEvent.press(screen.getByRole('checkbox'));
    await fireEvent.press(screen.getByText('Valider la commande'));
  };

  it('affiche les textes de l’API tels quels, sans les interpréter', async () => {
    await ouvrir();
    expect(await screen.findByText('<b>Audit</b> externe')).toBeTruthy();
  });

  it('commande une offre puis mène au paiement', async () => {
    await ouvrir();
    await remplir('exemple-fictif.com');
    expect(await screen.findByText('Commande enregistrée')).toBeTruthy();
    await fireEvent.press(screen.getByText('Payer'));
    expect(mockNaviguer).toHaveBeenCalledWith('/paiement');
  });

  it('une saisie invalide ne part pas vers l’API', async () => {
    await ouvrir();
    await remplir('pas un domaine');
    expect(await screen.findByText('Nom de domaine invalide.')).toBeTruthy();
    expect(appels.some((a) => a.methode === 'POST')).toBe(false);
  });

  it('sans engagement, la commande ne part pas', async () => {
    await ouvrir();
    await fireEvent.press(await screen.findByText('Commander'));
    await fireEvent.changeText(screen.getByLabelText('Périmètre à tester'), 'exemple.com');
    await fireEvent.press(screen.getByText('Valider la commande'));
    expect(appels.some((a) => a.methode === 'POST')).toBe(false);
  });

  it('un refus de l’API donne un message neutre', async () => {
    await ouvrir([400, { perimetre_valeur: ['détail interne'] }]);
    await remplir('exemple-fictif.com');
    expect(await screen.findByText(/Commande refusée/)).toBeTruthy();
    expect(screen.queryByText(/détail interne/)).toBeNull();
  });
});

describe('écran Commandes et rapport (M6)', () => {
  it('ouvre une mission livrée et son rapport', async () => {
    serveurRapport();
    await render(<Commandes />);
    await fireEvent.press(await screen.findByText('Test d’intrusion'));
    await fireEvent.press(await screen.findByText('Ouvrir le rapport'));
    await waitFor(() => expect(mockApercu).toHaveBeenCalled());
    expect([...mockDisque.keys()]).toEqual([FICHIER]);
  });

  it('ne demande pas de rapport tant que la mission n’est pas livrée', async () => {
    serveur((a) =>
      a.chemin === '/api/commandes/'
        ? [200, { next: null, results: [commande('en_cours')] }]
        : [200, commande('en_cours')],
    );
    await render(<Commandes />);
    await fireEvent.press(await screen.findByText('Test d’intrusion'));
    expect(await screen.findByText('Avancement')).toBeTruthy();
    expect(appels.some((a) => a.chemin.includes('rapports'))).toBe(false);
  });

  it('range le PDF dans l’espace privé, sous un nom choisi par l’app', async () => {
    serveurRapport();
    const fichier = await telechargerRapport(CMD, rapport);
    expect(fichier.uri).toBe(FICHIER);
    expect(appels.map((a) => a.chemin)).toEqual([`/api/rapports/commandes/${CMD}/lien/`, LIEN]);
  });

  it('ne suit pas un lien vers un autre serveur ou une autre route', async () => {
    for (const url of ['https://pirate.test/x', '//pirate.test/x', '/api/auth/moi/', `${LIEN}?a=1`]) {
      serveurRapport({ url });
      await expect(telechargerRapport(CMD, rapport)).rejects.toThrow('Lien');
    }
    expect(appels.every((a) => a.chemin.endsWith('/lien/'))).toBe(true);
  });

  it('refuse un fichier qui n’est pas un PDF', async () => {
    serveurRapport({ type: 'text/html' });
    await expect(telechargerRapport(CMD, rapport)).rejects.toThrow('Type');
    serveurRapport({ contenu: new TextEncoder().encode('<html></html>') });
    await expect(telechargerRapport(CMD, rapport)).rejects.toThrow('PDF');
    expect(mockDisque.size).toBe(0);
  });

  it('efface un PDF dont l’empreinte est fausse', async () => {
    serveurRapport({ contenu: new TextEncoder().encode('%PDF-1.7 modifié') });
    await expect(telechargerRapport(CMD, rapport)).rejects.toThrow('Empreinte');
    expect(mockDisque.size).toBe(0);
  });

  it('efface tous les rapports à la fin de la session', async () => {
    serveurRapport();
    await telechargerRapport(CMD, rapport);
    effacerRapports();
    expect(mockDisque.size).toBe(0);
  });
});
