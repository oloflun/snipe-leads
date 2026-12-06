/**
 * Varje svar från proxyAsTenant säger vilken identitet det gäller (INV-SEC-014).
 * Kör: node --test lib/identitet-proxy.test.ts
 *
 * Kunddemon 2026-11-24: en flik visade kundens skal med adminens data, eftersom
 * klienten aldrig märkte att sessionen i webbläsaren bytts. Huvudet
 * X-Snajp-Identitet är det klienten jämför med layoutens identitet. Det måste
 * finnas också på felsvaren: en utgången session svarar 401, och det är just
 * då fliken ska ladda om.
 *
 * Tenant-modulen och backendproxyn byts mot stubbar (tests/fixtures/identitet-proxy).
 */
import { test } from "node:test";
import assert from "node:assert/strict";
import { register } from "node:module";

register("../tests/fixtures/identitet-proxy/hooks.mjs", import.meta.url);

const { proxyAsTenant } = await import("../app/api/snajp-support/_auth.ts");

type Prov = { tenantfel?: { status: number; kod: string }; roll?: string; impersonerar?: boolean };
function satt(prov: Prov) {
  (globalThis as { __identitetsprov?: Prov }).__identitetsprov = prov;
}

test("ett lyckat svar bär identiteten", async () => {
  satt({});
  const svar = await proxyAsTenant("/leads/korningar", { method: "GET" });
  assert.equal(svar.status, 200);
  assert.equal(svar.headers.get("X-Snajp-Identitet"), "identitet-u1");
});

test("ett tenantfel bär identiteten", async () => {
  satt({ tenantfel: { status: 401, kod: "ej_inloggad" } });
  const svar = await proxyAsTenant("/leads/korningar", { method: "GET" });
  assert.equal(svar.status, 401);
  assert.equal(svar.headers.get("X-Snajp-Identitet"), "identitet-u1");
});

test("läsrollens spärr bär identiteten", async () => {
  satt({ roll: "viewer" });
  const svar = await proxyAsTenant("/leads/korningar", { method: "POST", body: "{}" });
  assert.equal(svar.status, 403);
  assert.equal(svar.headers.get("X-Snajp-Identitet"), "identitet-u1");
});

// Kundbesökets rad i åtkomstloggen (planen P10, steg 7): varje anrop som når backenden
// under ett kundbesök ger en rad med ruttens mall, och inget annat ger någon.
type Rad = { userId: string; sql: string; parametrar: unknown[] };
function rader(): Rad[] {
  const g = globalThis as { __kundbesoksrader?: Rad[] };
  return (g.__kundbesoksrader ??= []);
}

test("ett kundbesök ger en rad i kundens åtkomstlogg, med ruttens mall", async () => {
  rader().length = 0;
  satt({ impersonerar: true });
  const svar = await proxyAsTenant("/api/leads/prospects/6f1c2a34-9b7e-4c1d-8a55-0d2e3f4a5b6c?sok=anna", { method: "GET" });
  assert.equal(svar.status, 200);
  assert.equal(rader().length, 1);
  assert.deepEqual(rader()[0].parametrar, ["kund-a", "GET", "/api/leads/prospects/{id}"]);
});

test("kundens egna anrop ger ingen rad", async () => {
  rader().length = 0;
  satt({});
  await proxyAsTenant("/api/leads/korningar", { method: "GET" });
  assert.equal(rader().length, 0);
});

test("ett anrop som nekas under kundbesöket når aldrig backenden och ger ingen rad", async () => {
  rader().length = 0;
  satt({ impersonerar: true });
  const svar = await proxyAsTenant("/api/leads/provmejl", { method: "POST", body: "{}" });
  assert.equal(svar.status, 403);
  assert.equal(rader().length, 0);
});

// Kundbesökets is_test (granskningen av P10 2026-12-06, fynd 1a): en kropp som inte är
// ett JSON-objekt fick inget is_test, och backenden (Pythons json.loads läser UTF-16)
// tog emot den som kundens egen skrivning. Proxyn nekar den nu, och frågesträngen bär
// alltid is_test=true, också när klienten själv skrivit is_test=false.
type Vidare = { path: string; body: unknown };
function vidarebefordrat(): Vidare[] {
  const g = globalThis as { __vidarebefordrat?: Vidare[] };
  return (g.__vidarebefordrat ??= []);
}

test("kundbesöket: en kropp som inte är ett JSON-objekt nekas och når aldrig backenden", async () => {
  satt({ impersonerar: true });
  // {"dagar":30} i UTF-16LE, så som route.ts läser den med request.text().
  const utf16 = Buffer.from(JSON.stringify({ dagar: 30 }), "utf16le").toString("latin1");
  for (const body of [utf16, "[1,2]", "inte json", "null", "30"]) {
    vidarebefordrat().length = 0;
    const svar = await proxyAsTenant("/api/sakerhet/supportatkomst", { method: "PUT", body });
    assert.equal(svar.status, 403, body);
    const json = (await svar.json().catch(() => null)) as { detail: { code: string; meddelande: string; message: string } } | null;
    assert.ok(json, body);
    assert.equal(json.detail.code, "impersonation_unreadable_body");
    assert.ok(json.detail.meddelande && json.detail.message);
    assert.equal(vidarebefordrat().length, 0, body);
  }
});

test("kundbesöket: en kropp som inte är text nekas", async () => {
  satt({ impersonerar: true });
  vidarebefordrat().length = 0;
  const svar = await proxyAsTenant("/api/leads/uteslutning/finns", { method: "POST", body: new Uint8Array([123, 125]) });
  assert.equal(svar.status, 403);
  assert.equal(vidarebefordrat().length, 0);
});

test("kundbesöket: frågesträngen bär alltid is_test=true, också när klienten skrev is_test=false", async () => {
  satt({ impersonerar: true });
  vidarebefordrat().length = 0;
  const svar = await proxyAsTenant("/api/leads/listor/abc?is_test=false&x=1&IS_TEST=0", { method: "DELETE" });
  assert.equal(svar.status, 200);
  const { path } = vidarebefordrat()[0];
  const sok = new URLSearchParams(path.split("?")[1]);
  assert.deepEqual(sok.getAll("is_test"), ["true"]);
  assert.equal(sok.get("x"), "1");
  assert.ok(!/is_test=(false|0)/i.test(path), path);
});

test("kundbesöket: ett JSON-objekt får is_test i kroppen och i frågesträngen", async () => {
  satt({ impersonerar: true });
  vidarebefordrat().length = 0;
  const svar = await proxyAsTenant("/api/sakerhet/supportatkomst", { method: "PUT", body: JSON.stringify({ dagar: 1, is_test: false }) });
  assert.equal(svar.status, 200);
  const { path, body } = vidarebefordrat()[0];
  assert.match(path, /\?is_test=true$/);
  assert.deepEqual(JSON.parse(String(body)), { dagar: 1, is_test: true });
});

test("kundbesöket: en skrivning utan kropp går vidare med is_test i frågesträngen", async () => {
  satt({ impersonerar: true });
  vidarebefordrat().length = 0;
  const svar = await proxyAsTenant("/api/leads/listor/abc", { method: "DELETE" });
  assert.equal(svar.status, 200);
  assert.equal(vidarebefordrat()[0].path, "/api/leads/listor/abc?is_test=true");
});

test("kundens egen skrivning rörs inte", async () => {
  satt({});
  vidarebefordrat().length = 0;
  const body = Buffer.from("{}", "utf16le").toString("latin1");
  const svar = await proxyAsTenant("/api/sakerhet/supportatkomst?is_test=false", { method: "PUT", body });
  assert.equal(svar.status, 200);
  assert.equal(vidarebefordrat()[0].path, "/api/sakerhet/supportatkomst?is_test=false");
  assert.equal(vidarebefordrat()[0].body, body);
});
