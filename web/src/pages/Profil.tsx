import { useEffect, useState } from "react";
import { useNavigate } from "react-router-dom";
import { apiDeconnexion, apiMoi, clearTokens, getAccessToken } from "../api";

interface Utilisateur {
  id: string;
  email: string;
  role: string;
  created_at: string;
}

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

  if (erreur) {
    return (
      <main style={styles.page}>
        <p role="alert" style={styles.erreur}>{erreur}</p>
      </main>
    );
  }

  if (!utilisateur) {
    return <main style={styles.page}><p>Chargement…</p></main>;
  }

  return (
    <main style={styles.page}>
      <div style={styles.carte}>
        <h1 style={styles.titre}>Mon profil</h1>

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

        <button
          onClick={handleDeconnexion}
          disabled={deconnexion}
          style={styles.boutonDeconnexion}
        >
          {deconnexion ? "Déconnexion…" : "Se déconnecter"}
        </button>
      </div>
    </main>
  );
}

const styles: Record<string, React.CSSProperties> = {
  page: {
    minHeight: "100vh",
    display: "flex",
    alignItems: "center",
    justifyContent: "center",
    background: "#f5f5f5",
    fontFamily: "sans-serif",
  },
  carte: {
    background: "#fff",
    borderRadius: 8,
    padding: "2rem",
    width: "100%",
    maxWidth: 420,
    boxShadow: "0 2px 8px rgba(0,0,0,0.1)",
  },
  titre: { marginTop: 0, marginBottom: "1.5rem", fontSize: "1.5rem" },
  erreur: {
    background: "#fde8e8",
    color: "#c0392b",
    padding: "0.75rem",
    borderRadius: 4,
    fontSize: "0.9rem",
  },
  liste: { margin: 0, padding: 0 },
  dt: {
    fontWeight: 600,
    fontSize: "0.85rem",
    color: "#666",
    marginTop: "0.75rem",
  },
  dd: { margin: 0, fontSize: "1rem" },
  boutonDeconnexion: {
    marginTop: "2rem",
    width: "100%",
    padding: "0.75rem",
    background: "#c0392b",
    color: "#fff",
    border: "none",
    borderRadius: 4,
    fontSize: "1rem",
    cursor: "pointer",
  },
};
