import { cleanup, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, beforeEach, expect, test, vi } from "vitest";
import Connexion from "../pages/Connexion";
import { afficher, appel, simulerApi } from "./outils";

const JETONS = { access: "acces-test", refresh: "refresh-test" };
const DEFI = { mfa_requis: true, mfa_jeton: "ticket-test" };

beforeEach(() => sessionStorage.clear());
afterEach(() => {
  cleanup();
  vi.unstubAllGlobals();
});

async function seConnecter() {
  await userEvent.type(screen.getByLabelText("Adresse e-mail"), "a@exemple.test");
  await userEvent.type(screen.getByLabelText("Mot de passe"), "mdp de test");
  await userEvent.click(screen.getByRole("button", { name: "Se connecter" }));
}

async function saisirCode(code: string) {
  await userEvent.type(await screen.findByLabelText("Code TOTP"), code);
  await userEvent.click(screen.getByRole("button", { name: "Valider" }));
}

const adresse = () => screen.getByTestId("adresse").textContent;

test("connexion réussie : jetons en sessionStorage, puis profil", async () => {
  const api = simulerApi([200, JETONS]);
  afficher(<Connexion />, "/connexion");
  await seConnecter();

  await vi.waitFor(() => expect(adresse()).toBe("/profil"));
  expect(appel(api, 0)).toMatchObject({
    url: "/api/auth/connexion/",
    corps: { email: "a@exemple.test", password: "mdp de test" },
  });
  expect(sessionStorage.getItem("access")).toBe("acces-test");
  expect(sessionStorage.getItem("refresh")).toBe("refresh-test");
  expect(localStorage.length).toBe(0);
});

test("administrateur sans MFA : envoyé vers sa configuration", async () => {
  simulerApi([200, { ...JETONS, mfa_configuration_requise: true }]);
  afficher(<Connexion />, "/connexion");
  await seConnecter();
  await vi.waitFor(() => expect(adresse()).toBe("/mfa"));
});

test.each([
  [400, "Identifiants incorrects."],
  [429, "Trop de tentatives."],
])("erreur %i : message, aucun jeton enregistré", async (statut, message) => {
  simulerApi([statut, {}]);
  afficher(<Connexion />, "/connexion");
  await seConnecter();
  expect((await screen.findByRole("alert")).textContent).toContain(message);
  expect(sessionStorage.length).toBe(0);
});

test("MFA : attente courte entre deux codes annoncée en secondes", async () => {
  const api = simulerApi([200, DEFI]);
  api.mockResolvedValueOnce(
    new Response("{}", { status: 429, headers: { "Retry-After": "8" } })
  );
  afficher(<Connexion />, "/connexion");
  await seConnecter();
  await userEvent.type(await screen.findByLabelText("Code TOTP"), "123456{Enter}");
  expect((await screen.findByRole("alert")).textContent).toContain("Réessayez dans 8 s.");
  expect(sessionStorage.length).toBe(0);
});

test("serveur injoignable : message d'erreur", async () => {
  simulerApi(null);
  afficher(<Connexion />, "/connexion");
  await seConnecter();
  expect((await screen.findByRole("alert")).textContent).toContain(
    "Impossible de contacter le serveur"
  );
});

test("MFA : aucun jeton avant le code, et le ticket n'est jamais stocké", async () => {
  const api = simulerApi([200, DEFI], [200, JETONS]);
  afficher(<Connexion />, "/connexion");
  await seConnecter();

  await screen.findByLabelText("Code TOTP");
  expect(sessionStorage.length).toBe(0);
  expect(localStorage.length).toBe(0);

  await saisirCode("123456");
  await vi.waitFor(() => expect(adresse()).toBe("/profil"));
  expect(appel(api, 1)).toMatchObject({
    url: "/api/auth/mfa/connexion/",
    corps: { mfa_jeton: "ticket-test", code: "123456" },
  });
  expect(sessionStorage.getItem("access")).toBe("acces-test");
});

test("MFA : le bouton attend 6 chiffres et ignore les lettres", async () => {
  simulerApi([200, DEFI]);
  afficher(<Connexion />, "/connexion");
  await seConnecter();
  const champ = await screen.findByLabelText<HTMLInputElement>("Code TOTP");
  const bouton = screen.getByRole<HTMLButtonElement>("button", { name: "Valider" });
  await userEvent.type(champ, "12ab345");
  expect(champ.value).toBe("12345");
  expect(bouton.disabled).toBe(true);
  await userEvent.type(champ, "6");
  expect(bouton.disabled).toBe(false);
});

test("MFA : code faux, on reste à l'étape du code", async () => {
  simulerApi([200, DEFI], [400, {}]);
  afficher(<Connexion />, "/connexion");
  await seConnecter();
  await saisirCode("000000");
  expect((await screen.findByRole("alert")).textContent).toBe("Code incorrect.");
  expect(screen.getByLabelText("Code TOTP")).toBeTruthy();
  expect(sessionStorage.length).toBe(0);
});

test("MFA : ticket expiré, retour au mot de passe", async () => {
  simulerApi([200, DEFI], [401, {}]);
  afficher(<Connexion />, "/connexion");
  await seConnecter();
  await saisirCode("123456");
  expect((await screen.findByRole("alert")).textContent).toContain("expirée");
  expect(screen.getByLabelText<HTMLInputElement>("Mot de passe").value).toBe("");
});

test("message de confirmation après une réinitialisation", () => {
  afficher(<Connexion />, "/connexion?reinit=ok");
  expect(screen.getByRole("status").textContent).toContain("Mot de passe modifié");
});
