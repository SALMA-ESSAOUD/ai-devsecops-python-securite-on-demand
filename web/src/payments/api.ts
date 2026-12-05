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
