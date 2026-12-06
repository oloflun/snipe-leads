/**
 * Agentsajtens biljett under ett kundbesök (granskningen av P10 2026-12-06, fynd 1b).
 * Kör: node --test lib/agentsajt-besok.test.ts
 *
 * Förut fick plattformsadminen under ett kundbesök en biljett med kundens nyckel
 * till supportportalen, och kakan den löstes in mot gällde i tolv timmar utan
 * kundbesökets märke: varje skrivning där gick ut i kundens namn, också efter att
 * kunden stängt supportåtkomsten. Nu bär biljetten märket och ett slut, och slutet
 * är högst supportåtkomstens.
 */
import { test } from "node:test";
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import path from "node:path";
import { BESOK_UTAN_ATKOMST_MS, besoksgrans } from "./agentsajt-besok.ts";

const NU = Date.parse("2026-12-06T10:00:00Z");
const TIMME = 60 * 60 * 1000;

test("en gällande åtkomst sätter slutet, högst tolv timmar fram", () => {
  const om3 = new Date(NU + 3 * TIMME).toISOString();
  assert.equal(besoksgrans({ atkomst: { kravs: true, aktiv: true, tillaten_till: om3 }, kravsWebb: true, nu: NU }), NU + 3 * TIMME);
  const om30d = new Date(NU + 30 * 24 * TIMME).toISOString();
  assert.equal(besoksgrans({ atkomst: { kravs: true, aktiv: true, tillaten_till: om30d }, kravsWebb: true, nu: NU }), NU + 12 * TIMME);
});

test("utan gällande åtkomst och med tvånget på: ingen biljett", () => {
  assert.equal(besoksgrans({ atkomst: { kravs: true, aktiv: false, tillaten_till: null }, kravsWebb: false, nu: NU }), null);
  assert.equal(besoksgrans({ atkomst: { kravs: false, aktiv: false, tillaten_till: null }, kravsWebb: true, nu: NU }), null);
  // Svaret gick inte att läsa: en spärr som släpper igenom då är ingen spärr.
  assert.equal(besoksgrans({ atkomst: null, kravsWebb: true, nu: NU }), null);
  // En åtkomst som sägs gälla men saknar giltig tid räknas inte.
  assert.equal(besoksgrans({ atkomst: { kravs: true, aktiv: true, tillaten_till: "skräp" }, kravsWebb: true, nu: NU }), null);
  assert.equal(besoksgrans({ atkomst: { kravs: true, aktiv: true, tillaten_till: new Date(NU - 1).toISOString() }, kravsWebb: true, nu: NU }), null);
});

test("med tvånget av och utan åtkomst: ett kort besök", () => {
  assert.equal(besoksgrans({ atkomst: { kravs: false, aktiv: false, tillaten_till: null }, kravsWebb: false, nu: NU }), NU + BESOK_UTAN_ATKOMST_MS);
  assert.equal(besoksgrans({ atkomst: null, kravsWebb: false, nu: NU }), NU + BESOK_UTAN_ATKOMST_MS);
  assert.ok(BESOK_UTAN_ATKOMST_MS <= TIMME);
});

test("SSO-routen frågar åtkomsten och lägger märket och slutet i biljetten vid ett kundbesök", () => {
  const kalla = readFileSync(path.join(import.meta.dirname, "../app/api/agentsajt/[agent]/sso/route.ts"), "utf8");
  assert.match(kalla, /tenant\.impersonerar/);
  assert.match(kalla, /besoksgrans\(/);
  assert.match(kalla, /\/api\/sakerhet\/supportatkomst/);
  assert.match(kalla, /v:\s*true/);
  assert.match(kalla, /t:\s*till/);
});
