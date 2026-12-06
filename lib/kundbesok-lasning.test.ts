/**
 * En läsning som kunden inte gör själv skriver inget (granskningen av P6).
 * Kör: node --test lib/kundbesok-lasning.test.ts
 *
 * GET /api/leads/produkter flyttar kundens gamla produktlista till tabellen.
 * Under kundbesök och för läsrollen märker proxyn läsningen med `is_test`, och
 * backenden flyttar då inget (tests/api/test_leads_produkter.py). Andra GET
 * märks inte: där gömmer `is_test` de skarpa raderna.
 */
import { test } from "node:test";
import assert from "node:assert/strict";
import { register } from "node:module";

register("../tests/fixtures/identitet-proxy/hooks.mjs", import.meta.url);

const { proxyAsTenant } = await import("../app/api/snajp-support/_auth.ts");

type Prov = { roll?: string; impersonerar?: boolean };
async function vag(prov: Prov, path: string): Promise<string> {
  (globalThis as { __identitetsprov?: Prov }).__identitetsprov = prov;
  await proxyAsTenant(path, { method: "GET" });
  return (globalThis as { __senasteVag?: string }).__senasteVag ?? "";
}

test("kundbesöket och läsrollen läser produkterna utan att flytta listan", async () => {
  assert.equal(await vag({ impersonerar: true }, "/api/leads/produkter"), "/api/leads/produkter?is_test=true");
  assert.equal(await vag({ roll: "viewer" }, "/api/leads/produkter?arkiverade=true"), "/api/leads/produkter?arkiverade=true&is_test=true");
});

test("proxyn skickar användarens omfång till backenden (planen P11)", async () => {
  await vag({ roll: "viewer" }, "/api/leads/korningar");
  // Läsaren utan rad i medlemsinsyn har ingen insyn, och rubriken säger det (granskningen S1).
  assert.deepEqual((globalThis as { __senasteOmfang?: unknown }).__senasteOmfang, {
    "X-Snajp-User": "u1",
    "X-Snajp-Roll": "lasare",
    "X-Snajp-Insyn": JSON.stringify({ produkter: [], tilldelade: false, kor_iris: false })
  });
  await vag({ impersonerar: true }, "/api/leads/korningar");
  assert.deepEqual((globalThis as { __senasteOmfang?: unknown }).__senasteOmfang, {
    "X-Snajp-User": "u1",
    "X-Snajp-Roll": "agare"
  });
});

test("kundens egen läsning och andra vägar märks inte", async () => {
  assert.equal(await vag({}, "/api/leads/produkter"), "/api/leads/produkter");
  assert.equal(await vag({ impersonerar: true }, "/api/leads/korningar"), "/api/leads/korningar");
  assert.equal(await vag({ impersonerar: true }, "/api/leads/produkter/abc"), "/api/leads/produkter/abc");
});
