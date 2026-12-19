import { useState, type FormEvent } from "react";
import { Link, useNavigate, useSearchParams } from "react-router-dom";
import { apiConnexion, saveTokens } from "../api";

export default function Connexion() {
  const navigate = useNavigate();
  const [searchParams] = useSearchParams();
  const inscriptionOk = searchParams.get("inscription") === "ok";

  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [erreur, setErreur] = useState<string | null>(null);
  const [chargement, setChargement] = useState(false);

  async function handleSubmit(e: FormEvent) {
    e.preventDefault();
    setErreur(null);
    setChargement(true);
    try {
      const res = await apiConnexion(email, password);
      if (res.ok) {
        const data = (await res.json()) as { access: string; refresh: string };
        saveTokens(data.access, data.refresh);
        navigate("/profil");
      } else if (res.status === 429) {
        setErreur(
          "Trop de tentatives. Veuillez patienter 15 minutes avant de réessayer."
        );
      } else {
        setErreur("Identifiants incorrects.");
      }
    } catch {
      setErreur("Impossible de contacter le serveur. Réessayez plus tard.");
    } finally {
      setChargement(false);
    }
  }

  return (
    <main style={styles.page}>
      <div className="sod-verre" style={styles.carte}>
        <h1 style={styles.titre}>Connexion</h1>

        {inscriptionOk && (
          <p role="status" style={styles.succes}>
            Compte créé avec succès. Connectez-vous.
          </p>
        )}

        {erreur && <p role="alert" style={styles.erreur}>{erreur}</p>}

        <form onSubmit={handleSubmit} noValidate>
          <div style={styles.champ}>
            <label htmlFor="email" style={styles.label}>Adresse e-mail</label>
            <input
              id="email"
              type="email"
              autoComplete="email"
              required
              value={email}
              onChange={(e) => setEmail(e.target.value)}
              style={styles.input}
            />
          </div>

          <div style={styles.champ}>
            <label htmlFor="password" style={styles.label}>Mot de passe</label>
            <input
              id="password"
              type="password"
              autoComplete="current-password"
              required
              value={password}
              onChange={(e) => setPassword(e.target.value)}
              style={styles.input}
            />
          </div>

          <div style={{ textAlign: "right", marginBottom: "1rem" }}>
            <Link to="/reinitialisation" style={{ fontSize: "0.85rem" }}>
              Mot de passe oublié ?
            </Link>
          </div>

          <button type="submit" disabled={chargement} style={styles.bouton}>
            {chargement ? "Connexion…" : "Se connecter"}
          </button>
        </form>

        <p style={styles.lien}>
          Pas encore de compte ? <Link to="/inscription">Créer un compte</Link>
        </p>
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
    background: "transparent",
    padding: "1rem",
    fontFamily: "sans-serif",
  },
  carte: {
    background: "rgba(255, 255, 255, 0.96)",
    color: "#1e293b",
    border: "1px solid rgba(34, 211, 238, 0.35)",
    borderRadius: 16,
    padding: "2rem",
    width: "100%",
    maxWidth: 420,
    boxShadow: "0 20px 50px rgba(2, 8, 23, 0.6), 0 0 40px rgba(34, 211, 238, 0.12)",
  },
  titre: { color: "#0f172a", marginTop: 0, marginBottom: "1.5rem", fontSize: "1.5rem" },
  succes: {
    background: "#e8f5e9",
    color: "#27ae60",
    padding: "0.75rem",
    borderRadius: 4,
    marginBottom: "1rem",
    fontSize: "0.9rem",
  },
  erreur: {
    background: "#fde8e8",
    color: "#c0392b",
    padding: "0.75rem",
    borderRadius: 4,
    marginBottom: "1rem",
    fontSize: "0.9rem",
  },
  champ: { marginBottom: "1rem" },
  label: { display: "block", marginBottom: 4, fontWeight: 600, fontSize: "0.9rem" },
  input: {
    width: "100%",
    padding: "0.5rem",
    border: "1px solid #ccc",
    borderRadius: 4,
    fontSize: "1rem",
    boxSizing: "border-box",
  },
  bouton: {
    width: "100%",
    padding: "0.75rem",
    background: "linear-gradient(135deg, #0891b2 0%, #2563eb 100%)",
    color: "#fff",
    fontWeight: 600,
    border: "none",
    borderRadius: 4,
    fontSize: "1rem",
    cursor: "pointer",
  },
  lien: { textAlign: "center", marginTop: "1rem", fontSize: "0.9rem" },
};
