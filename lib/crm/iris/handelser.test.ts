/**
 * Bolagets händelser i leadpanelen (P9, migration 204; lib/crm/iris/handelser.ts).
 */
import assert from "node:assert/strict";
import { test } from "node:test";
import { HANDELSEKALLA, HANDELSETYP, HANDELSETYP_KORT, UTFALLSTEXT, hamtningen, handelser, registrerbarDoman } from "./handelser.ts";

const ANNONS = { typ: "platsannons", rubrik: "Säljare till Umeå", datum: "2026-12-01", adress: "https://arbetsformedlingen.se/platsbanken/annonser/1", kalla: "jobtech" };

test("utan händelser visar panelen inget avsnitt", () => {
  assert.deepEqual(handelser({}), []);
  assert.deepEqual(handelser({ handelser: null }), []);
  assert.deepEqual(handelser({ handelser: "inte en lista" as unknown as [] }), []);
});

test("en händelse bär typ, rubrik, datum, länk och källa på båda språken", () => {
  const [h] = handelser({ handelser: [ANNONS] }, new Date("2026-12-06T12:00:00Z"));
  assert.equal(h.slag, "platsannons");
  assert.deepEqual(h.typ, { sv: "Platsannons", en: "Job ad" });
  assert.equal(h.rubrik, "Säljare till Umeå");
  assert.equal(h.datum, "2026-12-01");
  assert.equal(h.adress, ANNONS.adress);
  assert.deepEqual(h.kalla, { sv: "Platsbanken", en: "Platsbanken" });
  assert.equal(h.doman, "arbetsformedlingen.se");
});

test("varje typ och källa har text på båda språken, och de skiljer sig där orden gör det", () => {
  for (const t of ["platsannons", "pressmeddelande", "nyhet", "linkedin"]) assert.ok(HANDELSETYP[t].sv && HANDELSETYP[t].en);
  for (const k of ["jobtech", "mynewsdesk", "pressflode", "nyhetssokning", "apify"]) assert.ok(HANDELSEKALLA[k].sv && HANDELSEKALLA[k].en);
  assert.notEqual(HANDELSETYP.pressmeddelande.sv, HANDELSETYP.pressmeddelande.en);
  assert.notEqual(HANDELSEKALLA.nyhetssokning.sv, HANDELSEKALLA.nyhetssokning.en);
});

test("bara adresser som går att öppna säkert blir länkar, och högst fem visas", () => {
  const farliga = ["javascript:alert(1)", "data:text/html,x", "", "arbetsformedlingen.se/utan-schema"];
  assert.deepEqual(handelser({ handelser: farliga.map((adress) => ({ ...ANNONS, adress })) }), []);
  assert.deepEqual(handelser({ handelser: [{ ...ANNONS, rubrik: "" }] }), []);
  const sju = Array.from({ length: 7 }, (_, i) => ({ ...ANNONS, adress: `https://exempel.test/${i}` }));
  assert.equal(handelser({ handelser: sju }, new Date("2026-12-06T12:00:00Z")).length, 5);
});

test("en okänd typ eller källa visas som den är", () => {
  const [h] = handelser({ handelser: [{ ...ANNONS, typ: "annat", kalla: "annan" }] });
  assert.deepEqual(h.typ, { sv: "annat", en: "annat" });
  assert.deepEqual(h.kalla, { sv: "annan", en: "annan" });
});

const IDAG = new Date("2026-12-06T12:00:00Z");

test("domänen är den registrerbara, så att en främmande värd aldrig ser ut som källan (S6)", () => {
  const [h] = handelser({ handelser: [{ ...ANNONS, adress: "https://arbetsformedlingen.se.nyheter-idag.example/a/1" }] }, IDAG);
  assert.equal(h.doman, "nyheter-idag.example");
  assert.equal(h.vard, "arbetsformedlingen.se.nyheter-idag.example");
  assert.equal(registrerbarDoman("www.bbc.co.uk"), "bbc.co.uk");
  assert.equal(registrerbarDoman("nyheter.vk.se"), "vk.se");
  assert.equal(registrerbarDoman("vk.se"), "vk.se");
});

test("ingen händelse äldre än 180 dagar och inga dubbletter av samma adress (S5, småsak 8)", () => {
  const gammal = { ...ANNONS, datum: "2019-01-01", adress: "https://exempel.test/1" };
  assert.deepEqual(handelser({ handelser: [gammal] }, IDAG), []);
  const dubbel = handelser({ handelser: [ANNONS, { ...ANNONS, rubrik: "Samma adress igen" }] }, IDAG);
  assert.equal(dubbel.length, 1);
  assert.equal(handelser({ handelser: [{ ...ANNONS, datum: null }] }, IDAG).length, 1);
});

test("etikettkolumnen får ett kort ord för typen (S7)", () => {
  for (const t of ["platsannons", "pressmeddelande", "nyhet", "linkedin"]) {
    assert.ok(HANDELSETYP_KORT[t].sv.length <= 8 && HANDELSETYP_KORT[t].en.length <= 8, t);
  }
  assert.equal(HANDELSEKALLA.pressflode.en, "Press feed");
});

const UTFALL = {
  hamtad_at: "2026-12-05T08:00:00+00:00",
  kallor: [
    { kalla: "jobtech", utfall: "inga" },
    { kalla: "mynewsdesk", utfall: "fel" },
    { kalla: "nyhetssokning", utfall: "avstangt" },
    { kalla: "apify", utfall: "kredit_slut", cache: true },
  ],
};

test("kunden ser bara när händelserna hämtades och att en källa inte gick att läsa (S5)", () => {
  assert.deepEqual(hamtningen({}, false), { hamtad: false, datum: null, ofullstandig: false, kallor: [] });
  const kund = hamtningen({ handelser_utfall: UTFALL }, false);
  assert.equal(kund.hamtad, true);
  assert.equal(kund.datum, UTFALL.hamtad_at);
  assert.equal(kund.ofullstandig, true);
  assert.deepEqual(kund.kallor, []);
  // Avstängd är ett val, inte en källa som inte gick att läsa.
  assert.equal(hamtningen({ handelser_utfall: { hamtad_at: UTFALL.hamtad_at, kallor: [{ kalla: "nyhetssokning", utfall: "avstangt" }] } }, false).ofullstandig, false);
});

test("plattformsadmin ser skälet källa för källa, på båda språken", () => {
  const admin = hamtningen({ handelser_utfall: UTFALL }, true);
  assert.deepEqual(admin.kallor.map((k) => k.text.sv), ["inget hittat", "tjänsten svarade inte", "avstängd", "krediten är slut"]);
  assert.deepEqual(admin.kallor.map((k) => k.namn.en), ["Platsbanken", "Mynewsdesk", "News search", "LinkedIn via Apify"]);
  assert.equal(admin.kallor[3].cache, true);
  for (const k of Object.keys(UTFALLSTEXT)) assert.ok(UTFALLSTEXT[k].sv && UTFALLSTEXT[k].en, k);
  // Ett okänt skäl visas som koden för admin, aldrig rått för kunden (driftval).
  const okant = hamtningen({ handelser_utfall: { kallor: [{ kalla: "jobtech", utfall: "nytt_skal" }] } }, true);
  assert.deepEqual(okant.kallor[0].text, { sv: "nytt_skal", en: "nytt_skal" });
});
