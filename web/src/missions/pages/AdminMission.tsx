import { useCallback, useEffect, useRef, useState, type FormEvent } from "react";
import { Link, useParams } from "react-router-dom";
import {
  ErreurApi,
  deposerRapport,
  estUuid,
  lireCommandeAdmin,
  lireRapportAdmin,
  telechargerRapportAdmin,
  transitionCommande,
  type CommandeAdmin,
  type Rapport,
} from "../api";
import {
  Alerte,
  ETATS,
  EtatBadge,
  Frise,
  Page,
  formatDate,
  formatPrix,
  formatTaille,
  styles,
  useRole,
} from "../ui";
import RemboursementAdmin from "../../payments/RemboursementAdmin";

const TAILLE_MAX = 10 * 1024 * 1024; // identique au serveur (RAPPORT_TAILLE_MAX)

/** Commande et, à partir de la livraison, son rapport. Un rapport n'existe
 *  qu'une fois la mission livrée : inutile de le demander avant (évite une
 *  404 attendue dans la console). */
async function lireMission(id: string): Promise<{ commande: CommandeAdmin; rapport: Rapport | null }> {
  const commande = await lireCommandeAdmin(id);
  const livree = commande.etat === "livree" || commande.etat === "cloturee";
  return { commande, rapport: livree ? await lireRapportAdmin(commande.id) : null };
}

/** Détail d'une mission : faire avancer l'état, déposer le rapport (EF-09, EF-10). */
export default function AdminMission() {
  const { id } = useParams();
  const { pret } = useRole("admin");
  const [commande, setCommande] = useState<CommandeAdmin | null>(null);
  const [rapport, setRapport] = useState<Rapport | null>(null);
  const [erreur, setErreur] = useState<string | null>(null);
  const [succes, setSucces] = useState<string | null>(null);
  const [action, setAction] = useState(false);
  const [fichier, setFichier] = useState<File | null>(null);
  const champFichier = useRef<HTMLInputElement>(null);
  // Identifiant invalide dans l'URL : erreur dérivée au rendu, sans appel
  // réseau ni mise à jour d'état dans un effet.
  const erreurAffichee = estUuid(id) ? erreur : "Mission introuvable.";

  const appliquer = useCallback((m: { commande: CommandeAdmin; rapport: Rapport | null }) => {
    setCommande(m.commande);
    setRapport(m.rapport);
  }, []);
  const signalerErreur = useCallback((e: unknown) => {
    setErreur(e instanceof ErreurApi ? e.message : "Erreur de chargement.");
  }, []);

  // Rechargement après une action (transition, dépôt).
  const charger = useCallback(async () => {
    if (!estUuid(id)) return;
    await lireMission(id).then(appliquer, signalerErreur);
  }, [id, appliquer, signalerErreur]);

  useEffect(() => {
    if (!pret || !estUuid(id)) return;
    lireMission(id).then(appliquer, signalerErreur);
  }, [pret, id, appliquer, signalerErreur]);

  async function avancer() {
    if (!commande?.transition_possible || action) return;
    const cible = ETATS.find((e) => e.valeur === commande.transition_possible)?.libelle;
    if (!window.confirm(`Passer la mission à l'état « ${cible} » ? Cette action est définitive.`)) return;
    setErreur(null);
    setSucces(null);
    setAction(true);
    try {
      setCommande(await transitionCommande(commande.id, commande.transition_possible));
      setSucces(`Mission passée à l'état « ${cible} ».`);
    } catch (e) {
      setErreur(e instanceof ErreurApi ? e.message : "Action impossible.");
      await charger(); // l'état a pu changer entre-temps (autre administrateur)
    } finally {
      setAction(false);
    }
  }

  function choisirFichier(f: File | null) {
    setErreur(null);
    if (f && (f.size > TAILLE_MAX || f.size === 0)) {
      setErreur("Le fichier doit faire entre 1 octet et 10 Mio.");
      setFichier(null);
      return;
    }
    if (f && !f.name.toLowerCase().endsWith(".pdf")) {
      setErreur("Seuls les fichiers PDF sont acceptés.");
      setFichier(null);
      return;
    }
    setFichier(f);
  }

  async function telecharger() {
    if (!commande || !rapport || action) return;
    setErreur(null);
    setAction(true);
    try {
      await telechargerRapportAdmin(commande.id, rapport.nom_fichier);
    } catch (err) {
      setErreur(err instanceof ErreurApi ? err.message : "Téléchargement impossible.");
    } finally {
      setAction(false);
    }
  }

  async function deposer(e: FormEvent) {
    e.preventDefault();
    if (!commande || !fichier || action) return;
    setErreur(null);
    setSucces(null);
    setAction(true);
    try {
      setRapport(await deposerRapport(commande.id, fichier));
      setFichier(null);
      if (champFichier.current) champFichier.current.value = "";
      setSucces("Rapport déposé, chiffré et mission livrée.");
      setCommande(await lireCommandeAdmin(commande.id));
    } catch (err) {
      setErreur(
        err instanceof ErreurApi ? (err.champs.fichier?.[0] ?? err.message) : "Dépôt impossible."
      );
    } finally {
      setAction(false);
    }
  }

  return (
    <Page espace="admin" titre="Mission (administration)">
      <p><Link to="/admin/missions" style={styles.lienRetour}>← Toutes les missions</Link></p>
      {erreurAffichee && <Alerte message={erreurAffichee} />}
      {succes && <Alerte message={succes} type="succes" />}
      {!commande && !erreurAffichee && <p>Chargement…</p>}
      {commande && (
        <div style={{ display: "grid", gap: "1rem" }}>
          <section style={styles.carte}>
            <h2 style={styles.carteTitre}>{commande.offre.intitule}</h2>
            <p><EtatBadge etat={commande.etat} /></p>
            <p>Client : <strong>{commande.client_email}</strong></p>
            <p>Périmètre : <strong>{commande.perimetre_valeur}</strong></p>
            <p>Montant : <strong>{formatPrix(commande.montant_centimes, commande.devise)}</strong></p>
            <p style={styles.petit}>Référence : <span style={styles.code}>{commande.id}</span></p>
            {commande.transition_possible && (
              <button type="button" style={styles.bouton} onClick={avancer} disabled={action}>
                Passer à « {ETATS.find((e) => e.valeur === commande.transition_possible)?.libelle} »
              </button>
            )}
            {commande.etat === "en_attente_paiement" && (
              <p style={styles.petit}>
                Le paiement est confirmé automatiquement par Hyperswitch ; aucune action manuelle.
              </p>
            )}
          </section>

          {commande.etat !== "en_attente_paiement" && (
            <RemboursementAdmin commandeId={commande.id} />
          )}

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

          {commande.rapport_attendu && !rapport && (
            <section style={styles.carte}>
              <h2 style={styles.carteTitre}>Déposer le rapport</h2>
              <p style={styles.petit}>
                PDF uniquement, 10 Mio maximum, sans contenu actif. Le fichier est chiffré
                au dépôt et la mission passe automatiquement à « Livrée ».
              </p>
              <form onSubmit={deposer}>
                <div style={styles.champ}>
                  <label htmlFor="fichier" style={styles.label}>Rapport (PDF)</label>
                  <input
                    id="fichier"
                    ref={champFichier}
                    type="file"
                    accept="application/pdf,.pdf"
                    onChange={(e) => choisirFichier(e.target.files?.[0] ?? null)}
                  />
                </div>
                <button type="submit" style={styles.bouton} disabled={!fichier || action}>
                  {action ? "Dépôt…" : "Déposer et livrer"}
                </button>
              </form>
            </section>
          )}

          {rapport && (
            <section style={styles.carte}>
              <h2 style={styles.carteTitre}>Rapport déposé</h2>
              <p>
                {rapport.nom_fichier} — {formatTaille(rapport.taille_octets)}, le{" "}
                {formatDate(rapport.depose_le)}
              </p>
              <p style={styles.petit}>
                SHA-256 : <span style={styles.code}>{rapport.empreinte_sha256}</span>
              </p>
              <button type="button" style={styles.bouton} onClick={telecharger} disabled={action}>
                {action ? "Téléchargement…" : "Télécharger le rapport"}
              </button>
            </section>
          )}
        </div>
      )}
    </Page>
  );
}
