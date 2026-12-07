/**
 * Testkundens läge i webben (lib/snajp/testlage.ts). Kör: node --test "lib/**\/*.test.ts"
 */
import { test } from "node:test";
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import {
  arDeladTestkund,
  arOmkorning,
  arTestkundSlug,
  produkttextEfterLyft,
  slutForOmkorning,
  testlageKod,
  testlageTak,
  valideraProvperiod,
  webbplatsUrProdukttext
} from "./testlage.ts";

const ADRESS = { gata: "Storgatan 1", postnummer: "41101", ort: "Göteborg" };

test("ett giltigt organisationsnummer och en hel adress går igenom, formaterade", () => {
  const svar = valideraProvperiod({ orgnr: "5568249022", faktureringsadress: ADRESS });
  assert.deepEqual(svar, { ok: true, varde: { orgnr: "556824-9022", faktureringsadress: "Storgatan 1, 411 01 Göteborg" } });
});

test("samma nej som onboardingen: fel kontrollsiffra, saknad adress, fel postnummer", () => {
  const orgnr = valideraProvperiod({ orgnr: "556824-9023", faktureringsadress: ADRESS });
  assert.equal(orgnr.ok, false);
  const adress = valideraProvperiod({ orgnr: "556824-9022", faktureringsadress: { ...ADRESS, ort: " " } });
  assert.equal(adress.ok, false);
  if (!adress.ok) assert.match(adress.fel.sv, /faktureringsadressen/);
  const postnr = valideraProvperiod({ orgnr: "556824-9022", faktureringsadress: { ...ADRESS, postnummer: "abc" } });
  assert.equal(postnr.ok, false);
  if (!postnr.ok) assert.equal(postnr.fel.sv, "Postnumret ska ha fem siffror.");
});

test("testmärkningens orgnr-rad byts, adressen läggs till, och en ny körning ändrar inget", () => {
  const fore = [
    "Vårt företag: Exempel AB",
    "Organisationsnummer: — (TESTARBETSYTA, inget riktigt bolag)",
    "Webbplats: https://exempel.se"
  ].join("\n");
  const varde = { orgnr: "556824-9022", faktureringsadress: "Storgatan 1, 411 01 Göteborg" };
  const efter = produkttextEfterLyft(fore, varde);
  assert.equal(
    efter,
    [
      "Vårt företag: Exempel AB",
      "Organisationsnummer: 556824-9022",
      "Webbplats: https://exempel.se",
      "Faktureringsadress: Storgatan 1, 411 01 Göteborg"
    ].join("\n")
  );
  assert.equal(produkttextEfterLyft(efter, varde), efter);
  assert.doesNotMatch(efter, /TESTARBETSYTA/);
});

test("felkoden läses ur både leads-formen (kod) och CRM-formen (code)", () => {
  assert.equal(testlageKod({ kod: "testlage", message: "x" }), "testlage");
  assert.equal(testlageKod({ code: "testlage_max" }), "testlage_max");
  assert.equal(testlageKod({ kod: "testlage_dagstak" }), "testlage_dagstak");
  assert.equal(testlageKod({ kod: "dagstak_natt" }), null);
  assert.equal(testlageKod("testlage"), null);
  assert.equal(testlageKod(null), null);
});

test("supportens felkod och dagstakets tak läses, och okända värden ger null", () => {
  assert.equal(testlageKod({ kod: "testlage_meddelanden", max_meddelanden: 5 }), "testlage_meddelanden");
  assert.equal(testlageTak({ kod: "testlage_dagstak", tak: "arenden" }), "arenden");
  assert.equal(testlageTak({ kod: "testlage_dagstak", tak: "korningar" }), "korningar");
  assert.equal(testlageTak({ kod: "testlage_dagstak", tak: 10 }), null);
  assert.equal(testlageTak(null), null);
});

test("omkörningen: tomma uppgifter är en omkörning, ett enda ifyllt fält är det inte", () => {
  assert.equal(arOmkorning({ orgnr: "", faktureringsadress: { gata: "", postnummer: "", ort: "" } }), true);
  assert.equal(arOmkorning({ orgnr: "  ", faktureringsadress: { gata: " ", postnummer: "", ort: "" } }), true);
  assert.equal(arOmkorning({ orgnr: "5568249022", faktureringsadress: { gata: "", postnummer: "", ort: "" } }), false);
  assert.equal(arOmkorning({ orgnr: "", faktureringsadress: ADRESS }), false);
});

test("omkörningen kräver att backenden redan startat provperioden, med ett datum", () => {
  assert.equal(slutForOmkorning({ lyft: "provperiod", provperiod_slut: "2027-02-03" }), "2027-02-03");
  assert.equal(slutForOmkorning({ lyft: "undantag", provperiod_slut: null }), null);
  assert.equal(slutForOmkorning({ lyft: null, provperiod_slut: null }), null);
  assert.equal(slutForOmkorning({ lyft: "provperiod", provperiod_slut: null }), null);
  assert.equal(slutForOmkorning({ lyft: "provperiod", provperiod_slut: "3 feb" }), null);
  assert.equal(slutForOmkorning(null), null);
});

test("den delade testkunden är testkund men kan inte lyftas; prefixet utan bindestreck i övrigt är vanligt", () => {
  assert.equal(arTestkundSlug("testkund"), true);
  assert.equal(arDeladTestkund("testkund"), true);
  assert.equal(arTestkundSlug("testkund-ab12cd34"), true);
  assert.equal(arDeladTestkund("testkund-ab12cd34"), false);
  assert.equal(arTestkundSlug("testkunden"), false);
  assert.equal(arTestkundSlug("kund-ab12cd34"), false);
  assert.equal(arTestkundSlug(null), false);
});

// Granskningen 2026-12-05 (P1 rättning 5): en kund som började med Testa först fick aldrig
// policysökningen. Uppstarten hoppar över den för testarbetsytor, och provperiodens start körde
// den inte heller, så varje mejl till en namngiven person stoppades tills länken fyllts i för hand.
test("webbplatsen läses ur affärskontextens rad", () => {
  const rader = (...r: string[]) => r.join(String.fromCharCode(10));
  const produkt = rader("Vårt företag: Exempel AB", "Organisationsnummer: 556824-9022", "Webbplats: https://exempel.test", "Vår egen bransch: Bygg");
  assert.equal(webbplatsUrProdukttext(produkt), "https://exempel.test");
  assert.equal(webbplatsUrProdukttext(rader("Webbplats:   exempel.test  ", "Vad vi säljer: x")), "exempel.test");
  // Raden som saknas, är tom eller bara nämns i löptext ger ingen webbplats.
  assert.equal(webbplatsUrProdukttext("Vårt företag: Exempel AB"), null);
  assert.equal(webbplatsUrProdukttext(rader("Webbplats: ", "Vad vi säljer: x")), null);
  assert.equal(webbplatsUrProdukttext("Vad vi säljer: Webbplats: annan.test"), null);
  assert.equal(webbplatsUrProdukttext(""), null);
  assert.equal(webbplatsUrProdukttext(null), null);
});

test("provperiodens start söker policylänken, efter lyftet och också vid omkörningen", () => {
  const kod = readFileSync(new URL("../actions/testlage.ts", import.meta.url), "utf8");
  const lyft = kod.indexOf("/testlage/provperiod");
  const steg4 = kod.lastIndexOf("starta_provperiod_for_testarbetsyta");
  const sok = kod.lastIndexOf("await sokPolicylank(");
  assert.ok(lyft > 0 && steg4 > lyft && sok > steg4, "sökningen ska stå efter lyftet och arbetsytans provperiod");
  // Två anrop: omkörningen (Slutför) och den vanliga vägen.
  assert.equal(kod.split("await sokPolicylank(").length - 1, 2);
  assert.match(kod, /hittaPolicylank\(nyckel, webbplats\)/);
  assert.match(kod, /webbplatsUrProdukttext\(/);
  assert.match(kod, /tenant_api_key_for_current_workspace\(\)/);
});
