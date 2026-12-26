import { useEffect, useState } from "react";
import { Link, useNavigate } from "react-router-dom";
import { apiDeconnexion, apiMoi, clearTokens, getAccessToken } from "../api";
import ChangementEmail from "./ChangementEmail";
import ChangementMotDePasse from "./ChangementMotDePasse";
import { Alerte, Page, styles as ui } from "../missions/ui";

interface Utilisateur {
  id: string;
  email: string;
  role: "client" | "admin";
  created_at: string;
}

// Raccourcis affichés après la connexion, selon le rôle : la page de profil
// sert aussi de point d'entrée vers le reste de l'application.
const RACCOURCIS: Record<Utilisateur["role"], { to: string; titre: string; texte: string }[]> = {
  client: [
    { to: "/catalogue", titre: "Catalogue", texte: "Commander une prestation de sécurité." },
    { to: "/missions", titre: "Mes missions", texte: "Suivre l'avancement et télécharger les rapports." },
    { to: "/recus", titre: "Mes reçus", texte: "Consulter et imprimer les reçus de paiement." },
  ],
  admin: [
    { to: "/admin/missions", titre: "Missions", texte: "Faire avancer les missions et déposer les rapports." },
    { to: "/dashboard", titre: "Tableau de bord", texte: "Alertes de sécurité et journal d'audit." },
  ],
};

export default function Profil() {
  const navigate = useNavigate();
  const [utilisateur, setUtilisateur] = useState<Utilisateur | null>(null);
  const [erreur, setErreur] = useState<string | null>(null);
  const [deconnexion, setDeconnexion] = useState(false);

  useEffect(() => {
    if (!getAccessToken()) {
      navigate("/connexion");
      return;
    }
    apiMoi()
      .then(async (res) => {
        if (res.status === 401) {
          clearTokens();
          navigate("/connexion");
          return;
        }
        if (!res.ok) throw new Error("Erreur serveur");
        const data = (await res.json()) as Utilisateur;
        setUtilisateur(data);
      })
      .catch(() => setErreur("Impossible de charger le profil."));
  }, [navigate]);

  async function handleDeconnexion() {
    setDeconnexion(true);
    try {
      await apiDeconnexion();
    } finally {
      clearTokens();
      navigate("/connexion");
    }
  }

  return (
    <Page titre="Mon profil" espace={utilisateur?.role}>
      {erreur && <Alerte message={erreur} />}
      {!erreur && !utilisateur && <p>Chargement…</p>}
      {utilisateur && (
        <div style={{ display: "grid", gap: "1rem" }}>
          <div className="sod-grille" style={ui.grille}>
            {RACCOURCIS[utilisateur.role].map((r) => (
              <Link key={r.to} to={r.to} style={{ ...ui.carte, textDecoration: "none", color: "inherit" }}>
                <h2 style={ui.carteTitre}>{r.titre} →</h2>
                <p style={{ ...ui.petit, margin: 0 }}>{r.texte}</p>
              </Link>
            ))}
          </div>

          <div style={ui.carte}>
            <h2 style={ui.carteTitre}>Mon compte</h2>
            <dl style={styles.liste}>
              <dt style={styles.dt}>Adresse e-mail</dt>
              <dd style={styles.dd}>{utilisateur.email}</dd>

              <dt style={styles.dt}>Rôle</dt>
              <dd style={styles.dd}>
                {utilisateur.role === "admin" ? "Administrateur" : "Client"}
              </dd>

              <dt style={styles.dt}>Membre depuis</dt>
              <dd style={styles.dd}>
                {new Date(utilisateur.created_at).toLocaleDateString("fr-FR")}
              </dd>
            </dl>

            <div style={styles.actions}>
              <Link to="/mfa" style={{ ...ui.boutonSecondaire, textDecoration: "none" }}>
                Double authentification (MFA)
              </Link>
              <button
                onClick={handleDeconnexion}
                disabled={deconnexion}
                style={styles.boutonDeconnexion}
              >
                {deconnexion ? "Déconnexion…" : "Se déconnecter"}
              </button>
            </div>
          </div>

          <ChangementEmail />
          <ChangementMotDePasse />
        </div>
      )}
    </Page>
  );
}

const styles: Record<string, React.CSSProperties> = {
  liste: { margin: 0, padding: 0 },
  dt: {
    fontWeight: 600,
    fontSize: "0.85rem",
    color: "#666",
    marginTop: "0.75rem",
  },
  dd: { margin: 0, fontSize: "1rem" },
  actions: { display: "flex", gap: "1rem", flexWrap: "wrap", marginTop: "1.5rem" },
  boutonDeconnexion: {
    padding: "0.75rem 1.5rem",
    background: "#c0392b",
    color: "#fff",
    border: "none",
    borderRadius: 4,
    fontSize: "1rem",
    cursor: "pointer",
  },
};
