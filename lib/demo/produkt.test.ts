/**
 * Demon för en produkt (lib/demo/produkt.ts, Antons beslut 2026-12-03): bara
 * Leads, bara Support eller båda, valt i adressen, och ALDRIG något annat läge
 * ur adressen. `/duo-demo` och `/demo/crm` leder in i den nya demon.
 */
import assert from "node:assert/strict";
import { existsSync, readFileSync } from "node:fs";
import { dirname, join } from "node:path";
import { test } from "node:test";
import { fileURLToPath } from "node:url";
import { PUBLIK_DEMOLAGE, gammalDemoadress, kandVy } from "../crm/forhandsvisning.ts";
import { BADA, adressForProdukt, delaDemovag, demobas, demolage, ledForProdukt, vynFinnsFor, vynsProdukt } from "./produkt.ts";

const ROT = join(dirname(fileURLToPath(import.meta.url)), "..", "..");
const las = (vag: string) => readFileSync(join(ROT, vag), "utf8");

test("?produkt= ger ett led i adressen, och båda ger roten", () => {
  assert.equal(adressForProdukt("leads", []), "/demo/bara-leads");
  assert.equal(adressForProdukt("support", ["kundtjanst", "arenden"]), "/demo/bara-support/kundtjanst/arenden");
  assert.equal(adressForProdukt("duo", []), "/demo");
  assert.equal(adressForProdukt("bada", ["iris", "leads"]), "/demo/iris/leads");
  assert.equal(adressForProdukt("LEADS", [], "abc123"), "/demo/bara-leads?besok=abc123");
  for (const okant of [null, undefined, "", "admin", "kvitton", "bookkeeping", "plattform"]) assert.equal(adressForProdukt(okant, []), null, String(okant));
});

test("ledet blir demons rot, och vyns väg är resten", () => {
  assert.deepEqual(delaDemovag(["bara-leads", "iris", "leads"]), { led: "bara-leads", produkter: ["leads"], vag: ["iris", "leads"] });
  assert.deepEqual(delaDemovag(["bara-support"]), { led: "bara-support", produkter: ["support"], vag: [] });
  assert.deepEqual(delaDemovag(["iris", "leads"]), { led: null, produkter: BADA, vag: ["iris", "leads"] });
  assert.equal(demobas("bara-leads"), "/demo/bara-leads");
  assert.equal(demobas(null), "/demo");
  // Ledet krockar aldrig med en vy eller en gammal adress.
  for (const led of ["bara-leads", "bara-support"]) {
    assert.equal(kandVy(led, () => true), false, led);
    assert.equal(gammalDemoadress([led]), null, led);
  }
  for (const v of ["leads", "support", "duo"]) assert.notEqual(ledForProdukt(v), null, v);
});

test("läget ändrar bara produkterna: aldrig admin, aldrig inloggad, aldrig kundbesök", () => {
  assert.equal(demolage(BADA), PUBLIK_DEMOLAGE);
  for (const produkter of [["leads"], ["support"]] as const) {
    const l = demolage(produkter);
    assert.deepEqual([...l.products], [...produkter]);
    const { products: _p, addons: _a, ...resten } = l;
    const { products: _pp, addons: _aa, ...publik } = PUBLIK_DEMOLAGE;
    assert.deepEqual(resten, publik);
    assert.equal(l.isPlatformAdmin, false);
    assert.equal(l.signedIn, false);
    assert.equal(l.impersonation, null);
  }
  // Leadslistor hör till Leads.
  assert.deepEqual(demolage(["support"]).addons, []);
  assert.deepEqual(demolage(["leads"]).addons, PUBLIK_DEMOLAGE.addons);
});

test("en vy för den andra produkten finns inte", () => {
  assert.equal(vynsProdukt("iris/leads"), "leads");
  assert.equal(vynsProdukt("installningar/kundtjanst"), "support");
  assert.equal(vynsProdukt("oversikt"), null);
  assert.equal(vynFinnsFor("iris/korningar/abc", ["support"]), false);
  assert.equal(vynFinnsFor("kundtjanst/arenden", ["leads"]), false);
  for (const vy of ["oversikt", "bolag", "att-gora", "larande", "installningar"]) assert.equal(vynFinnsFor(vy, ["support"]), true, vy);
});

test("sidan läser bara produkten ur adressen och ger förhandsvisningen den publika demons läge", () => {
  const sidan = las("app/demo/[[...slug]]/page.tsx");
  // Inga andra lägen ur adressen än `?produkt`, `?vy` (gamla adresser) och `?besok` (besöksräkningen).
  const lasta = [...sidan.matchAll(/ett\("([a-z]+)"\)/g)].map((m) => m[1]);
  assert.deepEqual([...new Set(lasta)].sort(), ["besok", "produkt", "vy"]);
  assert.match(sidan, /lagen=\{\{ kund: true, besok: false, lasare: false, demo: null, produkter: led \? \[\.\.\.produkter\] : null, publik: true \}\}/);
  assert.match(sidan, /vynFinnsFor\(vy, produkter\)/);
  // Förhandsvisningen ger den publika demon dess konstant, med bara produkterna utbytta.
  const fh = las("app/forhandsvisning/crm/Forhandsvisning.tsx");
  assert.match(fh, /if \(l\.publik\) return l\.produkter \? demolage\(/);
});

test("/duo-demo leder till demon med båda produkterna, och /demo/crm till Listor", () => {
  const duo = las("app/duo-demo/page.tsx");
  assert.match(duo, /redirect\(adressForProdukt\("duo", \[\]\)/);
  assert.doesNotMatch(duo, /import .*(StartView|DashboardProvider)/);
  assert.equal(gammalDemoadress(["crm"]), "/demo/iris/listor");
  // CRM-listdemon är borttagen, med exempelfilen som bara den läste.
  assert.equal(existsSync(join(ROT, "components", "crm", "CrmDemo.tsx")), false);
  assert.equal(existsSync(join(ROT, "public", "demo", "crm-exempel.csv")), false);
});
