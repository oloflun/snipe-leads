/**
 * Funktionsgrafen (planen 2026-12-04, del J2 steg 6 till 8). Kör: node --test lib/crm/funktionsgraf.test.ts
 *
 * Grafen byggs här i minnet ur registren och jämförs byte för byte med den incheckade
 * filen, som scripts/crm_openapi.py --kontroll gör för det publika API:t. En ny vy, en
 * ny sektion eller en ändrad kod fäller testet tills `node scripts/funktionsgraf.mjs`
 * körts, och då fäller hjälpens test i snajp-support de artiklar som ska läsas om.
 */
import assert from "node:assert/strict";
import { readdirSync, readFileSync } from "node:fs";
import { dirname, join } from "node:path";
import { test } from "node:test";
import { fileURLToPath } from "node:url";
import { FUNKTIONSGRAF_FIL, LAGEN, SKARMORD, byggFunktionsgraf, funktionsgrafText, type Lage } from "./funktionsgraf.ts";
import { PAKET } from "../pricing.ts";
import { NAVDATA, SEKTIONSDATA } from "./vyregister.ts";

const ROT = join(dirname(fileURLToPath(import.meta.url)), "..", "..");

test("den incheckade filen är exakt den graf registren ger", () => {
  const fil = readFileSync(join(ROT, FUNKTIONSGRAF_FIL), "utf8");
  assert.equal(fil, funktionsgrafText(), `${FUNKTIONSGRAF_FIL} stämmer inte med registren. Kör: node scripts/funktionsgraf.mjs`);
});

test("varje vy och varje sektion i registren är en nod, och id:na är unika", () => {
  const id = new Set(byggFunktionsgraf().noder.map((n) => n.id));
  for (const p of NAVDATA) assert.ok(id.has(`vy:${p.nyckel}`), p.nyckel);
  for (const s of SEKTIONSDATA) assert.ok(id.has(`installning:${s.nyckel}`), s.nyckel);
  assert.equal(id.size, byggFunktionsgraf().noder.length);
});

test("grafen bär inga belopp, inga ändpunkter och inga källfiler", () => {
  const text = funktionsgrafText();
  for (const p of PAKET) {
    if (p.prisPerManad !== null) assert.equal(text.includes(String(p.prisPerManad)), false, `${p.id}: priset står i grafen`);
  }
  // Ett belopp är ett tal med valuta; valutakoden ensam ("till exempel SEK" i en felkod) är inget belopp.
  assert.doesNotMatch(text, /\d[\d\s]*(kr|kronor|SEK)\b|prisPerManad/);
  assert.doesNotMatch(text, /\/api\//, "en ändpunkt står i grafen");
  assert.doesNotMatch(text, /\.(tsx?|py|mjs|sql)\b/, "ett filnamn står i grafen");
  assert.doesNotMatch(text, /\b(lib|components|snajp-support)\//, "en källsökväg står i grafen");
});

test("en nod säger var den finns, vad den kräver och vem som ser den", () => {
  const nod = (id: string) => byggFunktionsgraf().noder.find((n) => n.id === id);
  assert.deepEqual(
    { meny: nod("vy:leads/utkast")?.meny, adress: nod("vy:leads/utkast")?.adress, kraver: nod("vy:leads/utkast")?.kraver, vem: nod("vy:leads/utkast")?.vem },
    { meny: { sv: "Leads › Leads › Utkast", en: "Leads › Leads › Drafts" }, adress: "/dashboard/leads/utkast", kraver: { produkt: "leads" }, vem: "alla" }
  );
  assert.deepEqual(nod("vy:kalender")?.kraver, { produktEllerTillagg: { produkt: "leads", tillagg: "crm" } });
  assert.equal(nod("vy:admin/kunder")?.vem, "plattformsadmin");
  assert.equal(nod("vy:admin")?.meny?.sv, "Plattform › Admin-översikt");
  assert.equal(nod("vy:larande")?.iMenyn, false);
  assert.equal(nod("installning:provperiod")?.vem, "testkonto");
  assert.equal(nod("installning:iris")?.meny?.sv, "Inställningar › Iris › Målgrupp och automation");
  assert.equal(nod("kategori:plattform")?.vem, "plattformsadmin");
  assert.ok(nod("vy:leads/korningar")?.koder?.includes("testlage_dagstak"));
  assert.ok(nod("kod:testlage_dagstak")?.text?.sv.includes("körningar per dygn"));
  assert.deepEqual(nod("paket:duo")?.produkter, ["leads", "support"]);
});

// ---- Vägarna, lägena och talen (planen för den autonoma supportagenten, fas 7) -------------------

const las = (vag: string) => readFileSync(join(ROT, vag), "utf8");
const vag = (id: string, lage: Lage) => byggFunktionsgraf().noder.find((n) => n.id === id)?.vagar?.[lage]?.map((o) => o.sv).join(" › ");

test("vägarna: sidofältets regler, som skalet ritar dem", () => {
  // Grafen räknar vägarna med navigeringens regler. navigering.ts importerar React och går inte att
  // köra här, så raderna grafen efterbildar prövas i källan: ändras de faller testet.
  const nav = las("lib/crm/navigering.ts");
  assert.match(nav, /if \(post\.roll === "plattformsadmin" && \(!lage\.isPlatformAdmin \|\| lage\.vy === "demo"\)\) return false;/);
  assert.match(nav, /const iMenyn = \(p: Navpost\) => p\.iMenyn !== false;/);
  assert.match(nav, /const poster = synligaPoster\(lage\)\.filter\(\(p\) => !p\.kategori && iMenyn\(p\)\);/);
  assert.match(nav, /const ARBETSYTAN_KORT: Localized = \{ sv: "Arbetsytan", en: "Workspace" \};/);
  assert.match(nav, /return \[admin, \.\.\.poster\.filter\(\(p\) => p !== admin\)\.map\(\(p\) => \(p\.nyckel === "oversikt" \? \{ \.\.\.p, kortnamn: ARBETSYTAN_KORT \} : p\)\)\];/);
  assert.match(nav, /return KATEGORIER\.map\(\(k\) => \(\{ \.\.\.k, poster: poster\.filter\(\(p\) => p\.kategori === k\.nyckel\) \}\)\)\.filter\(\(k\) => k\.poster\.length > 0\);/);
  const ram = las("components/crm/app/CrmRam.tsx");
  assert.match(ram, /label=\{text\(post\.kortnamn \?\? post\.namn\)\}/, "menypostens ord");
  assert.match(ram, /label=\{text\(kategori\.namn\)\}/, "kategorins ord");
  assert.match(ram, /label=\{text\(\{ sv: "Inställningar", en: "Settings" \}\)\}\n\s*href=\{`\$\{bas\}\/installningar`\}/, "fotens Inställningar");
  assert.match(ram, /mobileNav=\{\{ breakpoint: "md" \}\}/, "telefonens meny bakom en knapp");
  assert.ok(ram.includes(`text({ sv: "${SKARMORD.sok.sv}", en: "${SKARMORD.sok.en}" })`), "sökraden");
  assert.match(las("components/crm/app/Flikrad.tsx"), /text\(p\.fliknamn \?\? p\.kortnamn \?\? p\.namn\)/, "flikens ord");
  // Vägarna själva, i varje läge.
  assert.equal(vag("vy:oversikt", "kund"), "Översikt");
  assert.equal(vag("vy:oversikt", "admin"), "Arbetsytan");
  assert.equal(vag("vy:admin", "admin"), "Översikt");
  assert.equal(vag("vy:admin", "kund"), undefined);
  assert.equal(vag("vy:admin/kunder", "kund"), undefined);
  assert.equal(vag("vy:admin/kunder", "admin"), "Plattform › Kunder");
  assert.equal(vag("vy:admin/kunder", "kundbesok"), "Plattform › Kunder");
  assert.equal(vag("vy:leads/utkast", "kund"), "Leads › Leads › Utkast");
  assert.equal(vag("vy:leads/konversationer", "kund"), "Leads › Konversationer");
  assert.equal(vag("vy:leads/samtal", "mobil"), "Öppna navigering › Leads › Konversationer › Samtal");
  assert.equal(vag("vy:leads", "kund"), "Leads › Översikt");
  assert.equal(vag("vy:larande", "mobil"), "Sök eller hoppa till › Lärande");
  assert.equal(vag("kategori:plattform", "kund"), undefined);
  assert.deepEqual(byggFunktionsgraf().noder.find((n) => n.id === "vy:admin/kunder")?.sammaOrd, ["kategori:kunder"]);
});

test("vägarna: varje post i menyn har sin väg med postens egna ord, och ingen annan har en", () => {
  for (const p of NAVDATA) {
    const kund = byggFunktionsgraf().noder.find((n) => n.id === `vy:${p.nyckel}`)!.vagar?.kund;
    const synsForKund = p.byggd && p.roll !== "plattformsadmin";
    assert.equal(Boolean(kund), synsForKund, p.nyckel);
    if (!kund) continue;
    const sista = kund[kund.length - 1];
    const vantat = p.iMenyn === false && !p.under ? p.namn : p.under ? (p.fliknamn ?? p.kortnamn ?? p.namn) : (p.kortnamn ?? p.namn);
    assert.deepEqual(sista, vantat, p.nyckel);
  }
});

test("vägarna: inställningarnas sektioner följer menyns regel i varje läge", async () => {
  const { sektionSynlig, INSTALLNINGSSEKTIONER } = await import("./installningar.ts");
  const alla = { products: ["leads", "support", "bookkeeping"] as const, addons: ["crm", "leadlists"] as never[] };
  const lagen: Record<Lage, Parameters<typeof sektionSynlig>[1]> = {
    kund: { ...alla, isPlatformAdmin: false, vy: "admin", roll: "agare", testkund: true },
    mobil: { ...alla, isPlatformAdmin: false, vy: "admin", roll: "agare", testkund: true },
    admin: { ...alla, isPlatformAdmin: true, vy: "admin", testkund: false },
    kundbesok: { ...alla, isPlatformAdmin: true, vy: "kund", impersonation: {}, testkund: true }
  };
  for (const s of INSTALLNINGSSEKTIONER) {
    for (const lage of LAGEN) {
      const vantat = s.byggd && !s.kommerSnart && sektionSynlig(s, lagen[lage]);
      assert.equal(Boolean(vag(`installning:${s.nyckel}`, lage)), vantat, `${s.nyckel} i läget ${lage}`);
    }
  }
  const skal = las("components/crm/app/installningar/Installningsskal.tsx");
  assert.match(skal, /label=\{text\(s\.namn\)\}/);
  assert.match(skal, /const namn = foralder \? `\$\{text\(foralder\.namn\)\} › \$\{text\(s\.namn\)\}` : text\(s\.namn\);/);
  assert.match(skal, /<div className="px-4 pt-3 md:hidden">\n\s*<Selector/, "telefonens val överst");
  assert.equal(vag("installning:mejl/signatur", "kund"), "Inställningar › Mejl › Signatur");
  assert.equal(vag("installning:mejl/signatur", "mobil"), "Öppna navigering › Inställningar › Mejl › Signatur");
});

test("skärmorden och lägena står ordagrant i sina källor", () => {
  const kalla = (o: { sv: string; en: string }, fil: string) =>
    assert.ok(las(fil).includes(`sv: "${o.sv}", en: "${o.en}"`) || las(fil).includes(`sv: "${o.sv} ", en: "${o.en} "`), `${o.sv} står inte i ${fil}`);
  kalla(SKARMORD.bytKund, "components/crm/app/Arbetsytemeny.tsx");
  kalla(SKARMORD.admin, "components/crm/app/Arbetsytemeny.tsx");
  kalla(SKARMORD.duTestarSom, "components/crm/app/Banderoll.tsx");
  kalla(SKARMORD.avslutaBesoket, "components/crm/app/Banderoll.tsx");
  kalla(SKARMORD.oppna, "components/crm/app/admin/kunder/OppnaKund.tsx");
  // På kundens rad under Plattform › Kunder är knappen bara ögat, med sitt namn som verktygstips;
  // ordet Öppna står på kundens egen sida (KundVy.tsx).
  assert.ok(las("components/crm/app/admin/kunder/OppnaKund.tsx").includes(`sv: \`${SKARMORD.oppnaArbetsytanFor.sv} \${namn}\`, en: \`${SKARMORD.oppnaArbetsytanFor.en} \${namn}\``), "ögats verktygstips");
  assert.match(las("components/crm/app/admin/kunder/KunderVy.tsx"), /<OppnaKund slug=\{r\.slug\} namn=\{r\.name\} ikon \/>/, "radens knapp är ögat");
  assert.match(las("components/crm/app/admin/kunder/KundVy.tsx"), /<OppnaKund slug=\{rad\.slug\} namn=\{rad\.name\} variant="secondary" ikon=\{smal\} \/>/, "kundens sida har knappen med ord");
  const besok = byggFunktionsgraf().lagen.find((l) => l.id === "kundbesok")!;
  assert.ok(besok.text.sv.includes(`ögat på kundens rad (${SKARMORD.oppnaArbetsytanFor.sv}`) && !besok.text.sv.includes("rad under Plattform › Kunder, med knappen"), "kundbesökets väg in från listan");
  assert.match(las("components/crm/app/Banderoll.tsx"), /icon=\{<Icon icon=\{Eye\}/, "kundbesökets rad med ögat");
  // Menyknappen har inga ord på skärmen; Astryx ger den sitt namn för skärmläsare.
  for (const [fil, ord] of [["sv-SE", SKARMORD.oppnaNavigering.sv], ["en", SKARMORD.oppnaNavigering.en]] as const) {
    const sprak = JSON.parse(las(`node_modules/@astryxdesign/core/locales/${fil}.json`));
    assert.equal(sprak["@astryx.mobileNav.toggle.open"].defaultMessage, ord);
  }
  assert.deepEqual(byggFunktionsgraf().lagen.map((l) => l.id), [...LAGEN]);
  for (const l of byggFunktionsgraf().lagen) assert.ok(l.kannetecken.sv && l.kannetecken.en && l.text.sv && l.text.en, l.id);
});

/** Kort som inte är beskrivna i grafen än, med skälet. En ny fil med kort fäller testet tills den står i någon av listorna. */
const NYCKELTAL_UTAN_TAL: Record<string, string> = {
  "components/crm/app/admin/AdminOversiktVy.tsx": "plattformsadminens tal, inte beskrivna än",
  "components/crm/app/admin/kunder/KunderVy.tsx": "plattformsadminens tal, inte beskrivna än",
  "components/crm/app/admin/logg/HandelserFlik.tsx": "plattformsadminens tal, inte beskrivna än",
  "components/crm/app/admin/logg/KorningarFlik.tsx": "plattformsadminens tal, inte beskrivna än",
  "components/crm/app/admin/logg/KostnadFlik.tsx": "plattformsadminens tal, inte beskrivna än",
  "components/crm/app/admin/paket/AdminPaketVy.tsx": "plattformsadminens tal, inte beskrivna än",
  "components/crm/app/kvitton/KvittoOversiktVy.tsx": "Kvitton vilar och syns bara för plattformsadmin"
};
/** Komponenten som ritar översikten för varje plats med tal. */
const NYCKELTAL_PER_PLATS: Record<string, string> = {
  "vy:oversikt": "components/crm/app/OversiktVy.tsx",
  "vy:leads": "components/crm/app/iris/IrisOversiktVy.tsx",
  "vy:support": "components/crm/app/SupportOversiktVy.tsx"
};

function komponenter(katalog: string): string[] {
  return readdirSync(join(ROT, katalog), { recursive: true, encoding: "utf8" })
    .filter((f) => f.endsWith(".tsx"))
    .map((f) => `${katalog}/${f.replaceAll("\\", "/")}`);
}

/** Varje nyckeltalskort i källan: etiketten och adresserna kortet leder till, som platser i grafen. */
function nyckeltalskort(fil: string): { etikett: string; mal: string[] }[] {
  let kod = las(fil);
  // Adresser i en konstant (`const arenden = `${bas}/support/arenden``) skrivs ut där de används.
  for (const [, namn, varde] of kod.matchAll(/const (\w+) = `(\$\{bas\}\/[^`]*)`;/g)) kod = kod.replaceAll(`\${${namn}}`, varde);
  const kort = kod.split("<Nyckeltalskort").slice(1).map((b) => b.slice(0, b.indexOf("/>")));
  return kort.map((b) => {
    const etikett = /etikett=\{text\(\{ sv: "([^"]+)"/.exec(b)?.[1] ?? /etikett=\{a\("(\w+)"/.exec(b)?.[1] ?? "";
    const href = /\n\s*href=\{([^\n]*)\}\n/.exec(b)?.[1] ?? "";
    const mal = [...href.matchAll(/\$\{bas\}\/([a-z/-]+)/g)].map((m) => `vy:${m[1].replace(/\/$/, "")}`);
    return { etikett, mal };
  });
}

test("talen: varje nyckeltalskort i ytan står i grafen med samma etikett och leder dit raderna står", () => {
  const graf = byggFunktionsgraf();
  const medKort = [...komponenter("components/crm/app")].filter((f) => las(f).includes("<Nyckeltalskort")).sort();
  assert.deepEqual(medKort, [...Object.values(NYCKELTAL_PER_PLATS), ...Object.keys(NYCKELTAL_UTAN_TAL)].sort(), "en vy med nyckeltal saknas i grafen");
  for (const [plats, fil] of Object.entries(NYCKELTAL_PER_PLATS)) {
    const tal = graf.tal.filter((t) => t.slag === "nyckeltal" && t.plats === plats);
    const kort = nyckeltalskort(fil);
    assert.deepEqual(kort.map((k) => k.etikett).sort(), tal.map((t) => t.etikett.sv).sort(), `${plats}: korten och grafens tal går isär`);
    for (const k of kort) {
      const t = tal.find((x) => x.etikett.sv === k.etikett)!;
      const tillatna = [...t.rader.map((r) => r.nod), ...(t.lank ? [t.lank] : [])];
      for (const mal of k.mal) assert.ok(tillatna.includes(mal), `${plats}, ${k.etikett}: kortet leder till ${mal}, grafen säger ${tillatna}`);
      if (!k.mal.length) assert.equal(t.lank, undefined, `${plats}, ${k.etikett}: kortet är ingen länk`);
      assert.ok(las(fil).includes(`sv: "${t.etikett.sv}", en: "${t.etikett.en}"`), `${t.id}: den engelska etiketten`);
    }
  }
});

test("talen: varje räknare i menyn står i grafen, på posten som bär den", () => {
  const graf = byggFunktionsgraf();
  const meny = graf.tal.filter((t) => t.slag === "meny");
  const barare = NAVDATA.filter((p) => p.byggd && p.raknare);
  assert.deepEqual(meny.map((t) => t.id).sort(), barare.map((p) => `tal:meny/${p.raknare}`).sort());
  for (const p of barare) {
    const t = meny.find((x) => x.id === `tal:meny/${p.raknare}`)!;
    assert.equal(t.plats, `vy:${p.nyckel}`);
    assert.deepEqual(t.etikett, p.kortnamn ?? p.namn);
  }
  // Talet på en flik läggs till menypostens (CrmRam.tsx: Menypost), och fliken bär sitt eget (Flikrad.tsx).
  assert.match(las("components/crm/app/CrmRam.tsx"), /const delar = \[post, \.\.\.flikarUnder\(post\.nyckel\)\]\.filter\(\(p\) => p\.raknare\)/);
  assert.match(las("components/crm/app/Flikrad.tsx"), /const t = r === "leadsnotiser" \? notiser\.antal : r === "ringidag" \? notiser\.ringIdag : 0;/);
  // Varje tal och varje rad pekar på en plats med en väg.
  for (const t of graf.tal) {
    for (const id of [t.plats, ...t.rader.map((r) => r.nod)]) assert.ok(graf.noder.find((n) => n.id === id)?.vagar, `${t.id}: ${id}`);
  }
});
