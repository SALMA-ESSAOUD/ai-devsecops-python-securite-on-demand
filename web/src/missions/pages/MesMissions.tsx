import { useEffect, useState } from "react";
import { Link } from "react-router-dom";
import { ErreurApi, listerCommandes, type Commande } from "../api";
import { Alerte, EtatBadge, Page, formatDate, formatPrix, styles, useRole } from "../ui";

/** Liste des commandes du client connecté (le serveur filtre par propriétaire). */
export default function MesMissions() {
  const { pret } = useRole("client");
  const [commandes, setCommandes] = useState<Commande[] | null>(null);
  const [erreur, setErreur] = useState<string | null>(null);

  useEffect(() => {
    if (!pret) return;
    listerCommandes()
      .then(setCommandes)
      .catch((e) => setErreur(e instanceof ErreurApi ? e.message : "Erreur de chargement."));
  }, [pret]);

  return (
    <Page titre="Mes missions">
      {erreur && <Alerte message={erreur} />}
      {!commandes && !erreur && <p>Chargement…</p>}
      {commandes?.length === 0 && (
        <p>
          Aucune commande pour l'instant. <Link to="/catalogue" style={styles.lien}>Voir le catalogue</Link>
        </p>
      )}
      {commandes && commandes.length > 0 && (
        <p><Link to="/recus" style={styles.lien}>Mes reçus →</Link></p>
      )}
      {commandes && commandes.length > 0 && (
        <div style={styles.defilement}>
        <table style={styles.tableau}>
          <thead>
            <tr>
              <th style={styles.th}>Prestation</th>
              <th style={styles.th}>Périmètre</th>
              <th style={styles.th}>Montant</th>
              <th style={styles.th}>État</th>
              <th style={styles.th}>Commandée le</th>
            </tr>
          </thead>
          <tbody>
            {commandes.map((c) => (
              <tr key={c.id}>
                <td style={styles.td}>
                  <Link to={`/missions/${c.id}`} style={styles.lien}>{c.offre.intitule}</Link>
                </td>
                <td style={styles.td}>{c.perimetre_valeur}</td>
                <td style={styles.td}>{formatPrix(c.montant_centimes, c.devise)}</td>
                <td style={styles.td}><EtatBadge etat={c.etat} /></td>
                <td style={styles.td}>{formatDate(c.created_at)}</td>
              </tr>
            ))}
          </tbody>
        </table>
        </div>
      )}
    </Page>
  );
}
