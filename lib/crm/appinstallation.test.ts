/**
 * Installera som app och offlinebeskedet i skalet (steg 5.18, SK-150 till SK-154).
 * Kör: node --test lib/crm/appinstallation.test.ts
 *
 * Facit för beteendet: components/InstalleraApp.tsx, lib/pwa.ts och public/offline.html.
 */
import { test } from "node:test";
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { dirname, join } from "node:path";
import { fileURLToPath } from "node:url";

import { NATPROV, OFFLINE, installationsval, offlinetext, provaNatet, uppkoppling } from "./appinstallation.ts";

const ROT = join(dirname(fileURLToPath(import.meta.url)), "..", "..");
const las = (vag: string) => readFileSync(join(ROT, vag), "utf8");

test("menyvalet visas bara där det leder någonstans, som dagens ruta", () => {
  assert.equal(installationsval("kan-installera"), "knapp");
  assert.equal(installationsval("ios"), "instruktion");
  // Redan installerad, macOS Safari, Firefox och okänt före montering: inget val.
  assert.equal(installationsval("installerad"), null);
  assert.equal(installationsval("mac-safari"), null);
  assert.equal(installationsval("utan-stod"), null);
  assert.equal(installationsval(null), null);
});

test("menyvalet visas aldrig på kundens domän", () => {
  assert.equal(installationsval("kan-installera", { kundensDoman: true }), null);
  assert.equal(installationsval("ios", { kundensDoman: true }), null);
});

test("uppkopplingen: bara ett uttryckligt false från webbläsaren är offline", () => {
  assert.equal(uppkoppling(false), "offline");
  assert.equal(uppkoppling(true), "online");
  // Före montering (servern) vet vi inte: inget besked.
  assert.equal(uppkoppling(undefined), "online");
});

test("offlinebeskedet lovar inte att det osparade ligger kvar, på båda språken", () => {
  assert.equal(OFFLINE.rubrik.sv, "Ingen uppkoppling");
  assert.equal(OFFLINE.rubrik.en, "No connection");
  assert.equal(OFFLINE.igen.en, "Try again");
  for (const t of [OFFLINE.text.sv, OFFLINE.text.en]) assert.ok(!/förlorat|lost/i.test(t), t);
  assert.match(OFFLINE.text.sv, /sparas inte förrän nätet är tillbaka/);
  assert.match(OFFLINE.text.en, /not saved until the connection is back/);
  for (const t of Object.values(OFFLINE)) assert.ok(!/[\u2014\u2013]/.test(t.sv + t.en), t.sv);
});

test("den publika demon: inget installationsval, och offlineraden säger bara att nätet saknas", () => {
  assert.equal(installationsval("kan-installera", { publikDemo: true }), null);
  assert.equal(installationsval("ios", { publikDemo: true }), null);
  assert.equal(installationsval("kan-installera", { publikDemo: false }), "knapp");
  assert.deepEqual(offlinetext({ publikDemo: true }), OFFLINE.demotext);
  assert.ok(!/data|sparat|saved/i.test(OFFLINE.demotext.sv + OFFLINE.demotext.en));
  assert.deepEqual(offlinetext(), OFFLINE.text);
  // Skalet för vidare att det är demon: till menyn och till offlineraden.
  const ram = las("components/crm/app/CrmRam.tsx");
  assert.match(ram, /<Arbetsytemeny[\s\S]*?publikDemo=\{publikDemo\}[\s\S]*?\/>/);
  const meny = las("components/crm/app/Arbetsytemeny.tsx");
  // Granskaren får aldrig valet heller (K2): appen öppnar inloggningen.
  assert.match(meny, /<InstalleraMenyval publikDemo=\{publikDemo \|\| Boolean\(granskare\)\}/);
  const banderoll = las("components/crm/app/Banderoll.tsx");
  assert.match(banderoll, /<Offlinerad publikDemo=\{props\.publikDemo === true\} \/>/);
});

test("Försök igen prövar nätet med ett litet anrop och laddar aldrig om sidan", async () => {
  const anrop: [string, RequestInit][] = [];
  assert.equal(await provaNatet(async (url, init) => (anrop.push([url, init]), new Response(null, { status: 503 }))), "finns");
  assert.equal(await provaNatet(async () => Promise.reject(new TypeError("Failed to fetch"))), "saknas");
  assert.deepEqual(anrop, [["/offline.html", { method: "HEAD", cache: "no-store" }]]);
  // Vägen ligger utanför /api (spärren i förhandsvisningen svarar inte i nätets ställe), och provet är inte GET (service workern släpper det).
  assert.ok(!NATPROV.url.startsWith("/api"));
  assert.notEqual(NATPROV.init.method, "GET");
  const sw = las("public/sw.js");
  assert.match(sw, /if \(request\.method !== "GET"\) \{\s+return;/);
  const appen = las("components/crm/app/Appen.tsx");
  assert.ok(!appen.includes("location.reload"), "Försök igen får inte ladda om sidan");
  assert.match(appen, /provaNatet\(/);
});

test("offlineraden: regionen finns hela tiden, och tonen är en egen, inte kundbesökets", () => {
  const appen = las("components/crm/app/Appen.tsx");
  const rad = appen.slice(appen.indexOf("export function Offlinerad"));
  // Regionen ritas alltid; bara innehållet byts.
  assert.match(rad, /<div role="status" aria-live="polite"/);
  assert.ok(!/if \(useUppkoppling\(\) !== "offline"\) return null;/.test(rad));
  assert.ok(!rad.includes("crm-banderoll-demo") && !rad.includes("crm-banderoll-besok"));
  assert.match(rad, /crm-banderoll-offline/);
  const css = las("components/crm/app/crm.css");
  assert.match(css, /\.crm-banderoll-offline \.astryx-banner \{/);
  const offline = css.slice(css.indexOf(".crm-banderoll-offline .astryx-banner {"));
  assert.ok(!offline.slice(0, offline.indexOf("}")).includes("--ochre"), "offlineraden får inte ha kundbesökets ockra");
});
