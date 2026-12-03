import { test } from "node:test";
import assert from "node:assert/strict";
import type { Testlage } from "../snajp/testlage.ts";
import { lagesbild, undantagsval } from "./admintestlage.ts";

// Kundens testläge på adminens kundsida (steg 7, docs/crm/TESTLAGE.md § 2.3).

const BAS: Testlage = {
  testlage: false,
  testkund: false,
  lyft: null,
  provperiod_start: null,
  provperiod_slut: null,
  undantag: false,
  korningar_per_dygn: 10,
  korningar_kvar_idag: null,
  arenden_per_dygn: 10,
  arenden_kvar_idag: null,
  max_meddelanden_per_arende: 5,
  nollstalls: null,
  max_leads_per_korning: 5,
  max_rader_per_lista: 25
};

test("en vanlig kund har inget testläge och ingen knapp", () => {
  assert.deepEqual(lagesbild(BAS), { slag: "vanlig" });
  assert.equal(undantagsval(BAS), null);
});

test("testläge: körningar kvar i dag, och knappen undantar", () => {
  const t = { ...BAS, testkund: true, testlage: true, korningar_kvar_idag: 7, arenden_kvar_idag: 8, nollstalls: "2026-12-03T23:00:00Z" };
  assert.deepEqual(lagesbild(t), { slag: "testlage", kvar: 7, perDygn: 10, arendenKvar: 8, arendenPerDygn: 10 });
  assert.equal(undantagsval(t), "undanta");
});

test("undantagen: knappen tar tillbaka undantaget", () => {
  const t = { ...BAS, testkund: true, lyft: "undantag" as const, undantag: true };
  assert.deepEqual(lagesbild(t), { slag: "undantag" });
  assert.equal(undantagsval(t), "ta_tillbaka");
});

test("provperiod: datumet visas, och utan undantag finns ingen knapp", () => {
  const t = { ...BAS, testkund: true, lyft: "provperiod" as const, provperiod_start: "2026-12-03T09:00:00Z", provperiod_slut: "2027-02-03" };
  assert.deepEqual(lagesbild(t), { slag: "provperiod", slut: "2027-02-03", undantag: false });
  assert.equal(undantagsval(t), null);
});

test("provperiod och undantag: provperioden går före, och undantaget går att ta tillbaka", () => {
  const t = { ...BAS, testkund: true, lyft: "provperiod" as const, provperiod_start: "2026-12-03T09:00:00Z", provperiod_slut: "2027-02-03", undantag: true };
  assert.deepEqual(lagesbild(t), { slag: "provperiod", slut: "2027-02-03", undantag: true });
  assert.equal(undantagsval(t), "ta_tillbaka");
});
