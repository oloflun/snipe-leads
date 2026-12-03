/**
 * Onboardingen i CRM:ets form (steg 5.17, SK-110 till SK-127, SK-184).
 * Kör: node --test lib/crm/onboarding.test.ts
 *
 * Facit för beteendet: components/auth/OnboardingWizard.tsx och lib/actions/onboarding.ts.
 * Exempeldata är påhittad (domänen .test, orgnr ur förhandsvisningens 5599-serie).
 */
import { test } from "node:test";
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { dirname, join } from "node:path";
import { fileURLToPath } from "node:url";
import { orgnrFel } from "../orgnr.ts";

import {
  BOLAGSFALT,
  EXEMPEL_ORGNR,
  bolagsfel,
  ONBOARDINGSTEG,
  VILLKORSSATS,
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
  orgnr: EXEMPEL_ORGNR,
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
  // Vad ni säljer står före valet, och bolagsuppgifterna under valet (steg 7 C).
  assert.deepEqual(Object.keys(falt), ["foretag", "webbplats", "produkt", "orgnr", "faktGata", "faktPostnr", "faktOrt"]);
});

test("steg 1: webbplats utan protokoll godtas, en adress utan punkt inte", () => {
  assert.deepEqual(valideraSteg(0, ifyllt()).falt, {});
  assert.equal(valideraSteg(0, ifyllt({ webbplats: "exempel" })).falt.webbplats?.sv, "Adressen går inte att läsa. Skriv den som exempel.se.");
  assert.equal(medProtokoll("exempel.test"), "https://exempel.test");
  assert.equal(medProtokoll("http://exempel.test"), "http://exempel.test");
});

test("steg 1: organisationsnumret prövas med kontrollsiffra, på båda språken", () => {
  const fel = valideraSteg(0, ifyllt({ orgnr: "559900-0007" })).falt.orgnr;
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

test("valet ur adressen: Testa först ger testarbetsytan, annars är provperioden förvald", () => {
  const start = { namn: null, epost: null, roller: [], anstallda: [1, 50] as const, rost: "" };
  assert.equal(tomtUtkast({ ...start, vag: "testa" }).testkund, true);
  assert.equal(tomtUtkast({ ...start, vag: "provperiod" }).testkund, false);
  assert.equal(tomtUtkast({ ...start, vag: null }).testkund, false);
  assert.equal(tomtUtkast(start).testkund, false);
});

test("bolagsfälten prövas på samma sätt i onboardingen och i Starta provperioden", () => {
  assert.deepEqual(bolagsfel({ orgnr: EXEMPEL_ORGNR, faktGata: "Exempelgatan 1", faktPostnr: "111 22", faktOrt: "Exempelby" }), {});
  assert.deepEqual(Object.keys(bolagsfel({ orgnr: "", faktGata: "", faktPostnr: "", faktOrt: "" })), ["orgnr", "faktGata", "faktPostnr", "faktOrt"]);
  assert.equal(bolagsfel({ orgnr: EXEMPEL_ORGNR, faktGata: "Exempelgatan 1", faktPostnr: "1112", faktOrt: "Exempelby" }).faktPostnr?.sv, "Postnumret ska ha fem siffror.");
  assert.equal(BOLAGSFALT.orgnr.etikett.sv, "Organisationsnummer");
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
  assert.equal(riktig.orgnr, EXEMPEL_ORGNR);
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

const ROT = join(dirname(fileURLToPath(import.meta.url)), "..", "..");
const las = (vag: string) => readFileSync(join(ROT, vag), "utf8");

test("exemplet på organisationsnummer är påhittat, ur förhandsvisningens 5599-serie, och har giltig kontrollsiffra", () => {
  assert.match(EXEMPEL_ORGNR, /^5599\d{2}-\d{4}$/);
  assert.equal(orgnrFel(EXEMPEL_ORGNR), null);
  // En ändrad sista siffra faller på kontrollsiffran: exemplet är inte giltigt av en slump.
  const fel = EXEMPEL_ORGNR.slice(0, -1) + String((Number(EXEMPEL_ORGNR.slice(-1)) + 1) % 10);
  assert.match(orgnrFel(fel) ?? "", /^Kontrollsiffran/);
  // Längdfelet visar samma exempel, aldrig dagens.
  const kort = valideraSteg(0, ifyllt({ orgnr: "55682" })).falt.orgnr!;
  assert.ok(kort.sv.includes(EXEMPEL_ORGNR) && kort.en.includes(EXEMPEL_ORGNR));
  assert.ok(!kort.sv.includes("556824") && !kort.en.includes("556824"));
  // Fältets exempel är samma konstant.
  assert.match(las("components/crm/app/konto/Onboarding.tsx"), /placeholder: EXEMPEL_ORGNR/);
});

test("villkorsrutans etikett är hela satsen, med länkarna i satsen, och den sats servern sparar som bevis", () => {
  assert.equal(VILLKORSSATS.hel.sv, "Jag godkänner användarvillkoren och har tagit del av informationen om distansavtalslagen och ångerrätt.");
  for (const l of VILLKORSSATS.lankar) {
    assert.ok(VILLKORSSATS.hel.sv.includes(l.text.sv), l.text.sv);
    assert.ok(VILLKORSSATS.hel.en.includes(l.text.en), l.text.en);
  }
  // Det servern skriver in i beviskedjan säger samma två saker.
  const server = las("lib/actions/onboarding.ts");
  assert.match(server, /\(användarvillkoren samt informationen om distansavtalslagen och ångerrätt\)/);
  // Dagens guide har samma sats som etikett.
  const facit = las("components/auth/OnboardingWizard.tsx");
  for (const del of ["Jag godkänner", "användarvillkoren", "och har tagit del av", "informationen om distansavtalslagen och ångerrätt"]) assert.ok(facit.includes(del), del);
  // Komponenten använder satsen som rutans etikett, inte en kortare text.
  const komponent = las("components/crm/app/konto/Onboarding.tsx");
  assert.match(komponent, /label=\{text\(VILLKORSSATS\.hel\)\}/);
  assert.ok(!komponent.includes("Jag godkänner villkoren"));
});
