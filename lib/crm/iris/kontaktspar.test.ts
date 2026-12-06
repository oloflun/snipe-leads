/**
 * Efterkontrollens spår och Gör till lead (P8, gränssnittet).
 * Kör: node --test "lib/**\/*.test.ts"
 */
import { test } from "node:test";
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import {
  GOR_FEL,
  LEADLAGE,
  LEAD_HINDER,
  NAR,
  PROVAT,
  STANGT,
  STEG,
  UTFALL,
  foreKostnad,
  foreText,
  gorFeltext,
  hinderText,
  hittadeText,
  kortrad,
  kostnadText,
  leadlage,
  leadton,
  provatText,
  sparForKund,
  sparton,
  stangtText,
  stegrader,
  svepHanger,
  svepText
} from "./kontaktspar.ts";

const p8 = readFileSync(new URL("../../../docs/plan-buddy/p8.md", import.meta.url), "utf8");

/** Värdena i tabellens rad för ett fält: `utfall` | `mejl`, `telefon` … */
function tabellvarden(falt: string): string[] {
  const rad = p8.split("\n").find((r) => r.startsWith(`| \`${falt}\``));
  assert.ok(rad, `raden för ${falt} saknas i p8.md`);
  const kolumn = rad.split("|")[2] ?? "";
  return [...kolumn.matchAll(/`([a-z_]+)`/g)].map((m) => m[1]);
}

test("varje värde i p8.md:s tabell har en text på båda språken", () => {
  const fall: [string, Record<string, { sv: string; en: string }>][] = [
    ["utfall", UTFALL],
    ["nar", NAR],
    ["steg[].steg", STEG],
    ["steg[].provat[].utfall", PROVAT],
    ["stangt[].skal", STANGT]
  ];
  for (const [falt, tabell] of fall) {
    const varden = tabellvarden(falt);
    assert.ok(varden.length > 0, falt);
    for (const v of varden) {
      assert.ok(tabell[v]?.sv && tabell[v]?.en, `${falt}: ${v} saknar text`);
    }
  }
});

test("lead_hinder och Gör till leads felkoder har text", () => {
  for (const h of ["avslutat", "saknar_mejl", "ogiltig_adress", "saknar_webbplats"]) assert.ok(LEAD_HINDER[h as keyof typeof LEAD_HINDER]);
  for (const kod of ["finns_inte", "inte_ringbolag", "avslutat", "saknar_mejl", "ogiltig_adress", "saknar_webbplats", "kundbesok"]) {
    assert.ok(GOR_FEL[kod], kod);
    assert.ok(p8.includes(`\`${kod}\``), `${kod} står inte i p8.md`);
  }
  assert.equal(hinderText(null), null);
  assert.deepEqual(hinderText("okand_kod"), { sv: "okand_kod", en: "okand_kod" });
});

test("ej_vald säger inget skäl (webbplatsbedömningen är hemlig)", () => {
  const t = PROVAT.ej_vald;
  for (const ordet of ["betyg", "nivå", "platshållare", "parkerad", "dålig", "akut", "grade", "parked", "poor"]) {
    assert.ok(!t.sv.toLowerCase().includes(ordet) && !t.en.toLowerCase().includes(ordet), ordet);
  }
});

test("kortraden säger Prövas igen bara när omprova är sann", () => {
  const s = { utfall: "ingen_sajt", nar: "fore_placering", ofullstandig: true, omprova: true };
  assert.equal(kortrad(s)?.sv, "Ingen webbplats hittades, kontrollerad under körningen. Prövas igen.");
  assert.equal(kortrad({ ...s, omprova: false })?.sv, "Ingen webbplats hittades, kontrollerad under körningen.");
  assert.equal(kortrad({ ...s, ofullstandig: false, omprova: false, nar: "dagligt" })?.en, "No website found, checked in today's sweep.");
  assert.equal(kortrad(null), null);
  assert.equal(kortrad({ utfall: null }), null);
});

test("stegens rader: prövade adresser, tysta gissningar och redan sökt", () => {
  assert.deepEqual(
    stegrader({ steg: "gissning", provat: [{ url: "https://hammarbylas.se/", utfall: "svarar_inte" }], tysta: 12 }).map((r) => r.sv),
    ["hammarbylas.se svarar inte", "och 12 gissade adresser som inte svarade"]
  );
  assert.deepEqual(stegrader({ steg: "gissning", provat: [], tysta: 1 }).map((r) => r.en), ["1 guessed address that did not respond"]);
  assert.deepEqual(stegrader({ steg: "sokning", redan_sokt: true }).map((r) => r.sv), ["Körningen hade redan sökt bolaget."]);
  assert.equal(provatText({ url: "https://hammarbylas.se", via: "javascript" }).sv, "hammarbylas.se läst med JavaScript");
  assert.deepEqual(stegrader({ steg: "register", kallor: ["register", "allabolag"], provat: [], traff: null }).map((r) => r.sv), ["Gav ingen webbplats."]);
});

test("ett stängt steg säger varför", () => {
  assert.equal(stangtText({ steg: "kontroll", skal: "tid" }).sv, "Kontrollen: kördes inte, tiden räckte inte.");
  // Skälet är driftens och står bara för plattformsadmin (lib/crm/drift.test.ts prövar kundens sida).
  assert.equal(stangtText({ steg: "sokning", skal: "kredit_slut" }, true).en, "Search: did not run, the credit has run out.");
  assert.equal(stangtText({ steg: "sokning", skal: "kredit_slut" }).en, "Search: did not run this time.");
});

test("tonen och kostnaden", () => {
  assert.equal(sparton({ utfall: "mejl" }), "green");
  assert.equal(sparton({ utfall: "avvecklat" }), "yellow");
  assert.equal(sparton({ utfall: "ingen_sajt" }), "neutral");
  assert.equal(kostnadText({ kostnad: { sokningar: 1, js_sidor: 0 } })?.sv, "1 sökning, 0 sidor med JavaScript");
  assert.equal(kostnadText({ kostnad: null }), null);
});

test("Gör till leads fel: koden först, sedan status, sist backendens mening", () => {
  assert.equal(gorFeltext(422, "saknar_mejl", { sv: "x", en: "x" }), GOR_FEL.saknar_mejl);
  assert.equal(gorFeltext(429, null, { sv: "Budgeten är slut.", en: "Budget spent." }).sv, "Budgeten är slut.");
  assert.match(gorFeltext(503, null, null).sv, /ringlistan/);
  assert.match(gorFeltext(500, null, null).en, /call list/);
});

test("jobbets läge", () => {
  assert.equal(leadlage("queued", true), "koad");
  assert.equal(leadlage("processing", true), "research");
  assert.equal(leadlage("completed", true), "klar");
  assert.equal(leadlage("failed", true), "fel");
  assert.equal(leadlage(null, false), "okant");
});

test("svepet, fynden och kontrollen före placeringen", () => {
  assert.equal(svepText({ status: "pagar", totalt: 6, klara: 2 })?.sv, "Kontrollerar bolagen efter körningen: 2 av 6.");
  assert.equal(svepText({ status: "klar", totalt: 1, klara: 1 })?.en, "Done: 1 company checked after the run.");
  assert.match(svepText({ status: "fallen" })?.sv ?? "", /föll/);
  assert.equal(svepText(null), null);
  assert.equal(hittadeText({ hittade: { mejl: 1, telefon: 0, sajt: 2 } })?.sv, "Hittade 1 mejladress, 2 webbplatser.");
  assert.equal(hittadeText({ hittade: { mejl: 0, telefon: 0, sajt: 0 } }), null);
  assert.equal(foreText({ fore_placering: { provade: 9, till_iris: 2, sokningar: 4, js_sidor: 3 } })?.en, "9 companies were checked during the run, 2 got an email address and went to Iris.");
  assert.equal(foreText({ fore_placering: { provade: 0 } }), null);
});

test("S2: backendens via \"js\" får samma text som \"javascript\"", () => {
  assert.equal(provatText({ url: "https://hammarbylas.se", via: "js" }).sv, "hammarbylas.se läst med JavaScript");
  assert.equal(provatText({ url: "https://hammarbylas.se", via: "javascript" }).en, "hammarbylas.se read with JavaScript");
  assert.deepEqual(stegrader({ steg: "sajt", provat: [{ url: "https://x.se/kontakt", via: "js", utfall: "tom" }] }), [{ sv: "x.se/kontakt gav inget", en: "x.se/kontakt gave nothing" }]);
});

test("S8: 429 står på båda språken även när backendens mening bara finns på svenska", () => {
  const t = gorFeltext(429, null, { sv: "Dygnsbudgeten för leads är slut.", en: "Dygnsbudgeten för leads är slut." });
  assert.equal(t.sv, "Dygnsbudgeten för leads är slut.");
  assert.doesNotMatch(t.en, /[åäö]/i);
  assert.equal(gorFeltext(429, null, { sv: "Slut.", en: "Spent." }).en, "Spent.");
  assert.doesNotMatch(gorFeltext(500, null, { sv: "Något föll.", en: "Något föll." }).en, /[åäö]/i);
});

test("S6: ett jobb som inte finns längre är ett okänt utfall, inte en framgång", () => {
  assert.equal(leadton("okant"), "info");
  assert.equal(leadton("klar"), "success");
  assert.equal(leadton("fel"), "error");
  assert.equal(leadton("koad"), "info");
  assert.doesNotMatch(LEADLAGE.okant.sv, /^Lead\./);
  assert.match(LEADLAGE.okant.sv, /Leads/);
});

test("förhandsvisningens spår speglar backendens grind (efterkontroll.spar_for_kund)", () => {
  const spar = {
    utfall: "avvecklat",
    kostnad: { sokningar: 1, js_sidor: 0 },
    steg: [{ steg: "sokning", provat: [{ url: "https://k.test", utfall: "inte_bolagets" }, { url: "https://b.test", utfall: "svarar_inte" }] }]
  };
  const kund = sparForKund(spar, false)!;
  assert.equal(kund.utfall, "ej_vald");
  assert.equal("kostnad" in kund, false);
  assert.deepEqual(kund.steg?.[0].provat?.map((p) => p.utfall), ["ej_vald", "svarar_inte"]);
  const byra = sparForKund(spar, true)!;
  assert.equal(byra.utfall, "avvecklat");
  assert.equal("kostnad" in byra, false);
  assert.equal(UTFALL.ej_vald.en.length > 0, true);
  assert.equal(sparton({ utfall: "ej_vald" }), "neutral");
});

test("S3: ett svep som inte rapporterat på länge följs inte längre och sägs ärligt", () => {
  const nu = Date.parse("2026-12-06T10:00:00Z");
  assert.equal(svepHanger({ status: "pagar", startad: "2026-12-06T09:59:00Z" }, nu), false);
  assert.equal(svepHanger({ status: "pagar", startad: "2026-12-06T09:00:00Z" }, nu), true);
  assert.equal(svepHanger({ status: "pagar", startad: "2026-12-06T09:00:00Z", uppdaterad: "2026-12-06T09:58:00Z" }, nu), false);
  assert.equal(svepHanger({ status: "klar", startad: "2026-12-06T09:00:00Z" }, nu), false);
  assert.match(svepText({ status: "pagar", startad: "2026-12-06T09:00:00Z", totalt: 6, klara: 2 }, nu)?.sv ?? "", /inte rapporterat/);
  assert.match(svepText({ status: "fallen", fel_kod: "omstart" })?.sv ?? "", /avbröts/);
});

test("kostnaden före placeringen är tom när inget kostade (backendens första förlopp är {})", () => {
  assert.equal(foreKostnad({ fore_placering: {} }), null);
  assert.equal(foreKostnad({ fore_placering: { provade: 3, sokningar: 0, js_sidor: 0 } }), null);
  assert.equal(foreKostnad({ fore_placering: { sokningar: 2, js_sidor: 1 } })?.sv, "2 sökningar, 1 sida med JavaScript");
});
