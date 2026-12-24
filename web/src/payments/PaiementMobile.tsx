/**
 * Page de paiement ouverte par l'application mobile (P2).
 *
 * L'app crée le paiement avec son propre jeton, puis ouvre cette page dans un
 * navigateur sécurisé du téléphone. La page n'a donc pas de session : elle
 * reçoit seulement le client_secret, dans le fragment de l'URL (#cs=…), qui
 * n'est jamais envoyé au serveur ni placé dans l'en-tête Referer. Elle
 * l'efface de la barre d'adresse dès qu'elle l'a lu.
 *
 * Le client_secret ne permet que de régler ce paiement, au montant fixé par le
 * serveur. Le montant affiché (#m, #d) n'est qu'un libellé : le montant réel
 * est celui que Hyperswitch connaît. La commande n'est payée qu'après le
 * webhook signé, comme sur le web.
 *
 * Après le paiement, la page renvoie vers l'adresse fixe de l'app
 * (secondemand://paiement). Cette adresse n'est jamais lue dans l'URL : pas de
 * redirection ouverte.
 */
import { useEffect, useState } from "react";
import { useParams } from "react-router-dom";
import { estUuid } from "../missions/api";
import { Alerte, Page, styles } from "../missions/ui";
import { hyperswitchConfigure } from "./hyper";
import { FormulairePaiement, formaterMontant } from "./PaiementPage";

const RETOUR_APP = "secondemand://paiement";
const SECRET = /^pay_[A-Za-z0-9]+_secret_[A-Za-z0-9]+$/;
const DEVISE = /^[A-Z]{3}$/;

type Lecture = { clientSecret: string; montant: string | null } | null;

/** Lit le fragment une seule fois, puis l'efface de l'adresse et de l'historique. */
function lireFragment(): Lecture {
  const params = new URLSearchParams(window.location.hash.slice(1));
  const cs = params.get("cs") ?? "";
  if (window.location.hash) {
    window.history.replaceState(null, "", window.location.pathname + window.location.search);
  }
  if (!SECRET.test(cs)) return null;
  const m = Number(params.get("m"));
  const d = params.get("d") ?? "";
  const montant = Number.isSafeInteger(m) && m > 0 && DEVISE.test(d) ? formaterMontant(m, d) : null;
  return { clientSecret: cs, montant };
}

function retournerALApp(commandeId: string) {
  window.location.assign(`${RETOUR_APP}?commande=${encodeURIComponent(commandeId)}`);
}

export default function PaiementMobile() {
  const { commandeId } = useParams();
  const idValide = estUuid(commandeId);
  // Retour d'une authentification 3-D Secure : rien à saisir, on rend la main à l'app.
  const retour3ds = new URLSearchParams(window.location.search).has("retour");
  const [lecture] = useState<Lecture>(() => (retour3ds ? null : lireFragment()));
  const [termine, setTermine] = useState(false);

  useEffect(() => {
    if (idValide && retour3ds) retournerALApp(commandeId);
  }, [idValide, retour3ds, commandeId]);

  return (
    <Page titre="Paiement">
      {!hyperswitchConfigure && (
        <Alerte message="Le paiement en ligne n'est pas configuré sur cet environnement." />
      )}
      {!idValide && <Alerte message="Identifiant de commande invalide." />}
      {idValide && !retour3ds && !lecture && (
        <Alerte message="Lien de paiement invalide ou déjà utilisé. Relancez le paiement depuis l'application." />
      )}
      {idValide && (retour3ds || termine) && (
        <div style={styles.carte}>
          <p>Paiement envoyé. Retour à l'application…</p>
          <button type="button" style={styles.bouton} onClick={() => retournerALApp(commandeId)}>
            Retourner à l'application
          </button>
        </div>
      )}
      {hyperswitchConfigure && idValide && lecture && !termine && (
        <FormulairePaiement
          titre="Commande SecOnDemand"
          montantFormate={lecture.montant ?? "la commande"}
          clientSecret={lecture.clientSecret}
          urlRetour3ds={`${window.location.origin}/paiement-mobile/${commandeId}?retour=1`}
          surSucces={() => {
            setTermine(true);
            retournerALApp(commandeId);
          }}
        />
      )}
    </Page>
  );
}
