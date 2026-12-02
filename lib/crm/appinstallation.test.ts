/**
 * Installera som app och offlinebeskedet i skalet (steg 5.18, SK-150 till SK-154).
 * Kör: node --test lib/crm/appinstallation.test.ts
 *
 * Facit för beteendet: components/InstalleraApp.tsx, lib/pwa.ts och public/offline.html.
 */
import { test } from "node:test";
import assert from "node:assert/strict";

import { OFFLINE, installationsval, uppkoppling } from "./appinstallation.ts";

test("menyvalet visas bara där det leder någonstans, som dagens ruta", () => {
  assert.equal(installationsval("kan-installera"), "knapp");
  assert.equal(installationsval("ios"), "instruktion");
  // Redan installerad, macOS Safari, Firefox och okänt före montering: inget val.
  assert.equal(installationsval("installerad"), null);
  assert.equal(installationsval("mac-safari"), null);
  assert.equal(installationsval("utan-stod"), null);
  assert.equal(installationsval(null), null);
});

test("menyvalet visas aldrig på kundens domän", () => {
  assert.equal(installationsval("kan-installera", { kundensDoman: true }), null);
  assert.equal(installationsval("ios", { kundensDoman: true }), null);
});

test("uppkopplingen: bara ett uttryckligt false från webbläsaren är offline", () => {
  assert.equal(uppkoppling(false), "offline");
  assert.equal(uppkoppling(true), "online");
  // Före montering (servern) vet vi inte: inget besked.
  assert.equal(uppkoppling(undefined), "online");
});

test("offlinebeskedet säger det dagens offlinesida säger, på båda språken", () => {
  assert.equal(OFFLINE.rubrik.sv, "Ingen uppkoppling");
  assert.equal(OFFLINE.rubrik.en, "No connection");
  assert.equal(OFFLINE.text.sv, "Appen når inte servern just nu. Din data ligger kvar, ingenting har gått förlorat. Försök igen när du har nät.");
  assert.equal(OFFLINE.igen.en, "Try again");
});
