/**
 * Redo att skicka (planen 2026-12-04, P1): vad som saknas innan kundens
 * leadsmejl kan gå ut. Backenden räknar fram kraven
 * (`GET /api/leads/beredskap`, snajp-support/app/leads/beredskap.py); den här
 * filen är typerna och logiken utan gränssnitt, prövad i beredskap.test.ts.
 * Kom igång, Godkänn-knappen och felraden läser samma svar.
 *
 * Ren fil utan beroenden utöver typer.
 */
import type { Localized } from "@/lib/i18n";

/** Vad ett ouppfyllt krav stoppar: alla utskick, bara mejl till namngivna personer, eller inget. */
export type Stoppar = "alla" | "personlig" | null;

export type Kravatgard = {
  etikett: Localized;
  /** Inställningssektionen (lib/crm/vyregister.ts) där kravet åtgärdas. */
  sektion: string;
  /** Fliken i sektionen (`?flik=`), när sektionen har flikar. */
  flik: string | null;
  /** Elementets id, så att länken landar på rätt fält. */
  ankare: string | null;
};

export type Krav = {
  /** foretagsnamn, policylank, testlage, fot, avsandare, svarsvag, signatur, autopilot. P2 lägger till fler. */
  nyckel: string;
  slag: "krav" | "info";
  uppfyllt: boolean;
  stoppar: Stoppar;
  /** Med en köpost (`?ko=`): stoppar kravet just det utkastet? Utan: null. */
  galler: boolean | null;
  rubrik: Localized;
  lage: Localized;
  atgard: Kravatgard | null;
  /** `agare`: bara arbetsytans ägare kan åtgärda det (mejlvalet, tillägg A). En säljare får veta det i stället för en länk som inte hjälper. */
  atgardas_av: "kund" | "snajp" | "agare";
  falt: string | null;
};

export type Beredskap = { redo: boolean; krav: Krav[] };

/** Kundens uppgifter i utskicken (`GET`/`PUT /api/kunduppgifter`). */
export type Kunduppgifter = {
  foretagsnamn: string;
  orgnr: string | null;
  foretagsadress: string | null;
  policy_url: string | null;
};

/** Fönsterhändelsen när kundens uppgifter ändrats: varje yta som visar beredskapen läser om den. */
export const BEREDSKAP_ANDRAD = "snajp:beredskap-andrad";

/** Sektionerna som bara finns med en viss produkt, eller med någon av flera (lib/crm/vyregister.ts: `produkt`, `produkter`). */
const SEKTIONENS_PRODUKTER: Record<string, readonly string[]> = { iris: ["leads"], kundtjanst: ["support"], mejl: ["leads", "support"] };

/**
 * Vart kravets åtgärd leder, eller null när kunden inte kan åtgärda det själv
 * (Snajps sak) eller sektionen inte finns för arbetsytans produkter (Målgrupp
 * och automation finns bara med Leads, Mejl med Leads eller Support).
 */
export function kravHref(krav: Pick<Krav, "atgard" | "atgardas_av">, bas: string, produkter: readonly string[]): string | null {
  const a = krav.atgard;
  if (!a) return null;
  const kravs = SEKTIONENS_PRODUKTER[a.sektion];
  if (kravs && !kravs.some((p) => produkter.includes(p))) return null;
  const flik = a.flik ? `?flik=${encodeURIComponent(a.flik)}` : "";
  const ankare = a.ankare ? `#${a.ankare}` : "";
  return `${bas}/installningar/${a.sektion}${flik}${ankare}`;
}

/** Krav som stoppar varje utskick just nu (företagsnamnet, testläget). */
export function stopparAlla(b: Beredskap | null): Krav[] {
  return (b?.krav ?? []).filter((k) => k.slag === "krav" && !k.uppfyllt && k.stoppar === "alla");
}

/** Krav som stoppar mejl till en namngiven person (policylänken). */
export function stopparPersonliga(b: Beredskap | null): Krav[] {
  return (b?.krav ?? []).filter((k) => k.slag === "krav" && !k.uppfyllt && k.stoppar === "personlig");
}

/**
 * Det som stänger Godkänn för ETT utkast: krav som stoppar just det utkastets
 * mottagare (`galler`, beredskapen hämtad med köposten). Testläget tas inte med:
 * Godkänn hanterar det redan med provperiodens besked (useTestlage).
 */
export function stangerGodkann(b: Beredskap | null): Krav[] {
  return (b?.krav ?? []).filter((k) => k.galler === true && k.nyckel !== "testlage");
}

/** Kraven Kom igång visar, i den ordningen. Testläget har sin egen banderoll, avsändaren och svarsvägen är P2:s. */
export const KOM_IGANG_KRAV = ["foretagsnamn", "policylank"];

/**
 * Kom igång för Leads (steg 6): uppgifterna kunden själv fyller i för att
 * mejlen ska gå ut. Uppfyllda står kvar så att kortet kan bocka av dem. Ett
 * platshållarnamn ("Ny kund") är ouppfyllt fast det inte stoppar: foten hade
 * sagt "Ny kund".
 */
export function komIgangKrav(b: Beredskap | null): Krav[] {
  const krav = b?.krav ?? [];
  return KOM_IGANG_KRAV.map((n) => krav.find((k) => k.nyckel === n)).filter((k): k is Krav => Boolean(k));
}

/** Saknas något kunden själv ska fylla i? Då står Kom igång kvar efter första körningen. */
export function kundenHarKravKvar(b: Beredskap | null): boolean {
  return komIgangKrav(b).some((k) => !k.uppfyllt);
}
