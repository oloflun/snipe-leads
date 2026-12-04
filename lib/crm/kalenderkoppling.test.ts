/**
 * Kalenderkopplingen (planen 2026-12-04, del F): läget sektionen ritar, utfallet efter
 * återanropet och adressen tillbaka, och att upplysningen före samtycket finns på båda språken.
 *
 * Kör: node --test lib/crm/kalenderkoppling.test.ts
 */
import assert from "node:assert/strict";
import { test } from "node:test";
import {
  ATERKOMST_UTFALL,
  BEHORIGHETER,
  KALENDER_LEVERANTORER,
  UPPLYSNING,
  aterkomstUtfall,
  kalenderAterkomstMal,
  kalenderlage,
  type Kalenderkoppling
} from "./kalenderkoppling.ts";

const koppling = (lage: Kalenderkoppling["lage"]): Kalenderkoppling => ({
  id: "k1",
  leverantor: "microsoft",
  leverantor_namn: "Microsoft 365",
  konto_epost: "kim@exempel.test",
  behorigheter: [],
  lage,
  senaste_fel: null,
  kopplad_at: null,
  aterkallas_hos_leverantoren: false
});

test("läget: inte kopplad, kopplad och behöver kopplas om", () => {
  assert.equal(kalenderlage(null).lage, "inte_kopplad");
  assert.equal(kalenderlage({ kopplingar: [] }).lage, "inte_kopplad");
  assert.equal(kalenderlage({ kopplingar: [koppling("aktiv")] }).lage, "kopplad");
  assert.equal(kalenderlage({ kopplingar: [koppling("behover_kopplas_om")] }).lage, "behover_kopplas_om");
  // En aktiv går före en som behöver kopplas om.
  assert.equal(kalenderlage({ kopplingar: [koppling("behover_kopplas_om"), { ...koppling("aktiv"), id: "k2" }] }).koppling?.id, "k2");
});

test("adressen tillbaka bär bara en känd form av utfallet", () => {
  assert.equal(kalenderAterkomstMal("kopplad"), "/dashboard/installningar/kalender?kalender=kopplad");
  assert.equal(kalenderAterkomstMal("<script>"), "/dashboard/installningar/kalender?kalender=ogiltigt_tillstand");
});

test("varje utfall har en text på båda språken, och ett okänt blir det allmänna", () => {
  for (const [kod, u] of Object.entries(ATERKOMST_UTFALL)) {
    assert.ok(u.text.sv && u.text.en && u.text.sv !== u.text.en, kod);
  }
  assert.equal(aterkomstUtfall(null), null);
  assert.deepEqual(aterkomstUtfall("nagot_annat"), ATERKOMST_UTFALL.ogiltigt_tillstand);
  assert.equal(aterkomstUtfall("kopplad")?.fel, false);
});

test("upplysningen före samtycket och behörigheterna finns på båda språken", () => {
  assert.ok(UPPLYSNING.punkter.length >= 3);
  for (const p of [UPPLYSNING.rubrik, ...UPPLYSNING.punkter]) assert.ok(p.sv && p.en && p.sv !== p.en);
  assert.ok(UPPLYSNING.punkter.some((p) => /språkmodell/.test(p.sv) && /language model/.test(p.en)));
  for (const l of KALENDER_LEVERANTORER) assert.ok(BEHORIGHETER[l].length > 0, l);
  assert.deepEqual(BEHORIGHETER.google.map((b) => b.namn).sort(), ["calendar.events.owned", "calendar.freebusy"]);
  assert.deepEqual(BEHORIGHETER.microsoft.map((b) => b.namn).sort(), ["Calendars.ReadWrite", "offline_access"]);
});
