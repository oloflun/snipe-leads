/**
 * Leads › Produkter (planen P6 steg 7): de rena funktionerna vyerna bygger på.
 * Landningen för en kund med en produkt, flikarna i adressen, uppläggets delar,
 * armarnas regler (samma som backendens upplaggstest.validera_armar) och testets läge.
 */
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { dirname, join } from "node:path";
import { test } from "node:test";
import { fileURLToPath } from "node:url";
import {
  STANDARDFALT,
  armfel,
  delarGiltiga,
  exempelfel,
  faltAndrade,
  flikUr,
  flyttaDel,
  fyndtext,
  korningensUpplagg,
  kvarTillUtslag,
  landning,
  langdtext,
  produktvag,
  testlage,
  upplaggUtanErbjudande,
  upplaggsnamn,
  vaxlaDel,
  viktandel
} from "./produkter.ts";

const ROT = join(dirname(fileURLToPath(import.meta.url)), "..", "..", "..");

test("en kund med en enda aktiv produkt landar på produkten, annars visas listan", () => {
  assert.equal(landning([]), null);
  assert.equal(landning([{ id: "p1", arkiverad: false }]), "p1");
  assert.equal(landning([{ id: "p1", arkiverad: false }, { id: "p2", arkiverad: true }]), "p1");
  assert.equal(landning([{ id: "p1", arkiverad: false }, { id: "p2", arkiverad: false }]), null);
  // Demokontot läses ur den gamla listan och har inget id att öppna.
  assert.equal(landning([{ id: null, arkiverad: false }]), null);
});

test("fliken står i adressen utom Översikt, och en okänd flik blir Översikt", () => {
  assert.equal(produktvag("/dashboard", "p 1"), "/dashboard/leads/produkter/p%201");
  assert.equal(produktvag("/dashboard", "p1", "oversikt"), "/dashboard/leads/produkter/p1");
  assert.equal(produktvag("/admin", "p1", "mejl"), "/admin/leads/produkter/p1?flik=mejl");
  assert.equal(flikUr("erbjudanden"), "erbjudanden");
  assert.equal(flikUr("struktur"), "oversikt");
  assert.equal(flikUr(null), "oversikt");
});

test("ett nytt upplägg börjar som backendens standard: beviset av, resten på", () => {
  // Samma värden som snajp-support/app/leads/upplagg.py: STANDARD.
  const kalla = readFileSync(join(ROT, "snajp-support", "app", "leads", "upplagg.py"), "utf8");
  assert.match(kalla, /"langd": "mellan"/);
  assert.match(kalla, /"oppning": "verksamhet"/);
  assert.match(kalla, /"avslut": "mote"/);
  assert.match(kalla, /"amnesrad": "pastaende"/);
  assert.match(kalla, /"pa": d != "bevis"/);
  assert.deepEqual(
    STANDARDFALT.delar.map((d) => [d.del, d.pa]),
    [["ingang", true], ["vad_vi_gor", true], ["bevis", false], ["erbjudande", true], ["avslut", true]]
  );
});

test("delarna flyttas ett steg och slås av och på, och minst vad ni gör eller erbjudandet ska vara på", () => {
  const d = STANDARDFALT.delar;
  assert.deepEqual(flyttaDel(d, 1, -1).map((x) => x.del), ["vad_vi_gor", "ingang", "bevis", "erbjudande", "avslut"]);
  assert.deepEqual(flyttaDel(d, 0, -1), d);
  assert.deepEqual(flyttaDel(d, 4, 1), d);
  assert.equal(delarGiltiga(d), true);
  const utanBarande = vaxlaDel(vaxlaDel(d, "vad_vi_gor", false), "erbjudande", false);
  assert.equal(delarGiltiga(utanBarande), false);
  assert.equal(delarGiltiga(vaxlaDel(utanBarande, "erbjudande", true)), true);
});

test("fälten räknas som ändrade också när bara ordningen på delarna ändrats", () => {
  assert.equal(faltAndrade(STANDARDFALT, { ...STANDARDFALT }), false);
  assert.equal(faltAndrade(STANDARDFALT, { ...STANDARDFALT, delar: flyttaDel(STANDARDFALT.delar, 0, 1) }), true);
  assert.equal(faltAndrade(STANDARDFALT, { ...STANDARDFALT, instruktion: "Du-form." }), true);
});

test("armarna prövas som backenden prövar dem: två till fyra, vikt 1 till 10, inga likadana", () => {
  const a = { upplagg_id: "u-a", erbjudande: null, vikt: 1 };
  const b = { upplagg_id: "u-b", erbjudande: null, vikt: 1 };
  assert.equal(armfel([a, b]), null);
  assert.ok(armfel([a]));
  assert.ok(armfel([a, b, { ...a, erbjudande: "pilot" }, { ...b, erbjudande: "pilot" }, { ...a, erbjudande: "x" }]));
  assert.ok(armfel([a, { ...a }]), "två likadana armar mäter slumpen");
  assert.equal(armfel([a, { ...a, erbjudande: "pilot" }]), null, "samma upplägg med olika erbjudanden är två armar");
  assert.ok(armfel([a, { ...b, vikt: 0 }]));
  assert.ok(armfel([a, { ...b, vikt: 11 }]));
  assert.ok(armfel([a, { ...b, upplagg_id: "" }]));
  // Texten finns på båda språken.
  const fel = armfel([a]);
  assert.ok(fel?.sv && fel.en);
});

test("armens andel av de nya leadsen följer vikten", () => {
  const armar = [{ vikt: 1 }, { vikt: 3 }];
  assert.equal(viktandel(armar, 0), 25);
  assert.equal(viktandel(armar, 1), 75);
  assert.equal(viktandel([], 0), 0);
});

test("testets läge: inget, pausat, ledare eller för tidigt att säga", () => {
  assert.equal(testlage(null), "inget");
  assert.equal(testlage({ status: "avslutat", ledare: "arm1" }), "inget");
  assert.equal(testlage({ status: "pausat", ledare: null }), "pausat");
  assert.equal(testlage({ status: "aktivt", ledare: "arm1" }), "ledare");
  assert.equal(testlage({ status: "aktivt", ledare: null }), "tidigt");
  assert.equal(kvarTillUtslag({ skickade: 12 }, 30), 18);
  assert.equal(kvarTillUtslag({ skickade: 45 }, 30), 0);
});

test("de låsta uppläggen har namn på båda språken, de egna står som kunden skrev dem", () => {
  assert.deepEqual(upplaggsnamn({ bas: "a", last: true, namn: "A, utförlig" }), { sv: "A, utförlig", en: "A, detailed" });
  assert.equal(upplaggsnamn({ bas: "b", last: true, namn: "B, kort och rakt på" }).en, "B, short and direct");
  assert.deepEqual(upplaggsnamn({ bas: "eget", last: false, namn: "Kort med fråga" }), { sv: "Kort med fråga", en: "Kort med fråga" });
  // Backendens namn på de låsta är de svenska här (produkter.LASTA_UPPLAGG).
  const kalla = readFileSync(join(ROT, "snajp-support", "app", "leads", "produkter.py"), "utf8");
  assert.match(kalla, /\("a", "A, utförlig"\), \("b", "B, kort och rakt på"\)/);
});

test("körningens upplägg: a, b, ett uppläggs id, eller produkten avgör", () => {
  const upplagg = [{ id: "u1", bas: "eget" as const, last: false, namn: "Kort med fråga" }];
  assert.equal(korningensUpplagg(null), null);
  assert.equal(korningensUpplagg(""), null);
  assert.equal(korningensUpplagg("b")?.sv, "B, kort och rakt på");
  assert.equal(korningensUpplagg("u1", upplagg)?.sv, "Kort med fråga");
  assert.equal(korningensUpplagg("u-okand", upplagg)?.en, "A format of your own");
});

test("en arm med erbjudande kräver ett upplägg som bär delen Erbjudande", () => {
  // Granskningen av P6 (S3): samma regel som upplaggstest.validera_armar.
  const utan = { upplagg_id: "u-utan", erbjudande: null, vikt: 1 };
  const med = { upplagg_id: "u-a", erbjudande: "pilot", vikt: 1 };
  const saknar = new Set(["u-utan"]);
  assert.equal(armfel([utan, med], 2, 4, saknar), null);
  const fel = armfel([{ ...utan, erbjudande: "pilot" }, med], 2, 4, saknar);
  assert.ok(fel?.sv.includes("Erbjudande") && fel.en.includes("Offer"));
  assert.equal(armfel([{ ...utan, erbjudande: "pilot" }, med]), null, "utan listan prövas regeln inte");
});

test("uppläggen utan delen Erbjudande är de egna där delen är avslagen", () => {
  const delar = (pa: boolean) => ({ delar: [{ del: "ingang", pa: true }, { del: "erbjudande", pa }] });
  const ids = upplaggUtanErbjudande([
    { id: "a", bas: "a", falt: null },
    { id: "med", bas: "eget", falt: delar(true) as never },
    { id: "utan", bas: "eget", falt: delar(false) as never }
  ]);
  assert.deepEqual([...ids], ["utan"]);
});

test("provets fynd och fel visas på användarens språk", () => {
  // Granskningen av P6 (S4): aldrig den svenska meningen i engelsk vy, aldrig felklassens namn.
  const f = { kod: "utropstecken", beskrivning: "Stil: utropstecken", beskrivning_en: "The email has an exclamation mark." };
  assert.equal(fyndtext(f, "sv"), "Stil: utropstecken");
  assert.equal(fyndtext(f, "en"), "The email has an exclamation mark.");
  assert.ok(!/[åäö]/i.test(fyndtext({ kod: "x", beskrivning: "Stil: något" }, "en")));
  assert.equal(exempelfel("tidsgrans").en, "The model did not answer in time.");
  assert.deepEqual(exempelfel("RuntimeError"), exempelfel("okant"));
  assert.deepEqual(exempelfel(null), exempelfel("okant"));
});

test("de låsta uppläggen har inget ordtak, och fliken Mejl läser längden genom langdtext", () => {
  // Backenden svarar ordtak null för A och B (upplagg.for_kunden). Ett null som lästes som tal
  // fällde fliken Mejl för en ny kund med "Vyn kunde inte visas" (2026-12-06).
  const tal = (n: number) => n.toLocaleString("sv-SE");
  assert.doesNotThrow(() => langdtext({ ordtak: null }, tal));
  assert.equal(langdtext({ ordtak: null }, tal).sv, "Längden sätts av Snajp");
  assert.equal(langdtext({ ordtak: 130 }, tal).sv, "Högst 130 ord");
  assert.equal(langdtext({ ordtak: 130 }, tal).en, "At most 130 words");
  const vy = readFileSync(join(ROT, "components", "crm", "app", "iris", "ProduktMejl.tsx"), "utf8");
  assert.doesNotMatch(vy, /tal\((u|upplagg)\.ordtak\)/, "ProduktMejl ska läsa uppläggets längd genom langdtext");
  const forhand = readFileSync(join(ROT, "app", "forhandsvisning", "crm", "svar", "produkter.ts"), "utf8");
  assert.match(forhand, /LANGDTAK\[u\.falt\.langd\] : null/, "förhandsvisningen ska svara som backenden: ordtak null för A och B");
});
