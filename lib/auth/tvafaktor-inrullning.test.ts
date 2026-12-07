/**
 * Med flaggan SNAJP_ADMIN_KRAVER_TVAFAKTOR på förlorar en plattformsadmin utan
 * tvåfaktor adminrätten tills inrullningen är gjord. Inrullningen måste då gå
 * att nå, annars är adminen utelåst (planen P10, steg 8).
 * Kör: node --test lib/auth/tvafaktor-inrullning.test.ts
 *
 * Kedjan läses ur källan, eftersom den går genom sessionen och databasen:
 * inloggningen leder till /settings/tvafaktor, adressen leder till sektionen
 * Tvåstegsverifiering, sidan och varje inrullningsåtgärd frågar
 * `getPlatformAdminUtanTvafaktorkrav` och aldrig `getPlatformAdmin`.
 */
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { dirname, join } from "node:path";
import { test } from "node:test";
import { fileURLToPath } from "node:url";
import { INSTALLNINGSSEKTIONER, sektionTillaten, type Installningslage } from "../crm/installningar.ts";

const ROT = join(dirname(fileURLToPath(import.meta.url)), "..", "..");
const las = (vag: string) => readFileSync(join(ROT, vag), "utf8").replace(/\r\n/g, "\n");

test("inloggningen leder en admin utan tvåfaktor till inrullningen när tvånget gäller", () => {
  const auth = las("lib/actions/auth.ts");
  assert.match(auth, /if \(await saknarKravdTvafaktor\(userId\)\) \{\n\s+return "\/settings\/tvafaktor";/);
});

test("adressen leder till sektionen Tvåstegsverifiering i det nya gränssnittet", () => {
  assert.match(las("lib/crm/omdirigering.ts"), /fran: "\/settings\/tvafaktor", till: "\/dashboard\/installningar\/plattformen\/tvasteg"/);
});

test("sektionen öppnas för en admin som stoppas av tvåfaktorkravet", () => {
  const tvasteg = INSTALLNINGSSEKTIONER.find((s) => s.nyckel === "plattformen/tvasteg");
  assert.ok(tvasteg, "sektionen plattformen/tvasteg finns");
  assert.equal(tvasteg.utanTvafaktorkrav, true);
  const lage: Installningslage = {
    products: ["leads", "support"],
    addons: [],
    isPlatformAdmin: false,
    vy: "admin",
    adminUtanTvafaktorkrav: true
  };
  assert.equal(sektionTillaten(tvasteg, lage), true);
  // Ingen annan plattformssektion öppnas av samma svar.
  for (const s of INSTALLNINGSSEKTIONER.filter((x) => x.adminOnly && x.nyckel !== "plattformen/tvasteg")) {
    assert.equal(sektionTillaten(s, lage), false, s.nyckel);
  }
  const sida = las("app/(app)/dashboard/installningar/[[...sektion]]/page.tsx");
  assert.match(sida, /sektion\.utanTvafaktorkrav \? await getPlatformAdminUtanTvafaktorkrav\(\) : await getPlatformAdmin\(\)/);
});

test("varje inrullningsåtgärd frågar adminen utan tvåfaktorkravet", () => {
  const atgarder = las("lib/actions/tvafaktor.ts");
  const funktioner = atgarder.split(/\nexport async function /).slice(1);
  assert.ok(funktioner.length >= 5, "åtgärderna hittades");
  for (const f of funktioner) {
    const namn = f.slice(0, f.indexOf("("));
    assert.match(f, /await getPlatformAdminUtanTvafaktorkrav\(\)/, namn);
    assert.doesNotMatch(f, /getPlatformAdmin\(\)/, namn);
  }
});

test("tvånget läses ur flaggan, inte ur en konstant", () => {
  const admin = las("lib/auth/admin.ts");
  assert.match(admin, /if \(!tvafaktorKravsForPlattformsadmin\(\)\) \{\n\s+return false;/);
  assert.doesNotMatch(las("lib/auth/tvafaktor-krypto.ts"), /TVAFAKTOR_KRAVS_FOR_PLATTFORMSADMIN/);
});
