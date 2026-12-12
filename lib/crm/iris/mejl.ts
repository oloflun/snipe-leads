/**
 * Ren logik om ett mejls text, för CRM:ets Iris-vyer. Samma regler som dagens
 * Leads (components/leads/IrisGranskning.delaMejl, BekraftaUtskick.forstaMening),
 * men här i lib/crm så att CRM:et inte hänger på dagens gränssnittskomponenter,
 * som försvinner när dagens app avvecklas. Delningen speglar backendens
 * `signatur.dela_utkast` och `signatur._foraldrat_start`: ändras den där, ändra här.
 */
import type { Signatur } from "@/lib/crm/iris/utkast";

/** Avsändarens persongrupp: namn, titel, verksamhet, telefon och e-post, en per rad. */
function persongrupp(signatur: Signatur | null): string {
  if (!signatur) return "";
  return [signatur.namn, signatur.titel, signatur.verksamhet, signatur.telefon, signatur.epost].filter((rad): rad is string => Boolean(rad)).join("\n");
}

/**
 * Var ett föråldrat signaturblock börjar, eller -1: persongruppen ordagrant,
 * annars en rad som är exakt avsändarens namn följd av två till tolv korta
 * rader fram till foten (titeln eller adressen har bytts sedan mejlet skrevs).
 */
function foraldratStart(text: string, signatur: Signatur | null): number {
  if (!signatur) return -1;
  const pg = persongrupp(signatur);
  const pgIndex = pg ? text.indexOf(pg) : -1;
  if (pgIndex >= 0) return pgIndex;
  if (!signatur.namn) return -1;
  const fot = text.indexOf("\n--\n");
  const huvud = text.slice(0, fot >= 0 ? fot : text.length);
  let start = -1;
  let fran = 0;
  for (;;) {
    const i = huvud.indexOf(signatur.namn, fran);
    if (i < 0) break;
    const fore = i === 0 || huvud[i - 1] === "\n";
    const efter = huvud.slice(i + signatur.namn.length).match(/^[ \t]*(\n|$)/);
    if (fore && efter) start = i;
    fran = i + 1;
  }
  if (start < 0) return -1;
  const rader = huvud.slice(start).split("\n").filter((r) => r.trim());
  return rader.length >= 2 && rader.length <= 12 && rader.every((r) => r.length <= 90) ? start : -1;
}

/**
 * Mejlet delat i brödtexten och svansen (signaturblocket och/eller den
 * lagstadgade foten), från där den första av dem börjar. Ett föråldrat block
 * hör också till svansen.
 */
export function delaMejl(body: string, signatur: Signatur | null): [string, string] {
  const start: number[] = [];
  const sigIndex = signatur?.text ? body.indexOf(signatur.text) : -1;
  if (sigIndex >= 0) start.push(sigIndex);
  else {
    const pgIndex = foraldratStart(body, signatur);
    if (pgIndex >= 0) start.push(pgIndex);
  }
  const fotIndex = body.indexOf("\n--\n");
  if (fotIndex >= 0) start.push(fotIndex + 1);
  if (start.length === 0) return [body.trimEnd(), ""];
  const forst = Math.min(...start);
  return [body.slice(0, forst).trimEnd(), body.slice(forst).replace(/^\n+|\n+$/g, "")];
}

/** Mejlets första riktiga mening: hälsningsraden ("Hej," / "Hej Anna,") hoppas över. */
export function forstaMening(brodtext: string | null | undefined): string | null {
  const rader = String(brodtext ?? "")
    .split("\n")
    .map((r) => r.trim())
    .filter(Boolean);
  const rad = rader.find((r) => !/^(hej|hejsan|hallå|god (morgon|dag)|hi|hello)\b[^.!?]*,?$/i.test(r));
  if (!rad) return null;
  return rad.length > 180 ? `${rad.slice(0, 177)}…` : rad;
}

/** En rad i den lagstadgade foten så som mottagaren ser den i mejlets HTML-del. */
export type Fotrad = {
  text: string;
  /** Raden är en länk: hela texten är länktexten, adressen syns inte. */
  href?: string;
  /** Avregistreringslänken. En förhandsvisning visar den som länk men låter den inte gå att följa: den bär leadets kod. */
  avregistrering?: boolean;
};

const FOTLANK = /^(.*?)(?::\s*)?(https?:\/\/\S+)\s*$/;
const LANKORD = /^(.*?)\?\s+(?:Klicka här|Click here)$/;
/**
 * Bara Snajps egna avregistreringsrader (utskicksfot.AVREGISTRERA*) förkortas till frågan. En länktext kunden själv
 * skrivit står ordagrant, också när den slutar på "Klicka här". Samma regel som backendens `_STANDARDRADER`.
 */
const STANDARDRADER = new Set([
  "Vill du inte f\u00e5 fler mejl fr\u00e5n oss? Klicka h\u00e4r",
  "Vill du inte f\u00e5 fler mejl fr\u00e5n mig? Klicka h\u00e4r",
  "Don't want more emails from us? Click here",
  "Don't want more emails from me? Click here"
]);
const AVREGISTRERING = /\/(?:a|avregistrera|avanmal|unsubscribe|optout|opt-out)(?:[/?]|$)/i;

/**
 * Foten rad för rad, som backendens `signatur._fot_html` sätter den: en rad
 * som slutar med en adress blir en länk på radens egen text, avregistreringens
 * fråga blir länken utan frågetecken och "Klicka här", och avgränsaren "--"
 * syns inte. Ändras regeln där, ändra här. Textdelen bär alltid hela adressen;
 * det här är vad mottagaren ser.
 */
export function fotrader(fot: string | null | undefined): Fotrad[] {
  const ut: Fotrad[] = [];
  for (const rad of String(fot ?? "").split("\n")) {
    const ren = rad.trim();
    if (!ren || ren === "--") continue;
    const m = FOTLANK.exec(rad);
    const fore = m?.[1].trim() ?? "";
    if (!m || !fore || fore === "--") {
      ut.push({ text: ren });
      continue;
    }
    const fraga = STANDARDRADER.has(fore) ? LANKORD.exec(fore) : null;
    const avregistrering = Boolean(fraga) || AVREGISTRERING.test(m[2]);
    ut.push({ text: (fraga ? fraga[1] : fore).trim(), href: m[2], ...(avregistrering ? { avregistrering } : {}) });
  }
  return ut;
}
