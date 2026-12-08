/**
 * Client de l'API catalogue, commandes et rapports (module P3).
 *
 * Règles de sécurité côté navigateur :
 * - le client n'envoie jamais de prix, de montant ni d'état : seulement
 *   l'identifiant de l'offre et le périmètre (le serveur calcule le reste) ;
 * - les identifiants placés dans les URL sont vérifiés (UUID) avant usage ;
 * - le rapport est téléchargé avec le jeton JWT en en-tête puis remis au
 *   navigateur via une URL « blob: » révoquée aussitôt : le jeton et le lien
 *   de téléchargement n'apparaissent ni dans l'historique ni dans les journaux
 *   d'un proxy sous forme de navigation.
 */

import { apiFetch } from "../api";

// ── Types (miroir des serializers du back-end) ───────────────────────────────

export type Etat =
  | "en_attente_paiement"
  | "payee"
  | "en_cours"
  | "livree"
  | "cloturee";

export type TypePerimetre = "domaine" | "adresse_ip";

export interface Offre {
  id: string;
  slug: string;
  intitule: string;
  description: string;
  prix_centimes: number;
  devise: string;
  duree_jours: number;
}

export interface OffreResume {
  id: string;
  slug: string;
  intitule: string;
  duree_jours: number;
}

export interface Commande {
  id: string;
  offre: OffreResume;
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
}

export interface CommandeAdmin extends Commande {
  client_id: string;
  client_email: string;
  transition_possible: Etat | null;
  rapport_attendu: boolean;
}

export interface Rapport {
  id: string;
  commande: string;
  nom_fichier: string;
  empreinte_sha256: string;
  taille_octets: number;
  depose_le: string;
}

interface Page<T> {
  count: number;
  next: string | null;
  previous: string | null;
  results: T[];
}

// ── Erreurs ──────────────────────────────────────────────────────────────────

export class ErreurApi extends Error {
  constructor(
    public readonly statut: number,
    message: string,
    public readonly champs: Record<string, string[]> = {}
  ) {
    super(message);
  }
}

const MESSAGES: Record<number, string> = {
  401: "Votre session a expiré. Veuillez vous reconnecter.",
  403: "Vous n'avez pas accès à cette ressource.",
  404: "Ressource introuvable.",
  409: "Action impossible dans l'état actuel de la mission.",
  413: "Fichier trop volumineux.",
  415: "Format non pris en charge.",
  429: "Trop de demandes. Veuillez patienter avant de réessayer.",
};

async function lireErreur(res: Response): Promise<ErreurApi> {
  let champs: Record<string, string[]> = {};
  let detail = MESSAGES[res.status] ?? "Une erreur est survenue.";
  try {
    const corps = (await res.json()) as Record<string, unknown>;
    for (const [cle, valeur] of Object.entries(corps)) {
      if (cle === "detail" && typeof valeur === "string") {
        // Message serveur affiché tel quel par React (échappé, jamais en HTML).
        if (res.status !== 500) detail = valeur;
      } else if (Array.isArray(valeur)) {
        champs[cle] = valeur.map(String);
      }
    }
  } catch {
    champs = {};
  }
  return new ErreurApi(res.status, detail, champs);
}

async function json<T>(chemin: string, init?: RequestInit): Promise<T> {
  const res = await apiFetch(chemin, init);
  if (!res.ok) throw await lireErreur(res);
  return (await res.json()) as T;
}

// ── Validation des identifiants d'URL ────────────────────────────────────────

const UUID_RE =
  /^[0-9a-f]{8}-[0-9a-f]{4}-[1-8][0-9a-f]{3}-[89ab][0-9a-f]{3}-[0-9a-f]{12}$/i;

export function estUuid(valeur: string | undefined): valeur is string {
  return typeof valeur === "string" && UUID_RE.test(valeur);
}

function uuid(valeur: string): string {
  if (!estUuid(valeur)) throw new ErreurApi(404, MESSAGES[404]);
  return encodeURIComponent(valeur);
}

// ── Catalogue (public) ───────────────────────────────────────────────────────

export async function listerOffres(): Promise<Offre[]> {
  const res = await fetch("/api/catalogue/offres/", {
    headers: { Accept: "application/json" },
    credentials: "omit",
  });
  if (!res.ok) throw await lireErreur(res);
  return ((await res.json()) as Page<Offre>).results;
}

export async function lireOffre(id: string): Promise<Offre> {
  const res = await fetch(`/api/catalogue/offres/${uuid(id)}/`, {
    headers: { Accept: "application/json" },
    credentials: "omit",
  });
  if (!res.ok) throw await lireErreur(res);
  return (await res.json()) as Offre;
}

// ── Commandes (client) ───────────────────────────────────────────────────────

export function creerCommande(
  offreId: string,
  perimetreType: TypePerimetre,
  perimetreValeur: string
): Promise<Commande> {
  return json<Commande>("/commandes/", {
    method: "POST",
    // Seuls ces trois champs : le serveur rejette toute autre clé.
    body: JSON.stringify({
      offre: offreId,
      perimetre_type: perimetreType,
      perimetre_valeur: perimetreValeur,
    }),
  });
}

export async function listerCommandes(): Promise<Commande[]> {
  return (await json<Page<Commande>>("/commandes/")).results;
}

export function lireCommande(id: string): Promise<Commande> {
  return json<Commande>(`/commandes/${uuid(id)}/`);
}

// ── Rapports (client) ────────────────────────────────────────────────────────

export async function lireRapport(commandeId: string): Promise<Rapport | null> {
  try {
    return await json<Rapport>(`/rapports/commandes/${uuid(commandeId)}/`);
  } catch (e) {
    if (e instanceof ErreurApi && e.statut === 404) return null;
    throw e;
  }
}

const JETON_URL_RE = /^\/api\/rapports\/telecharger\/[A-Za-z0-9_-]{20,128}\/$/;

export async function telechargerRapport(
  commandeId: string,
  nomFichier: string
): Promise<void> {
  const lien = await json<{ url: string; expire_le: string }>(
    `/rapports/commandes/${uuid(commandeId)}/lien/`,
    { method: "POST" }
  );
  // On ne suit qu'une URL de téléchargement de notre propre API.
  if (!JETON_URL_RE.test(lien.url)) {
    throw new ErreurApi(500, "Lien de téléchargement invalide.");
  }
  await enregistrerPdf(await apiFetch(lien.url.replace(/^\/api/, "")), nomFichier);
}

/** Remet un PDF reçu de l'API au navigateur via une URL « blob: » éphémère. */
async function enregistrerPdf(res: Response, nomFichier: string): Promise<void> {
  if (!res.ok) throw await lireErreur(res);
  const type = res.headers.get("Content-Type") ?? "";
  if (!type.startsWith("application/pdf")) {
    throw new ErreurApi(500, "Le fichier reçu n'est pas un PDF.");
  }
  const blob = await res.blob();
  const url = URL.createObjectURL(blob);
  try {
    const a = document.createElement("a");
    a.href = url;
    a.download = nomFichier;
    a.rel = "noopener";
    document.body.appendChild(a);
    a.click();
    a.remove();
  } finally {
    // Laisse le temps au navigateur de démarrer l'enregistrement.
    setTimeout(() => URL.revokeObjectURL(url), 1000);
  }
}

// ── Administration ───────────────────────────────────────────────────────────

export async function listerCommandesAdmin(
  etat?: Etat
): Promise<CommandeAdmin[]> {
  const params = etat ? `?${new URLSearchParams({ etat })}` : "";
  return (await json<Page<CommandeAdmin>>(`/commandes/admin/${params}`)).results;
}

export function lireCommandeAdmin(id: string): Promise<CommandeAdmin> {
  return json<CommandeAdmin>(`/commandes/admin/${uuid(id)}/`);
}

export function transitionCommande(id: string, etat: Etat): Promise<CommandeAdmin> {
  return json<CommandeAdmin>(`/commandes/admin/${uuid(id)}/transition/`, {
    method: "POST",
    body: JSON.stringify({ etat }),
  });
}

export async function lireRapportAdmin(commandeId: string): Promise<Rapport | null> {
  try {
    return await json<Rapport>(`/rapports/admin/commandes/${uuid(commandeId)}/`);
  } catch (e) {
    if (e instanceof ErreurApi && e.statut === 404) return null;
    throw e;
  }
}

export async function telechargerRapportAdmin(
  commandeId: string,
  nomFichier: string
): Promise<void> {
  await enregistrerPdf(
    await apiFetch(`/rapports/admin/commandes/${uuid(commandeId)}/fichier/`),
    nomFichier
  );
}

export function deposerRapport(commandeId: string, fichier: File): Promise<Rapport> {
  const corps = new FormData();
  corps.append("fichier", fichier);
  return json<Rapport>(`/rapports/admin/commandes/${uuid(commandeId)}/`, {
    method: "POST",
    body: corps,
  });
}
