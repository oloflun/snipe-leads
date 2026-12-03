/**
 * Att göra (steg 5.10, `/crm/att-gora`, OV-060 till OV-079, KV-170): kön över det
 * som väntar på ett beslut från en människa, från alla agenter arbetsytan har.
 * Logiken utan gränssnitt, prövad i attgora.test.ts. Ren fil utan beroenden, så att
 * nodens testkörare läser den som den är.
 *
 * Beteendet är dagens `components/leads/AttGora.tsx` och köläget i
 * `components/snajp/Dashboard.tsx`. Inga egna rader eller ändpunkter för Att göra:
 * allt räknas ur köernas egna listor (OV-060), som backenden svarar dem
 * (`inbox.py:list_inbox`, `leads.py:list_review_queue`, `leads_suite.py:samtalsantal`,
 * `kvitton.py`). Inget här avgör något backenden avgör.
 *
 * Sekretess: inget fält ur webbplatsbedömningen läses eller förs vidare här.
 */

/** Text på båda språken (samma form som `Localized` i lib/i18n.tsx). */
export type Text = { sv: string; en: string };

/** De sju köerna, i viktordning: det som brådskar mest först (OV-060). */
export type Ko = "eskalerade" | "vantar" | "larm" | "leadsvar" | "utkast" | "samtal" | "kvitton";

/** Agenten en kö hör till, och produkten arbetsytan måste ha för att kön ska visas. */
export type Agent = "kundtjanst" | "leads" | "kvitton";

export const KOER: readonly { id: Ko; agent: Agent; produkt: "support" | "leads" | "bookkeeping"; namn: Text; text: Text; tom: Text }[] = [
  {
    id: "eskalerade",
    agent: "kundtjanst",
    produkt: "support",
    namn: { sv: "Eskalerat till dig", en: "Escalated to you" },
    text: { sv: "Ärenden supportagenten lämnat över till en människa.", en: "Cases the support agent handed over to a person." },
    tom: { sv: "Inga eskalerade ärenden.", en: "No escalated cases." }
  },
  {
    id: "vantar",
    agent: "kundtjanst",
    produkt: "support",
    namn: { sv: "Svar att godkänna", en: "Replies to approve" },
    text: { sv: "Supportagentens svar som väntar på ditt ja innan de skickas.", en: "The support agent's replies waiting for your yes before they are sent." },
    tom: { sv: "Inga svar väntar på godkännande.", en: "No replies are waiting for approval." }
  },
  {
    id: "larm",
    agent: "kundtjanst",
    produkt: "support",
    namn: { sv: "Larm", en: "Alerts" },
    text: { sv: "Avvisade utskick och systemfel. Likadana larm står som en rad.", en: "Rejected sends and system errors. Identical alerts show as one row." },
    tom: { sv: "Inga larm.", en: "No alerts." }
  },
  {
    id: "leadsvar",
    agent: "leads",
    produkt: "leads",
    namn: { sv: "Svar från leads", en: "Replies from leads" },
    text: { sv: "Mejl från leads som ingen bockat av än.", en: "Email from leads that nobody has ticked off yet." },
    tom: { sv: "Inga svar från leads väntar.", en: "No replies from leads are waiting." }
  },
  {
    id: "utkast",
    agent: "leads",
    produkt: "leads",
    namn: { sv: "Leadsutkast att godkänna", en: "Lead drafts to approve" },
    text: { sv: "Mejl Iris skrivit som väntar på ditt ja.", en: "Emails Iris has written that wait for your yes." },
    tom: { sv: "Inga utkast väntar.", en: "No drafts are waiting." }
  },
  {
    id: "samtal",
    agent: "leads",
    produkt: "leads",
    namn: { sv: "Samtal att ringa i dag", en: "Calls to make today" },
    text: { sv: "Återkopplingar och ringlistan, de som ska ringas i dag.", en: "Follow-up calls and the call list, those due today." },
    tom: { sv: "Inga samtal att ringa i dag.", en: "No calls to make today." }
  },
  {
    id: "kvitton",
    agent: "kvitton",
    produkt: "bookkeeping",
    namn: { sv: "Kvitton att granska", en: "Receipts to review" },
    text: { sv: "Underlag Kvittohanteraren vill att du tittar på.", en: "Documents the receipt manager wants you to look at." },
    tom: { sv: "Inga kvitton väntar på granskning.", en: "No receipts are waiting for review." }
  }
];

export const konamn = (ko: Ko): Text => KOER.find((k) => k.id === ko)?.namn ?? { sv: ko, en: ko };

/**
 * Köerna arbetsytan har, i viktordning. En kö visas bara om arbetsytan har
 * produkten (`products`, inte läget): Kvitton bara med `bookkeeping` (KV-170).
 * Rollen avgör inte vilka köer som syns, bara vad som får göras i raden.
 */
export function koerFor(products: readonly string[]): Ko[] {
  return KOER.filter((k) => products.includes(k.produkt)).map((k) => k.id);
}

/** Kundtjänstens köer läses ur inkorgen med sin status (inbox.py:list_inbox). */
export const INKORGSSTATUS: Partial<Record<Ko, string>> = { eskalerade: "escalated", vantar: "awaiting_approval", larm: "att_hantera" };

/**
 * Vägen varje kö läses genom, under proxyn (`/api/snajp-support`). Inget `limit` på
 * kundtjänstens köer, som i dag: backendens standard 50 gäller (OV-066). Leadsinkorgen
 * läser de 200 senaste och bockningen filtreras här (OV-071). Kvittona ett år bakåt
 * (OV-074), med datumen i användarens lokala tid.
 */
export function kovag(ko: Ko, idag: Date = new Date()): string {
  const s = INKORGSSTATUS[ko];
  if (s) return `/inbox?status=${s}`;
  if (ko === "leadsvar") return "/inbox?klass=lead&limit=200";
  if (ko === "utkast") return "/leads/queue";
  if (ko === "samtal") return "/leads/samtal/antal";
  return `/kvitton?fran=${lokaltDatum(new Date(idag.getTime() - 365 * DYGN))}&till=${lokaltDatum(idag)}`;
}

function lokaltDatum(d: Date): string {
  return `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, "0")}-${String(d.getDate()).padStart(2, "0")}`;
}

// ---------------------------------------------------------------------------
// Svarens form (det kön läser ur dem)
// ---------------------------------------------------------------------------

export type Inkorgsrad = {
  id: string;
  from_email: string;
  from_name?: string | null;
  subject?: string | null;
  received_at: string;
  status: string;
  hanterad_at?: string | null;
  is_test?: boolean;
  draft?: { id: string; content: string; status: string } | null;
  /** Brevlådans läge när mejlet hämtades (SU-018, processor.py): öppnat men obesvarat, eller redan besvarat därifrån. */
  last_i_brevladan?: boolean;
  besvarat_i_brevladan?: boolean;
};

export type Utkastpost = {
  id: string;
  company_name?: string | null;
  prospect_email?: string | null;
  subject?: string | null;
  brodtext?: string | null;
  body?: string | null;
  /** Signaturen och den lagstadgade foten som läggs till sist (signatur.dela_utkast). */
  svans?: string | null;
  created_at?: string | null;
  scheduled_at?: string | null;
};

export type Kvittopost = {
  id: string;
  datum?: string | null;
  motpart?: string | null;
  filnamn?: string | null;
  brutto?: string | number | null;
  valuta?: string | null;
  status?: string | null;
  kategorietikett?: string | null;
};

// ---------------------------------------------------------------------------
// Raderna
// ---------------------------------------------------------------------------

/** En rad i en kö, i samma form för varje kö. `ids` är alla mejl raden står för (en larmgrupp). */
export type Korad = {
  id: string;
  ko: Ko;
  rubrik: string;
  /** Avsändare eller mottagare. */
  vem: string | null;
  /** Ankomsten (ISO), eller null när kön inte bär någon (kvitton bär kvittots datum). */
  tid: string | null;
  hanterad: boolean;
  ids: string[];
  /**
   * Mejlen i raden som väntar på någon, med sin ankomst: de som inte bockats av. Det är
   * de som räknas i köns tal, ringen och åldershinkarna (en larmgrupp en gång per mejl).
   */
  oppna: { id: string; tid: string | null }[];
  /** Likadana larm i raden (×N). */
  antal: number;
  /**
   * Svarsutkastet som väntar (kundtjänst) eller Iris utkast: det som skickas. `svans` är
   * signaturen och foten som läggs till i ett Iris-utkast (kundtjänstens svar har ingen).
   */
  utkast: { id: string; text: string; mottagare: string | null; amne: string | null; svans: string | null } | null;
  /** Brevlådans läge (SU-018): `oppnat` = öppnat men obesvarat, en kollega kan vara på väg att svara därifrån. */
  brevlada: "oppnat" | "besvarat" | null;
  test: boolean;
  /** Kvittots belopp och kategori. */
  kvitto?: { datum: string | null; kategori: string | null; brutto: number | null; valuta: string };
};

const amne = (s: string | null | undefined) => s || "";

/**
 * Kundtjänstens rader. Larmen med samma ämne (exakt samma ämnesrad, tomt ämne räknas
 * som ett ämne) blir en rad, den senaste, med alla larmen i `ids` (OV-068, SU-042).
 */
export function inkorgsrader(ko: Ko, emails: readonly Inkorgsrad[]): Korad[] {
  const rad = (m: Inkorgsrad, ids: string[]): Korad => {
    const mejlen = ids.map((id) => emails.find((e) => e.id === id)).filter((e): e is Inkorgsrad => e != null);
    return {
      id: m.id,
      ko,
      rubrik: m.subject || "",
      vem: m.from_name || m.from_email || null,
      tid: m.received_at || null,
      hanterad: mejlen.every((e) => Boolean(e.hanterad_at)),
      ids,
      oppna: mejlen.filter((e) => !e.hanterad_at).map((e) => ({ id: e.id, tid: e.received_at || null })),
      antal: ids.length,
      utkast:
        m.draft && m.draft.status === "pending"
          ? { id: m.draft.id, text: m.draft.content ?? "", mottagare: m.from_email || null, amne: m.subject ?? null, svans: null }
          : null,
      brevlada: m.besvarat_i_brevladan ? "besvarat" : m.last_i_brevladan ? "oppnat" : null,
      test: Boolean(m.is_test)
    };
  };
  if (ko === "leadsvar") return emails.filter((e) => !e.hanterad_at).map((m) => rad(m, [m.id]));
  if (ko !== "larm") return emails.map((m) => rad(m, [m.id]));
  const grupper = new Map<string, Inkorgsrad[]>();
  for (const m of emails) grupper.set(amne(m.subject), [...(grupper.get(amne(m.subject)) ?? []), m]);
  return [...grupper.values()].map((g) => {
    const senaste = g.reduce((a, b) => ((b.received_at ?? "") > (a.received_at ?? "") ? b : a));
    return rad(senaste, g.map((m) => m.id));
  });
}

/** Iris utkast i granskningskön; tiden är när utkastet skrevs, annars när det är schemalagt (OV-072). */
export function utkastrader(items: readonly Utkastpost[]): Korad[] {
  return items.map((k) => ({
    id: k.id,
    ko: "utkast" as const,
    rubrik: k.company_name || k.prospect_email || "",
    vem: k.prospect_email ?? null,
    tid: k.created_at ?? k.scheduled_at ?? null,
    hanterad: false,
    ids: [k.id],
    oppna: [{ id: k.id, tid: k.created_at ?? k.scheduled_at ?? null }],
    antal: 1,
    utkast: { id: k.id, text: (k.brodtext ?? k.body ?? "").trim(), mottagare: k.prospect_email ?? null, amne: k.subject ?? null, svans: k.svans ?? null },
    brevlada: null,
    test: false
  }));
}

/** Kvitton att granska: status annan än `klar` (samma regel som Kvitton › Översikt, OV-074). Ingen ankomsttid. */
export function kvittorader(kvitton: readonly Kvittopost[]): Korad[] {
  return kvitton
    .filter((k) => k.status !== "klar")
    .map((k) => {
      const n = Number(k.brutto);
      return {
        id: k.id,
        ko: "kvitton" as const,
        rubrik: k.motpart || k.filnamn || "",
        vem: null,
        tid: null,
        hanterad: false,
        ids: [k.id],
        oppna: [{ id: k.id, tid: null }],
        antal: 1,
        utkast: null,
        brevlada: null,
        test: false,
        kvitto: { datum: k.datum ?? null, kategori: k.kategorietikett ?? null, brutto: k.brutto != null && k.brutto !== "" && !Number.isNaN(n) ? n : null, valuta: k.valuta || "SEK" }
      };
    });
}

/** Samtal att ringa i dag: summan av återkopplingen och ringlistan (OV-073). Bara antal, ingen tid. */
export function samtalsantal(s: { aterkoppling?: number; ring?: number } | null | undefined): number {
  return Math.max(0, Number(s?.aterkoppling ?? 0) || 0) + Math.max(0, Number(s?.ring ?? 0) || 0);
}

/**
 * Ordningen i en kö: det som inte bockats av först, och inom det det som väntat
 * längst först. Kvittona har ingen ankomst och står i backendens ordning.
 */
export function ordna(rader: readonly Korad[]): Korad[] {
  return rader
    .map((r, i) => ({ r, i }))
    .sort((a, b) => {
      if (a.r.hanterad !== b.r.hanterad) return a.r.hanterad ? 1 : -1;
      const ta = a.r.tid ? Date.parse(a.r.tid) : NaN;
      const tb = b.r.tid ? Date.parse(b.r.tid) : NaN;
      if (!Number.isNaN(ta) && !Number.isNaN(tb) && ta !== tb) return ta - tb;
      return a.i - b.i;
    })
    .map((x) => x.r);
}

// ---------------------------------------------------------------------------
// Räkningen
// ---------------------------------------------------------------------------

/**
 * En kös läge: antalet, ankomsttiderna (en per mejl som väntar) och om svaret nådde
 * sitt tak (`fler`: det finns fler än kön fick se). `null` = inte läst än, eller gick
 * inte att läsa.
 */
export type Kolage = { antal: number; tider: number[]; fler?: boolean } | null;

/**
 * Hur många en kö räknar: de mejl som väntar på någon (`oppna`). Ett avbockat mejl
 * väntar inte på någon, och räknas inte, i någon kö (OV-069: raden står kvar,
 * nedtonad, men talet, ringen, hinkarna och tomläget räknar den som klar). Det gäller
 * också mejl backenden själv bockat av, som de som redan besvarats från brevlådan
 * (processor.py lägger dem i Att hantera med `hanterad=True`). Larmen räknas per mejl,
 * inte per grupp (OV-068), och tiderna likaså, så att hinkarna och ringen räknar samma
 * sak. Leadsinkorgen räknar bara de ohanterade (OV-071), och raderna är redan bara dem.
 */
export function kolage(ko: Ko, rader: readonly Korad[], antal?: number, fler = false): Kolage {
  if (ko === "samtal") return { antal: antal ?? 0, tider: [], fler };
  const oppna = rader.flatMap((r) => r.oppna);
  // Kvittona bär kvittots datum, inte ankomsten: ingen tid i hinkarna.
  const tider = ko === "kvitton" ? [] : oppna.map((o) => (o.tid ? Date.parse(o.tid) : NaN)).filter((t) => !Number.isNaN(t));
  return { antal: oppna.length, tider, fler };
}

/**
 * Taket på varje kös läsning: kundtjänstens köer läses med backendens standard (50,
 * inbox.py:list_inbox), leadssvaren bland de 200 senaste och Iris utkast högst 200
 * (leads.py:list_review_queue). Når svaret taket finns det fler än kön ser.
 */
export const LASTAK: Partial<Record<Ko, number>> = { eskalerade: 50, vantar: 50, larm: 50, leadsvar: 200, utkast: 200 };

/** Nådde svaret sitt tak (antalet poster i svaret, före filtreringen)? */
export function nadde(ko: Ko, antalISvaret: number): boolean {
  const t = LASTAK[ko];
  return t != null && antalISvaret >= t;
}

/** Ett antal som det står i rubriken och ringen: "50+" när svaret nådde taket. */
export function antalText(antal: number, fler: boolean | undefined, tal: (n: number) => string = String): string {
  return `${tal(antal)}${fler ? "+" : ""}`;
}

/** Bär någon kö fler än den fick se (då bär totalen plustecknet). */
export function totalFler(lage: Partial<Record<Ko, Kolage>>, koer: readonly Ko[]): boolean {
  return koer.some((k) => Boolean(lage[k]?.fler));
}

/**
 * Totalen över köerna. Okänt (null) tills varje kö svarat, och okänt om någon kö
 * inte gick att läsa: ett okänt antal räknas aldrig som noll (fynd 2026-11-09: ett
 * api-avbrott visade "Inget väntar på dig" med grön bock). Det gäller också
 * kundtjänstens köer, som dagens Att göra räknade som noll vid fel (OV-063).
 */
export function total(lage: Partial<Record<Ko, Kolage>>, koer: readonly Ko[]): number | null {
  let s = 0;
  for (const k of koer) {
    const l = lage[k];
    if (l == null) return null;
    s += l.antal;
  }
  return s;
}

/** Summan av det som är känt: talet på menyposten, som inte ska försvinna för att en kö föll. */
export function kandSumma(lage: Partial<Record<Ko, Kolage>>, koer: readonly Ko[]): number {
  return koer.reduce((s, k) => s + (lage[k]?.antal ?? 0), 0);
}

/** Den äldsta ankomsten över alla köer med tid, eller null. */
export function aldsta(lage: Partial<Record<Ko, Kolage>>, koer: readonly Ko[]): number | null {
  const t = koer.flatMap((k) => lage[k]?.tider ?? []);
  return t.length ? Math.min(...t) : null;
}

const TIMME = 3_600_000;
const DYGN = 24 * TIMME;

/** Åldershinkarna (OV-065), i fast ordning från lugn till brådskande. */
export const HINKAR: readonly { id: "timme" | "dygn" | "tre" | "mer"; namn: Text; tak: number }[] = [
  { id: "timme", namn: { sv: "Under en timme", en: "Under an hour" }, tak: TIMME },
  { id: "dygn", namn: { sv: "1 till 24 timmar", en: "1 to 24 hours" }, tak: DYGN },
  { id: "tre", namn: { sv: "1 till 3 dygn", en: "1 to 3 days" }, tak: 3 * DYGN },
  { id: "mer", namn: { sv: "Mer än 3 dygn", en: "More than 3 days" }, tak: Infinity }
];

/** Hur många ankomster som hamnar i varje hink, med andelen i hela procent. En tid i framtiden räknas som nyss. */
export function hinkar(tider: readonly number[], nu: number): { id: string; namn: Text; antal: number; andel: number }[] {
  const antal = HINKAR.map(() => 0);
  for (const t of tider) {
    const alder = Math.max(0, nu - t);
    const i = HINKAR.findIndex((h) => alder < h.tak);
    antal[i === -1 ? HINKAR.length - 1 : i] += 1;
  }
  return HINKAR.map((h, i) => ({ id: h.id, namn: h.namn, antal: antal[i], andel: tider.length ? Math.round((antal[i] / tider.length) * 100) : 0 }));
}

// ---------------------------------------------------------------------------
// Åtgärderna i raden
// ---------------------------------------------------------------------------

/** Det som går att göra direkt i en rad. Allt annat görs i den befintliga vyn raden leder till. */
export type Handling = "godkann" | "taover" | "hanterad" | "ohanterad";

/**
 * Vilka åtgärder en rad har (dagens köläge: godkänn, ta över och bocka av).
 * - Svar att godkänna: Godkänn och skicka, och Ta över, bara när utkastet väntar (OV-067, OV-078).
 * - Eskalerat och Larm: bocka av, eller ångra en avbockning (OV-069). En larmgrupp bockas av hel.
 * - Svar från leads: bocka av; raden lämnar då kön (OV-071).
 * - Leadsutkast: Godkänn och skicka, genom samma väg som Utkast.
 * - Samtal och Kvitton: inga; samtalet registreras under Samtal, kvittot granskas i Kvitton (KV-170).
 */
export function radhandlingar(r: Korad): Handling[] {
  switch (r.ko) {
    case "vantar":
      // Ett utkast som inte går att skicka (tom text) har ingen Godkänn i raden, bara länken med skälet.
      return r.utkast ? (godkannSparr(r) ? ["taover"] : ["godkann", "taover"]) : [];
    case "eskalerade":
    case "larm":
      return [r.hanterad ? "ohanterad" : "hanterad"];
    case "leadsvar":
      return ["hanterad"];
    case "utkast":
      return godkannSparr(r) ? [] : ["godkann"];
    default:
      return [];
  }
}

/** Gränserna utkastredigeraren håller före varje godkännande (Utkastredigerare.tsx: `provaFalt`, AMNE_MAX). */
export const AMNE_MAX = 200;

/**
 * Varför ett utkast inte får godkännas härifrån, eller `null` när det får det. Samma
 * prövning som utkastredigeraren gör före varje godkännande: en tom text går aldrig ut,
 * och ett Iris-utkast kräver en ämnesrad på högst 200 tecken. Kundtjänstens svar går i
 * kundens tråd och har ingen ämnesrad att pröva. Raden visar då länken till posten
 * med skälet i stället för Godkänn och skicka.
 */
export function godkannSparr(r: Korad): Text | null {
  if (!r.utkast) return null;
  const iris = r.ko === "utkast";
  if (!r.utkast.text.trim()) {
    return iris
      ? { sv: "Utkastet har ingen text. Öppna det och skriv texten innan det godkänns.", en: "The draft has no text. Open it and write the text before it is approved." }
      : { sv: "Svaret har ingen text. Öppna ärendet och skriv svaret innan det godkänns.", en: "The reply has no text. Open the case and write the reply before it is approved." };
  }
  if (iris) {
    const a = (r.utkast.amne ?? "").trim();
    if (!a) return { sv: "Utkastet har ingen ämnesrad. Öppna det och skriv en innan det godkänns.", en: "The draft has no subject line. Open it and write one before it is approved." };
    if (a.length > AMNE_MAX) {
      return { sv: `Ämnesraden är längre än ${AMNE_MAX} tecken. Öppna utkastet och korta den.`, en: `The subject line is longer than ${AMNE_MAX} characters. Open the draft and shorten it.` };
    }
  }
  return null;
}

/** Ämnesraden på kundtjänstens svar, som backenden sätter den (sender.py:_svarsamne). */
export function svarsamne(amne: string | null | undefined): string {
  const t = (amne ?? "").trim();
  if (!t) return "Re: ert ärende";
  return t.toLowerCase().startsWith("re:") ? t : `Re: ${t}`;
}

/**
 * Är utkastet som lästes om precis före sändningen samma som det bekräftelsen visade?
 * - `samma`: samma utkast med samma mottagare, ämne, text och svans; det får skickas.
 * - `andrad`: samma utkast, men något i det som går ut har ändrats; inget skickas, och
 *   bekräftelsen visar den nya texten.
 * - `borta`: utkastet väntar inte längre (godkänt, avvisat, övertaget eller borta).
 * - `okand`: utkastet syns inte, men listan nådde sitt tak (`full`), så det kan stå
 *   längre bak; inget skickas härifrån.
 */
export function jamforUtkast(visad: Korad, nu: Korad | null, full = false): "samma" | "andrad" | "borta" | "okand" {
  if (!visad.utkast) return "borta";
  if (!nu) return full ? "okand" : "borta";
  if (!nu.utkast || nu.utkast.id !== visad.utkast.id) return "borta";
  const a = visad.utkast;
  const b = nu.utkast;
  const lika = a.text === b.text && (a.amne ?? "") === (b.amne ?? "") && (a.svans ?? "") === (b.svans ?? "") && (a.mottagare ?? "") === (b.mottagare ?? "");
  return lika ? "samma" : "andrad";
}

/** Det som hände med ett godkännande, i samma ord som Utkast och Ärenden. */
export type Godkannutfall = {
  lage: "skickat" | "koat" | "stoppat" | "redan" | "borta" | "ejskickat" | "okant";
  text: Text;
  ton: "ok" | "varning" | "fel";
  /** Raden har lämnat kön, eller står inte längre som väntande (skickad, köad, redan hanterad, borta). */
  klar: boolean;
  /** Ett nytt försök är säkert utan att läsa om posten först (inget gick ut). */
  igen: boolean;
};

const REDAN: Text = {
  sv: "Utkastet var redan hanterat, troligen från en annan flik eller av en kollega. Ingenting skickades härifrån nu.",
  en: "The draft had already been handled, probably from another tab or by a colleague. Nothing was sent from here now."
};

/**
 * Utfallet av `POST /leads/queue/{id}/approve` (scheduler.skicka_godkant), i samma
 * ord som Iris › Utkast (UtkastVy.tsx: godkannEtt): `sent` skickat, `requeued`
 * godkänt och köat till sändfönstret, `blocked`, `awaiting_review` och `sandfel`
 * inte skickat med skälet, `redan_hanterad` redan hanterat någon annanstans. Ett
 * köat eller stoppat mejl kallas aldrig skickat.
 */
export function irisutfall(s: { utfall?: string; besked?: string; skal?: string | null } | null, mottagare: string): Godkannutfall {
  const u = s?.utfall;
  if (u === "sent") return { lage: "skickat", text: { sv: `Skickat till ${mottagare}.`, en: `Sent to ${mottagare}.` }, ton: "ok", klar: true, igen: false };
  if (u === "requeued") {
    return {
      lage: "koat",
      text: {
        sv: `Godkänt. Mejlet till ${mottagare} skickas i tur och ordning från kön (vardagar från 08:00).`,
        en: `Approved. The email to ${mottagare} goes out in turn from the queue (weekdays from 08:00).`
      },
      ton: "ok",
      klar: true,
      igen: false
    };
  }
  if (u === "redan_hanterad") return { lage: "redan", text: REDAN, ton: "varning", klar: true, igen: false };
  // Stoppat av en sändspärr, behöver granskas eller sändfel: utkastet står kvar, med skälet (skalUr i lib/crm/iris/utkast.ts).
  const skal = s?.skal || s?.besked?.split(": ").slice(1).join(": ") || "";
  return {
    lage: "stoppat",
    text: skal ? { sv: `Inte skickat: ${skal}`, en: `Not sent: ${skal}` } : { sv: "Inte skickat.", en: "Not sent." },
    ton: "varning",
    klar: false,
    igen: false
  };
}

/** Utfallet av ett lyckat `POST /drafts/{id}/approve` (drafts.py: sändningen sker före statusen). */
export function svarsutfall(mottagare: string): Godkannutfall {
  return {
    lage: "skickat",
    text: { sv: `Svaret är skickat till ${mottagare}. Ärendet är besvarat och stängt.`, en: `The reply is sent to ${mottagare}. The case is answered and closed.` },
    ton: "ok",
    klar: true,
    igen: false
  };
}

/**
 * Ett godkännande som föll. `fel` är backendens svar (status och mening), eller `null`
 * när inget svar kom (nätet föll): då är det okänt om mejlet gick ut.
 * - 409 "Utkastet är redan …" (drafts.py): redan hanterat någon annanstans.
 * - 404: utkastet finns inte längre.
 * - 409 annars (en begränsad mottagare): ett beslut, inte skickat; samma svar igen.
 * - 502 med backendens mening (drafts.py: SandningsFel före varje statusskrivning):
 *   inte skickat, och ett nytt försök är säkert.
 * - Ett 5xx utan backendens mening (proxyn eller nätet gav upp), varje 5xx på Iris
 *   väg (den svarar sina stopp med 200), eller inget svar: okänt. Posten läses om
 *   innan ett nytt försök släpps.
 * - Övriga 4xx: avvisat innan något skickades.
 */
export function godkannFel(ko: Ko, fel: { status: number; text: Text } | null): Godkannutfall {
  const iris = ko === "utkast";
  const utanMening = (t: Text) => /HTTP \d{3}/.test(t.sv);
  if (!fel || (fel.status >= 500 && (iris || fel.status !== 502 || utanMening(fel.text)))) {
    return {
      lage: "okant",
      text: {
        sv: `Svaret från servern kom inte fram, så det är okänt om ${iris ? "mejlet" : "svaret"} gick ut.`,
        en: `The server's answer did not come through, so it is unknown whether the ${iris ? "email" : "reply"} went out.`
      },
      ton: "fel",
      klar: false,
      igen: false
    };
  }
  if (fel.status === 409 && /^Utkastet är redan/.test(fel.text.sv)) return { lage: "redan", text: REDAN, ton: "varning", klar: true, igen: false };
  if (fel.status === 404) {
    return { lage: "borta", text: { sv: "Utkastet finns inte längre. Ingenting skickades.", en: "The draft no longer exists. Nothing was sent." }, ton: "varning", klar: true, igen: false };
  }
  if (fel.status === 409) return { lage: "stoppat", text: { sv: `Inte skickat: ${fel.text.sv}`, en: `Not sent: ${fel.text.en}` }, ton: "varning", klar: false, igen: false };
  return { lage: "ejskickat", text: { sv: `Inget skickades. ${fel.text.sv}`, en: `Nothing was sent. ${fel.text.en}` }, ton: "fel", klar: false, igen: true };
}

/**
 * Hur långt en larmgrupp kom när den bockades av eller ångrades mejl för mejl och ett
 * anrop föll: "2 av 5 larm bockades av, sedan föll det: …". `klara` är de som gick igenom.
 */
export function halvGrupp(h: "hanterad" | "ohanterad", klara: number, totalt: number, fel: Text): Text {
  if (h === "hanterad") {
    return { sv: `${klara} av ${totalt} larm bockades av, sedan föll det: ${fel.sv}`, en: `${klara} of ${totalt} alerts were ticked off, then it failed: ${fel.en}` };
  }
  return { sv: `${klara} av ${totalt} larm ångrades, sedan föll det: ${fel.sv}`, en: `${klara} of ${totalt} alerts were undone, then it failed: ${fel.en}` };
}

/**
 * Hur en åtgärd är stängd (kit.tsx: `useSkrivratt`). Godkänn och skicka är ett
 * utskick: stängt under ett kundbesök (`skicka`), och proxyn stoppar det också
 * (`UTSKICK_VAGAR`). Ta över och bocka av ändrar kundens riktiga inkorg, som inte
 * har något testläge: stängda under ett kundbesök (`stangt`). Läsrollen gör inget.
 */
export const SKRIVLAGE: Record<Handling, "skicka" | "stangt"> = { godkann: "skicka", taover: "stangt", hanterad: "stangt", ohanterad: "stangt" };

/** Får åtgärden göras i läget, och skälet när inte (samma ordning som `useSkrivratt`). */
export function far(h: Handling, l: { lasare: boolean; besok: boolean }): { far: boolean; skal: "lasroll" | "besok" | null } {
  if (l.lasare) return { far: false, skal: "lasroll" };
  // Båda lägena är stängda under ett kundbesök; `skicka` säger det med förklaringen för mejl.
  if (l.besok && (SKRIVLAGE[h] === "skicka" || SKRIVLAGE[h] === "stangt")) return { far: false, skal: "besok" };
  return { far: true, skal: null };
}

/** Vägarna en åtgärd anropar, under proxyn. En larmgrupp bockas av ett mejl i taget. */
export function handlingsvagar(r: Korad, h: Handling): { vag: string; kropp: string }[] {
  const id = encodeURIComponent;
  if (h === "godkann") {
    if (!r.utkast) return [];
    // Kundtjänsten: utan `edited_content`, texten skickas som agenten skrev den (godkannKropp ger {} för oändrad text).
    return r.ko === "utkast" ? [{ vag: `/leads/queue/${id(r.utkast.id)}/approve`, kropp: "" }] : [{ vag: `/drafts/${id(r.utkast.id)}/approve`, kropp: "{}" }];
  }
  if (h === "taover") return [{ vag: `/inbox/${id(r.id)}/takeover`, kropp: "" }];
  return r.ids.map((m) => ({ vag: `/inbox/${id(m)}/hanterad`, kropp: JSON.stringify({ hanterad: h === "hanterad" }) }));
}

/** Leder åtgärden till ett utskick (ett mejl går ut). */
export const arUtskick = (h: Handling) => h === "godkann";

/**
 * Vart raden leder: den befintliga vyn med posten öppen, under samma rot (`bas`),
 * så att förhandsvisningen och demon fungerar. Kundtjänstens ärenden öppnas med
 * köns status vald, så att ärendet står i listan bredvid. Kvitton har ingen vy i
 * CRM:et; deras länk är dagens sida och finns bara i appen (`bas` är `/crm`).
 */
export function detaljvag(r: Korad, bas: string): string | null {
  const id = encodeURIComponent(r.id);
  const status = INKORGSSTATUS[r.ko];
  if (status) return `${bas}/kundtjanst/arenden?status=${status}&arende=${id}`;
  if (r.ko === "leadsvar") return `${bas}/iris/konversationer?mejl=${id}`;
  if (r.ko === "utkast") return `${bas}/iris/utkast?utkast=${id}`;
  if (r.ko === "samtal") return `${bas}/iris/samtal`;
  return null;
}

/**
 * Vart köns egen länk leder (hela kön i sin vy). Kvittona (steg 5.13) leder till CRM:ets
 * kvittolista med urvalet Att granska och samma år bakåt som kön läser (`kovag`). Den
 * publika demon har inga kvitton (produkten är vilande) och får ingen länk.
 */
export function kolank(ko: Ko, bas: string, idag: Date = new Date()): string | null {
  const status = INKORGSSTATUS[ko];
  if (status) return `${bas}/kundtjanst/arenden?status=${status}`;
  if (ko === "leadsvar") return `${bas}/iris/konversationer?vy=inkommande`;
  if (ko === "utkast") return `${bas}/iris/utkast`;
  if (ko === "samtal") return `${bas}/iris/samtal`;
  // Också en produkts demo (`/demo/bara-leads`, lib/demo/produkt.ts).
  if (bas === "/demo" || bas.startsWith("/demo/")) return null;
  return `${bas}/kvitton/underlag?urval=granska&fran=${lokaltDatum(new Date(idag.getTime() - 365 * DYGN))}&till=${lokaltDatum(idag)}`;
}
