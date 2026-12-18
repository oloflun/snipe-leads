/**
 * Granskarens rapport och bilder i adminens Felrapporter (planen 2026-12-13, uppgift 2.6).
 * Kör: node --test lib/crm/granskning.test.ts
 *
 * Granskningen kommer ur backenden (`granskning` på ärendet, snajp-support/app/granskare/
 * ytan.py). Här prövas att ett svar i fel form inte ritas, att bara vyer som finns kvar kan
 * hämtas, att adressen till en bild bara bär ärendets och granskningens id, och att
 * panelen vet när rapporten redan står under Rapporten.
 */
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { dirname, join } from "node:path";
import { test } from "node:test";
import { fileURLToPath } from "node:url";
import { GRANSKNINGSVYER, arGranskning, bildvyer, granskningsbildvag, granskningslage, type Granskning } from "./granskning.ts";

const ROT = join(dirname(fileURLToPath(import.meta.url)), "..", "..");

const ARENDE = "00000000-0000-4000-c000-000000000057";
const GRANSKNING: Granskning = {
  id: "00000000-0000-4000-f000-000000000057",
  utfall: "rapport",
  skal: null,
  bilder: ["bred", "telefon"],
  bilder_gallrade: false,
  konsolfel: 1,
  sidfel: 0,
  created_at: "2026-12-14T09:00:00+00:00",
  kategori: "granssnitt",
  slag: "fel",
  visshet: "hog",
  stammer_med_kunden: "ja",
  besked_utan_nasta_steg: false,
  ror: [],
  granskaren_sag: "Knappen är grå på båda bilderna."
};

test("en granskning i backendens form känns igen, och en i fel form ritas inte", () => {
  assert.equal(arGranskning(GRANSKNING), true);
  assert.equal(arGranskning({ ...GRANSKNING, utfall: "overlamning", skal: "fangsten_foll", granskaren_sag: null }), true);
  for (const fel of [null, undefined, "rapport", {}, { ...GRANSKNING, id: 7 }, { ...GRANSKNING, utfall: "gissning" }, { ...GRANSKNING, bilder: "bred" }, { ...GRANSKNING, ror: null }]) {
    assert.equal(arGranskning(fel), false, JSON.stringify(fel));
  }
});

test("bara bilder som finns kvar och har en känd vy kan hämtas, i panelens ordning", () => {
  assert.deepEqual(bildvyer(GRANSKNING), ["bred", "telefon"]);
  assert.deepEqual(bildvyer({ ...GRANSKNING, bilder: ["telefon", "bred"] }), ["bred", "telefon"]);
  assert.deepEqual(bildvyer({ ...GRANSKNING, bilder: ["telefon", "hela", "../bred"] }), ["telefon"]);
  assert.deepEqual(bildvyer({ ...GRANSKNING, bilder: [], bilder_gallrade: true }), []);
  // Ett id som inte är ett uuid ger inga bilder att hämta: adressen byggs aldrig av det.
  assert.deepEqual(bildvyer({ ...GRANSKNING, id: "../../bild" }), []);
});

test("bildens adress bär bara ärendet, granskningen och vyn", () => {
  assert.equal(
    granskningsbildvag(ARENDE, GRANSKNING.id, "telefon"),
    `/plattformsarenden/${ARENDE}/granskningar/${GRANSKNING.id}/bilder/telefon`
  );
  assert.throws(() => granskningsbildvag(ARENDE, "inte-ett-id", "bred"));
  assert.throws(() => granskningsbildvag("a/b", GRANSKNING.id, "bred"));
  assert.throws(() => granskningsbildvag(ARENDE, GRANSKNING.id, "hela" as never));
});

test("vyerna är desamma som backendens", () => {
  const py = readFileSync(join(ROT, "snajp-support", "app", "granskare", "ytan.py"), "utf8");
  const traff = py.match(/^VYER: tuple\[str, \.\.\.\] = \(([^)]*)\)/m);
  assert.ok(traff);
  assert.deepEqual([...traff[1].matchAll(/"([a-z]+)"/g)].map((m) => m[1]), [...GRANSKNINGSVYER]);
});

test("panelen vet om rapporten står under Rapporten, gick att läsa eller saknas", () => {
  assert.equal(granskningslage({ granskning: GRANSKNING }), "rapport");
  assert.equal(granskningslage({ granskning: { ...GRANSKNING, utfall: "overlamning", skal: "fel_form" } }), "lamnade");
  assert.equal(granskningslage({ granskning: null, granskning_kunde_inte_lasas: true }), "olast");
  assert.equal(granskningslage({ granskning: null, granskning_kunde_inte_lasas: false }), null);
  // Ett äldre svar utan fälten ser ut som förut.
  assert.equal(granskningslage({}), null);
  assert.equal(granskningslage({ granskning: { trasig: true } as never }), null);
});
