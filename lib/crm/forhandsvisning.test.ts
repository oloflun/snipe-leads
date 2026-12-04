import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { dirname, join } from "node:path";
import { test } from "node:test";
import { fileURLToPath } from "node:url";
import { FORHANDSVISNING_FANGAR_INTE, forhandsTestlage, stoppasIForhandsvisning, stoppatSvar } from "./forhandsvisning.ts";

const ROT = join(dirname(fileURLToPath(import.meta.url)), "..", "..");
const ORIGIN = "https://snajp.test";
const sida = (pathname: string) => ({ pathname, origin: ORIGIN });
const url = (vag: string) => new URL(vag, ORIGIN);

test("i förhandsvisningen stoppas varje anrop till appens API", () => {
  for (const vag of ["/api", "/api/auth/session", "/api/snajp-support/leads/queue", "/api/snajp-support/crm/v1/me", "/api/admin/kunder"]) {
    assert.equal(stoppasIForhandsvisning(sida("/forhandsvisning/crm/oversikt"), url(vag)), true, vag);
  }
});

test("i förhandsvisningen stoppas varje server action, oavsett adress", () => {
  const init = { headers: { "Next-Action": "abc123" } };
  assert.equal(stoppasIForhandsvisning(sida("/forhandsvisning/crm/leads/alla"), url("/forhandsvisning/crm/leads/alla"), init), true);
  assert.equal(stoppasIForhandsvisning(sida("/forhandsvisning/crm/leads/alla"), url("/"), { headers: new Headers({ "next-action": "x" }) }), true);
});

test("sidbyten, typsnitt och andra värdar går som förut", () => {
  const i = sida("/forhandsvisning/crm/oversikt");
  assert.equal(stoppasIForhandsvisning(i, url("/forhandsvisning/crm/bolag?_rsc=1")), false);
  assert.equal(stoppasIForhandsvisning(i, url("/_next/static/chunk.js")), false);
  assert.equal(stoppasIForhandsvisning(i, new URL("https://fonts.googleapis.com/api/x")), false);
  assert.equal(stoppasIForhandsvisning(i, url("/apikarta")), false);
});

test("utanför förhandsvisningen stoppas ingenting", () => {
  for (const s of ["/dashboard/oversikt", "/dashboard", "/admin", "/forhandsvisningar", "/"]) {
    assert.equal(stoppasIForhandsvisning(sida(s), url("/api/snajp-support/crm/v1/me")), false, s);
    assert.equal(stoppasIForhandsvisning(sida(s), url("/"), { headers: { "Next-Action": "x" } }), false, s);
  }
});

test("svaret är 404 med en tydlig kod, i proxyns och API:ts form", async () => {
  const svar = stoppatSvar(url("/api/snajp-support/leads/queue"));
  assert.equal(svar.status, 404);
  const kropp = JSON.parse(await svar.text());
  assert.equal(kropp.kod, FORHANDSVISNING_FANGAR_INTE);
  assert.equal(kropp.detail.code, FORHANDSVISNING_FANGAR_INTE);
  assert.match(kropp.detail.message, /\/api\/snajp-support\/leads\/queue/);
});

test("förhandsvisningen använder grinden i stället för den riktiga fetch", () => {
  const kalla = readFileSync(join(ROT, "app/forhandsvisning/crm/Forhandsvisning.tsx"), "utf8");
  const fanga = kalla.slice(kalla.indexOf("function fangaAnrop"), kalla.indexOf("export type Forhandslage"));
  assert.match(fanga, /stoppasIForhandsvisning\(/);
  assert.match(fanga, /stoppatSvar\(/);
  // Den riktiga fetch nås bara efter grinden.
  assert.ok(fanga.indexOf("stoppasIForhandsvisning(") < fanga.lastIndexOf("riktig(in_, init)"));
});

test("testläget i förhandsvisningen kommer ur adressen, och aldrig i den publika demon", () => {
  assert.equal(forhandsTestlage("/forhandsvisning/crm/leads/korningar", "?testlage=1"), "kvar");
  assert.equal(forhandsTestlage("/forhandsvisning/crm/oversikt", "?vy=kund&testlage=slut"), "slut");
  assert.equal(forhandsTestlage("/forhandsvisning/crm/oversikt", ""), "av");
  assert.equal(forhandsTestlage("/forhandsvisning/crm/oversikt", "?testlage=ja"), "av");
  assert.equal(forhandsTestlage("/demo/oversikt", "?testlage=1"), "av");
  assert.equal(forhandsTestlage("/demo", "?testlage=slut"), "av");
  assert.equal(forhandsTestlage("/dashboard/oversikt", "?testlage=1"), "av");
});
