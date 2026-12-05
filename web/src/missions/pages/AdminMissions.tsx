import { useEffect, useState } from "react";
import { Link } from "react-router-dom";
import { ErreurApi, listerCommandesAdmin, type CommandeAdmin, type Etat } from "../api";
import { Alerte, ETATS, EtatBadge, Page, formatDate, formatPrix, styles, useRole } from "../ui";

/** Espace administrateur : toutes les missions, filtrables par état (EF-09). */
export default function AdminMissions() {
  const { pret } = useRole("admin");
  const [etat, setEtat] = useState<Etat | "">("");
  const [commandes, setCommandes] = useState<CommandeAdmin[] | null>(null);
  const [erreur, setErreur] = useState<string | null>(null);

  useEffect(() => {
    if (!pret) return;
    listerCommandesAdmin(etat || undefined)
      .then(setCommandes)
      .catch((e) => setErreur(e instanceof ErreurApi ? e.message : "Erreur de chargement."));
  }, [pret, etat]);

  return (
    <Page espace="admin" titre="Administration des missions">
      <div style={{ ...styles.champ, maxWidth: 320 }}>
        <label htmlFor="filtre" style={styles.label}>Filtrer par état</label>
        <select
          id="filtre"
          style={styles.input}
          value={etat}
          onChange={(e) => {
            setCommandes(null); // affiche « Chargement… » pendant le nouveau filtre
            setEtat(e.target.value as Etat | "");
          }}
        >
          <option value="">Tous</option>
          {ETATS.map((e) => (
            <option key={e.valeur} value={e.valeur}>{e.libelle}</option>
          ))}
        </select>
      </div>
      {erreur && <Alerte message={erreur} />}
      {!commandes && !erreur && <p>Chargement…</p>}
      {commandes?.length === 0 && <p>Aucune mission.</p>}
      {commandes && commandes.length > 0 && (
        <div style={styles.defilement}>
        <table style={styles.tableau}>
          <thead>
            <tr>
              <th style={styles.th}>Client</th>
              <th style={styles.th}>Prestation</th>
              <th style={styles.th}>Périmètre</th>
              <th style={styles.th}>Montant</th>
              <th style={styles.th}>État</th>
              <th style={styles.th}>Commandée le</th>
              <th style={styles.th}>Action attendue</th>
            </tr>
          </thead>
          <tbody>
            {commandes.map((c) => (
              <tr key={c.id}>
                <td style={styles.td}>{c.client_email}</td>
                <td style={styles.td}>
                  <Link to={`/admin/missions/${c.id}`} style={styles.lien}>{c.offre.intitule}</Link>
                </td>
                <td style={styles.td}>{c.perimetre_valeur}</td>
                <td style={styles.td}>{formatPrix(c.montant_centimes, c.devise)}</td>
                <td style={styles.td}><EtatBadge etat={c.etat} /></td>
                <td style={styles.td}>{formatDate(c.created_at)}</td>
                <td style={styles.td}>
                  {c.rapport_attendu
                    ? "Déposer le rapport"
                    : c.transition_possible
                      ? `Passer à « ${ETATS.find((e) => e.valeur === c.transition_possible)?.libelle} »`
                      : "—"}
                </td>
              </tr>
            ))}
          </tbody>
        </table>
        </div>
      )}
    </Page>
  );
}
