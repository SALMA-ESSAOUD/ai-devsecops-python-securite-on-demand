import { useEffect, useState } from "react";
import { Link } from "react-router-dom";
import { getAccessToken } from "../../api";
import { ErreurApi, listerOffres, type Offre } from "../api";
import { Alerte, Page, formatPrix, styles } from "../ui";

/** Catalogue public des prestations (EF-07). Prix fixés par le serveur. */
export default function Catalogue() {
  const [offres, setOffres] = useState<Offre[] | null>(null);
  const [erreur, setErreur] = useState<string | null>(null);
  const connecte = Boolean(getAccessToken());

  useEffect(() => {
    listerOffres()
      .then(setOffres)
      .catch((e) =>
        setErreur(e instanceof ErreurApi ? e.message : "Impossible de charger le catalogue.")
      );
  }, []);

  return (
    <Page titre="Nos prestations">
      {erreur && <Alerte message={erreur} />}
      {!offres && !erreur && <p>Chargement…</p>}
      {offres && offres.length === 0 && <p>Aucune prestation disponible.</p>}
      <div style={styles.grille}>
        {offres?.map((o) => (
          <article key={o.id} style={{ ...styles.carte, display: "flex", flexDirection: "column" }}>
            <h2 style={{ marginTop: 0, fontSize: "1.15rem", color: "#2c3e50" }}>{o.intitule}</h2>
            <p style={{ flexGrow: 1, color: "#444", whiteSpace: "pre-line" }}>{o.description}</p>
            <p style={styles.petit}>Durée indicative : {o.duree_jours} jour{o.duree_jours > 1 ? "s" : ""}</p>
            <p style={styles.prix}>{formatPrix(o.prix_centimes, o.devise)}</p>
            <Link
              to={connecte ? `/commander/${o.id}` : "/connexion"}
              style={{ ...styles.bouton, textAlign: "center", textDecoration: "none" }}
            >
              {connecte ? "Commander" : "Se connecter pour commander"}
            </Link>
          </article>
        ))}
      </div>
    </Page>
  );
}
