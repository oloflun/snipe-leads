/**
 * Den publika demon har alltid båda produkterna (lib/demo/produkt.ts, steg 7 D, Antons beslut
 * 2026-12-03). Produktens demo (`/demo/bara-leads`, `/demo/bara-support`) och `?produkt=` är
 * borttagna: en gammal sådan länk leder till samma vy i `/demo`, annars till `/demo`. Inget läge
 * läses ur adressen. `/duo-demo` och `/demo/crm` leder in i den nya demon.
 */
import assert from "node:assert/strict";
import { existsSync, readFileSync, readdirSync, statSync } from "node:fs";
import { dirname, join } from "node:path";
import { test } from "node:test";
import { fileURLToPath } from "node:url";
import { PUBLIK_DEMOLAGE, gammalDemoadress, kandVy } from "../crm/forhandsvisning.ts";
import { BADA, GAMLA_PRODUKTLED, demoadress, demolage, gammalProduktadress, utanProduktled } from "./produkt.ts";

const ROT = join(dirname(fileURLToPath(import.meta.url)), "..", "..");
const las = (vag: string) => readFileSync(join(ROT, vag), "utf8");

/** Sidans fråga om vyn, med alla sektioner tillåtna. */
const finns = (vag: readonly string[]) => kandVy(vag.join("/") || "oversikt", () => true);

test("ett gammalt produktled leder till samma vy i /demo, eller till /demo när vyn inte finns", () => {
  assert.equal(gammalProduktadress(["bara-leads"], undefined, finns), "/demo");
  assert.equal(gammalProduktadress(["bara-leads", "leads", "alla"], undefined, finns), "/demo/leads/alla");
  assert.equal(gammalProduktadress(["bara-support", "support", "arenden"], undefined, finns), "/demo/support/arenden");
  assert.equal(gammalProduktadress(["bara-support", "installningar", "kundtjanst"], undefined, finns), "/demo/installningar/kundtjanst");
  // En vy som inte finns: till demons början, inte en 404.
  assert.equal(gammalProduktadress(["bara-leads", "finns-inte"], undefined, finns), "/demo");
});

test("?produkt= tas bort, vad det än säger, och väljer ingenting", () => {
  for (const varde of ["leads", "support", "duo", "bada", "admin", "", "plattform"]) {
    assert.equal(gammalProduktadress([], varde, finns), "/demo", varde);
    assert.equal(gammalProduktadress(["leads", "alla"], varde, finns), "/demo/leads/alla", varde);
  }
  // Utan led och utan parameter är det ingen gammal produktlänk.
  assert.equal(gammalProduktadress([], undefined, finns), null);
  assert.equal(gammalProduktadress(["leads", "alla"], null, finns), null);
});

test("ledet räknas bort innan vägen tolkas, och krockar aldrig med en vy eller en gammal adress", () => {
  assert.deepEqual(utanProduktled(["bara-leads", "leads", "alla"]), { vag: ["leads", "alla"], hadeLed: true });
  assert.deepEqual(utanProduktled(["leads", "alla"]), { vag: ["leads", "alla"], hadeLed: false });
  assert.equal(demoadress([]), "/demo");
  assert.equal(demoadress(["leads", "korningar", "a b"]), "/demo/leads/korningar/a%20b");
  for (const led of GAMLA_PRODUKTLED) {
    assert.equal(kandVy(led, () => true), false, led);
    assert.equal(gammalDemoadress([led]), null, led);
  }
});

test("demolage (förhandsvisningens) ändrar bara produkterna: aldrig admin, aldrig inloggad", () => {
  assert.equal(demolage(BADA), PUBLIK_DEMOLAGE);
  for (const produkter of [["leads"], ["support"]] as const) {
    const l = demolage(produkter);
    assert.deepEqual([...l.products], [...produkter]);
    const { products: _p, addons: _a, ...resten } = l;
    const { products: _pp, addons: _aa, ...publik } = PUBLIK_DEMOLAGE;
    assert.deepEqual(resten, publik);
    assert.equal(l.isPlatformAdmin, false);
    assert.equal(l.signedIn, false);
  }
});

test("sidan läser inget läge ur adressen och ger alltid båda produkterna", () => {
  const sidan = las("app/demo/[[...slug]]/page.tsx");
  // Bara `?produkt` (för att ta bort det), `?vy` (gamla adresser) och `?besok` (besöksräkningen).
  const lasta = [...sidan.matchAll(/ett\("([a-z]+)"\)/g)].map((m) => m[1]);
  assert.deepEqual([...new Set(lasta)].sort(), ["besok", "produkt", "vy"]);
  assert.match(sidan, /lagen=\{\{ kund: true, besok: false, lasare: false, demo: null, produkter: null, publik: true \}\}/);
  assert.match(sidan, /bas=\{DEMO_BAS\}/);
  assert.match(sidan, /sektionTillaten\(sektion, PUBLIK_DEMOLAGE\)/);
  assert.match(sidan, /const utanProdukt = gammalProduktadress\(slug, ett\("produkt"\), finns\);\n  if \(utanProdukt\) redirect\(medBesok\(utanProdukt\)\);/);
  for (const borta of ["demobas", "delaDemovag", "vynFinnsFor", "adressForProdukt", "demolage("]) assert.ok(!sidan.includes(borta), borta);
});

test("ingen länk i appen eller på marknadssidorna bär produktens demo eller ?produkt=", () => {
  // En länk eller en omdirigering dit (href, redirect, router), inte en kommentar som berättar historien.
  const lank = /(href=|redirect\(|push\(|replace\()\s*\{?\s*["'`]\/demo(\?produkt=|\/bara-(leads|support))/;
  let antal = 0;
  const ga = (mapp: string) => {
    for (const namn of readdirSync(join(ROT, mapp))) {
      const vag = `${mapp}/${namn}`;
      if (statSync(join(ROT, vag)).isDirectory()) {
        if (namn !== "node_modules") ga(vag);
      } else if (/\.(tsx?|mjs)$/.test(namn) && !/\.test\.tsx?$/.test(namn)) {
        antal++;
        assert.doesNotMatch(las(vag), lank, vag);
      }
    }
  };
  for (const mapp of ["app", "components", "lib"]) ga(mapp);
  assert.ok(antal > 100, `bara ${antal} filer lästes: testet mäter för lite`);
});

test("/duo-demo leder till demon, och /demo/crm till Listor", () => {
  const duo = las("app/duo-demo/page.tsx");
  assert.match(duo, /redirect\(DEMO_BAS\)/);
  assert.doesNotMatch(duo, /import .*(StartView|DashboardProvider)/);
  assert.equal(gammalDemoadress(["crm"]), "/demo/leads/listor");
  // CRM-listdemon är borttagen, med exempelfilen som bara den läste.
  assert.equal(existsSync(join(ROT, "components", "crm", "CrmDemo.tsx")), false);
  assert.equal(existsSync(join(ROT, "public", "demo", "crm-exempel.csv")), false);
});
