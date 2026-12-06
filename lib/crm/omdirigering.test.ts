import assert from "node:assert/strict";
import { existsSync, readdirSync, readFileSync } from "node:fs";
import { dirname, join } from "node:path";
import { test } from "node:test";
import { fileURLToPath } from "node:url";
import { INSTALLNINGSSEKTIONER } from "./installningar.ts";
import {
  GAMLA_GRANSSNITTET,
  INSTALLNINGSSLUGGAR,
  OMDIRIGERINGAR,
  arGammalLeadslank,
  forhandsvisningsvag,
  gammalReserv,
  gamlaGranssnittet,
  gammalAdress,
  gammalOmskrivning,
  proxyOmdirigering
} from "./omdirigering.ts";

const ROT = join(dirname(fileURLToPath(import.meta.url)), "..", "..");
const APP = join(ROT, "app", "(app)");

const byggd = (nyckel: string) => INSTALLNINGSSEKTIONER.some((s) => s.nyckel === nyckel && s.byggd);

/**
 * Finns sidan en adress leder till i det nya gränssnittet (`app/(app)/dashboard/...` och
 * `app/(app)/admin/...`). Ett segment som inte finns som mapp får gå till en dynamisk mapp
 * på samma nivå (`[id]`), som Nexts egen uppslagning, men aldrig till den fångande vägen
 * för gamla adresser (`[...gammal]`).
 */
function sidaFinns(till: string): boolean {
  const vag = new URL(till, "https://snajp.test").pathname;
  const delar = vag.split("/").filter(Boolean);
  if (delar[0] !== "dashboard" && delar[0] !== "admin") return false;
  if (delar[0] === "dashboard" && delar[1] === "installningar") {
    return existsSync(join(APP, "dashboard/installningar/[[...sektion]]/page.tsx")) && (delar.length === 2 || byggd(delar.slice(2).join("/")));
  }
  let mapp = APP;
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

const dela = (adress: string) => {
  const u = new URL(adress, "https://snajp.test");
  return { vag: u.pathname, sok: u.searchParams };
};

// ---- Nödbromsen -------------------------------------------------------------------

test("nödbromsen är av utan variabeln och för allt utom exakt 1", () => {
  assert.equal(gamlaGranssnittet({}), false);
  for (const varde of ["0", "true", "ja", " 1", ""]) assert.equal(gamlaGranssnittet({ [GAMLA_GRANSSNITTET]: varde }), false, varde);
  assert.equal(gamlaGranssnittet({ [GAMLA_GRANSSNITTET]: "1" }), true);
});

test("nödbromsen skriver om dagens tre ytor till /gamla, och bara dem", () => {
  for (const vag of ["/dashboard", "/dashboard/leads", "/admin", "/admin/kunder/t-1", "/settings", "/settings/tema"]) {
    assert.equal(gammalOmskrivning(vag), `/gamla${vag}`, vag);
  }
  // `/login`, `/auth/reset` och `/onboarding` är dagens sidor med och utan bromsen (2026-12-03).
  for (const vag of ["/", "/dashboards", "/administration", "/auth", "/auth/annat", "/crm", "/api/admin/kunder", "/demo", "/gamla/dashboard", "/onboarding", "/login", "/auth/reset"]) {
    assert.equal(gammalOmskrivning(vag), null, vag);
  }
});

test("dagens app ligger under app/gamla och svarar 404 utan bromsen", () => {
  for (const sida of ["dashboard/layout.tsx", "admin/layout.tsx", "settings/layout.tsx"]) {
    assert.ok(existsSync(join(ROT, "app", "gamla", sida)), sida);
  }
  // Inloggningen, återställningen och onboardingen ligger inte under app/gamla: de är dagens sidor direkt.
  for (const mapp of ["onboarding", "login", "auth"]) assert.ok(!existsSync(join(ROT, "app", "gamla", mapp)), mapp);
  assert.match(readFileSync(join(ROT, "app", "onboarding", "page.tsx"), "utf8"), /<OnboardingWizard/);
  assert.match(readFileSync(join(ROT, "app", "login", "page.tsx"), "utf8"), /<LoginSida/);
  assert.match(readFileSync(join(ROT, "app", "auth", "reset", "page.tsx"), "utf8"), /<ResetPasswordForm/);
  const layout = readFileSync(join(ROT, "app", "gamla", "layout.tsx"), "utf8");
  assert.match(layout, /gamlaGranssnittet\(\)/);
  assert.match(layout, /notFound\(\)/);
});

// ---- Tabellen ---------------------------------------------------------------------

test("hela tabellen: varje källa ger sitt mål, och varje mål finns som sida", () => {
  for (const rad of OMDIRIGERINGAR) {
    const { vag, sok } = dela(rad.fran);
    const mal = gammalAdress(vag, sok, { crmTillagg: rad.crmTillagg === true, admin: rad.admin === true });
    assert.equal(mal, rad.till, rad.fran);
    if (rad.till) assert.ok(sidaFinns(rad.till), `${rad.till} (från ${rad.fran}) finns inte som sida`);
  }
});

test("en adress som står kvar i tabellen är en sida i det nya, eller har inget mål alls", () => {
  for (const rad of OMDIRIGERINGAR) {
    if (rad.till !== null) continue;
    const vag = dela(rad.fran).vag;
    const finnsinte = /finnsinte|okand|\/mer$/.test(vag);
    if (finnsinte) assert.equal(sidaFinns(vag), false, vag);
    else if (!vag.startsWith("/settings")) assert.ok(sidaFinns(vag), `${vag} står kvar men är ingen sida`);
  }
});

test("frågeparametrarna följer med, och Leads-styrningen översätts", () => {
  assert.equal(gammalAdress("/dashboard/leads", "vy=konversationer&trad=t-9&utm_source=mejl", { crmTillagg: false }), "/dashboard/leads/konversationer?trad=t-9&utm_source=mejl");
  assert.equal(gammalAdress("/admin/kunder/t-1/data", "agent=leads", { crmTillagg: false }), "/admin/kunder/t-1?agent=leads&flik=uppgifter");
  assert.equal(gammalAdress("/settings/mailboxes", "kod=ok&fel=nej", { crmTillagg: false }), "/dashboard/installningar/inkorgar?kod=ok&fel=nej");
});

test("Leads-översikten leder bara gamla länkar vidare, aldrig sin egen adress", () => {
  assert.equal(arGammalLeadslank(new URLSearchParams("")), false);
  assert.equal(arGammalLeadslank(new URLSearchParams("utm_source=mejl")), false);
  for (const p of ["vy=korningar", "lead=p-1", "del=saljlista", "flik=skickat", "crm=1"]) assert.equal(arGammalLeadslank(new URLSearchParams(p)), true, p);
});

test("varje gammal inställningsslugg leder till en byggd sektion", () => {
  for (const [slugg, nyckel] of Object.entries(INSTALLNINGSSLUGGAR)) {
    assert.ok(byggd(nyckel), `${slugg} → ${nyckel} är inte byggd`);
    assert.equal(proxyOmdirigering(slugg ? `/settings/${slugg}` : "/settings", ""), `/dashboard/installningar/${nyckel}`);
  }
});

test("proxyn leder bara /crm och /settings, aldrig /dashboard eller /admin", () => {
  assert.equal(proxyOmdirigering("/dashboard/companies", ""), null);
  assert.equal(proxyOmdirigering("/admin/korningar", ""), null);
  assert.equal(proxyOmdirigering("/crmx", ""), null);
  assert.equal(proxyOmdirigering("/settingsx", ""), null);
  assert.equal(proxyOmdirigering("/crm/admin/kunder/t-1", "flik=uppgifter"), "/admin/kunder/t-1?flik=uppgifter");
});

test("ingen gammal adress leder till /crm eller till /dashboard/admin", () => {
  for (const rad of OMDIRIGERINGAR) {
    if (!rad.till) continue;
    assert.doesNotMatch(rad.till, /^\/crm(\/|$|\?)/, rad.fran);
    assert.doesNotMatch(rad.till, /^\/dashboard\/admin/, rad.fran);
  }
});

test("de fångande vägarna och Leads-översikten använder tabellen", () => {
  for (const fil of ["dashboard/[...gammal]/page.tsx", "admin/[...gammal]/page.tsx", "dashboard/leads/page.tsx"]) {
    const kod = readFileSync(join(APP, fil), "utf8");
    assert.match(kod, /[gG]ammalAdress/, fil);
  }
});

test("miljön crm leder den inloggade ytan till samma vy i förhandsvisningen", () => {
  assert.equal(forhandsvisningsvag("/dashboard"), "/forhandsvisning/crm");
  assert.equal(forhandsvisningsvag("/dashboard/leads/alla"), "/forhandsvisning/crm/leads/alla");
  assert.equal(forhandsvisningsvag("/admin"), "/forhandsvisning/crm/admin");
  assert.equal(forhandsvisningsvag("/admin/kunder/t-1"), "/forhandsvisning/crm/admin/kunder/t-1");
  assert.equal(forhandsvisningsvag("/crm/iris/leads"), "/forhandsvisning/crm/leads/alla");
  assert.equal(forhandsvisningsvag("/crm/kundtjanst/arenden"), "/forhandsvisning/crm/support/arenden");
  assert.equal(forhandsvisningsvag("/crm"), "/forhandsvisning/crm");
  assert.equal(forhandsvisningsvag("/login"), "/forhandsvisning/crm");
  assert.equal(forhandsvisningsvag("/settings/tema"), "/forhandsvisning/crm");
});

// ---- Inga slingor (granskningen av steg 7, fynd 1) ------------------------------------

/** Följer omdirigeringarna som sidorna gör, tills en adress står kvar. Kastar vid en slinga. */
function kedja(start: string, val: { crmTillagg: boolean; admin?: boolean }): string[] {
  const steg = [start];
  let nu = start;
  for (let i = 0; i < 6; i++) {
    const { vag, sok } = dela(nu);
    const mal = gammalAdress(vag, sok, val);
    if (mal == null) return steg;
    assert.notEqual(mal, nu, `${start}: målet är källan själv (${mal})`);
    assert.ok(!steg.includes(mal), `${start}: slinga ${[...steg, mal].join(" → ")}`);
    steg.push(mal);
    nu = mal;
  }
  assert.fail(`${start}: tar inte slut efter sex steg (${steg.join(" → ")})`);
}

/** Tomma och okända värden på varje parameter dagens adresser styrde med. */
const KONSTIGA = ["lead=", "vy=", "vy=okand", "del=", "del=okand", "flik=", "flik=okand", "crm=", "crm=0", "id=", "level=", "vy=oversikt&lead=", "vy=korningar&id=", "vy=listor&del=", "lead=&vy=", "utm_source="];

test("varje källa i tabellen, också med tomma och okända parametrar, leder aldrig till sig själv och tar slut", () => {
  for (const rad of OMDIRIGERINGAR) {
    for (const val of [{ crmTillagg: false }, { crmTillagg: true }, { crmTillagg: false, admin: true }]) {
      kedja(rad.fran, val);
      const { vag, sok } = dela(rad.fran);
      for (const extra of KONSTIGA) {
        const fraga = [sok.toString(), extra].filter(Boolean).join("&");
        kedja(fraga ? `${vag}?${fraga}` : vag, val);
      }
    }
  }
});

test("ett tomt lead räknas inte som en gammal länk, och följer aldrig med till målet", () => {
  assert.equal(arGammalLeadslank(new URLSearchParams("lead=")), false);
  assert.equal(gammalAdress("/dashboard/leads", "lead=", { crmTillagg: false }), null);
  assert.equal(gammalAdress("/admin/leads", "lead=", { crmTillagg: false }), "/dashboard/leads");
  assert.equal(gammalAdress("/dashboard/leads", "vy=oversikt&lead=", { crmTillagg: false }), "/dashboard/leads");
});

// ---- Den omvända vägen under nödbromsen (granskningen av steg 7, fynd 4) --------------

/** Finns sidan i dagens app (app/gamla), med dynamiska och fångande mappar som Nexts uppslagning. */
function gammalSidaFinns(adress: string): boolean {
  const delar = new URL(adress, "https://snajp.test").pathname.split("/").filter(Boolean);
  let mapp = join(ROT, "app", "gamla");
  for (const del of delar) {
    if (existsSync(join(mapp, del))) {
      mapp = join(mapp, del);
      continue;
    }
    const namn = readdirSync(mapp);
    const fangande = namn.find((n) => /^\[\[?\.\.\./.test(n));
    if (fangande) return existsSync(join(mapp, fangande, "page.tsx"));
    const dynamisk = namn.find((n) => /^\[[^.[\]]+\]$/.test(n));
    if (!dynamisk) return false;
    mapp = join(mapp, dynamisk);
  }
  if (existsSync(join(mapp, "page.tsx"))) return true;
  const valfri = readdirSync(mapp).find((n) => n.startsWith("[[..."));
  return Boolean(valfri && existsSync(join(mapp, valfri, "page.tsx")));
}

test("med bromsen leder det nya gränssnittets adresser till närmaste flik i dagens app", () => {
  const fall: [string, string | null][] = [
    ["/dashboard/oversikt", "/dashboard"],
    ["/dashboard/leads/alla?lead=p-1", "/dashboard/leads?lead=p-1"],
    ["/dashboard/leads/korningar", "/dashboard/leads?vy=korningar"],
    ["/dashboard/leads/korningar/k-1", "/dashboard/leads?vy=korningar"],
    ["/dashboard/leads/kampanjer", "/dashboard/leads?vy=erbjudanden"],
    ["/dashboard/leads/produkter", "/dashboard/leads?vy=erbjudanden"],
    ["/dashboard/leads/produkter/p-1?flik=mejl", "/dashboard/leads?flik=mejl&vy=erbjudanden"],
    ["/dashboard/leads/utkast?utkast=q1", "/dashboard/leads?utkast=q1&vy=utkast"],
    ["/dashboard/support/arenden?arende=a-1", "/dashboard/support?arende=a-1"],
    ["/dashboard/installningar/iris", "/settings/leads"],
    ["/dashboard/installningar/plan", "/settings/billing"],
    ["/dashboard/installningar/plattformen/tvasteg", "/settings/tvafaktor"],
    ["/dashboard/installningar/kanaler", "/settings"],
    ["/dashboard/installningar", "/settings"],
    ["/dashboard/kvitton/underlag", "/dashboard/kvitton"],
    ["/dashboard/bolag?bolag=b-1", "/dashboard?bolag=b-1"],
    ["/dashboard/synk", "/dashboard"],
    ["/admin/logg", "/admin/korningar"],
    ["/admin/logg/k-1", "/admin/korningar/k-1"],
    ["/crm", "/dashboard"],
    ["/crm/iris/leads?lead=p-1", "/dashboard/leads?lead=p-1"],
    ["/crm/iris/korningar/k-1", "/dashboard/leads?vy=korningar"],
    ["/crm/kundtjanst/arenden", "/dashboard/support"],
    ["/crm/installningar/rost", "/settings/soul"],
    ["/crm/admin/kunder/t-1", "/admin/kunder/t-1"],
    ["/crm/admin/logg", "/admin/korningar"],
    ["/crm/larande", "/dashboard/larande"],
    // Det dagens app har själv står kvar.
    ["/dashboard", null],
    ["/dashboard/leads", null],
    ["/dashboard/leads?vy=korningar", null],
    ["/dashboard/leads/listor", null],
    ["/dashboard/leads/kontroll", null],
    ["/dashboard/support", null],
    ["/dashboard/kvitton", null],
    ["/dashboard/companies/p-1", null],
    ["/dashboard/iris/korningar", null],
    ["/admin", null],
    ["/admin/kunder/t-1/data", null],
    ["/admin/installningar/leads", null],
    ["/admin/leads?vy=korningar", null],
    ["/settings/leads", null],
    ["/login", null]
  ];
  for (const [fran, till] of fall) {
    const { vag, sok } = dela(fran);
    assert.equal(gammalReserv(vag, sok), till, fran);
    if (till) {
      assert.ok(gammalSidaFinns(till), `${till} finns inte i dagens app`);
      // Målet är dagens egen adress: den omvända vägen leder aldrig vidare därifrån.
      assert.equal(gammalReserv(dela(till).vag, dela(till).sok), null, till);
    }
  }
});

test("varje mål i tabellen leder med bromsen till en sida i dagens app, i högst ett steg", () => {
  for (const rad of OMDIRIGERINGAR) {
    for (const adress of [rad.fran, rad.till].filter((a): a is string => Boolean(a))) {
      const { vag, sok } = dela(adress);
      const mal = gammalReserv(vag, sok);
      const slut = mal ?? adress;
      if (mal) assert.equal(gammalReserv(dela(mal).vag, dela(mal).sok), null, `${adress} → ${mal}`);
      if (!/finnsinte|okand|\/mer$/.test(slut) && !slut.startsWith("/settings")) assert.ok(gammalSidaFinns(slut), `${adress} → ${slut}`);
    }
  }
});

test("proxyn använder den omvända vägen bara med bromsen dragen", () => {
  const proxy = readFileSync(join(ROT, "proxy.ts"), "utf8");
  assert.match(proxy, /if \(broms\) \{\s*\r?\n\s*const tillbaka = gammalReserv\(pathname, request\.nextUrl\.search\);/);
});
