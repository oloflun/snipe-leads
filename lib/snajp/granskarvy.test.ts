/**
 * Granskarens vy i appen (K2, den autonoma supportagenten). Kör: node --test lib/snajp/granskarvy.test.ts
 *
 * Fyra delar:
 *  1. Vägarna: granskarens session ritar kundens sidor under /dashboard och aldrig en adminvy.
 *     Provet går igenom navigationens register (NAVDATA och SEKTIONSDATA) och adminytans
 *     sidor på disken, och fäller om en adminvy eller något under Plattform blir nåbar.
 *  2. Proxyns beslut: med brytaren av, med en inloggning eller utan en kaka i rätt form gör
 *     proxyn som förut. Varje skrivning, serveråtgärder med, nekas, och en sida granskaren
 *     inte får öppna svarar 404.
 *  3. Arbetsytan och rapportörens omfång layouten bygger ur backendens svar: rapportörens
 *     roll och insyn, skrivskyddat i alla lager oavsett roll.
 *  4. En grind över källan: proxy.ts, layouten, dashboard.ts och vy.ts går den vägen, och
 *     ändringen i proxyn och layouten är liten.
 */
import assert from "node:assert/strict";
import { readdirSync, readFileSync, statSync } from "node:fs";
import { join, relative, sep } from "node:path";
import test from "node:test";
import { fileURLToPath } from "node:url";

import { ADMINROT, APPENS_BAS, adress } from "../crm/adress.ts";
import { NAVDATA, SEKTIONSALIAS, SEKTIONSDATA } from "../crm/vyregister.ts";
import { INGEN_INSYN, STANDARDINSYN } from "./omfangsrubriker.ts";
import {
  DETALJSIDOR,
  SESSIONSMINNE_MS,
  arServeratgard,
  granskarProxybeslut,
  granskarSessionsminne,
  sessionsprovUr,
  granskarTillstand,
  granskarenFarOppna,
  granskarensArbetsytaUr,
  granskarensRapportorUr,
  granskarensSidaFinnsInte
} from "./granskarvy.ts";

const ROT = fileURLToPath(new URL("../../", import.meta.url));
const las = (vag: string) => readFileSync(join(ROT, vag), "utf8");

const SESSION = "snajp_gsess_" + "b".repeat(43);
const BILJETT = "snajp_gbilj_" + "A".repeat(43);
const ID = "44444444-4444-4444-8444-444444444444";

const arAdminpost = (p: (typeof NAVDATA)[number]) =>
  p.roll === "plattformsadmin" || p.kategori === "plattform" || /^admin(?=$|\/)/.test(p.nyckel);
const arAdminsektion = (s: (typeof SEKTIONSDATA)[number]) => Boolean(s.adminOnly) || s.grupp === "plattformen";

// -- 1. Vägarna ----------------------------------------------------------------------

test("ingen adminvy och inget under Plattform i navigationens register går att öppna", () => {
  const admin = NAVDATA.filter(arAdminpost);
  assert.ok(admin.length >= 6, `registret har adminvyerna (${admin.length})`);
  for (const post of admin) {
    for (const vag of [adress(APPENS_BAS, post.nyckel), `${APPENS_BAS}/${post.nyckel}`, `${adress(APPENS_BAS, post.nyckel)}/${ID}`]) {
      assert.equal(granskarenFarOppna(vag), false, `${post.nyckel}: ${vag}`);
    }
  }
  const sektioner = SEKTIONSDATA.filter(arAdminsektion);
  assert.ok(sektioner.length >= 2, "registret har plattformens sektioner");
  for (const s of sektioner) {
    assert.equal(granskarenFarOppna(`${APPENS_BAS}/installningar/${s.nyckel}`), false, s.nyckel);
  }
  assert.equal(granskarenFarOppna(`${APPENS_BAS}/installningar/plattformen`), false);
});

test("ingen av adminytans sidor på disken går att öppna", () => {
  const katalog = join(ROT, "app", "(app)", "admin");
  const vagar: string[] = [ADMINROT];
  const ga = (dir: string) => {
    for (const namn of readdirSync(dir)) {
      const vag = join(dir, namn);
      if (!statSync(vag).isDirectory()) continue;
      const delar = relative(katalog, vag).split(sep).map((d) => (d.startsWith("[") ? ID : d));
      vagar.push(`${ADMINROT}/${delar.join("/")}`);
      ga(vag);
    }
  };
  ga(katalog);
  assert.ok(vagar.length >= 5, `adminytans sidor hittas (${vagar.length})`);
  for (const vag of vagar) assert.equal(granskarenFarOppna(vag), false, vag);
  // Också med adminytans väg under /dashboard, och de andra skyddade ytorna.
  for (const vag of ["/dashboard/admin", "/dashboard/admin/kunder", "/settings", "/settings/team", "/onboarding",
    "/gamla/dashboard", "/crm/bolag", "/login", "/", "/api/admin/tenants", "/api/snajp-support/kb"]) {
    assert.equal(granskarenFarOppna(vag), false, vag);
  }
});

test("kundens vyer och sektioner går att öppna, och ett id bara under en vy med detaljsida", () => {
  const kund = NAVDATA.filter((p) => !arAdminpost(p) && p.byggd);
  assert.ok(kund.length >= 20, `registret har kundens vyer (${kund.length})`);
  for (const post of kund) {
    const vag = adress(APPENS_BAS, post.nyckel);
    assert.equal(granskarenFarOppna(vag), true, vag);
    assert.equal(granskarenFarOppna(`${vag}/${ID}`), DETALJSIDOR.includes(post.nyckel), `${vag}/<id>`);
  }
  for (const vy of DETALJSIDOR) assert.equal(granskarenFarOppna(`${APPENS_BAS}/${vy}/${ID}`), true, vy);
  for (const s of SEKTIONSDATA.filter((x) => !arAdminsektion(x) && x.byggd)) {
    assert.equal(granskarenFarOppna(`${APPENS_BAS}/installningar/${s.nyckel}`), true, s.nyckel);
  }
  for (const alias of Object.keys(SEKTIONSALIAS)) {
    assert.equal(granskarenFarOppna(`${APPENS_BAS}/installningar/${alias}`), true, alias);
  }
  for (const vag of ["/dashboard", "/dashboard/", "/dashboard/oversikt", "/dashboard/installningar"]) {
    assert.equal(granskarenFarOppna(vag), true, vag);
  }
});

test("varje sida under /dashboard på disken står i registret, och Kvitton är plattformsadminens", () => {
  const katalog = join(ROT, "app", "(app)", "dashboard");
  for (const namn of readdirSync(katalog)) {
    if (!statSync(join(katalog, namn)).isDirectory() || namn.startsWith("[")) continue;
    const vag = `${APPENS_BAS}/${namn}`;
    const vantat = namn !== "kvitton";
    assert.equal(granskarenFarOppna(vag), vantat, `${vag}: registrera vyn i lib/crm/vyregister.ts`);
  }
});

test("en väg i fel form nekas, också när den ser ut att leda till en kundvy", () => {
  for (const vag of [
    "/dashboard/../admin",
    "/dashboard/%2e%2e/admin",
    "/dashboard/bolag/../../admin",
    "/dashboard//bolag",
    "/dashboard/bolag/a.b",
    "/dashboard/bolag?x=1",
    "/dashboardx",
    "/dashboard/okand-vy",
    "/dashboard/installningar/okand",
    "/dashboard/installningar/plattformen/tvasteg",
    "/dashboard/kvitton/underlag",
    "",
    "dashboard/bolag",
    // Exakt, aldrig som prefix (K2): en vy med ett led till som inte är en detaljsida.
    "/dashboard/installningar/foretaget/plattformen/tvasteg",
    "/dashboard/installningar/team/x",
    "/dashboard/installningar/mejl/x",
    "/dashboard/installningar/inkorgar/x",
    "/dashboard/installningar/__proto__",
    "/dashboard/installningar/constructor",
    "/dashboard/bolag/admin/kunder",
    `/dashboard/bolag/${ID}/x`,
    `/dashboard/leads/korningar/${ID}/utkast`,
    "/dashboard/oversikt/x",
    "/dashboard/leads/alla/x",
    "/dashboard/leads/x",
    "/dashboard/personer/x",
    "/dashboard/support/arenden/x"
  ]) {
    assert.equal(granskarenFarOppna(vag), false, vag);
  }
  assert.equal(granskarenFarOppna(undefined as unknown as string), false);
});

test("detaljsidorna är de vyer som har en sida med id på disken, och varje vy granskaren öppnar finns där", () => {
  const katalog = join(ROT, "app", "(app)", "dashboard");
  const pa_disken: string[] = [];
  const sidor: string[] = [];
  const ga = (dir: string) => {
    for (const namn of readdirSync(dir)) {
      const vag = join(dir, namn);
      if (!statSync(vag).isDirectory()) continue;
      const rel = relative(katalog, vag).split(sep).join("/");
      if (rel.startsWith("kvitton") || rel.startsWith("[...") || rel.startsWith("installningar")) continue;
      if (namn === "[id]") pa_disken.push(relative(katalog, dir).split(sep).join("/"));
      else if (statSync(join(vag, "page.tsx"), { throwIfNoEntry: false })) sidor.push(rel);
      ga(vag);
    }
  };
  ga(katalog);
  assert.deepEqual([...DETALJSIDOR].sort(), pa_disken.sort());
  // Varje sida på disken öppnas med sin exakta väg, och varje vy i registret granskaren
  // öppnar har en sida (eller är inställningarna, som har en egen sida för alla sektioner).
  for (const rel of sidor) assert.equal(granskarenFarOppna(`${APPENS_BAS}/${rel}`), true, rel);
  for (const post of NAVDATA.filter((p) => !arAdminpost(p) && p.byggd)) {
    assert.ok(sidor.includes(post.nyckel), `${post.nyckel} har en sida på disken`);
  }
});

// -- 2. Proxyns beslut -------------------------------------------------------------------

const GRUND = { metod: "GET", pathname: "/dashboard/bolag", inloggad: false, pa: true, kaka: SESSION, broms: false };

test("med brytaren av gör proxyn som förut, för varje väg, metod och kaka", () => {
  for (const pathname of ["/dashboard", "/dashboard/bolag", "/admin", "/admin/kunder", "/settings"]) {
    for (const metod of ["GET", "POST", "DELETE"]) {
      for (const kaka of [SESSION, BILJETT, undefined, "skrap"]) {
        assert.equal(granskarProxybeslut({ ...GRUND, pa: false, pathname, metod, kaka }), null, `${metod} ${pathname}`);
      }
    }
  }
});

test("en inloggad användare får aldrig granskarens läge, och utan en kaka i rätt form finns inget läge", () => {
  for (const metod of ["GET", "POST"]) {
    assert.equal(granskarProxybeslut({ ...GRUND, metod, inloggad: true }), null);
  }
  for (const kaka of [undefined, null, "", BILJETT, `${SESSION}x`, "snajp_live_abc"]) {
    assert.equal(granskarProxybeslut({ ...GRUND, kaka }), null, String(kaka));
  }
});

test("en läsning av en kundvy släpps igenom, en sida granskaren inte får öppna svarar 404, nödbromsen gör som förut", () => {
  assert.equal(granskarProxybeslut(GRUND), "slapp");
  assert.equal(granskarProxybeslut({ ...GRUND, metod: "HEAD" }), "slapp");
  // Ingen inloggningssida i granskarens bilder: adminytan, Plattform och allt annat utanför
  // kundens vyer svarar 404, som adminproxyn för den som inte är admin.
  for (const pathname of ["/admin", "/admin/kunder", "/dashboard/installningar/plattformen/tvasteg", "/dashboard/kvitton",
    "/settings", "/onboarding", "/dashboard/okand-vy"]) {
    for (const metod of ["GET", "HEAD"]) {
      const nej = granskarProxybeslut({ ...GRUND, metod, pathname });
      assert.ok(nej && nej !== "slapp", `${metod} ${pathname}`);
      assert.equal(nej.status, 404, `${metod} ${pathname}`);
      assert.equal(nej.kropp.detail.code, "finns_inte");
      assert.ok(nej.kropp.detail.message && nej.kropp.detail.meddelande, "på båda språken");
    }
  }
  assert.deepEqual(granskarensSidaFinnsInte(), granskarProxybeslut({ ...GRUND, pathname: "/admin" }));
  assert.equal(granskarProxybeslut({ ...GRUND, broms: true }), null, "dagens app bakom nödbromsen ritas aldrig");
  assert.equal(granskarProxybeslut({ ...GRUND, broms: true, pathname: "/admin" }), null);
});

test("varje skrivning nekas, serveråtgärder med: 403 granskare_las, eller 404 på en adminväg", () => {
  for (const metod of ["POST", "PUT", "PATCH", "DELETE", "post", "OPTIONS"]) {
    const nej = granskarProxybeslut({ ...GRUND, metod });
    assert.ok(nej && nej !== "slapp", metod);
    assert.equal(nej.status, 403, metod);
    assert.equal(nej.kropp.detail.code, "granskare_las");
    assert.ok(nej.kropp.detail.message && nej.kropp.detail.meddelande, "på båda språken");
  }
  const admin = granskarProxybeslut({ ...GRUND, metod: "POST", pathname: "/admin/kunder" });
  assert.ok(admin && admin !== "slapp");
  assert.equal(admin.status, 404);
  // Också med nödbromsen: en skrivning med granskarens kaka når aldrig en sida.
  const broms = granskarProxybeslut({ ...GRUND, metod: "POST", broms: true });
  assert.ok(broms && broms !== "slapp" && broms.status === 403);
});

// -- 2b. Kakan prövas mot backenden ---------------------------------------------------------

const SVAR = (giltigTill: string) => ({
  biljett_id: "11111111-1111-4111-8111-111111111111",
  arende_id: "22222222-2222-4222-8222-222222222222",
  kund_workspace_id: "33333333-3333-4333-8333-333333333333",
  kund_tenant_slug: "exempel-ab",
  giltig_till: giltigTill
});

test("backendens besked om kakan: bara ett giltigt svar gäller, och bara ett nej från backenden är säkert", () => {
  const nu = Date.parse("2026-12-14T12:00:00.000Z");
  assert.deepEqual(sessionsprovUr(200, SVAR("2026-12-14T12:05:00.000Z"), nu), { galler: true, giltigTill: nu + 300_000 });
  for (const kropp of [null, {}, SVAR("2026-12-14T11:59:00.000Z"), { ...SVAR("2026-12-14T12:05:00.000Z"), arende_id: "x" }]) {
    assert.deepEqual(sessionsprovUr(200, kropp, nu), { galler: false, saker: true }, JSON.stringify(kropp));
  }
  for (const status of [401, 403, 404]) assert.deepEqual(sessionsprovUr(status, null, nu), { galler: false, saker: true });
  for (const status of [0, 500, 502, 503]) assert.deepEqual(sessionsprovUr(status, SVAR("2026-12-14T12:05:00.000Z"), nu), { galler: false, saker: false });
});

/** En prövning som räknar sina anrop, med en klocka provet styr. */
function prov(svar: () => Promise<{ galler: true; giltigTill: number } | { galler: false; saker: boolean }>) {
  const klocka = { nu: 1_000_000 };
  const anrop: string[] = [];
  const galler = granskarSessionsminne(
    async (nyckel) => {
      anrop.push(nyckel);
      return svar();
    },
    { nu: () => klocka.nu }
  );
  return { klocka, anrop, galler };
}

test("en kaka i fel form prövas aldrig mot backenden och gäller aldrig", async () => {
  const p = prov(async () => ({ galler: true, giltigTill: Number.MAX_SAFE_INTEGER }));
  for (const kaka of [undefined, null, "", BILJETT, `${SESSION}x`, "snajp_live_abc"]) {
    assert.equal(await p.galler(kaka), false, String(kaka));
  }
  assert.deepEqual(p.anrop, []);
});

test("en sidladdning ger ett anrop: samtidiga frågor delar det, och beskedet minns kort", async () => {
  let slapp: () => void = () => {};
  const vantan = new Promise<void>((r) => (slapp = r));
  const p = prov(async () => {
    await vantan;
    return { galler: true, giltigTill: 1_000_000 + 600_000 };
  });
  const samtidiga = Array.from({ length: 8 }, () => p.galler(SESSION));
  // Backenden svarar först när alla åtta frågorna hunnit fram.
  await new Promise((r) => setTimeout(r, 50));
  slapp();
  assert.deepEqual(await Promise.all(samtidiga), Array(8).fill(true));
  assert.equal(p.anrop.length, 1);
  p.klocka.nu += SESSIONSMINNE_MS - 1;
  assert.equal(await p.galler(SESSION), true);
  assert.equal(p.anrop.length, 1, "inom minnets tid: inget nytt anrop");
  p.klocka.nu += 2;
  assert.equal(await p.galler(SESSION), true);
  assert.equal(p.anrop.length, 2, "efter minnets tid: backenden frågas igen");
});

test("en kaka backenden inte känner gäller inte, och minns som ett nej", async () => {
  const p = prov(async () => ({ galler: false, saker: true }));
  assert.equal(await p.galler(SESSION), false);
  assert.equal(await p.galler(SESSION), false);
  assert.equal(p.anrop.length, 1, "en förfalskad kaka ger inte ett anrop per begäran");
});

test("ett nätfel eller ett fel i prövningen är ett nej som inte minns", async () => {
  const p = prov(async () => ({ galler: false, saker: false }));
  assert.equal(await p.galler(SESSION), false);
  assert.equal(await p.galler(SESSION), false);
  assert.equal(p.anrop.length, 2);
  const kastar = prov(async () => {
    throw new Error("nätfel");
  });
  assert.equal(await kastar.galler(SESSION), false);
});

test("beskedet minns aldrig efter sessionens slut, och en session som redan gått ut gäller inte", async () => {
  const p = prov(async () => ({ galler: true, giltigTill: 1_000_000 + 3000 }));
  assert.equal(await p.galler(SESSION), true);
  p.klocka.nu += 3001;
  assert.equal(await p.galler(SESSION), false, "minnet håller inte efter slutet, och en passerad tid gäller inte");
  assert.equal(p.anrop.length, 2, "backenden frågades igen efter slutet");
});

test("en serveråtgärd känns igen på sitt huvud och på en formulärkropp", () => {
  assert.equal(arServeratgard(new Headers({ "Next-Action": "abc123" })), true);
  assert.equal(arServeratgard(new Headers({ "content-type": "multipart/form-data; boundary=x" })), true);
  assert.equal(arServeratgard(new Headers({ "content-type": "application/x-www-form-urlencoded" })), true);
  assert.equal(arServeratgard(new Headers({ accept: "text/html", rsc: "1" })), false);
  assert.equal(arServeratgard(new Headers()), false);
});

// -- 3. Arbetsytan ------------------------------------------------------------------------

const LAGE = {
  biljettId: "11111111-1111-4111-8111-111111111111",
  arendeId: "22222222-2222-4222-8222-222222222222",
  workspaceId: "33333333-3333-4333-8333-333333333333",
  slug: "exempel-ab",
  giltigTill: "2026-12-14T12:09:00.000Z"
};

test("arbetsytan ur backendens svar: kända produkter utan de vilande, kända tillägg, namnet", () => {
  assert.deepEqual(
    granskarensArbetsytaUr({ arbetsyta: { namn: "Exempel AB", produkter: ["leads", "bookkeeping", "okand"], tillagg: ["crm", "nej"] } }),
    { namn: "Exempel AB", produkter: ["leads"], tillagg: ["crm"] }
  );
  assert.deepEqual(granskarensArbetsytaUr({ arbetsyta: { namn: null, produkter: [], tillagg: [] } }), {
    namn: null,
    produkter: [],
    tillagg: []
  });
  for (const fel of [null, {}, { arbetsyta: null }, { arbetsyta: { namn: 1, produkter: [], tillagg: [] } },
    { arbetsyta: { namn: "x", produkter: "leads", tillagg: [] } }, { arbetsyta: { namn: "x", produkter: [] } }]) {
    assert.equal(granskarensArbetsytaUr(fel), null, JSON.stringify(fel));
  }
});

test("rapportörens roll och insyn ur backendens svar, strikt: okänt är ingen session", () => {
  assert.deepEqual(granskarensRapportorUr({ rapportor: { roll: "agare", insyn: null } }), { roll: "agare", insyn: null });
  // Ägaren och adminen ser allt: en insyn i svaret räknas inte för dem.
  assert.deepEqual(granskarensRapportorUr({ rapportor: { roll: "admin", insyn: { produkter: [] } } }), { roll: "admin", insyn: null });
  assert.deepEqual(
    granskarensRapportorUr({ rapportor: { roll: "saljare", insyn: { produkter: [ID], tilldelade: true, kor_iris: true } } }),
    { roll: "saljare", insyn: { produkter: [ID], tilldelade: true, korIris: true } }
  );
  assert.deepEqual(
    granskarensRapportorUr({ rapportor: { roll: "lasare", insyn: { produkter: null, tilldelade: false, kor_iris: false } } }),
    { roll: "lasare", insyn: STANDARDINSYN }
  );
  // Säljaren och läsaren utan läsbar insyn: ingenting, aldrig allt.
  for (const insyn of [null, undefined, {}, { produkter: "alla" }, { produkter: [1] }]) {
    assert.deepEqual(granskarensRapportorUr({ rapportor: { roll: "saljare", insyn } }), { roll: "saljare", insyn: INGEN_INSYN }, JSON.stringify(insyn));
  }
  for (const fel of [null, {}, { rapportor: null }, { rapportor: { roll: "plattformsadmin" } }, { rapportor: { roll: "owner" } },
    { rapportor: { insyn: null } }]) {
    assert.equal(granskarensRapportorUr(fel), null, JSON.stringify(fel));
  }
});

const ARBETSYTA = { namn: "Exempel AB", produkter: ["leads", "support"], tillagg: ["crm"] } as const;
const yta = () => ({ namn: ARBETSYTA.namn, produkter: [...ARBETSYTA.produkter], tillagg: [...ARBETSYTA.tillagg] });

test("granskarens tillstånd är rapportörens: samma roll, samma insyn, ingen remsa om läsbehörighet för en ägare", () => {
  const t = granskarTillstand(LAGE, yta(), { roll: "agare", insyn: null }, "both");
  assert.deepEqual(t.products, ["leads", "support"]);
  assert.deepEqual(t.addons, ["crm"]);
  assert.equal(t.workspaceName, "Exempel AB");
  assert.equal(t.roll, "agare");
  assert.equal(t.arLasare, false, "ingen remsa om läsbehörighet och samma knappar som hos ägaren");
  assert.equal(t.arAgare, true);
  assert.equal(t.insyn, null, "ägaren ser allt, som i dashboard.ts");
  assert.equal(t.signedIn, false, "ingen inloggning: hjälpen och notiserna ritas inte (app/granskare/vyn.py)");
  assert.equal(t.isPlatformAdmin, false);
  assert.equal(t.impersonation, null);
  assert.equal(t.userEmail, null);
  assert.equal(t.isDemo, false);
  assert.equal(t.vy, "admin", "samma värde som för varje användare som inte är plattformsadmin");
  assert.deepEqual(t.granskare, { arendeId: LAGE.arendeId, giltigTill: LAGE.giltigTill });
  assert.equal(t.initialScope, "both");

  const saljare = granskarTillstand(LAGE, yta(), { roll: "saljare", insyn: { produkter: [ID], tilldelade: true, korIris: false } }, "leads");
  assert.equal(saljare.roll, "saljare");
  assert.equal(saljare.arLasare, false);
  assert.equal(saljare.arAgare, false);
  assert.deepEqual(saljare.insyn, { produkter: [ID], tilldelade: true, korIris: false });
  assert.equal(saljare.initialScope, "leads");

  // Rapportören är läsare: då har granskaren läsarens remsa, som rapportören.
  const lasare = granskarTillstand(LAGE, yta(), { roll: "lasare", insyn: STANDARDINSYN }, "both");
  assert.equal(lasare.arLasare, true);
  assert.deepEqual(lasare.insyn, STANDARDINSYN);

  // Utan namn står kundens slug, aldrig ett annat bolags namn.
  assert.equal(granskarTillstand(LAGE, { namn: null, produkter: [], tillagg: [] }, { roll: "agare", insyn: null }, "both").workspaceName, "exempel-ab");
});

test("en rapportör med rollen ägare ger granskaren ingen skrivning och ingen adminvy", () => {
  // Proxyns beslut tar ingen roll: varje skrivning nekas lika för varje rapportör.
  const t = granskarTillstand(LAGE, yta(), { roll: "agare", insyn: null }, "both");
  assert.ok(t.granskare, "tillståndet bär granskarens läge, som serveråtgärderna och proxyn läser bort");
  assert.equal(t.isPlatformAdmin, false, "också när rapportören är plattformsadmin");
  for (const metod of ["POST", "PUT", "PATCH", "DELETE", "OPTIONS"]) {
    for (const pathname of ["/dashboard/bolag", "/dashboard/installningar/team", "/dashboard/leads/alla"]) {
      const nej = granskarProxybeslut({ ...GRUND, metod, pathname });
      assert.ok(nej && nej !== "slapp" && nej.status === 403, `${metod} ${pathname}`);
    }
  }
  const k = kod("lib/snajp/granskarvy.ts");
  const beslut = k.slice(k.indexOf("export function granskarProxybeslut"), k.indexOf("export function arServeratgard"));
  assert.doesNotMatch(beslut, /roll|insyn|arLasare|arAgare/, "proxyns beslut hänger inte på rollen");
  // Webbens API-proxy nekar granskarens skrivning före läsrollens spärr, oavsett roll.
  const auth = kod("app/api/snajp-support/_auth.ts");
  assert.match(auth, /if \(tenant\.granskare\) \{\s*const nej = granskarNekar\(metod, backendPath\);/);
  assert.doesNotMatch(auth.slice(auth.indexOf("if (tenant.granskare) {"), auth.indexOf("granskarNekar(metod, backendPath)")), /roll/);
});

// -- 4. Grinden över källan ----------------------------------------------------------------

/** Källan utan kommentarer, så att en förklaring aldrig räknas som kod. */
function kod(vag: string): string {
  return las(vag)
    .replace(/\/\*[\s\S]*?\*\//g, "")
    .replace(/(^|[^:"'])\/\/[^\n]*/g, "$1");
}

test("proxyn frågar granskarens beslut bara utan inloggning på en skyddad väg, före inloggningens omdirigering", () => {
  const k = kod("proxy.ts");
  const gren = k.indexOf("if (isProtectedRoute(pathname) && !token) {");
  const beslut = k.indexOf("granskarProxybeslut(", gren);
  const login = k.indexOf('loginUrl.pathname = "/login";', gren);
  assert.ok(gren > 0 && beslut > gren && login > beslut, "beslutet står först i grenen utan inloggning");
  assert.equal(k.split("granskarProxybeslut(").length - 1, 1, "frågas på ett enda ställe");
  assert.match(k.slice(beslut, login), /pa: granskarePa\(\)/, "brytaren avgör");
  assert.match(k.slice(gren, beslut), /const kaka = request\.cookies\.get\(GRANSKARE_COOKIE\)\?\.value;/);
  assert.match(k.slice(beslut, login), /\bkaka,/);
  assert.match(k.slice(beslut, login), /broms\b/);
  // En läsning släpps bara när backenden känner kakan; annars inloggningens omdirigering, som utan kaka.
  assert.match(
    k.slice(beslut, login),
    /if \(granskaren === "slapp"\) \{\s*if \(await granskarSessionenGaller\(kaka\)\) return vidare\(\);\s*\} else if \(granskaren\) return NextResponse\.json\(granskaren\.kropp, \{ status: granskaren\.status \}\);/
  );
  assert.equal(k.split("return vidare()").length - 1, 4, "ingen annan väg släpper granskaren");
  assert.equal(k.split("granskarSessionenGaller(").length - 1, 1);
  assert.match(k, /import \{ granskarSessionenGaller \} from "@\/lib\/snajp\/granskarproxy";/);
  // Prövningen: backendens sessionsväg, nyckeln i ett huvud och aldrig i adressen, och ett fel är ett nej.
  const p = kod("lib/snajp/granskarproxy.ts");
  assert.match(p, /export const granskarSessionenGaller = granskarSessionsminne\(provaMotBackenden\);/);
  assert.match(p, /fetch\(`\$\{backendBas\(\)\}\/api\/granskare\/session`, \{/);
  assert.match(p, /headers: \{ "X-API-Key": nyckel \}/);
  assert.match(p, /return sessionsprovUr\(svar\.status,/);
  assert.match(p, /catch \{\s*return \{ galler: false, saker: false \};/);
  assert.doesNotMatch(p, /console\.|\?nyckel|nyckel=/, "nyckeln loggas aldrig och står aldrig i adressen");
  // Grenen utan AUTH_SECRET släpper aldrig granskaren: allt där går till inloggningen som förut.
  const utanHemlighet = k.slice(k.indexOf("if (!process.env.AUTH_SECRET) {"), k.indexOf("const token = await getToken("));
  assert.doesNotMatch(utanHemlighet, /granskar/i);
});

test("proxyns matcher heter config och är oförändrad", () => {
  const k = kod("proxy.ts");
  assert.match(k, /export const config = \{/);
  assert.doesNotMatch(k, /proxyConfig/);
  const matcher = [...k.slice(k.indexOf("export const config")).matchAll(/^\s+"([^"]+)",?\r?$/gm)].map((m) => m[1]);
  assert.deepEqual(matcher, [
    "/dashboard/:path*", "/settings/:path*", "/onboarding/:path*", "/crm/:path*", "/gamla/:path*",
    "/admin/:path*", "/login", "/auth/reset", "/embed/:path*"
  ]);
});

test("layouten hoppar bara över onboardinggrinden för granskarens tillstånd, och bygger det ur sessionen", () => {
  const layout = kod("app/(app)/layout.tsx");
  assert.match(layout, /if \(state\.vy !== "demo" && !state\.granskare\) \{\s*await requireOnboarded\(\);/);
  const d = kod("lib/data/dashboard.ts");
  const utan = d.indexOf("if (!context) {", d.indexOf("async function tillstandUtanIdentitet"));
  const slut = d.indexOf("}", d.indexOf("return ANONYMOUS;", utan));
  assert.ok(utan > 0, "granskargrenen ligger i if (!context)");
  const gren = d.slice(utan, slut);
  assert.match(gren, /await granskarensArbetsyta\(\)/);
  assert.match(gren, /granskarTillstand\(granskare\.lage, granskare\.arbetsyta, granskare\.rapportor,/, "med rapportörens omfång ur backenden");
  assert.equal(d.split("granskarensArbetsyta(").length - 1, 1, "ingen inloggad gren frågar granskaren");
  // Ingen annan än byggaren sätter granskarens fält.
  assert.doesNotMatch(d, /granskare: \{/);
});

test("arbetsytan prövas mot backenden varje gång, aldrig bara ur kakan, och aldrig för en inloggad eller en serveråtgärd", () => {
  const k = kod("lib/vy.ts");
  const start = k.indexOf("export async function granskarensArbetsyta");
  const slut = k.indexOf("\n}", start);
  assert.ok(start > 0);
  const f = k.slice(start, slut);
  assert.match(f, /if \(!granskarePa\(\)\) return null;/);
  assert.match(f, /await hamtaGranskarsessionen\(nyckel\)/, "frågar backenden");
  assert.doesNotMatch(f, /medGranskarcache/, "inget minne mellan sidorna");
  const lage = k.slice(k.indexOf("export async function granskarLage"), k.indexOf("export async function granskarNyckel"));
  for (const [namn, kropp] of [["granskarensArbetsyta", f], ["granskarLage", lage]] as const) {
    assert.match(kropp, /await inteGranskaren\(\)/, `${namn} prövar inloggningen och serveråtgärden`);
  }
  const vakt = k.slice(k.indexOf("async function inteGranskaren"), k.indexOf("async function slaUppGranskarsession"));
  assert.match(vakt, /arServeratgard\(await headers\(\)\)/);
  assert.match(vakt, /session\?\.user\?\.id/);
  // Ett fel från auth() är ingen utloggning: det ger aldrig granskarens läge (K2).
  assert.doesNotMatch(vakt, /\.catch\(\(\) => null\)/);
  assert.match(vakt, /try \{[\s\S]*await auth\(\);[\s\S]*\} catch \{\s*return true;\s*\}/);
});

test("rapportörens omfång kommer ur backendens svar, aldrig ur kakan eller en rubrik", () => {
  const k = kod("lib/vy.ts");
  const f = k.slice(k.indexOf("export async function granskarensArbetsyta"), k.indexOf("export async function granskarNyckel"));
  assert.match(f, /granskarensRapportorUr\(svar\)/);
  const upp = k.slice(k.indexOf("async function slaUppGranskarsession"), k.indexOf("async function hamtaGranskarsessionen"));
  assert.match(upp, /granskarensRapportorUr\(svar\)/);
  assert.doesNotMatch(upp + f, /cookies\(\)\.get\(GRANSKARE_COOKIE\)\?\.value[^;]*rapport/);
  // Proxyns tenant för granskaren bär samma omfång, och nyckeln är aldrig kundens.
  const t = kod("lib/snajp/tenant.ts");
  const gren = t.slice(t.indexOf("const granskare = await granskarLage();"), t.indexOf('throw new SnajpTenantError(401, "Du måste vara inloggad."'));
  assert.match(gren, /omfang: granskare\.omfang/);
  assert.match(gren, /roll: LAGRAT_FOR\[granskare\.omfang\.roll\]/);
});

test("ingen serveråtgärd läser granskarens kaka eller läge själv", () => {
  const ut: string[] = [];
  const ga = (dir: string) => {
    for (const namn of readdirSync(dir)) {
      if (namn === "node_modules" || namn.startsWith(".")) continue;
      const vag = join(dir, namn);
      if (statSync(vag).isDirectory()) ga(vag);
      else if (/\.tsx?$/.test(namn) && !/\.test\.tsx?$/.test(namn)) {
        const kalla = readFileSync(vag, "utf8");
        if (/^\s*["']use server["']/m.test(kalla) && /GRANSKARE_COOKIE|granskarLage|granskarNyckel|granskarensArbetsyta/.test(kalla)) {
          ut.push(relative(ROT, vag));
        }
      }
    }
  };
  for (const dir of ["lib", "app", "components"]) ga(join(ROT, dir));
  assert.deepEqual(ut, []);
});

test("varje webbväg som själv skickar vidare med sessionens nyckel nekar granskaren, oavsett roll", () => {
  // Rollen är rapportörens (resten av K2) och kan vara ägarens: läsrollens spärr räcker inte.
  // En väg som inte går genom `proxyAsTenant` prövar granskaren själv, eller bara inloggade.
  const ut: string[] = [];
  const ga = (dir: string) => {
    for (const namn of readdirSync(dir)) {
      const vag = join(dir, namn);
      if (statSync(vag).isDirectory()) ga(vag);
      else if (/\.tsx?$/.test(namn) && !/\.test\.tsx?$/.test(namn)) {
        const kalla = readFileSync(vag, "utf8");
        if (!/tenant\.apiKey/.test(kalla)) continue;
        if (/granskarNekar\(|tenant\.granskare\b|!signedIn\b/.test(kalla)) continue;
        ut.push(relative(ROT, vag).split(sep).join("/"));
      }
    }
  };
  ga(join(ROT, "app", "api"));
  assert.deepEqual(ut, []);
});
