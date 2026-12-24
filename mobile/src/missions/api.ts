/**
 * Catalogue, commandes et rapports dans l'app mobile (P3).
 *
 * L'app n'envoie que l'offre et le périmètre : le prix, l'état et le
 * propriétaire de la commande sont fixés par l'API (OWASP M4).
 */
import { ApiError, apiFetch } from '../api/client';
import { toutesLesPages, uuid } from '../payments/api';
import type { TypePerimetre } from './perimetre';

export type Offre = {
  id: string;
  intitule: string;
  description: string;
  prix_centimes: number;
  devise: string;
  duree_jours: number;
};

export type Etat = 'en_attente_paiement' | 'payee' | 'en_cours' | 'livree' | 'cloturee';

export type Commande = {
  id: string;
  offre: { id: string; intitule: string; duree_jours: number };
  montant_centimes: number;
  devise: string;
  perimetre_type: TypePerimetre;
  perimetre_valeur: string;
  etat: Etat;
  etat_libelle: string;
  created_at: string;
  payee_le: string | null;
  demarree_le: string | null;
  livree_le: string | null;
  cloturee_le: string | null;
};

export type Rapport = {
  id: string;
  nom_fichier: string;
  empreinte_sha256: string;
  taille_octets: number;
  depose_le: string;
};

export const listerOffres = () => toutesLesPages<Offre>('/api/catalogue/offres/');

export const listerCommandes = () => toutesLesPages<Commande>('/api/commandes/');

/** Commande d'un autre client ou inexistante : même réponse 404 (BOLA). */
export const lireCommande = (id: string) => apiFetch<Commande>(`/api/commandes/${uuid(id)}/`);

export function creerCommande(offreId: string, type: TypePerimetre, valeur: string) {
  return apiFetch<Commande>('/api/commandes/', {
    method: 'POST',
    // Seuls ces trois champs : l'API rejette toute autre clé.
    body: JSON.stringify({
      offre: uuid(offreId),
      perimetre_type: type,
      perimetre_valeur: valeur.trim(),
    }),
  });
}

/** Le rapport n'existe qu'une fois la mission livrée. */
export const rapportAttendu = (etat: Etat) => etat === 'livree' || etat === 'cloturee';

export async function lireRapport(commandeId: string): Promise<Rapport | null> {
  try {
    return await apiFetch<Rapport>(`/api/rapports/commandes/${uuid(commandeId)}/`);
  } catch (e) {
    if (e instanceof ApiError && e.status === 404) return null;
    throw e;
  }
}

/** Messages neutres : aucun détail technique à l'écran (OWASP M4). */
export function messageErreur(e: unknown, action: 'commander' | 'charger' | 'rapport'): string {
  if (!(e instanceof ApiError)) {
    return action === 'rapport'
      ? 'Le rapport n’a pas pu être téléchargé.'
      : 'Impossible de contacter le serveur. Réessayez plus tard.';
  }
  if (e.status === 403) return 'Cet espace est réservé aux comptes clients.';
  if (e.status === 404) return action === 'rapport' ? 'Rapport indisponible.' : 'Introuvable.';
  if (e.status === 429) {
    return action === 'commander'
      ? 'Trop de commandes. Payez celles en attente ou réessayez plus tard.'
      : 'Trop de demandes. Réessayez plus tard.';
  }
  if (e.status === 400 && action === 'commander') {
    return 'Commande refusée : vérifiez le périmètre saisi.';
  }
  return 'Le serveur est indisponible. Réessayez plus tard.';
}
