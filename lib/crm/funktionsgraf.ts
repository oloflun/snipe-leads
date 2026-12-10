/**
 * Funktionsgrafen: Snajp CRM:s funktioner på användarens språk, utan kod (planen
 * docs/crm/plan-2026-12-04/PLAN-STORA-DELAR.md, del J2 steg 7 och 8, och
 * underlag-4-hjalpagenten-och-kodgrafen.md § 3.2 nivå 1).
 *
 * Grafen byggs ur en VITLISTA av källor, och bara ur dem:
 *
 *  - vyerna och kategorierna (lib/crm/vyregister.ts: NAVDATA, KATEGORIDATA),
 *  - inställningarnas sektioner (lib/crm/vyregister.ts: SEKTIONSDATA, INSTALLNINGSGRUPPER),
 *  - felkoderna i klartext (lib/crm/felkoder.ts), med testlägets koder,
 *  - omdirigeringarna från de gamla adresserna (lib/crm/omdirigering.ts),
 *  - tilläggen (lib/addons.ts: namnet och vad kunden får),
 *  - paketens namn och innehåll (lib/pricing.ts), aldrig beloppen.
 *
 * Varje nod har namnet kunden ser, var den finns, vad den kräver, vem som ser den och
 * vilka koder den kan ge. Inga filnamn, inga ändpunkter, inga belopp. Hjälpens artiklar
 * byggs mot grafen (snajp-support/app/tenants/hjalp_funktionsgraf.py), som läser den
 * incheckade filen snajp-support/app/tenants/funktionsgraf.json.
 *
 * Filen skrivs av `node scripts/funktionsgraf.mjs`, och lib/crm/funktionsgraf.test.ts
 * bygger grafen i minnet och fäller när den incheckade filen avviker.
 *
 * Ren modul: bara ren data importeras, så att skriptet och nodens testkörare läser den.
 */
import type { Localized } from "@/lib/i18n";
import { addonCatalog } from "../addons.ts";
import { PAKET, PRODUKTER_FOR_PAKET } from "../pricing.ts";
import { FALTKODER, INTE_TESTKUND_TEXT, KORNINGSFEL, ORSAKER, PROXYKODER, TESTLAGEKODER, testlagetext } from "./felkoder.ts";
import { OMDIRIGERINGAR } from "./omdirigering.ts";
import { INSTALLNINGSGRUPPER, KATEGORIDATA, NAVDATA, SEKTIONSDATA, type Navdata, type Sektionsdata } from "./vyregister.ts";

export type Nodslag = "kategori" | "vy" | "installning" | "tillagg" | "paket" | "kod";

/** Vem som ser noden: alla med det den kräver, bara plattformsadmin, eller bara ett testkonto. */
export type Vem = "alla" | "plattformsadmin" | "testkonto";

export type Krav = {
  produkt?: string;
  /** Någon av produkterna räcker (Mejl: Leads eller Support). */
  produkter?: string[];
  tillagg?: string;
  /** Produkten ELLER tillägget räcker. */
  produktEllerTillagg?: { produkt: string; tillagg: string };
};

export type Nod = {
  id: string;
  slag: Nodslag;
  namn: Localized;
  /** Var den står för kunden, som en väg i menyn: "Leads › Utkast". */
  meny?: Localized;
  /** Sidans adress i appen. Ingen ändpunkt, bara sidan kunden ser. */
  adress?: string;
  kraver?: Krav;
  vem: Vem;
  /** Falskt för en vy som inte står i menyn men nås med adressen och i Sök eller hoppa till. */
  iMenyn?: boolean;
  /** Byggd och nåbar. En nod som inte är byggd står med för att registret har den, men får ingen artikel. */
  byggd?: boolean;
  /** Koderna vyn kan visa (nodernas id utan prefixet `kod:`). */
  koder?: string[];
  /** De gamla adresserna som leder hit. */
  gamlaAdresser?: string[];
  /** Kort text: sektionens beskrivning, tilläggets nytta, paketets beskrivning eller kodens klartext. */
  text?: Localized;
  /** Paketets innehåll, utan belopp. */
  ingar?: Localized[];
  /** Agenterna paketet ger. */
  produkter?: string[];
  /** Kodens grupp (synk, testlage eller atkomst), eller sektionens grupp i inställningarna (foretaget, iris ...). */
  grupp?: string;
  /** Tillägg som inte är lanserat för kunderna. */
  dold?: boolean;
};

export type Funktionsgraf = { version: 1; noder: Nod[] };

const APPENS_BAS = "/dashboard";
const ADMINROT = "/admin";

const sv = (l: Localized) => l.sv;
const sti = (delar: Localized[]): Localized => ({ sv: delar.map(sv).join(" › "), en: delar.map((d) => d.en).join(" › ") });

const PLATTFORM = KATEGORIDATA.find((k) => k.nyckel === "plattform")!.namn;
const INSTALLNINGAR: Localized = { sv: "Inställningar", en: "Settings" };

/** Vyns adress: adminens nycklar under /admin, resten under /dashboard (lib/crm/adress.ts). */
function vyadress(nyckel: string): string {
  if (nyckel === "admin") return ADMINROT;
  if (nyckel.startsWith("admin/")) return `${ADMINROT}/${nyckel.slice("admin/".length)}`;
  return `${APPENS_BAS}/${nyckel}`;
}

function krav(d: { produkt?: string; produkter?: readonly string[]; tillagg?: string; produktEllerTillagg?: { produkt: string; tillagg: string } }): Krav | undefined {
  const k: Krav = {};
  if (d.produkt) k.produkt = d.produkt;
  if (d.produkter?.length) k.produkter = [...d.produkter];
  if (d.tillagg) k.tillagg = d.tillagg;
  if (d.produktEllerTillagg) k.produktEllerTillagg = { ...d.produktEllerTillagg };
  return Object.keys(k).length ? k : undefined;
}

/**
 * Testlägets koder per vy: där kunden startar något som skickar, kopplar eller kör i testläge
 * (docs/crm/TESTLAGE.md § 1.2 till 1.4). Synkens koder visas i Synk.
 */
const KODER_PER_VY: Record<string, string[]> = {
  "leads/korningar": ["testlage_dagstak", "testlage_max"],
  "leads/listor": ["testlage_max"],
  "leads/utkast": ["testlage"],
  "leads/konversationer": ["testlage"],
  "leads/uppfoljningar": ["testlage"],
  "leads/kampanjer": ["testlage"],
  "support/testchatt": ["testlage_dagstak", "testlage_meddelanden"],
  "support/arenden": ["testlage"],
  synk: [...Object.keys(KORNINGSFEL), ...Object.keys(ORSAKER), ...Object.keys(FALTKODER)],
  "admin/kunder": ["inte_testkund"]
};
const KODER_PER_SEKTION: Record<string, string[]> = {
  // Inkorgarna står på sidan Mejl sedan P2: i testläget kopplas ingen brevlåda.
  mejl: ["testlage"],
  kanaler: ["testlage"],
  integrationer: ["testlage"]
};

/** De gamla adresserna som leder till en vy, utan exempelposter och sökparametrar. */
function gamlaAdresser(adress: string): string[] {
  const ut = OMDIRIGERINGAR.filter(
    (r) => r.till === adress && !r.fran.includes("?") && !/\/[a-z]-\d/.test(r.fran) && !r.crmTillagg && !r.admin
  ).map((r) => r.fran);
  return [...new Set(ut)].sort();
}

function vynod(d: Navdata): Nod {
  const kategori = KATEGORIDATA.find((k) => k.nyckel === d.kategori);
  const etikett = d.kortnamn ?? d.namn;
  // En vy som står som flik under en annan post (`under`, 2026-12-06) nås genom den: Leads › Konversationer › Samtal.
  const huvud = d.under ? NAVDATA.find((p) => p.nyckel === d.under) : undefined;
  const meny = kategori && huvud ? sti([kategori.namn, huvud.kortnamn ?? huvud.namn, d.fliknamn ?? etikett]) : kategori ? sti([kategori.namn, etikett]) : d.roll === "plattformsadmin" ? sti([PLATTFORM, d.namn]) : d.namn;
  const adress = vyadress(d.nyckel);
  const nod: Nod = {
    id: `vy:${d.nyckel}`,
    slag: "vy",
    namn: d.namn,
    meny,
    adress,
    vem: d.roll === "plattformsadmin" ? "plattformsadmin" : "alla",
    iMenyn: d.iMenyn !== false,
    byggd: d.byggd
  };
  const k = krav(d);
  if (k) nod.kraver = k;
  if (KODER_PER_VY[d.nyckel]) nod.koder = KODER_PER_VY[d.nyckel];
  const gamla = gamlaAdresser(adress);
  if (gamla.length) nod.gamlaAdresser = gamla;
  return nod;
}

function kategorinod(k: (typeof KATEGORIDATA)[number]): Nod {
  const poster = NAVDATA.filter((p) => p.kategori === k.nyckel && p.byggd);
  return {
    id: `kategori:${k.nyckel}`,
    slag: "kategori",
    namn: k.namn,
    meny: k.namn,
    // En kategori vars alla poster bara syns för plattformsadmin (Plattform, och Kvitton som vilar) är adminens.
    vem: poster.length > 0 && poster.every((p) => p.roll === "plattformsadmin") ? "plattformsadmin" : "alla"
  };
}

function sektionsnod(s: Sektionsdata): Nod {
  const grupp = INSTALLNINGSGRUPPER.find((g) => g.nyckel === s.grupp)!;
  // Företagets sektioner står direkt under Inställningar i hjälpens sidnamn (Företaget, Vad ni säljer ...).
  // En underflik står efter föräldern: Inställningar › Mejl › Signatur.
  const foralder = s.forelder ? SEKTIONSDATA.find((f) => f.nyckel === s.forelder) : undefined;
  const namn = foralder ? [foralder.namn, s.namn] : [s.namn];
  const meny = s.grupp === "foretaget" ? sti([INSTALLNINGAR, ...namn]) : sti([INSTALLNINGAR, grupp.namn, ...namn]);
  const nod: Nod = {
    id: `installning:${s.nyckel}`,
    slag: "installning",
    namn: s.namn,
    meny,
    adress: `${APPENS_BAS}/installningar/${s.nyckel}`,
    vem: s.adminOnly ? "plattformsadmin" : s.barTestkund ? "testkonto" : "alla",
    byggd: s.byggd,
    grupp: s.grupp
  };
  const k = krav(s);
  if (k) nod.kraver = k;
  if (s.beskrivning) nod.text = s.beskrivning;
  if (KODER_PER_SEKTION[s.nyckel]) nod.koder = KODER_PER_SEKTION[s.nyckel];
  return nod;
}

function kodnoder(): Nod[] {
  const noder: Nod[] = [];
  for (const kod of TESTLAGEKODER) {
    const text = kod === "inte_testkund" ? INTE_TESTKUND_TEXT : testlagetext({ kod })!;
    noder.push({ id: `kod:${kod}`, slag: "kod", namn: { sv: kod, en: kod }, grupp: "testlage", text, vem: kod === "inte_testkund" ? "plattformsadmin" : "alla" });
  }
  for (const [kod, text] of Object.entries(PROXYKODER)) {
    noder.push({ id: `kod:${kod}`, slag: "kod", namn: { sv: kod, en: kod }, grupp: "atkomst", text, vem: "alla" });
  }
  for (const tabell of [KORNINGSFEL, ORSAKER, FALTKODER]) {
    for (const [kod, text] of Object.entries(tabell)) {
      noder.push({ id: `kod:${kod}`, slag: "kod", namn: { sv: kod, en: kod }, grupp: "synk", text, vem: "alla" });
    }
  }
  return noder;
}

/** Grafen, alltid i samma ordning: kategorier, vyer, sektioner, tillägg, paket och koder. */
export function byggFunktionsgraf(): Funktionsgraf {
  const noder: Nod[] = [
    ...KATEGORIDATA.map(kategorinod),
    ...NAVDATA.map(vynod),
    ...SEKTIONSDATA.map(sektionsnod),
    ...addonCatalog.map((a) => {
      const nod: Nod = { id: `tillagg:${a.key}`, slag: "tillagg", namn: a.name, text: a.what, vem: "alla" };
      if (a.dold) nod.dold = true;
      return nod;
    }),
    // Paketets namn, beskrivning och innehåll. Priset (prisPerManad) läses aldrig.
    ...PAKET.map(
      (p): Nod => ({
        id: `paket:${p.id}`,
        slag: "paket",
        namn: { sv: p.namn, en: p.namn },
        text: p.beskrivning,
        ingar: p.ingar,
        produkter: [...PRODUKTER_FOR_PAKET[p.id]],
        vem: "alla"
      })
    ),
    ...kodnoder()
  ];
  const sedda = new Set<string>();
  for (const nod of noder) {
    if (sedda.has(nod.id)) throw new Error(`Två noder med id ${nod.id} i funktionsgrafen.`);
    sedda.add(nod.id);
  }
  return { version: 1, noder };
}

/** Filens innehåll, byte för byte: två blanksteg, LF och en avslutande radbrytning. */
export function funktionsgrafText(graf: Funktionsgraf = byggFunktionsgraf()): string {
  return `${JSON.stringify(graf, null, 2)}\n`;
}

/** Den incheckade filen, relativt repots rot. */
export const FUNKTIONSGRAF_FIL = "snajp-support/app/tenants/funktionsgraf.json";
