/**
 * Onboardingens rad till kundregistret. Kör: node --test "lib/**\/*.test.ts"
 *
 * P1 Redo att skicka: företagsadressen fylldes aldrig vid uppstarten, så foten
 * saknade den tills någon på Snajp skrev in den i adminens kundregister.
 */
import { test } from "node:test";
import assert from "node:assert/strict";

import { readFileSync } from "node:fs";

import { foretagsadressUrKunddata, kunddataRad } from "./kunddatarad.ts";

test("faktureringsadressen blir också företagsadress när kunden inte har någon", () => {
  for (const tom of [null, "", "   "]) {
    assert.deepEqual(kunddataRad({ orgnr: "556824-9022", faktureringsadress: "Storgatan 1, 11122 Stockholm" }, tom), {
      orgnr: "556824-9022",
      faktureringsadress: "Storgatan 1, 11122 Stockholm",
      foretagsadress: "Storgatan 1, 11122 Stockholm"
    });
  }
});

test("tomma fält skickas inte, så att inget nollställs", () => {
  assert.deepEqual(kunddataRad({ orgnr: "  ", faktureringsadress: null }, null), {});
  assert.deepEqual(kunddataRad({ orgnr: "556824-9022" }, null), { orgnr: "556824-9022" });
});

// Granskningen 2026-12-05 (P1 rättning 4): provperiodens start skrev fakturaadressen över den
// postadress kunden själv satt under Inställningar › Företaget, och foten bytte adress.
test("en postadress kunden redan har skrivs aldrig över", () => {
  const rad = kunddataRad({ orgnr: "556824-9022", faktureringsadress: "Fakturagatan 9, 111 22 Stockholm" }, "Besöksvägen 1, 123 45 Exempelstad");
  assert.deepEqual(rad, { orgnr: "556824-9022", faktureringsadress: "Fakturagatan 9, 111 22 Stockholm" });
});

test("går registret inte att läsa skrivs ingen företagsadress", () => {
  // undefined = okänt. Hellre en fot utan adress än en överskriven.
  const rad = kunddataRad({ faktureringsadress: "Fakturagatan 9, 111 22 Stockholm" }, undefined);
  assert.deepEqual(rad, { faktureringsadress: "Fakturagatan 9, 111 22 Stockholm" });
});

test("företagsadressen läses ur adminvägens svar", () => {
  assert.equal(foretagsadressUrKunddata({ kunddata: { falt: { foretagsadress: { varde: "Besöksvägen 1", kalla: "manuell" } } } }), "Besöksvägen 1");
  assert.equal(foretagsadressUrKunddata({ kunddata: { falt: { foretagsadress: { varde: null, kalla: null } } } }), null);
  assert.equal(foretagsadressUrKunddata({ kunddata: { falt: {} } }), null);
  // Ett svar utan den väntade formen är okänt, inte tomt.
  assert.equal(foretagsadressUrKunddata(null), undefined);
  assert.equal(foretagsadressUrKunddata({}), undefined);
});

test("kundregistret läser den befintliga adressen innan det skriver", () => {
  const kod = readFileSync(new URL("./kundregister.ts", import.meta.url), "utf8");
  const las = kod.indexOf('{ method: "GET" }', kod.indexOf("/kunddata`"));
  const skriv = kod.indexOf('method: "PUT"');
  assert.ok(las > 0 && skriv > las, "GET av kunddata ska stå före PUT");
  assert.match(kod, /kunddataRad\(uppgifter, befintligAdress\)/);
});
