/**
 * Säljfaktans texter och jämförelser (P7, gränssnittet).
 * Kör: node --test "lib/**\/*.test.ts"
 */
import { test } from "node:test";
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import {
  JS_LAGE,
  KANDA_KODER,
  KASSERAD,
  SLAGEN,
  adresserUrText,
  feltextForKod,
  forloppstext,
  jamforBelagg,
  jsLagetext,
  JS_DRIFT_KUND,
  kasseradText,
  nyaOchAndrade,
  kodtext,
  slagnamn,
  startadeInte,
  kraverNyAdress,
  lastMedJs,
  orsakText,
  perSlagText,
  sidhamtningUtfall
} from "./saljfakta.ts";

const SPEC = readFileSync(new URL("../../docs/plan-buddy/p7.md", import.meta.url), "utf8");

/** Koderna i en tabell i p7.md: andra kolumnen i rader som börjar med `| 4xx |`. */
function koderISpec(): string[] {
  const ut = new Set<string>();
  for (const rad of SPEC.split(/\r?\n/)) {
    const m = rad.match(/^\| (?:40[0-9]|42[0-9]) \| `([a-z_]+)` \|/);
    if (m) ut.add(m[1]);
  }
  return [...ut];
}

test("varje kod i p7.md:s tabeller har en text på båda språken", () => {
  const koder = koderISpec();
  assert.ok(koder.length >= 14, `för få koder lästa ur p7.md: ${koder.join(", ")}`);
  for (const k of koder) assert.ok(KANDA_KODER.includes(k), `koden ${k} saknar text`);
  for (const k of KANDA_KODER) {
    const t = kodtext(k);
    assert.ok(t.sv.length > 5 && t.en.length > 5, k);
    assert.notEqual(t.sv, t.en, `${k} är inte översatt`);
  }
});

test("kodens egna fält läggs till, aldrig inbakade i en mening backenden skrev", () => {
  assert.match(kodtext("annan_webbplats", { vard: "www.exempel.test" }).sv, /\(www\.exempel\.test\)/);
  assert.match(kodtext("annan_webbplats", { vard: "www.exempel.test" }).en, /\(www\.exempel\.test\)/);
  assert.equal(kodtext("annan_webbplats").sv.includes("()"), false);
  assert.match(kodtext("sida_hittades_inte", { adress: "https://exempel.test/om" }).en, /not found: https:\/\/exempel\.test\/om\.$/);
  assert.match(kodtext("for_manga_sidor", { tak: 30 }).sv, /högst 30/);
  assert.match(kodtext("for_manga_sidor", { tak: "30" }).sv, /senaste timmen\. Försök/);
});

test("en okänd kod ger backendens meningar, och utan dem en allmän", () => {
  assert.deepEqual(kodtext("ny_kod", {}, { sv: "Svenska", en: "English" }), { sv: "Svenska", en: "English" });
  assert.match(kodtext(null).en, /did not work/);
});

test("startförsöken som aldrig kom igång skiljs från en hämtning som föll", () => {
  for (const k of ["start_fel", "adress_olaslig", "inte_egen_webbplats", "annan_webbplats", "webbplats_hittades_inte"]) assert.equal(startadeInte(k), true, k);
  for (const k of ["utkast_fel", "avbruten", "tiden_ute", "omstart", null, undefined]) assert.equal(startadeInte(k), false, String(k));
});

test("felets text väljs på koden, och en rad före migration 192 behåller reserven", () => {
  assert.match(feltextForKod("tiden_ute", null)!.en, /took too long/);
  assert.match(feltextForKod("annan_webbplats", null)!.sv, /egen webbplats/);
  assert.deepEqual(feltextForKod(null, { sv: "Gammal", en: "Old" }), { sv: "Gammal", en: "Old" });
  assert.equal(feltextForKod(null, null), null);
});

test("förloppet räknar sidor mot taket bara när det läser sidor", () => {
  const f = forloppstext({ steg: "hamtar", sidtak: 40, sidor: 8 });
  assert.equal(f.varde, 8);
  assert.equal(f.max, 40);
  assert.match(f.text.sv, /8 av högst 40/);
  assert.equal(forloppstext({ steg: "tar_ut" }).max, null);
  assert.match(forloppstext(null).text.en, /starting/);
});

test("JavaScript-reservens sju lägen och kassationens elva koder har text", () => {
  assert.deepEqual(Object.keys(JS_LAGE).sort(), ["avstangt", "fel", "kredit_slut", "nyckel_saknas", "oppet", "raknare_fel", "tak"]);
  for (const k of ["citat_saknas", "siffror_utan_citat", "lank_utan_citat", "pris_utan_pris", "okand_kalla", "okant_slag", "kort_text", "kort_citat", "langt_citat", "inte_objekt", "okant"]) {
    assert.ok(KASSERAD[k], k);
  }
  assert.deepEqual(kasseradText("nytt_skal", "backendens skäl"), { sv: "backendens skäl", en: "backendens skäl" });
});

test("slagen står i backendens ordning, och ett okänt slag visas som det står", () => {
  assert.deepEqual([...SLAGEN], ["erbjudande", "malgrupp", "problem", "bevis", "pris", "skillnad"]);
  assert.equal(slagnamn("pris")!.en, "Price and terms");
  assert.deepEqual(slagnamn("nytt"), { sv: "nytt", en: "nytt" });
  assert.equal(slagnamn(null), null);
});

test("gammalt bredvid nytt jämförs på citaten, inte på ordningen", () => {
  const a = { text: "A", citat: "Telefonikostnaden sjönk med 30 procent", source_url: null };
  const b = { text: "B", citat: "Vi slapp tre växlar" + " ".repeat(2) + "och fick en", source_url: null };
  const c = { text: "C", citat: "Telefonikostnaden sjönk med 35 procent", source_url: null };
  const j = jamforBelagg([{ ...b, citat: "Vi slapp tre växlar och fick en" }, c], [a, b]);
  assert.deepEqual(j.oforandrade.map((x) => x.text), ["B"]);
  assert.deepEqual(j.borta.map((x) => x.text), ["A"]);
  assert.deepEqual(j.nya.map((x) => x.text), ["C"]);
  assert.deepEqual(jamforBelagg(null, null), { oforandrade: [], andrade: [], borta: [], nya: [] });
});

test("adresserna ur fältet: en per rad, utan dubbletter, högst tio", () => {
  const r = adresserUrText("https://exempel.test/om\nhttps://exempel.test/om, https://exempel.test/priser\n\n");
  assert.deepEqual(r.adresser, ["https://exempel.test/om", "https://exempel.test/priser"]);
  assert.equal(r.forMinga, false);
  const elva = Array.from({ length: 11 }, (_, i) => `https://exempel.test/${i}`).join("\n");
  assert.equal(adresserUrText(elva).adresser.length, 10);
  assert.equal(adresserUrText(elva).forMinga, true);
  assert.deepEqual(adresserUrText("ab").forLanga, ["ab"]);
});

test("nya förslag och ändringar böjs efter antalet, och en nolla nämns inte", () => {
  assert.deepEqual(nyaOchAndrade(1, 1), { sv: "1 nytt förslag och 1 ändring står bland förslagen nedanför.", en: "1 new suggestion and 1 change are among the suggestions below." });
  assert.deepEqual(nyaOchAndrade(3, 0), { sv: "3 nya förslag står bland förslagen nedanför.", en: "3 new suggestions are among the suggestions below." });
  // På fliken Säljfakta står förslagen inte nedanför utan under fliken Förslag (granskningen M3).
  assert.deepEqual(nyaOchAndrade(1, 1, "flik"), { sv: "1 nytt förslag och 1 ändring står under fliken Förslag.", en: "1 new suggestion and 1 change are under the Suggestions tab." });
  assert.deepEqual(nyaOchAndrade(0, 1), { sv: "1 ändring står bland förslagen nedanför.", en: "1 change is among the suggestions below." });
  assert.deepEqual(nyaOchAndrade(2, 4).sv, "2 nya förslag och 4 ändringar står bland förslagen nedanför.");
});

test("kunden ser aldrig driftens läge för JavaScript-läsningen, bara taket; plattformsadmin ser allt", () => {
  for (const lage of ["avstangt", "nyckel_saknas", "kredit_slut", "fel", "raknare_fel", "nytt_okant_lage"]) {
    assert.deepEqual(jsLagetext(lage, false), JS_DRIFT_KUND, lage);
  }
  assert.deepEqual(jsLagetext("tak", false), JS_LAGE.tak);
  assert.deepEqual(jsLagetext("kredit_slut", true), JS_LAGE.kredit_slut);
  // Utan angiven roll: kundens text, så att en ny anropare aldrig visar driften av misstag.
  assert.deepEqual(jsLagetext("kredit_slut"), JS_DRIFT_KUND);
  assert.equal(jsLagetext(null, false), null);
  assert.doesNotMatch(JS_DRIFT_KUND.sv, /kredit|nyckel/i);
});

// ---- Granskningen av gränssnitten 2026-12-06 ---------------------------------------------------

test("S7: samma citat med omskriven mening är en ändring, med den gamla meningen; samma mening är oförändrad", () => {
  const gammal = { text: "Kunden sparade 35 procent.", citat: "Telefonikostnaden sjönk med 35 procent", source_url: null };
  const omskriven = { ...gammal, text: "Kunden halverade kostnaden." };
  const j = jamforBelagg([omskriven], [gammal]);
  assert.deepEqual(j.oforandrade, []);
  assert.deepEqual(j.andrade, [{ nytt: omskriven, gammal }]);
  assert.deepEqual(j.nya, []);
  assert.deepEqual(j.borta, []);
  // Bara mellanrum skiljer: oförändrad.
  const j2 = jamforBelagg([{ ...gammal, text: "Kunden  sparade 35 procent. " }], [gammal]);
  assert.equal(j2.oforandrade.length, 1);
  assert.deepEqual(j2.andrade, []);
});

test("småsak: webbplats_saknas är ett startförsök som inte kom igång, som i backenden (kb.py STARTFORSOK_KODER)", () => {
  assert.equal(startadeInte("webbplats_saknas"), true);
});

test("småsak: demons nej på flytten talar inte om att hämta sidor", () => {
  const t = kodtext("demo");
  assert.doesNotMatch(t.sv, /hämta|sidor/i);
  assert.doesNotMatch(t.en, /fetch|pages/i);
});

test("S2 i P7: backenden skriver via js; js och javascript räknas båda som lästa med JavaScript", () => {
  assert.equal(lastMedJs("js"), true);
  assert.equal(lastMedJs("javascript"), true);
  assert.equal(lastMedJs("direkt"), false);
  assert.equal(lastMedJs(undefined), false);
});

test("S5: sidans orsak har en tvåspråkig text ur koden; en gammal rad utan kod får sin svenska och en engelsk reserv", () => {
  assert.deepEqual(orsakText({ url: "u", orsak: "HTTP 404", orsak_kod: "http", http_status: 404 }), { sv: "svarade med HTTP 404", en: "answered with HTTP 404" });
  assert.match(orsakText({ url: "u", orsak: "x", orsak_kod: "omdirigerad", till: "annan.test" }).en, /redirected outside the website \(annan\.test\)/);
  for (const kod of ["inte_html", "utanfor_sajten", "adress_olaslig", "natfel", "tog_for_lang_tid", "inte_publik", "for_manga_omdirigeringar"]) {
    const t = orsakText({ url: "u", orsak: "x", orsak_kod: kod });
    assert.notEqual(t.sv, t.en, kod);
    assert.doesNotMatch(t.en, /[åäö]/i, kod);
  }
  const gammal = orsakText({ url: "u", orsak: "adressen ligger inte på er webbplats" });
  assert.equal(gammal.sv, "adressen ligger inte på er webbplats");
  assert.doesNotMatch(gammal.en, /[åäö]/i);
  // En okänd kod faller tillbaka som en gammal rad.
  assert.doesNotMatch(orsakText({ url: "u", orsak: "något nytt", orsak_kod: "nytt" }).en, /[åäö]/i);
});

test("M3: utfallet av en hämtning av enskilda sidor, klar med antal och fel med skäl; inget för en hel hämtning eller under förloppet", () => {
  const bas = { id: "s1", webbplats: "https://exempel.test", startad_av: "kund" as const, sidor: 1, lasbara_sidor: 1, forslag: 0, redan_fanns: 0, fel: null, startad_at: "2026-12-06T10:00:00Z", klar_at: "2026-12-06T10:01:00Z", adresser: ["https://exempel.test/priser"] };
  const klar = sidhamtningUtfall({ ...bas, status: "klar", forslag: 1, utfall: { salj: { fakta: 2, per_slag: { pris: 2 } }, sidor: { lasta: [{ url: "https://exempel.test/priser" }] } } });
  assert.equal(klar?.fel, false);
  assert.match(klar!.text.sv, /Hämtningen av sidan är klar/);
  assert.match(klar!.text.sv, /1 förslag, 2 säljfakta\./);
  assert.match(klar!.text.en, /2 sales facts/);
  const fel = sidhamtningUtfall({ ...bas, status: "fel", fel: "Hämtningen tog för lång tid och avbröts.", fel_kod: "tiden_ute" });
  assert.equal(fel?.fel, true);
  assert.match(fel!.text.en, /took too long/);
  const tva = sidhamtningUtfall({ ...bas, status: "klar", adresser: ["a", "b"], utfall: { sidor: { lasta: [{ url: "a" }], fel: [{ url: "b", orsak: "HTTP 404", orsak_kod: "http", http_status: 404 }] } } });
  assert.match(tva!.text.sv, /Hämtningen av 2 sidor är klar/);
  assert.match(tva!.text.sv, /1 sida gav ingen text/);
  assert.equal(sidhamtningUtfall({ ...bas, status: "pagar" }), null);
  assert.equal(sidhamtningUtfall({ ...bas, status: "klar", adresser: [] }), null);
  assert.equal(sidhamtningUtfall(null), null);
});

test("S4: efter ett sparat nej om adressen kräver knappen en annan adress; start_fel och tiden_ute får försöka igen", () => {
  for (const kod of ["annan_webbplats", "inte_egen_webbplats", "adress_olaslig", "webbplats_hittades_inte"]) assert.equal(kraverNyAdress(kod), true, kod);
  for (const kod of ["start_fel", "tiden_ute", null]) assert.equal(kraverNyAdress(kod), false, String(kod));
});

test("perSlagText ligger i lib och räknar bara slag med något", () => {
  assert.equal(perSlagText({ pris: 2, bevis: 0 }, (v) => v.sv), "2 pris och villkor");
  assert.equal(perSlagText(undefined, (v) => v.sv), "");
});
