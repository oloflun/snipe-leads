/**
 * Arbetsytemenyn för granskarens session (resten av K2). Kör:
 * node --test lib/snajp/granskarvy-arbetsytemeny.test.ts
 *
 * Granskarens tillstånd är inte inloggat (`granskarTillstand`), så menyn visar inte Logga ut.
 * Den visar heller aldrig en väg till inloggningen: Installera som app öppnar appen på
 * inloggningen och döljs för granskaren, som i den publika demon. Det vyn saknar står i
 * snajp-support/app/granskare/vyn.py.
 */
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { join } from "node:path";
import test from "node:test";
import { fileURLToPath } from "node:url";

const ROT = fileURLToPath(new URL("../../", import.meta.url));

/** Källan utan kommentarer, så att en förklaring aldrig räknas som kod. */
function kod(vag: string): string {
  return readFileSync(join(ROT, vag), "utf8")
    .replace(/\/\*[\s\S]*?\*\//g, "")
    .replace(/\{\/\*[\s\S]*?\*\/\}/g, "")
    .replace(/(^|[^:"'])\/\/[^\n]*/g, "$1");
}

test("Arbetsytemenyn visar ingen inloggningslänk för granskaren", () => {
  const k = kod("components/crm/app/Arbetsytemeny.tsx");
  assert.doesNotMatch(k, /\/login|Logga in|Sign in/);
  // Installera som app öppnar inloggningen: inte för granskaren, som i den publika demon.
  assert.match(k, /<InstalleraMenyval publikDemo=\{publikDemo \|\| Boolean\(granskare\)\}/);
  assert.match(k, /const \{[^}]*\bgranskare\b[^}]*\} = useDashboard\(\);/);
  // Logga ut står bara för en inloggad, och granskaren är aldrig inloggad.
  assert.match(k, /\{signedIn \? \(\s*<NavHeadingMenuItem\s+label=\{text\(\{ sv: "Logga ut"/);
});
