/**
 * Felrapporterna, demoförfrågningarna och de eskalerade ärendena på Admin-översikten.
 * Kör: node --test "lib/**\/*.test.ts"
 *
 * Det som avgör att mejlets länk når rätt post och att listorna säger samma sak som
 * talen: uppdelningen, filtret som visar ett öppnat ärende, de första raderna med det
 * valda kvar, demofälten och summan per kund.
 */
import assert from "node:assert/strict";
import { test } from "node:test";
import { oppnaFelrapporter, nyaDemoforfragningar, oppnaStoppade } from "./admin.ts";
import {
  VISA_FORST,
  arendeUrAdress,
  delaArenden,
  demofalt,
  eskaleradePerKund,
  filterSomVisar,
  forstaRader,
  lageston,
  ordnaDemo,
  stoppetsRad,
  summaEskalerade
} from "./adminfelrapporter.ts";
import type { Arendestatus } from "../admin/plattformsarenden.ts";

const rad = (id: string, status: Arendestatus, timmar: number, demoforfragan = false) => {
  const tid = new Date(Date.UTC(2026, 11, 3, 12) - timmar * 36e5).toISOString();
  return { id, status, created_at: tid, updated_at: tid, demoforfragan };
};

test("felrapporterna och demoförfrågningarna delas, och talen i kortet räknar samma rader", () => {
  const alla = [rad("a", "mottagen", 1), rad("b", "stangd", 2), rad("c", "mottagen", 3, true), rad("d", "stangd", 4, true), rad("e", "undersoks", 5)];
  const { felrapporter, demo } = delaArenden(alla);
  assert.deepEqual(felrapporter.map((x) => x.id), ["a", "b", "e"]);
  assert.deepEqual(demo.map((x) => x.id), ["c", "d"]);
  // Talet Felrapporter, öppna är de öppna i felrapportlistan, och talet för demo de mottagna i demolistan.
  assert.equal(oppnaFelrapporter(alla), felrapporter.filter((x) => x.status !== "stangd" && x.status !== "i_main").length);
  assert.equal(nyaDemoforfragningar(alla), demo.filter((x) => x.status === "mottagen").length);
});

test("ett ärende ur adressen som filtret döljer visas under Alla", () => {
  assert.equal(filterSomVisar("mottagen", "oppna"), "oppna");
  assert.equal(filterSomVisar("stangd", "oppna"), "alla");
  assert.equal(filterSomVisar("redo_att_testa", "hos_oss"), "alla");
  assert.equal(filterSomVisar("redo_att_testa", "hos_kunden"), "hos_kunden");
  assert.equal(filterSomVisar("i_main", "klara"), "klara");
});

test("listan visar de första raderna, och det valda ärendet står alltid med", () => {
  const rader = Array.from({ length: VISA_FORST + 3 }, (_, i) => ({ id: `r${i}` }));
  assert.equal(forstaRader(rader, false, null).length, VISA_FORST);
  assert.equal(forstaRader(rader, true, null).length, rader.length);
  const sista = rader[rader.length - 1].id;
  const med = forstaRader(rader, false, sista);
  assert.equal(med.length, VISA_FORST + 1);
  assert.equal(med[med.length - 1].id, sista);
  // Ett valt ärende som redan står bland de första läggs inte till en gång till.
  assert.equal(forstaRader(rader, false, "r0").length, VISA_FORST);
  // Ett id som inte finns i listan ändrar ingenting.
  assert.equal(forstaRader(rader, false, "finns-inte").length, VISA_FORST);
  assert.equal(forstaRader([{ id: "x" }], false, "x").length, 1);
});

test("demoförfrågningarna står öppna först, senast ändrad överst", () => {
  const ordnade = ordnaDemo([rad("gammal", "mottagen", 30, true), rad("stangd", "stangd", 1, true), rad("ny", "mottagen", 2, true), rad("pagar", "undersoks", 5, true)]);
  assert.deepEqual(ordnade.map((x) => x.id), ["ny", "pagar", "gammal", "stangd"]);
});

test("demofälten läses ur förfrågans första rader, aldrig ur meddelandet", () => {
  const hande = [
    "Namn: Kim Exempel",
    "Företag: Exempelbolaget AB",
    "E-post: kim@exempelbolaget.test",
    "Tid som passar: (inte angivet)",
    "Från sidan: /boka-demo",
    "",
    "Vad de vill titta på:",
    "  Namn: Någon annan",
    "  E-post: annan@exempel.test"
  ].join("\n");
  assert.deepEqual(demofalt(hande), { namn: "Kim Exempel", foretag: "Exempelbolaget AB", epost: "kim@exempelbolaget.test", tid: null });
  assert.deepEqual(demofalt(""), { namn: null, foretag: null, epost: null, tid: null });
  assert.equal(demofalt("Företag: (inte angivet)").foretag, null);
});

test("prickens ton följer vem som har nästa drag", () => {
  assert.equal(lageston("mottagen"), "ockra");
  assert.equal(lageston("rattning_pagar"), "ockra");
  assert.equal(lageston("kund_godkand"), "ockra");
  assert.equal(lageston("behover_mer"), "bla");
  assert.equal(lageston("redo_att_testa"), "bla");
  assert.equal(lageston("i_main"), "mossa");
  assert.equal(lageston("stangd"), "mineral");
});

test("eskalerade ärenden per kund: flest först, och summan är talet i kortet", () => {
  const tenants = [
    { id: "1", name: "Östra Exempel AB", slug: "ostra", escalated: 2 },
    { id: "2", name: "Exempelbolaget AB", slug: "exempel", escalated: 6 },
    { id: "3", name: "Tyst AB", slug: "tyst", escalated: 0 },
    { id: "4", name: "Ängens Exempel AB", slug: null, escalated: 2 },
    { id: "5", name: "Utan fält AB", slug: "utan" }
  ];
  const kunder = eskaleradePerKund(tenants);
  assert.deepEqual(kunder.map((k) => k.id), ["2", "4", "1"]);
  assert.equal(summaEskalerade(kunder), tenants.reduce((s, t) => s + (t.escalated ?? 0), 0));
  assert.deepEqual(eskaleradePerKund([]), []);
});

test("ärendets id ur mejlets länk", () => {
  assert.equal(arendeUrAdress("00000000-0000-4000-a000-000000000001"), "00000000-0000-4000-a000-000000000001");
  assert.equal(arendeUrAdress("  a-1 "), "a-1");
  assert.equal(arendeUrAdress(""), null);
  assert.equal(arendeUrAdress(null), null);
  assert.equal(arendeUrAdress("<script>"), null);
  assert.equal(arendeUrAdress("x".repeat(65)), null);
});

test("stoppade utskick är en egen lista och räknas inte bland felrapporterna (P4)", () => {
  const stopp = (id: string, status: Arendestatus) => ({ ...rad(id, status, 1), stoppat_utskick: true });
  const alla = [rad("a", "mottagen", 1), stopp("s1", "mottagen"), stopp("s2", "stangd"), rad("c", "mottagen", 3, true)];
  const { felrapporter, stoppade, demo } = delaArenden(alla);
  assert.deepEqual(felrapporter.map((x) => x.id), ["a"]);
  assert.deepEqual(stoppade.map((x) => x.id), ["s1", "s2"]);
  assert.deepEqual(demo.map((x) => x.id), ["c"]);
  assert.equal(oppnaFelrapporter(alla), 1);
  assert.equal(oppnaStoppade(alla), 1);
});

test("stoppets rad: kravets rubrik ur backendens beredskap och räknarna, utan något annat (granskningen 2026-12-06)", () => {
  // Ett ärende per kund och krav: backenden (adminvy) skickar rubriken ur beredskap.KRAV och räknarna.
  const rubrik = { sv: "Hur ni skickar mejl", en: "How you send email" };
  const stopp = { krav: "mejlval", rubrik, antal: 14, dygn: 3, forst: "2026-12-04", senast: "2026-12-06" };
  assert.deepEqual(stoppetsRad({ gjorde: "Utskicken stoppas av kravet mejlval.", stopp }), {
    krav: "mejlval", rubrik, antal: 14, dygn: 3, senast: "2026-12-06"
  });
  // Ett äldre ärende (ett per dygn, före rättningen) utan räknare: kravet och dagen ur raden.
  assert.deepEqual(stoppetsRad({ gjorde: "Utskicken stoppas av kravet policylank (2026-12-05)." }), {
    krav: "policylank", rubrik: null, antal: 1, dygn: 1, senast: "2026-12-05"
  });
  assert.deepEqual(stoppetsRad({ gjorde: "något annat" }), { krav: null, rubrik: null, antal: 1, dygn: 1, senast: null });
});

test("rubriken i listan räknar de öppna stoppade utskicken, översikten visar dem, kravnamnen kommer ur backenden", async () => {
  const { readFileSync } = await import("node:fs");
  const las = (v: string) => readFileSync(new URL(v, import.meta.url), "utf8");
  const listor = las("../../components/crm/app/admin/Felrapportlistor.tsx");
  assert.doesNotMatch(listor, /KRAVNAMN/);
  assert.doesNotMatch(listor, /antal=\{rapporter\.data \? tal\(stoppade\.length\)/);
  assert.match(listor, /oppnaStoppade\(stoppade\)/);
  assert.match(listor, /stoppetsRad\(x\)/);
  assert.match(listor, /sv: `\$\{tal\(rad\.dygn\)\} dygn/);
  assert.match(las("../../components/crm/app/admin/AdminOversiktVy.tsx"), /oppnaStoppade\(rapporter\.data\)/);
  // Den gamla adminvyn erbjuder bara Undersöks och Stäng utan meddelande, som för en demoförfrågan.
  assert.match(las("../../components/admin/Felrapporter.tsx"), /atgarderFor\(arende\.status, arende\.demoforfragan === true \|\| arende\.stoppat_utskick === true\)/);
});

test("Felrapportlistor visar Stoppade utskick som en egen lista, på båda språken (P4)", async () => {
  const { readFileSync } = await import("node:fs");
  const kalla = readFileSync(new URL("../../components/crm/app/admin/Felrapportlistor.tsx", import.meta.url), "utf8");
  assert.match(kalla, /id=\{ANKARE\.stoppade\}/);
  assert.match(kalla, /sv: "Stoppade utskick", en: "Stopped emails"/);
  assert.match(kalla, /stoppade/);
});
