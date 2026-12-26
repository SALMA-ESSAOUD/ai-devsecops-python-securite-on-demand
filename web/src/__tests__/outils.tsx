import { render } from "@testing-library/react";
import { MemoryRouter, useLocation } from "react-router-dom";
import { vi } from "vitest";

/** Affiche l'adresse courante, pour vérifier les redirections. */
function Adresse() {
  const { pathname, search } = useLocation();
  return <div data-testid="adresse">{pathname + search}</div>;
}

export function afficher(page: React.ReactNode, adresse = "/") {
  return render(
    <MemoryRouter initialEntries={[adresse]}>
      {page}
      <Adresse />
    </MemoryRouter>
  );
}

/** Remplace fetch par une suite de réponses ; `null` = serveur injoignable. */
export function simulerApi(...reponses: ([number, unknown] | null)[]) {
  const faux = vi.fn<typeof fetch>();
  for (const r of reponses) {
    if (r) {
      faux.mockResolvedValueOnce(new Response(JSON.stringify(r[1]), { status: r[0] }));
    } else {
      faux.mockRejectedValueOnce(new TypeError("Failed to fetch"));
    }
  }
  // La barre de navigation demande le profil d'elle-même : réponse à part,
  // pour ne pas décaler celles de la page testée.
  vi.stubGlobal("fetch", (url: string, options?: RequestInit) =>
    url === "/api/auth/moi/" ? Promise.resolve(new Response("{}")) : faux(url, options)
  );
  return faux;
}

/** Adresse, corps JSON et en-têtes du n-ième appel à l'API. */
export function appel(faux: ReturnType<typeof simulerApi>, n: number) {
  const [url, options] = faux.mock.calls[n];
  return {
    url,
    corps: options?.body ? JSON.parse(options.body as string) : undefined,
    entetes: new Headers(options?.headers),
  };
}
