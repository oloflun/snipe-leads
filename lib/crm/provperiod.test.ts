/**
 * Sektionen Starta provperioden (steg 7 C).
 * Kör: node --test lib/crm/provperiod.test.ts
 */
import { test } from "node:test";
import assert from "node:assert/strict";

import { provperiodDatum, provperiodsvy } from "./provperiod.ts";

const testlage = { testkund: true, lyft: null, provperiod_slut: null } as const;

test("sektionen visar formuläret i testläge, och när läget inte gick att läsa", () => {
  assert.equal(provperiodsvy({ laddat: true, testlage, startadNu: false }), "formular");
  assert.equal(provperiodsvy({ laddat: true, testlage: null, startadNu: false }), "formular");
  assert.equal(provperiodsvy({ laddat: false, testlage: null, startadNu: false }), "laddar");
});

test("kvittot står kvar: direkt efter starten och efter en omladdning", () => {
  assert.equal(provperiodsvy({ laddat: true, testlage, startadNu: true }), "kvitto");
  assert.equal(provperiodsvy({ laddat: false, testlage: null, startadNu: true }), "kvitto");
  assert.equal(provperiodsvy({ laddat: true, testlage: { testkund: true, lyft: "provperiod", provperiod_slut: "2027-02-03" }, startadNu: false }), "kvitto");
});

test("undantag och vanliga kunder har inget att starta", () => {
  assert.equal(provperiodsvy({ laddat: true, testlage: { testkund: true, lyft: "undantag", provperiod_slut: null }, startadNu: false }), "undantag");
  assert.equal(provperiodsvy({ laddat: true, testlage: { testkund: false, lyft: null, provperiod_slut: null }, startadNu: false }), "inte_testkund");
});

test("provperiodens sista dag skrivs ut på båda språken", () => {
  assert.equal(provperiodDatum("2027-02-03", "sv"), "3 februari 2027");
  assert.equal(provperiodDatum("2027-02-03", "en"), "3 February 2027");
  assert.equal(provperiodDatum("snart", "sv"), "snart");
});
