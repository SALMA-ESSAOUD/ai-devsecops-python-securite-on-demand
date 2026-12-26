import { cleanup, screen } from "@testing-library/react";
import { Route, Routes } from "react-router-dom";
import { afterEach, beforeEach, expect, test, vi } from "vitest";
import DetailRecu from "../payments/DetailRecu";
import MesRecus from "../payments/MesRecus";
import { afficher, appel, simulerApi } from "./outils";

const recu = (n: number) => ({
  id: `3f2a9c1e-5b7d-4e8a-9c21-7d4e5f6a8b9${n}`,
  numero: `REC-2026-000${n}`,
  commande_id: "0b1c2d3e-4f50-4a6b-8c7d-9e0f1a2b3c4d",
  montant_centimes: 2700000,
  devise: "MAD",
  reference_paiement: "pay_test",
  emis_le: "2026-12-26T10:00:00Z",
  montant_formate: "27 000,00 MAD",
});

beforeEach(() => sessionStorage.setItem("access", "acces-test"));
afterEach(() => {
  cleanup();
  sessionStorage.clear();
  vi.unstubAllGlobals();
});

function ouvrirDetail() {
  afficher(
    <Routes>
      <Route path="/recus/:id" element={<DetailRecu />} />
    </Routes>,
    `/recus/${recu(1).id}`
  );
}

test("liste : toutes les pages de l'API sont chargées", async () => {
  const api = simulerApi(
    [200, { results: [recu(1)], next: "https://exemple.test/api/payments/recus/?page=2" }],
    [200, { results: [recu(2)], next: null }]
  );
  afficher(<MesRecus />);
  expect(await screen.findByText("REC-2026-0001")).toBeTruthy();
  expect(screen.getByText("REC-2026-0002")).toBeTruthy();
  expect(api).toHaveBeenCalledTimes(2);
});

test("liste : le jeton part dans l'en-tête, pas dans l'adresse", async () => {
  const api = simulerApi([200, { results: [], next: null }]);
  afficher(<MesRecus />);
  expect(await screen.findByText("Aucun reçu pour le moment.")).toBeTruthy();
  expect(appel(api, 0).entetes.get("Authorization")).toBe("Bearer acces-test");
  expect(appel(api, 0).url).not.toContain("acces-test");
});

test("liste : message si le serveur répond une erreur", async () => {
  simulerApi([500, {}]);
  afficher(<MesRecus />);
  expect((await screen.findByRole("alert")).textContent).toContain("Impossible de charger les reçus.");
});

test("détail : numéro, montant et référence du paiement", async () => {
  simulerApi([200, recu(1)]);
  ouvrirDetail();
  expect(await screen.findByText("Reçu n° REC-2026-0001")).toBeTruthy();
  expect(screen.getByText("27 000,00 MAD")).toBeTruthy();
  expect(screen.getByText("pay_test")).toBeTruthy();
});

test("détail : reçu d'un autre client (404), message neutre (T31)", async () => {
  simulerApi([404, { detail: "Non trouvé." }]);
  ouvrirDetail();
  expect((await screen.findByRole("alert")).textContent).toBe("Reçu introuvable.");
});
