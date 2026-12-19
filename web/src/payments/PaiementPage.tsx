import { useEffect, useState } from "react";
import { useNavigate, useParams } from "react-router-dom";
import { loadStripe } from "@stripe/stripe-js";
import {
  Elements,
  PaymentElement,
  useElements,
  useStripe,
} from "@stripe/react-stripe-js";
import { estUuid, lireCommande, type Commande } from "../missions/api";
import { Alerte, Page, styles } from "../missions/ui";
import { creerPaymentIntent } from "./api";

// Initialise Stripe une seule fois (hors du cycle de rendu).
// La clé vient exclusivement de import.meta.env — jamais du code, jamais de logs.
// Sans clé (environnement local non configuré), Stripe n'est pas chargé :
// la page affiche un message clair au lieu d'une erreur dans la console.
const cleStripe = import.meta.env.VITE_STRIPE_PUBLISHABLE_KEY as string | undefined;
const stripeConfigure = Boolean(cleStripe && cleStripe.startsWith("pk_"));
const stripePromise = stripeConfigure ? loadStripe(cleStripe as string) : null;

// ── Formulaire de paiement (interne) ─────────────────────────────────────────

function FormulairePaiement({
  commande,
}: {
  commande: Commande;
}) {
  const stripe = useStripe();
  const elements = useElements();
  const navigate = useNavigate();
  const [erreur, setErreur] = useState<string | null>(null);
  const [envoi, setEnvoi] = useState(false);

  async function handleSubmit(e: React.FormEvent) {
    e.preventDefault();
    if (!stripe || !elements || envoi) return;
    setErreur(null);
    setEnvoi(true);
    try {
      const { error } = await stripe.confirmPayment({
        elements,
        confirmParams: {
          // Redirection de retour depuis le 3DS si nécessaire.
          return_url: `${window.location.origin}/missions/${commande.id}`,
        },
        redirect: "if_required",
      });
      if (error) {
        setErreur(error.message ?? "Paiement refusé.");
        setEnvoi(false);
        return;
      }
      // Succès direct (pas de redirection 3DS).
      navigate(`/missions/${commande.id}`, {
        state: { paiementReussi: true },
        replace: true,
      });
    } catch {
      setErreur("Une erreur inattendue est survenue.");
      setEnvoi(false);
    }
  }

  const montantFormate = new Intl.NumberFormat("fr-FR", {
    style: "currency",
    currency: commande.devise.toUpperCase(),
  }).format(commande.montant_centimes / 100);

  return (
    <form onSubmit={handleSubmit} style={{display: "grid", gap: "1rem"}}>
      <div style={styles.carte}>
        <h2 style={styles.carteTitre}>{commande.offre.intitule}</h2>
        <p>
          Montant à payer :{" "}
          <strong style={styles.prix}>{montantFormate}</strong>
        </p>
        <p style={styles.petit}>
          Périmètre : {commande.perimetre_valeur}
        </p>
      </div>

      <div style={styles.carte}>
        <h2 style={styles.carteTitre}>Coordonnées de paiement</h2>
        <p style={{...styles.petit, marginBottom: "1rem"}}>
          Vos données de carte sont traitées directement par Stripe et ne
          transitent jamais par nos serveurs.
        </p>
        {/* PaymentElement gère les hosted fields Stripe — aucune donnée de carte
            n'est manipulée par notre code (ENF-S, contrainte C2). */}
        <div style={{marginBottom: "1rem"}}>
          <PaymentElement />
        </div>
        {erreur && <Alerte message={erreur} />}
        <button
          type="submit"
          style={styles.bouton}
          disabled={!stripe || !elements || envoi}
        >
          {envoi ? "Traitement…" : `Payer ${montantFormate}`}
        </button>
      </div>
    </form>
  );
}

// ── Page principale ───────────────────────────────────────────────────────────

export default function PaiementPage() {
  const { commandeId } = useParams();
  const [commande, setCommande] = useState<Commande | null>(null);
  const [clientSecret, setClientSecret] = useState<string | null>(null);
  const [erreur, setErreur] = useState<string | null>(null);

  // Validation UUID : erreur dérivée au rendu, sans setState dans un effet.
  const idValide = estUuid(commandeId);
  const erreurAffichee = idValide ? erreur : "Identifiant de commande invalide.";

  useEffect(() => {
    if (!idValide || !stripeConfigure) return;
    let actif = true;
    // Charge la commande et crée le PaymentIntent en parallèle.
    Promise.all([
      lireCommande(commandeId),
      creerPaymentIntent(commandeId),
    ])
      .then(([cmd, intent]) => {
        if (!actif) return;
        setCommande(cmd);
        // Ne pas logger le client_secret (contrainte C1).
        setClientSecret(intent.client_secret);
      })
      .catch((e: unknown) => {
        if (!actif) return;
        setErreur(
          e instanceof Error ? e.message : "Erreur de chargement."
        );
      });
    return () => { actif = false; };
  }, [idValide, commandeId]);

  return (
    <Page titre="Paiement">
      {!stripeConfigure && (
        <Alerte message="Le paiement en ligne n'est pas configuré sur cet environnement (clé Stripe absente). Contactez l'administrateur." />
      )}
      {stripeConfigure && erreurAffichee && <Alerte message={erreurAffichee} />}
      {stripeConfigure && !erreurAffichee && (!commande || !clientSecret) && <p>Chargement…</p>}
      {commande && clientSecret && (
        <Elements
          stripe={stripePromise}
          options={{
            clientSecret,
            locale: "fr",
            appearance: { theme: "stripe" },
          }}
        >
          <FormulairePaiement commande={commande} />
        </Elements>
      )}
    </Page>
  );
}
