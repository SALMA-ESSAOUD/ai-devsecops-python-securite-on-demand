import { useEffect, useState } from "react";
import { Link } from "react-router-dom";
import { Alerte, Page, styles } from "../missions/ui";
import { listerRecus, type Recu } from "./api";

export default function MesRecus() {
  const [recus, setRecus] = useState<Recu[]>([]);
  const [erreur, setErreur] = useState("");
  const [chargement, setChargement] = useState(true);

  useEffect(() => {
    listerRecus()
      .then(setRecus)
      .catch(() => setErreur("Impossible de charger les reçus."))
      .finally(() => setChargement(false));
  }, []);

  return (
    <Page titre="Mes reçus">
      <p>
        <Link to="/missions" style={styles.lienRetour}>
          ← Mes missions
        </Link>
      </p>
      {erreur && <Alerte message={erreur} />}
      {chargement && <p>Chargement...</p>}
      {!chargement && recus.length === 0 && !erreur && (
        <p>Aucun reçu pour le moment.</p>
      )}
      {recus.length > 0 && (
        <div style={styles.defilement}>
          <table style={styles.tableau}>
            <thead>
              <tr>
                <th style={styles.th}>Numéro</th>
                <th style={styles.th}>Date</th>
                <th style={styles.th}>Montant</th>
                <th style={styles.th}>Actions</th>
              </tr>
            </thead>
            <tbody>
              {recus.map((r) => (
                <tr key={r.id}>
                  <td style={styles.td}>{r.numero}</td>
                  <td style={styles.td}>
                    {new Date(r.emis_le).toLocaleDateString("fr-FR")}
                  </td>
                  <td style={styles.td}>{r.montant_formate}</td>
                  <td style={styles.td}>
                    <Link to={`/recus/${r.id}`} style={styles.lien}>
                      Voir
                    </Link>
                    {" | "}
                    <button
                      onClick={() => window.open(`/recus/${r.id}`, "_blank")}
                      style={{
                        background: "none",
                        border: "none",
                        cursor: "pointer",
                        color: "#2c3e50",
                        textDecoration: "underline",
                        fontSize: "0.85rem",
                        padding: 0,
                      }}
                    >
                      Télécharger
                    </button>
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
