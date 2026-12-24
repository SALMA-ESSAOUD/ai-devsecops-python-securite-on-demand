/**
 * Paiement et reçus dans l'app mobile (P2).
 *
 * Même règle que sur le web : l'app n'affiche que ce que l'API renvoie. Le
 * montant vient de la commande côté serveur, et une commande n'est payée que
 * lorsque le webhook signé de Hyperswitch l'a confirmée (TP2, Q21). Le retour
 * du navigateur ou du lien profond n'est jamais cru sur parole.
 *
 * Le client_secret n'est jamais enregistré ni journalisé (OWASP M1, M9).
 */
import { apiFetch } from '../api/client';
import { API_BASE_URL } from '../config/api';

export type Commande = {
  id: string;
  offre: { intitule: string };
  montant_centimes: number;
  devise: string;
  perimetre_valeur: string;
  etat: string;
  etat_libelle: string;
};

export type Recu = {
  id: string;
  numero: string;
  commande_id: string;
  montant_centimes: number;
  devise: string;
  reference_paiement: string;
  emis_le: string;
  montant_formate: string;
};

type Page<T> = { results: T[]; next: string | null };

const UUID = /^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$/i;

/** Refuse tout identifiant qui n'est pas un UUID avant de le mettre dans une URL. */
export function uuid(valeur: string): string {
  if (!UUID.test(valeur)) throw new Error('Identifiant invalide');
  return valeur;
}

/**
 * Lien « page suivante » de l'API : on ne garde que le chemin, et seulement
 * s'il pointe vers notre API. Un lien vers un autre serveur emporterait le
 * jeton (OWASP M1).
 */
export function cheminSuivant(next: string | null): string | null {
  if (!next) return null;
  let url: URL;
  try {
    url = new URL(next, API_BASE_URL);
  } catch {
    return null;
  }
  if (url.origin !== API_BASE_URL) return null;
  return url.pathname + url.search;
}

export async function toutesLesPages<T>(premier: string): Promise<T[]> {
  const tout: T[] = [];
  let chemin: string | null = premier;
  // Garde-fou : jamais plus de 50 pages, même si l'API boucle.
  for (let i = 0; chemin && i < 50; i += 1) {
    const page: Page<T> = await apiFetch<Page<T>>(chemin);
    tout.push(...page.results);
    chemin = cheminSuivant(page.next);
  }
  return tout;
}

export const listerCommandes = () => toutesLesPages<Commande>('/api/commandes/');

export const lireCommande = (id: string) => apiFetch<Commande>(`/api/commandes/${uuid(id)}/`);

export async function commandesAPayer(): Promise<Commande[]> {
  return (await listerCommandes()).filter((c) => c.etat === 'en_attente_paiement');
}

/** Seul le numéro de commande part : le serveur fixe le montant et la devise. */
export function creerPaiement(commandeId: string) {
  return apiFetch<{ client_secret: string; payment_id: string }>(
    '/api/payments/create-payment-intent/',
    { method: 'POST', body: JSON.stringify({ commande_id: uuid(commandeId) }) },
  );
}

export const listerRecus = () => toutesLesPages<Recu>('/api/payments/recus/');

export const lireRecu = (id: string) => apiFetch<Recu>(`/api/payments/recus/${uuid(id)}/`);

export function formaterMontant(centimes: number, devise: string): string {
  return `${(centimes / 100).toLocaleString('fr-FR', { minimumFractionDigits: 2 })} ${devise.toUpperCase()}`;
}

const attendre = (ms: number) => new Promise((r) => setTimeout(r, ms));

/**
 * Après le retour du navigateur : on relit la commande auprès de l'API jusqu'à
 * ce que le webhook l'ait confirmée (ou pas). Renvoie l'état final connu.
 */
export async function attendreConfirmation(
  commandeId: string,
  { essais = 10, delaiMs = 2000 } = {},
): Promise<Commande> {
  let commande = await lireCommande(commandeId);
  for (let i = 1; i < essais && commande.etat === 'en_attente_paiement'; i += 1) {
    await attendre(delaiMs);
    commande = await lireCommande(commandeId);
  }
  return commande;
}
