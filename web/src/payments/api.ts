/**
 * Client API pour le module Paiements (P2).
 * Ne log jamais le client_secret.
 */
import { apiFetch } from "../api";

export interface PaymentIntentResponse {
  client_secret: string;
  payment_id: string;
}

export async function creerPaymentIntent(
  commandeId: string
): Promise<PaymentIntentResponse> {
  const res = await apiFetch("/payments/create-payment-intent/", {
    method: "POST",
    body: JSON.stringify({ commande_id: commandeId }),
  });
  if (!res.ok) {
    const data = (await res.json().catch(() => ({}))) as Record<string, unknown>;
    const detail = typeof data["detail"] === "string" ? data["detail"] : "Erreur lors de la création du paiement.";
    throw new Error(detail);
  }
  return (await res.json()) as PaymentIntentResponse;
}

export interface Recu {
  id: string;
  numero: string;
  commande_id: string;
  montant_centimes: number;
  devise: string;
  reference_paiement: string;
  emis_le: string;
  montant_formate: string;
}

export async function listerRecus(): Promise<Recu[]> {
  // Charge toutes les pages pour éviter la troncature silencieuse.
  const tous: Recu[] = [];
  let url: string | null = "/payments/recus/";
  while (url) {
    const res = await apiFetch(url);
    if (!res.ok) throw new Error("Erreur lors du chargement des reçus.");
    const data = (await res.json()) as { results: Recu[]; next: string | null };
    tous.push(...data.results);
    // next est une URL absolue ou null — on extrait le path+query pour apiFetch.
    if (data.next) {
      try {
        url = new URL(data.next).pathname + new URL(data.next).search;
      } catch {
        url = null;
      }
    } else {
      url = null;
    }
  }
  return tous;
}

export async function lireRecu(id: string): Promise<Recu> {
  const res = await apiFetch(`/payments/recus/${id}/`);
  if (!res.ok) throw new Error("Reçu introuvable.");
  return (await res.json()) as Recu;
}

export interface Remboursement {
  id: string;
  commande_id: string;
  montant_centimes: number;
  devise: string;
  motif: string;
  statut: "en_cours" | "reussi" | "echec";
  reference_remboursement: string;
  cree_le: string;
}

/** Remboursement intégral d'une commande payée (administrateur seulement). */
export async function rembourserCommande(
  commandeId: string,
  motif: string
): Promise<Remboursement> {
  const res = await apiFetch(
    `/payments/admin/commandes/${commandeId}/remboursement/`,
    { method: "POST", body: JSON.stringify({ motif }) }
  );
  if (!res.ok) {
    const data = (await res.json().catch(() => ({}))) as Record<string, unknown>;
    const detail =
      typeof data["detail"] === "string"
        ? data["detail"]
        : "Le remboursement a échoué.";
    throw new Error(detail);
  }
  return (await res.json()) as Remboursement;
}
