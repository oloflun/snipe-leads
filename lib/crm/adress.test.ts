import assert from "node:assert/strict";
import { readdirSync, readFileSync, statSync } from "node:fs";
import { dirname, join, relative } from "node:path";
import { test } from "node:test";
import { fileURLToPath } from "node:url";
import { ADMINSTART, APPENS_BAS, STARTSIDA, adress, arAdminnyckel, nyNyckel, nyckelUr } from "./adress.ts";

const ROT = join(dirname(fileURLToPath(import.meta.url)), "..", "..");

test("appens bas: kundens vyer under /dashboard, adminens under /admin", () => {
  assert.equal(APPENS_BAS, "/dashboard");
  assert.equal(adress(APPENS_BAS, "bolag"), "/dashboard/bolag");
  assert.equal(adress(APPENS_BAS, "leads/alla"), "/dashboard/leads/alla");
  assert.equal(adress(APPENS_BAS, "leads/alla?lead=p-1"), "/dashboard/leads/alla?lead=p-1");
  assert.equal(adress(APPENS_BAS, "support/arenden"), "/dashboard/support/arenden");
  assert.equal(adress(APPENS_BAS, "installningar/iris"), "/dashboard/installningar/iris");
  assert.equal(adress(APPENS_BAS, "admin"), "/admin");
  assert.equal(adress(APPENS_BAS, "admin/kunder"), "/admin/kunder");
  assert.equal(adress(APPENS_BAS, "admin/logg/k-1"), "/admin/logg/k-1");
  assert.equal(adress(APPENS_BAS, "admin?felrapport=r-1"), "/admin?felrapport=r-1");
  assert.equal(adress(APPENS_BAS), "/dashboard");
  assert.equal(adress(APPENS_BAS, "/oversikt"), "/dashboard/oversikt");
});

test("en nyckel som bara börjar på bokstäverna admin är ingen adminnyckel", () => {
  assert.equal(arAdminnyckel("administration"), false);
  assert.equal(adress(APPENS_BAS, "administration"), "/dashboard/administration");
});

test("förhandsvisningen och demon: allt under basen, också adminen", () => {
  for (const bas of ["/forhandsvisning/crm", "/demo"]) {
    assert.equal(adress(bas, "admin/kunder"), `${bas}/admin/kunder`);
    assert.equal(adress(bas, "admin"), `${bas}/admin`);
    assert.equal(adress(bas, "leads/alla"), `${bas}/leads/alla`);
  }
});

test("omvändningen ger nyckeln tillbaka, för varje bas", () => {
  for (const bas of [APPENS_BAS, "/forhandsvisning/crm", "/demo"]) {
    for (const nyckel of ["oversikt", "bolag", "leads", "leads/alla", "leads/korningar/k-1", "support/arenden", "admin", "admin/kunder/t-1", "installningar/plattformen/tvasteg"]) {
      assert.equal(nyckelUr(adress(bas, nyckel), bas), nyckel, `${bas} ${nyckel}`);
    }
  }
  assert.equal(nyckelUr("/dashboard/leads/alla?lead=1", APPENS_BAS), "leads/alla");
  assert.equal(nyckelUr("/dashboard/", APPENS_BAS), "");
  assert.equal(nyckelUr("/dashboard", APPENS_BAS), "");
  assert.equal(nyckelUr("/admin/", APPENS_BAS), "admin");
  assert.equal(nyckelUr("/dashboardx", APPENS_BAS), "");
  assert.equal(nyckelUr("/annat", APPENS_BAS), "");
  // Under förhandsvisningens bas är /admin en främmande adress.
  assert.equal(nyckelUr("/admin/kunder", "/forhandsvisning/crm"), "");
});

test("de gamla nycklarna får sina nya", () => {
  assert.equal(nyNyckel("iris"), "leads");
  assert.equal(nyNyckel("iris/leads"), "leads/alla");
  assert.equal(nyNyckel("iris/leads/42"), "leads/alla/42");
  assert.equal(nyNyckel("iris/korningar/k-1"), "leads/korningar/k-1");
  assert.equal(nyNyckel("kundtjanst"), "support");
  assert.equal(nyNyckel("kundtjanst/arenden"), "support/arenden");
  assert.equal(nyNyckel("installningar/iris"), "installningar/iris");
  assert.equal(nyNyckel("installningar/kundtjanst"), "installningar/kundtjanst");
  assert.equal(nyNyckel("irisx"), "irisx");
  assert.equal(nyNyckel("bolag"), "bolag");
});

test("startsidorna", () => {
  assert.equal(STARTSIDA, "/dashboard/oversikt");
  assert.equal(ADMINSTART, "/admin");
});

// ---- Ingen hårdkodad /crm/ och ingen /dashboard/admin ------------------------------

/**
 * Filer som får nämna `/crm`: omdirigeringstabellen och dess test, den här filen, och
 * prefixlistan i lib/routes.ts (proxyn leder `/crm` vidare, och med nödbromsen dragen
 * prövas inloggningen där som förut, INV-AUTH-002). API-vägarna (`app/api`) läses inte.
 * Granskarens prov (`lib/snajp/granskarvy.test.ts`) prövar att just de gamla vägarna nekas
 * och att proxyns matcher är oförändrad: det måste nämna dem.
 */
const UNDANTAG = new Set([
  "lib/crm/omdirigering.ts",
  "lib/crm/omdirigering.test.ts",
  "lib/crm/adress.test.ts",
  "lib/routes.ts",
  "lib/snajp/granskarvy.test.ts"
]);

function filer(mapp: string): string[] {
  const ut: string[] = [];
  for (const namn of readdirSync(mapp)) {
    const vag = join(mapp, namn);
    if (statSync(vag).isDirectory()) {
      if (namn === "node_modules" || namn === "api") continue;
      ut.push(...filer(vag));
    } else if (/\.(ts|tsx)$/.test(namn)) ut.push(vag);
  }
  return ut;
}

test("ingen adress med /crm/ i app, components och lib (utom API-vägar och omdirigeringen)", () => {
  const fynd: string[] = [];
  for (const mapp of ["app", "components", "lib"]) {
    for (const fil of filer(join(ROT, mapp))) {
      const rel = relative(ROT, fil).replace(/\\/g, "/");
      if (UNDANTAG.has(rel)) continue;
      const rader = readFileSync(fil, "utf8").split(/\r?\n/);
      rader.forEach((rad, i) => {
        // En sträng eller mall som börjar med /crm (inte /api/.../crm och inte /forhandsvisning/crm).
        if (/(["'`])\/crm(?=[/"'`?#])/.test(rad)) fynd.push(`${rel}:${i + 1}: ${rad.trim()}`);
      });
    }
  }
  assert.deepEqual(fynd, [], `hårdkodade /crm-adresser:\n${fynd.join("\n")}`);
});

test("ingen adress till /dashboard/admin någonstans: adminytan står under /admin", () => {
  const fynd: string[] = [];
  for (const mapp of ["app", "components", "lib"]) {
    for (const fil of filer(join(ROT, mapp))) {
      const rel = relative(ROT, fil).replace(/\\/g, "/");
      if (rel === "lib/crm/adress.test.ts" || rel === "lib/crm/omdirigering.test.ts" || rel === "lib/snajp/granskarvy.test.ts") continue;
      const rader = readFileSync(fil, "utf8").split(/\r?\n/);
      rader.forEach((rad, i) => {
        if (/\/dashboard\/admin(?=[/"'`?#]|$)/.test(rad)) fynd.push(`${rel}:${i + 1}: ${rad.trim()}`);
      });
    }
  }
  assert.deepEqual(fynd, [], `adresser till /dashboard/admin:\n${fynd.join("\n")}`);
});
