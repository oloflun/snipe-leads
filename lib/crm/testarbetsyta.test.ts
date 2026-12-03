/**
 * En testarbetsyta är ett konto, inte demon (sett hos en ny testkund i development 2026-12-03).
 * Kör: node --test lib/crm/testarbetsyta.test.ts
 *
 * `isDemo` = arbetsytan bär `is_demo`: en inloggad testkund med egna leads, listor, ringlista,
 * ärenden och inställningar. Demon = adminens demovy (`vy === "demo"`) eller den publika /demo.
 * Dagens app (components/leads, components/settings, components/snajp/Dashboard.tsx) läser och
 * skriver testarbetsytans egen data på de ställen som prövas här, så det nya gör detsamma.
 * Ställena där dagens app MEDVETET har `isDemo` (testbeställning, säljlistans utforskare,
 * Ta bort och Kopiera på listor, märket Testarbetsyta) prövas för sig längst ned.
 */
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { dirname, join } from "node:path";
import { test } from "node:test";
import { fileURLToPath } from "node:url";

const ROT = join(dirname(fileURLToPath(import.meta.url)), "..", "..");
const las = (vag: string) => readFileSync(join(ROT, vag), "utf8");

test("Samtal: exempelraderna bara i demovyn, testarbetsytan hämtar sin ringlista", () => {
  const kod = las("components/crm/app/iris/SamtalVy.tsx");
  assert.match(kod, /const demo = dashboardvy === "demo";/);
  assert.ok(!/isDemo \|\|/.test(kod));
  // Facit: dagens LeadsSida ger Samtalslista bara den publika demons `demo`.
  assert.match(las("components/leads/LeadsSida.tsx"), /<Samtalslista demo=\{demo\} \/>/);
});

test("Listor: bara demovyn står tom, testarbetsytan hämtar sina listor", () => {
  const kod = las("components/crm/app/iris/ListorVy.tsx");
  assert.match(kod, /const demovy = dashboardvy === "demo";/);
  assert.match(kod, /if \(demovy\) \{\n\s+setListor\(\[\]\);/);
  // Facit: dagens hämtning har inte isDemo i villkoret (rättat 2026-12-01).
  assert.match(las("components/leads/LeadslistorView.tsx"), /if \(demo \|\| vy === "demo"\) \{\n\s+setListor\(\[\]\);/);
  // Det dagens app medvetet behåller för testarbetsytan: testbeställningen, säljlistan, Ta bort och Kopiera.
  assert.match(kod, /const demo = isDemo \|\| dashboardvy === "demo";/);
  assert.match(kod, /await bestallLista\(titel\.trim\(\), n, "lista", demo\);/);
  assert.match(kod, /\.\.\.\(!demo\n/);
});

test("inställningarna: bara demovyn låser med 'I demon ändras ingenting.'", () => {
  for (const fil of [
    "components/crm/app/installningar/InkorgarSektion.tsx",
    "components/crm/app/installningar/KundtjanstSektion.tsx",
    "components/crm/app/installningar/iris/IrisInstallningarVy.tsx"
  ]) {
    const kod = las(fil);
    assert.match(kod, /const demo = vy === "demo";/, fil);
    assert.ok(!/isDemo/.test(kod.replace(/\/\/.*$/gm, "")), `${fil}: isDemo bara i kommentarer`);
  }
  for (const fil of ["components/crm/app/installningar/KanalerSektion.tsx", "components/crm/app/installningar/IntegrationerSektion.tsx"]) {
    const kod = las(fil);
    assert.match(kod, /ratt\(\{ lasare: arLasare, besok: Boolean\(impersonation\), demo: vy === "demo" \}\)/, fil);
    // Testläget låser fortfarande testkunden, med sin egen text.
    assert.match(kod, /<LastITestlage/, fil);
  }
  // Iris Automation syns nu för testkunden; autopiloten och CRM-synken står bakom testlägets lås.
  const automation = las("components/crm/app/installningar/iris/AutomationSektion.tsx");
  assert.equal((automation.match(/<LastITestlage bas=\{bas\} vad=\{AUTOMATION_TESTLAGE\}>/g) ?? []).length, 2);
});

test("Ärenden: verktygen döljs bara i demovyn", () => {
  const kod = las("components/crm/app/kundtjanst/ArendenVy.tsx");
  assert.match(kod, /const demo = lage === "demo";/);
});

test("översikten: Kom igång döljs i demovyn och den publika demon, inte för testarbetsytan", () => {
  const kod = las("components/crm/app/OversiktVy.tsx");
  assert.match(kod, /const demo = vy === "demo" \|\| arPublikDemo\(vag \?\? ""\);/);
});

test("där dagens app medvetet har isDemo står det kvar", () => {
  assert.match(las("components/crm/app/iris/Saljlista.tsx"), /const demovy = isDemo \|\| vy === "demo";/);
  assert.match(las("components/crm/app/iris/ListaVy.tsx"), /const demo = isDemo \|\| dashboardvy === "demo";/);
  assert.match(las("components/crm/app/iris/IrisOversiktVy.tsx"), /addons\.includes\("leadlists"\) \|\| isDemo \|\| dashboardvy === "demo"/);
  assert.match(las("components/crm/app/Kommandopalett.tsx"), /addons\.includes\("leadlists"\) \|\| isDemo \|\| vy === "demo"/);
  assert.match(las("components/crm/app/iris/LeadsVy.tsx"), /const flyttbar = isPlatformAdmin && dashboardvy === "admin" && !impersonation && !isDemo;/);
  assert.match(las("components/crm/app/installningar/ForetagetSektion.tsx"), /\{isDemo \? \(/);
});
