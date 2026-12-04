/**
 * Skalets fråga om tillägget Snajp CRM. Kör: node --test lib/crm/tillgang.test.ts
 *
 * Skalet frågade förut `/v1/me` direkt, och en Leads-kund utan tillägget fick 403: ett rött fel
 * i konsolen på varje sida (sett i main 2026-12-01). Webbens väg `/api/snajp-support/crm/tillgang` frågar nu
 * backenden åt skalet och svarar 200 med beskedet. Testet låser vad backendens svar betyder.
 */
import { test } from "node:test";
import assert from "node:assert/strict";

import { tillgangAv } from "./tillgang.ts";

test("ett lyckat svar betyder att arbetsytan når tillägget", () => {
  assert.equal(tillgangAv(200, { tenant: "Exempelbolaget AB" }), "ja");
});

test("403 addon_missing betyder att tillägget saknas", () => {
  assert.equal(tillgangAv(403, { detail: { code: "addon_missing", message: "x", meddelande: "y" } }), "saknas");
});

test("409 ej_aktiverad betyder att arbetsytan inte är kopplad än", () => {
  assert.equal(tillgangAv(409, { error: "Arbetsytan är inte aktiverad.", kod: "ej_aktiverad" }), "aktiveras");
});

test("andra fel är inget besked om tillägget och går vidare som de är", () => {
  assert.equal(tillgangAv(401, { error: "Du måste vara inloggad." }), null);
  assert.equal(tillgangAv(403, { error: "Läsrollen får inte skriva.", kod: "lasroll" }), null);
  assert.equal(tillgangAv(403, { detail: "Forbidden" }), null);
  assert.equal(tillgangAv(409, { detail: { code: "conflict" } }), null);
  assert.equal(tillgangAv(503, null), null);
});
