import { cleanup, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { Route, Routes } from "react-router-dom";
import { afterEach, beforeEach, expect, test, vi } from "vitest";
import { chargerHyper, type HyperInstance, type HyperResultat } from "../payments/hyper";
import PaiementPage from "../payments/PaiementPage";
import { afficher, appel, simulerApi } from "./outils";

// Le SDK Hyperswitch est remplacé : ses champs de carte vivent dans une iframe
// que notre code ne lit jamais.
vi.mock("../payments/hyper", () => ({ hyperswitchConfigure: true, chargerHyper: vi.fn() }));

const ID = "3f2a9c1e-5b7d-4e8a-9c21-7d4e5f6a8b90";
const SECRET = "pay_test_secret_test";
const COMMANDE = {
  id: ID,
  offre: { intitule: "Test d'intrusion web" },
  perimetre_valeur: "exemple.test",
  montant_centimes: 2700000,
  devise: "MAD",
};

const monter = vi.fn();
const widgets = vi.fn(() => ({ create: () => ({ mount: monter }) }));
const confirmer = vi.fn<() => Promise<HyperResultat>>();

beforeEach(() => {
  sessionStorage.setItem("access", "acces-test");
  vi.mocked(chargerHyper).mockResolvedValue({
    widgets,
    confirmPayment: confirmer,
  } as unknown as HyperInstance);
});
afterEach(() => {
  cleanup();
  sessionStorage.clear();
  vi.clearAllMocks();
  vi.unstubAllGlobals();
});

const adresse = () => screen.getByTestId("adresse").textContent;

function ouvrir(id = ID) {
  afficher(
    <Routes>
      <Route path="/paiement/:commandeId" element={<PaiementPage />} />
      <Route path="*" element={null} />
    </Routes>,
    `/paiement/${id}`
  );
}

async function payer() {
  const bouton = await screen.findByRole("button", { name: /^Payer/ });
  await vi.waitFor(() => expect((bouton as HTMLButtonElement).disabled).toBe(false));
  await userEvent.click(bouton);
}

test("le navigateur n'envoie que la commande, jamais le montant (T20)", async () => {
  const api = simulerApi([200, COMMANDE], [201, { client_secret: SECRET, payment_id: "pay_test" }]);
  ouvrir();
  const bouton = await screen.findByRole("button", { name: /^Payer/ });

  expect(bouton.textContent).toMatch(/27\s000,00/);
  expect(appel(api, 1)).toMatchObject({
    url: "/api/payments/create-payment-intent/",
    corps: { commande_id: ID },
  });
  expect(Object.keys(appel(api, 1).corps)).toEqual(["commande_id"]);
});

test("les champs de carte viennent du SDK, pas de notre page (T18)", async () => {
  simulerApi([200, COMMANDE], [201, { client_secret: SECRET, payment_id: "pay_test" }]);
  ouvrir();
  await vi.waitFor(() => expect(monter).toHaveBeenCalledWith("#paiement-hyperswitch"));

  expect(widgets).toHaveBeenCalledWith(expect.objectContaining({ clientSecret: SECRET }));
  expect(document.querySelectorAll("input")).toHaveLength(0);
});

test("le client_secret n'apparaît ni dans la page ni dans le stockage", async () => {
  simulerApi([200, COMMANDE], [201, { client_secret: SECRET, payment_id: "pay_test" }]);
  ouvrir();
  await vi.waitFor(() => expect(monter).toHaveBeenCalled());

  expect(document.body.innerHTML).not.toContain(SECRET);
  expect(JSON.stringify({ ...sessionStorage, ...localStorage })).not.toContain(SECRET);
});

test("paiement accepté : retour vers la mission", async () => {
  simulerApi([200, COMMANDE], [201, { client_secret: SECRET, payment_id: "pay_test" }]);
  confirmer.mockResolvedValue({ status: "succeeded" });
  ouvrir();
  await payer();
  await vi.waitFor(() => expect(adresse()).toBe(`/missions/${ID}`));
});

test("carte refusée : message affiché, on reste sur la page", async () => {
  simulerApi([200, COMMANDE], [201, { client_secret: SECRET, payment_id: "pay_test" }]);
  confirmer.mockResolvedValue({ error: { message: "Carte refusée." } });
  ouvrir();
  await payer();
  expect((await screen.findByRole("alert")).textContent).toContain("Carte refusée.");
  expect(adresse()).toBe(`/paiement/${ID}`);
});

test("anti-fraude (429) : message du serveur, aucun formulaire (T23)", async () => {
  simulerApi([200, COMMANDE], [429, { detail: "Trop de tentatives de paiement." }]);
  ouvrir();
  expect((await screen.findByRole("alert")).textContent).toContain("Trop de tentatives");
  expect(screen.queryByRole("button", { name: /^Payer/ })).toBeNull();
});

test("identifiant invalide : aucun appel à l'API", () => {
  const api = simulerApi();
  ouvrir("pas-un-uuid");
  expect(screen.getByRole("alert").textContent).toContain("Identifiant de commande invalide.");
  expect(api).not.toHaveBeenCalled();
});
