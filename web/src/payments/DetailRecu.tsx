import { useEffect, useState } from "react";
import { useParams, Link } from "react-router-dom";
import { Alerte, Page } from "../missions/ui";
import { lireRecu, type Recu } from "./api";

export default function DetailRecu() {
  const { id } = useParams<{ id: string }>();
  const [recu, setRecu] = useState<Recu | null>(null);
  const [erreur, setErreur] = useState("");

  useEffect(() => {
    if (!id) return;
    lireRecu(id)
      .then(setRecu)
      .catch(() => setErreur("Reçu introuvable."));
  }, [id]);

  if (erreur) return <Page titre="Reçu de paiement"><Alerte message={erreur} /></Page>;
  if (!recu) return <Page titre="Reçu de paiement"><p>Chargement…</p></Page>;

  return (
    <Page titre="Reçu de paiement">
    <div
      style={{
        maxWidth: 600,
        background: "#fff",
        color: "#1e293b",
        borderRadius: 12,
        fontFamily: "serif",
        padding: 32,
        border: "1px solid #ccc",
      }}
    >
      <h2 style={{ fontSize: 24, marginTop: 0, marginBottom: 8 }}>Reçu n° {recu.numero}</h2>
      <p style={{ color: "#666" }}>
        <Link to="/recus">← Mes reçus</Link>
      </p>
      <hr />
      <table
        style={{ width: "100%", borderCollapse: "collapse", marginTop: 16 }}
      >
        <tbody>
          <tr>
            <td style={{ padding: "8px 0", fontWeight: "bold" }}>Numéro</td>
            <td>{recu.numero}</td>
          </tr>
          <tr>
            <td style={{ padding: "8px 0", fontWeight: "bold" }}>
              Date d&apos;émission
            </td>
            <td>{new Date(recu.emis_le).toLocaleString("fr-FR")}</td>
          </tr>
          <tr>
            <td style={{ padding: "8px 0", fontWeight: "bold" }}>Montant</td>
            <td>{recu.montant_formate}</td>
          </tr>
          <tr>
            <td style={{ padding: "8px 0", fontWeight: "bold" }}>
              Référence du paiement
            </td>
            <td style={{ fontFamily: "monospace", fontSize: 13 }}>
              {recu.reference_paiement}
            </td>
          </tr>
          <tr>
            <td style={{ padding: "8px 0", fontWeight: "bold" }}>
              ID Commande
            </td>
            <td style={{ fontFamily: "monospace", fontSize: 13 }}>
              {recu.commande_id}
            </td>
          </tr>
        </tbody>
      </table>
      <hr style={{ marginTop: 24 }} />
      <button
        onClick={() => window.print()}
        style={{ marginTop: 16, padding: "8px 24px", cursor: "pointer" }}
      >
        Imprimer
      </button>
    </div>
    </Page>
  );
}
