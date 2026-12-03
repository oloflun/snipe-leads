/**
 * Snabbsöket under Logg › Testkörningar. Kör: node --test "lib/**\/*.test.ts"
 *
 * Det som avgör att sökningen beter sig som dagens Sök bolag: samma kropp och tak, samma
 * väntetider, samma felordning, och att ett sparat jobb bara läses i sin egen arbetsyta
 * och medan backenden har det kvar.
 */
import assert from "node:assert/strict";
import { test } from "node:test";
import {
  SNABBSOK_ANTAL,
  SNABBSOK_LIVSLANGD_MS,
  kontaktetikett,
  lasSparad,
  startkropp,
  tolkaJobb,
  tolkaStart,
  traffText,
  utanKontaktText,
  vantetid
} from "./adminloggsnabbsok.ts";

test("startkroppen är dagens: sok, 12, is_test och raden som must_have", () => {
  assert.deepEqual(startkropp("  byggbolag i Skåne  ", true), { scope: "sok", limit: 12, is_test: true, overrides: { must_have: ["byggbolag i Skåne"] } });
  assert.equal(SNABBSOK_ANTAL, 12);
});

test("raden kapas vid 200 tecken, som fältets maxLength", () => {
  const lang = "a".repeat(250);
  assert.equal(startkropp(lang, true).overrides.must_have[0].length, 200);
});

test("väntetiden är 800 ms de fem första gångerna, sedan 2 s", () => {
  assert.deepEqual([0, 4, 5, 149].map(vantetid), [800, 800, 2000, 2000]);
});

test("starten ger jobbets id", () => {
  assert.deepEqual(tolkaStart(202, true, { jobs: [{ job_id: "j1" }], fase: "soker" }), { jobbId: "j1" });
});

test("starten utan jobb faller, med FastAPI:s text före proxyns och statusen sist", () => {
  assert.deepEqual(tolkaStart(422, false, { detail: "Lägg till en målgrupp först." }), { fel: { sv: "Lägg till en målgrupp först.", en: "Lägg till en målgrupp först." } });
  assert.deepEqual(tolkaStart(500, false, { error: "Backend svarar inte." }), { fel: { sv: "Backend svarar inte.", en: "Backend svarar inte." } });
  assert.deepEqual(tolkaStart(502, false, null), { fel: { sv: "Kunde inte starta sökningen (502).", en: "Could not start the search (502)." } });
  assert.deepEqual(tolkaStart(202, true, { jobs: [] }), { fel: { sv: "Kunde inte starta sökningen (202).", en: "Could not start the search (202)." } });
});

test("proxyns läsroll och kundbesökets text får sina två språk", () => {
  const lasroll = tolkaStart(403, false, { error: "Du har läsbehörighet.", kod: "lasroll" });
  assert.ok("fel" in lasroll && lasroll.fel.en.startsWith("You have read access"));
  assert.deepEqual(tolkaStart(403, false, { detail: { code: "impersonation_no_send", message: "Not while visiting.", meddelande: "Inte under kundbesök." } }), {
    fel: { sv: "Inte under kundbesök.", en: "Not while visiting." }
  });
});

test("jobbet: pågår, klart, fallet med och utan text, och borta", () => {
  assert.deepEqual(tolkaJobb(200, { status: "processing", result: null }), { lage: "pagar" });
  assert.deepEqual(tolkaJobb(200, { status: "completed", result: { prospects: [], utan_kontakt: 2 } }), { lage: "klar", resultat: { prospects: [], utan_kontakt: 2 } });
  assert.deepEqual(tolkaJobb(200, { status: "failed", error: "Gemini svarade inte." }), { lage: "fel", fel: { sv: "Gemini svarade inte.", en: "Gemini svarade inte." } });
  assert.deepEqual(tolkaJobb(200, { status: "failed" }), { lage: "fel", fel: { sv: "Sökningen misslyckades.", en: "The search failed." } });
  assert.deepEqual(tolkaJobb(404, { detail: "Jobbet finns inte." }), { lage: "borta" });
  assert.deepEqual(tolkaJobb(200, null), { lage: "pagar" });
});

test("kontaktnivån i ord, och okända som de står", () => {
  assert.equal(kontaktetikett("named_role_match")?.sv, "Namngiven beslutsfattare");
  assert.deepEqual(kontaktetikett("ny_niva"), { sv: "ny_niva", en: "ny_niva" });
  assert.equal(kontaktetikett(null), null);
});

test("ental och flertal på båda språken", () => {
  assert.match(utanKontaktText(1).sv, /^1 träff utan/);
  assert.match(utanKontaktText(3).en, /^3 hits without a contact route are/);
  assert.equal(traffText(1).en, "1 company with a contact route.");
  assert.equal(traffText(0).sv, "0 bolag med kontaktväg.");
});

test("en sparad sökning läses bara i sin arbetsyta och medan backenden har jobbet", () => {
  const nu = 10_000_000;
  const sparad = JSON.stringify({ jobbId: "j1", fraga: "byggbolag", yta: "egen", startad: nu - 60_000 });
  assert.deepEqual(lasSparad(sparad, "egen", nu), { jobbId: "j1", fraga: "byggbolag", yta: "egen", startad: nu - 60_000 });
  assert.equal(lasSparad(sparad, "exempelbolaget", nu), null);
  assert.equal(lasSparad(JSON.stringify({ jobbId: "j1", fraga: "x", yta: "egen", startad: nu - SNABBSOK_LIVSLANGD_MS - 1 }), "egen", nu), null);
  assert.equal(lasSparad("{inte json", "egen", nu), null);
  assert.equal(lasSparad(null, "egen", nu), null);
});
