/**
 * Team i inställningarna följer rolltabellen (planen P11). Kör: node --test lib/crm/installningar.test.ts
 *
 * Menyn och sektionsgrinden i klienten. Servern prövar samma sak på sidan
 * (app/(app)/dashboard/installningar/[[...sektion]]/page.tsx) och i varje
 * serveråtgärd (lib/actions/team.ts); databasen en gång till (migration 196).
 */
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { test } from "node:test";

import { INSTALLNINGSSEKTIONER, sektionSynlig, sektionTillaten, synligaSektioner, type Installningslage } from "./installningar.ts";

const TEAM = INSTALLNINGSSEKTIONER.find((s) => s.nyckel === "team");
// En kunds vy är `admin` som standard (SettingsNav); `sektionSynlig` räknar den som `kund`.
const KUND: Installningslage = { products: ["leads"], addons: [], isPlatformAdmin: false, vy: "admin" };

test("Team hör till handlingen team", () => {
  assert.ok(TEAM);
  assert.equal(TEAM.handling, "team");
});

test("kundens ägare och admin ser och öppnar Team, säljaren och läsaren inte", () => {
  assert.ok(TEAM);
  for (const roll of ["agare", "admin"] as const) {
    assert.equal(sektionSynlig(TEAM, { ...KUND, roll }), true, roll);
    assert.equal(sektionTillaten(TEAM, { ...KUND, roll }), true, roll);
    assert.ok(synligaSektioner({ ...KUND, roll }).includes(TEAM), roll);
  }
  for (const roll of ["saljare", "lasare"] as const) {
    assert.equal(sektionSynlig(TEAM, { ...KUND, roll }), false, roll);
    assert.equal(sektionTillaten(TEAM, { ...KUND, roll }), false, roll);
  }
});

test("utan känd roll gäller det som förut: bara plattformsadmin i adminvyn ser Team", () => {
  assert.ok(TEAM);
  assert.equal(sektionSynlig(TEAM, KUND), false);
  assert.equal(sektionSynlig(TEAM, { ...KUND, isPlatformAdmin: true }), true);
  assert.equal(sektionSynlig(TEAM, { ...KUND, isPlatformAdmin: true, vy: "kund" }), false);
});

test("demovyn döljer Team också för en ägare", () => {
  assert.ok(TEAM);
  assert.equal(sektionSynlig(TEAM, { ...KUND, vy: "demo", roll: "agare" }), false);
  assert.equal(sektionTillaten(TEAM, { ...KUND, vy: "demo", roll: "agare" }), false);
});

test("sidan på servern prövar rollen, och skalet, paletten och vyn skickar den", () => {
  const rot = new URL("../../", import.meta.url);
  const las = (fil: string) => readFileSync(new URL(fil, rot), "utf8");
  assert.match(
    las("app/(app)/dashboard/installningar/[[...sektion]]/page.tsx"),
    /if \(sektion\.handling && state\.roll && !far\(state\.roll, sektion\.handling\)\) notFound\(\);/
  );
  assert.match(las("components/crm/app/installningar/Installningsskal.tsx"), /menyGrupper\(\{[^}]*\broll\b/);
  assert.match(las("components/crm/app/Kommandopalett.tsx"), /synligaSektioner\(\{[^}]*\broll\b/);
  assert.match(las("components/crm/app/installningar/InstallningarVy.tsx"), /sektionTillaten\(post, \{[^}]*\broll\b/);
  // En saknad roll är en läsare (granskningen S9): rollUr ger det, utan något förval.
  assert.match(las("lib/data/dashboard.ts"), /roll: rollUr\(context\.profile\.role\)/);
});

test("Kanaler står i menyn som Kommer snart och går inte att öppna (Anton 2026-12-07)", () => {
  const kanaler = INSTALLNINGSSEKTIONER.find((s) => s.nyckel === "kanaler");
  assert.ok(kanaler);
  assert.equal(kanaler.kommerSnart, true);
  const support: Installningslage = { products: ["support"], addons: [], isPlatformAdmin: true, vy: "admin" };
  assert.equal(sektionSynlig(kanaler, support), true);
  assert.equal(sektionTillaten(kanaler, support), false);
  const skal = readFileSync(new URL("../../components/crm/app/installningar/Installningsskal.tsx", import.meta.url), "utf8");
  assert.match(skal, /s\.kommerSnart \?/);
  assert.match(skal, /text\(\{ sv: "Kommer snart", en: "Coming soon" \}\)/);
});
