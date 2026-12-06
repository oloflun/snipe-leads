/**
 * Dialogernas bakgrund i mörkt läge (granskningen av P2 2026-12-05, bildfynd B1).
 * Kör: node --test lib/crm/astryx/overlay.test.ts
 *
 * `--color-overlay` var `--ink` med 40 % alfa. I mörkt läge är --ink den ljusa
 * texttonen (app/globals.css), så varje dialog tvättade sidan bakom sig grå i
 * stället för att dämpa den. Bakgrunden ska vara mörk i båda lägena, som Astryx
 * egen (`light-dark(#01122866, #11111299)`).
 */
import { test } from "node:test";
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";

const kalla = readFileSync(new URL("./snajpTema.ts", import.meta.url), "utf8");
const byggd = readFileSync(new URL("./snajp.css", import.meta.url), "utf8");

function overlay(text: string): string {
  const m = text.match(/--color-overlay["']?\s*:\s*([^;\n]+)/);
  assert.ok(m, "--color-overlay saknas");
  return m[1].trim();
}

test("dialogens bakgrund är mörk i mörkt läge: --paper, aldrig --ink", () => {
  const v = overlay(byggd);
  const delar = v.match(/^light-dark\((.*),\s*(oklch\(var\(--[a-z0-9]+\)[^)]*\))\)$/);
  assert.ok(delar, `bakgrunden ska skilja lägena åt med light-dark: ${v}`);
  assert.match(delar[1], /--ink/, "ljust läge: dämpad med --ink som förut");
  assert.match(delar[2], /--paper\)/, "mörkt läge: --paper, den mörka tonen");
});

test("källan och den byggda filen säger samma sak", () => {
  // snajp.css och snajp.js byggs ur snajpTema.ts (`astryx theme build`).
  assert.match(overlay(kalla), /DIALOGBAKGRUND/);
  const konst = kalla.match(/const DIALOGBAKGRUND = `([^`]+)`/);
  assert.ok(konst, "DIALOGBAKGRUND saknas i snajpTema.ts");
  assert.match(konst[1], /^light-dark\(\$\{c\("--ink", 0\.4\)\}, \$\{c\("--paper", 0\.72\)\}\)$/);
  assert.match(overlay(byggd), /oklch\(var\(--paper\) \/ 0\.72\)/);
});
