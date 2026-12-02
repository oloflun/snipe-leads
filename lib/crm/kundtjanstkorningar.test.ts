/**
 * Kundtjänstens körningar, kostnad, dygnsbudget och per dag i Support-översikten
 * (steg 5.13, OV-024, OV-028 till OV-030, OV-038, OV-039, OV-041).
 * Kör: node --test lib/crm/kundtjanstkorningar.test.ts
 *
 * Facit för beteendet är dagens components/dashboard/Aktivitet.tsx (supportTal,
 * kpiBudget, kpiOverlamnade, PerDag) och svarets form app/api/usage.py.
 */
import { test } from "node:test";
import assert from "node:assert/strict";

import {
  PER_DAG_VISAS,
  budgetlage,
  isoVecka,
  kronor,
  kundtjanstkorningar,
  overlamnadeTal,
  visaDriftdata
} from "./kundtjanstkorningar.ts";

/** Samma listpris som lib/admin/halsa.ts (7,14 och 35,71 kr per miljon tokens). */
const listpris = (tin: number, tut: number) => (tin / 1_000_000) * 7.14 + (tut / 1_000_000) * 35.71;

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

test("isoVecka ger samma vecka som lib/admin/statistik", () => {
  assert.equal(isoVecka(new Date(Date.UTC(2026, 11, 2))), 49);
  assert.equal(isoVecka(new Date(Date.UTC(2026, 0, 1))), 1);
});

test("perioden: de 28 senaste dygnen mot de 28 före, testkörningar för sig", () => {
  const t = kundtjanstkorningar([dag(0, 5, 2), dag(10, 3), dag(27, 1), dag(29, 4), dag(40, 6, 1), dag(57, 9)], listpris, NU);
  assert.equal(t.nu.korningar, 9);
  assert.equal(t.nu.test, 2);
  assert.equal(t.nu.tokensIn, 300_000);
  assert.equal(t.forra.korningar, 10);
  // Dag 29 hör till perioden före, dag 57 till ingen av dem (dagen räknas klockan 12, som facit).
});

test("kostnaden räknas som dagens app: tokens in och ut till listpris, i kronor", () => {
  const t = kundtjanstkorningar([dag(1, 4, 0, 1_000_000, 100_000), dag(2, 0, 2, 500_000, 50_000)], listpris, NU);
  assert.equal(Math.round(t.nu.kostnad * 1000) / 1000, Math.round(listpris(1_500_000, 150_000) * 1000) / 1000);
  // Kostnad per körning delar med körningarna utan test, som facit.
  assert.equal(t.perKorning, t.nu.kostnad / 4);
  assert.equal(t.perDygn, 4 / 28);
});

test("kostnad per körning saknas när ingen körning gjorts", () => {
  const t = kundtjanstkorningar([dag(1, 0, 3)], listpris, NU);
  assert.equal(t.perKorning, null);
});

test("åtta kalenderveckor, äldst först, med körningar och testkörningar per vecka", () => {
  const t = kundtjanstkorningar([dag(0, 5, 2), dag(1, 1), dag(7, 3, 1), dag(70, 9)], listpris, NU);
  assert.equal(t.veckor.length, 8);
  assert.equal(t.veckor[7].week, "v49");
  assert.equal(t.veckor[0].week, "v42");
  // Den 2 och 1 december ligger i v49, den 25 november i v48.
  assert.deepEqual([t.veckor[7].korningar, t.veckor[7].korningar_test], [6, 2]);
  assert.deepEqual([t.veckor[6].korningar, t.veckor[6].korningar_test], [3, 1]);
  assert.equal(t.harNagot, true);
  assert.equal(kundtjanstkorningar([], listpris, NU).harNagot, false);
});

test("bara testkörningar räknas som något att visa i veckorna", () => {
  assert.equal(kundtjanstkorningar([dag(2, 0, 3)], listpris, NU).harNagot, true);
});

test("per dag: dagarna med körningar de senaste 30 dygnen, nyast först, med kostnaden", () => {
  const t = kundtjanstkorningar([dag(31, 2), dag(3, 1), dag(0, 4), dag(29, 2)], listpris, NU);
  assert.deepEqual(t.dagar.map((d) => d.datum), [datum(0), datum(3), datum(29)]);
  assert.equal(t.dagar[0].kostnad, listpris(100_000, 10_000));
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

test("överlämnade samtal: alla, väntar och vilande som Överlämnade, och de senaste 28 dygnen", () => {
  const iso = (dygn: number) => new Date(NU - dygn * 864e5).toISOString();
  const t = overlamnadeTal(
    [
      { customer_id: "a", aktiv: true, overlamnad_at: iso(1) },
      { customer_id: "b", aktiv: false, overlamnad_at: iso(5) },
      { customer_id: "c", overlamnad_at: iso(40) },
      { customer_id: "d", aktiv: false, overlamnad_at: null }
    ],
    NU
  );
  assert.deepEqual(t, { alla: 4, vantar: 2, vilande: 2, senaste: 2 });
});

test("kronor som dagens app: två decimaler och kr på båda språken", () => {
  assert.equal(kronor(1.5, "sv"), "1,50 kr");
  assert.equal(kronor(1.5, "en"), "1.50 kr");
  assert.equal(kronor(0, "sv"), "0,00 kr");
});

test("driftdata (tokens, modell) bara för plattformsadmin i vyn admin", () => {
  assert.equal(visaDriftdata({ isPlatformAdmin: true, vy: "admin" }), true);
  assert.equal(visaDriftdata({ isPlatformAdmin: true, vy: "kund" }), false);
  assert.equal(visaDriftdata({ isPlatformAdmin: true, vy: "demo" }), false);
  assert.equal(visaDriftdata({ isPlatformAdmin: false, vy: "admin" }), false);
});
