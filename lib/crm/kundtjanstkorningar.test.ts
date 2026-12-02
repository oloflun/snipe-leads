/**
 * Kundtjänstens körningar, dygnsbudget och per dag i Support-översikten
 * (steg 5.13, OV-024, OV-028 till OV-030, OV-038, OV-039, OV-041).
 * Kör: node --test lib/crm/kundtjanstkorningar.test.ts
 *
 * Facit för beteendet är dagens components/dashboard/Aktivitet.tsx (supportTal,
 * kpiBudget, kpiOverlamnade, PerDag) och svarets form app/api/usage.py.
 */
import { test } from "node:test";
import assert from "node:assert/strict";

import { PER_DAG_VISAS, budgetlage, kundtjanstkorningar, overlamnadeTal, visaDriftdata } from "./kundtjanstkorningar.ts";

/** Onsdag 2 december 2026 klockan 10, lokal tid. */
const NU = new Date(2026, 11, 2, 10, 0).getTime();
const datum = (dagarSedan: number) => {
  const d = new Date(NU - dagarSedan * 864e5);
  return `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, "0")}-${String(d.getDate()).padStart(2, "0")}`;
};
const dag = (dagarSedan: number, korningar: number, test = 0, tin = 100_000, tut = 10_000) => ({
  datum: datum(dagarSedan),
  korningar,
  korningar_test: test,
  tokens_in: tin,
  tokens_out: tut
});

test("perioden: de 28 senaste dygnen mot de 28 före, testkörningar för sig", () => {
  const t = kundtjanstkorningar([dag(0, 5, 2), dag(10, 3), dag(27, 1), dag(29, 4), dag(40, 6, 1), dag(57, 9)], NU);
  assert.equal(t.nu.korningar, 9);
  assert.equal(t.nu.test, 2);
  assert.equal(t.forra.korningar, 10);
  assert.equal(t.forra.test, 1);
  // Dag 29 hör till perioden före, dag 57 till ingen av dem (dagen räknas klockan 12, som facit).
});

test("körningar per dygn räknar körningarna utan test", () => {
  const t = kundtjanstkorningar([dag(1, 4), dag(2, 0, 2)], NU);
  assert.equal(t.perDygn, 4 / 28);
  // Ingen kostnad räknas: listpriset gäller inte driftens modell (granskningen 2026-12-02).
  assert.equal("kostnad" in t.nu, false);
});

test("jämförelsen mot förra perioden: procent, eller ingen när förra perioden var tom", () => {
  assert.equal(kundtjanstkorningar([dag(1, 15), dag(30, 10)], NU).jamforelse, 50);
  assert.equal(kundtjanstkorningar([dag(1, 5), dag(30, 10)], NU).jamforelse, -50);
  assert.equal(kundtjanstkorningar([dag(1, 5)], NU).jamforelse, null);
  // Testkörningar ingår inte i jämförelsen, som i talet.
  assert.equal(kundtjanstkorningar([dag(1, 10, 9), dag(30, 10)], NU).jamforelse, 0);
});

test("åtta kalenderveckor, äldst först, med körningar och testkörningar per vecka", () => {
  const t = kundtjanstkorningar([dag(0, 5, 2), dag(1, 1), dag(7, 3, 1), dag(70, 9)], NU);
  assert.equal(t.veckor.length, 8);
  assert.equal(t.veckor[7].week, "v49");
  assert.equal(t.veckor[0].week, "v42");
  // Den 2 och 1 december ligger i v49, den 25 november i v48.
  assert.deepEqual([t.veckor[7].korningar, t.veckor[7].korningar_test], [6, 2]);
  assert.deepEqual([t.veckor[6].korningar, t.veckor[6].korningar_test], [3, 1]);
  assert.equal(t.harNagot, true);
  assert.equal(kundtjanstkorningar([], NU).harNagot, false);
});

test("veckornas namn följer ISO-veckan över årsskiftet", () => {
  // Onsdag 6 januari 2027: veckan är v1 och veckan före v53 (2026 har 53 veckor).
  const t = kundtjanstkorningar([], new Date(2027, 0, 6, 10, 0).getTime());
  assert.deepEqual(t.veckor.slice(-3).map((v) => v.week), ["v52", "v53", "v1"]);
});

test("bara testkörningar räknas som något att visa i veckorna", () => {
  assert.equal(kundtjanstkorningar([dag(2, 0, 3)], NU).harNagot, true);
});

test("per dag: dagarna med körningar de senaste 30 dygnen, nyast först", () => {
  const t = kundtjanstkorningar([dag(31, 2), dag(3, 1), dag(0, 4), dag(29, 2)], NU);
  assert.deepEqual(t.dagar.map((d) => d.datum), [datum(0), datum(3), datum(29)]);
  assert.equal("kostnad" in t.dagar[0], false);
  assert.equal(t.storstaDag, 4);
  assert.equal(PER_DAG_VISAS, 10);
});

test("dygnsbudgeten: andel av taket, nära vid 80 procent, nådd vid 100", () => {
  assert.deepEqual(budgetlage({ tak: 0, forbrukat_24h: 500 }), { andel: null, procent: null, lage: "utanTak" });
  assert.deepEqual(budgetlage({ tak: 1000, forbrukat_24h: 150 }), { andel: 0.15, procent: 15, lage: "ok" });
  assert.equal(budgetlage({ tak: 1000, forbrukat_24h: 799 }).lage, "ok");
  assert.equal(budgetlage({ tak: 1000, forbrukat_24h: 800 }).lage, "nara");
  assert.equal(budgetlage({ tak: 1000, forbrukat_24h: 1000 }).lage, "nadd");
  // Över taket står andelen som den är; ringen eller stapeln tar högst 100 procent.
  assert.deepEqual(budgetlage({ tak: 1000, forbrukat_24h: 1250 }), { andel: 1.25, procent: 125, lage: "nadd" });
});

test("överlämnade samtal: alla, väntar och vilande som Överlämnade, de senaste 28 dygnen och testsamtalen", () => {
  const iso = (dygn: number) => new Date(NU - dygn * 864e5).toISOString();
  const t = overlamnadeTal(
    [
      { customer_id: "a", aktiv: true, overlamnad_at: iso(1), is_test: true },
      { customer_id: "b", aktiv: false, overlamnad_at: iso(5) },
      { customer_id: "c", overlamnad_at: iso(40) },
      { customer_id: "d", aktiv: false, overlamnad_at: null }
    ],
    NU
  );
  // Testsamtalen räknas med, som i Överlämnade och menyns räknare, och sägs för sig.
  assert.deepEqual(t, { alla: 4, vantar: 2, vilande: 2, senaste: 2, test: 1 });
});

test("driftdata (tokens, modell) bara för plattformsadmin i vyn admin", () => {
  assert.equal(visaDriftdata({ isPlatformAdmin: true, vy: "admin" }), true);
  assert.equal(visaDriftdata({ isPlatformAdmin: true, vy: "kund" }), false);
  assert.equal(visaDriftdata({ isPlatformAdmin: true, vy: "demo" }), false);
  assert.equal(visaDriftdata({ isPlatformAdmin: false, vy: "admin" }), false);
});
