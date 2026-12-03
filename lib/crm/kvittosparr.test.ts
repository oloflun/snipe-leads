/**
 * Kvittoproxyns skrivspärr (steg 5.13). Kör: node --test lib/crm/kvittosparr.test.ts
 *
 * Samma skydd som kundproxyn (app/api/snajp-support/_auth.ts) ger de andra ytorna:
 * läsrollen skriver inget, kundbesöket läser bara, och assistentens frågor är läsningar.
 */
import { test } from "node:test";
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";

import { kvittosparr, nekasIGenerellaProxyn } from "./kvittosparr.ts";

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

test("bokföringens proxy: varje POST och DELETE är en skrivning, också chatten med bilaga", () => {
  for (const [m, v] of [["POST", "chat"], ["POST", "underlag"], ["POST", "avstamning"], ["DELETE", "period"]] as const) {
    assert.equal(kvittosparr(m, v, lasare, null)?.status, 403, `${m} ${v}`);
    assert.equal(kvittosparr(m, v, besok, null)?.status, 403, `${m} ${v}`);
    assert.equal(kvittosparr(m, v, kund, null), null, `${m} ${v}`);
  }
  for (const v of ["underlag", "period", "period.sie"]) assert.equal(kvittosparr("GET", v, besok, null), null, v);
});

test("bokföringens proxy frågar spärren efter produktgrinden och innan något når backenden", () => {
  const kalla = readFileSync(new URL("../../app/api/snajp-support/bookkeeping/[...path]/route.ts", import.meta.url), "utf8");
  const grind = kalla.indexOf('products.includes("bookkeeping")');
  const tenant = kalla.indexOf("await requireSnajpTenant()");
  const sparr = kalla.indexOf("kvittosparr(metod");
  const anrop = kalla.indexOf("await fetch(");
  assert.ok(grind > 0 && tenant > grind && sparr > tenant && anrop > sparr, "ordningen: produktgrinden, tenanten, spärren, anropet");
  assert.match(kalla, /arLasare: tenant\.roll === LASROLL, impersonerar: tenant\.impersonerar \}, null\)/);
});

test("den generella proxyn nekar kvitto- och bokföringsvägarna, hur de än skrivs", () => {
  const nekas: string[][] = [
    ["kvitton"],
    ["kvitton", "period"],
    ["bookkeeping", "chat"],
    ["Kvitton"],
    ["BOOKKEEPING", "underlag"],
    ["%6Bvitton"],
    ["%256Bvitton", "period"],
    ["kvitton%2Fperiod"],
    ["", "kvitton"],
    [".", "kvitton"],
    ["leads", "..", "kvitton"],
    ["leads", "%2E%2E", "bookkeeping"],
    ["..", "admin"],
    ["ｋｖｉｔｔｏｎ"]
  ];
  for (const p of nekas) assert.equal(nekasIGenerellaProxyn(p), true, p.join("/"));
  const slapps: string[][] = [["leads"], ["inbox", "mailboxes", "x"], ["leads", "kvitton"], ["kunskapsbas", "bookkeeping"], ["kvittonx"], ["leads", "%zz"]];
  for (const p of slapps) assert.equal(nekasIGenerellaProxyn(p), false, p.join("/"));
});

test("den generella proxyn frågar nekandet i varje metod innan något skickas", () => {
  const kalla = readFileSync(new URL("../../app/api/snajp-support/[...path]/route.ts", import.meta.url), "utf8");
  for (const metod of ["GET", "POST", "PUT", "PATCH", "DELETE"]) {
    const block = kalla.split(`export async function ${metod}(`)[1]?.split("export async function")[0] ?? "";
    const nek = block.indexOf("nekasIGenerellaProxyn(path)");
    const anrop = block.indexOf("proxyAsTenant(");
    assert.ok(nek > 0 && anrop > nek, `${metod}: nekandet före proxyAsTenant`);
  }
});
