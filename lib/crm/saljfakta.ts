/**
 * Säljfakta i kunskapsbasen (P7): texterna till backendens koder och den lilla
 * logik gränssnittet behöver för att visa hämtningen ärligt. Inget här avgör
 * något åt backenden; allt är översättning av det backenden redan sagt
 * (docs/plan-buddy/p7.md, "Till gränssnittets byggare").
 *
 * - Ett nej bär `detail = {kod, code, message, meddelande, message_en}`. Texten
 *   väljs på koden (`kodtext`); backendens meningar är reserven för en kod
 *   gränssnittet inte känner.
 * - En hämtning som slutade i `fel` bär `fel_kod`. Fem av koderna är startförsök
 *   som aldrig kom igång (`startadeInte`): de visas som "hämtningen startade
 *   inte" med en knapp som startar den, inte som en hämtning som misslyckades.
 * - Ett förslag som ändrar en artikel jämförs med den på citaten (`jamforBelagg`).
 */
import type { Localized } from "../i18n.tsx";
import { driftval } from "./drift.ts";

// ---------------------------------------------------------------------------
// Slagen
// ---------------------------------------------------------------------------

export type Slag = "erbjudande" | "malgrupp" | "problem" | "bevis" | "pris" | "skillnad";

/** De sex slagen i backendens ordning (`GET /api/kb/salj/luckor`, config.SALJSLAG). */
export const SLAGEN: readonly Slag[] = ["erbjudande", "malgrupp", "problem", "bevis", "pris", "skillnad"];

export const SLAGNAMN: Record<Slag, Localized> = {
  erbjudande: { sv: "Vad ni säljer", en: "What you sell" },
  malgrupp: { sv: "För vem", en: "For whom" },
  problem: { sv: "Problemet det löser", en: "The problem it solves" },
  bevis: { sv: "Bevis", en: "Proof" },
  pris: { sv: "Pris och villkor", en: "Price and terms" },
  skillnad: { sv: "Skillnad mot alternativen", en: "Difference from the alternatives" }
};

/** Slagets namn, eller värdet som det står när backenden sänder ett nytt. */
export function slagnamn(slag: string | null | undefined): Localized | null {
  if (!slag) return null;
  return (SLAGNAMN as Record<string, Localized>)[slag] ?? { sv: slag, en: slag };
}

// ---------------------------------------------------------------------------
// Nej på starten, på flytten och på Lägg till sida
// ---------------------------------------------------------------------------

/** Fälten ett nej bär bredvid koden: aldrig inbakade i backendens mening. */
export type Kodfalt = { vard?: unknown; adress?: unknown; tak?: unknown; produkter?: unknown };

const fyll = (mall: string, varden: Record<string, string>) => mall.replace(/\{(\w+)\}/g, (_, k: string) => varden[k] ?? "");

/**
 * Varje kod `POST /api/kb/skanna` och `POST /api/kb/salj/produkt` kan svara med
 * (p7.md, tabellerna under "Starta en hämtning" och "Flytta fakta"), plus
 * `pagar`, som inte är ett fel utan ett 202 utan nytt jobb.
 */
const KODER: Record<string, { sv: string; en: string }> = {
  // Svaret på både hämtningen och flytten (kb.py): texten nämner därför inte vad som prövades.
  demo: {
    sv: "Det här går inte att göra i demon. Skapa ett konto för att ändra er kunskapsbas.",
    en: "This cannot be done in the demo. Create an account to change your knowledge base."
  },
  webbplats_saknas: { sv: "Ange er webbplats först.", en: "Enter your website first." },
  adress_olaslig: { sv: "Adressen går inte att läsa.", en: "The address cannot be read." },
  inte_egen_webbplats: {
    sv: "Ange er egen webbplats. Register, annonsplattformar och exempeldomäner skannas inte.",
    en: "Enter your own website. Registers, ad platforms and example domains are not scanned."
  },
  annan_webbplats: {
    sv: "Hämtningen gäller er egen webbplats{vardsv}. Har ni bytt webbplats, ändra den i företagsprofilen först.",
    en: "The fetch applies to your own website{varden}. If you have changed website, update it in the company profile first."
  },
  webbplats_hittades_inte: { sv: "Webbplatsen hittades inte.", en: "The website was not found." },
  sida_olaslig: { sv: "Adressen går inte att läsa{adress}.", en: "The address cannot be read{adress}." },
  sida_annan_webbplats: { sv: "Sidan måste ligga på er egen webbplats{vardsv}{adress}.", en: "The page must be on your own website{varden}{adress}." },
  sida_hittades_inte: { sv: "Sidan hittades inte{adress}.", en: "The page was not found{adress}." },
  for_manga_anrop: { sv: "Ni har nått taket för anrop den senaste timmen. Försök igen senare.", en: "You have reached the request limit for the last hour. Try again later." },
  for_manga_hamtningar: { sv: "För många skanningar den senaste timmen{taksv}. Försök igen senare.", en: "Too many scans in the last hour{taken}. Try again later." },
  for_manga_sidor: { sv: "För många sidor den senaste timmen{taksv}. Försök igen senare.", en: "Too many pages in the last hour{taken}. Try again later." },
  pagar: {
    sv: "En hämtning pågår redan. Den står nedanför; tryck igen när den är klar.",
    en: "A fetch is already running. It is shown below; press again when it is done."
  },
  kundbesok: { sv: "Under ett kundbesök ändras inte kundens kunskapsbas.", en: "During a customer visit the customer's knowledge base is not changed." },
  produkten_finns: {
    sv: "Produkten finns bland era produkter. Dess fakta behöver inte flyttas.",
    en: "The product is among your products. Its facts do not need to be moved."
  },
  okand_produkt: { sv: "Välj en av era produkter, eller hela företaget.", en: "Choose one of your products, or the whole company." }
};

/** Koderna gränssnittet känner. Testet fäller en kod ur p7.md som saknas här. */
export const KANDA_KODER: readonly string[] = Object.keys(KODER);

/**
 * Texten till ett nej, vald på koden. Värdena (`vard`, `adress`, `tak`) läggs
 * till där de säger något; en okänd kod ger backendens egna meningar.
 */
export function kodtext(kod: string | null | undefined, falt: Kodfalt = {}, reserv?: Localized | null): Localized {
  const mall = kod ? KODER[kod] : undefined;
  if (!mall) return reserv ?? { sv: "Det gick inte. Försök igen om en stund.", en: "It did not work. Try again in a moment." };
  const vard = typeof falt.vard === "string" && falt.vard ? falt.vard : "";
  const adress = typeof falt.adress === "string" && falt.adress ? `: ${falt.adress}` : "";
  const tak = typeof falt.tak === "number" ? falt.tak : null;
  return {
    sv: fyll(mall.sv, { vardsv: vard ? ` (${vard})` : "", adress, taksv: tak != null ? ` (högst ${tak})` : "" }),
    en: fyll(mall.en, { varden: vard ? ` (${vard})` : "", adress, taken: tak != null ? ` (at most ${tak})` : "" })
  };
}

// ---------------------------------------------------------------------------
// En hämtning som slutade i fel
// ---------------------------------------------------------------------------

const FELKODER: Record<string, Localized> = {
  utkast_fel: { sv: "Sidorna lästes, men utkasten gick inte att skriva. Försök igen om en stund.", en: "The pages were read, but the drafts could not be written. Try again in a moment." },
  avbruten: { sv: "Hämtningen avbröts. Starta den igen.", en: "The fetch was interrupted. Start it again." },
  tiden_ute: { sv: "Hämtningen tog för lång tid och avbröts. Försök igen om en stund.", en: "The fetch took too long and was stopped. Try again in a moment." },
  omstart: { sv: "Hämtningen avbröts när tjänsten startades om. Starta den igen.", en: "The fetch was interrupted when the service restarted. Start it again." },
  start_fel: { sv: "Hämtningen av er webbplats kunde inte startas. Försök igen.", en: "The fetch of your website could not be started. Try again." }
};

/** Startförsök som aldrig kom igång (p7.md, `fel_kod` och "Onboardingens sparade startförsök"). */
const STARTADE_INTE = new Set(["start_fel", "webbplats_saknas", "adress_olaslig", "inte_egen_webbplats", "annan_webbplats", "webbplats_hittades_inte"]);

export const startadeInte = (felKod: string | null | undefined) => felKod != null && STARTADE_INTE.has(felKod);

/**
 * Nej som gällde själva adressen (granskningen S4): samma adress får samma nej
 * igen, så knappen kräver en annan adress i stället för att skicka den på nytt.
 */
const NEJ_PA_ADRESSEN = new Set(["annan_webbplats", "inte_egen_webbplats", "adress_olaslig", "webbplats_hittades_inte"]);

export const kraverNyAdress = (felKod: string | null | undefined) => felKod != null && NEJ_PA_ADRESSEN.has(felKod);

/**
 * Felets text: koden först, sedan reserven (den gamla uppslagningen av
 * meningen, som rader från före migration 192 behöver).
 */
export function feltextForKod(felKod: string | null | undefined, reserv: Localized | null): Localized | null {
  if (felKod && FELKODER[felKod]) return FELKODER[felKod];
  if (felKod && KODER[felKod]) return kodtext(felKod);
  return reserv;
}

// ---------------------------------------------------------------------------
// Förloppet och utfallet
// ---------------------------------------------------------------------------

export type Forlopp = { steg: "hamtar" | "javascript" | "tar_ut" | (string & {}); sidtak?: number | null; sidor?: number | null };

/** Förloppets mening, och värdet och taket för en mätare när stegen räknar sidor. */
export function forloppstext(f: Forlopp | null | undefined): { text: Localized; varde: number | null; max: number | null } {
  if (!f) return { text: { sv: "Hämtningen startar.", en: "The fetch is starting." }, varde: null, max: null };
  if (f.steg === "hamtar") {
    const n = f.sidor ?? 0;
    const tak = f.sidtak ?? null;
    return {
      text: tak
        ? { sv: `Läser sidorna: ${n} av högst ${tak}.`, en: `Reading the pages: ${n} of at most ${tak}.` }
        : { sv: `Läser sidorna: ${n} hittills.`, en: `Reading the pages: ${n} so far.` },
      varde: tak ? n : null,
      max: tak
    };
  }
  if (f.steg === "javascript") return { text: { sv: "Sidor utan läsbar text får ett försök med JavaScript.", en: "Pages without readable text get a try with JavaScript." }, varde: null, max: null };
  if (f.steg === "tar_ut") return { text: { sv: "Fakta tas ut och kontrolleras mot sidorna.", en: "Facts are being extracted and checked against the pages." }, varde: null, max: null };
  return { text: { sv: "Hämtningen pågår.", en: "The fetch is running." }, varde: null, max: null };
}

/** JavaScript-reservens sju lägen (`utfall.js.lage`). */
export const JS_LAGE: Record<string, Localized> = {
  oppet: { sv: "Sidor utan läsbar text fick ett försök med JavaScript.", en: "Pages without readable text got a try with JavaScript." },
  avstangt: { sv: "JavaScript-läsningen är avstängd här.", en: "Reading with JavaScript is turned off here." },
  nyckel_saknas: { sv: "JavaScript-läsningen saknar sin nyckel och kördes inte.", en: "Reading with JavaScript has no key and did not run." },
  kredit_slut: { sv: "Krediten för JavaScript-läsningen är slut, så den kördes inte.", en: "The credit for reading with JavaScript has run out, so it did not run." },
  tak: { sv: "Taket för JavaScript-läsning nåddes: fem sidor per hämtning, tjugo per dygn.", en: "The limit for reading with JavaScript was reached: five pages per fetch, twenty per day." },
  fel: { sv: "JavaScript-läsningen föll: tjänsten svarade inte.", en: "Reading with JavaScript failed: the service did not respond." },
  raknare_fel: { sv: "Dygnstaket för JavaScript-läsning gick inte att räkna, så ingen sida lästes så.", en: "The daily limit for reading with JavaScript could not be counted, so no page was read that way." }
};

/** Kundens mening när JavaScript-läsningen inte kördes av ett driftskäl (lib/crm/drift.ts). */
export const JS_DRIFT_KUND: Localized = {
  sv: "Läsningen med JavaScript gick inte att köra den här gången. Lägg till sidan igen senare, eller skriv texten själv.",
  en: "Reading with JavaScript could not run this time. Add the page again later, or write the text yourself."
};

/** `admin` (plattformsadmin) får det exakta läget; kunden (standard) får taket som det är och driftens lägen som en neutral mening. */
export const jsLagetext = (lage: string | null | undefined, admin = false): Localized | null =>
  lage ? driftval(lage, admin, JS_LAGE[lage], JS_DRIFT_KUND, ["tak"]) : null;

/** Skälen till att ett faktum kasserades (`salj.kasserade[].kod`). */
export const KASSERAD: Record<string, Localized> = {
  citat_saknas: { sv: "Citatet står inte på sidan.", en: "The quote is not on the page." },
  siffror_utan_citat: { sv: "Siffror som inte står i citatet.", en: "Figures that are not in the quote." },
  lank_utan_citat: { sv: "En länk eller adress som inte står i citatet.", en: "A link or address that is not in the quote." },
  pris_utan_pris: { sv: "Ett pris när sidan saknar pris.", en: "A price when the page has none." },
  okand_kalla: { sv: "Källan är inte en av de lästa sidorna.", en: "The source is not one of the pages read." },
  okant_slag: { sv: "Okänt slag.", en: "Unknown kind." },
  kort_text: { sv: "För kort text.", en: "Text too short." },
  kort_citat: { sv: "För kort citat.", en: "Quote too short." },
  langt_citat: { sv: "För långt citat.", en: "Quote too long." },
  inte_objekt: { sv: "Gick inte att läsa.", en: "Could not be read." },
  okant: { sv: "Annat skäl.", en: "Other reason." }
};

export const kasseradText = (kod: string | null | undefined, skal?: string | null): Localized =>
  (kod ? KASSERAD[kod] : undefined) ?? (skal ? { sv: skal, en: skal } : KASSERAD.okant);

/** Varför en flytt lämnade ett faktum kvar (`krockar[].kod`). */
export const KROCK: Record<string, Localized> = {
  slag_finns: { sv: "Målet har redan ett faktum ur webbplatsen av samma slag.", en: "The target already has a fact from the website of the same kind." },
  rubrik_finns: { sv: "Målet har redan en artikel med samma rubrik.", en: "The target already has an article with the same title." }
};

// ---------------------------------------------------------------------------
// Gammalt bredvid nytt
// ---------------------------------------------------------------------------

export type Belagg = { text: string; citat: string; source_url: string | null };

export type Jamforelse = { oforandrade: Belagg[]; andrade: { nytt: Belagg; gammal: Belagg }[]; borta: Belagg[]; nya: Belagg[] };

/** Citatet (och meningen) som jämförelsenyckel: mellanrum räknas inte. */
const citatnyckel = (c: string) => c.replace(/\s+/g, " ").trim();

/**
 * Ett förslag som ändrar en artikel jämförs med den på citaten (p7.md): ett
 * citat som bara finns i den gamla är borta, ett som bara finns i förslaget är
 * nytt. Samma citat med samma mening är oförändrat; samma citat med en annan
 * mening är en ändring, med den gamla meningen bredvid (granskningen S7): det är
 * meningen Iris läser, och den prövas inte mot citatet. Ordningen räknas inte.
 */
export function jamforBelagg(nytt: readonly Belagg[] | null | undefined, gammalt: readonly Belagg[] | null | undefined): Jamforelse {
  const n = nytt ?? [];
  const g = gammalt ?? [];
  const gamla = new Map(g.map((b) => [citatnyckel(b.citat), b] as const));
  const iNytt = new Set(n.map((b) => citatnyckel(b.citat)));
  const oforandrade: Belagg[] = [];
  const andrade: { nytt: Belagg; gammal: Belagg }[] = [];
  const nya: Belagg[] = [];
  for (const b of n) {
    const gammal = gamla.get(citatnyckel(b.citat));
    if (!gammal) nya.push(b);
    else if (citatnyckel(gammal.text) === citatnyckel(b.text)) oforandrade.push(b);
    else andrade.push({ nytt: b, gammal });
  }
  return { oforandrade, andrade, borta: g.filter((b) => !iNytt.has(citatnyckel(b.citat))), nya };
}

// ---------------------------------------------------------------------------
// Sidorna en hämtning läste
// ---------------------------------------------------------------------------

/** Backenden skriver `via: "js"` (kb_skanning.py); `javascript` står kvar för äldre rader. */
export const lastMedJs = (via: string | null | undefined): boolean => via === "js" || via === "javascript";

/** En sida som inte gick att hämta (`utfall.sidor.fel[]`). */
export type Sidfel = { url: string; orsak?: string | null; orsak_kod?: string | null; http_status?: number | null; till?: string | null };

const ORSAK: Record<string, (f: Sidfel) => Localized> = {
  http: (f) => ({ sv: `svarade med HTTP ${f.http_status ?? ""}`.trim(), en: `answered with HTTP ${f.http_status ?? ""}`.trim() }),
  omdirigerad: (f) => ({ sv: `omdirigerad utanför webbplatsen${f.till ? ` (${f.till})` : ""}`, en: `redirected outside the website${f.till ? ` (${f.till})` : ""}` }),
  inte_html: () => ({ sv: "inte en HTML-sida", en: "not an HTML page" }),
  utanfor_sajten: () => ({ sv: "adressen ligger inte på er webbplats", en: "the address is not on your website" }),
  adress_olaslig: () => ({ sv: "adressen går inte att läsa", en: "the address cannot be read" }),
  natfel: () => ({ sv: "sidan svarade inte", en: "the page did not respond" }),
  tog_for_lang_tid: () => ({ sv: "sidan tog för lång tid att hämta", en: "the page took too long to fetch" }),
  inte_publik: () => ({ sv: "adressen är inte publik", en: "the address is not public" }),
  for_manga_omdirigeringar: () => ({ sv: "för många omdirigeringar", en: "too many redirects" })
};

/**
 * Varför sidan inte gick att hämta, på båda språken ur backendens kod
 * (granskningen S5). En rad från före koden har bara sin svenska mening: den
 * står kvar på svenska, och engelskan säger det allmänna.
 */
export function orsakText(f: Sidfel): Localized {
  const mall = f.orsak_kod ? ORSAK[f.orsak_kod] : undefined;
  if (mall) return mall(f);
  return { sv: f.orsak?.trim() || "gick inte att hämta", en: "could not be fetched" };
}

/** Antalet säljfakta per slag i en rad, för utfallet ("4 vad ni säljer, 2 för vem"). */
export function perSlagText(perSlag: Record<string, number> | undefined, text: (v: Localized) => string): string {
  if (!perSlag) return "";
  return Object.entries(perSlag)
    .filter(([, n]) => n > 0)
    .map(([s, n]) => `${n} ${text(slagnamn(s) ?? { sv: s, en: s }).toLocaleLowerCase()}`)
    .join(", ");
}

/** Det ur en hämtning som utfallet i källkortet läser (en delmängd av `Skanning` i foretaget.ts). */
export type Sidhamtning = {
  status: "pagar" | "klar" | "fel";
  adresser?: string[] | null;
  forslag: number;
  fel: string | null;
  fel_kod?: string | null;
  utfall?: {
    sidor?: { lasta?: { url: string; via?: string; lasbar?: boolean }[]; fel?: Sidfel[]; blockerade?: string[]; over_sidtaket?: string[]; tiden_ute?: string[]; over_anropstaket?: string[] } | null;
    js?: { ej_hamtade?: string[] } | null;
    salj?: { fakta?: number; per_slag?: Record<string, number> } | null;
  } | null;
};

/**
 * Utfallet av en hämtning av enskilda sidor (Lägg till sida, Hämta om), för
 * källkortet där den startades (granskningen M3): klar med antalen, eller fel
 * med skälet. Null under förloppet, för en hämtning av hela webbplatsen (den
 * har sitt utfall under Förslag) och när ingen hämtning finns.
 * `reserv` är texten för ett fel utan känd kod (den gamla uppslagningen).
 */
export function sidhamtningUtfall(s: Sidhamtning | null | undefined, reserv: Localized | null = null): { text: Localized; fel: boolean } | null {
  if (!s || s.status === "pagar" || !s.adresser?.length) return null;
  const n = s.adresser.length;
  const vad: Localized = n === 1 ? { sv: "Hämtningen av sidan", en: "The fetch of the page" } : { sv: `Hämtningen av ${n} sidor`, en: `The fetch of ${n} pages` };
  if (s.status === "fel") {
    const skal = feltextForKod(s.fel_kod, reserv) ?? { sv: "Försök igen om en stund.", en: "Try again in a moment." };
    return { text: { sv: `${vad.sv} gick inte. ${skal.sv}`, en: `${vad.en} did not work. ${skal.en}` }, fel: true };
  }
  const u = s.utfall ?? {};
  const sidor = u.sidor ?? {};
  const utanText =
    (sidor.fel?.length ?? 0) +
    (sidor.lasta ?? []).filter((x) => x.lasbar === false).length +
    (sidor.blockerade?.length ?? 0) +
    (sidor.over_sidtaket?.length ?? 0) +
    (sidor.tiden_ute?.length ?? 0) +
    (u.js?.ej_hamtade?.length ?? 0);
  const fakta = u.salj?.fakta ?? 0;
  const delar: Localized[] = [];
  if (s.forslag) delar.push(s.forslag === 1 ? { sv: "1 förslag", en: "1 suggestion" } : { sv: `${s.forslag} förslag`, en: `${s.forslag} suggestions` });
  if (fakta) delar.push(fakta === 1 ? { sv: "1 säljfaktum", en: "1 sales fact" } : { sv: `${fakta} säljfakta`, en: `${fakta} sales facts` });
  if (utanText) delar.push(utanText === 1 ? { sv: "1 sida gav ingen text", en: "1 page gave no text" } : { sv: `${utanText} sidor gav ingen text`, en: `${utanText} pages gave no text` });
  const sv = delar.map((d) => d.sv);
  const en = delar.map((d) => d.en);
  return {
    text: {
      sv: `${vad.sv} är klar${sv.length ? `: ${sv.join(", ")}` : ", men gav inget nytt"}.`,
      en: `${vad.en} is done${en.length ? `: ${en.join(", ")}` : ", but gave nothing new"}.`
    },
    fel: false
  };
}

// ---------------------------------------------------------------------------
// Lägg till sida
// ---------------------------------------------------------------------------

/** Backendens tak per anrop (`KbSkannaRequest.adresser`) och per adress. */
export const ADRESSER_TAK = 10;
export const ADRESS_MAX = 500;

/**
 * Adresserna ur fältet: en per rad (eller åtskilda med komma eller mellanrum),
 * utan dubbletter. Allt annat prövar backenden (egen webbplats, läsbar adress).
 */
export function adresserUrText(ra: string): { adresser: string[]; forMinga: boolean; forLanga: string[] } {
  const delar = ra
    .split(/[\s,;]+/)
    .map((d) => d.trim())
    .filter((d) => d.length > 0);
  const unika = [...new Set(delar)];
  return {
    adresser: unika.slice(0, ADRESSER_TAK),
    forMinga: unika.length > ADRESSER_TAK,
    forLanga: unika.filter((d) => d.length > ADRESS_MAX || d.length < 4)
  };
}

/** Hämtningens nya förslag och ändringar, böjda efter antalet ("1 nytt förslag och 2 ändringar"). */
export function nyaOchAndrade(nya: number, andrade: number, var_: "nedanfor" | "flik" = "nedanfor"): Localized {
  const sv = [
    nya > 0 ? (nya === 1 ? "1 nytt förslag" : `${nya} nya förslag`) : null,
    andrade > 0 ? (andrade === 1 ? "1 ändring" : `${andrade} ändringar`) : null
  ].filter(Boolean);
  const en = [
    nya > 0 ? (nya === 1 ? "1 new suggestion" : `${nya} new suggestions`) : null,
    andrade > 0 ? (andrade === 1 ? "1 change" : `${andrade} changes`) : null
  ].filter(Boolean);
  const ensam = nya + andrade === 1;
  return {
    sv: `${sv.join(" och ")} ${var_ === "flik" ? "står under fliken Förslag" : "står bland förslagen nedanför"}.`,
    en: `${en.join(" and ")} ${ensam ? "is" : "are"} ${var_ === "flik" ? "under the Suggestions tab" : "among the suggestions below"}.`
  };
}
