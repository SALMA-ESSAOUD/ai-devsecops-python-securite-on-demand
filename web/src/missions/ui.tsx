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
        <nav style={styles.nav} aria-label="Navigation principale">
          <Link to="/" style={styles.marque}>SecOnDemand</Link>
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
        <h1 style={styles.titre}>{titre}</h1>
        {children}
      </div>
    </main>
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
  page: { minHeight: "100vh", background: "#f5f5f5", fontFamily: "sans-serif", padding: "2rem" },
  conteneur: { maxWidth: 1000, margin: "0 auto" },
  nav: {
    display: "flex",
    alignItems: "center",
    gap: "1.5rem",
    marginBottom: "2rem",
    padding: "0.75rem 1.5rem",
    background: "#fff",
    borderRadius: 8,
    boxShadow: "0 1px 4px rgba(0,0,0,0.1)",
    fontSize: "0.95rem",
  },
  marque: { fontWeight: 700, color: "#2c3e50", marginRight: "auto", textDecoration: "none" },
  lienNav: { color: "#666", textDecoration: "none", paddingBottom: 2, borderBottom: "2px solid transparent" },
  lienNavActif: { color: "#2c3e50", fontWeight: 600, borderBottom: "2px solid #2c3e50" },
  titre: { marginTop: 0, fontSize: "1.75rem", color: "#2c3e50" },
  sousTitre: { fontSize: "1.1rem", color: "#2c3e50", margin: "1.5rem 0 1rem" },
  carteTitre: { marginTop: 0, fontSize: "1.15rem", color: "#2c3e50" },
  lien: { color: "#2c3e50", fontWeight: 600 },
  lienRetour: { color: "#2c3e50", textDecoration: "none", fontSize: "0.9rem" },
  carte: { background: "#fff", borderRadius: 8, padding: "1.5rem", boxShadow: "0 1px 4px rgba(0,0,0,0.1)" },
  grille: { display: "grid", gridTemplateColumns: "repeat(auto-fill, minmax(280px, 1fr))", gap: "1rem" },
  prix: { fontSize: "1.5rem", fontWeight: 700, color: "#2c3e50" },
  petit: { fontSize: "0.85rem", color: "#666" },
  badge: { display: "inline-block", padding: "0.2rem 0.6rem", borderRadius: 12, fontSize: "0.8rem", fontWeight: 600, whiteSpace: "nowrap" },
  erreur: { background: "#fde8e8", color: "#c0392b", padding: "0.75rem", borderRadius: 4, marginBottom: "1rem", fontSize: "0.9rem" },
  succes: { background: "#e8f5e9", color: "#27ae60", padding: "0.75rem", borderRadius: 4, marginBottom: "1rem", fontSize: "0.9rem" },
  champ: { marginBottom: "1rem" },
  label: { display: "block", marginBottom: 4, fontWeight: 600, fontSize: "0.9rem" },
  input: { width: "100%", padding: "0.5rem", border: "1px solid #ccc", borderRadius: 4, fontSize: "1rem", boxSizing: "border-box" },
  bouton: { padding: "0.75rem 1.5rem", background: "#2c3e50", color: "#fff", border: "none", borderRadius: 4, fontSize: "1rem", cursor: "pointer" },
  boutonSecondaire: { padding: "0.75rem 1.5rem", background: "#fff", color: "#2c3e50", border: "1px solid #2c3e50", borderRadius: 4, fontSize: "1rem", cursor: "pointer" },
  // Les tableaux défilent horizontalement sur petit écran au lieu de déborder.
  defilement: { overflowX: "auto", borderRadius: 8, boxShadow: "0 1px 4px rgba(0,0,0,0.1)" },
  tableau: { width: "100%", borderCollapse: "collapse", background: "#fff", borderRadius: 8, overflow: "hidden", boxShadow: "0 1px 4px rgba(0,0,0,0.1)" },
  th: { textAlign: "left", padding: "0.75rem 1rem", background: "#2c3e50", color: "#fff", fontSize: "0.85rem" },
  td: { padding: "0.6rem 1rem", borderBottom: "1px solid #eee", fontSize: "0.85rem" },
  frise: { listStyle: "none", padding: 0, margin: 0, display: "grid", gap: "0.75rem" },
  etape: { display: "flex", alignItems: "center", gap: "0.75rem" },
  pastille: { width: 14, height: 14, borderRadius: "50%", flexShrink: 0 },
  code: { fontFamily: "monospace", fontSize: "0.8rem", wordBreak: "break-all", background: "#f0f0f0", padding: "0.25rem 0.4rem", borderRadius: 4 },
};
