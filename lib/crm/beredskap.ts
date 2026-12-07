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

/**
 * Kundens uppgifter i utskicken (`GET`/`PUT /api/kunduppgifter`).
 * `policy_url_kalla` är "webbplats" när länken är den som sökningen hittade på kundens
 * webbplats och kunden inte sparat den själv: fältet ber då kunden kontrollera den.
 */
export type Kunduppgifter = {
  foretagsnamn: string;
  orgnr: string | null;
  foretagsadress: string | null;
  policy_url: string | null;
  policy_url_kalla?: "webbplats" | null;
};

/** Sant när policylänken är sökningens träff och ännu inte sparad av kunden. */
export const policyObekraftad = (u: Pick<Kunduppgifter, "policy_url" | "policy_url_kalla"> | null | undefined): boolean =>
  Boolean(u?.policy_url) && u?.policy_url_kalla === "webbplats";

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

// ---------------------------------------------------------------------------
// Kravet bakom ett stopp (svaret från Godkänn och skicka, på varje väg)
// ---------------------------------------------------------------------------

/**
 * Kravet som backenden lämnar det i ett stoppat utskick: nyckeln, vägen till fältet och
 * vem som åtgärdar det (snajp-support/app/leads/beredskap.py: `kravsvar`). Varje väg som
 * godkänner och skickar bär det: enskilt, i mängd, Skicka nu, körningens och kampanjens
 * utskick och konversationens svar.
 */
export type Kravsvar = Pick<Krav, "nyckel" | "atgard" | "atgardas_av"> & { rubrik?: Localized };

/**
 * Det ytan visar för ett krav: en länk till fältet, eller ett besked när ingen länk hjälper.
 * `rubrik` (kravets namn ur beredskapen) när svaret bar den: Fråga Snajp nämner kravet med den.
 */
export type Kravlank = { nyckel: string; etikett: Localized; href: string | null; not: Localized | null; rubrik?: Localized };

/**
 * Beskedet till den som inte får åtgärda ett krav som bara ägaren åtgärdar (tillägg A
 * punkt 6). En roll, den som gäller i dag: ägaren. Förut blandades "en admin" och
 * "ägaren" i samma besked (bildfynd B7, granskningen av P2 2026-12-05).
 */
export const ADMIN_VALJER: Localized = {
  sv: "Be arbetsytans ägare eller en admin välja hur ni skickar under Inställningar, Mejl.",
  en: "Ask the workspace owner or an admin to choose how you send under Settings, Email."
};
const ADMIN_ATGARDAR: Localized = {
  sv: "Be arbetsytans ägare eller en admin göra det under Inställningar, Mejl.",
  en: "Ask the workspace owner or an admin to do it under Settings, Email."
};
/** Kravet Välj hur ni skickar för den som inte får välja, i två meningar (bildfynd B7). */
const SALJARE_MEJLVAL: Localized = {
  sv: "Inget mejl går ut förrän ni valt hur ni skickar. Be arbetsytans ägare eller en admin välja under Inställningar, Mejl.",
  en: "No email goes out until you have chosen how you send. Ask the workspace owner or an admin to choose under Settings, Email."
};
const SNAJP_ORDNAR: Localized = { sv: "Snajp ordnar det.", en: "Snajp sorts it out." };

const adminnot = (nyckel: string): Localized => (nyckel === "mejlval" ? ADMIN_VALJER : ADMIN_ATGARDAR);

/**
 * Länken eller beskedet för kravet bakom ett stopp. `farValja`: får den som tittar ändra
 * mejlinställningarna (lib/crm/mejl.ts: `farValjaMejlvag`)? Säljaren och läsaren får veta
 * att ägaren behöver välja i stället för en länk till en låst sida. Null när det inte
 * finns något att visa: inget krav, eller ett kundkrav vars sektion arbetsytan inte har.
 */
export function kravlank(krav: Kravsvar | null | undefined, bas: string, produkter: readonly string[], farValja: boolean): Kravlank | null {
  if (!krav) return null;
  const etikett = krav.atgard?.etikett ?? { sv: "", en: "" };
  const rubrik = krav.rubrik ? { rubrik: krav.rubrik } : {};
  if (krav.atgardas_av === "agare" && !farValja) return { nyckel: krav.nyckel, etikett, href: null, not: adminnot(krav.nyckel), ...rubrik };
  if (krav.atgardas_av === "snajp") return { nyckel: krav.nyckel, etikett, href: null, not: SNAJP_ORDNAR, ...rubrik };
  const href = kravHref(krav, bas, produkter);
  return href && krav.atgard ? { nyckel: krav.nyckel, etikett, href, not: null, ...rubrik } : null;
}

/**
 * Frågan som Fråga Snajp lägger i Hjälprutans fält, osänd (granskningen 2026-12-06, A4:
 * planen säger att knappen öppnar rutan "med sidans nyckel"). Den nämner kraven med
 * beredskapens egna rubriker; sidan följer redan med rutan (HjalpRuta: `sida`). Utan
 * rubrik en allmän fråga, aldrig kravets interna nyckel.
 */
export function fragaOmKrav(lankar: readonly Kravlank[]): Localized {
  const rubriker = lankar.map((l) => l.rubrik).filter((r): r is Localized => Boolean(r?.sv && r?.en));
  if (!rubriker.length) {
    return {
      sv: "Ett utskick stoppades. Vad behöver jag göra för att det ska gå iväg?",
      en: "An email was stopped. What do I need to do for it to go out?"
    };
  }
  const lista = (sprak: "sv" | "en") => rubriker.map((r) => `"${r[sprak]}"`).join(", ");
  return {
    sv: `Ett utskick stoppades av ${rubriker.length > 1 ? "kraven" : "kravet"} ${lista("sv")}. Vad behöver jag göra?`,
    en: `An email was stopped by the ${rubriker.length > 1 ? "requirements" : "requirement"} ${lista("en")}. What do I need to do?`
  };
}

/** En länk per krav, i den ordning kraven kom: tjugo stopp av samma skäl ger en väg, inte tjugo. */
export function unikaKravlankar(lankar: readonly (Kravlank | null | undefined)[]): Kravlank[] {
  const ut = new Map<string, Kravlank>();
  for (const l of lankar) if (l && !ut.has(l.nyckel)) ut.set(l.nyckel, l);
  return [...ut.values()];
}

/** Kravets text för knappens förklaring: läget, och för den som inte får åtgärda det beskedet att ägaren gör det. */
export function kravtext(krav: Pick<Krav, "nyckel" | "lage" | "atgardas_av">, farValja: boolean): Localized {
  if (krav.atgardas_av !== "agare" || farValja) return krav.lage;
  if (krav.nyckel === "mejlval") return SALJARE_MEJLVAL;
  const not = adminnot(krav.nyckel);
  return { sv: `${krav.lage.sv} ${not.sv}`, en: `${krav.lage.en} ${not.en}` };
}

/**
 * Kravet ur ett felsvars `detail` (409 `krav`, när ett utskick i mängd stoppas innan det
 * börjat: `kraev_redo_att_skicka` i snajp-support/app/api/leads.py). Null för allt annat.
 */
export function kravUrDetalj(detail: unknown): Kravsvar | null {
  if (!detail || typeof detail !== "object" || Array.isArray(detail)) return null;
  const k = (detail as { krav?: unknown }).krav;
  if (!k || typeof k !== "object" || Array.isArray(k)) return null;
  const { nyckel, atgard, atgardas_av } = k as { nyckel?: unknown; atgard?: unknown; atgardas_av?: unknown };
  if (typeof nyckel !== "string" || !nyckel) return null;
  const a = atgard && typeof atgard === "object" && !Array.isArray(atgard) ? (atgard as Kravatgard) : null;
  const giltig = a && typeof a.sektion === "string" && a.etikett && typeof a.etikett.sv === "string" && typeof a.etikett.en === "string";
  const r = (k as { rubrik?: unknown }).rubrik;
  const rubrik = r && typeof r === "object" && typeof (r as Localized).sv === "string" && typeof (r as Localized).en === "string" ? { rubrik: r as Localized } : {};
  return {
    nyckel,
    ...rubrik,
    atgard: giltig ? { etikett: a.etikett, sektion: a.sektion, flik: typeof a.flik === "string" ? a.flik : null, ankare: typeof a.ankare === "string" ? a.ankare : null } : null,
    atgardas_av: atgardas_av === "agare" || atgardas_av === "snajp" ? atgardas_av : "kund"
  };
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

/**
 * Läget i hooken som hämtar beredskapen (`useBeredskap`), och dess övergångar som rena
 * funktioner. `nyckel` är köpostens id (tom utan köpost) och `lopnr` numret på den senast
 * startade hämtningen. Tre saker ska alltid gälla (granskningen 2026-12-05):
 *
 * 1. Ett nytt utkast ärver aldrig det förra utkastets beredskap: Godkänn var låst, eller
 *    öppen, efter fel mottagare tills det nya svaret kommit.
 * 2. Bara svaret på den senast startade hämtningen räknas. Ett äldre svar som kommer sist
 *    kastas.
 * 3. En hämtning som faller lämnar ingen beredskap kvar. Ytan visar då inget, och
 *    sändspärren står kvar som skyddet.
 */
export type Beredskapslage = { nyckel: string; lopnr: number; beredskap: Beredskap | null; laddad: boolean; fel: boolean };

export const tomtBeredskapslage = (nyckel: string): Beredskapslage => ({ nyckel, lopnr: 0, beredskap: null, laddad: false, fel: false });

/** En hämtning startar. Samma utkast behåller sitt svar under omläsningen, ett annat börjar tomt. */
export function beredskapStart(l: Beredskapslage, nyckel: string, lopnr: number): Beredskapslage {
  return l.nyckel === nyckel ? { ...l, lopnr } : { ...tomtBeredskapslage(nyckel), lopnr };
}

/** Ett svar kommer in: `null` när hämtningen föll. Svar på en äldre hämtning eller ett annat utkast kastas. */
export function beredskapSvar(l: Beredskapslage, nyckel: string, lopnr: number, svar: Beredskap | null): Beredskapslage {
  if (l.nyckel !== nyckel || l.lopnr !== lopnr) return l;
  return { nyckel, lopnr, beredskap: svar, laddad: true, fel: svar === null };
}

/** Läget för det utkast som visas nu: ett läge som hör till ett annat utkast räknas som tomt. */
export function beredskapForKo(l: Beredskapslage, nyckel: string): Beredskapslage {
  return l.nyckel === nyckel ? l : tomtBeredskapslage(nyckel);
}

/**
 * Kraven Kom igång visar, i den ordningen. Testläget har sin egen banderoll.
 * `mejlval` är steget Välj hur ni skickar (P2), som också bär avsändaren och
 * svarsvägen (`mejlsteget`): det stoppar allt, så det står först.
 */
export const KOM_IGANG_KRAV = ["mejlval", "foretagsnamn", "policylank"];

/** De tre kraven bakom steget Välj hur ni skickar, i den ordning de åtgärdas. */
const MEJLSTEGETS_KRAV = ["mejlval", "avsandare", "svarsvag"];

/**
 * Steget Välj hur ni skickar i Kom igång (P2 steg 10): ETT steg för mejlvalet,
 * avsändaren och svarsvägen, så att kortet inte får tre rader om samma sida.
 * Steget är ogjort så länge något av dem stoppar utskicken, och bär då just
 * det kravet (läget, åtgärden och `falt`, som säger vilket det är). Är inget
 * i vägen är steget klart och säger varifrån mejlen går. En upplysning som inte
 * stoppar (svaren syns inte i Snajp) hindrar inte. Null utan mejlkraven.
 */
export function mejlsteget(b: Beredskap | null): Krav | null {
  const krav = b?.krav ?? [];
  const tre = MEJLSTEGETS_KRAV.map((n) => krav.find((k) => k.nyckel === n)).filter((k): k is Krav => Boolean(k));
  const val = tre.find((k) => k.nyckel === "mejlval");
  if (!val) return null;
  const hinder = tre.find((k) => !k.uppfyllt && k.stoppar === "alla");
  if (hinder) return { ...hinder, nyckel: "mejlval", uppfyllt: false };
  const fran = tre.find((k) => k.nyckel === "avsandare" && k.uppfyllt);
  return { ...(fran ?? val), nyckel: "mejlval", uppfyllt: val.uppfyllt };
}

/**
 * Kom igång för Leads (steg 6): uppgifterna kunden själv fyller i för att
 * mejlen ska gå ut. Uppfyllda står kvar så att kortet kan bocka av dem. Ett
 * platshållarnamn ("Ny kund") är ouppfyllt fast det inte stoppar: foten hade
 * sagt "Ny kund".
 */
export function komIgangKrav(b: Beredskap | null): Krav[] {
  const krav = b?.krav ?? [];
  return KOM_IGANG_KRAV.map((n) => (n === "mejlval" ? mejlsteget(b) : krav.find((k) => k.nyckel === n))).filter((k): k is Krav => Boolean(k));
}

/** Saknas något kunden själv ska fylla i? Då står Kom igång kvar efter första körningen. */
export function kundenHarKravKvar(b: Beredskap | null): boolean {
  return komIgangKrav(b).some((k) => !k.uppfyllt);
}
