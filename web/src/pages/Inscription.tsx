import { useState, type FormEvent } from "react";
import { Link, useNavigate } from "react-router-dom";
import { apiInscription } from "../api";

export default function Inscription() {
  const navigate = useNavigate();
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [erreur, setErreur] = useState<string | null>(null);
  const [chargement, setChargement] = useState(false);

  async function handleSubmit(e: FormEvent) {
    e.preventDefault();
    setErreur(null);
    setChargement(true);
    try {
      const res = await apiInscription(email, password);
      if (res.ok) {
        navigate("/connexion?inscription=ok");
      } else {
        const data = (await res.json()) as Record<string, string[]>;
        const messages = Object.values(data).flat().join(" ");
        setErreur(messages || "Inscription impossible. Vérifiez vos informations.");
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
        <h1 style={styles.titre}>Créer un compte</h1>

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
            <label htmlFor="password" style={styles.label}>
              Mot de passe
            </label>
            <input
              id="password"
              type="password"
              autoComplete="new-password"
              required
              value={password}
              onChange={(e) => setPassword(e.target.value)}
              style={styles.input}
            />
            <small style={styles.aide}>
              8 caractères minimum, une majuscule, une minuscule, un chiffre.
            </small>
          </div>

          <button type="submit" disabled={chargement} style={styles.bouton}>
            {chargement ? "Création en cours…" : "Créer mon compte"}
          </button>
        </form>

        <p style={styles.lien}>
          Déjà un compte ? <Link to="/connexion">Se connecter</Link>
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
  aide: { color: "#666", fontSize: "0.8rem", marginTop: 4, display: "block" },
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
    marginTop: "0.5rem",
  },
  lien: { textAlign: "center", marginTop: "1rem", fontSize: "0.9rem" },
};
