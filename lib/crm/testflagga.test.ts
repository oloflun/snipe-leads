/**
 * Kundbesökets flagga på varje skrivning. Kör: node --test lib/crm/testflagga.test.ts
 *
 * Andra rättningsrundan av P2 (2026-12-06): proxyn lade `?is_test=true` bara när
 * sökvägen inte redan bar `is_test=`, så en klient kunde välja stavningen
 * (`?is_test=yes`, `?is_test=false`). Nu ersätts parametern alltid.
 */
import { test } from "node:test";
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { medTestflagga } from "./testflagga.ts";

test("flaggan läggs på en sökväg utan frågesträng och en med", () => {
  assert.equal(medTestflagga("/api/mejl/val"), "/api/mejl/val?is_test=true");
  assert.equal(medTestflagga("/api/leads?limit=5"), "/api/leads?limit=5&is_test=true");
});

test("en befintlig flagga ersätts, hur den än stavas och hur många gånger den står", () => {
  for (const fraga of ["is_test=false", "is_test=yes", "IS_TEST=0", "is_test=", "is_test=0&is_test=1", "is_test", "is_test+=false", "is%5Ftest=0"]) {
    const ut = medTestflagga(`/api/sending-domain/verify?${fraga}&x=1`);
    assert.equal(ut, "/api/sending-domain/verify?x=1&is_test=true", fraga);
  }
});

test("andra parametrar står kvar i sin ordning och sin kodning", () => {
  assert.equal(medTestflagga("/api/inbox?q=a%20b&is_test=no&status=sent"), "/api/inbox?q=a%20b&status=sent&is_test=true");
});

test("proxyn går genom hjälparen och hoppar aldrig över den", () => {
  const kalla = readFileSync(new URL("../../app/api/snajp-support/_auth.ts", import.meta.url), "utf8");
  assert.match(kalla, /backendPath = medTestflagga\(backendPath\)/);
  assert.doesNotMatch(kalla, /includes\("is_test="\)/);
});
