/**
 * Kundtjänstens översikt (steg 5.7, SU-050 till SU-063). Kör: node --test lib/crm/supportoversikt.test.ts
 *
 * Talen räknas som dagens components/snajp/SupportOversikt.tsx räknar dem, ur
 * backendens svar (snajp-support/app/support_oversikt.py).
 */
import { test } from "node:test";
import assert from "node:assert/strict";

import { driftnyckeltal, eskaleradeFack, hanteringsdelar, kategorirader, svarsnyckeltal, svarstidsrader, type Period } from "./supportoversikt.ts";

const period = (extra: Partial<Period> = {}): Period => ({
  inkomna: 100,
  auto: 50,
  godkant: 30,
  manniska: 12,
  vantar: 8,
  svarstid_median: 9,
  inom_timme: 0.8,
  kb_traff: 0.86,
  ...extra
});

test("hur ärendena besvarades: fyra delar i dagens ordning (SU-055)", () => {
  const d = hanteringsdelar(period());
  assert.deepEqual(
    d.map((x) => [x.nyckel, x.antal]),
    [
      ["auto", 50],
      ["godkant", 30],
      ["manniska", 12],
      ["vantar", 8]
    ]
  );
  assert.equal(d[0].namn.sv, "Svarat automatiskt");
  assert.equal(d[1].namn.sv, "Svar efter ditt ja");
  assert.equal(d[2].namn.sv, "Till en människa");
  assert.equal(d[3].namn.sv, "Väntar på svar");
});

test("talen under veckografen: svarsfrekvens, inom en timme och till en människa (SU-054)", () => {
  assert.deepEqual(svarsnyckeltal(period()), { frekvens: 0.8, inomTimme: 0.8, manniska: 0.12 });
  // En tom period har inga andelar, inte noll procent.
  assert.deepEqual(svarsnyckeltal(period({ inkomna: 0, auto: 0, godkant: 0, manniska: 0, inom_timme: null })), { frekvens: null, inomTimme: null, manniska: null });
});

test("svarstiderna: fem hinkar med antal och andel, och inget att visa utan besvarade (SU-058)", () => {
  const r = svarstidsrader([
    { id: "15m", antal: 6 },
    { id: "1h", antal: 2 },
    { id: "4h", antal: 1 },
    { id: "24h", antal: 1 },
    { id: "mer", antal: 0 }
  ]);
  assert.equal(r.total, 10);
  assert.deepEqual(r.rader.map((x) => [x.id, x.antal, x.andel]), [
    ["15m", 6, 0.6],
    ["1h", 2, 0.2],
    ["4h", 1, 0.1],
    ["24h", 1, 0.1],
    ["mer", 0, 0]
  ]);
  assert.equal(r.rader[0].namn.sv, "Under 15 min");
  assert.equal(r.rader[4].namn.en, "More than a day");
  // Ingen tankstreck i texten (INV-UI-001).
  for (const x of r.rader) assert.doesNotMatch(`${x.namn.sv} ${x.namn.en}`, /—/);
  assert.equal(svarstidsrader([]).total, 0);
  assert.equal(svarstidsrader(undefined).total, 0);
});

test("facken: de sex största, resten i Övrigt med sina eskaleringar, och Ej klassad står kvar (SU-056)", () => {
  const k = kategorirader([
    { id: "orderstatus", antal: 30, eskalerade: 1 },
    { id: "leverans", antal: 20, eskalerade: 0 },
    { id: "ovrigt", antal: 9, eskalerade: 2 },
    { id: "betalning", antal: 8, eskalerade: 3 },
    { id: "okand", antal: 7, eskalerade: 0 },
    { id: "reservdelar_bil", antal: 6, eskalerade: 1 },
    { id: "garanti", antal: 5, eskalerade: 1 },
    { id: "utbildning", antal: 2, eskalerade: 1 }
  ]);
  assert.deepEqual(
    k.map((x) => [x.id, x.antal, x.eskalerade]),
    [
      ["orderstatus", 30, 1],
      ["leverans", 20, 0],
      ["betalning", 8, 3],
      ["okand", 7, 0],
      ["reservdelar_bil", 6, 1],
      ["garanti", 5, 1],
      ["ovrigt", 11, 3]
    ]
  );
  assert.deepEqual(kategorirader([]), []);
  // Bara Övrigt: det står ensamt.
  assert.deepEqual(kategorirader([{ id: "ovrigt", antal: 3, eskalerade: 0 }]).map((x) => x.id), ["ovrigt"]);
});

test("till en människa per fack: de fem med flest, med andel, bara när någon finns (SU-062)", () => {
  const e = eskaleradeFack([
    { id: "a", antal: 10, eskalerade: 1 },
    { id: "b", antal: 10, eskalerade: 3 },
    { id: "c", antal: 10, eskalerade: 0 }
  ]);
  assert.equal(e.total, 4);
  assert.deepEqual(e.rader.map((x) => [x.id, x.eskalerade, x.andel]), [
    ["b", 3, 0.75],
    ["a", 1, 0.25]
  ]);
  assert.equal(eskaleradeFack([{ id: "a", antal: 3, eskalerade: 0 }]).total, 0);
});

test("driften: körningar per ärende, kostnad per ärende och andel ur cachen (SU-063)", () => {
  const d = driftnyckeltal({ korningar: 702, cache: 64 }, 228, 1.0);
  assert.equal(Math.round(d.perArende! * 100) / 100, 3.08);
  assert.equal(Math.round(d.usdPerArende! * 10000) / 10000, 0.0044);
  assert.equal(Math.round(d.cacheAndel! * 1000) / 1000, 0.091);
  assert.deepEqual(driftnyckeltal({ korningar: 0, cache: 0 }, 0, 0), { perArende: null, usdPerArende: null, cacheAndel: null });
});
