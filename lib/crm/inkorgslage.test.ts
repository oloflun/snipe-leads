/**
 * Inkorgens läge i listan Inkorgar. Kör: node --test lib/crm/inkorgslage.test.ts
 *
 * Bildfynd B8 (granskningen av P2 2026-12-05): order@exempelbolaget.test
 * visade felet om nekad inloggning och samtidigt "Kopplad" med grön prick.
 * Läget kom bara ur `kan_synka`. En inkorg vars senaste hämtning nekades
 * behöver kopplas om, och säger det.
 */
import { test } from "node:test";
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";

import { INKORGSLAGE, inkorgslage } from "./inkorgslage.ts";

test("en nekad inkorg behöver kopplas om, en utan nyckel väntar, resten är kopplad", () => {
  assert.equal(inkorgslage({ kan_synka: true, behover_kopplas_om: true }), "kopplas_om");
  assert.equal(inkorgslage({ kan_synka: true, behover_kopplas_om: false }), "kopplad");
  assert.equal(inkorgslage({ kan_synka: true }), "kopplad");
  assert.equal(inkorgslage({ kan_synka: false, behover_kopplas_om: true }), "vantar");
  assert.equal(inkorgslage({ kan_synka: false }), "vantar");
});

test("lägena är tvåspråkiga, och omkopplingen är ett varningsläge", () => {
  assert.deepEqual(INKORGSLAGE.kopplas_om.etikett, { sv: "Behöver kopplas om", en: "Needs reconnecting" });
  assert.notEqual(INKORGSLAGE.kopplas_om.ton, "mossa");
  assert.equal(INKORGSLAGE.kopplad.ton, "mossa");
  for (const l of Object.values(INKORGSLAGE)) assert.ok(l.etikett.sv && l.etikett.en);
});

test("listan läser läget ur inkorgslage, inte bara ur kan_synka", () => {
  const sektion = readFileSync(new URL("../../components/crm/app/installningar/InkorgarSektion.tsx", import.meta.url), "utf8");
  assert.match(sektion, /INKORGSLAGE\[inkorgslage\(m\)\]/);
  assert.doesNotMatch(sektion, /m\.kan_synka \? text\(\{ sv: "Kopplad"/);
  const mock = readFileSync(new URL("../../app/forhandsvisning/crm/svar/support.ts", import.meta.url), "utf8");
  assert.match(mock, /behover_kopplas_om/);
});

// Bildfynd B9: tomläget för Inkorgar hade ett mycket högt tomrum. Byggstenen
// EmptyState har sin egen luft; här lades 40 px till över och under (py-10).
// Den lokala luften tas bort; byggstenens egen står kvar.
test("tomläget för Inkorgar lägger ingen egen luft utöver byggstenens", () => {
  const sektion = readFileSync(new URL("../../components/crm/app/installningar/InkorgarSektion.tsx", import.meta.url), "utf8");
  const rad = sektion.match(/<div id="inkorgar-tomt"[^>]*>/);
  assert.ok(rad);
  assert.doesNotMatch(rad[0], /\bpy-(?:[3-9]|1\d)\b/);
});
