/**
 * Vilka steg som står som kolumner på affärstavlan. Kör: node --test lib/crm/affar.test.ts
 *
 * Sebbes beslut 2026-12-04: Kvalificerad, Förhandling och det vunna steget står inte på tavlan.
 * En kolumn med affärer visas ändå, annars gick affärerna inte att nå.
 */
import { test } from "node:test";
import assert from "node:assert/strict";

import { doljsPaTavlan } from "./affar.ts";

test("tomma Kvalificerad och Förhandling står inte på tavlan, oavsett skiftläge och språk", () => {
  for (const name of ["Kvalificerad", "Förhandling", " förhandling ", "Qualified", "NEGOTIATION"]) {
    assert.equal(doljsPaTavlan({ name, type: "open", count: 0 }), true, name);
  }
});

test("det vunna steget står inte på tavlan medan det är tomt, vad det än heter", () => {
  assert.equal(doljsPaTavlan({ name: "Vunnen", type: "won", count: 0 }), true);
  assert.equal(doljsPaTavlan({ name: "Avtal klart", type: "won", count: 0 }), true);
});

test("en kolumn med affärer visas alltid", () => {
  assert.equal(doljsPaTavlan({ name: "Kvalificerad", type: "open", count: 2 }), false);
  assert.equal(doljsPaTavlan({ name: "Vunnen", type: "won", count: 1 }), false);
});

test("övriga steg står kvar, också tomma", () => {
  for (const [name, type] of [["Ny", "open"], ["Möte bokat", "open"], ["Offert skickad", "open"], ["Förlorad", "lost"]] as const) {
    assert.equal(doljsPaTavlan({ name, type, count: 0 }), false, name);
  }
});
