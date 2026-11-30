import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { dirname, join } from "node:path";
import { test } from "node:test";
import { fileURLToPath } from "node:url";
import { FORHANDSVISNING_FANGAR_INTE, stoppasIForhandsvisning, stoppatSvar } from "./forhandsvisning.ts";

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
  assert.equal(stoppasIForhandsvisning(sida("/forhandsvisning/crm/iris/leads"), url("/forhandsvisning/crm/iris/leads"), init), true);
  assert.equal(stoppasIForhandsvisning(sida("/forhandsvisning/crm/iris/leads"), url("/"), { headers: new Headers({ "next-action": "x" }) }), true);
});

test("sidbyten, typsnitt och andra värdar går som förut", () => {
  const i = sida("/forhandsvisning/crm/oversikt");
  assert.equal(stoppasIForhandsvisning(i, url("/forhandsvisning/crm/bolag?_rsc=1")), false);
  assert.equal(stoppasIForhandsvisning(i, url("/_next/static/chunk.js")), false);
  assert.equal(stoppasIForhandsvisning(i, new URL("https://fonts.googleapis.com/api/x")), false);
  assert.equal(stoppasIForhandsvisning(i, url("/apikarta")), false);
});

test("utanför förhandsvisningen stoppas ingenting", () => {
  for (const s of ["/crm/oversikt", "/dashboard", "/forhandsvisningar", "/"]) {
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
