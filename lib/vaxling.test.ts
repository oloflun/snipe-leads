import assert from "node:assert/strict";
import { existsSync, readFileSync } from "node:fs";
import { dirname, join } from "node:path";
import { test } from "node:test";
import { fileURLToPath } from "node:url";
import { INSTALLNINGSSEKTIONER } from "./crm/installningar.ts";
import {
  CRM_FOR_KUNDER,
  OMDIRIGERINGAR,
  STARTSIDA_CRM,
  STARTSIDA_KLASSISK,
  anvanderCrm,
  crmAdress,
  crmForKunder,
  gammalInstallningsvag,
  narCrm,
  omdirigering,
  startsida,
  ytaUr,
  type Malval,
  type Vem
} from "./vaxling.ts";

const ROT = join(dirname(fileURLToPath(import.meta.url)), "..");
const PA = { [CRM_FOR_KUNDER]: "1" };
const AV = {};
const byggd = (nyckel: string) => INSTALLNINGSSEKTIONER.some((s) => s.nyckel === nyckel && s.byggd);
const val = (crmTillagg = false): Malval => ({ crmTillagg, sektionByggd: byggd });

const kundCrm: Vem = { yta: "crm", plattformsadmin: false };
const kundKlassisk: Vem = { yta: "klassisk", plattformsadmin: false };
const admin: Vem = { yta: "crm", plattformsadmin: true };
const ALLA: (Vem | null)[] = [kundCrm, kundKlassisk, admin, { yta: "klassisk", plattformsadmin: true }, null];

/** Finns sidan som en adress under /crm leder till. */
function malFinns(till: string): boolean {
  const vag = new URL(till, "https://snajp.test").pathname;
  const delar = vag.split("/").filter(Boolean);
  assert.equal(delar[0], "crm", till);
  if (delar[1] === "installningar") {
    return existsSync(join(ROT, "app/crm/installningar/[[...sektion]]/page.tsx")) && byggd(delar.slice(2).join("/") || "foretaget");
  }
  return existsSync(join(ROT, "app", ...delar, "page.tsx"));
}

// ---- Flaggan ------------------------------------------------------------------

test("flaggan är av utan variabeln och för allt utom exakt 1", () => {
  assert.equal(crmForKunder(AV), false);
  for (const varde of ["0", "true", "ja", " 1", ""]) assert.equal(crmForKunder({ [CRM_FOR_KUNDER]: varde }), false, varde);
  assert.equal(crmForKunder(PA), true);
});

test("läget per arbetsyta är klassiskt om det inte uttryckligen är crm", () => {
  assert.equal(ytaUr(undefined), "klassisk");
  assert.equal(ytaUr(null), "klassisk");
  assert.equal(ytaUr({}), "klassisk");
  assert.equal(ytaUr({ yta: "CRM" }), "klassisk");
  assert.equal(ytaUr({ yta: "klassisk" }), "klassisk");
  assert.equal(ytaUr("crm"), "klassisk");
  assert.equal(ytaUr({ yta: "crm", annat: 1 }), "crm");
});

test("anvanderCrm kräver flaggan, läget crm och en kund", () => {
  assert.equal(anvanderCrm(kundCrm, PA), true);
  assert.equal(anvanderCrm(kundCrm, AV), false);
  assert.equal(anvanderCrm(kundKlassisk, PA), false);
  assert.equal(anvanderCrm(admin, PA), false);
  assert.equal(anvanderCrm(null, PA), false);
});

// ---- Flaggorna av: allt som i dag ---------------------------------------------

test("flaggorna av: /crm bara för plattformsadmin, som i dag", () => {
  for (const vem of ALLA) assert.equal(narCrm(vem, AV), Boolean(vem?.plattformsadmin));
});

test("flaggorna av: startsidan är /dashboard för alla", () => {
  for (const vem of ALLA) assert.equal(startsida(vem, AV), STARTSIDA_KLASSISK);
});

test("flaggorna av: ingen omdirigering, för någon rad i tabellen", () => {
  for (const rad of OMDIRIGERINGAR) {
    const url = new URL(rad.fran, "https://snajp.test");
    for (const vem of ALLA) {
      assert.equal(omdirigering(vem, url.pathname, url.searchParams, val(rad.crmTillagg), AV), null, rad.fran);
    }
  }
});

test("flaggan på men arbetsytan klassisk: ingen omdirigering och dagens startsida", () => {
  for (const rad of OMDIRIGERINGAR) {
    const url = new URL(rad.fran, "https://snajp.test");
    assert.equal(omdirigering(kundKlassisk, url.pathname, url.searchParams, val(rad.crmTillagg), PA), null, rad.fran);
  }
  assert.equal(startsida(kundKlassisk, PA), STARTSIDA_KLASSISK);
  assert.equal(narCrm(kundKlassisk, PA), false);
});

test("flaggorna av: appmanifestet och 404-sidan pekar på /dashboard som i dag", () => {
  const manifest = readFileSync(join(ROT, "app/manifest.ts"), "utf8");
  assert.match(manifest, /start_url:\s*"\/dashboard"/);
  assert.doesNotMatch(manifest, /CRM_FOR_KUNDER|vaxling/);
  // 404-sidan läser startsidan ur växlingen, som med flaggorna av är /dashboard (testet ovan).
  const fyranollfyra = readFileSync(join(ROT, "app/not-found.tsx"), "utf8");
  assert.match(fyranollfyra, /startsidaForInloggad/);
});

// ---- Flaggan på och arbetsytan crm --------------------------------------------

test("flaggan på: kunden i läget crm når /crm och startar på översikten", () => {
  assert.equal(narCrm(kundCrm, PA), true);
  assert.equal(startsida(kundCrm, PA), STARTSIDA_CRM);
  assert.equal(startsida(admin, PA), STARTSIDA_KLASSISK);
});

test("hela tabellen: varje källa ger sitt mål, och målet finns", () => {
  for (const rad of OMDIRIGERINGAR) {
    const url = new URL(rad.fran, "https://snajp.test");
    const mal = omdirigering(kundCrm, url.pathname, url.searchParams, val(rad.crmTillagg), PA);
    assert.equal(mal, rad.till, rad.fran);
    if (mal) assert.ok(malFinns(mal), `${rad.fran} leder till ${mal}, som inte finns`);
  }
});

test("frågeparametrarna följer med, och Leads-styrningen översätts", () => {
  assert.equal(crmAdress("/dashboard/leads", "vy=korningar&a=1&b=2", val()), "/crm/iris/korningar?a=1&b=2");
  assert.equal(crmAdress("/dashboard/leads", "vy=konversationer&trad=t%201", val()), "/crm/iris/konversationer?trad=t+1");
  assert.equal(crmAdress("/settings/leads", "x=1", val()), "/crm/installningar/iris?x=1");
  assert.equal(crmAdress("/dashboard/", "", val()), STARTSIDA_CRM);
});

test("adresser utanför tabellen och för djupa vägar lämnas orörda", () => {
  for (const vag of ["/", "/leads", "/onboarding", "/admin/kunder", "/crm/iris", "/dashboard/leads/42", "/dashboard/a/b/c", "/settings/leads/mer", "/settings/finnsinte"]) {
    assert.equal(crmAdress(vag, "", val(true)), null, vag);
  }
});

test("varje tabellrad med mål i inställningarna pekar på en byggd sektion, och varje obyggd står kvar", () => {
  for (const s of INSTALLNINGSSEKTIONER) {
    const gammal = gammalInstallningsvag(s.nyckel);
    if (!gammal || gammal.startsWith("/admin")) continue;
    const mal = crmAdress(gammal, "", val());
    assert.equal(mal, s.byggd ? `/crm/installningar/${s.nyckel}` : null, gammal);
  }
});

test("obyggda inställningar har en väg till dagens sida", () => {
  assert.equal(gammalInstallningsvag("team"), "/settings/team");
  assert.equal(gammalInstallningsvag("plan"), "/settings/billing");
  assert.equal(gammalInstallningsvag("tillagg"), "/settings/addons");
  assert.equal(gammalInstallningsvag("foretaget"), "/settings");
  assert.equal(gammalInstallningsvag("vad-ni-saljer"), "/settings/affarskontext");
  assert.equal(gammalInstallningsvag("plattformen/tvasteg"), "/admin/installningar/tvafaktor");
  assert.equal(gammalInstallningsvag("dataskydd"), null);
  assert.equal(gammalInstallningsvag("kanaler"), null);
});
