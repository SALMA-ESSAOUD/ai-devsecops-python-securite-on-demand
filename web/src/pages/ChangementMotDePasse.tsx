import { useState, type FormEvent } from "react";
import { apiChangerMotDePasse, saveTokens } from "../api";
import { Alerte, styles as ui } from "../missions/ui";

/** Changement du mot de passe depuis le profil. Les autres appareils sont
 *  déconnectés ; celui-ci reçoit une nouvelle paire de jetons. */
export default function ChangementMotDePasse() {
  const [actuel, setActuel] = useState("");
  const [nouveau, setNouveau] = useState("");
  const [erreur, setErreur] = useState<string | null>(null);
  const [succes, setSucces] = useState(false);
  const [envoi, setEnvoi] = useState(false);

  async function handleSubmit(e: FormEvent) {
    e.preventDefault();
    setErreur(null);
    setSucces(false);
    setEnvoi(true);
    try {
      const res = await apiChangerMotDePasse(actuel, nouveau);
      const data = (await res.json()) as Record<string, string | string[]>;
      if (res.ok) {
        saveTokens(data.access as string, data.refresh as string);
        setActuel("");
        setNouveau("");
        setSucces(true);
      } else {
        setErreur(Object.values(data).flat().join(" "));
      }
    } catch {
      setErreur("Impossible de contacter le serveur.");
    } finally {
      setEnvoi(false);
    }
  }

  return (
    <div style={ui.carte}>
      <h2 style={ui.carteTitre}>Changer mon mot de passe</h2>
      {erreur && <Alerte message={erreur} />}
      {succes && (
        <p role="status">Mot de passe changé. Vos autres appareils ont été déconnectés.</p>
      )}
      <form onSubmit={handleSubmit} style={styles.formulaire}>
        <label htmlFor="mdp-actuel">Mot de passe actuel</label>
        <input
          id="mdp-actuel"
          type="password"
          autoComplete="current-password"
          required
          value={actuel}
          onChange={(e) => setActuel(e.target.value)}
          style={styles.input}
        />
        <label htmlFor="mdp-nouveau">Nouveau mot de passe</label>
        <input
          id="mdp-nouveau"
          type="password"
          autoComplete="new-password"
          required
          minLength={12}
          maxLength={128}
          value={nouveau}
          onChange={(e) => setNouveau(e.target.value)}
          style={styles.input}
        />
        <small style={ui.petit}>
          12 caractères minimum. Une phrase facile à retenir convient.
        </small>
        <button type="submit" disabled={envoi} style={ui.boutonSecondaire}>
          {envoi ? "Enregistrement…" : "Changer le mot de passe"}
        </button>
      </form>
    </div>
  );
}

const styles: Record<string, React.CSSProperties> = {
  formulaire: { display: "grid", gap: "0.5rem", maxWidth: 420 },
  input: {
    padding: "0.5rem",
    border: "1px solid #ccc",
    borderRadius: 4,
    fontSize: "1rem",
  },
};
