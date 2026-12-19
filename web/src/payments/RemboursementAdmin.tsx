import { useState } from "react";
import { Alerte, styles } from "../missions/ui";
import { rembourserCommande, type Remboursement } from "./api";

const LIBELLES: Record<Remboursement["statut"], string> = {
  en_cours: "en cours",
  reussi: "effectué",
  echec: "en échec",
};

/**
 * Remboursement intégral d'une commande payée, réservé à l'administrateur
 * (TP2, Q13). Le montant n'est pas saisi : le serveur rembourse le montant
 * du reçu. Un second remboursement est refusé par le serveur (409).
 */
export default function RemboursementAdmin({ commandeId }: { commandeId: string }) {
  const [motif, setMotif] = useState("");
  const [envoi, setEnvoi] = useState(false);
  const [erreur, setErreur] = useState<string | null>(null);
  const [resultat, setResultat] = useState<Remboursement | null>(null);

  async function rembourser(e: React.FormEvent) {
    e.preventDefault();
    if (envoi || motif.trim().length < 3) return;
    if (!window.confirm("Rembourser intégralement cette commande ? Cette action est définitive.")) {
      return;
    }
    setErreur(null);
    setEnvoi(true);
    try {
      setResultat(await rembourserCommande(commandeId, motif.trim()));
    } catch (err) {
      setErreur(err instanceof Error ? err.message : "Le remboursement a échoué.");
    } finally {
      setEnvoi(false);
    }
  }

  return (
    <section style={styles.carte}>
      <h2 style={styles.carteTitre}>Remboursement</h2>
      {resultat ? (
        <Alerte
          type="succes"
          message={`Remboursement ${LIBELLES[resultat.statut]} (${resultat.reference_remboursement || "référence en attente"}).`}
        />
      ) : (
        <form onSubmit={rembourser}>
          <div style={styles.champ}>
            <label htmlFor="motif-remboursement" style={styles.label}>Motif</label>
            <input
              id="motif-remboursement"
              type="text"
              maxLength={255}
              value={motif}
              onChange={(e) => setMotif(e.target.value)}
              placeholder="Ex. : annulation à la demande du client"
            />
          </div>
          {erreur && <Alerte message={erreur} />}
          <button
            type="submit"
            style={styles.bouton}
            disabled={envoi || motif.trim().length < 3}
          >
            {envoi ? "Remboursement…" : "Rembourser la commande"}
          </button>
        </form>
      )}
    </section>
  );
}
