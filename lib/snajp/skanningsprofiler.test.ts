/**
 * Vilka profiler onboardingen startar hämtningen av webbplatsen med (P7).
 * Kör: node --test "lib/**\/*.test.ts"
 */
import { test } from "node:test";
import assert from "node:assert/strict";
import { PAKET, PRODUKTER_FOR_PAKET } from "../pricing.ts";
import { skanningsprofiler } from "./skanningsprofiler.ts";

test("en kund med bara Leads får säljfakta ur sin webbplats", () => {
  assert.deepEqual(skanningsprofiler(PRODUKTER_FOR_PAKET.leads), ["salj"]);
});

test("en kund med bara Support får hämtningen som den var före P7", () => {
  assert.deepEqual(skanningsprofiler(PRODUKTER_FOR_PAKET.support), ["support"]);
});

test("en kund med båda får båda profilerna i samma hämtning", () => {
  assert.deepEqual(skanningsprofiler(PRODUKTER_FOR_PAKET.duo), ["support", "salj"]);
});

test("utan paketval startar supporthämtningen, som före P7", () => {
  assert.deepEqual(skanningsprofiler(null), ["support"]);
});

test("varje paket i prislistan startar en hämtning", () => {
  for (const paket of PAKET) {
    assert.ok(skanningsprofiler(PRODUKTER_FOR_PAKET[paket.id]).length >= 1, `${paket.id} startar ingen hämtning`);
  }
});

test("produkter som inte läser webbplatsen ger ingen profil", () => {
  assert.deepEqual(skanningsprofiler(["bookkeeping"]), []);
  assert.deepEqual(skanningsprofiler([]), []);
});
