import { useEffect, useState } from "react";
import { Link, useLocation, useParams } from "react-router-dom";
import {
  ErreurApi,
  estUuid,
  lireCommande,
  lireRapport,
  telechargerRapport,
  type Commande,
  type Rapport,
} from "../api";
import {
  Alerte,
  EtatBadge,
  Frise,
  Page,
  formatDate,
  formatPrix,
  formatTaille,
  styles,
  useRole,
} from "../ui";

/** Suivi d'une mission et téléchargement du rapport (EF-09, EF-11). */
export default function SuiviMission() {
  const { id } = useParams();
  const { pret } = useRole("client");
  const [commande, setCommande] = useState<Commande | null>(null);
  const [rapport, setRapport] = useState<Rapport | null>(null);
  const [erreur, setErreur] = useState<string | null>(null);
  const [telechargement, setTelechargement] = useState(false);
  // Identifiant invalide dans l'URL : erreur dérivée au rendu, sans appel
  // réseau ni mise à jour d'état dans un effet.
  const location = useLocation();
  const erreurAffichee = estUuid(id) ? erreur : "Mission introuvable.";
  const paiementReussi = (location.state as { paiementReussi?: boolean } | null)?.paiementReussi === true;

  useEffect(() => {
    if (!pret) return;
    if (!estUuid(id)) return;
    lireCommande(id)
      .then(async (c) => {
        setCommande(c);
        if (c.etat === "livree" || c.etat === "cloturee") setRapport(await lireRapport(c.id));
      })
      .catch((e) =>
        setErreur(e instanceof ErreurApi && e.statut === 404 ? "Mission introuvable." : "Erreur de chargement.")
      );
  }, [pret, id]);

  // Après un paiement accepté par Hyperswitch, la commande ne passe « payée »
  // qu'à la réception du webhook signé (TP2, Q21). On relit la commande
  // quelques secondes en attendant, au lieu d'annoncer le succès trop tôt.
  const enAttenteWebhook = paiementReussi && commande?.etat === "en_attente_paiement";
  useEffect(() => {
    if (!enAttenteWebhook || !estUuid(id)) return;
    let essais = 0;
    const minuterie = window.setInterval(() => {
      essais += 1;
      lireCommande(id)
        .then((c) => {
          if (c.etat !== "en_attente_paiement" || essais >= 15) {
            window.clearInterval(minuterie);
            setCommande(c);
          }
        })
        .catch(() => window.clearInterval(minuterie));
    }, 2000);
    return () => window.clearInterval(minuterie);
  }, [enAttenteWebhook, id]);

  async function telecharger() {
    if (!commande || !rapport || telechargement) return;
    setErreur(null);
    setTelechargement(true);
    try {
      await telechargerRapport(commande.id, rapport.nom_fichier);
    } catch (e) {
      setErreur(e instanceof ErreurApi ? e.message : "Téléchargement impossible.");
    } finally {
      setTelechargement(false);
    }
  }

  return (
    <Page titre="Suivi de mission">
      <p><Link to="/missions" style={styles.lienRetour}>← Mes missions</Link></p>
      {paiementReussi && commande && commande.etat !== "en_attente_paiement" && (
        <Alerte message="Paiement effectué avec succès !" type="succes" />
      )}
      {enAttenteWebhook && (
        <p role="status" style={styles.petit}>
          Paiement accepté par la banque, confirmation en cours… Cette page se met à jour toute seule.
        </p>
      )}
      {erreurAffichee && <Alerte message={erreurAffichee} />}
      {!commande && !erreurAffichee && <p>Chargement…</p>}
      {commande && (
        <div style={{ display: "grid", gap: "1rem" }}>
          <section style={styles.carte}>
            <h2 style={styles.carteTitre}>{commande.offre.intitule}</h2>
            <p><EtatBadge etat={commande.etat} /></p>
            <p>Périmètre : <strong>{commande.perimetre_valeur}</strong></p>
            <p>Montant : <strong>{formatPrix(commande.montant_centimes, commande.devise)}</strong></p>
            <p style={styles.petit}>Référence : <span style={styles.code}>{commande.id}</span></p>
            {commande.etat === "en_attente_paiement" && !enAttenteWebhook && (
              // Page de paiement fournie par le module Paiements (P2).
              <Link to={`/paiement/${commande.id}`} style={{ ...styles.bouton, textDecoration: "none", display: "inline-block" }}>
                Payer la commande
              </Link>
            )}
          </section>

          <section style={styles.carte}>
            <h2 style={styles.carteTitre}>Avancement</h2>
            <Frise
              etat={commande.etat}
              dates={{
                en_attente_paiement: commande.created_at,
                payee: commande.payee_le,
                en_cours: commande.demarree_le,
                livree: commande.livree_le,
                cloturee: commande.cloturee_le,
              }}
            />
          </section>

          {rapport && (
            <section style={styles.carte}>
              <h2 style={styles.carteTitre}>Rapport de mission</h2>
              <p>
                {rapport.nom_fichier} — {formatTaille(rapport.taille_octets)}, déposé le{" "}
                {formatDate(rapport.depose_le)}
              </p>
              <p style={styles.petit}>
                Empreinte SHA-256 (pour vérifier l'intégrité du fichier reçu) :<br />
                <span style={styles.code}>{rapport.empreinte_sha256}</span>
              </p>
              <button type="button" style={styles.bouton} onClick={telecharger} disabled={telechargement}>
                {telechargement ? "Téléchargement…" : "Télécharger le rapport"}
              </button>
            </section>
          )}
        </div>
      )}
    </Page>
  );
}
