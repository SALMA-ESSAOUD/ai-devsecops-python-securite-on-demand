import { useState, type FormEvent } from "react";
import { Link } from "react-router-dom";

/**
 * Page de réinitialisation du mot de passe (EF-05).
 *
 * Le message affiché après l'envoi est le même quel que soit le résultat : il
 * ne révèle pas si l'email existe.
 */
export default function Reinitialisation() {
  const [email, setEmail] = useState("");
  const [envoye, setEnvoye] = useState(false);
  const [erreur, setErreur] = useState<string | null>(null);
  const [chargement, setChargement] = useState(false);

  async function handleSubmit(e: FormEvent) {
    e.preventDefault();
    setErreur(null);
    setChargement(true);
    try {
      await fetch("/api/auth/reinitialisation/", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ email }),
      });
      // Toujours afficher le même message (EF-05 — ne révèle pas si l'email existe)
      setEnvoye(true);
    } catch {
      setErreur("Impossible de contacter le serveur. Réessayez plus tard.");
    } finally {
      setChargement(false);
    }
  }

  return (
    <main style={styles.page}>
      <div className="sod-verre" style={styles.carte}>
        <h1 style={styles.titre}>Mot de passe oublié</h1>

        {erreur && <p role="alert" style={styles.erreur}>{erreur}</p>}

        {envoye ? (
          <div>
            <p role="status" style={styles.succes}>
              Si un compte correspond à cette adresse, un lien de
              réinitialisation valable 15 minutes vous a été envoyé.
            </p>
            <p style={{ textAlign: "center", marginTop: "1rem" }}>
              <Link to="/connexion">Retour à la connexion</Link>
            </p>
          </div>
        ) : (
          <form onSubmit={handleSubmit} noValidate>
            <p style={{ color: "#666", fontSize: "0.9rem", marginBottom: "1.5rem" }}>
              Saisissez votre adresse e-mail pour recevoir un lien de
              réinitialisation.
            </p>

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

            <button type="submit" disabled={chargement} style={styles.bouton}>
              {chargement ? "Envoi…" : "Envoyer le lien"}
            </button>

            <p style={styles.lien}>
              <Link to="/connexion">Retour à la connexion</Link>
            </p>
          </form>
        )}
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
  titre: { color: "#0f172a", marginTop: 0, marginBottom: "1rem", fontSize: "1.5rem" },
  succes: {
    background: "#e8f5e9",
    color: "#27ae60",
    padding: "0.75rem",
    borderRadius: 4,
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
