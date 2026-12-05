/**
 * Client API pour le module Paiements (P2).
 * Ne log jamais le client_secret.
 */
import { apiFetch } from "../api";

export interface PaymentIntentResponse {
  client_secret: string;
  payment_intent_id: string;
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
  reference_stripe: string;
  emis_le: string;
  montant_formate: string;
}

export async function listerRecus(): Promise<Recu[]> {
  const res = await apiFetch("/payments/recus/");
  if (!res.ok) throw new Error("Erreur lors du chargement des reçus.");
  const data = (await res.json()) as { results: Recu[] };
  return data.results;
}

export async function lireRecu(id: string): Promise<Recu> {
  const res = await apiFetch(`/payments/recus/${id}/`);
  if (!res.ok) throw new Error("Reçu introuvable.");
  return (await res.json()) as Recu;
}
