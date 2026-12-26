import { cleanup, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, beforeEach, expect, test, vi } from "vitest";
import ChangementEmail from "../pages/ChangementEmail";
import ConfirmationEmail from "../pages/ConfirmationEmail";
import { afficher, appel, simulerApi } from "./outils";

beforeEach(() => window.history.replaceState(null, "", "/"));
afterEach(() => {
  cleanup();
  vi.unstubAllGlobals();
});

async function demander() {
  await userEvent.type(screen.getByLabelText("Nouvelle adresse e-mail"), "b@exemple.test");
  await userEvent.type(screen.getByLabelText("Votre mot de passe"), "une phrase de test");
  await userEvent.click(screen.getByRole("button", { name: /Changer/ }));
}

test("demande : mot de passe et adresse envoyés, message affiché", async () => {
  const api = simulerApi([200, { detail: "Lien envoyé." }]);
  afficher(<ChangementEmail />);
  await demander();
  expect((await screen.findByRole("status")).textContent).toBe("Lien envoyé.");
  expect(appel(api, 0)).toMatchObject({
    url: "/api/auth/email/",
    corps: { password: "une phrase de test", email: "b@exemple.test" },
  });
});

test("demande : mot de passe incorrect, erreur affichée", async () => {
  simulerApi([400, { detail: "Mot de passe incorrect." }]);
  afficher(<ChangementEmail />);
  await demander();
  expect((await screen.findByRole("alert")).textContent).toContain("Mot de passe incorrect.");
});

test("confirmation : jeton retiré de l'adresse, rien n'est envoyé avant le clic", async () => {
  window.history.replaceState(null, "", "/profil/email/confirmer#jeton=jeton-test");
  const api = simulerApi([200, {}]);
  afficher(<ConfirmationEmail />);
  expect(window.location.hash).toBe("");
  expect(api).not.toHaveBeenCalled();

  await userEvent.click(screen.getByRole("button", { name: /Confirmer/ }));
  expect((await screen.findByRole("status")).textContent).toContain("Adresse modifiée");
  expect(appel(api, 0)).toMatchObject({
    url: "/api/auth/email/confirmer/",
    corps: { jeton: "jeton-test" },
  });
});

test("confirmation : lien sans jeton refusé, aucun bouton", () => {
  afficher(<ConfirmationEmail />);
  expect(screen.getByRole("alert").textContent).toContain("Lien invalide ou expiré.");
  expect(screen.queryByRole("button", { name: /Confirmer/ })).toBeNull();
});
