import { cleanup, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, beforeEach, expect, test, vi } from "vitest";
import Reinitialisation from "../pages/Reinitialisation";
import ReinitialisationConfirmer from "../pages/ReinitialisationConfirmer";
import { afficher, appel, simulerApi } from "./outils";

const LIEN = "/reinitialisation/confirmer#token=jeton-test&uid=uid-test";
const adresse = () => screen.getByTestId("adresse").textContent;

beforeEach(() => window.history.replaceState(null, "", "/"));
afterEach(() => {
  cleanup();
  vi.unstubAllGlobals();
});

async function demander() {
  await userEvent.type(screen.getByLabelText("Adresse e-mail"), "a@exemple.test");
  await userEvent.click(screen.getByRole("button", { name: "Envoyer le lien" }));
}

async function enregistrer(mdp: string) {
  await userEvent.type(screen.getByLabelText("Nouveau mot de passe"), mdp);
  await userEvent.click(screen.getByRole("button", { name: /Enregistrer/ }));
}

test("demande : le message ne révèle pas si le compte existe", async () => {
  const api = simulerApi([200, {}]);
  afficher(<Reinitialisation />);
  await demander();
  expect((await screen.findByRole("status")).textContent).toContain("Si un compte correspond");
  expect(appel(api, 0)).toMatchObject({
    url: "/api/auth/reinitialisation/",
    corps: { email: "a@exemple.test" },
  });
});

test("demande : serveur injoignable, message d'erreur et formulaire conservé", async () => {
  simulerApi(null);
  afficher(<Reinitialisation />);
  await demander();
  expect((await screen.findByRole("alert")).textContent).toContain(
    "Impossible de contacter le serveur"
  );
  expect(screen.getByRole("button", { name: "Envoyer le lien" })).toBeTruthy();
});

test("lien sans jeton : refusé, aucun formulaire", () => {
  afficher(<ReinitialisationConfirmer />);
  expect(screen.getByText("Lien invalide ou expiré.")).toBeTruthy();
  expect(screen.queryByLabelText("Nouveau mot de passe")).toBeNull();
});

test("lien valide : jeton retiré de l'adresse, envoyé dans le corps", async () => {
  window.history.replaceState(null, "", LIEN);
  const api = simulerApi([200, {}]);
  afficher(<ReinitialisationConfirmer />);
  expect(window.location.hash).toBe("");

  await enregistrer("une phrase de test");
  await vi.waitFor(() => expect(adresse()).toBe("/connexion?reinit=ok"));
  expect(appel(api, 0)).toMatchObject({
    url: "/api/auth/reinitialisation/confirmer/",
    corps: { token: "jeton-test", uid: "uid-test", password: "une phrase de test" },
  });
});

test("mot de passe refusé : raison du serveur affichée", async () => {
  window.history.replaceState(null, "", LIEN);
  simulerApi([400, { password: ["Ce mot de passe est trop courant."] }]);
  afficher(<ReinitialisationConfirmer />);
  await enregistrer("unbelievable");
  expect((await screen.findByRole("alert")).textContent).toBe("Ce mot de passe est trop courant.");
});
