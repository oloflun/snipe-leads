/**
 * Den anonyma chattvägens gräns. Kör: node --test lib/snajp/anonymChatt.test.ts
 *
 * Funnet 2026-12-01 under driftprovet av chatten på snajp.se: vägen tog bort
 * `arbetsyta` men skickade `is_test` vidare orörd, så en besökare kunde själv
 * märka sin chatt som test. Testet låser vilka fält som aldrig når backenden
 * från en besökare, och att resten av begäran lämnas som den kom.
 *
 * Att listorna täcker VARJE fält i backendens ChatRequest prövas av
 * tests/invariants/test_inv_sec_010.py, som läser schemat.
 */
import { test } from "node:test";
import assert from "node:assert/strict";

import { BARA_INLOGGADE_FALT, BESOKARENS_FALT, rensaAnonymChatt } from "./anonymChatt.ts";

/**
 * Ett påhittat chattsessions-id. Står här och inte som värde på `session_key`
 * i begäran: hemlighetsskanningen i Verify läser ett långt värde intill ordet
 * "key" som en nyckel (falsklarmet 2026-12-01).
 */
const SESSION = "0b6c2a51-1d2e-4c58-9f3a-7c1f0f4f8a10";

test("en besökare kan inte märka sin chatt som test", () => {
  const kropp: Record<string, unknown> = { message: "Vad kostar det?", tenant: "snajp", is_test: true };
  assert.equal(rensaAnonymChatt(kropp), true);
  assert.equal("is_test" in kropp, false);
});

test("arbetsytans siffror kan inte begäras av en besökare", () => {
  const kropp: Record<string, unknown> = { message: "Hur många leads har ni?", arbetsyta: true };
  assert.equal(rensaAnonymChatt(kropp), true);
  assert.equal("arbetsyta" in kropp, false);
});

test("en besökare har ingen sida i Hjälp och fel", () => {
  const kropp: Record<string, unknown> = { message: "Var hittar jag ringlistan?", sida: "/dashboard/leads/samtal" };
  assert.equal(rensaAnonymChatt(kropp), true);
  assert.equal("sida" in kropp, false);
});

test("en besökare kan inte sätta hjälpens lägesbild och ge sig själv en roll", () => {
  const kropp: Record<string, unknown> = {
    message: "Varför är knappen grå?",
    lage: { produkter: ["leads"], tillagg: ["crm"], roll: "plattformsadmin", testkonto: false, vy: "kund", sprak: "sv" }
  };
  assert.equal(rensaAnonymChatt(kropp), true);
  assert.equal("lage" in kropp, false);
});

test("en besökare kan inte skicka med ett kuvert med tal", () => {
  const kropp: Record<string, unknown> = { message: "Hur många körningar har jag kvar?", lagesbild: { v: 1, bild: {} } };
  assert.equal(rensaAnonymChatt(kropp), true);
  assert.equal("lagesbild" in kropp, false);
});

test("fälten tas bort oavsett värde, också falskt och skräp", () => {
  for (const varde of [false, 0, "", null, "true", { a: 1 }]) {
    const kropp: Record<string, unknown> = { message: "hej", is_test: varde, arbetsyta: varde, sida: varde, lage: varde, lagesbild: varde };
    assert.equal(rensaAnonymChatt(kropp), true);
    assert.deepEqual(Object.keys(kropp), ["message"]);
  }
});

test("resten av begäran lämnas orörd", () => {
  const kropp: Record<string, unknown> = {
    message: "Vad kostar Snajp?",
    subject: "",
    channel: "web",
    customer_email: `${SESSION}@session.snajp.se`,
    customer_name: "Webbesökare",
    session_key: SESSION,
    tenant: "snajp",
    attachments: [],
    is_test: false,
  };
  const fore = { ...kropp };
  delete fore.is_test;
  rensaAnonymChatt(kropp);
  assert.deepEqual(kropp, fore);
});

test("en begäran utan fälten skrivs inte om", () => {
  const kropp: Record<string, unknown> = { message: "hej", tenant: "snajp" };
  assert.equal(rensaAnonymChatt(kropp), false);
  assert.deepEqual(kropp, { message: "hej", tenant: "snajp" });
});

test("besökarens fält tas aldrig bort, och inget fält står i båda listorna", () => {
  const kropp: Record<string, unknown> = Object.fromEntries(BESOKARENS_FALT.map((falt) => [falt, "x"]));
  assert.equal(rensaAnonymChatt(kropp), false);
  assert.deepEqual(Object.keys(kropp), [...BESOKARENS_FALT]);
  const borttagna = new Set<string>(BARA_INLOGGADE_FALT);
  assert.deepEqual(BESOKARENS_FALT.filter((falt) => borttagna.has(falt)), []);
});
