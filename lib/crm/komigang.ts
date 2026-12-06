/**
 * Översiktens Kom igång och veckans utfall (`/dashboard`, steg 5.12): logiken utan
 * gränssnitt, prövad i komigang.test.ts. Ren fil utan beroenden.
 *
 * Facit för beteendet är dagens `components/dashboard/KomIgang.tsx` och villkoret
 * `nyArbetsyta` i `components/dashboard/Aktivitet.tsx` (OV-044 till OV-048, SU-190):
 *
 * - Stegen beror på produkterna: med Support Fyll kunskapsbasen och Prova
 *   supportagenten, med Leads Granska målgruppen och Starta första körningen, och
 *   alltid sist Bestäm hur agenterna ska låta. Numren löper efter de steg som visas.
 * - Kortet visas när allt laddats felfritt och arbetsytan saknar aktivitet: inga
 *   Iris-körningar alls och inga kundtjänstkörningar (testkörningar inräknade) de
 *   åtta senaste kalenderveckorna. Det försvinner av sig självt vid första körningen,
 *   och visas aldrig i demon. Det finns ingen egen skrivning (inget "dölj kortet").
 * - Varje steg leder till CRM:ets egen vy, aldrig till `/dashboard` eller `/settings`.
 *
 * P1 Redo att skicka (planen 2026-12-04): med Leads står också uppgifterna i
 * utskicken som steg (företagsnamnet och policylänken, ur beredskapen,
 * lib/crm/beredskap.ts), efter Starta första körningen. Kortet står kvar efter
 * första körningen så länge någon av dem saknas: annars försvann det just när
 * det första utkastet fastnade i sändspärren.
 *
 * P2 Avsändare och svar: steget Välj hur ni skickar står först av uppgifterna
 * (lib/crm/beredskap.ts: `mejlsteget`) och leder till Inställningar › Mejl. Bara
 * den som får välja hur mejlen skickas får göra det (`valjaMejl`); en säljare
 * får veta att en admin behöver välja.
 */

export type Komigangssteg = "kunskapsbas" | "testchatt" | "malgrupp" | "korning" | "mejlval" | "foretagsnamn" | "policylank" | "rost";

/** Beredskapens krav som blir steg i Kom igång (lib/crm/beredskap.ts: KOM_IGANG_KRAV). */
export type Kravsteg = Extract<Komigangssteg, "mejlval" | "foretagsnamn" | "policylank">;

/** En dag ur `GET /usage` (snajp-support/app/api/usage.py, `daily_support_usage`). Dagar utan körningar saknas. */
export type Usagedag = { datum: string; korningar: number; korningar_test: number; tokens_in: number; tokens_out: number };

export type Komigangsunderlag = {
  /** Demon (arbetsytans demoläge, adminens demovy eller den publika demon): kortet visas aldrig. */
  demo: boolean;
  leads: boolean;
  support: boolean;
  /** Iris körningar (`GET /leads/korningar?limit=1` räcker: frågan är om det finns någon alls). */
  iris: { laddad: boolean; fel: boolean; korningar: number };
  /** Kundtjänstens förbrukning per dag (`GET /usage?days=60`). 409 ej aktiverad räknas som laddad utan aktivitet. */
  usage: { laddad: boolean; fel: boolean; ejAktiverad: boolean; dagar: Usagedag[] | null };
  /** Utskicksberedskapen (bara med Leads): saknas en uppgift kunden själv fyller i står kortet kvar. */
  beredskap?: { laddad: boolean; kravKvar: boolean };
  nu: number;
};

/**
 * Stegen i ordning för arbetsytans produkter. Rösten står alltid sist, men bara när någon agent finns.
 * `krav`: beredskapens steg (företagsnamnet, policylänken), efter Starta första körningen och bara med Leads.
 */
export function komIgangSteg(p: { leads: boolean; support: boolean }, krav: readonly Kravsteg[] = []): Komigangssteg[] {
  if (!p.leads && !p.support) return [];
  return [
    ...(p.support ? (["kunskapsbas", "testchatt"] as const) : []),
    ...(p.leads ? (["malgrupp", "korning"] as const) : []),
    ...(p.leads ? krav : []),
    "rost"
  ];
}

/**
 * Vem får göra ett steg (steg 5.12, rättning 10). Varje steg följer SIN mottagares
 * skrivrätt: testkörningen och testchatten släpper igenom kundbesöket som test
 * (`useSkrivratt("test")` i KorningarVy och TestchattVy), inställningarna är
 * stängda under ett kundbesök (`useSkrivratt("stangt")`). Läsrollen får inget.
 */
export type Komigangsratt = {
  andra: boolean;
  prova: boolean;
  /** Får den som tittar välja hur mejlen skickas (lib/crm/mejl.ts: `farValjaMejlvag`)? Utelämnat: ja. */
  valjaMejl?: boolean;
};

export function stegetFar(steg: Komigangssteg, r: Komigangsratt): boolean {
  if (steg === "mejlval") return r.andra && r.valjaMejl !== false;
  return steg === "korning" || steg === "testchatt" ? r.prova : r.andra;
}

/**
 * Ingressens form: målet efter arbetsytans produkter (bara Support: det första
 * svaret; bara Leads: det första leadet; båda: båda), och läget efter vad den som
 * tittar får göra med stegen som visas (alla, bara provstegen, inga).
 */
export function komIgangIngress(p: { leads: boolean; support: boolean }, r: Komigangsratt): { mal: "svar" | "lead" | "bada"; lage: "alla" | "prova" | "las" } | null {
  const steg = komIgangSteg(p);
  if (steg.length === 0) return null;
  const far = steg.map((s) => stegetFar(s, r));
  const lage = far.every(Boolean) ? "alla" : far.some(Boolean) ? "prova" : "las";
  const mal = p.leads && p.support ? "bada" : p.support ? "svar" : "lead";
  return { mal, lage };
}

/**
 * Vart ett steg leder. `installning` är skalets väg till en inställningssektion
 * (`sektionsvag` i lib/crm/installningar.ts), så att vägen bara står på ett ställe.
 * Väntar förslag från webbplatsskanningen öppnar kunskapsbassteget förslagsfliken.
 * Den som inte får skriva öppnar körningarna i stället för dialogen som startar en.
 */
export function stegHref(
  steg: Komigangssteg,
  l: { bas: string; installning: (nyckel: string) => string; skriv: boolean; forslagVantar: boolean; /** Mejlstegets fält på sidan Mejl. */ ankare?: string | null }
): string {
  switch (steg) {
    case "kunskapsbas":
      return l.forslagVantar ? `${l.installning("kunskapsbas")}?flik=forslag` : l.installning("kunskapsbas");
    case "testchatt":
      return `${l.bas}/support/testchatt`;
    case "malgrupp":
      return l.installning("iris");
    case "korning":
      return l.skriv ? `${l.bas}/leads/korningar?ny=1` : `${l.bas}/leads/korningar`;
    case "mejlval":
      return `${l.installning("mejl")}#${l.ankare || "mejl-satt"}`;
    case "foretagsnamn":
      return `${l.installning("foretaget")}#kund-foretagsnamn`;
    case "policylank":
      return `${l.installning("foretaget")}#kund-policy`;
    case "rost":
      return l.installning("rost");
  }
}

/** Måndagen (lokal midnatt) i veckan för sju veckor sedan: början på de åtta veckorna, som `mandagar(8)` i facit. */
function forstaMandag(nu: number): number {
  const d = new Date(nu);
  d.setHours(0, 0, 0, 0);
  d.setDate(d.getDate() - ((d.getDay() + 6) % 7) - 7 * 7);
  return d.getTime();
}

/** Har kundtjänsten kört (vanliga eller testkörningar) de åtta senaste kalenderveckorna? */
export function harSupportaktivitet(dagar: readonly Usagedag[], nu: number): boolean {
  const fran = forstaMandag(nu);
  return dagar.some((d) => new Date(`${d.datum}T12:00:00`).getTime() >= fran && d.korningar + d.korningar_test > 0);
}

/** Ska Kom igång visas? Villkoret `nyArbetsyta` i facit. */
export function visaKomIgang(u: Komigangsunderlag): boolean {
  if (u.demo || (!u.leads && !u.support)) return false;
  // P1: en uppgift i utskicken saknas. Kortet står kvar, också efter körningar och supportaktivitet.
  if (u.leads && u.beredskap?.laddad && u.beredskap.kravKvar) return true;
  if (u.leads && (!u.iris.laddad || u.iris.fel || u.iris.korningar > 0)) return false;
  if (u.support) {
    if (!u.usage.laddad) return false;
    if (u.usage.ejAktiverad) return true;
    if (u.usage.fel || !u.usage.dagar) return false;
    if (harSupportaktivitet(u.usage.dagar, u.nu)) return false;
  }
  return true;
}

/**
 * Webbplatsskanningen på kunskapsbassteget (OV-045, OV-047), som i facit: raderna
 * står var för sig (pågår, förslag väntar, fel), så att förslag från en tidigare
 * skanning syns medan en ny pågår.
 */
export function skanningsrader(skanning: { status: string } | null, vantande: number): ("pagar" | "forslag" | "fel")[] {
  const rader: ("pagar" | "forslag" | "fel")[] = [];
  if (skanning?.status === "pagar") rader.push("pagar");
  if (vantande > 0) rader.push("forslag");
  if (skanning?.status === "fel") rader.push("fel");
  return rader;
}

/** Är kunskapsbasen fylld? Kundens egna artiklar räknas, inte exempelraderna (`is_placeholder`). SU-126: "Tom." eller "N dokument". */
export function egnaArtiklar(artiklar: readonly { is_placeholder?: boolean }[]): number {
  return artiklar.filter((a) => !a.is_placeholder).length;
}

/** Svar genom skick i hela procent (OV-101: Svarsfrekvens), eller null utan skick. */
export function svarsfrekvens(svar: number, skick: number): number | null {
  return skick > 0 ? Math.round((svar / skick) * 100) : null;
}

/** Veckans utfall: seriens sista vecka (den som går) och veckan före. Backenden bygger serien ur kalendern. */
export function veckansUtfall<V>(veckor: readonly V[]): { nu: V; forra: V | null } | null {
  if (veckor.length === 0) return null;
  return { nu: veckor[veckor.length - 1], forra: veckor.length > 1 ? veckor[veckor.length - 2] : null };
}
