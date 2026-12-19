/**
 * Chargement du SDK web Hyperswitch (TP2, partie 3.3).
 *
 * Le SDK est servi par l'installation locale de Hyperswitch (port 9050) et
 * dessine les champs de carte dans une iframe de cette origine : notre code
 * ne voit jamais le numéro de carte (périmètre PCI DSS réduit, SAQ A).
 *
 * Pourquoi pas le paquet npm @juspay-tech/react-hyper-js : il embarque sa
 * propre copie de React 18 (incompatible avec React 19 de l'application) et
 * son chargeur @juspay-tech/hyper-js va chercher HyperLoader.js sur les
 * serveurs cloud de Hyperswitch, et non sur l'installation locale du TP.
 * On charge donc HyperLoader.js nous-mêmes, une seule fois, depuis l'adresse
 * configurée (autorisée par la CSP de la page de paiement).
 */

// Adresses vues par le navigateur (et non par le conteneur backend).
const urlSdk = (import.meta.env.VITE_HYPERSWITCH_SDK_URL as string | undefined)
  ?? "http://localhost:9050";
const urlApi = (import.meta.env.VITE_HYPERSWITCH_API_URL as string | undefined)
  ?? "http://localhost:8080";
const clePublique = import.meta.env.VITE_HYPERSWITCH_PUBLISHABLE_KEY as
  | string
  | undefined;

/** Clé publique (pk_…) présente : la seule clé qui peut figurer dans le front. */
export const hyperswitchConfigure = Boolean(
  clePublique && clePublique.startsWith("pk_"),
);

// ── Types minimaux de l'API du SDK utilisée ici ─────────────────────────────

export interface HyperErreur {
  type?: string;
  message?: string;
}

export interface HyperResultat {
  error?: HyperErreur;
  status?: string;
}

export interface HyperWidget {
  mount(selecteur: string): void;
  unmount?: () => void;
  destroy?: () => void;
}

export interface HyperWidgets {
  create(type: "payment", options?: Record<string, unknown>): HyperWidget;
}

export interface HyperInstance {
  widgets(options: {
    clientSecret: string;
    appearance?: Record<string, unknown>;
    locale?: string;
  }): HyperWidgets;
  confirmPayment(options: {
    widgets: HyperWidgets;
    elements: HyperWidgets;
    confirmParams: { return_url: string };
    redirect?: "always" | "if_required";
  }): Promise<HyperResultat>;
}

type HyperConstructeur = (
  cle: string,
  options?: { customBackendUrl?: string },
) => HyperInstance;

declare global {
  interface Window {
    Hyper?: HyperConstructeur;
  }
}

let chargement: Promise<HyperInstance> | null = null;

/** Charge HyperLoader.js (une seule fois) et crée l'instance Hyper. */
export function chargerHyper(): Promise<HyperInstance> {
  if (!hyperswitchConfigure) {
    return Promise.reject(new Error("Paiement non configuré."));
  }
  if (chargement) return chargement;

  chargement = new Promise<HyperInstance>((resolve, reject) => {
    const creer = () => {
      if (!window.Hyper) {
        reject(new Error("Le module de paiement n'a pas pu être chargé."));
        return;
      }
      resolve(window.Hyper(clePublique as string, { customBackendUrl: urlApi }));
    };
    if (window.Hyper) {
      creer();
      return;
    }
    const script = document.createElement("script");
    script.src = `${urlSdk.replace(/\/$/, "")}/HyperLoader.js`;
    script.async = true;
    script.onload = creer;
    script.onerror = () => {
      chargement = null; // nouvel essai possible au prochain affichage
      reject(new Error("Le module de paiement est injoignable."));
    };
    document.head.appendChild(script);
  });
  return chargement;
}
