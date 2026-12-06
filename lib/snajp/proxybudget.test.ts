/**
 * Proxyns tidsbudget för vägar som själva väntar på en leverantör.
 * Kör: node --test lib/snajp/proxybudget.test.ts
 *
 * Granskningen av P2 2026-12-05, fynd 15: domänanropen fick 9 s i proxyn
 * medan backenden väntar upp till 20 s på Resend (och Kontrollera gör två
 * anrop). Kunden fick "Assistenten har svårt att nå sin motor" fast backenden
 * arbetade, och domänen kunde ändå ha lagts till.
 */
import { test } from "node:test";
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";

import { budgetFor, tidsgransbesked } from "./proxybudget.ts";

test("domänvägarna får en budget som rymmer leverantörens två anrop", () => {
  assert.ok(budgetFor("/api/sending-domain", "POST") >= 45_000);
  assert.ok(budgetFor("/api/sending-domain/verify", "POST") >= 45_000);
  assert.ok(budgetFor("/api/sending-domain/verify?x=1", "POST") >= 45_000);
  // Läsningen går mot databasen och behåller standardbudgeten med omförsök.
  assert.equal(budgetFor("/api/sending-domain", "GET"), 9_000);
  assert.equal(budgetFor("/api/inbox/sync", "POST"), 45_000);
  assert.equal(budgetFor("/api/leads/runs", "POST"), 9_000);
  // Budgeten ryms under routens maxDuration = 60.
  assert.ok(budgetFor("/api/sending-domain/verify", "POST") <= 50_000);
});

test("en domänväg som ändå når tidsgränsen får ett ärligt besked på båda språken", () => {
  for (const vag of ["/api/sending-domain", "/api/sending-domain/verify"]) {
    const b = tidsgransbesked(vag);
    assert.ok(b, vag);
    assert.equal(b.code, "tidsgrans");
    assert.match(b.meddelande, /ladda om/i);
    assert.match(b.message_en, /reload/i);
    assert.doesNotMatch(b.meddelande + b.message_en, /motor|engine/i);
  }
  assert.equal(tidsgransbesked("/api/leads/runs"), null);
  const lib = readFileSync(new URL("../../app/api/snajp-support/_lib.ts", import.meta.url), "utf8");
  assert.match(lib, /tidsgransbesked\(/);
  assert.match(lib, /from "@\/lib\/snajp\/proxybudget"/);
});
