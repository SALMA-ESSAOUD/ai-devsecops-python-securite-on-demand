/**
 * Composants et outils d'affichage partagés du module P3.
 * Tout texte venant de l'API est rendu par React (échappé) : aucun
 * dangerouslySetInnerHTML dans ce module.
 */

import { useEffect, useState, type CSSProperties, type ReactNode } from "react";
import { Link, NavLink, useNavigate } from "react-router-dom";
import { apiMoi, clearTokens, getAccessToken } from "../api";
import type { Etat, TypePerimetre } from "./api";

// ── Formatage ────────────────────────────────────────────────────────────────

export function formatPrix(centimes: number, devise: string): string {
  return new Intl.NumberFormat("fr-FR", {
    style: "currency",
    currency: devise.toUpperCase(),
  }).format(centimes / 100);
}

export function formatDate(iso: string | null): string {
  return iso ? new Date(iso).toLocaleString("fr-FR") : "—";
}

export function formatTaille(octets: number): string {
  if (octets < 1024) return `${octets} o`;
  if (octets < 1024 * 1024) return `${(octets / 1024).toFixed(1)} Kio`;
  return `${(octets / 1024 / 1024).toFixed(1)} Mio`;
}

// ── Validation du périmètre (confort de saisie ; le serveur fait foi) ────────

// Validation libellé par libellé plutôt qu'une seule expression avec des
// quantificateurs imbriqués : aucun retour arrière exponentiel possible
// (ReDoS, signalé par eslint-plugin-security).
const LIBELLE_RE = /^[a-z0-9-]{1,63}$/;
const TLD_RE = /^[a-z]{2,63}$/;
const OCTET_RE = /^(?:25[0-5]|2[0-4]\d|1\d\d|[1-9]?\d)$/;

function domaineValide(v: string): boolean {
  if (v.length < 4 || v.length > 253) return false;
  const libelles = v.split(".");
  const tld = libelles.pop() ?? "";
  return (
    libelles.length > 0 &&
    TLD_RE.test(tld) &&
    libelles.every((l) => LIBELLE_RE.test(l) && !l.startsWith("-") && !l.endsWith("-"))
  );
}

function ipv4Valide(v: string): boolean {
  const octets = v.split(".");
  return octets.length === 4 && octets.every((o) => OCTET_RE.test(o));
}

export function erreurPerimetre(type: TypePerimetre, valeur: string): string | null {
  const v = valeur.trim().toLowerCase();
  if (!v) return "Le périmètre est obligatoire.";
  // eslint-disable-next-line no-control-regex
  if (/[\u0000-\u001f\u007f]/.test(valeur)) return "Caractère non autorisé.";
  if (type === "domaine") {
    if (!domaineValide(v.replace(/\.$/, ""))) return "Nom de domaine invalide.";
    if (v === "localhost" || /\.(localhost|local|internal)\.?$/.test(v)) {
      return "Ce domaine n'est pas un périmètre autorisé.";
    }
  } else if (!ipv4Valide(v) && !(v.includes(":") && /^[0-9a-f:.]+$/.test(v))) {
    return "Adresse IP invalide.";
  }
  return null;
}

// ── États de mission ─────────────────────────────────────────────────────────

export const ETATS: { valeur: Etat; libelle: string; couleur: string }[] = [
  { valeur: "en_attente_paiement", libelle: "En attente de paiement", couleur: "#e67e22" },
  { valeur: "payee", libelle: "Payée", couleur: "#2980b9" },
  { valeur: "en_cours", libelle: "En cours", couleur: "#8e44ad" },
  { valeur: "livree", libelle: "Livrée", couleur: "#27ae60" },
  { valeur: "cloturee", libelle: "Clôturée", couleur: "#7f8c8d" },
];

export function EtatBadge({ etat }: { etat: Etat }) {
  const info = ETATS.find((e) => e.valeur === etat);
  return (
    <span
      style={{
        ...styles.badge,
        background: `${info?.couleur ?? "#999"}22`,
        color: info?.couleur ?? "#555",
      }}
    >
      {info?.libelle ?? etat}
    </span>
  );
}

export function Frise({
  dates,
  etat,
}: {
  etat: Etat;
  dates: Record<Etat, string | null>;
}) {
  const position = ETATS.findIndex((e) => e.valeur === etat);
  return (
    <ol style={styles.frise} aria-label="Avancement de la mission">
      {ETATS.map((e, i) => {
        const atteint = i <= position;
        return (
          <li key={e.valeur} style={styles.etape} aria-current={i === position ? "step" : undefined}>
            <span
              style={{
                ...styles.pastille,
                background: atteint ? e.couleur : "#ddd",
              }}
              aria-hidden="true"
            />
            <div>
              <div style={{ fontWeight: atteint ? 600 : 400, color: atteint ? "#2c3e50" : "#999" }}>
                {e.libelle}
              </div>
              <div style={styles.petit}>{formatDate(dates[e.valeur])}</div>
            </div>
          </li>
        );
      })}
    </ol>
  );
}

// ── Mise en page ─────────────────────────────────────────────────────────────

export type Role = "client" | "admin";


// Liens de navigation selon l'espace (confort ; l'API contrôle l'accès).
// Le même menu sur toutes les pages de l'application, quel que soit le module.
const LIENS: Record<Role | "visiteur", { to: string; libelle: string }[]> = {
  client: [
    { to: "/catalogue", libelle: "Catalogue" },
    { to: "/missions", libelle: "Mes missions" },
    { to: "/recus", libelle: "Mes reçus" },
    { to: "/profil", libelle: "Profil" },
  ],
  admin: [
    { to: "/admin/missions", libelle: "Missions" },
    { to: "/dashboard", libelle: "Tableau de bord" },
    { to: "/profil", libelle: "Profil" },
  ],
  visiteur: [
    { to: "/catalogue", libelle: "Catalogue" },
    { to: "/connexion", libelle: "Connexion" },
    { to: "/inscription", libelle: "Créer un compte" },
  ],
};

// Rôle de l'utilisateur connecté pour choisir le menu. Mis en cache par jeton
// d'accès : un changement de compte (nouveau jeton) relance la lecture.
let roleEnCache: { jeton: string; role: Role } | null = null;

export function useRoleConnecte(): Role | null {
  const jeton = getAccessToken();
  const [role, setRole] = useState<Role | null>(
    roleEnCache && roleEnCache.jeton === jeton ? roleEnCache.role : null
  );
  useEffect(() => {
    if (!jeton || (roleEnCache && roleEnCache.jeton === jeton)) return;
    let actif = true;
    apiMoi()
      .then((res) => (res.ok ? (res.json() as Promise<{ role: Role }>) : null))
      .then((moi) => {
        if (!moi || !actif) return;
        roleEnCache = { jeton, role: moi.role };
        setRole(moi.role);
      })
      .catch(() => undefined);
    return () => {
      actif = false;
    };
  }, [jeton]);
  return jeton ? role : null;
}

export function Page({
  titre,
  espace,
  children,
}: {
  titre: string;
  espace?: Role;
  children: ReactNode;
}) {
  useEffect(() => {
    document.title = `${titre} — SecOnDemand`;
  }, [titre]);
  const roleConnecte = useRoleConnecte();
  // Sans jeton : menu visiteur. Avec jeton : menu du rôle réel (ou de l'espace
  // demandé par la page tant que le rôle n'est pas encore connu).
  const cle = getAccessToken() ? (roleConnecte ?? espace ?? "client") : "visiteur";
  const liens = LIENS[cle];
  return (
    <main style={styles.page}>
      <div style={styles.conteneur}>
        <nav className="sod-nav" style={styles.nav} aria-label="Navigation principale">
          <Link to="/" style={styles.marque}>
            <Bouclier />
            <span>
              Sec<span style={{ color: "#22d3ee" }}>On</span>Demand
            </span>
          </Link>
          {liens.map((l) => (
            <NavLink
              key={l.to}
              to={l.to}
              end={l.to === "/missions"}
              style={({ isActive }) => (isActive ? { ...styles.lienNav, ...styles.lienNavActif } : styles.lienNav)}
            >
              {l.libelle}
            </NavLink>
          ))}
        </nav>
        <h1 className="sod-titre" style={styles.titre}>{titre}</h1>
        <div className="sod-contenu">{children}</div>
      </div>
    </main>
  );
}

// Logo : bouclier avec coche, animé par theme.css (classe sod-bouclier).
export function Bouclier({ taille = 26 }: { taille?: number }) {
  return (
    <svg className="sod-bouclier" width={taille} height={taille} viewBox="0 0 24 24" aria-hidden="true">
      <defs>
        <linearGradient id="sod-degrade-bouclier" x1="0" y1="0" x2="1" y2="1">
          <stop offset="0" stopColor="#22d3ee" />
          <stop offset="1" stopColor="#34d399" />
        </linearGradient>
      </defs>
      <path
        d="M12 2 4 5v6c0 5 3.4 9.4 8 11 4.6-1.6 8-6 8-11V5l-8-3Z"
        fill="rgba(34,211,238,0.12)"
        stroke="url(#sod-degrade-bouclier)"
        strokeWidth="1.8"
        strokeLinejoin="round"
      />
      <path d="m8.5 12 2.5 2.5 4.5-5" fill="none" stroke="#34d399" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round" />
    </svg>
  );
}

export function Alerte({ message, type = "erreur" }: { message: string; type?: "erreur" | "succes" }) {
  return (
    <p role={type === "erreur" ? "alert" : "status"} style={type === "erreur" ? styles.erreur : styles.succes}>
      {message}
    </p>
  );
}

// ── Contrôle d'accès côté interface ──────────────────────────────────────────
// Confort uniquement : la vraie autorisation est faite par l'API (401/403).

export function useRole(requis?: Role): { role: Role | null; pret: boolean } {
  const navigate = useNavigate();
  const [role, setRole] = useState<Role | null>(null);
  const [pret, setPret] = useState(false);

  useEffect(() => {
    if (!getAccessToken()) {
      navigate("/connexion", { replace: true });
      return;
    }
    let actif = true;
    apiMoi()
      .then(async (res) => {
        if (res.status === 401) {
          clearTokens();
          navigate("/connexion", { replace: true });
          return;
        }
        if (!res.ok) throw new Error();
        const moi = (await res.json()) as { role: Role };
        if (!actif) return;
        setRole(moi.role);
        if (requis && moi.role !== requis) {
          navigate(moi.role === "admin" ? "/admin/missions" : "/missions", { replace: true });
          return;
        }
        setPret(true);
      })
      .catch(() => actif && setPret(true));
    return () => {
      actif = false;
    };
  }, [navigate, requis]);

  return { role, pret };
}

// ── Styles (même charte que les pages existantes) ────────────────────────────

export const styles: Record<string, CSSProperties> = {
  page: { minHeight: "100vh", background: "transparent", padding: "2rem", color: "#e2e8f0" },
  conteneur: { maxWidth: 1000, margin: "0 auto" },
  nav: {
    display: "flex",
    alignItems: "center",
    flexWrap: "wrap",
    gap: "1.5rem",
    marginBottom: "2rem",
    padding: "0.8rem 1.5rem",
    background: "rgba(11, 23, 48, 0.72)",
    backdropFilter: "blur(10px)",
    WebkitBackdropFilter: "blur(10px)",
    border: "1px solid rgba(34, 211, 238, 0.25)",
    borderRadius: 12,
    boxShadow: "0 8px 30px rgba(2, 8, 23, 0.5)",
    fontSize: "0.95rem",
  },
  marque: {
    display: "flex",
    alignItems: "center",
    gap: "0.5rem",
    fontWeight: 800,
    letterSpacing: "0.02em",
    color: "#f8fafc",
    marginRight: "auto",
    textDecoration: "none",
    fontSize: "1.05rem",
  },
  lienNav: { color: "#94a3b8", textDecoration: "none", paddingBottom: 3, borderBottom: "2px solid transparent" },
  lienNavActif: { color: "#f8fafc", fontWeight: 600, borderBottom: "2px solid #22d3ee" },
  titre: {
    marginTop: 0,
    fontSize: "2rem",
    fontWeight: 800,
    backgroundImage: "linear-gradient(90deg, #f8fafc 0%, #22d3ee 35%, #34d399 50%, #22d3ee 65%, #f8fafc 100%)",
    WebkitBackgroundClip: "text",
    backgroundClip: "text",
    color: "transparent",
  },
  sousTitre: { fontSize: "1.1rem", color: "#e2e8f0", margin: "1.5rem 0 1rem" },
  carteTitre: { marginTop: 0, fontSize: "1.15rem", color: "#0f172a" },
  lien: { color: "#0e7490", fontWeight: 600 },
  lienRetour: { color: "#22d3ee", textDecoration: "none", fontSize: "0.9rem" },
  carte: {
    background: "rgba(255, 255, 255, 0.96)",
    color: "#1e293b",
    borderRadius: 12,
    padding: "1.5rem",
    border: "1px solid rgba(34, 211, 238, 0.35)",
    boxShadow: "0 10px 30px rgba(2, 8, 23, 0.45)",
  },
  grille: { display: "grid", gridTemplateColumns: "repeat(auto-fill, minmax(280px, 1fr))", gap: "1.25rem" },
  prix: { fontSize: "1.5rem", fontWeight: 800, color: "#0f172a" },
  petit: { fontSize: "0.85rem", color: "#64748b" },
  badge: { display: "inline-block", padding: "0.2rem 0.6rem", borderRadius: 12, fontSize: "0.8rem", fontWeight: 600, whiteSpace: "nowrap" },
  erreur: { background: "#fde8e8", color: "#b91c1c", padding: "0.75rem", borderRadius: 8, marginBottom: "1rem", fontSize: "0.9rem", borderLeft: "4px solid #f43f5e" },
  succes: { background: "#e8f5e9", color: "#047857", padding: "0.75rem", borderRadius: 8, marginBottom: "1rem", fontSize: "0.9rem", borderLeft: "4px solid #34d399" },
  champ: { marginBottom: "1rem" },
  label: { display: "block", marginBottom: 4, fontWeight: 600, fontSize: "0.9rem" },
  input: { width: "100%", padding: "0.55rem 0.7rem", border: "1px solid #cbd5e1", borderRadius: 8, fontSize: "1rem", boxSizing: "border-box", background: "#fff", color: "#0f172a" },
  bouton: {
    padding: "0.75rem 1.5rem",
    background: "linear-gradient(135deg, #0891b2 0%, #2563eb 100%)",
    color: "#fff",
    border: "none",
    borderRadius: 8,
    fontSize: "1rem",
    fontWeight: 600,
    cursor: "pointer",
  },
  boutonSecondaire: { padding: "0.75rem 1.5rem", background: "#fff", color: "#0e7490", border: "1px solid #0891b2", borderRadius: 8, fontSize: "1rem", cursor: "pointer" },
  // Les tableaux défilent horizontalement sur petit écran au lieu de déborder.
  defilement: { overflowX: "auto", borderRadius: 12, boxShadow: "0 10px 30px rgba(2, 8, 23, 0.45)" },
  tableau: { width: "100%", borderCollapse: "collapse", background: "rgba(255, 255, 255, 0.97)", color: "#1e293b", borderRadius: 12, overflow: "hidden", boxShadow: "0 10px 30px rgba(2, 8, 23, 0.45)" },
  th: { textAlign: "left", padding: "0.75rem 1rem", background: "linear-gradient(90deg, #0b1730, #12264d)", color: "#a5f3fc", fontSize: "0.85rem", letterSpacing: "0.02em" },
  td: { padding: "0.6rem 1rem", borderBottom: "1px solid #e2e8f0", fontSize: "0.85rem" },
  frise: { listStyle: "none", padding: 0, margin: 0, display: "grid", gap: "0.75rem" },
  etape: { display: "flex", alignItems: "center", gap: "0.75rem" },
  pastille: { width: 14, height: 14, borderRadius: "50%", flexShrink: 0 },
  code: { fontFamily: "monospace", fontSize: "0.8rem", wordBreak: "break-all", background: "#f1f5f9", padding: "0.25rem 0.4rem", borderRadius: 4 },
};
