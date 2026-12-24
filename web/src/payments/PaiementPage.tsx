import { useEffect, useRef, useState } from "react";
import { useNavigate, useParams } from "react-router-dom";
import { estUuid, lireCommande, type Commande } from "../missions/api";
import { Alerte, Page, styles } from "../missions/ui";
import { creerPaymentIntent } from "./api";
import {
  chargerHyper,
  hyperswitchConfigure,
  type HyperInstance,
  type HyperWidget,
  type HyperWidgets,
} from "./hyper";

// Statuts Hyperswitch qui signifient « paiement accepté » côté navigateur.
// Ce n'est qu'une indication pour l'affichage : la commande n'est marquée
// payée que par le webhook signé, après relecture du paiement par le serveur
// (TP2, Q21 : ne jamais se fier à la seule page de retour).
const STATUTS_ACCEPTES = new Set(["succeeded"]);

// ── Formulaire de paiement (partagé avec la page du mobile) ──────────────────

export function FormulairePaiement({
  titre,
  details,
  montantFormate,
  clientSecret,
  urlRetour3ds,
  surSucces,
}: {
  titre: string;
  details?: string;
  montantFormate: string;
  clientSecret: string;
  /** Page où revenir après une authentification 3-D Secure. */
  urlRetour3ds: string;
  /** Appelé quand le SDK a accepté le paiement (indication d'affichage seulement). */
  surSucces: (accepte: boolean) => void;
}) {
  const hyperRef = useRef<HyperInstance | null>(null);
  const widgetsRef = useRef<HyperWidgets | null>(null);
  const [pret, setPret] = useState(false);
  const [erreur, setErreur] = useState<string | null>(null);
  const [envoi, setEnvoi] = useState(false);

  // Monte les champs de carte du SDK (iframe de l'origine Hyperswitch).
  useEffect(() => {
    let actif = true;
    let widget: HyperWidget | null = null;
    chargerHyper()
      .then((hyper) => {
        if (!actif) return;
        const widgets = hyper.widgets({
          clientSecret,
          locale: "fr",
          // Thème clair : la carte qui contient le formulaire est claire.
          appearance: { theme: "default" },
        });
        const element = widgets.create("payment", { layout: "tabs" });
        element.mount("#paiement-hyperswitch");
        widget = element;
        hyperRef.current = hyper;
        widgetsRef.current = widgets;
        setPret(true);
      })
      .catch((e: unknown) => {
        if (!actif) return;
        setErreur(e instanceof Error ? e.message : "Erreur de chargement.");
      });
    return () => {
      actif = false;
      widget?.unmount?.();
    };
  }, [clientSecret]);

  async function handleSubmit(e: React.FormEvent) {
    e.preventDefault();
    const hyper = hyperRef.current;
    const widgets = widgetsRef.current;
    if (!hyper || !widgets || envoi) return;
    setErreur(null);
    setEnvoi(true);
    try {
      const { error, status } = await hyper.confirmPayment({
        widgets,
        elements: widgets,
        confirmParams: {
          // Retour après l'authentification 3-D Secure, si elle a lieu.
          return_url: urlRetour3ds,
        },
        redirect: "if_required",
      });
      if (error) {
        setErreur(error.message ?? "Paiement refusé.");
        setEnvoi(false);
        return;
      }
      surSucces(STATUTS_ACCEPTES.has(status ?? ""));
    } catch {
      setErreur("Une erreur inattendue est survenue.");
      setEnvoi(false);
    }
  }

  return (
    <form onSubmit={handleSubmit} style={{display: "grid", gap: "1rem"}}>
      <div style={styles.carte}>
        <h2 style={styles.carteTitre}>{titre}</h2>
        <p>
          Montant à payer :{" "}
          <strong style={styles.prix}>{montantFormate}</strong>
        </p>
        {details && <p style={styles.petit}>{details}</p>}
      </div>

      <div style={styles.carte}>
        <h2 style={styles.carteTitre}>Coordonnées de paiement</h2>
        <p style={{...styles.petit, marginBottom: "1rem"}}>
          Vos données de carte sont saisies dans le module sécurisé de notre
          prestataire de paiement (Hyperswitch) et ne transitent jamais par
          nos serveurs.
        </p>
        {/* Les champs de carte sont dans une iframe du SDK Hyperswitch : aucune
            donnée de carte n'est lisible par notre code (TP2, Q18-Q19, Q25). */}
        <div id="paiement-hyperswitch" style={{marginBottom: "1rem", minHeight: "3rem"}} />
        {!pret && !erreur && <p style={styles.petit}>Chargement du module de paiement…</p>}
        {erreur && <Alerte message={erreur} />}
        <button
          type="submit"
          style={styles.bouton}
          disabled={!pret || envoi}
        >
          {envoi ? "Traitement…" : `Payer ${montantFormate}`}
        </button>
      </div>
    </form>
  );
}

export function formaterMontant(centimes: number, devise: string): string {
  return new Intl.NumberFormat("fr-FR", {
    style: "currency",
    currency: devise.toUpperCase(),
  }).format(centimes / 100);
}

// ── Page principale ───────────────────────────────────────────────────────────

export default function PaiementPage() {
  const { commandeId } = useParams();
  const navigate = useNavigate();
  const [commande, setCommande] = useState<Commande | null>(null);
  const [clientSecret, setClientSecret] = useState<string | null>(null);
  const [erreur, setErreur] = useState<string | null>(null);

  // Validation UUID : erreur dérivée au rendu, sans setState dans un effet.
  const idValide = estUuid(commandeId);
  const erreurAffichee = idValide ? erreur : "Identifiant de commande invalide.";

  useEffect(() => {
    if (!idValide || !hyperswitchConfigure) return;
    let actif = true;
    // Charge la commande et crée le paiement en parallèle.
    Promise.all([
      lireCommande(commandeId),
      creerPaymentIntent(commandeId),
    ])
      .then(([cmd, paiement]) => {
        if (!actif) return;
        setCommande(cmd);
        // Ne jamais journaliser le client_secret (contrainte C1).
        setClientSecret(paiement.client_secret);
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
      {!hyperswitchConfigure && (
        <Alerte message="Le paiement en ligne n'est pas configuré sur cet environnement (clé publique Hyperswitch absente). Contactez l'administrateur." />
      )}
      {hyperswitchConfigure && erreurAffichee && <Alerte message={erreurAffichee} />}
      {hyperswitchConfigure && !erreurAffichee && (!commande || !clientSecret) && <p>Chargement…</p>}
      {commande && clientSecret && (
        <FormulairePaiement
          titre={commande.offre.intitule}
          details={`Périmètre : ${commande.perimetre_valeur}`}
          montantFormate={formaterMontant(commande.montant_centimes, commande.devise)}
          clientSecret={clientSecret}
          urlRetour3ds={`${window.location.origin}/missions/${commande.id}`}
          surSucces={(accepte) =>
            navigate(`/missions/${commande.id}`, {
              state: { paiementReussi: accepte },
              replace: true,
            })
          }
        />
      )}
    </Page>
  );
}
