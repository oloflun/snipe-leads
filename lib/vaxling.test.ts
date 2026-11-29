import assert from "node:assert/strict";
import { existsSync, readFileSync } from "node:fs";
import { dirname, join } from "node:path";
import { test } from "node:test";
import { fileURLToPath } from "node:url";
import { INSTALLNINGSSEKTIONER, menyGrupper, menyvag, sektionSynlig, type Installningslage } from "./crm/installningar.ts";
import {
  CRM_FOR_KUNDER,
  OMDIRIGERINGAR,
  STARTSIDA_CRM,
  STARTSIDA_KLASSISK,
  anvanderCrm,
  crmAdress,
  crmForKunder,
  nyaKunderTillCrm,
  gammalInstallningsvag,
  narCrm,
  omdirigering,
  startsida,
  startsidaFor,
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
  // 404-sidan läser startsidan ur växlingen (startsidaForInloggad), som går genom
  // startsidaFor: testet nedan prövar det som faktiskt körs.
  const fyranollfyra = readFileSync(join(ROT, "app/not-found.tsx"), "utf8");
  assert.match(fyranollfyra, /await startsidaForInloggad\(\)/);
  const server = readFileSync(join(ROT, "lib/vaxling-server.ts"), "utf8");
  assert.match(server, /export async function startsidaForInloggad\(\): Promise<string> \{\s*return startsidaFor\(inloggad\);\s*\}/);
  assert.match(server, /export async function startsidaForKund\([^)]*\): Promise<string> \{\s*return startsidaFor\(/);
});

test("flaggorna av: startsidan efter inloggning och på 404 är /dashboard, utan att den inloggade slås upp", async () => {
  let fragor = 0;
  const hamta = async (): Promise<Vem | null> => {
    fragor += 1;
    throw new Error("databasen får inte frågas med flaggan av");
  };
  assert.equal(await startsidaFor(hamta, AV), STARTSIDA_KLASSISK);
  for (const varde of ["0", "true", ""]) assert.equal(await startsidaFor(hamta, { [CRM_FOR_KUNDER]: varde }), STARTSIDA_KLASSISK, varde);
  assert.equal(fragor, 0);
});

test("flaggan på: startsidan följer den inloggade", async () => {
  for (const vem of ALLA) assert.equal(await startsidaFor(async () => vem, PA), startsida(vem, PA));
  assert.equal(await startsidaFor(async () => kundCrm, PA), STARTSIDA_CRM);
  assert.equal(await startsidaFor(async () => null, PA), STARTSIDA_KLASSISK);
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
  assert.equal(crmAdress("/dashboard/leads", "vy=korningar&id=job-1", val()), "/crm/iris/korningar/job-1");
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

test("registrets länk till dagens sida är samma adress som växlingens karta", () => {
  for (const s of INSTALLNINGSSEKTIONER) {
    if (s.idag) {
      assert.equal(s.byggd, false, `${s.nyckel} är byggd men leder fortfarande till ${s.idag}`);
      assert.equal(s.idag, gammalInstallningsvag(s.nyckel), s.nyckel);
    }
  }
  // Leads-kundens obyggda sektioner i dag: Kontots fyra (lib/routes.ts: settingsGroups,
  // där Team döljs för en kund eftersom SettingsNav räknar en kund som vyn `kund`).
  for (const nyckel of ["plan", "tillagg", "notiser", "tema"]) {
    assert.ok(INSTALLNINGSSEKTIONER.find((s) => s.nyckel === nyckel)?.idag, nyckel);
  }
});

// ---- Inställningsmenyn (steg 6.1, punkt 6) -------------------------------------

const leadsKund: Installningslage = { products: ["leads"], addons: [], isPlatformAdmin: false, vy: "admin" };
const sektion = (nyckel: string) => {
  const s = INSTALLNINGSSEKTIONER.find((x) => x.nyckel === nyckel);
  assert.ok(s, nyckel);
  return s;
};

test("Team syns som i dag: bara för plattformsadmin i adminvyn, aldrig för en kund", () => {
  for (const vy of ["admin", "demo", "kund"] as const) {
    assert.equal(sektionSynlig(sektion("team"), { ...leadsKund, vy }), false, vy);
  }
  assert.equal(sektionSynlig(sektion("team"), { ...leadsKund, isPlatformAdmin: true, vy: "admin" }), true);
  assert.equal(sektionSynlig(sektion("team"), { ...leadsKund, isPlatformAdmin: true, vy: "demo" }), false);
  assert.equal(sektionSynlig(sektion("plattformen/instruktioner"), leadsKund), false);
});

test("Leads-kundens meny: de byggda sektionerna och Kontots fyra till dagens sidor", () => {
  const nycklar = menyGrupper(leadsKund).flatMap((g) => g.sektioner.map((s) => s.nyckel));
  for (const nyckel of ["plan", "tillagg", "notiser", "tema"]) assert.ok(nycklar.includes(nyckel), nyckel);
  for (const nyckel of ["team", "plattformen/instruktioner", "plattformen/tvasteg"]) assert.ok(!nycklar.includes(nyckel), nyckel);
  for (const s of INSTALLNINGSSEKTIONER) {
    if (nycklar.includes(s.nyckel)) assert.ok(s.byggd || s.idag, `${s.nyckel} står i menyn utan att leda någonstans`);
  }
});

test("menyn leder till dagens sidor bara från appen, aldrig ut ur förhandsvisningen (UI-29)", () => {
  for (const s of INSTALLNINGSSEKTIONER) {
    const iAppen = menyvag("/crm", s);
    const iForhandsvisningen = menyvag("/forhandsvisning/crm", s);
    if (s.byggd || !s.idag) {
      assert.equal(iAppen, `/crm/installningar/${s.nyckel}`);
      assert.equal(iForhandsvisningen, `/forhandsvisning/crm/installningar/${s.nyckel}`);
    } else {
      assert.equal(iAppen, s.idag);
      assert.equal(iForhandsvisningen, null, s.nyckel);
    }
  }
});

// ---- Tilläggsgrinden (steg 6.1, UI-16) ------------------------------------------

/** Vyerna under Kunder och Data: de enda som kräver tillägget Snajp CRM. */
const KRAVER_TILLAGG = ["bolag", "personer", "affarer", "uppgifter", "synk", "sparrar", "utvecklare"];

test("skalet stänger aldrig hela CRM:et när tillägget saknas", () => {
  const ram = readFileSync(join(ROT, "components/crm/app/CrmRam.tsx"), "utf8").replace(/\r\n/g, "\n");
  const start = ram.indexOf("function Innehall(");
  assert.ok(start >= 0, "Innehall finns inte i CrmRam.tsx");
  const innehall = ram.slice(start, ram.indexOf("\n}\n", start));
  assert.doesNotMatch(innehall, /TillaggSaknas|KraverTillagg|"saknas"/, "Innehall stänger CRM:et på tillägget igen");
  assert.doesNotMatch(ram, /<TillaggSaknas\b/, "CrmRam renderar helsidan själv");
});

test("bara Kunder och Data kräver tillägget, i navigeringen, appen och förhandsvisningen", () => {
  const nav = readFileSync(join(ROT, "lib/crm/navigering.ts"), "utf8");
  assert.equal((nav.match(/tillagg: "crm"/g) ?? []).length, KRAVER_TILLAGG.length);
  const forhand = readFileSync(join(ROT, "app/forhandsvisning/crm/Forhandsvisning.tsx"), "utf8");
  for (const vy of KRAVER_TILLAGG) {
    assert.match(nav, new RegExp(`fran\\("${vy}", "(kunder|data)", \\{ tillagg: "crm" \\}\\)`), vy);
    assert.match(readFileSync(join(ROT, "app/crm", vy, "page.tsx"), "utf8"), /<KraverTillagg>/, vy);
    assert.match(forhand, new RegExp(`visad === "${vy}" \\? <KraverTillagg`), vy);
  }
  for (const vag of ["oversikt", "iris", "iris/leads", "installningar/[[...sektion]]"]) {
    const fil = join(ROT, "app/crm", ...vag.split("/"), "page.tsx");
    assert.ok(existsSync(fil), vag);
    assert.doesNotMatch(readFileSync(fil, "utf8"), /KraverTillagg|TillaggSaknas/, vag);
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

test("en ny kund startar i det nya bara med båda flaggorna (CRM_NYA_KUNDER, migration 170)", () => {
  assert.equal(nyaKunderTillCrm({}), false);
  assert.equal(nyaKunderTillCrm({ CRM_NYA_KUNDER: "1" }), false);
  assert.equal(nyaKunderTillCrm({ CRM_FOR_KUNDER: "1" }), false);
  assert.equal(nyaKunderTillCrm({ CRM_FOR_KUNDER: "1", CRM_NYA_KUNDER: "true" }), false);
  assert.equal(nyaKunderTillCrm({ CRM_FOR_KUNDER: "1", CRM_NYA_KUNDER: "1" }), true);
});
