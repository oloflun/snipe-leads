/**
 * Onboardingen i CRM:ets form (steg 5.17, SK-110 till SK-127, SK-184).
 * Kör: node --test lib/crm/onboarding.test.ts
 *
 * Facit för beteendet: components/auth/OnboardingWizard.tsx och lib/actions/onboarding.ts.
 * Exempeldata är påhittad (domänen .test, orgnr ur dagens platshållare).
 */
import { test } from "node:test";
import assert from "node:assert/strict";

import {
  ONBOARDINGSTEG,
  STEG,
  formateraPostnummer,
  medProtokoll,
  onboardingfel,
  onboardingsvar,
  stegForPaket,
  tillInskickning,
  tomtUtkast,
  valideraSteg,
  type Utkast
} from "./onboarding.ts";

const ifyllt = (extra: Partial<Utkast> = {}): Utkast => ({
  ...tomtUtkast({ namn: "Kim Exempel", epost: "kim@exempel.test", roller: ["VD"], anstallda: [1, 50], rost: "Kort och vänligt." }),
  foretag: "Exempelbolaget AB",
  orgnr: "556824-9022",
  webbplats: "exempel.test",
  produkt: "Utbildning i första hjälpen",
  faktGata: "Exempelgatan 1",
  faktPostnr: "11122",
  faktOrt: "Exempelby",
  bransch: "Utbildning",
  ...extra
});

test("stegen är dagens sex, i dagens ordning", () => {
  assert.deepEqual(STEG, ["foretag", "bransch", "kontakt", "malgrupp", "rost", "paket"]);
  assert.equal(ONBOARDINGSTEG.length, 6);
  assert.equal(ONBOARDINGSTEG[5].namn.sv, "Paket");
});

test("stegen är desamma för varje paket: målgruppen visas alltid, paketet är sist", () => {
  for (const paket of ["support", "leads", "duo"] as const) {
    assert.deepEqual(stegForPaket(paket), STEG);
  }
});

test("förifyllningen: kontots namn och adress, målgruppens standard och röstens utkast; villkoren okryssade, notiser på, Duo valt", () => {
  const u = tomtUtkast({ namn: "Kim Exempel", epost: "kim@exempel.test", roller: ["VD", "Inköpschef"], anstallda: [5, 200], rost: "Utkast" });
  assert.equal(u.kontaktNamn, "Kim Exempel");
  assert.equal(u.kontaktMejl, "kim@exempel.test");
  assert.equal(u.roller, "VD, Inköpschef");
  assert.equal(u.anstMin, "5");
  assert.equal(u.anstMax, "200");
  assert.equal(u.rost, "Utkast");
  assert.equal(u.villkor, false);
  assert.equal(u.notiser, true);
  assert.equal(u.paket, "duo");
  assert.equal(u.testkund, false);
});

test("steg 1: alla fel på en gång, i fältens ordning", () => {
  const { falt } = valideraSteg(0, tomtUtkast({ namn: null, epost: null, roller: [], anstallda: [1, 50], rost: "" }));
  assert.deepEqual(Object.keys(falt), ["foretag", "webbplats", "orgnr", "produkt", "faktGata", "faktPostnr", "faktOrt"]);
});

test("steg 1: webbplats utan protokoll godtas, en adress utan punkt inte", () => {
  assert.deepEqual(valideraSteg(0, ifyllt()).falt, {});
  assert.equal(valideraSteg(0, ifyllt({ webbplats: "exempel" })).falt.webbplats?.sv, "Adressen går inte att läsa. Skriv den som exempel.se.");
  assert.equal(medProtokoll("exempel.test"), "https://exempel.test");
  assert.equal(medProtokoll("http://exempel.test"), "http://exempel.test");
});

test("steg 1: organisationsnumret prövas med kontrollsiffra, på båda språken", () => {
  const fel = valideraSteg(0, ifyllt({ orgnr: "556824-9023" })).falt.orgnr;
  assert.match(fel!.sv, /^Kontrollsiffran stämmer inte/);
  assert.match(fel!.en, /^The check digit does not match/);
  const kort = valideraSteg(0, ifyllt({ orgnr: "55682" })).falt.orgnr;
  assert.match(kort!.sv, /tio siffror/);
  assert.match(kort!.en, /ten digits/);
});

test("steg 1: testarbetsytan hoppar över orgnr och faktureringsadress", () => {
  const { falt } = valideraSteg(0, ifyllt({ testkund: true, orgnr: "", faktGata: "", faktPostnr: "", faktOrt: "" }));
  assert.deepEqual(falt, {});
});

test("steg 1: postnumret ska ha fem siffror och formateras som 411 01", () => {
  assert.equal(valideraSteg(0, ifyllt({ faktPostnr: "4110" })).falt.faktPostnr?.sv, "Postnumret ska ha fem siffror.");
  assert.equal(formateraPostnummer("41101"), "411 01");
  assert.equal(formateraPostnummer("411 01"), "411 01");
  assert.equal(formateraPostnummer("41a"), "41a");
});

test("steg 2: branschen krävs och felet hör till steget, inte ett fält", () => {
  const { falt, allmant } = valideraSteg(1, ifyllt({ bransch: null }));
  assert.deepEqual(falt, {});
  assert.match(allmant!.sv, /Välj den bransch/);
  assert.equal(valideraSteg(1, ifyllt()).allmant, null);
});

test("steg 3: namn och e-post krävs, roll och telefon valideras inte", () => {
  assert.deepEqual(Object.keys(valideraSteg(2, ifyllt({ kontaktNamn: "", kontaktMejl: "kim" })).falt), ["kontaktNamn", "kontaktMejl"]);
  assert.deepEqual(valideraSteg(2, ifyllt({ kontaktRoll: "", kontaktTelefon: "" })).falt, {});
});

test("steg 4: allt valfritt, men heltal och minst högst störst", () => {
  assert.deepEqual(valideraSteg(3, ifyllt({ anstMin: "", anstMax: "" })).falt, {});
  assert.deepEqual(Object.keys(valideraSteg(3, ifyllt({ anstMin: "fem", anstMax: "2,5" })).falt), ["anstMin", "anstMax"]);
  assert.match(valideraSteg(3, ifyllt({ anstMin: "60", anstMax: "10" })).falt.anstMax!.sv, /större än största/);
});

test("steg 5 går alltid vidare; steg 6 kräver att villkoren är kryssade av användaren", () => {
  assert.deepEqual(valideraSteg(4, ifyllt({ rost: "" })).falt, {});
  assert.match(valideraSteg(5, ifyllt()).falt.villkor!.sv, /Kryssa i att ni godkänner villkoren/);
  assert.deepEqual(valideraSteg(5, ifyllt({ villkor: true })).falt, {});
});

test("inskickningen har dagens form: orgnr och adress tomma för en testarbetsyta", () => {
  const riktig = tillInskickning(ifyllt({ villkor: true }));
  assert.equal(riktig.orgnr, "556824-9022");
  assert.deepEqual(riktig.faktureringsadress, { gata: "Exempelgatan 1", postnummer: "11122", ort: "Exempelby" });
  assert.equal(riktig.villkorGodkanda, true);
  assert.equal(riktig.bransch, "Utbildning");
  assert.deepEqual(riktig.malgrupp, { branscher: "", orter: "", undvik: "", roller: "VD", anstalldaMin: "1", anstalldaMax: "50" });
  const test_ = tillInskickning(ifyllt({ testkund: true, villkor: true }));
  assert.equal(test_.orgnr, "");
  assert.equal(test_.faktureringsadress, null);
  assert.equal(test_.testkund, true);
});

test("serverns besked: kända får sitt engelska par, okända står ordagrant", () => {
  assert.match(onboardingsvar("Välj er bransch i listan.").en, /industry/);
  assert.match(onboardingsvar("Fyll i faktureringsadressen. Dit går fakturan efter gratisperioden.").en, /billing address/);
  assert.match(onboardingsvar("Uppgifterna gick inte att spara just nu. Försök igen om en stund. Det du fyllt i ligger kvar.").en, /could not be saved/);
  assert.deepEqual(onboardingsvar("Okänt paket: x."), { sv: "Okänt paket: x.", en: "Okänt paket: x." });
  assert.equal(onboardingfel({ success: false }).sv, "Kunde inte spara. Försök igen.");
});
