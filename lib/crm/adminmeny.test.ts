/**
 * Plattformsadminens meny (Antons besked 2026-12-03: "det bör vara den stora Översikten man först kommer
 * in på som Admin"). Kör: node --test lib/crm/adminmeny.test.ts
 *
 * navigering.ts importerar ikoner och går inte att ladda i node, så testet läser källan. Postens
 * uppgifter står sedan 2026-12-04 i lib/crm/vyregister.ts (planen del J2), och läses där.
 */
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import test from "node:test";

const nav = readFileSync(new URL("./navigering.ts", import.meta.url), "utf8");
const register = readFileSync(new URL("./vyregister.ts", import.meta.url), "utf8");
const ram = readFileSync(new URL("../../components/crm/app/CrmRam.tsx", import.meta.url), "utf8");

test("Admin-översikten är en fast post, inte en post under Plattform", () => {
  const post = register.slice(register.indexOf("nyckel: ADMINOVERSIKT,"), register.indexOf("fran(\"bolag\", \"plattform\""));
  assert.ok(post.length > 0, "posten finns i registret");
  assert.doesNotMatch(post, /kategori:/, "utan kategori står den bland de fasta posterna");
  assert.match(post, /kortnamn: OVERSIKT_KORT/, "och heter Översikt i menyn");
  assert.match(post, /roll: "plattformsadmin"/, "bara för plattformsadmin");
});

test("den står först, och arbetsytans översikt heter Arbetsytan för plattformsadmin", () => {
  const fasta = nav.slice(nav.indexOf("export function fastaPoster"), nav.indexOf("export function startpost"));
  assert.match(fasta, /if \(!admin\) return poster;/, "en kund får menyn som förut");
  assert.match(fasta, /return \[admin, \.\.\.poster\.filter/, "Admin-översikten först");
  assert.match(fasta, /p\.nyckel === "oversikt" \? \{ \.\.\.p, kortnamn: ARBETSYTAN_KORT \}/);
  assert.match(nav, /ARBETSYTAN_KORT: Localized = \{ sv: "Arbetsytan", en: "Workspace" \}/);
});

test("Plattform behåller Kunder, Paket och Logg", () => {
  for (const nyckel of ["admin/kunder", "admin/paket", "admin/logg"]) {
    const i = register.indexOf(`nyckel: "${nyckel}"`);
    assert.ok(i > 0, nyckel);
    assert.match(register.slice(Math.max(0, i - 40), i + 220), /"plattform"/, `${nyckel} står under Plattform`);
  }
});

test("loggan leder till den första fasta posten", () => {
  assert.match(ram, /href=\{adress\(bas, startpost\(lage\)\)\}/);
});

test("landningen för plattformsadmin är Admin-översikten", () => {
  const sida = readFileSync(new URL("../../app/(app)/dashboard/page.tsx", import.meta.url), "utf8");
  assert.match(sida, /state\.isPlatformAdmin && state\.vy === "admin" && !state\.impersonation \? ADMINSTART : STARTSIDA/);
});
