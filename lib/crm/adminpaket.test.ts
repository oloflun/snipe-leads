/**
 * Paket och avtal i Snajp CRM (steg 5.16). Kör: node --test "lib/**\/*.test.ts"
 *
 * Det som avgör att admin byter rätt sak: testkunderna står inte med, kontoläget
 * härleds för äldre svar, paketvärdet räknar bara aktiva med ett exakt paket, bytet
 * går i två steg och Kvittohanteraren följer bara med Support.
 */
import assert from "node:assert/strict";
import { test } from "node:test";
import { ATERAKTIVERING, avtal, bytesbesked, kontohandlingar, kontolage, orsakOk, ORSAK_MAX, paketcell, paketval, sammanfattaPaket, sorteraPaNamn, utanTestkunder, vaxlaTillagg, type Paketdel } from "./adminpaket.ts";

const LEADS: Paketdel = { id: "leads", namn: "Leads", prisPerManad: 4990 };
const SUPPORT: Paketdel = { id: "support", namn: "Support", prisPerManad: 3990 };
const DUO: Paketdel = { id: "duo", namn: "Duo", prisPerManad: null };
const PAKET = [LEADS, SUPPORT, DUO];
const PRODUKTER: Record<string, string[]> = { leads: ["leads"], support: ["support"], duo: ["leads", "support"] };
const produkterFor = (id: string) => PRODUKTER[id] ?? [];
const paketFor = (p: string[] | null | undefined): Paketdel | null => {
  const utan = (p ?? []).filter((x) => x !== "bookkeeping").sort().join(",");
  return PAKET.find((k) => [...PRODUKTER[k.id]].sort().join(",") === utan) ?? null;
};

test("testkunderna står inte med, men slugen testkund utan bindestreck gör det", () => {
  const rader = [{ slug: "testkund-a" }, { slug: "testkund" }, { slug: "kund" }, { slug: null }];
  assert.deepEqual(utanTestkunder(rader).map((r) => r.slug), ["testkund", "kund", null]);
});

test("kontoläget är backendens status, annars härlett ur active", () => {
  assert.equal(kontolage({ status: "pausad", active: false }), "pausad");
  assert.equal(kontolage({ status: null, active: false }), "avstangd");
  assert.equal(kontolage({}), "aktiv");
});

test("sorterat på namn med svensk ordning", () => {
  assert.deepEqual(sorteraPaNamn([{ name: "Örn AB" }, { name: "Ask AB" }, { name: "Ärla AB" }]).map((r) => r.name), ["Ask AB", "Ärla AB", "Örn AB"]);
});

test("paketcellen: paket med kvitto, eget urval och ingen arbetsyta", () => {
  assert.deepEqual(paketcell({ products: ["support", "bookkeeping"] }, paketFor), { typ: "paket", paket: SUPPORT, kvitto: true });
  assert.deepEqual(paketcell({ products: ["bookkeeping"] }, paketFor), { typ: "eget", produkter: ["bookkeeping"] });
  assert.deepEqual(paketcell({ products: null }, paketFor), { typ: "ingen" });
  assert.deepEqual(paketcell({ products: [] }, paketFor), { typ: "ingen" });
});

test("avtalet: signerat före provperioden, annars inget", () => {
  assert.deepEqual(avtal({ avtal_signerat: "2026-05-01T10:00:00Z", trial_slut: "2026-12-01" }), { typ: "avtal", datum: "2026-05-01" });
  assert.deepEqual(avtal({ trial_slut: "2026-12-01" }), { typ: "trial", datum: "2026-12-01" });
  assert.deepEqual(avtal({}), { typ: "inget" });
});

test("sammanfattningen räknar lägen och bara aktiva med exakt paket i månadsvärdet", () => {
  const s = sammanfattaPaket(
    [
      { products: ["leads"], status: "aktiv" },
      { products: ["leads"], active: true },
      { products: ["support"], status: "pausad" },
      { products: ["bookkeeping"], status: "aktiv" },
      { products: ["leads", "support"], active: false }
    ],
    paketFor
  );
  assert.equal(s.totalt, 5);
  assert.equal(s.aktiva, 3);
  assert.equal(s.pausade, 1);
  assert.equal(s.avslutade, 1);
  assert.equal(s.manadsvarde, 2 * 4990);
  assert.deepEqual(s.perPaket.map((p) => [p.nyckel, p.antal]), [["leads", 2], ["eget", 1]]);
});

test("paketbytet: ett val visar knappen, det nuvarande väljer av", () => {
  const forr = { aktuellt: LEADS, valt: null, kvittoVal: false, aktuelltKvitto: false };
  assert.equal(paketval(forr, PAKET, produkterFor).andrat, false);
  const val = paketval({ ...forr, valt: "duo" }, PAKET, produkterFor);
  assert.equal(val.kandidat?.id, "duo");
  assert.equal(val.andrat, true);
  assert.equal(val.byter, true);
  assert.equal(val.kandidatHarSupport, true);
});

test("Kvittohanteraren följer bara med ett paket som har Support", () => {
  const utan = paketval({ aktuellt: LEADS, valt: null, kvittoVal: true, aktuelltKvitto: false }, PAKET, produkterFor);
  assert.equal(utan.kvittoEfter, false);
  assert.equal(utan.andrat, false);
  const med = paketval({ aktuellt: SUPPORT, valt: null, kvittoVal: true, aktuelltKvitto: false }, PAKET, produkterFor);
  assert.equal(med.kvittoEfter, true);
  assert.equal(med.andrat, true);
  assert.equal(med.byter, false);
  // Byte från Support med tillägget till Leads tar bort tillägget: det är en ändring.
  const bort = paketval({ aktuellt: SUPPORT, valt: "leads", kvittoVal: true, aktuelltKvitto: true }, PAKET, produkterFor);
  assert.equal(bort.kvittoEfter, false);
  assert.equal(bort.andrat, true);
});

test("utan arbetsyta finns inget att byta", () => {
  assert.equal(paketval({ aktuellt: null, valt: null, kvittoVal: false, aktuelltKvitto: false }, PAKET, produkterFor).andrat, false);
});

test("beskedet säger paketet och tillägget på båda språken", () => {
  const b = bytesbesked("Exempelbolaget AB", "Duo", true);
  assert.match(b.sv, /har nu Duo med Kvittohanteraren/);
  assert.match(b.en, /now has Duo with the receipt agent/);
});

test("kontolägets handlingar och orsaken", () => {
  assert.deepEqual(kontohandlingar("aktiv"), ["pausa", "avsluta"]);
  assert.deepEqual(kontohandlingar("pausad"), ["oppna", "avsluta"]);
  assert.deepEqual(kontohandlingar("avstangd"), ["oppna"]);
  assert.equal(orsakOk("  "), false);
  assert.equal(orsakOk("x".repeat(ORSAK_MAX + 1)), false);
  assert.equal(orsakOk("Betalar inte"), true);
  assert.equal(ATERAKTIVERING.pausad, "Pausen hävd från paketfliken.");
});

test("en växling rör bara sitt tillägg", () => {
  assert.deepEqual(vaxlaTillagg(["inbox", "crm"], "vision", true), ["inbox", "crm", "vision"]);
  assert.deepEqual(vaxlaTillagg(["inbox", "crm"], "inbox", false), ["crm"]);
  assert.deepEqual(vaxlaTillagg(["inbox"], "inbox", true), ["inbox"]);
});

test("steg 7: fältet testlage avgör när svaret bär det, annars prefixet", () => {
  const rader = [
    { slug: "testkund-a", testlage: true },
    { slug: "testkund-b", testlage: false },
    { slug: "testkund-c" },
    { slug: "kund", testlage: false }
  ];
  assert.deepEqual(utanTestkunder(rader).map((r) => r.slug), ["testkund-b", "kund"]);
});
