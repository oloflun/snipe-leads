/**
 * ISO-veckan (torsdagsregeln) för CRM:ets veckografer.
 * Kör: node --test lib/crm/isovecka.test.ts
 */
import { test } from "node:test";
import assert from "node:assert/strict";

import { isoVecka } from "./isovecka.ts";

const utc = (ar: number, manad: number, dag: number) => new Date(Date.UTC(ar, manad - 1, dag));

test("veckan i ett vanligt år", () => {
  assert.equal(isoVecka(utc(2026, 12, 2)), 49);
  assert.equal(isoVecka(utc(2026, 1, 1)), 1);
});

test("2026 har 53 veckor: måndag 28 december är v53", () => {
  assert.equal(isoVecka(utc(2026, 12, 28)), 53);
  assert.equal(isoVecka(utc(2027, 1, 3)), 53);
});

test("måndag 4 januari 2027 är v1", () => {
  assert.equal(isoVecka(utc(2027, 1, 4)), 1);
});

test("veckorna 2027 blir inte ett för höga", () => {
  assert.equal(isoVecka(utc(2027, 6, 7)), 23);
  assert.equal(isoVecka(utc(2027, 12, 27)), 52);
});

test("söndagen hör till samma vecka som måndagen före", () => {
  assert.equal(isoVecka(utc(2026, 12, 6)), 49);
  assert.equal(isoVecka(utc(2026, 11, 30)), 49);
});
