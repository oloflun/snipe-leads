/**
 * Bolagets händelser på ett lead (planen P9, migration 204).
 *
 * Det som hänt hos bolaget, var och en med källa: platsannonser på arbetsgivarens org.nr
 * (Platsbanken), pressmeddelanden ur bolagets eget pressrum, en nyhetssökning (av som
 * standard) och (bakom en avslagen brytare) inlägg på bolagets egen LinkedIn-sida. Backenden
 * sparar bara poster med adress (snajp-support/app/leads/sources/handelser.py); här blir bara
 * http(s) en länk.
 *
 * Hämtningens utfall (`handelser_utfall`, granskningen S5): kunden ser när händelserna
 * hämtades och om något hittades; källornas skäl (avstängd, nyckel, kredit, fel) bara
 * plattformsadmin, med samma regel som P7/P8 (lib/crm/drift.ts).
 */
import type { Localized } from "@/lib/i18n";
import { arDriftskal, driftval } from "../drift.ts";

export type Kallutfall = { kalla?: string | null; utfall?: string | null; antal?: number | null; cache?: boolean | null };

export type Handelsefalt = {
  handelser?: { typ?: string | null; rubrik?: string | null; datum?: string | null; adress?: string | null; kalla?: string | null }[] | null;
  handelser_utfall?: { hamtad_at?: string | null; kallor?: Kallutfall[] | null } | null;
};

export type Handelse = {
  /** Typen som backenden sparat den (platsannons, pressmeddelande, nyhet, linkedin). */
  slag: string;
  typ: Localized;
  /** Typen kort, för etikettkolumnen (granskningen S7: inget avstavat ord på 390). */
  kort: Localized;
  rubrik: string;
  datum: string | null;
  adress: string;
  kalla: Localized;
  /** Den registrerbara domänen (eTLD+1), så att det alltid syns vart länken går (S6). */
  doman: string;
  /** Hela värdnamnet, för title. */
  vard: string;
};

export const HANDELSETYP: Record<string, Localized> = {
  platsannons: { sv: "Platsannons", en: "Job ad" },
  pressmeddelande: { sv: "Pressmeddelande", en: "Press release" },
  nyhet: { sv: "Nyhet", en: "News" },
  linkedin: { sv: "LinkedIn-inlägg", en: "LinkedIn post" },
};

/** Typen i etikettkolumnen: ett kort ord som ryms på 132 px. */
export const HANDELSETYP_KORT: Record<string, Localized> = {
  platsannons: { sv: "Annons", en: "Job ad" },
  pressmeddelande: { sv: "Press", en: "Press" },
  nyhet: { sv: "Nyhet", en: "News" },
  linkedin: { sv: "LinkedIn", en: "LinkedIn" },
};

export const HANDELSEKALLA: Record<string, Localized> = {
  jobtech: { sv: "Platsbanken", en: "Platsbanken" },
  mynewsdesk: { sv: "Mynewsdesk", en: "Mynewsdesk" },
  pressflode: { sv: "Pressflöde", en: "Press feed" },
  nyhetssokning: { sv: "Nyhetssökning", en: "News search" },
  apify: { sv: "LinkedIn via Apify", en: "LinkedIn via Apify" },
};

/** Samma tak som backenden (handelser.MAX_PER_BOLAG). */
export const MAX_HANDELSER = 5;
/** Samma gräns som backenden (handelser.MAX_ALDER): äldre är ingen händelse att visa. */
export const MAX_ALDER_DAGAR = 180;

const som = (v: string): Localized => ({ sv: v, en: v });

/** Andranivåer under en landskod där den registrerbara domänen har tre led (co.uk, com.au …). */
const ANDRANIVA = new Set(["co", "com", "org", "net", "ac", "gov", "edu", "or", "ne", "go"]);

/** Den registrerbara domänen (eTLD+1) ur ett värdnamn, utan offentlig suffixlista. */
export function registrerbarDoman(vard: string): string {
  const led = vard.toLowerCase().replace(/^www\./, "").split(".").filter(Boolean);
  if (led.length <= 2) return led.join(".");
  const tre = led[led.length - 1].length === 2 && ANDRANIVA.has(led[led.length - 2]);
  return led.slice(tre ? -3 : -2).join(".");
}

function sakerAdress(v: unknown): { adress: string; vard: string } | null {
  if (typeof v !== "string") return null;
  try {
    const url = new URL(v.trim());
    if (url.protocol !== "https:" && url.protocol !== "http:") return null;
    return { adress: url.toString(), vard: url.hostname.replace(/^www\./, "") };
  } catch {
    return null;
  }
}

function forGammal(datum: string | null, idag: Date): boolean {
  if (!datum) return false;
  const t = Date.parse(`${datum.slice(0, 10)}T00:00:00Z`);
  return Number.isFinite(t) && idag.getTime() - t > MAX_ALDER_DAGAR * 864e5;
}

/**
 * Händelserna som panelen visar, nyast först som backenden sparat dem. Högst fem, inga
 * dubbletter av samma adress, ingen äldre än 180 dagar. Tom lista = inga att visa.
 */
export function handelser(post: Handelsefalt, idag: Date = new Date()): Handelse[] {
  if (!Array.isArray(post.handelser)) return [];
  const ut: Handelse[] = [];
  const sett = new Set<string>();
  for (const h of post.handelser) {
    if (!h || typeof h !== "object") continue;
    const rubrik = typeof h.rubrik === "string" ? h.rubrik.trim() : "";
    const lank = sakerAdress(h.adress);
    if (!rubrik || !lank || sett.has(lank.adress)) continue;
    const datum = typeof h.datum === "string" && h.datum ? h.datum : null;
    if (forGammal(datum, idag)) continue;
    sett.add(lank.adress);
    const typ = typeof h.typ === "string" ? h.typ : "";
    const kalla = typeof h.kalla === "string" ? h.kalla : "";
    ut.push({
      slag: typ,
      typ: HANDELSETYP[typ] ?? som(typ),
      kort: HANDELSETYP_KORT[typ] ?? HANDELSETYP[typ] ?? som(typ),
      rubrik,
      datum,
      adress: lank.adress,
      kalla: HANDELSEKALLA[kalla] ?? som(kalla),
      doman: registrerbarDoman(lank.vard),
      vard: lank.vard,
    });
    if (ut.length >= MAX_HANDELSER) break;
  }
  return ut;
}

/** Utfallet per källa som plattformsadmin läser. */
export const UTFALLSTEXT: Record<string, Localized> = {
  traff: { sv: "träff", en: "found" },
  inga: { sv: "inget hittat", en: "nothing found" },
  hoppad: { sv: "behövdes inte", en: "not needed" },
  ingen_sida: { sv: "ingen LinkedIn-sida på sajten", en: "no LinkedIn page on the website" },
  tak: { sv: "taket nått", en: "limit reached" },
  avstangt: { sv: "avstängd", en: "switched off" },
  nyckel_saknas: { sv: "nyckeln saknas", en: "the key is missing" },
  kredit_slut: { sv: "krediten är slut", en: "out of credit" },
  fel: { sv: "tjänsten svarade inte", en: "the service did not respond" },
  raknare_fel: { sv: "räknaren gick inte att läsa", en: "the counter could not be read" },
};

const NEUTRAL: Localized = { sv: "kunde inte läsas", en: "could not be read" };

/** Ett utfall som betyder att källan skulle ha frågats men inte kunde (inte ett val som "avstängd"). */
const ofullstandigt = (kod: string): boolean => kod === "tak" || (arDriftskal(kod) && kod !== "avstangt");

export type Hamtning = {
  /** Aldrig hämtat (null utfall), eller hämtat med tidpunkt. */
  hamtad: boolean;
  /** Tidpunkten (ISO), när den finns. */
  datum: string | null;
  /** Någon källa kunde inte läsas den här gången; kunden får bara den meningen. */
  ofullstandig: boolean;
  /** Källorna med utfall, bara för plattformsadmin (tom lista för kunden). */
  kallor: { namn: Localized; text: Localized; antal: number | null; cache: boolean }[];
};

/** Hämtningens läge för panelen: kunden neutralt, plattformsadmin källa för källa (drift.ts). */
export function hamtningen(post: Handelsefalt, admin: boolean): Hamtning {
  const u = post.handelser_utfall;
  if (!u || typeof u !== "object") return { hamtad: false, datum: null, ofullstandig: false, kallor: [] };
  const kallor = Array.isArray(u.kallor) ? u.kallor.filter((k): k is Kallutfall => Boolean(k) && typeof k === "object") : [];
  return {
    hamtad: true,
    datum: typeof u.hamtad_at === "string" && u.hamtad_at ? u.hamtad_at : null,
    ofullstandig: kallor.some((k) => ofullstandigt(String(k.utfall ?? ""))),
    kallor: admin
      ? kallor.map((k) => {
          const kod = String(k.utfall ?? "");
          return {
            namn: HANDELSEKALLA[String(k.kalla ?? "")] ?? som(String(k.kalla ?? "")),
            text: driftval(kod, true, UTFALLSTEXT[kod], NEUTRAL, []),
            antal: typeof k.antal === "number" ? k.antal : null,
            cache: k.cache === true,
          };
        })
      : [],
  };
}
