/**
 * Kvittoproxyns skrivspärr (steg 5.13). Kör: node --test lib/crm/kvittosparr.test.ts
 *
 * Samma skydd som kundproxyn (app/api/snajp-support/_auth.ts) ger de andra ytorna:
 * läsrollen skriver inget, kundbesöket läser bara, och assistentens frågor är läsningar.
 */
import { test } from "node:test";
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";

import { kvittosparr } from "./kvittosparr.ts";

const kund = { arLasare: false, impersonerar: false };
const lasare = { arLasare: true, impersonerar: false };
const besok = { arLasare: false, impersonerar: true };

const SKRIVNINGAR: [string, string][] = [
  ["POST", "abc/godkann"],
  ["POST", "abc/riktning"],
  ["POST", "underlag"],
  ["POST", "skanning"],
  ["POST", "skanna"],
  ["DELETE", "period"]
];
const LASNINGAR: [string, string][] = [
  ["GET", ""],
  ["GET", "sammanfattning"],
  ["GET", "mejlkonto"],
  ["GET", "skanning/job-1"],
  ["GET", "export.csv"],
  ["POST", "chat"]
];

test("en vanlig medlem skriver som förut", () => {
  for (const [m, v] of [...SKRIVNINGAR, ...LASNINGAR]) assert.equal(kvittosparr(m, v, kund), null, `${m} ${v}`);
});

test("läsrollen läser, exporterar och frågar, men skriver inget", () => {
  for (const [m, v] of LASNINGAR) assert.equal(kvittosparr(m, v, lasare), null, `${m} ${v}`);
  for (const [m, v] of SKRIVNINGAR) {
    const s = kvittosparr(m, v, lasare);
    assert.equal(s?.status, 403, `${m} ${v}`);
    assert.equal(s?.kropp.kod, "lasroll");
    assert.equal(typeof s?.kropp.error, "string");
  }
});

test("kundbesöket läser bara: inga underlag ändras och ingen inkorg läses in", () => {
  for (const [m, v] of LASNINGAR) assert.equal(kvittosparr(m, v, besok), null, `${m} ${v}`);
  for (const [m, v] of SKRIVNINGAR) {
    const s = kvittosparr(m, v, besok);
    assert.equal(s?.status, 403, `${m} ${v}`);
    assert.equal((s?.kropp.detail as { code?: string }).code, "impersonation_read_only");
    // Dagens kvittoyta läser `error` som text.
    assert.equal(typeof s?.kropp.error, "string");
  }
});

test("bara själva assistenten räknas som läsning, inte en väg som liknar", () => {
  assert.equal(kvittosparr("POST", "chat/", lasare), null);
  assert.equal(kvittosparr("POST", "chat-export", lasare)?.status, 403);
  assert.equal(kvittosparr("POST", "abc/chat", lasare)?.status, 403);
});

test("proxyn frågar spärren efter produktgrinden och innan något når backenden", () => {
  const kalla = readFileSync(new URL("../../app/api/snajp-support/kvitton/[[...path]]/route.ts", import.meta.url), "utf8");
  const grind = kalla.indexOf('products.includes("bookkeeping")');
  const sparr = kalla.indexOf("kvittosparr(metod");
  const anrop = kalla.indexOf("await fetch(");
  assert.ok(grind > 0 && sparr > grind && anrop > sparr, "ordningen: produktgrinden, spärren, anropet");
  assert.match(kalla, /arLasare: tenant\.roll === LASROLL, impersonerar: tenant\.impersonerar/);
});
