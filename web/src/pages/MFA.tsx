import { useState } from "react";
import { apiFetch } from "../api";
import { Page } from "../missions/ui";

type Etape = "accueil" | "scan" | "code" | "actif";

export default function MFA() {
  const [etape, setEtape] = useState<Etape>("accueil");
  const [qrCode, setQrCode] = useState<string | null>(null);
  const [code, setCode] = useState("");
  const [erreur, setErreur] = useState<string | null>(null);
  const [chargement, setChargement] = useState(false);

  async function demanderActivation() {
    setErreur(null);
    setChargement(true);
    try {
      const res = await apiFetch("/auth/mfa/activer/", { method: "POST" });
      const data = (await res.json()) as { qr_code?: string; detail?: string };
      if (res.ok && data.qr_code) {
        setQrCode(data.qr_code);
        setEtape("scan");
      } else {
        setErreur(data.detail ?? "Erreur lors de l'activation.");
      }
    } catch {
      setErreur("Impossible de contacter le serveur.");
    } finally {
      setChargement(false);
    }
  }

  async function confirmerCode() {
    setErreur(null);
    setChargement(true);
    try {
      const res = await apiFetch("/auth/mfa/confirmer/", {
        method: "POST",
        body: JSON.stringify({ code }),
      });
      const data = (await res.json()) as { detail?: string };
      if (res.ok) {
        setEtape("actif");
      } else {
        setErreur(data.detail ?? "Code incorrect.");
      }
    } catch {
      setErreur("Impossible de contacter le serveur.");
    } finally {
      setChargement(false);
    }
  }

  return (
    <Page titre="Authentification à deux facteurs">
      <div style={styles.carte}>

        {erreur && <p role="alert" style={styles.erreur}>{erreur}</p>}

        {etape === "accueil" && (
          <div>
            <p style={styles.texte}>
              Protégez votre compte avec une application TOTP (Google
              Authenticator, Authy, etc.).
            </p>
            <button
              onClick={demanderActivation}
              disabled={chargement}
              style={styles.bouton}
            >
              {chargement ? "Génération…" : "Activer le MFA"}
            </button>
          </div>
        )}

        {etape === "scan" && qrCode && (
          <div>
            <p style={styles.texte}>
              Scannez ce QR code avec votre application TOTP.
            </p>
            <div style={{ textAlign: "center", margin: "1rem 0" }}>
              <img src={qrCode} alt="QR code TOTP" style={{ width: 200 }} />
            </div>
            <button
              onClick={() => setEtape("code")}
              style={styles.bouton}
            >
              J'ai scanné le QR code
            </button>
          </div>
        )}

        {etape === "code" && (
          <div>
            <p style={styles.texte}>
              Saisissez le code à 6 chiffres affiché dans votre application.
            </p>
            <div style={styles.champ}>
              <label htmlFor="code" style={styles.label}>
                Code TOTP
              </label>
              <input
                id="code"
                type="text"
                inputMode="numeric"
                maxLength={6}
                value={code}
                onChange={(e) => setCode(e.target.value.replace(/\D/g, ""))}
                style={styles.input}
                placeholder="123456"
              />
            </div>
            <button
              onClick={confirmerCode}
              disabled={chargement || code.length !== 6}
              style={styles.bouton}
            >
              {chargement ? "Vérification…" : "Confirmer"}
            </button>
          </div>
        )}

        {etape === "actif" && (
          <p style={styles.succes}>
            ✅ MFA activé avec succès. Votre compte est maintenant protégé.
          </p>
        )}
      </div>
    </Page>
  );
}

const styles: Record<string, React.CSSProperties> = {
  carte: {
    background: "rgba(255, 255, 255, 0.96)",
    color: "#1e293b",
    border: "1px solid rgba(34, 211, 238, 0.35)",
    borderRadius: 8,
    padding: "2rem",
    width: "100%",
    maxWidth: 420,
    boxShadow: "0 2px 8px rgba(0,0,0,0.1)",
  },
  texte: { color: "#444", marginBottom: "1rem" },
  erreur: {
    background: "#fde8e8",
    color: "#c0392b",
    padding: "0.75rem",
    borderRadius: 4,
    marginBottom: "1rem",
    fontSize: "0.9rem",
  },
  succes: {
    background: "#e8f5e9",
    color: "#27ae60",
    padding: "0.75rem",
    borderRadius: 4,
    fontSize: "0.9rem",
  },
  champ: { marginBottom: "1rem" },
  label: { display: "block", marginBottom: 4, fontWeight: 600, fontSize: "0.9rem" },
  input: {
    width: "100%",
    padding: "0.5rem",
    border: "1px solid #ccc",
    borderRadius: 4,
    fontSize: "1.5rem",
    letterSpacing: "0.5rem",
    textAlign: "center",
    boxSizing: "border-box",
  },
  bouton: {
    width: "100%",
    padding: "0.75rem",
    background: "linear-gradient(135deg, #0891b2 0%, #2563eb 100%)",
    color: "#fff",
    border: "none",
    borderRadius: 4,
    fontSize: "1rem",
    cursor: "pointer",
  },
};
