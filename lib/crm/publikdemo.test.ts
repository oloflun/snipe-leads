/**
 * Den publika demon (/demo) är förhandsvisningens sidor utan adminens delar
 * (Antons beställning 2026-11-30, handoffen § 3).
 *
 * Det som hålls här: inget anrop lämnar demon, den som tittar är aldrig admin
 * och aldrig inloggad, webbplatsbedömningen (hemlig, CLAUDE.md) finns inte i
 * demons data, och den gamla demons adresser landar rätt.
 */
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { dirname, join } from "node:path";
import { test } from "node:test";
import { fileURLToPath } from "node:url";
import {
  DEMO_BAS,
  KANDA_VYER,
  PUBLIK_DEMOLAGE,
  adminanropIDemon,
  arPahittadYta,
  arPublikDemo,
  gammalDemoadress,
  kandVy,
  stoppasIForhandsvisning
} from "./forhandsvisning.ts";

const ROT = join(dirname(fileURLToPath(import.meta.url)), "..", "..");
const las = (vag: string) => readFileSync(join(ROT, vag), "utf8");
const ORIGIN = "https://snajp.test";
const sida = (pathname: string) => ({ pathname, origin: ORIGIN });
const url = (vag: string) => new URL(vag, ORIGIN);
const allaSektioner = () => true;

test("demon är /demo och det som ligger under, inget annat", () => {
  for (const vag of ["/demo", "/demo/oversikt", "/demo/leads/alla", "/demo/installningar/iris"]) assert.equal(arPublikDemo(vag), true, vag);
  for (const vag of ["/", "/demonstration", "/boka-demo", "/demo-film", "/dashboard/oversikt", "/admin", "/forhandsvisning/crm"]) assert.equal(arPublikDemo(vag), false, vag);
  assert.equal(arPahittadYta("/forhandsvisning/crm/oversikt"), true);
  assert.equal(arPahittadYta("/demo/bolag"), true);
  assert.equal(arPahittadYta("/dashboard/bolag"), false);
});

test("inget anrop till appens API och ingen server action lämnar demon", () => {
  const i = sida("/demo/leads/alla");
  for (const vag of ["/api/snajp-support/leads/queue", "/api/snajp-support/crm/v1/me", "/api/admin/kunder", "/api/auth/session", "/api/felrapport"]) {
    assert.equal(stoppasIForhandsvisning(i, url(vag)), true, vag);
  }
  assert.equal(stoppasIForhandsvisning(i, url("/demo/leads/alla"), { headers: { "Next-Action": "abc" } }), true);
  // Sidbyten och besöksräkningen från en spårad demolänk (app/prova/[token]) går som vanligt.
  assert.equal(stoppasIForhandsvisning(i, url("/demo/bolag?_rsc=1")), false);
  assert.equal(stoppasIForhandsvisning(i, url("/prova/abc123def")), false);
  assert.equal(stoppasIForhandsvisning(sida("/demo"), url("/api/snajp-support/leads/queue")), true);
});

test("adminens anrop har inga svar i demon, inte ens påhittade", () => {
  const i = sida("/demo/oversikt");
  for (const vag of ["/api/admin/kunder", "/api/admin", "/api/admin/kunder/exempelbolaget/paket"]) assert.equal(adminanropIDemon(i, url(vag)), true, vag);
  for (const vag of ["/api/administrera", "/api/snajp-support/leads/queue", "/demo/admin"]) assert.equal(adminanropIDemon(i, url(vag)), false, vag);
  // I förhandsvisningen svarar Byt kunds lista som förut: där går adminens vy att visa.
  assert.equal(adminanropIDemon(sida("/forhandsvisning/crm/oversikt"), url("/api/admin/kunder")), false);
  // Spärren står före de påhittade svaren.
  const vyn = las("app/forhandsvisning/crm/Forhandsvisning.tsx");
  const fanga = vyn.slice(vyn.indexOf("function fangaAnrop"), vyn.indexOf("export type Forhandslage"));
  assert.ok(fanga.indexOf("adminanropIDemon(") > 0 && fanga.indexOf("adminanropIDemon(") < fanga.indexOf("svaraSkalet("));
});

test("den som tittar i demon är en kund: aldrig admin, aldrig inloggad, aldrig i kundbesök", () => {
  assert.equal(PUBLIK_DEMOLAGE.isPlatformAdmin, false);
  assert.equal(PUBLIK_DEMOLAGE.signedIn, false);
  assert.equal(PUBLIK_DEMOLAGE.userEmail, null);
  assert.equal(PUBLIK_DEMOLAGE.impersonation, null);
  assert.equal(PUBLIK_DEMOLAGE.arLasare, false);
  assert.deepEqual([...PUBLIK_DEMOLAGE.products], ["leads", "support"]);
});

test("demons vyer är förhandsvisningens, och en okänd adress finns inte", () => {
  for (const vy of KANDA_VYER) assert.equal(kandVy(vy, allaSektioner), true, vy);
  for (const vy of ["leads/korningar/abc", "leads/listor/00000000-0000-4000-c000-000000000001", "installningar", "installningar/iris"]) {
    assert.equal(kandVy(vy, allaSektioner), true, vy);
  }
  // Nycklarna före steg 7 (`iris`, `kundtjanst`) är inga vyer: gammalDemoadress leder dem vidare.
  for (const vy of ["plattform", "admin", "leads/okand", "leads/korningar/a/b", "oversikt/x", "iris", "iris/leads", "kundtjanst"]) assert.equal(kandVy(vy, allaSektioner), false, vy);
  // En sektion registret inte släpper fram (adminens) finns inte heller.
  assert.equal(kandVy("installningar/plattformen/instruktioner", () => false), false);
});

test("sidan frågar registret med demons läge, så adminens sektioner svarar 404", () => {
  const sidan = las("app/demo/[[...slug]]/page.tsx");
  // Läget är den publika demons konstant, alltid med båda produkterna (steg 7 D, lib/demo/produkt.ts).
  assert.match(sidan, /sektionTillaten\(sektion, PUBLIK_DEMOLAGE\)/);
  assert.match(sidan, /const finns = \(v: readonly string\[\]\) => kandVy\(v\.join\("\/"\) \|\| "oversikt", sektionFinns\);/);
  assert.match(sidan, /if \(!finns\(vag\)\) notFound\(\);/);
});

test("den gamla demons adresser leder till samma sak i den nya", () => {
  const vantat: [string[], string | undefined, string][] = [
    // `leads` är Leads-översikten sedan steg 7: bara den gamla demons flikval leds vidare.
    [["leads"], undefined, ""],
    [["leads"], "listor", "/demo/leads/listor"],
    [["leads"], "pipeline", "/demo/leads/alla"],
    // Att göra finns i den nya sedan steg 5.10: samma adress, ingen omdirigering.
    [["att-gora"], undefined, ""],
    // `support` är Support-översikten sedan steg 7: samma adress, ingen omdirigering.
    [["support"], undefined, ""],
    [["inbox"], undefined, "/demo/support"],
    [["installningar"], undefined, ""],
    [["regler"], undefined, "/demo/installningar/kundtjanst"],
    [["kontroll"], undefined, "/demo/installningar/iris"],
    [["companies"], undefined, "/demo/bolag"],
    [["contacts"], undefined, "/demo/personer"],
    [["analytics"], undefined, "/demo/oversikt"],
    [["assistant"], undefined, "/demo/oversikt"],
    [["emails"], undefined, "/demo/leads/utkast"],
    [["crm"], undefined, "/demo/leads/listor"],
    [["kvitton"], undefined, "/demo/oversikt"],
    [["bokforing"], undefined, "/demo/oversikt"],
    [["aktivitet"], undefined, "/demo/oversikt"],
    [["iris", "pipeline"], undefined, "/demo/leads/alla"],
    [["iris", "granskning"], undefined, "/demo/leads/utkast"],
    [["iris", "installningar"], undefined, "/demo/installningar/iris"],
    // Nycklarna före steg 7: samma vy med de nya nycklarna (lib/crm/adress.ts: nyNyckel).
    [["iris"], undefined, "/demo/leads"],
    [["iris", "leads"], undefined, "/demo/leads/alla"],
    [["iris", "korningar", "abc"], undefined, "/demo/leads/korningar/abc"],
    [["kundtjanst"], undefined, "/demo/support"],
    [["kundtjanst", "arenden"], undefined, "/demo/support/arenden"]
  ];
  for (const [slug, vy, mal] of vantat) {
    // `installningar` heter likadant i den nya demon: ingen omdirigering.
    assert.equal(gammalDemoadress(slug, vy), mal || null, slug.join("/"));
    if (mal) assert.equal(kandVy(mal.slice(DEMO_BAS.length + 1), allaSektioner), true, mal);
  }
});

test("den nya demons egna adresser dirigeras inte om", () => {
  assert.equal(gammalDemoadress([]), null);
  for (const vy of [...KANDA_VYER, "leads/korningar/abc", "installningar/iris"]) assert.equal(gammalDemoadress(vy.split("/")), null, vy);
});

test("varje länk till demon i koden leder till en sida som finns", () => {
  // Marknadssidor, skalet och utskicksskript bär gamla och nya demolänkar.
  const filer = [
    "components/AppShell.tsx", "components/marketing/copy.ts", "lib/demo/sektioner.ts", "lib/routes.ts",
    "components/marketing/SiteHeader.tsx", "components/marketing/SiteFooter.tsx", "scripts/qa_vyer.mjs"
  ];
  let antal = 0;
  for (const fil of filer) {
    let text: string;
    try {
      text = las(fil);
    } catch {
      continue;
    }
    for (const m of text.matchAll(/["'`]\/demo(\/[a-z0-9/-]*)?(?:\?vy=([a-z]+))?[^"'`]*["'`]/g)) {
      const slug = (m[1] ?? "").split("/").filter(Boolean);
      antal += 1;
      const finns = slug.length === 0 || gammalDemoadress(slug, m[2]) != null || kandVy(slug.join("/"), allaSektioner);
      assert.ok(finns, `${fil}: ${m[0]} leder ingenstans`);
    }
  }
  assert.ok(antal > 10, `bara ${antal} demolänkar hittades: testet mäter för lite`);
});

test("sidan rör varken session eller databas, och läser inget läge ur adressen", () => {
  const sidan = las("app/demo/[[...slug]]/page.tsx");
  const kod = sidan.slice(sidan.indexOf("const TITEL"));
  for (const forbjudet of ["resolveDashboardState", "getWorkspaceContext", "getServerSession", "auth()", "sql(", "requirePlatformAdmin"]) {
    assert.ok(!kod.includes(forbjudet), forbjudet);
  }
  // Roten är alltid `/demo`: produktens demo under den är borttagen (steg 7 D, lib/demo/produkt.ts).
  assert.match(kod, /bas=\{DEMO_BAS\}/);
  assert.match(kod, /publik: true/);
  assert.match(kod, /notFoundOnTenant\(\)/);
  // Förhandsvisningens lägen i adressen (kundbesök, läsroll, adminens demovy, tillägget) gäller inte här.
  for (const lage of ['ett("besok") === "1"', 'ett("roll")', 'ett("demo")', 'ett("tillagg")', 'ett("produkter")']) assert.ok(!kod.includes(lage), lage);
  // Inte heller produkterna kommer ur adressen: demon har alltid båda (steg 7 D).
  assert.match(kod, /lagen=\{\{ kund: true, besok: false, lasare: false, demo: null, produkter: null, publik: true \}\}/);
});

test("vyn ger demon kundens läge, ingen hjälpruta och banderollen", () => {
  const vyn = las("app/forhandsvisning/crm/Forhandsvisning.tsx");
  // Den publika demons konstant, i en produkts demo med bara produkterna utbytta (demolage).
  assert.match(vyn, /if \(l\.publik\) return l\.produkter \? demolage\(l\.produkter\.filter\(.*\)\) : PUBLIK_DEMOLAGE;/);
  assert.match(vyn, /hjalp=\{!lagen\.publik && /);
  assert.match(vyn, /publikDemo=\{lagen\.publik === true\}/);
  assert.match(vyn, /const iForhandsvisning = arPahittadYta\(window\.location\.pathname\);/);
  // Ingen fast adress kvar i renderingen: roten kommer ur `bas`.
  assert.ok(!vyn.slice(vyn.indexOf("export function CrmForhandsvisning")).includes('"/forhandsvisning/crm'));
});

test("webbplatsbedömningen finns inte i demons kod eller data, vad adressen än säger", () => {
  // Varje fil förhandsvisningen (och därmed demon) importerar STATISKT ur app/forhandsvisning/crm,
  // följd i flera led: ingen bär orden. Bedömningen bor i svar/webbforhand.ts, som bara hämtas dynamiskt.
  const forbjudna = /webbrevision|webbniva|webbpool|BRISTER/;
  const sedda = new Set<string>();
  const kö = ["app/forhandsvisning/crm/Forhandsvisning.tsx"];
  while (kö.length) {
    const fil = kö.pop()!;
    if (sedda.has(fil)) continue;
    sedda.add(fil);
    const text = las(fil);
    assert.ok(!forbjudna.test(text), `${fil} bär webbplatsbedömningen men importeras statiskt av demon`);
    const mapp = fil.slice(0, fil.lastIndexOf("/"));
    for (const m of text.matchAll(/^import [^;]*? from "(\.{1,2}\/[^"]+)";/gm)) {
      const delar = `${mapp}/${m[1]}`.split("/");
      const ut: string[] = [];
      for (const d of delar) {
        if (d === "..") ut.pop();
        else if (d !== ".") ut.push(d);
      }
      kö.push(`${ut.join("/")}.ts`);
    }
  }
  assert.ok(sedda.has("app/forhandsvisning/crm/svar/iris.ts") && sedda.has("app/forhandsvisning/crm/svar/listor.ts") && sedda.size > 20, `bara ${sedda.size} filer lästa`);
  assert.ok(!sedda.has("app/forhandsvisning/crm/svar/webbforhand.ts"));

  // Modulen hämtas bara utanför den publika demon, och prövar det själv i varje svar.
  const vyn = las("app/forhandsvisning/crm/Forhandsvisning.tsx");
  assert.match(vyn, /if \(!arPublikDemo\(window\.location\.pathname\)\) void import\("\.\/svar\/webbforhand"\)/);
  const webb = las("app/forhandsvisning/crm/svar/webbforhand.ts");
  assert.match(webb, /if \(installerad \|\| iDemon\(\)\) return;/);
  assert.match(webb, /const webbSynlig = \(\) => !iDemon\(\) && fraga\("webb"\) === "1";/);
  assert.match(webb, /FORHANDSTILLAGG\.dold = \(\) => iDemon\(\) \|\| /);
  assert.match(webb, /FORHANDSTILLAGG\.listaSyns = \(lista: Lista\) => !iDemon\(\) \|\| lista\.kalla !== "webbpool";/);

  // Listorna läses bara genom `synliga()` där ett svar byggs: listningen, en lista, kombinera och import till en lista.
  const listor = las("app/forhandsvisning/crm/svar/listor.ts");
  const svar = listor.slice(listor.indexOf("export function svaraListor"));
  assert.match(svar, /lists: synliga\(\)\.map/);
  assert.match(svar, /const l = synliga\(\)\.find\(\(x\) => x\.id === m\[1\]\);/);
  assert.match(svar, /filter\(\(id\) => synliga\(\)\.some\(\(l\) => l\.id === id\)\)/);
  assert.ok(!/LISTOR\.(find|map|filter)\(/.test(svar), "ett svar läser listorna förbi synliga()");
  assert.match(svar, /items: FORHANDSTILLAGG\.dold\?\.\(\) \? items\.map\(rensa\) : items/);
});

test("svarsfilernas testlägen i adressen gäller inte i demon", () => {
  for (const fil of ["foretaget.ts", "support.ts"]) {
    const text = las(`app/forhandsvisning/crm/svar/${fil}`);
    assert.match(text, /typeof window === "undefined" \|\| arPublikDemo\(window\.location\.pathname\) \? null : new URLSearchParams/, fil);
  }
  // Ingen svarsfil läser adressens frågesträng förbi de grindade hjälparna.
  for (const fil of ["foretaget.ts", "support.ts", "iris.ts", "listor.ts", "utkast.ts", "korningar.ts", "konversationer.ts", "oversikt.ts", "installningar.ts", "kampanjer.ts", "samtal.ts", "uppfoljningar.ts", "skalet.ts"]) {
    const text = las(`app/forhandsvisning/crm/svar/${fil}`);
    for (const rad of text.split("\n").filter((r) => r.includes("window.location.search"))) {
      assert.match(rad, /arPublikDemo\(window\.location\.pathname\)|publikDemo\(\)/, `${fil}: ${rad.trim().slice(0, 90)}`);
    }
  }
});
