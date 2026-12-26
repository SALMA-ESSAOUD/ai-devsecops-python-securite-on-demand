import { useEffect, useState } from "react";
import { Link } from "react-router-dom";
import { apiConfirmerEmail } from "../api";
import { Alerte, Page, styles as ui } from "../missions/ui";

/** Page ouverte par le lien envoyé à la nouvelle adresse. Le changement demande
 *  un clic : un antivirus qui visite le lien ne doit rien confirmer. */
export default function ConfirmationEmail() {
  // Jeton dans le fragment (#jeton=…), retiré ensuite de l'adresse et de
  // l'historique, comme pour la réinitialisation du mot de passe.
  const [jeton] = useState(
    () => new URLSearchParams(window.location.hash.slice(1)).get("jeton") ?? ""
  );
  useEffect(() => {
    if (window.location.hash) {
      window.history.replaceState(window.history.state, "", window.location.pathname);
    }
  }, []);

  const [erreur, setErreur] = useState<string | null>(
    jeton ? null : "Lien invalide ou expiré."
  );
  const [fait, setFait] = useState(false);
  const [envoi, setEnvoi] = useState(false);

  async function confirmer() {
    setErreur(null);
    setEnvoi(true);
    try {
      const res = await apiConfirmerEmail(jeton);
      if (res.ok) setFait(true);
      else setErreur("Lien invalide ou expiré.");
    } catch {
      setErreur("Impossible de contacter le serveur.");
    } finally {
      setEnvoi(false);
    }
  }

  return (
    <Page titre="Nouvelle adresse e-mail">
      <div style={ui.carte}>
        {erreur && <Alerte message={erreur} />}
        {fait ? (
          <p role="status">
            Adresse modifiée. Utilisez-la à votre prochaine connexion.
          </p>
        ) : (
          jeton && (
            <button onClick={confirmer} disabled={envoi} style={ui.boutonSecondaire}>
              {envoi ? "Confirmation…" : "Confirmer ma nouvelle adresse"}
            </button>
          )
        )}
        <p>
          <Link to="/profil">Aller à mon profil</Link>
        </p>
      </div>
    </Page>
  );
}
