import { useEffect, useState } from "react";
import { useNavigate } from "react-router-dom";
import { apiFetch, clearTokens, getAccessToken } from "../api";
import { Alerte, Page } from "../missions/ui";

interface Alertes {
  echecs_authentification: number;
  paiements_confirmes: number;
  paiements_echecs: number;
}

interface CompteurAction {
  action: string;
  total: number;
}

interface EntreeAudit {
  id: string;
  actor_email: string;
  action: string;
  target_type: string;
  target_id: string;
  ip_address: string | null;
  result: string;
  detail: string;
  created_at: string;
}

interface DashboardData {
  periode: string;
  alertes: Alertes;
  compteurs_actions: CompteurAction[];
  journal_recent: EntreeAudit[];
}

export default function Dashboard() {
  const navigate = useNavigate();
  const [data, setData] = useState<DashboardData | null>(null);
  const [erreur, setErreur] = useState<string | null>(null);

  useEffect(() => {
    if (!getAccessToken()) {
      navigate("/connexion");
      return;
    }
    apiFetch("/audit/dashboard/")
      .then(async (res) => {
        if (res.status === 401) { clearTokens(); navigate("/connexion"); return; }
        if (res.status === 403) {
          // Message du serveur (ex. MFA obligatoire pour un administrateur),
          // affiché comme texte par React, jamais interprété en HTML.
          const corps = await res.json().catch(() => ({}));
          setErreur(typeof corps.detail === "string" ? corps.detail : "Accès réservé aux administrateurs.");
          return;
        }
        if (!res.ok) throw new Error("Erreur serveur");
        setData((await res.json()) as DashboardData);
      })
      .catch(() => setErreur("Impossible de charger le tableau de bord."));
  }, [navigate]);

  if (erreur) return (
    <Page titre="Tableau de bord" espace="admin">
      <Alerte message={erreur} />
    </Page>
  );

  if (!data) return <Page titre="Tableau de bord" espace="admin"><p>Chargement…</p></Page>;

  return (
    <Page titre="Tableau de bord" espace="admin">
      <div>
        <p style={styles.periode}>Données des dernières {data.periode}</p>

        {/* Alertes */}
        <section style={styles.section}>
          <h2 style={styles.sectionTitre}>Alertes de sécurité</h2>
          <div className="sod-grille" style={styles.cartes}>
            <div style={{
              ...styles.carte,
              borderLeft: `4px solid ${data.alertes.echecs_authentification > 5 ? "#c0392b" : "#27ae60"}`,
            }}>
              <div style={styles.carteValeur}>
                {data.alertes.echecs_authentification}
              </div>
              <div style={styles.carteLabel}>Échecs d'authentification</div>
            </div>
            <div style={{ ...styles.carte, borderLeft: "4px solid #27ae60" }}>
              <div style={styles.carteValeur}>
                {data.alertes.paiements_confirmes}
              </div>
              <div style={styles.carteLabel}>Paiements confirmés</div>
            </div>
            <div style={{
              ...styles.carte,
              borderLeft: `4px solid ${data.alertes.paiements_echecs > 0 ? "#e67e22" : "#27ae60"}`,
            }}>
              <div style={styles.carteValeur}>
                {data.alertes.paiements_echecs}
              </div>
              <div style={styles.carteLabel}>Paiements échoués</div>
            </div>
          </div>
        </section>

        {/* Compteurs actions */}
        {data.compteurs_actions.length > 0 && (
          <section style={styles.section}>
            <h2 style={styles.sectionTitre}>Actions par type</h2>
            <table style={styles.tableau}>
              <thead>
                <tr>
                  <th style={styles.th}>Action</th>
                  <th style={styles.th}>Total</th>
                </tr>
              </thead>
              <tbody>
                {data.compteurs_actions.map((c) => (
                  <tr key={c.action}>
                    <td style={styles.td}>{c.action}</td>
                    <td style={styles.td}>{c.total}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </section>
        )}

        {/* Journal récent */}
        <section style={styles.section}>
          <h2 style={styles.sectionTitre}>Journal d'audit récent</h2>
          {data.journal_recent.length === 0 ? (
            <p style={{ color: "#666" }}>Aucune entrée.</p>
          ) : (
            <table style={styles.tableau}>
              <thead>
                <tr>
                  <th style={styles.th}>Horodatage</th>
                  <th style={styles.th}>Acteur</th>
                  <th style={styles.th}>Action</th>
                  <th style={styles.th}>Résultat</th>
                  <th style={styles.th}>IP</th>
                </tr>
              </thead>
              <tbody>
                {data.journal_recent.map((e) => (
                  <tr key={e.id}>
                    <td style={styles.td}>
                      {new Date(e.created_at).toLocaleString("fr-FR")}
                    </td>
                    <td style={styles.td}>{e.actor_email}</td>
                    <td style={styles.td}>{e.action}</td>
                    <td style={{
                      ...styles.td,
                      color: e.result === "succes" ? "#27ae60" : "#c0392b",
                      fontWeight: 600,
                    }}>
                      {e.result}
                    </td>
                    <td style={styles.td}>{e.ip_address ?? "—"}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          )}
        </section>
      </div>
    </Page>
  );
}

const styles: Record<string, React.CSSProperties> = {
  periode: { color: "#94a3b8", marginBottom: "2rem" },
  section: { marginBottom: "2rem" },
  sectionTitre: { fontSize: "1.1rem", color: "#e2e8f0", marginBottom: "1rem" },
  cartes: { display: "flex", gap: "1rem", flexWrap: "wrap" },
  carte: {
    background: "rgba(255, 255, 255, 0.96)",
    color: "#1e293b",
    border: "1px solid rgba(34, 211, 238, 0.35)",
    borderRadius: 8,
    padding: "1rem 1.5rem",
    minWidth: 160,
    boxShadow: "0 1px 4px rgba(0,0,0,0.1)",
  },
  carteValeur: { fontSize: "2rem", fontWeight: 700, color: "#2c3e50" },
  carteLabel: { fontSize: "0.85rem", color: "#666", marginTop: 4 },
  tableau: {
    width: "100%",
    borderCollapse: "collapse",
    color: "#1e293b",
    background: "#fff",
    borderRadius: 8,
    overflow: "hidden",
    boxShadow: "0 1px 4px rgba(0,0,0,0.1)",
  },
  th: {
    textAlign: "left",
    padding: "0.75rem 1rem",
    background: "#2c3e50",
    color: "#fff",
    fontSize: "0.85rem",
  },
  td: {
    padding: "0.6rem 1rem",
    borderBottom: "1px solid #eee",
    fontSize: "0.85rem",
  },
};
