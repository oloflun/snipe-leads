/**
 * Bolagets händelser i leadpanelen (P9, migration 204; lib/crm/iris/handelser.ts).
 */
import assert from "node:assert/strict";
import { test } from "node:test";
import { HANDELSEKALLA, HANDELSETYP, handelser } from "./handelser.ts";

const ANNONS = { typ: "platsannons", rubrik: "Säljare till Umeå", datum: "2026-12-01", adress: "https://arbetsformedlingen.se/platsbanken/annonser/1", kalla: "jobtech" };

test("utan händelser visar panelen inget avsnitt", () => {
  assert.deepEqual(handelser({}), []);
  assert.deepEqual(handelser({ handelser: null }), []);
  assert.deepEqual(handelser({ handelser: "inte en lista" as unknown as [] }), []);
});

test("en händelse bär typ, rubrik, datum, länk och källa på båda språken", () => {
  const [h] = handelser({ handelser: [ANNONS] });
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
  for (const k of ["jobtech", "mynewsdesk", "nyhetssokning", "apify"]) assert.ok(HANDELSEKALLA[k].sv && HANDELSEKALLA[k].en);
  assert.notEqual(HANDELSETYP.pressmeddelande.sv, HANDELSETYP.pressmeddelande.en);
  assert.notEqual(HANDELSEKALLA.nyhetssokning.sv, HANDELSEKALLA.nyhetssokning.en);
});

test("bara adresser som går att öppna säkert blir länkar, och högst fem visas", () => {
  const farliga = ["javascript:alert(1)", "data:text/html,x", "", "arbetsformedlingen.se/utan-schema"];
  assert.deepEqual(handelser({ handelser: farliga.map((adress) => ({ ...ANNONS, adress })) }), []);
  assert.deepEqual(handelser({ handelser: [{ ...ANNONS, rubrik: "" }] }), []);
  const sju = Array.from({ length: 7 }, (_, i) => ({ ...ANNONS, adress: `https://exempel.test/${i}` }));
  assert.equal(handelser({ handelser: sju }).length, 5);
});

test("en okänd typ eller källa visas som den är", () => {
  const [h] = handelser({ handelser: [{ ...ANNONS, typ: "annat", kalla: "annan" }] });
  assert.deepEqual(h.typ, { sv: "annat", en: "annat" });
  assert.deepEqual(h.kalla, { sv: "annan", en: "annan" });
});
