/**
 * Varje Skriv om-knapp har en egen beskrivning på båda språken (fel 2 i
 * docs/crm/plan-2026-12-04/underlag-3-fem-fel.md, Anton 2026-12-03).
 *
 * `STUDIOVAL` läses ur källan: utkast.ts importerar via `@/`, som nodens testkörare
 * inte löser.
 */
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { dirname, join } from "node:path";
import { test } from "node:test";
import { fileURLToPath } from "node:url";
import { RIKTNINGAR } from "../arenden.ts";

const kalla = readFileSync(join(dirname(fileURLToPath(import.meta.url)), "utkast.ts"), "utf8");
const block = kalla.slice(kalla.indexOf("export const STUDIOVAL"), kalla.indexOf("export const DIREKTA"));
const STUDIOVAL = [...block.matchAll(/v: "(\w+)",\s*namn: \{[^}]*\},\s*beskrivning: \{ sv: "([^"]+)", en: "([^"]+)" \}/g)].map((m) => ({
  v: m[1],
  beskrivning: { sv: m[2], en: m[3] }
}));

test("alla åtta val i Email Studio har en beskrivning", () => {
  assert.deepEqual(
    STUDIOVAL.map((v) => v.v),
    ["shorter", "improve", "personalize", "rewrite", "translate", "ab_variants", "followup", "analyze"]
  );
});

test("varje val har en beskrivning på svenska och engelska", () => {
  for (const val of [...STUDIOVAL, ...RIKTNINGAR]) {
    assert.ok(val.beskrivning.sv.length > 20 && val.beskrivning.en.length > 20, val.v);
    assert.notEqual(val.beskrivning.sv, val.beskrivning.en, val.v);
    assert.ok(val.beskrivning.sv.endsWith(".") && val.beskrivning.en.endsWith("."), val.v);
  }
});

test("beskrivningarna skiljer sig åt inom varje lista", () => {
  for (const lista of [STUDIOVAL, RIKTNINGAR]) {
    const texter = lista.map((v) => v.beskrivning.sv);
    assert.equal(new Set(texter).size, texter.length);
  }
});

test("Översätt lovar ingen riktning förrän den är prövad", () => {
  const oversatt = STUDIOVAL.find((v) => v.v === "translate");
  assert.ok(oversatt);
  assert.doesNotMatch(oversatt.beskrivning.sv, /till (svenska|engelska)/);
});
