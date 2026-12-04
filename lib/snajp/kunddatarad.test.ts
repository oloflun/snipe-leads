/**
 * Onboardingens rad till kundregistret. Kör: node --test "lib/**\/*.test.ts"
 *
 * P1 Redo att skicka: företagsadressen fylldes aldrig vid uppstarten, så foten
 * saknade den tills någon på Snajp skrev in den i adminens kundregister.
 */
import { test } from "node:test";
import assert from "node:assert/strict";

import { kunddataRad } from "./kunddatarad.ts";

test("faktureringsadressen blir också företagsadress", () => {
  assert.deepEqual(kunddataRad({ orgnr: "556824-9022", faktureringsadress: "Storgatan 1, 11122 Stockholm" }), {
    orgnr: "556824-9022",
    faktureringsadress: "Storgatan 1, 11122 Stockholm",
    foretagsadress: "Storgatan 1, 11122 Stockholm"
  });
});

test("tomma fält skickas inte, så att inget nollställs", () => {
  assert.deepEqual(kunddataRad({ orgnr: "  ", faktureringsadress: null }), {});
  assert.deepEqual(kunddataRad({ orgnr: "556824-9022" }), { orgnr: "556824-9022" });
});
