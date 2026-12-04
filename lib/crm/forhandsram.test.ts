/**
 * Förhandsvisningen för kunden (planen 2026-12-04, del L steg L8): vitlistan, ursprungsprövningen
 * åt båda hållen och att en skrivning stoppas.
 *
 * Kör: node --test lib/crm/forhandsram.test.ts
 */
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { test } from "node:test";
import {
  MEDDELANDE_FRAGA,
  MEDDELANDE_SVAR,
  RAMENS_SANDLADA,
  besvara,
  forhandsursprung,
  kaPa,
  provaLasning,
  provaUrsprung,
  skapaRamklient,
  type Fraga,
  type Meddelande,
  type Svar
} from "./forhandsram.ts";

const APP = "https://app.snajp.example";
const FORHAND = "https://web-ka-f0046.up.railway.app";
const MONSTER = "https://web-ka-[a-z0-9-]+\\.up\\.railway\\.app";
const UUID = "00000000-0000-4000-8000-000000000046";

test("vitlistan: bara läsningar av vyernas vägar", () => {
  assert.deepEqual(provaLasning("GET", "/api/crm/oversikt", APP), { ok: true, vag: "/api/crm/oversikt" });
  assert.deepEqual(provaLasning(undefined, `/api/crm/v1/companies/${UUID}/timeline?limit=1`, APP), { ok: true, vag: `/api/crm/v1/companies/${UUID}/timeline?limit=1` });
  assert.equal(provaLasning("GET", "/api/snajp-support/kalender?fran=2026-12-07&till=2026-12-13", APP).ok, true);
  assert.equal(provaLasning("GET", `/api/snajp-support/leads/korningar/${UUID}`, APP).ok, true);
  // Utanför listan: nycklar, adminens vägar, hjälpen och allt okänt.
  for (const vag of ["/api/crm/nycklar", "/api/admin/tenants", "/api/snajp-support/hjalp/arenden", "/api/crm/v1/companies/export", "/dashboard"]) {
    assert.deepEqual(provaLasning("GET", vag, APP), { ok: false, skal: "inte_vitlistad" }, vag);
  }
});

test("en väg som försöker ta sig ut ur listan eller till en annan värd nekas", () => {
  for (const vag of [
    "/api/crm/v1/companies/../nycklar",
    "/api/crm/v1/companies/%2e%2e/nycklar",
    "/api/crm/v1/companies%2Fx",
    "//evil.example/api/crm/oversikt",
    "https://evil.example/api/crm/oversikt",
    "https://user:pw@app.snajp.example/api/crm/oversikt",
    "/api\\crm\\oversikt"
  ]) {
    assert.equal(provaLasning("GET", vag, APP).ok, false, vag);
  }
});

test("en skrivning stoppas oavsett väg", () => {
  for (const metod of ["POST", "put", "PATCH", "DELETE"]) {
    assert.deepEqual(provaLasning(metod, "/api/crm/oversikt", APP), { ok: false, skal: "skrivning" });
  }
});

test("förhandsmiljöns ursprung: https, mönstret och aldrig appens eget", () => {
  assert.equal(forhandsursprung(`${FORHAND}/forhandsvisning/crm/oversikt`, MONSTER, APP), FORHAND);
  assert.equal(forhandsursprung("http://web-ka-f0046.up.railway.app/", MONSTER, APP), null);
  assert.equal(forhandsursprung("https://web-ka-f0046.up.railway.app.evil.example/", MONSTER, APP), null, "mönstret gäller hela ursprunget");
  assert.equal(forhandsursprung("https://web-development-6c85.up.railway.app/", MONSTER, APP), null);
  assert.equal(forhandsursprung(`${APP}/x`, "https://app\\.snajp\\.example", APP), null, "aldrig appens eget ursprung");
  assert.equal(forhandsursprung(`${FORHAND}/`, undefined, APP), null, "utan mönster ingen ram");
  assert.equal(provaUrsprung("null", "null"), false);
  assert.equal(provaUrsprung(FORHAND, FORHAND), true);
});

function appen(las = async (vag: string) => ({ status: 200, kropp: JSON.stringify({ vag }) })) {
  const fonster = { namn: "ramens fönster" };
  const svar: { svar: Svar; mal: string }[] = [];
  const lasta: string[] = [];
  const ram = {
    fonster,
    ursprung: FORHAND,
    appensUrsprung: APP,
    las: async (vag: string) => {
      lasta.push(vag);
      return las(vag);
    },
    svara: (s: Svar, mal: string) => void svar.push({ svar: s, mal })
  };
  const fraga = (data: Partial<Fraga>, e: Partial<Meddelande> = {}) =>
    besvara({ origin: FORHAND, source: fonster, data: { typ: MEDDELANDE_FRAGA, id: "a1", metod: "GET", vag: "/api/crm/oversikt", ...data }, ...e }, ram);
  return { fonster, svar, lasta, fraga };
}

test("appen svarar bara ramens fönster från dess ursprung, och aldrig till *", async () => {
  const a = appen();
  assert.equal(await a.fraga({}, { origin: "https://evil.example" }), "ignorerad");
  assert.equal(await a.fraga({}, { source: { annat: true } }), "ignorerad");
  assert.equal(await a.fraga({ typ: "annat" as typeof MEDDELANDE_FRAGA }), "ignorerad");
  assert.equal(a.lasta.length, 0);
  assert.equal(await a.fraga({}), "besvarad");
  assert.deepEqual(a.lasta, ["/api/crm/oversikt"]);
  assert.equal(a.svar[0].mal, FORHAND);
  assert.equal(a.svar[0].svar.typ, MEDDELANDE_SVAR);
});

test("appen läser aldrig en skrivning eller en väg utanför listan", async () => {
  const a = appen();
  assert.equal(await a.fraga({ metod: "POST" }), "nekad");
  assert.equal(await a.fraga({ vag: "/api/crm/nycklar" }), "nekad");
  assert.equal(a.lasta.length, 0, "inget lästes");
  assert.equal(a.svar[0].svar.status, 403);
  assert.equal(JSON.parse(a.svar[0].svar.kropp).detail, "Sparas inte i förhandsvisningen.");
  assert.equal(a.svar[1].svar.status, 404);
});

test("förhandsvisningen stoppar en skrivning själv och tar bara emot svar från appen", async () => {
  const foralder = {
    skickat: [] as { data: Fraga; mal: string }[],
    postMessage(data: Fraga, mal: string) {
      this.skickat.push({ data, mal });
    }
  };
  let lyssnare: ((e: Meddelande) => void) | null = null;
  const klient = skapaRamklient({
    appensUrsprung: APP,
    foralder,
    lyssna: (fn) => {
      lyssnare = fn;
      return () => {
        lyssnare = null;
      };
    },
    nyttId: () => "id-1",
    vantetid: 1000
  });

  const skrivning = await klient.fraga(new URL(`${FORHAND}/api/crm/v1/companies`), { method: "POST" });
  assert.equal(skrivning.status, 403);
  assert.equal(JSON.parse(await skrivning.text()).detail, "Sparas inte i förhandsvisningen.");
  assert.equal(foralder.skickat.length, 0, "en skrivning lämnar aldrig förhandsvisningen");

  const lasning = klient.fraga(new URL(`${FORHAND}/api/crm/oversikt`));
  assert.deepEqual(foralder.skickat[0], { data: { typ: MEDDELANDE_FRAGA, id: "id-1", metod: "GET", vag: "/api/crm/oversikt" }, mal: APP });
  // Fel ursprung, fel fönster och fel id tas inte emot.
  lyssnare!({ origin: "https://evil.example", source: foralder, data: { typ: MEDDELANDE_SVAR, id: "id-1", status: 200, kropp: "{\"falskt\":true}" } });
  lyssnare!({ origin: APP, source: {}, data: { typ: MEDDELANDE_SVAR, id: "id-1", status: 200, kropp: "{\"falskt\":true}" } });
  lyssnare!({ origin: APP, source: foralder, data: { typ: MEDDELANDE_SVAR, id: "id-2", status: 200, kropp: "{\"falskt\":true}" } });
  lyssnare!({ origin: APP, source: foralder, data: { typ: MEDDELANDE_SVAR, id: "id-1", status: 200, kropp: "{\"bolag\":{\"alla\":3}}" } });
  const svar = await lasning;
  assert.deepEqual(JSON.parse(await svar.text()), { bolag: { alla: 3 } });
  assert.equal(lyssnare, null, "lyssnaren tas bort efter svaret");
});

test("brytaren och ramens sandlåda", () => {
  assert.equal(kaPa(undefined), false);
  assert.equal(kaPa("0"), false);
  assert.equal(kaPa("1"), true);
  assert.equal(RAMENS_SANDLADA.split(" ").sort().join(" "), "allow-same-origin allow-scripts");
  const ram = readFileSync(new URL("../../components/snajp/KaForhandsram.tsx", import.meta.url), "utf8");
  assert.match(ram, /sandbox=\{RAMENS_SANDLADA\}/);
  assert.doesNotMatch(ram, /allow-top-navigation|allow-popups|allow-forms/);
  assert.doesNotMatch(ram, /postMessage\([^)]*["']\*["']/, "aldrig till *");
});
