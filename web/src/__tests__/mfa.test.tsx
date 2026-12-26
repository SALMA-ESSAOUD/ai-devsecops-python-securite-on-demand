import { cleanup, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, beforeEach, expect, test, vi } from "vitest";
import MFA from "../pages/MFA";
import { afficher, appel, simulerApi } from "./outils";

const QR = "data:image/svg+xml;base64,PHN2Zy8+";

beforeEach(() => {
  sessionStorage.clear();
  sessionStorage.setItem("access", "acces-test");
});
afterEach(() => {
  cleanup();
  vi.unstubAllGlobals();
});

const cliquer = async (nom: string) =>
  userEvent.click(await screen.findByRole("button", { name: nom }));

test("activation complète : QR code, code, confirmation", async () => {
  const api = simulerApi([200, { qr_code: QR }], [200, {}]);
  afficher(<MFA />);
  await cliquer("Activer le MFA");

  const image = await screen.findByAltText<HTMLImageElement>("QR code TOTP");
  expect(image.src).toBe(QR);
  await cliquer("J'ai scanné le QR code");
  await userEvent.type(screen.getByLabelText("Code TOTP"), "123456");
  await cliquer("Confirmer");

  expect(await screen.findByText(/MFA activé avec succès/)).toBeTruthy();
  // Le QR code contient le secret : il ne reste pas affiché.
  expect(screen.queryByAltText("QR code TOTP")).toBeNull();
  expect(appel(api, 0).url).toBe("/api/auth/mfa/activer/");
  expect(appel(api, 1)).toMatchObject({
    url: "/api/auth/mfa/confirmer/",
    corps: { code: "123456" },
  });
  for (const n of [0, 1]) {
    expect(appel(api, n).entetes.get("Authorization")).toBe("Bearer acces-test");
  }
});

test("code faux : message du serveur, MFA non activé", async () => {
  simulerApi([200, { qr_code: QR }], [400, { detail: "Code invalide." }]);
  afficher(<MFA />);
  await cliquer("Activer le MFA");
  await cliquer("J'ai scanné le QR code");
  const confirmer = screen.getByRole<HTMLButtonElement>("button", { name: "Confirmer" });
  await userEvent.type(screen.getByLabelText("Code TOTP"), "00000");
  expect(confirmer.disabled).toBe(true);
  await userEvent.type(screen.getByLabelText("Code TOTP"), "0");
  await userEvent.click(confirmer);

  expect((await screen.findByRole("alert")).textContent).toBe("Code invalide.");
  expect(screen.queryByText(/MFA activé avec succès/)).toBeNull();
});

test("activation refusée : pas de QR code", async () => {
  simulerApi([400, { detail: "Le MFA est déjà activé." }]);
  afficher(<MFA />);
  await cliquer("Activer le MFA");
  expect((await screen.findByRole("alert")).textContent).toBe("Le MFA est déjà activé.");
  expect(screen.queryByAltText("QR code TOTP")).toBeNull();
});

test("serveur injoignable : message d'erreur", async () => {
  simulerApi(null);
  afficher(<MFA />);
  await cliquer("Activer le MFA");
  expect((await screen.findByRole("alert")).textContent).toContain(
    "Impossible de contacter le serveur"
  );
});
