/**
 * En produkt för den inloggade (steg 7 D, docs/crm/bestallningar/steg-7-demo-och-flikar.md § 2 och § 3).
 *
 * En kund (eller testkund: samma `products`, ur arbetsytan) med bara Leads ser Support som EN låst post
 * i menyn och i kommandopaletten, utan underposter, som leder till Supports erbjudande (lib/crm/erbjudande.ts,
 * Antons ord 2026-12-03: "mörklagt och låst"). Inga supportvyer, inget på översikten eller i notiserna,
 * ingen supportvy med adressen (erbjudandet visas i stället) och inga supportsektioner i Inställningar.
 * Tvärtom för bara Support. Att göra står i menyn direkt
 * under Översikt, utan räknare.
 *
 * navigering.ts importerar verktygslådan (React) och går inte att köra under `node --test`; dess
 * poster prövas därför i källan. Inställningarna och köerna är ren logik och körs.
 *
 * Kör: node --test lib/crm/produktgrind.test.ts
 */
import assert from "node:assert/strict";
import { existsSync, readFileSync } from "node:fs";
import { dirname, join } from "node:path";
import { test } from "node:test";
import { fileURLToPath } from "node:url";
import { INSTALLNINGSSEKTIONER, menyGrupper, sektionTillaten, synligaSektioner, type Installningslage } from "./installningar.ts";
import { INKORGSSTATUS, koerFor } from "./attgora.ts";
import { AGENTNYCKEL, lastaAgenter, saknadAgent } from "./erbjudande.ts";

const ROT = join(dirname(fileURLToPath(import.meta.url)), "..", "..");
const las = (vag: string) => readFileSync(join(ROT, vag), "utf8");

const BARA_LEADS: Installningslage = { products: ["leads"], addons: [], isPlatformAdmin: false, vy: "kund" };
const BARA_SUPPORT: Installningslage = { products: ["support"], addons: [], isPlatformAdmin: false, vy: "kund" };

/**
 * Registrets poster som text: från `NAVDATA` till arrayens slut. Uppgifterna står sedan 2026-12-04
 * i lib/crm/vyregister.ts utan ikoner (planen del J2); navigering.ts klär på dem (`NAVPOSTER`).
 */
function navposter(): string {
  const kod = las("lib/crm/vyregister.ts");
  const start = kod.indexOf("export const NAVDATA");
  return kod.slice(start, kod.indexOf("\n];", start));
}

test("menyn och paletten: varje Leads-post kräver Leads och varje Support-post kräver Support", () => {
  const poster = navposter();
  const nycklar = [...poster.matchAll(/nyckel: "((leads|support)(\/[^"]*)?)"/g)];
  assert.ok(nycklar.length >= 12, `bara ${nycklar.length} poster hittades`);
  for (const [i, m] of nycklar.entries()) {
    // Postens text: från dess nyckel till nästa posts nyckel (eller registrets slut).
    const slut = nycklar[i + 1]?.index ?? poster.length;
    const post = poster.slice(m.index, slut).split(/\n\s*(fran\(|\{\n)/)[0];
    assert.match(post, new RegExp(`produkt: "${m[2]}"`), `${m[1]} saknar sin produkt`);
  }
  // Grinden i registret: produkten först, för både sidofältet (synligaKategorier) och paletten (synligaPoster).
  const kod = las("lib/crm/navigering.ts");
  assert.match(kod, /export function narbar\(post: Navpost, lage: Navlage\): boolean \{\n  if \(post\.produkt && !lage\.products\.includes\(post\.produkt\)\) return false;/);
  assert.match(kod, /return NAVPOSTER\.filter\(\(p\) => p\.byggd && narbar\(p, lage\)\);/);
  // Skalet ger sidofältet och paletten samma läge ur arbetsytan.
  const ram = las("components/crm/app/CrmRam.tsx");
  assert.match(ram, /const kategorier = useMemo\(\(\) => synligaKategorier\(lage\), \[lage\]\);/);
  assert.match(ram, /const palettposter = useMemo\(\(\) => synligaPoster\(lage\), \[lage\]\);/);
  // Paletten läser Leads-sökningen och Kör Iris ur samma poster, och sektionerna ur inställningsregistret.
  const palett = las("components/crm/app/Kommandopalett.tsx");
  assert.match(palett, /const harLeads = poster\.some\(\(p\) => p\.nyckel === "leads\/alla"\);/);
  assert.match(palett, /const harKorningar = poster\.some\(\(p\) => p\.nyckel === "leads\/korningar"\);/);
  assert.match(palett, /synligaSektioner\(\{ products, addons, isPlatformAdmin, vy(, roll)? \}\)/);
});

test("notiserna och det som pågår: bara för arbetsytans produkter", () => {
  const ram = las("components/crm/app/CrmRam.tsx");
  assert.match(ram, /<NotisKalla pa=\{notiser && products\.includes\("leads"\)\} support=\{notiser && products\.includes\("support"\)\}/);
  // Samtalen (Support) och körningarna (Leads) bara där registret visar deras vyer.
  assert.match(ram, /samtal=\{notiser && palettposter\.some\(\(p\) => p\.nyckel === "support\/overlamnade"\)\}/);
  assert.match(ram, /korningar=\{palettposter\.some\(\(p\) => p\.nyckel === "leads\/korningar"\)\}/);
  // Klockan och dess räknare är Leads (pa), de överlämnade samtalen Support.
  const notiser = las("components/crm/app/Notiser.tsx");
  assert.match(notiser, /const antal = useNotisantal\(pa\);/);
  assert.match(notiser, /const ringIdag = useRingIdag\(pa && /);
  assert.match(notiser, /const overlamnade = useOverlamnade\(support && /);
  assert.match(notiser, /if \(!pa\) return null;/);
});

test("översikten: varje hämtning, kort och genväg för en produkt grindas på produkten", () => {
  const kod = las("components/crm/app/OversiktVy.tsx");
  assert.match(kod, /const harLeads = products\.includes\("leads"\);/);
  assert.match(kod, /const harSupport = products\.includes\("support"\);/);
  // Varje hämtning mot Leads eller Support står bakom sin produkt.
  for (const rad of kod.split("\n").filter((r) => /useSvar<[^>]*>\(/.test(r) && /Anrop/.test(r))) {
    if (/"\/(leads|analytics)\//.test(rad)) assert.match(rad, /useSvar<.*>\(harLeads \?/, rad.trim());
    if (/"\/support\//.test(rad)) assert.match(rad, /useSvar<.*>\(harSupport \?/, rad.trim());
  }
  // Nyckeltalen och korten för produkten.
  assert.match(kod, /if \(harLeads\) \{\n\s+kort\.push\(/);
  assert.match(kod, /if \(harSupport\) \{\n\s+const s = support\.data;\n\s+kort\.push\(/);
  assert.match(kod, /<KomIgangKort bas=\{bas\} leads=\{harLeads\} support=\{harSupport\}[^>]*\/>/);
  // Utskicksberedskapen (P1) är Leads: den hämtas bara med Leads, och aldrig i demon.
  assert.match(kod, /useBeredskap\(null, harLeads && !demo\)/);
  // Väntar på dig visar bara köerna för produkterna.
  assert.match(kod, /koerFor\(products\)/);
  for (const ko of koerFor(["leads"])) assert.equal(INKORGSSTATUS[ko], undefined, `${ko} är en supportkö`);
  assert.deepEqual(koerFor(["support"]).filter((ko) => !INKORGSSTATUS[ko]), [], "en Leads-kö för en Support-kund");
});

test("adressen: en vy under /dashboard/leads eller /dashboard/support visar erbjudandet på servern när produkten saknas", () => {
  for (const [mapp, produkt] of [["leads", "leads"], ["support", "support"]] as const) {
    const fil = `app/(app)/dashboard/${mapp}/layout.tsx`;
    assert.ok(existsSync(join(ROT, fil)), fil);
    const kod = las(fil);
    assert.match(kod, /const state = await resolveDashboardState\(\);/);
    // Erbjudandet i stället för vyn: `children` (vyn och dess anrop) lämnas bara ut med produkten.
    assert.match(kod, new RegExp(`if \\(!state\\.products\\.includes\\("${produkt}"\\)\\) return <AgentErbjudande agent="${produkt}" />;\\n  return children;\\n\\}`));
    assert.doesNotMatch(kod, /redirect\(/);
  }
  // Skalet: en saknad agents underadress leds till delens rot, och strandningsskyddet gäller allt annat.
  const ram = las("components/crm/app/CrmRam.tsx");
  assert.match(ram, /const saknad = publikDemo \? null : saknadAgent\(under, products\);/);
  assert.match(ram, /const tillErbjudandet = saknad != null && under !== saknad \? adress\(bas, saknad\) : null;/);
  assert.match(ram, /const strandad = saknad == null && aktiv != null && aktiv\.byggd && !narbar\(aktiv, \{ \.\.\.lage, crm: true \}\);/);
  // Förhandsvisningen gör likadant, men aldrig i den publika demon.
  const forhand = las("app/forhandsvisning/crm/Forhandsvisning.tsx");
  assert.match(forhand, /const saknad = lagen\.publik \? null : saknadAgent\(vald, state\.products\);/);
  assert.match(forhand, /const visad = saknad \? "erbjudande" : vald;/);
});

test("en agent arbetsytan saknar: EN låst post med erbjudande, inga underposter", () => {
  // Bara Leads: Support står låst och leder till erbjudandet. Kvitton syns inte alls för en kund,
  // inte heller mörklagd (Anton 2026-12-04: "Kvitton inte syns alls för kunder").
  assert.deepEqual(lastaAgenter({ products: ["leads"], isPlatformAdmin: false }), [{ produkt: "support", slag: "erbjudande" }]);
  assert.deepEqual(lastaAgenter({ products: ["support"], isPlatformAdmin: false }), [{ produkt: "leads", slag: "erbjudande" }]);
  // Båda: ingen låst post alls. Plattformsadmin ser aldrig den vilande som låst.
  assert.deepEqual(lastaAgenter({ products: ["leads", "support"], isPlatformAdmin: false }), []);
  assert.deepEqual(lastaAgenter({ products: ["leads"], isPlatformAdmin: true }), [{ produkt: "support", slag: "erbjudande" }]);
  // Den publika demon har aldrig en låst post.
  assert.deepEqual(lastaAgenter({ products: ["leads"], isPlatformAdmin: false, publikDemo: true }), []);

  // Adressen: varje vy under den saknade agentens del pekar ut agenten, aldrig en annan del.
  for (const nyckel of ["support", "support/arenden", "support/testchatt", "support/overlamnade"]) {
    assert.equal(saknadAgent(nyckel, ["leads"]), "support", nyckel);
    assert.equal(saknadAgent(nyckel, ["leads", "support"]), null, nyckel);
  }
  for (const nyckel of ["leads", "leads/alla", "leads/korningar", "leads/korningar/42", "leads/korning", "leads/lista"]) {
    assert.equal(saknadAgent(nyckel, ["support"]), "leads", nyckel);
    assert.equal(saknadAgent(nyckel, ["leads"]), null, nyckel);
  }
  for (const nyckel of ["oversikt", "larande", "att-gora", "leadsx", "installningar/iris", "kvitton"]) assert.equal(saknadAgent(nyckel, []), null, nyckel);

  // Registret: den låsta posten är kategorins namn på agentens rot, och sidofältet ritar varje låst post för
  // sig (LastMenypost), aldrig kategorins poster. Paletten får bara de med erbjudande.
  const nav = las("lib/crm/navigering.ts");
  assert.match(nav, /export function lastaPoster\(lage: Navlage, publikDemo = false\): Navpost\[\]/);
  assert.match(nav, /return \{ nyckel: AGENTNYCKEL\[produkt\], kategori: kategori\.nyckel, namn: kategori\.namn, ikon: kategori\.ikon, ton: kategori\.ton, byggd: true, last: slag \};/);
  assert.deepEqual(AGENTNYCKEL, { leads: "leads", support: "support", bookkeeping: "kvitton" });
  const ram = las("components/crm/app/CrmRam.tsx");
  assert.match(ram, /<LastMenypost key=\{p\.nyckel\} post=\{p\} bas=\{bas\} vald=\{saknad === p\.nyckel\} hopfalld=\{hopfalld\} \/>/);
  assert.match(ram, /\[\.\.\.palettposter, \.\.\.lasta\.filter\(\(p\) => p\.last === "erbjudande"\)\]/);
  // Den vilande går inte att öppna (ingen länk) och säger Kommer snart synligt, utan lås.
  const vilande = ram.slice(ram.indexOf('if (post.last === "vilande")'), ram.indexOf("// Köpbar: låset"));
  assert.match(vilande, /isDisabled/);
  assert.doesNotMatch(vilande, /href=|Lock/);
  assert.match(vilande, /endContent=\{<span className="crm-navsnart">\{snart\}<\/span>\}/);
  assert.match(vilande, /text\(\{ sv: "Kommer snart", en: "Coming soon" \}\)/);
  // Den köpbara bär låset och förklaringen som tooltip vid hovring och fokus.
  assert.match(ram, /<Tooltip content=\{skal\} placement="end" focusTrigger="always"/);
  // Underposterna kräver fortfarande produkten (se första testet), så kunden ser dem inte.
});

test("erbjudandet: dagens innehåll och åtgärder, inga påhittade tal och aldrig supportbot", () => {
  const kod = las("components/crm/app/AgentErbjudande.tsx");
  assert.doesNotMatch(kod, /supportbot/i);
  assert.doesNotMatch(kod, /—/);
  // Lägg till i ert paket leder till Plan och fakturering (dagens /settings/billing), demon till agentens del.
  assert.match(kod, /href=\{sektionsvag\(bas, "plan"\)\}/);
  assert.match(kod, /href=\{adress\(DEMO_BAS, agent\)\}/);
  // Paketets rader ur prislistan, inget belopp.
  assert.match(kod, /paket\.ingar\.map/);
  assert.doesNotMatch(kod, /prisPerManad|formateraPris/);
});

test("inställningarna: inga sektioner för den andra produkten, i menyn eller på adressen", () => {
  const support = INSTALLNINGSSEKTIONER.filter((s) => s.produkt === "support");
  const leads = INSTALLNINGSSEKTIONER.filter((s) => s.produkt === "leads");
  // Inkorgarna står sedan P2 på sidan Mejl, som syns för den som har Leads ELLER Support.
  assert.ok(support.length >= 3 && leads.length >= 1);
  const mejl = INSTALLNINGSSEKTIONER.find((s) => s.nyckel === "mejl");
  assert.ok(mejl && !mejl.produkt);
  for (const produkter of [BARA_LEADS, BARA_SUPPORT]) {
    assert.equal(sektionTillaten(mejl, produkter), true);
    assert.ok(synligaSektioner(produkter).includes(mejl));
  }
  for (const s of support) {
    assert.equal(sektionTillaten(s, BARA_LEADS), false, s.nyckel);
    assert.ok(!synligaSektioner(BARA_LEADS).includes(s), s.nyckel);
  }
  for (const s of leads) {
    assert.equal(sektionTillaten(s, BARA_SUPPORT), false, s.nyckel);
    assert.ok(!synligaSektioner(BARA_SUPPORT).includes(s), s.nyckel);
  }
  assert.ok(!menyGrupper(BARA_LEADS).some((g) => g.nyckel === "support"));
  assert.ok(!menyGrupper(BARA_SUPPORT).some((g) => g.nyckel === "iris"));
  // Vad ni säljer (båda produkterna) nämner Iris inställningar bara för den som har Leads.
  assert.match(las("components/crm/app/installningar/VadNiSaljerSektion.tsx"), /const fot = products\.includes\("leads"\)\n/);
  // Sidan på servern: samma grind, 404.
  assert.match(las("app/(app)/dashboard/installningar/[[...sektion]]/page.tsx"), /if \(!harSektionensProdukt\(sektion, state\.products\)\) notFound\(\);/);
});

test("Att göra står i menyn direkt under Översikt, utan räknare, och räknaren hämtar inget", () => {
  const poster = navposter();
  // Direkt efter Översikt, med bara kommentarer emellan, och ingen kategori: en fast post.
  assert.match(poster, /fran\("oversikt"\),\n(\s*\/\/[^\n]*\n)*\s*fran\("attgora", undefined, \{ nyckel: "att-gora" \}\),/);
  // Notiserna hämtar Att göras köer bara när posten både står i menyn och bär räknaren.
  assert.match(las("components/crm/app/Notiser.tsx"), /useAttGoraRaknare\(\(pa \|\| support\) && attgoraPost\?\.byggd === true && attgoraPost\.iMenyn !== false && attgoraPost\.raknare === "attgora"\)/);
  // De fasta posterna i sidofältet: utan kategori, i registrets ordning. En kund får dem som de står;
  // plattformsadminens Admin-översikt ställs först (lib/crm/adminmeny.test.ts).
  assert.match(las("lib/crm/navigering.ts"), /const poster = synligaPoster\(lage\)\.filter\(\(p\) => !p\.kategori && iMenyn\(p\)\);/);
  assert.match(las("lib/crm/navigering.ts"), /if \(!admin\) return poster;/);
});
