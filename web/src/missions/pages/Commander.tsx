import { useEffect, useState, type FormEvent } from "react";
import { Link, useNavigate, useParams } from "react-router-dom";
import {
  ErreurApi,
  creerCommande,
  estUuid,
  lireOffre,
  type Offre,
  type TypePerimetre,
} from "../api";
import { Alerte, Page, erreurPerimetre, formatPrix, styles, useRole } from "../ui";

/**
 * Commande d'une prestation (EF-08).
 * Le formulaire n'envoie que l'offre et le périmètre ; le montant affiché
 * est celui du serveur et celui facturé est recalculé côté serveur.
 */
export default function Commander() {
  const { offreId } = useParams();
  const navigate = useNavigate();
  const { pret } = useRole("client");

  const [offre, setOffre] = useState<Offre | null>(null);
  const [type, setType] = useState<TypePerimetre>("domaine");
  const [valeur, setValeur] = useState("");
  const [engagement, setEngagement] = useState(false);
  const [erreur, setErreur] = useState<string | null>(null);
  const [erreurChamp, setErreurChamp] = useState<string | null>(null);
  const [envoi, setEnvoi] = useState(false);
  // Identifiant invalide dans l'URL : erreur dérivée au rendu, sans appel
  // réseau ni mise à jour d'état dans un effet.
  const erreurAffichee = estUuid(offreId) ? erreur : "Prestation introuvable.";

  useEffect(() => {
    if (!estUuid(offreId)) return;
    lireOffre(offreId)
      .then(setOffre)
      .catch(() => setErreur("Prestation introuvable ou indisponible."));
  }, [offreId]);

  async function envoyer(e: FormEvent) {
    e.preventDefault();
    if (!offre || envoi) return;
    setErreur(null);
    const local = erreurPerimetre(type, valeur);
    setErreurChamp(local);
    if (local) return;
    setEnvoi(true);
    try {
      const commande = await creerCommande(offre.id, type, valeur.trim());
      navigate(`/missions/${commande.id}`);
    } catch (err) {
      if (err instanceof ErreurApi) {
        setErreurChamp(err.champs.perimetre_valeur?.[0] ?? null);
        setErreur(
          err.champs.offre ? "Cette prestation n'est plus disponible." : err.message
        );
      } else {
        setErreur("Impossible de contacter le serveur.");
      }
    } finally {
      setEnvoi(false);
    }
  }

  if (!pret) return <Page titre="Commander"><p>Chargement…</p></Page>;

  return (
    <Page titre="Commander une prestation">
      {erreurAffichee && <Alerte message={erreurAffichee} />}
      {offre && (
        <div style={styles.carte}>
          <h2 style={styles.carteTitre}>{offre.intitule}</h2>
          <p style={styles.prix}>{formatPrix(offre.prix_centimes, offre.devise)}</p>
          <form onSubmit={envoyer} noValidate>
            <fieldset style={{ border: "none", padding: 0, margin: "0 0 1rem" }}>
              <legend style={styles.label}>Type de périmètre</legend>
              {(["domaine", "adresse_ip"] as const).map((t) => (
                <label key={t} style={{ marginRight: "1.5rem" }}>
                  <input
                    type="radio"
                    name="type"
                    value={t}
                    checked={type === t}
                    onChange={() => setType(t)}
                  />{" "}
                  {t === "domaine" ? "Nom de domaine" : "Adresse IP"}
                </label>
              ))}
            </fieldset>
            <div style={styles.champ}>
              <label htmlFor="perimetre" style={styles.label}>
                {type === "domaine" ? "Domaine cible" : "Adresse IP cible"}
              </label>
              <input
                id="perimetre"
                style={styles.input}
                value={valeur}
                maxLength={253}
                autoComplete="off"
                spellCheck={false}
                placeholder={type === "domaine" ? "exemple-fictif.com" : "203.0.113.10"}
                aria-invalid={Boolean(erreurChamp)}
                aria-describedby={erreurChamp ? "perimetre-erreur" : undefined}
                onChange={(e) => setValeur(e.target.value)}
              />
              {erreurChamp && (
                <p id="perimetre-erreur" role="alert" style={{ color: "#c0392b", fontSize: "0.85rem" }}>
                  {erreurChamp}
                </p>
              )}
            </div>
            <label style={{ display: "block", marginBottom: "1rem", fontSize: "0.9rem" }}>
              <input
                type="checkbox"
                checked={engagement}
                onChange={(e) => setEngagement(e.target.checked)}
              />{" "}
              Je certifie être autorisé à faire tester ce périmètre.
            </label>
            <button type="submit" style={styles.bouton} disabled={envoi || !engagement}>
              {envoi ? "Envoi…" : "Valider la commande"}
            </button>
            <Link
              to="/catalogue"
              style={{ ...styles.boutonSecondaire, marginLeft: "0.75rem", textDecoration: "none", display: "inline-block" }}
            >
              Annuler
            </Link>
          </form>
        </div>
      )}
    </Page>
  );
}
