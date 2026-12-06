/**
 * Driftens skäl (granskningen av P7/P8-gränssnitten 2026-12-06, M2): en regel för båda.
 * Kunden ser aldrig nyckel, kredit, avstängt eller att en tjänst inte svarade; plattformsadmin ser allt.
 */
import { test } from "node:test";
import assert from "node:assert/strict";
import { DRIFTSKAL, arDriftskal, driftval } from "./drift.ts";
import { JS_LAGE, jsLagetext } from "./saljfakta.ts";
import { STANGT, stangtText } from "./iris/kontaktspar.ts";

const NEUTRAL = { sv: "neutral", en: "neutral" };

test("driftens skäl är desamma i P7 och P8, och ett okänt skäl räknas som drift", () => {
  for (const kod of ["avstangt", "nyckel_saknas", "kredit_slut", "fel", "raknare_fel", "ej_tillganglig"]) assert.ok(DRIFTSKAL.has(kod), kod);
  assert.equal(arDriftskal("tak"), false);
  assert.equal(arDriftskal("tid"), false);
  assert.equal(arDriftskal(null), false);
  assert.deepEqual(driftval("helt_nytt", false, { sv: "x", en: "x" }, NEUTRAL, ["tak"]), NEUTRAL);
  assert.deepEqual(driftval("tak", false, { sv: "tak", en: "limit" }, NEUTRAL, ["tak"]), { sv: "tak", en: "limit" });
  assert.deepEqual(driftval("kredit_slut", true, { sv: "kredit", en: "credit" }, NEUTRAL, ["tak"]), { sv: "kredit", en: "credit" });
});

test("P7: JavaScript-läsningens läge", () => {
  assert.doesNotMatch(jsLagetext("kredit_slut", false)!.sv, /kredit/i);
  assert.deepEqual(jsLagetext("kredit_slut", true), JS_LAGE.kredit_slut);
  assert.deepEqual(jsLagetext("tak", false), JS_LAGE.tak);
});

test("P8: ett stängt steg säger för kunden bara att det inte kördes den här gången", () => {
  for (const skal of ["avstangt", "nyckel_saknas", "kredit_slut", "ej_tillganglig", "okant_skal"]) {
    const t = stangtText({ steg: "sokning", skal }, false);
    assert.equal(t.sv, "Sökning: kördes inte den här gången.", skal);
    assert.equal(t.en, "Search: did not run this time.", skal);
  }
  // Taket, bolagets tak och tiden säger något om kundens körning och står kvar.
  assert.equal(stangtText({ steg: "sokning", skal: "tak" }, false).sv, "Sökning: kördes inte, taket för dygnet nåddes.");
  assert.equal(stangtText({ steg: "kontroll", skal: "tid" }, false).sv, "Kontrollen: kördes inte, tiden räckte inte.");
  // Plattformsadmin ser skälet.
  assert.equal(stangtText({ steg: "sokning", skal: "kredit_slut" }, true).sv, `Sökning: kördes inte, ${STANGT.kredit_slut.sv}.`);
  // Steget js (JavaScript-läsningen) har ett namn.
  assert.equal(stangtText({ steg: "js", skal: "tak_bolag" }, false).sv, "JavaScript-läsningen: kördes inte, taket för bolaget nåddes.");
});
