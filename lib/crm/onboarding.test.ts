/**
 * Onboardingen i CRM:ets form (steg 5.17).
 * Kör: node --test lib/crm/onboarding.test.ts
 */
import { test } from "node:test";
import assert from "node:assert/strict";

import {
  FALTORDNING,
  ONBOARDINGTEXT,
  SISTA_STEGET,
  STEGEN,
  arWebbadress,
  branschval,
  formateraPostnummer,
  inskickning,
  medProtokoll,
  orgnrVidBlur,
  startvarden,
  valideraSteg,
  type Onboardingvarden
} from "./onboarding.ts";

const grund = startvarden({
  epost: "kim@exempel.test",
  namn: "Kim Exempel",
  roller: ["VD", "Inköpschef"],
  anstallda: [1, 49],
  rost: "Vi skriver kort."
});

const ifyllt: Onboardingvarden = {
  ...grund,
  foretag: "Exempelbolaget AB",
  orgnr: "556824-9022",
  webbplats: "exempelbolaget.test",
  produkt: "Utbildning",
  faktGata: "Exempelgatan 1",
  faktPostnr: "11122",
  faktOrt: "Exempelstad",
  bransch: "Utbildning",
  villkor: true
};

test("sex steg, och startvärdena är dagens förifyllning", () => {
  assert.equal(STEGEN.length, 6);
  assert.equal(SISTA_STEGET, 5);
  assert.equal(grund.kontaktMejl, "kim@exempel.test");
  assert.equal(grund.kontaktNamn, "Kim Exempel");
  assert.equal(grund.roller, "VD, Inköpschef");
  assert.equal(grund.anstMin, "1");
  assert.equal(grund.anstMax, "49");
  assert.equal(grund.paket, "duo");
  assert.equal(grund.notiser, true);
  assert.equal(grund.villkor, false);
});

test("steg 1: alla fel på en gång, och testarbetsytan hoppar över orgnr och adress", () => {
  const fel = valideraSteg(0, grund);
  assert.deepEqual(
    Object.keys(fel).sort(),
    ["faktGata", "faktOrt", "faktPostnr", "foretag", "orgnr", "produkt", "webbplats"].sort()
  );
  const test = valideraSteg(0, { ...grund, testkund: true, foretag: "AB", webbplats: "exempel.test", produkt: "x" });
  assert.deepEqual(test, {});
  assert.deepEqual(valideraSteg(0, ifyllt), {});
});

test("webbadressen godtar exempel.se och får protokoll", () => {
  assert.equal(medProtokoll(" exempel.test "), "https://exempel.test");
  assert.equal(medProtokoll("http://exempel.test"), "http://exempel.test");
  assert.ok(arWebbadress("exempel.test"));
  assert.ok(!arWebbadress("exempel"));
  assert.equal(valideraSteg(0, { ...ifyllt, webbplats: "exempel" }).webbplats, ONBOARDINGTEXT.felWebbadress);
});

test("postnummer och organisationsnummer formateras när fältet lämnas", () => {
  assert.equal(formateraPostnummer("41101"), "411 01");
  assert.equal(formateraPostnummer("4110"), "4110");
  assert.deepEqual(orgnrVidBlur("5568249022"), { varde: "556824-9022", fel: null });
  assert.deepEqual(orgnrVidBlur(""), { varde: "", fel: null });
  assert.equal(orgnrVidBlur("5568249023").fel, ONBOARDINGTEXT.felOrgnrKontroll);
  assert.equal(orgnrVidBlur("55682").fel?.en, ONBOARDINGTEXT.felOrgnrLangd.en);
});

test("branschen ska vara en ur listan", () => {
  assert.equal(valideraSteg(1, grund).bransch, ONBOARDINGTEXT.felBransch);
  assert.equal(valideraSteg(1, { ...grund, bransch: "Påhittad" }).bransch, ONBOARDINGTEXT.felBransch);
  assert.deepEqual(valideraSteg(1, ifyllt), {});
});

test("kontaktpersonen och målgruppen", () => {
  assert.deepEqual(Object.keys(valideraSteg(2, { ...grund, kontaktNamn: "", kontaktMejl: "x" })), ["kontaktNamn", "kontaktMejl"]);
  assert.equal(valideraSteg(3, { ...grund, anstMin: "50", anstMax: "10" }).anstMax, ONBOARDINGTEXT.felMinMax);
  assert.equal(valideraSteg(3, { ...grund, anstMin: "tio" }).anstMin, ONBOARDINGTEXT.felHeltal);
  assert.deepEqual(valideraSteg(3, { ...grund, anstMin: "", anstMax: "" }), {});
  assert.deepEqual(valideraSteg(4, grund), {});
});

test("sista steget kräver villkoren", () => {
  assert.equal(valideraSteg(SISTA_STEGET, grund).villkor, ONBOARDINGTEXT.felVillkor);
  assert.deepEqual(valideraSteg(SISTA_STEGET, ifyllt), {});
});

test("fältordningen täcker varje fält som kan få fel", () => {
  for (let steg = 0; steg <= SISTA_STEGET; steg += 1) {
    for (const falt of Object.keys(valideraSteg(steg, { ...grund, anstMin: "x", anstMax: "y" }))) {
      assert.ok((FALTORDNING as readonly string[]).includes(falt), falt);
    }
  }
});

test("inskickningen har serverns form, och testarbetsytan skickar varken orgnr eller adress", () => {
  const ut = inskickning(ifyllt);
  assert.equal(ut.orgnr, "556824-9022");
  assert.deepEqual(ut.faktureringsadress, { gata: "Exempelgatan 1", postnummer: "11122", ort: "Exempelstad" });
  assert.equal(ut.villkorGodkanda, true);
  assert.equal(ut.malgrupp?.anstalldaMax, "49");
  const test = inskickning({ ...ifyllt, testkund: true });
  assert.equal(test.orgnr, "");
  assert.equal(test.faktureringsadress, null);
  assert.equal(test.testkund, true);
});

test("varje bransch i listan har en etikett på båda språken", () => {
  const val = branschval();
  assert.equal(val.length, 14);
  for (const { varde, etikett } of val) {
    assert.equal(etikett.sv, varde);
    assert.ok(etikett.en.length > 0);
    assert.notEqual(etikett.en, "");
  }
});
