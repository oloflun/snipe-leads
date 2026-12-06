/**
 * Kunder i Snajp CRM (steg 5.15, `/admin/kunder` och `/admin/kunder/[id]`,
 * AD-030 till AD-077): det vyerna räknar ut ur adminens svar, utan gränssnitt, så att
 * `node --test` kan pröva det.
 *
 * Beteendet är dagens (components/admin/Kundtabell.tsx, KunderOversikt.tsx,
 * Kunddata.tsx, FlyttTillMain.tsx och app/admin/kunder/[id]/insyn/page.tsx): samma
 * provperiodsräkning i Stockholmstid, samma ordning på provperioderna, samma
 * bläddring i kundlistans namnordning, samma regel för vilka kunduppgifter som
 * skickas och samma urval av körningar att lägga över flödeskartan.
 *
 * SEKRETESS: bara plattformsadmin. Grinden sitter i servern
 * (`app/(app)/admin/layout.tsx`: getPlatformAdmin), i adminproxyn och i varje server
 * action. Inget här visar eller räknar webbplatsbedömningen.
 */
import type { Autopilotrad, TenantRow } from "../data/admin.ts";
import { arTestyta } from "../admin/statistik.ts";

/**
 * Står kunden i testläge (steg 7, docs/crm/TESTLAGE.md § 1.6 och 2.3)? `GET /api/admin/tenants`
 * bär fältet `testlage` per kund, och det avgör: en testkund som startat provperioden eller
 * undantagits är en riktig kund i listorna, trots att sluggen fortfarande börjar med
 * `testkund-`. Ett äldre svar utan fältet faller tillbaka på prefixet, som förut. Den gamla
 * delade testytan med sluggen exakt `testkund` har aldrig testläge i backenden men är
 * ingen kund: den räknas alltid som test.
 */
export function iTestlage(rad: { slug?: string | null; testlage?: boolean | null }): boolean {
  return arTestyta(rad.slug, rad.testlage);
}

/** En rad ur `GET /api/admin/tenants`, med fältet `testlage` som backenden lagt till (TESTLAGE.md § 2.3). */
type MedTestlage = { testlage?: boolean | null };

// ---------------------------------------------------------------------------
// Adressen
// ---------------------------------------------------------------------------

/** Kundsidans flikar (`?flik=`), i den ordning de står. */
export const FLIKAR = ["agentprofil", "uppgifter", "underlag", "flytt"] as const;
export type Kundflik = (typeof FLIKAR)[number];

/** Fliken ur adressen. Okänt eller saknat värde: Agentprofil och tillägg, som dagens förstasida. */
export const flikUr = (v: string | null | undefined): Kundflik => (FLIKAR.includes(v as Kundflik) ? (v as Kundflik) : "agentprofil");

export type Agent = "support" | "leads";

/**
 * Agenten ur adressen (`?agent=`). Dagens två sidor har olika standard: profilen visar
 * Kundtjänst (AD-041), insynen Iris (AD-070: allt annat än `support` är leads).
 */
export function agentUr(flik: Kundflik, v: string | null | undefined): Agent {
  if (flik === "underlag") return v === "support" ? "support" : "leads";
  return v === "leads" ? "leads" : "support";
}

// ---------------------------------------------------------------------------
// Provperioden (AD-035, AD-036), i Stockholmstid som dagens Kundtabell
// ---------------------------------------------------------------------------

/** Dagens datum i Europe/Stockholm som ÅÅÅÅ-MM-DD. Servern och webbläsaren räknar samma dygn. */
export function idagIStockholm(nu: Date): string {
  return new Intl.DateTimeFormat("sv-SE", { timeZone: "Europe/Stockholm" }).format(nu);
}

/** Dagar kvar av provperioden. Negativt = slut. */
export function trialDagar(trialSlut: string, idag: string): number {
  return Math.round((Date.parse(trialSlut.slice(0, 10)) - Date.parse(idag)) / 86_400_000);
}

export type Provperiodslage =
  | { slag: "ingen" }
  | { slag: "slut"; datum: string; dagar: number }
  | { slag: "sista" }
  | { slag: "dagar"; dagar: number; snart: boolean }
  | { slag: "veckor"; veckor: number };

/**
 * Provperiodens läge för en kund: signerat avtal eller inget slutdatum ger inget läge
 * (cellen visar ett streck), passerat ger slutdatumet, i dag är sista dagen, högst 14
 * dagar räknas i dagar (högst 7 är snart) och fler i hela veckor.
 */
export function provperiod(rad: Pick<TenantRow, "avtal_signerat" | "trial_slut">, idag: string): Provperiodslage {
  if (rad.avtal_signerat || !rad.trial_slut) return { slag: "ingen" };
  const dagar = trialDagar(rad.trial_slut, idag);
  if (dagar < 0) return { slag: "slut", datum: rad.trial_slut.slice(0, 10), dagar };
  if (dagar === 0) return { slag: "sista" };
  if (dagar > 14) return { slag: "veckor", veckor: Math.round(dagar / 7) };
  return { slag: "dagar", dagar, snart: dagar <= 7 };
}

/** Märkets ton i panelen Provperioder: röd högst 7 dagar, gul högst 14, grön annars, neutral slutad. */
export function provperiodston(dagar: number): "red" | "yellow" | "green" | "neutral" {
  if (dagar < 0) return "neutral";
  if (dagar <= 7) return "red";
  if (dagar <= 14) return "yellow";
  return "green";
}

/**
 * Panelen Provperioder (AD-036): kunder utan avtal vars provperiod löper eller slutade
 * för högst 28 dagar sedan. Löpande först, den som slutar först överst; sedan de
 * slutade, den senast slutade först. Testarbetsytor räknas inte.
 */
export function provperioder<R extends Pick<TenantRow, "slug" | "avtal_signerat" | "trial_slut"> & MedTestlage>(rader: readonly R[], idag: string): R[] {
  return rader
    .filter((k) => !iTestlage(k) && !k.avtal_signerat && k.trial_slut && trialDagar(k.trial_slut, idag) >= -28)
    .sort((x, y) => {
      const dx = trialDagar(x.trial_slut as string, idag);
      const dy = trialDagar(y.trial_slut as string, idag);
      if (dx < 0 !== dy < 0) return dx < 0 ? 1 : -1;
      return dx < 0 ? dy - dx : dx - dy;
    });
}

// ---------------------------------------------------------------------------
// Nyckeltal och fördelning (AD-031, AD-033)
// ---------------------------------------------------------------------------

export type Kundtal = { kunder: number; medAvtal: number; iTrial: number; trialSnart: number; trialSlut: number };

/** Kundbasens tal. Testarbetsytor räknas aldrig (AD-031). */
export function kundtal(rader: readonly (Pick<TenantRow, "slug" | "avtal_signerat" | "trial_slut"> & MedTestlage)[], idag: string): Kundtal {
  const riktiga = rader.filter((k) => !iTestlage(k));
  const utanAvtal = riktiga.filter((k) => !k.avtal_signerat && k.trial_slut);
  const iTrial = utanAvtal.filter((k) => trialDagar(k.trial_slut as string, idag) >= 0);
  return {
    kunder: riktiga.length,
    medAvtal: riktiga.filter((k) => k.avtal_signerat).length,
    iTrial: iTrial.length,
    trialSnart: iTrial.filter((k) => trialDagar(k.trial_slut as string, idag) <= 7).length,
    trialSlut: utanAvtal.length - iTrial.length
  };
}

export type Kontolage = "aktiv" | "pausad" | "avstangd" | "testyta";

/** Kontoläget (AD-033): testarbetsytan för sig, annars `status`, och utan status härlett ur `active`. */
export function kontolage(rad: Pick<TenantRow, "slug" | "status" | "active"> & MedTestlage): Kontolage {
  if (iTestlage(rad)) return "testyta";
  return rad.status ?? (rad.active === false ? "avstangd" : "aktiv");
}

/** Antal kunder per kontoläge, i ringens ordning. */
export function kontolagen(rader: readonly (Pick<TenantRow, "slug" | "status" | "active"> & MedTestlage)[]): Record<Kontolage, number> {
  const ut: Record<Kontolage, number> = { aktiv: 0, pausad: 0, avstangd: 0, testyta: 0 };
  for (const r of rader) ut[kontolage(r)] += 1;
  return ut;
}

// ---------------------------------------------------------------------------
// Listan (AD-034) och bläddringen (AD-060)
// ---------------------------------------------------------------------------

/** Namnordning efter språket: svensk kollation lägger å ä ö sist, engelsk gör det inte. */
export function iNamnordning<R extends { name: string }>(rader: readonly R[], locale: "sv" | "en"): R[] {
  return [...rader].sort((x, y) => x.name.localeCompare(y.name, locale));
}

/** Sökningen i vyraden: på namn och slug, utan hänsyn till skiftläge. */
export function sokKunder<R extends { name: string; slug?: string | null }>(rader: readonly R[], q: string): R[] {
  const s = q.trim().toLocaleLowerCase("sv");
  if (!s) return [...rader];
  return rader.filter((r) => r.name.toLocaleLowerCase("sv").includes(s) || (r.slug ?? "").toLocaleLowerCase("sv").includes(s));
}

/**
 * Förra och nästa kund i kundlistans ordning: namnet i läsarens språks kollation, samma
 * sortering som listan (AD-060). `position` är -1 när kunden inte står i listan.
 */
export function bladdring<R extends { id: string; name: string }>(rader: readonly R[], id: string, locale: "sv" | "en" = "sv"): { forra: R | null; nasta: R | null; position: number; antal: number } {
  const alla = iNamnordning(rader, locale);
  const position = alla.findIndex((t) => String(t.id) === id);
  return {
    forra: position > 0 ? alla[position - 1] : null,
    nasta: position >= 0 && position < alla.length - 1 ? alla[position + 1] : null,
    position,
    antal: alla.length
  };
}

// ---------------------------------------------------------------------------
// Uppgifter och kontakter (AD-061 till AD-066)
// ---------------------------------------------------------------------------

/** Kundregistrets fält i formulärets ordning, med backendens tak (`admin_kunddata.py`, AD-062). */
export const KUNDDATAFALT = [
  { nyckel: "orgnr", typ: "text", max: 20 },
  { nyckel: "telefon", typ: "text", max: 40 },
  { nyckel: "faktureringsmejl", typ: "text", max: 320 },
  { nyckel: "kund_sedan", typ: "datum", max: 10 },
  { nyckel: "faktureringsadress", typ: "text", max: 500 },
  { nyckel: "foretagsadress", typ: "text", max: 500 },
  { nyckel: "policy_url", typ: "text", max: 500 },
  { nyckel: "avtal_signerat", typ: "datum", max: 10 }
] as const;
export type Kunddatanyckel = (typeof KUNDDATAFALT)[number]["nyckel"];

/** Kontaktpersonernas tak (AD-066). */
export const KONTAKTTAK = { namn: 200, roll: 200, mejl: 320, telefon: 40 } as const;

/**
 * Det som skickas när kunduppgifterna sparas: bara ändrade fält (tom sträng nollställer),
 * och avtalsgrinden bara om den bytt läge. `null`: inget är ändrat ("Inget ändrat").
 */
export function andradeKunduppgifter(
  varden: Readonly<Record<string, string>>,
  utgangslage: Readonly<Record<string, string>>,
  kraverAvtal: boolean,
  kraverAvtalFran: boolean
): (Partial<Record<Kunddatanyckel, string>> & { kraver_avtal?: boolean }) | null {
  const ut: Partial<Record<Kunddatanyckel, string>> & { kraver_avtal?: boolean } = {};
  for (const { nyckel } of KUNDDATAFALT) {
    if ((varden[nyckel] ?? "") !== (utgangslage[nyckel] ?? "")) ut[nyckel] = varden[nyckel] ?? "";
  }
  if (kraverAvtal !== kraverAvtalFran) ut.kraver_avtal = kraverAvtal;
  return Object.keys(ut).length ? ut : null;
}

/**
 * Är kundens trafik stoppad (AD-063, AD-064): grinden på och inget sparat avtalsdatum.
 * Räknas ur det backenden senast svarade, aldrig ur rutan i formuläret.
 */
export function trafikStoppad(kunddata: { tenant: { kraver_avtal?: boolean }; falt: Record<string, { varde: string | null } | undefined> }): boolean {
  return Boolean(kunddata.tenant.kraver_avtal) && !kunddata.falt.avtal_signerat?.varde;
}

// ---------------------------------------------------------------------------
// Underlag och flöde (AD-070 till AD-076)
// ---------------------------------------------------------------------------

/** Körningstyperna per agent som går att lägga över kartan (dagens insynssida). */
export const KORNINGSTYPER: Record<Agent, readonly string[]> = {
  leads: ["leads_research", "leads_outreach", "leads_svar", "leads_followup"],
  support: ["support"]
};

export type Korningsval = { id: string; agent_type: string; created_at: string; prospect_id: string | null; etikett: string };

/**
 * Etiketten i körningsväljaren: researchens bolagssammanfattning, utkastets text eller
 * supportens indata, på en rad och högst 140 tecken.
 */
export function korningsetikett(run: { input?: string | null; output?: string | null; agent_type: string }): string {
  let text = run.agent_type === "support" ? (run.input ?? "") : (run.output ?? run.input ?? "");
  try {
    const tolkat = JSON.parse(text) as { company_summary?: string } | null;
    if (tolkat && typeof tolkat === "object" && typeof tolkat.company_summary === "string") text = tolkat.company_summary;
  } catch {
    /* inte JSON */
  }
  return text.replace(/\s+/g, " ").trim().slice(0, 140);
}

/** Kundens 40 senaste körningar av vald agents typer, utan spåren (de hämtas när en körning väljs). */
export function korningsval(
  runs: readonly { id: string; agent_type: string; created_at: string; prospect_id?: string | null; input?: string | null; output?: string | null }[],
  agent: Agent
): Korningsval[] {
  const typer = KORNINGSTYPER[agent];
  return runs
    .filter((r) => typer.includes(r.agent_type))
    .slice(0, 40)
    .map((r) => ({ id: r.id, agent_type: r.agent_type, created_at: r.created_at, prospect_id: r.prospect_id ?? null, etikett: korningsetikett(r) }));
}

/** En leads-körning med prospekt hämtar hela bolagets kedja; allt annat körningens stegspår (AD-072). */
export function hamtarKedja(val: Pick<Korningsval, "prospect_id" | "agent_type">, agent: Agent): boolean {
  return Boolean(val.prospect_id) && agent === "leads" && (val.agent_type === "leads_research" || val.agent_type === "leads_outreach");
}

export type Utfall = "kord" | "slappt" | "falld" | "stoppad" | "hoppad" | "ej_nadd" | "okant";

/**
 * Nodernas utfall för den valda körningen: kedjans egna utfall, eller för ett stegspår
 * de steg av körningens typ som finns i spåret (kördes) och de som saknas (hoppades över).
 */
export function noderUtfall(
  noder: readonly { typ: string; id: string; agent_type?: string; skill?: string }[],
  kedjenoder: readonly { id: string; utfall: Utfall }[] | null,
  korning: { agent_type: string; step_log: readonly { skill?: string }[] } | null
): Record<string, Utfall> {
  const ut: Record<string, Utfall> = {};
  for (const n of kedjenoder ?? []) ut[n.id] = n.utfall;
  if (korning) {
    const korda = new Set(korning.step_log.map((p) => p.skill).filter(Boolean));
    for (const n of noder) {
      if (n.typ === "steg" && n.agent_type === korning.agent_type) ut[n.id] = korda.has(n.skill) ? "kord" : "hoppad";
    }
  }
  return ut;
}

/** Proportionerna i lagerstapeln: varje lagers andel av summan, minst en synlig rand. */
export function stapeldelar(lager: readonly { tecken: number }[], bredd: number, minst = 2): { x: number; w: number }[] {
  const summa = lager.reduce((s, l) => s + Math.max(0, l.tecken), 0) || 1;
  let x = 0;
  return lager.map((l) => {
    const w = Math.max(minst, (Math.max(0, l.tecken) / summa) * bredd);
    const del = { x, w };
    x += w;
    return del;
  });
}

// ---------------------------------------------------------------------------
// Flytt till main (AD-053)
// ---------------------------------------------------------------------------

/** Antal ändrade rader i synkens senaste försök (`senaste_antal` per tabell och åtgärd). */
export function summaAntal(antal: Record<string, Record<string, number>> | null | undefined): number {
  if (!antal) return 0;
  return Object.values(antal).reduce((s, per) => s + Object.values(per ?? {}).reduce((t, n) => t + (Number(n) || 0), 0), 0);
}

export type Synkutfall = { slag: "ok" } | { slag: "hoppade"; antal: number } | { slag: "avbruten"; skal: string } | { slag: "fel"; skal: string } | { slag: "annat"; text: string };

/** Synkens senaste utfall: `ok`, `hoppade:<n>`, `avbruten: <skäl>` eller `fel: <typ>`. */
export function tolkaSynkutfall(utfall: string): Synkutfall {
  if (utfall === "ok") return { slag: "ok" };
  const hoppade = /^hoppade:(\d+)$/.exec(utfall);
  if (hoppade) return { slag: "hoppade", antal: Number(hoppade[1]) };
  if (utfall.startsWith("avbruten:")) return { slag: "avbruten", skal: utfall.slice("avbruten:".length).trim() };
  if (utfall.startsWith("fel:")) return { slag: "fel", skal: utfall.slice("fel:".length).trim() };
  return { slag: "annat", text: utfall };
}

/** Är synkens utfall gott: lyckad, eller inga rader hoppades över. */
export const synkutfallOk = (u: Synkutfall) => u.slag === "ok" || (u.slag === "hoppade" && u.antal === 0);

/** Hur länge sedan, i den enhet dagens flyttruta använder: minuter under två timmar, timmar under två dygn, annars dagar. */
export function sedan(min: number): { enhet: "min" | "timmar" | "dagar"; antal: number } {
  if (min < 120) return { enhet: "min", antal: min };
  if (min < 2880) return { enhet: "timmar", antal: Math.floor(min / 60) };
  return { enhet: "dagar", antal: Math.floor(min / 1440) };
}

/** Raderna som redan flyttats (`kandidater.flyttade`, resultat ok), per id, så att markeringen står kvar efter en omladdning. */
export function redanFlyttade(flyttade: readonly { ref_id: string; resultat: string }[]): Set<string> {
  return new Set(flyttade.filter((f) => f.resultat === "ok").map((f) => f.ref_id));
}

// ---------------------------------------------------------------------------
// Autopiloten per kund (tillägg E i docs/plan-buddy/00-INSTRUKTION.md)
// ---------------------------------------------------------------------------

type Tvasprakig = { sv: string; en: string };

/**
 * `pa` får körningar nu, `vantar` får dem när miljöns lås slås på, `av` får inga, `spegel` får
 * dem i main men inte i den här miljön (development), `okant` gick inte att läsa.
 */
export type Autopilotton = "pa" | "vantar" | "av" | "spegel" | "okant";

/**
 * Kolumnen Autopilot i Admin › Kunder: backendens läge (`autopilot.adminlage`) i ord. Ingen
 * regel avgörs här; ett svar utan fältet är okänt, aldrig av, så att listan inte säger att
 * en kund saknar körningar när den inte vet det.
 */
export function autopilotcell(ap: Autopilotrad | null | undefined): { ton: Autopilotton; text: Tvasprakig; under: Tvasprakig | null } {
  const n = ap?.leads_per_dag;
  const perDag: Tvasprakig | null = n == null ? null : { sv: `${n} per dag`, en: `${n} a day` };
  switch (ap?.lage) {
    case "pa":
      return { ton: "pa", text: { sv: "På", en: "On" }, under: perDag };
    case "avstangd":
      // Kort nog för tabellens kolumn: kunden har den på och väntar på miljöns lås.
      return { ton: "vantar", text: { sv: "Väntar", en: "Waiting" }, under: { sv: "av globalt", en: "off globally" } };
    case "testlage":
      return { ton: "av", text: { sv: "Testläge", en: "Test mode" }, under: { sv: "startar inget", en: "starts nothing" } };
    case "pausad":
      // Pausad eller avstängd (active = false): svepet läser bara aktiva kunder (granskningen
      // 2026-12-06). Samma ord som kundens märke Inaktiv.
      return { ton: "av", text: { sv: "Av", en: "Off" }, under: { sv: "inaktiv", en: "inactive" } };
    case "spegel":
      // Svepet startar inget i en spegel; main kör och synken för över körningarna.
      return { ton: "spegel", text: { sv: "Kör inte här", en: "Not run here" }, under: { sv: "körs i main", en: "in main" } };
    case "av":
      return { ton: "av", text: { sv: "Av", en: "Off" }, under: null };
    default:
      return { ton: "okant", text: { sv: "Okänt", en: "Unknown" }, under: null };
  }
}

/**
 * Mobilradens korta form, med förklaringen som desktopcellen bär (granskningen 2026-12-06:
 * "väntar" utan "av globalt" säger inget på pekskärm). Antalet per dag hör till tabellen.
 */
export function autopilotkort(ap: Autopilotrad | null | undefined): Tvasprakig {
  const c = autopilotcell(ap);
  const forklaring = c.ton === "pa" ? null : c.under;
  const del = (sprak: "sv" | "en") => `autopilot: ${c.text[sprak].toLowerCase()}${forklaring ? ` (${forklaring[sprak]})` : ""}`;
  return { sv: del("sv"), en: del("en") };
}

/**
 * Hur många kunder får körningar nu, och hur många när `LEADS_AUTOPILOT` är på (de som får
 * nu och de som väntar på låset). Okända räknas för sig, och i en spegel de som har den på
 * (de får sina körningar i main).
 */
export function autopilotsummering(rader: readonly { autopilot?: Autopilotrad | null }[]): { nu: number; narLasetSlasPa: number; okanda: number; spegel: number } {
  let nu = 0;
  let vantar = 0;
  let okanda = 0;
  let spegel = 0;
  for (const r of rader) {
    const ton = autopilotcell(r.autopilot).ton;
    if (ton === "pa") nu += 1;
    else if (ton === "vantar") vantar += 1;
    else if (ton === "spegel") spegel += 1;
    else if (ton === "okant") okanda += 1;
  }
  return { nu, narLasetSlasPa: nu + vantar, okanda, spegel };
}
