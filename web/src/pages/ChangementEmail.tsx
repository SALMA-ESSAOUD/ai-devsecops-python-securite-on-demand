import { useState, type CSSProperties, type FormEvent } from "react";
import { apiChangerEmail } from "../api";
import { Alerte, styles as ui } from "../missions/ui";

/** Changement d'adresse e-mail depuis le profil. L'adresse ne change qu'après
 *  un clic sur le lien envoyé à la nouvelle. */
export default function ChangementEmail() {
  const [email, setEmail] = useState("");
  const [motDePasse, setMotDePasse] = useState("");
  const [erreur, setErreur] = useState<string | null>(null);
  const [message, setMessage] = useState<string | null>(null);
  const [envoi, setEnvoi] = useState(false);

  async function handleSubmit(e: FormEvent) {
    e.preventDefault();
    setErreur(null);
    setMessage(null);
    setEnvoi(true);
    try {
      const res = await apiChangerEmail(motDePasse, email);
      const texte = Object.values((await res.json()) as Record<string, string | string[]>)
        .flat()
        .join(" ");
      if (res.ok) {
        setEmail("");
        setMotDePasse("");
        setMessage(texte);
      } else {
        setErreur(texte);
      }
    } catch {
      setErreur("Impossible de contacter le serveur.");
    } finally {
      setEnvoi(false);
    }
  }

  return (
    <div style={ui.carte}>
      <h2 style={ui.carteTitre}>Changer mon adresse e-mail</h2>
      {erreur && <Alerte message={erreur} />}
      {message && <p role="status">{message}</p>}
      <form onSubmit={handleSubmit} style={styles.formulaire}>
        <label htmlFor="email-nouveau">Nouvelle adresse e-mail</label>
        <input
          id="email-nouveau"
          type="email"
          autoComplete="email"
          required
          maxLength={254}
          value={email}
          onChange={(e) => setEmail(e.target.value)}
          style={styles.input}
        />
        <label htmlFor="email-mdp">Votre mot de passe</label>
        <input
          id="email-mdp"
          type="password"
          autoComplete="current-password"
          required
          value={motDePasse}
          onChange={(e) => setMotDePasse(e.target.value)}
          style={styles.input}
        />
        <small style={ui.petit}>
          Un lien de confirmation sera envoyé à la nouvelle adresse.
        </small>
        <button type="submit" disabled={envoi} style={ui.boutonSecondaire}>
          {envoi ? "Envoi…" : "Changer l'adresse e-mail"}
        </button>
      </form>
    </div>
  );
}

const styles: Record<string, CSSProperties> = {
  formulaire: { display: "grid", gap: "0.5rem", maxWidth: 420 },
  input: {
    padding: "0.5rem",
    border: "1px solid #ccc",
    borderRadius: 4,
    fontSize: "1rem",
  },
};
