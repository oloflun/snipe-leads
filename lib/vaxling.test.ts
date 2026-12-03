import assert from "node:assert/strict";
import { existsSync, readdirSync, readFileSync } from "node:fs";
import { dirname, join } from "node:path";
import { test } from "node:test";
import { fileURLToPath } from "node:url";
import { INSTALLNINGSSEKTIONER, menyGrupper, menyvag, sektionSynlig, sektionTillaten, type Installningslage } from "./crm/installningar.ts";
import {
  ADMINSTART_CRM,
  ADMINSTART_KLASSISK,
  CRM_FOR_ADMIN,
  CRM_FOR_KUNDER,
  OMDIRIGERINGAR,
  OMDIRIGERINGAR_ADMIN,
  adminStartsida,
  crmAdminAdress,
  crmForAdmin,
  omdirigeringAdmin,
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

/**
 * Finns sidan som en adress under /crm leder till. Ett segment som inte finns som mapp
 * får gå till en dynamisk mapp på samma nivå (`[id]`), som Nexts egen uppslagning.
 */
function malFinns(till: string): boolean {
  const vag = new URL(till, "https://snajp.test").pathname;
  const delar = vag.split("/").filter(Boolean);
  assert.equal(delar[0], "crm", till);
  if (delar[1] === "installningar") {
    return existsSync(join(ROT, "app/crm/installningar/[[...sektion]]/page.tsx")) && byggd(delar.slice(2).join("/") || "foretaget");
  }
  let mapp = join(ROT, "app");
  for (const del of delar) {
    if (existsSync(join(mapp, del))) {
      mapp = join(mapp, del);
      continue;
    }
    const dynamisk = readdirSync(mapp).find((namn) => /^\[[^.[\]]+\]$/.test(namn));
    if (!dynamisk) return false;
    mapp = join(mapp, dynamisk);
  }
  return existsSync(join(mapp, "page.tsx"));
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
  assert.match(server, /export async function startsidaForInloggad\(\): Promise<string> \{\s*const start = await startsidaFor\(inloggad\);/);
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
  // Kontots fyra var Leads-kundens sista obyggda sektioner; steg 5.5 byggde dem, och de leder
  // inte längre till dagens sidor.
  for (const nyckel of ["plan", "tillagg", "notiser", "tema"]) {
    const s = INSTALLNINGSSEKTIONER.find((x) => x.nyckel === nyckel);
    assert.ok(s?.byggd && !s.idag, nyckel);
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

test("Leads-kundens meny: de byggda sektionerna, Kontots fyra med dem", () => {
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

// ---- Plattformsadmin (CRM_FOR_ADMIN, steg 6.1 efter Antons beställning 2026-12-02) ----

const ADMIN_PA = { [CRM_FOR_ADMIN]: "1" };
const BADA_PA = { [CRM_FOR_ADMIN]: "1", [CRM_FOR_KUNDER]: "1" };
type Adminvy = "admin" | "demo" | "kund";
const VYER: Adminvy[] = ["admin", "kund", "demo"];

/** Adminens läge i arbetsytan, som lib/vaxling-server.ts räknar det ur resolveDashboardState. */
const adminlage = (vy: Adminvy, crmTillagg = false): Installningslage => ({
  products: ["leads", "support", "bookkeeping"],
  addons: crmTillagg ? ["crm"] : [],
  isPlatformAdmin: true,
  vy,
  impersonation: vy === "kund" ? { slug: "exempelbolaget", namn: "Exempelbolaget AB" } : null,
  arLasare: false
});
/** Samma val som vaxlaTillCrm gör för adminen: inställningarna med sidans egna villkor (`sektionTillaten`). */
const adminval = (vy: Adminvy = "admin", crmTillagg = false): Malval => ({
  crmTillagg,
  vy,
  sektionByggd: (nyckel) => INSTALLNINGSSEKTIONER.some((s) => s.nyckel === nyckel && sektionTillaten(s, adminlage(vy, crmTillagg)))
});

test("adminflaggan är av utan variabeln och för allt utom exakt 1", () => {
  assert.equal(crmForAdmin(AV), false);
  for (const varde of ["0", "true", "ja", " 1", ""]) assert.equal(crmForAdmin({ [CRM_FOR_ADMIN]: varde }), false, varde);
  assert.equal(crmForAdmin(ADMIN_PA), true);
  // Kundflaggan slår inte på adminens växling, och tvärtom.
  assert.equal(crmForAdmin(PA), false);
  assert.equal(crmForKunder(ADMIN_PA), false);
});

test("adminflaggan av: adminens startsida och vybyte är /admin och /dashboard som i dag", () => {
  for (const miljo of [AV, PA]) {
    assert.equal(adminStartsida(miljo), ADMINSTART_KLASSISK);
    assert.equal(startsida(admin, miljo), STARTSIDA_KLASSISK);
    assert.equal(startsida({ yta: "klassisk", plattformsadmin: true }, miljo), STARTSIDA_KLASSISK);
  }
});

test("adminflaggan av: ingen omdirigering för adminen, för någon rad i någon tabell, i något läge", () => {
  for (const miljo of [AV, PA]) {
    for (const vy of VYER) {
      for (const rad of [...OMDIRIGERINGAR_ADMIN, ...OMDIRIGERINGAR]) {
        const url = new URL(rad.fran, "https://snajp.test");
        assert.equal(omdirigeringAdmin(true, url.pathname, url.searchParams, adminval(vy, rad.crmTillagg), miljo), null, rad.fran);
      }
    }
  }
});

test("adminflaggan på: en kund leds aldrig av adminens tabell", () => {
  for (const rad of OMDIRIGERINGAR_ADMIN) {
    const url = new URL(rad.fran, "https://snajp.test");
    assert.equal(omdirigeringAdmin(false, url.pathname, url.searchParams, val(rad.crmTillagg), BADA_PA), null, rad.fran);
  }
  // Och kundens tabell leder aldrig till adminytan.
  for (const rad of OMDIRIGERINGAR) assert.ok(!rad.till?.startsWith("/crm/admin"), rad.fran);
});

test("adminflaggan på: startsidan är Admin-översikten, kundens oförändrad", async () => {
  assert.equal(adminStartsida(ADMIN_PA), ADMINSTART_CRM);
  assert.equal(startsida(admin, ADMIN_PA), ADMINSTART_CRM);
  assert.equal(startsida({ yta: "klassisk", plattformsadmin: true }, ADMIN_PA), ADMINSTART_CRM);
  assert.equal(startsida(kundCrm, ADMIN_PA), STARTSIDA_KLASSISK);
  assert.equal(startsida(kundKlassisk, ADMIN_PA), STARTSIDA_KLASSISK);
  assert.equal(startsida(kundCrm, BADA_PA), STARTSIDA_CRM);
  assert.equal(await startsidaFor(async () => admin, ADMIN_PA), ADMINSTART_CRM);
  assert.equal(await startsidaFor(async () => null, ADMIN_PA), STARTSIDA_KLASSISK);
  // Adminflaggan släpper inte in kunder i /crm.
  assert.equal(narCrm(kundCrm, ADMIN_PA), false);
});

test("adminens hela tabell i adminvyn: varje källa ger sitt mål, och målet finns", () => {
  for (const rad of OMDIRIGERINGAR_ADMIN) {
    const url = new URL(rad.fran, "https://snajp.test");
    const mal = omdirigeringAdmin(true, url.pathname, url.searchParams, adminval("admin", rad.crmTillagg), ADMIN_PA);
    assert.equal(mal, rad.till, rad.fran);
    if (mal) assert.ok(malFinns(mal), `${rad.fran} leder till ${mal}, som inte finns`);
  }
});

test("/dashboard utan undersida: Admin-översikten i adminvyn, översikten i demovyn och kundbesöket (UI-18)", () => {
  assert.equal(crmAdminAdress("/dashboard", "", adminval("admin")), ADMINSTART_CRM);
  assert.equal(crmAdminAdress("/dashboard/", "x=1", adminval("admin")), `${ADMINSTART_CRM}?x=1`);
  assert.equal(crmAdminAdress("/dashboard", "", adminval("kund")), STARTSIDA_CRM);
  assert.equal(crmAdminAdress("/dashboard", "", adminval("demo")), STARTSIDA_CRM);
  // En kund påverkas inte: kundens tabell bär inget läge.
  assert.equal(crmAdress("/dashboard", "", val()), STARTSIDA_CRM);
});

/**
 * Får adminen i läget öppna målet, så långt det går att avgöra ur registren: inställningarna
 * med sidans villkor (`sektionTillaten`), och navigeringens poster med `roll: "plattformsadmin"`,
 * som demovyn inte når (app/crm/admin/layout.tsx och app/crm/kvitton/layout.tsx leder den bort).
 */
function vyFarOppna(till: string, vy: Adminvy, crmTillagg = false): boolean {
  const under = new URL(till, "https://snajp.test").pathname.replace(/^\/crm\/?/, "");
  if (under.startsWith("installningar")) {
    const nyckel = under.slice("installningar".length).replace(/^\//, "") || "foretaget";
    const s = INSTALLNINGSSEKTIONER.find((x) => x.nyckel === nyckel);
    return Boolean(s && sektionTillaten(s, adminlage(vy, crmTillagg)));
  }
  const { nycklar, plattform } = registret();
  const post = [...nycklar].filter((n) => under === n || under.startsWith(`${n}/`)).sort((x, y) => y.length - x.length)[0];
  return !(vy === "demo" && post && plattform.has(post));
}

test("i varje läge (adminvy, kundbesök, demovy) leder adminen bara till mål som läget får öppna", () => {
  for (const vy of VYER) {
    for (const rad of [...OMDIRIGERINGAR_ADMIN, ...OMDIRIGERINGAR]) {
      const url = new URL(rad.fran, "https://snajp.test");
      const mal = crmAdminAdress(url.pathname, url.searchParams, adminval(vy, rad.crmTillagg));
      if (!mal) continue;
      assert.ok(malFinns(mal), `${vy}: ${rad.fran} leder till ${mal}, som inte finns`);
      assert.ok(vyFarOppna(mal, vy, rad.crmTillagg), `${vy}: ${rad.fran} leder till ${mal}, som läget inte får öppna`);
    }
  }
});

test("plattformens inställningar och Team: bara dit läget når, annars kvar i dagens app", () => {
  const plattform = ["/admin/installningar/agentinstruktioner", "/admin/installningar/tvafaktor", "/settings/agentinstruktioner", "/settings/tvafaktor"];
  for (const fran of plattform) {
    assert.match(crmAdminAdress(fran, "", adminval("admin")) ?? "", /^\/crm\/installningar\/plattformen\//, fran);
    assert.equal(crmAdminAdress(fran, "", adminval("kund")), null, `kundbesök: ${fran}`);
    assert.equal(crmAdminAdress(fran, "", adminval("demo")), null, `demovy: ${fran}`);
  }
  for (const fran of ["/admin/installningar/team", "/settings/team"]) {
    assert.equal(crmAdminAdress(fran, "", adminval("admin")), "/crm/installningar/team", fran);
    assert.equal(crmAdminAdress(fran, "", adminval("demo")), null, `demovy: ${fran}`);
  }
  // Adminytan och Kvitton i demovyn står kvar; i kundbesöket leds de som i adminvyn.
  for (const fran of ["/admin", "/admin/kunder", "/admin/korningar/k-1", "/admin/kvitton", "/dashboard/kvitton"]) {
    assert.equal(crmAdminAdress(fran, "", adminval("demo")), null, `demovy: ${fran}`);
    assert.ok(crmAdminAdress(fran, "", adminval("kund")), `kundbesök: ${fran}`);
  }
});

test("kundens rader gäller adminen också (kundbesöket), med Kvitton som enda skillnad", () => {
  for (const rad of OMDIRIGERINGAR) {
    const url = new URL(rad.fran, "https://snajp.test");
    if (url.pathname.startsWith("/admin")) continue;
    const mal = crmAdminAdress(url.pathname, url.searchParams, adminval("kund", rad.crmTillagg));
    // Plattformens inställningar når kundbesöket inte (prövas för sig nedan).
    if (rad.till?.startsWith("/crm/installningar/plattformen/")) {
      assert.equal(mal, null, rad.fran);
      continue;
    }
    if (/^\/dashboard\/(kvitton|bokforing)$/.test(url.pathname)) {
      assert.equal(mal, "/crm/kvitton", rad.fran);
      continue;
    }
    assert.equal(mal, rad.till, rad.fran);
  }
});

test("adminprefixet för kundens vyer ger samma mål som /dashboard", () => {
  const adminensEgna = /^\/admin\/(kunder|paket|korningar|handelser|testkorningar|agentanvandning|bokforingsanvandning|installningar|arbetsyta)(\/|$)/;
  for (const vy of VYER) {
    for (const rad of OMDIRIGERINGAR) {
      const url = new URL(rad.fran, "https://snajp.test");
      if (!url.pathname.startsWith("/dashboard/")) continue;
      const somAdmin = url.pathname.replace(/^\/dashboard/, "/admin");
      if (adminensEgna.test(somAdmin)) continue;
      assert.equal(
        crmAdminAdress(somAdmin, url.searchParams, adminval(vy, rad.crmTillagg)),
        crmAdminAdress(url.pathname, url.searchParams, adminval(vy, rad.crmTillagg)),
        `${vy}: ${somAdmin}`
      );
    }
  }
});

test("växlingen sitter i sidorna, inte i layouterna, och gör ingenting med flaggorna av (granskningen, fynd 1)", () => {
  // Proxyn är orörd av växlingen.
  const proxy = readFileSync(join(ROT, "proxy.ts"), "utf8");
  assert.doesNotMatch(proxy, /vaxling|CRM_FOR_ADMIN|CRM_FOR_KUNDER/);
  // Varje sida under /admin, /dashboard och /settings anropar växlingen.
  const sidor: string[] = [];
  const samla = (mapp: string) => {
    for (const namn of readdirSync(join(ROT, mapp), { withFileTypes: true })) {
      if (namn.isDirectory()) samla(join(mapp, namn.name));
      else if (namn.name === "page.tsx") sidor.push(join(mapp, namn.name));
    }
  };
  for (const mapp of ["app/admin", "app/dashboard", "app/settings"]) samla(mapp);
  assert.ok(sidor.length >= 17, `${sidor.length} sidor`);
  for (const fil of sidor) assert.match(readFileSync(join(ROT, fil), "utf8"), /await vaxlaTillCrm\(/, fil);
  // Ingen layout växlar: den renderas inte om vid navigering.
  for (const fil of ["app/admin/layout.tsx", "app/settings/layout.tsx", "app/dashboard/layout.tsx"]) {
    assert.doesNotMatch(readFileSync(join(ROT, fil), "utf8"), /await (vaxlaTillCrm|adminMalICrm)\(/, fil);
  }
  // Dagens adminomdirigering i arbetsytan står kvar med flaggan av.
  const dashboard = readFileSync(join(ROT, "app/dashboard/layout.tsx"), "utf8");
  assert.match(dashboard, /if \(state\.isPlatformAdmin && state\.vy === "admin" && !crmForAdmin\(\)\) \{\s*redirect\("\/admin"\);/);
  const server = readFileSync(join(ROT, "lib/vaxling-server.ts"), "utf8").replace(/\r\n/g, "\n");
  // Med båda flaggorna av: tillbaka innan något frågas.
  assert.match(server, /export async function vaxlaTillCrm\([^)]*\): Promise<void> \{\n\s*const kunder = crmForKunder\(\);\n\s*const admin = crmForAdmin\(\);\n\s*if \(!kunder && !admin\) return;/);
  // En kund kostar ingen adminfråga: getPlatformAdmin bara när kontexten säger plattformsadmin.
  assert.match(server, /if \(context\.isPlatformAdmin\) \{[\s\S]*?if \(!admin \|\| !\(await getPlatformAdmin\(\)\)\) return;/);
  // Vybytet och inloggningen: dagens adresser utan flaggan.
  const vy = readFileSync(join(ROT, "lib/actions/vy.ts"), "utf8");
  assert.equal((vy.match(/crmForAdmin\(\) \? STARTSIDA_CRM : "\/dashboard"/g) ?? []).length, 2);
  assert.match(vy, /return \{ url: adminStartsida\(\) \};/);
  assert.match(readFileSync(join(ROT, "lib/actions/auth.ts"), "utf8"), /return tillAdmin \? nextPath : adminStartsida\(\);/);
});

test("en admin som stoppas av tvåfaktorkravet får inrullningen, inte Admin-översikten (granskningen, fynd 3)", () => {
  const server = readFileSync(join(ROT, "lib/vaxling-server.ts"), "utf8").replace(/\r\n/g, "\n");
  assert.match(
    server,
    /export async function startsidaForInloggad\(\): Promise<string> \{\n\s*const start = await startsidaFor\(inloggad\);\n\s*if \(start === ADMINSTART_CRM && !\(await getPlatformAdmin\(\)\)\) return "\/settings\/tvafaktor";\n\s*return start;\n\s*\}/
  );
  // Utan adminflaggan blir startsidan aldrig Admin-översikten, så ingen extra fråga ställs.
  for (const vem of ALLA) for (const miljo of [AV, PA]) assert.notEqual(startsida(vem, miljo), ADMINSTART_CRM);
});

test("adminflaggan av: startsidan frågar inte databasen", async () => {
  let fragor = 0;
  const hamta = async (): Promise<Vem | null> => {
    fragor += 1;
    throw new Error("databasen får inte frågas med flaggorna av");
  };
  for (const varde of ["0", "true", ""]) assert.equal(await startsidaFor(hamta, { [CRM_FOR_ADMIN]: varde }), STARTSIDA_KLASSISK, varde);
  assert.equal(fragor, 0);
});

test("kundens sida i det nya bär växeln för läget, och den ritas inte med flaggan av", () => {
  const kort = readFileSync(join(ROT, "components/crm/app/admin/kunder/Ytakort.tsx"), "utf8");
  assert.match(kort, /if \(lage\?\.fel === "avstangd"\) return null;/);
  assert.match(readFileSync(join(ROT, "components/crm/app/admin/kunder/AgentprofilFlik.tsx"), "utf8"), /<Ytakort id=\{id\} kalla=\{kalla\} \/>/);
  const actions = readFileSync(join(ROT, "lib/actions/yta.ts"), "utf8");
  assert.equal((actions.match(/if \(!crmForKunder\(\)\) return \{ fel: "avstangd" \};/g) ?? []).length, 2);
});

/**
 * Navigeringsregistrets nycklar ur källan (lib/crm/navigering.ts importerar verktygslådan,
 * som node inte kan läsa): varje `nyckel: "…"` och varje `fran("…"`, de som står med
 * `byggd: false`, och de som bara plattformsadmin når (`roll: "plattformsadmin"`).
 */
function registret(): { nycklar: Set<string>; obyggda: Set<string>; plattform: Set<string> } {
  const kalla = readFileSync(join(ROT, "lib/crm/navigering.ts"), "utf8");
  const nycklar = new Set<string>();
  const obyggda = new Set<string>();
  const plattform = new Set<string>();
  // En post är en rad `fran(…)`, eller ett objekt från `{` till `},` (över en eller flera rader).
  const poster = [...kalla.replace(/\r\n/g, "\n").matchAll(/^\s*(fran\([^\n]*|\{ nyckel:[^\n]*|\{\n[\s\S]*?\n\s*\},?)$/gm)].map((m) => m[1]);
  for (const post of poster) {
    const forsta = /^fran\("([^"]+)"/.exec(post);
    const nyckel = /nyckel: "([^"]+)"/.exec(post)?.[1] ?? forsta?.[1];
    if (!nyckel) continue;
    nycklar.add(nyckel);
    if (/byggd: false/.test(post)) obyggda.add(nyckel);
    if (/roll: "plattformsadmin"/.test(post)) plattform.add(nyckel);
  }
  return { nycklar, obyggda, plattform };
}

test("varje mål i båda tabellerna står i navigeringsregistret och är byggt", () => {
  const { nycklar, obyggda, plattform } = registret();
  assert.ok(nycklar.size > 20, "registret gick inte att läsa");
  for (const n of ["admin", "admin/kunder", "admin/logg", "kvitton"]) assert.ok(plattform.has(n), `${n} saknar rollen i registret`);
  for (const rad of [...OMDIRIGERINGAR, ...OMDIRIGERINGAR_ADMIN]) {
    if (!rad.till) continue;
    const under = new URL(rad.till, "https://snajp.test").pathname.replace(/^\/crm\/?/, "");
    if (under.startsWith("installningar")) continue; // sektionerna prövas mot INSTALLNINGSSEKTIONER ovan
    // Den längsta nyckeln adressen börjar med, som postForVag.
    const post = [...nycklar].filter((n) => under === n || under.startsWith(`${n}/`)).sort((x, y) => y.length - x.length)[0];
    assert.ok(post, `${rad.till} har ingen post i registret`);
    assert.ok(!obyggda.has(post), `${rad.till} hör till ${post}, som inte är byggd`);
  }
});
