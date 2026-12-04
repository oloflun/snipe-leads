#!/usr/bin/env node
/**
 * Skriver funktionsgrafen (planen docs/crm/plan-2026-12-04/PLAN-STORA-DELAR.md, del J2 steg 7).
 *
 *   node scripts/funktionsgraf.mjs             # skriv snajp-support/app/tenants/funktionsgraf.json
 *   node scripts/funktionsgraf.mjs --kontroll  # fäll om filen inte stämmer med registren
 *
 * Grafen byggs i lib/crm/funktionsgraf.ts ur en vitlista av källor (vyerna,
 * inställningarna, felkoderna, omdirigeringarna, tilläggen och paketen utan belopp).
 * Hjälpagentens artiklar byggs mot filen (snajp-support/app/tenants/hjalp_funktionsgraf.py),
 * och lib/crm/funktionsgraf.test.ts fäller när den avviker, som scripts/crm_openapi.py
 * --kontroll gör för det publika API:t. Kör skriptet när en vy, en sektion eller en kod
 * ändras, och läs sedan om hjälpens artiklar som testet pekar ut.
 */
import { readFileSync, writeFileSync } from "node:fs";
import { dirname, join } from "node:path";
import { fileURLToPath } from "node:url";

const ROT = join(dirname(fileURLToPath(import.meta.url)), "..");
const { FUNKTIONSGRAF_FIL, funktionsgrafText } = await import(new URL("../lib/crm/funktionsgraf.ts", import.meta.url).href);

const fil = join(ROT, FUNKTIONSGRAF_FIL);
const ny = funktionsgrafText();

if (process.argv.includes("--kontroll")) {
  let nu = "";
  try {
    nu = readFileSync(fil, "utf8");
  } catch {
    // Saknas filen stämmer den inte.
  }
  if (nu !== ny) {
    console.error(`${FUNKTIONSGRAF_FIL} stämmer inte med registren. Kör: node scripts/funktionsgraf.mjs`);
    process.exit(1);
  }
  console.log("Funktionsgrafen stämmer med registren.");
} else {
  writeFileSync(fil, ny, "utf8");
  const antal = JSON.parse(ny).noder.length;
  console.log(`${FUNKTIONSGRAF_FIL}: ${antal} noder.`);
}
