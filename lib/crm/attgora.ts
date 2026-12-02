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
};

export type Utkastpost = {
  id: string;
  company_name?: string | null;
  prospect_email?: string | null;
  subject?: string | null;
  brodtext?: string | null;
  body?: string | null;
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
  /** Likadana larm i raden (×N). */
  antal: number;
  /** Svarsutkastet som väntar (kundtjänst) eller Iris utkast: det som skickas. */
  utkast: { id: string; text: string; mottagare: string | null; amne: string | null } | null;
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
  const rad = (m: Inkorgsrad, ids: string[]): Korad => ({
    id: m.id,
    ko,
    rubrik: m.subject || "",
    vem: m.from_name || m.from_email || null,
    tid: m.received_at || null,
    hanterad: ids.every((id) => Boolean(emails.find((e) => e.id === id)?.hanterad_at)),
    ids,
    antal: ids.length,
    utkast: m.draft && m.draft.status === "pending" ? { id: m.draft.id, text: m.draft.content, mottagare: m.from_email || null, amne: m.subject ?? null } : null,
    test: Boolean(m.is_test)
  });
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
    antal: 1,
    utkast: { id: k.id, text: (k.brodtext ?? k.body ?? "").trim(), mottagare: k.prospect_email ?? null, amne: k.subject ?? null },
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
        antal: 1,
        utkast: null,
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

/** En kös läge: antalet och ankomsttiderna. `null` = inte läst än, eller gick inte att läsa. */
export type Kolage = { antal: number; tider: number[] } | null;

/**
 * Hur många en kö räknar. Kundtjänstens köer räknar alla rader i statusen, också de
 * avbockade (OV-069: avbockningen tar inte bort raden ur kön), och larmen räknar
 * varje larm, inte grupperna (OV-068). Leadsinkorgen räknar bara de ohanterade
 * (OV-071), och raderna är redan bara dem.
 */
export function kolage(ko: Ko, rader: readonly Korad[], antal?: number): Kolage {
  if (ko === "samtal") return { antal: antal ?? 0, tider: [] };
  const n = rader.reduce((s, r) => s + r.ids.length, 0);
  // Tiderna per mejl: en larmgrupp bär bara den senastes tid, så den räknas en gång per grupp.
  const tider = ko === "kvitton" ? [] : rader.map((r) => (r.tid ? Date.parse(r.tid) : NaN)).filter((t) => !Number.isNaN(t));
  return { antal: n, tider };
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
      return r.utkast ? ["godkann", "taover"] : [];
    case "eskalerade":
    case "larm":
      return [r.hanterad ? "ohanterad" : "hanterad"];
    case "leadsvar":
      return ["hanterad"];
    case "utkast":
      return ["godkann"];
    default:
      return [];
  }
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

/** Vart köns egen länk leder (hela kön i sin vy). */
export function kolank(ko: Ko, bas: string): string | null {
  const status = INKORGSSTATUS[ko];
  if (status) return `${bas}/kundtjanst/arenden?status=${status}`;
  if (ko === "leadsvar") return `${bas}/iris/konversationer?vy=inkommande`;
  if (ko === "utkast") return `${bas}/iris/utkast`;
  if (ko === "samtal") return `${bas}/iris/samtal`;
  return bas === "/crm" ? "/dashboard/kvitton" : null;
}

/** Utfallet av ett godkänt Iris-utkast (`/leads/queue/{id}/approve`: `utfall` sent, requeued eller ett stopp). */
export function utkastutfall(s: { utfall?: string; besked?: string; skal?: string | null } | null): { text: Text; ton: "ok" | "varning" } {
  if (s?.utfall === "sent") return { text: { sv: "Mejlet är godkänt och skickat.", en: "The email is approved and sent." }, ton: "ok" };
  if (s?.utfall === "requeued") {
    return { text: { sv: "Mejlet är godkänt och skickas i tur och ordning från kön (vardagar från 08:00).", en: "The email is approved and goes out in turn from the queue (weekdays from 08:00)." }, ton: "ok" };
  }
  const skal = s?.skal || s?.besked || s?.utfall || "";
  return {
    text: skal ? { sv: `Mejlet skickades inte: ${skal}`, en: `The email was not sent: ${skal}` } : { sv: "Mejlet skickades inte.", en: "The email was not sent." },
    ton: "varning"
  };
}
