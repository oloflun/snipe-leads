/**
 * Kundtjänstens ärenden (steg 5.7, `/dashboard/support/arenden`): logiken utan
 * gränssnitt, prövad i arenden.test.ts. Ren fil utan beroenden, så att nodens
 * testkörare läser den som den är.
 *
 * Beteendet är dagens inkorg (`components/snajp/Dashboard.tsx` i lägena
 * `arenden`, `testmail` och `ej_relaterat`), raderna SU-003 till SU-041.
 * Svarets form är backendens (`snajp-support/app/api/inbox.py`, `drafts.py`).
 * Inget här avgör något backenden avgör: vyn visar det backenden svarar.
 */

/** Text på båda språken (samma form som `Localized` i lib/i18n.tsx). */
export type Text = { sv: string; en: string };

export type Arendevy = "arenden" | "testmail" | "dolda";

export type StatusTon = "neutral" | "ockra" | "mossa" | "fara";

// ---------------------------------------------------------------------------
// Svarets form (inbox.py, storage._email_summary och get_email)
// ---------------------------------------------------------------------------

export type Klassning = {
  category: string;
  priority?: string | null;
  sentiment?: number | null;
  confidence: number;
  escalate: boolean;
  escalation_reason?: string | null;
  reasoning?: string | null;
  kb_sources?: { title: string; similarity?: number }[];
  offertforfragan?: boolean;
  utbildningsintresse?: boolean;
};

export type Supportutkast = {
  id: string;
  content: string;
  status: "pending" | "approved" | "rejected" | "auto_sent" | string;
  auto?: boolean;
  confidence: number;
};

export type Arende = {
  id: string;
  from_email: string;
  from_name: string | null;
  subject: string | null;
  body_text?: string | null;
  received_at: string;
  status: string;
  classification: Klassning | null;
  draft: Supportutkast | null;
  has_image?: boolean;
  attachment_count?: number;
  is_test?: boolean;
  hanterad_at?: string | null;
  klass?: string | null;
  klass_kalla?: string | null;
  last_i_brevladan?: boolean;
  besvarat_i_brevladan?: boolean;
};

export type Beslut = { event: string; detail?: Record<string, unknown> | null; created_at: string };

export type Arendedetalj = Arende & {
  attachments?: { id: string; filename: string; content_type: string; data_url: string | null; is_image: boolean }[];
  decisions?: Beslut[];
};

export type Inkorgssvar = {
  emails?: Arende[];
  category_counts?: Record<string, number>;
  status_counts?: Record<string, number>;
  visar_test_i_arenden?: boolean;
};

/** Provsorteringens förslag (`POST /inbox/sortera`). */
export type Forslag = {
  email_id: string;
  nuvarande: string | null;
  klass: string;
  kalla: string;
  jev: { klass: string; konfidens: number } | null;
  hoppad?: boolean;
};

// ---------------------------------------------------------------------------
// Statusar och fack
// ---------------------------------------------------------------------------

/** Statusarna i dagens ordning (SU-011), med prickens ton. */
export const STATUSAR: { v: string; namn: Text; ton: StatusTon }[] = [
  { v: "new", namn: { sv: "Ny", en: "New" }, ton: "neutral" },
  { v: "processing", namn: { sv: "Bearbetas", en: "Processing" }, ton: "neutral" },
  { v: "awaiting_approval", namn: { sv: "Väntar på godkännande", en: "Awaiting approval" }, ton: "ockra" },
  { v: "auto_sent", namn: { sv: "Autosvar skickat", en: "Auto-reply sent" }, ton: "mossa" },
  { v: "sent", namn: { sv: "Besvarat", en: "Answered" }, ton: "mossa" },
  { v: "escalated", namn: { sv: "Eskalerat", en: "Escalated" }, ton: "fara" },
  { v: "failed", namn: { sv: "Fel", en: "Error" }, ton: "fara" },
  { v: "rejected", namn: { sv: "Utkast avvisat", en: "Draft rejected" }, ton: "neutral" },
  { v: "taken_over", namn: { sv: "Manuellt övertaget", en: "Taken over manually" }, ton: "neutral" },
  { v: "att_hantera", namn: { sv: "Att hantera", en: "To handle" }, ton: "ockra" }
];

/**
 * Klassningens egna statusar (migration 084): ett mejl i Dolda står som Dold, inte som Ny.
 * De är inga val i statusfiltret, där Dolda inte har något filter (SU-006).
 */
const KLASSTATUSAR: { v: string; namn: Text; ton: StatusTon }[] = [
  { v: "ej_relaterat", namn: { sv: "Dold", en: "Hidden" }, ton: "neutral" },
  { v: "lead", namn: { sv: "Lead", en: "Lead" }, ton: "neutral" }
];

/** En okänd status visas som Ny, som i dag. */
export function statusFor(status: string): { v: string; namn: Text; ton: StatusTon } {
  return STATUSAR.find((s) => s.v === status) ?? KLASSTATUSAR.find((s) => s.v === status) ?? STATUSAR[0];
}

/** Backendens fack (snajp-support/app/config.py: CATEGORIES), i dagens ordning. */
export const FACK: { v: string; namn: Text }[] = [
  { v: "teknisk_support", namn: { sv: "Teknisk support", en: "Technical support" } },
  { v: "garanti", namn: { sv: "Garanti", en: "Warranty" } },
  { v: "leverans", namn: { sv: "Leverans och frakt", en: "Delivery and shipping" } },
  { v: "utbildning", namn: { sv: "Utbildning och användarstöd", en: "Training and user help" } },
  { v: "retur_reklamation", namn: { sv: "Reklamation och retur", en: "Complaints and returns" } },
  { v: "betalning", namn: { sv: "Betalning och faktura", en: "Payment and invoices" } },
  { v: "orderstatus", namn: { sv: "Orderstatus", en: "Order status" } },
  { v: "ovrigt", namn: { sv: "Övrigt", en: "Other" } }
];

/** Fackets namn. Kundens egna fack (ur reglerna) står som de heter, med versal först (SU-056). */
export function fackNamn(id: string): Text {
  const kant = FACK.find((f) => f.v === id);
  if (kant) return kant.namn;
  const namn = id.replace(/_/g, " ");
  const versal = namn.charAt(0).toUpperCase() + namn.slice(1);
  return { sv: versal, en: versal };
}

/** Klassen visas bara när den avviker från support, eller när förbedömningen avgjorde (SU-010). */
export const KLASSER: Record<string, Text> = {
  support: { sv: "Support", en: "Support" },
  lead: { sv: "Lead", en: "Lead" },
  ej_relaterat: { sv: "Ej relaterat", en: "Unrelated" },
  // Migration 177 (planen 2026-12-04, del C): en leverantör skriver om kundens eget konto.
  // Mejlet står i Att hantera utan utkast, och skälet syns på raden.
  kontomejl: { sv: "Rör ert konto hos en leverantör", en: "About your account with a supplier" }
};

/** Vem som avgjorde klassen. `jev` är klassningsmodellen, som heter Förbedömning för kunden. */
export const KLASSKALLOR: Record<string, Text> = {
  regel: { sv: "regel", en: "rule" },
  jev: { sv: "förbedömning", en: "pre-assessment" },
  syfte: { sv: "brevlådans syfte", en: "mailbox purpose" },
  standard: { sv: "standard", en: "default" },
  manuell: { sv: "manuellt", en: "manual" }
};

/** Klassen och källan för metaraden, eller null när den inte ska visas. */
export function klassrad(rad: Pick<Arende, "klass" | "klass_kalla">): { klass: Text; kalla: Text | null } | null {
  if (!rad.klass || !KLASSER[rad.klass]) return null;
  if (rad.klass === "support" && rad.klass_kalla !== "jev") return null;
  return { klass: KLASSER[rad.klass], kalla: rad.klass_kalla ? (KLASSKALLOR[rad.klass_kalla] ?? null) : null };
}

// ---------------------------------------------------------------------------
// Vyerna, frågan och filtren
// ---------------------------------------------------------------------------

/** Testmail finns bara när backenden svarat att testmailen INTE står bland Ärenden (SU-003). */
export function vyer(visarTest: boolean | null): Arendevy[] {
  return visarTest === false ? ["arenden", "testmail", "dolda"] : ["arenden", "dolda"];
}

/** Högst så många rader, backendens standard (SU-010). */
export const GRANS = 50;
/** Sökningen går till servern så här länge efter sista tangenten (SU-012). */
export const SOK_MS = 300;

/** `GET /inbox` för vyn och filtren. Dolda har inget statusfilter (SU-006). */
export function inkorgsfraga(vy: Arendevy, f: { q?: string | null; status?: string | null; fack?: string | null }, limit = GRANS): string {
  const p = new URLSearchParams();
  p.set("limit", String(limit));
  const q = (f.q ?? "").trim();
  if (q) p.set("q", q);
  if (f.status && vy !== "dolda") p.set("status", f.status);
  if (f.fack) p.set("category", f.fack);
  if (vy === "testmail") p.set("is_test", "true");
  if (vy === "dolda") p.set("klass", "ej_relaterat");
  return `/inbox?${p.toString()}`;
}

/**
 * Facken med antal (SU-014): Alla först, sedan bara fack som har ärenden plus
 * det valda, i backendens ordning, och kundens egna fack sist. Antalen är
 * backendens `category_counts`, räknade på den hämtade listan.
 */
export function fackval(counts: Record<string, number>, totalt: number, vald: string | null): { v: string | null; namn: Text; antal: number }[] {
  const kanda = FACK.filter((f) => (counts[f.v] ?? 0) > 0 || f.v === vald).map((f) => ({ v: f.v as string | null, namn: f.namn, antal: counts[f.v] ?? 0 }));
  const egna = Object.keys(counts)
    .filter((k) => !FACK.some((f) => f.v === k) && ((counts[k] ?? 0) > 0 || k === vald))
    .map((k) => ({ v: k as string | null, namn: fackNamn(k), antal: counts[k] ?? 0 }));
  if (vald && !FACK.some((f) => f.v === vald) && !(vald in counts)) egna.push({ v: vald, namn: fackNamn(vald), antal: 0 });
  return [{ v: null, namn: { sv: "Alla fack", en: "All categories" }, antal: totalt }, ...kanda, ...egna];
}

/** "n väntar på dig · n eskalerade" (SU-016), räknat på den hämtade listan. */
export function summering(rader: readonly { status: string }[]): { vantar: number; eskalerade: number } {
  return {
    vantar: rader.filter((r) => r.status === "awaiting_approval").length,
    eskalerade: rader.filter((r) => r.status === "escalated").length
  };
}

/** Bara ohanterade (SU-015): på klienten, ingen serverresa. */
export function synligaRader<T extends { hanterad_at?: string | null }>(rader: readonly T[], baraOhanterade: boolean): T[] {
  return baraOhanterade ? rader.filter((r) => !r.hanterad_at) : [...rader];
}

/** Ett mejl pipelinen inte släppt än (ny eller under bearbetning). */
export const iPipelinen = (r: { status: string }) => r.status === "new" || r.status === "processing";

/**
 * Agenten läser mejlet just nu (SU-011, SU-036): det saknar klassning, pipelinen
 * håller det, OCH vyn pollar efter en handling som faktiskt startar bearbetning
 * (testmail, synk), som `bearbetas` i dagens Dashboard.tsx.
 *
 * Utan fönstret lovas ingenting: inget i backenden kör ett mejl i `new` igen av
 * sig självt (`process_email` anropas bara av testmailen, synken, ingest och
 * `processa-om`), och ett mejl som avtalsgrinden eller budgeten stoppat står
 * som `new` utan klassning. Det är Ny, inte "Agenten läser" (SU-168).
 */
export function lasesNu(r: { status: string; classification?: unknown }, bearbetar: boolean): boolean {
  return bearbetar && !r.classification && iPipelinen(r);
}

/** Efter testmail eller synk läses listan om åtta gånger med växande mellanrum (SU-036). */
export function pollschema(varv = 8): number[] {
  return Array.from({ length: varv }, (_, i) => 1500 + i * 1000);
}

// ---------------------------------------------------------------------------
// Provsorteringen (SU-030, SU-031)
// ---------------------------------------------------------------------------

/** Ett oklassat mejl (från före 084) går redan supportvägen: support är inget byte för det. */
export const byterKlass = (f: Pick<Forslag, "klass" | "nuvarande">) => f.klass !== (f.nuvarande ?? "support");

/** Förslagen som Tillämpa skriver: de som byter klass, utom mejl pipelinen inte släppt (backenden hoppar över dem). */
export function forslagAttTillampa(forslag: readonly Forslag[], rader: readonly { id: string; status: string }[]): Forslag[] {
  const halls = new Set(rader.filter(iPipelinen).map((r) => r.id));
  return forslag.filter((f) => byterKlass(f) && !halls.has(f.email_id));
}

/** Provsorteringen tar högst så många synliga mejl (backendens tak). */
export const PROVSORTERA_TAK = 25;

// ---------------------------------------------------------------------------
// Verktygen och ärendets handlingar
// ---------------------------------------------------------------------------

/**
 * Vilka verktyg vyn visar (SU-033 till SU-038, SU-045).
 *
 * - **Sandlådan:** ingen riktig inkorg är kopplad och testmailen visas här
 *   (fliken Testmail, eller Ärenden hos ett test- och demokonto). Hämta testmail
 *   finns då, och Uppdatera hämtar nya testmail. Med en kopplad inkorg läser
 *   Uppdatera bara om listan: påhittade mejl bland en kunds riktiga ärenden
 *   vore att förstöra inkorgen.
 * - Synka finns bara när någon inkorg kan synkas, Koppla inkorg bara när ingen
 *   är kopplad. Medan det inte är känt (`null`) lovas ingenting.
 * - Dolda är en läsvy: ingen sandlåda, ingen provsortering, inga regler.
 * - Demon döljer synk, koppla, regler och provsortering.
 */
export function verktyg(l: { vy: Arendevy; inkorgKopplad: boolean | null; visarTest: boolean | null; demo: boolean; antal: number }) {
  const lasvy = l.vy === "dolda";
  const sandlada = !lasvy && l.inkorgKopplad === false && (l.vy === "testmail" || l.visarTest === true);
  return {
    hamtaTestmail: sandlada,
    uppdateraHamtar: sandlada,
    synka: !l.demo && l.inkorgKopplad === true,
    koppla: !l.demo && l.inkorgKopplad === false,
    provsortera: !l.demo && !lasvy && l.antal > 0,
    regler: !l.demo && !lasvy
  };
}

/** Mejlet är sorterat bort (Dolda): klassen eller statusen säger det. */
export const arDold = (m: { status: string; klass?: string | null }) => m.klass === "ej_relaterat" || m.status === "ej_relaterat";

/**
 * Ärendets handlingar i detaljen (SU-021 till SU-029, SU-043). De följer MEJLET,
 * aldrig den valda vyn: ett ärende med väntande utkast som står öppet när man
 * byter till Dolda ska inte få "Flytta till kundtjänst" (backenden satte då
 * status `new` på ett mejl med ett väntande utkast).
 *
 * - `tillbaka` (Flytta till kundtjänst, SU-028): bara ett dolt mejl.
 * - `befordra` (Flytta till ärenden, SU-027): bara ett testmejl.
 * - `dolj` (SU-029, `klassa {klass:"ej_relaterat"}`): ett supportärende som
 *   pipelinen släppt. Ett mejl i `new`/`processing` klassas strax av pipelinen,
 *   som då skriver över (samma skäl som provsorteringens `hoppad`).
 * - `forsokIgen` (SU-043, `processa-om`): ett mejl i Fel.
 */
export function handlingar(m: { status: string; is_test?: boolean; klass?: string | null; draft?: { status: string } | null }) {
  const granska = m.draft?.status === "pending";
  const dold = arDold(m);
  return {
    granska,
    // Ta över står bredvid Godkänn och Avvisa, som i dag: när ett utkast väntar.
    taOver: granska,
    hanterad: true,
    befordra: Boolean(m.is_test),
    tillbaka: dold,
    dolj: !dold && !iPipelinen(m) && m.status !== "lead" && m.klass !== "lead",
    forsokIgen: m.status === "failed"
  };
}

/**
 * Godkännandets kropp (SU-022): `edited_content` bara när texten ändrats, prövat
 * trimmat mot trimmat. Redigeraren lämnar texten trimmad; jämförd mot det
 * otrimmade utkastet loggades en oredigerad text som `edit` i granskningen.
 */
export function godkannKropp(text: string, original: string | null | undefined): { edited_content?: string } {
  const t = text.trim();
  return t !== (original ?? "").trim() ? { edited_content: t } : {};
}

/**
 * Utfallet av `POST /inbox/{id}/processa-om` (SU-043) i egna ord. Backenden kör
 * hela kedjan medan anropet väntar och svarar med `process_email`s `action`.
 * `lamnar`: mejlet står inte längre bland Ärenden (sorterat bort, ett lead,
 * till Att hantera). Backendens feltext är bara svensk och sägs inte.
 */
export function omkorningsutfall(s: { action?: string | null; error?: string | null } | null): { text: Text; ton: "ok" | "varning" | "fel"; lamnar: boolean } {
  switch (s?.action) {
    case "draft_created":
      return { text: { sv: "Agenten har läst mejlet igen och skrivit ett utkast. Det väntar på ditt ja.", en: "The agent has read the email again and written a draft. It waits for your yes." }, ton: "ok", lamnar: false };
    case "auto_sent":
      return { text: { sv: "Agenten har läst mejlet igen och svarat kunden.", en: "The agent has read the email again and replied to the customer." }, ton: "ok", lamnar: false };
    case "escalated":
      return { text: { sv: "Agenten har läst mejlet igen och lämnat det till en människa.", en: "The agent has read the email again and handed it to a person." }, ton: "varning", lamnar: false };
    case "ej_relaterat":
      return { text: { sv: "Mejlet sorterades bort när det kördes igen och ligger nu i Dolda.", en: "The email was sorted out when it ran again and is now in Hidden." }, ton: "varning", lamnar: true };
    case "lead":
      return { text: { sv: "Mejlet sorterades som ett lead när det kördes igen och ligger nu i leadsinkorgen.", en: "The email was sorted as a lead when it ran again and is now in the leads inbox." }, ton: "varning", lamnar: true };
    case "att_hantera":
      return { text: { sv: "Mejlet gick till Att hantera, där en människa läser det.", en: "The email went to To handle, where a person reads it." }, ton: "varning", lamnar: true };
    case "vantar_avtal":
      return { text: { sv: "Mejlet väntar fortfarande: avtalet är inte registrerat, så agenten får inte läsa det än.", en: "The email is still waiting: the agreement is not registered, so the agent may not read it yet." }, ton: "varning", lamnar: false };
    case "budget":
      return { text: { sv: "Mejlet väntar fortfarande: dygnsbudgeten för supportagenten är slut. Försök igen när den fyllts på.", en: "The email is still waiting: the daily budget of the support agent is used up. Try again when it has refilled." }, ton: "varning", lamnar: false };
    case "failed":
      return { text: { sv: "Bearbetningen föll igen. Försök om en stund, eller svara kunden från er egen brevlåda.", en: "Processing failed again. Try again in a while, or reply to the customer from your own mailbox." }, ton: "fel", lamnar: false };
    default:
      return { text: { sv: "Mejlet är kört igen.", en: "The email has run again." }, ton: "ok", lamnar: false };
  }
}

/** Utkastets rubrik efter status (SU-021). */
export function utkastrubrik(status: string): Text {
  if (status === "auto_sent") return { sv: "Autosvar, skickat", en: "Auto-reply, sent" };
  if (status === "approved") return { sv: "Skickat svar", en: "Sent reply" };
  if (status === "rejected") return { sv: "Avvisat utkast", en: "Rejected draft" };
  return { sv: "Utkast som väntar på godkännande", en: "Draft awaiting approval" };
}

/** Säkerhetens ton (SU-020): grön från 75 procent, ockra från 50, annars röd. */
export function konfidensTon(v: number): "mossa" | "ockra" | "fara" {
  return v >= 0.75 ? "mossa" : v >= 0.5 ? "ockra" : "fara";
}

/** Sentimentets ton (SU-020): röd under 0,3, grön över 0,6, annars ockra. */
export function sentimentTon(s: number): "mossa" | "ockra" | "fara" {
  return s < 0.3 ? "fara" : s > 0.6 ? "mossa" : "ockra";
}

/** Omskrivningens riktningar (SU-025, `POST /drafts/{id}/omformulera`). */
/**
 * Skriv om-valen i ett ärende. `beskrivning` är knappens tips och får inte lova mer än
 * `LAGEN` i snajp-support/app/email_pipeline/omformulering.py.
 */
export const RIKTNINGAR: { v: "forbattra" | "kortare" | "personligare"; namn: Text; beskrivning: Text }[] = [
  {
    v: "forbattra",
    namn: { sv: "Förbättra", en: "Improve" },
    beskrivning: { sv: "Gör svaret tydligare och mer konkret, utan att lägga till nya uppgifter.", en: "Makes the reply clearer and more concrete, without adding new facts." }
  },
  {
    v: "kortare",
    namn: { sv: "Kortare", en: "Shorter" },
    beskrivning: { sv: "Kortar svaret till ungefär hälften men behåller varje uppgift som besvarar kundens fråga.", en: "Cuts the reply to about half but keeps every fact that answers the customer's question." }
  },
  {
    v: "personligare",
    namn: { sv: "Mer personlig", en: "More personal" },
    beskrivning: { sv: "Gör tonen varmare, tilltalar kunden med förnamn och knyter an till kundens egna ord.", en: "Makes the tone warmer, addresses the customer by first name and ties in the customer's own words." }
  }
];

// ---------------------------------------------------------------------------
// Beslutsloggen (SU-039)
// ---------------------------------------------------------------------------

const HANDELSER: Record<string, Text> = {
  received: { sv: "Mejl mottaget", en: "Email received" },
  notis: { sv: "Larm från Snajp, flyttat till Att hantera", en: "Alert from Snajp, moved to To handle" },
  kontomejl: {
    sv: "Rör ert konto hos en leverantör: till Att hantera med hög prioritet, inget utkast",
    en: "About your account with a supplier: moved to To handle with high priority, no draft"
  },
  last_i_brevladan: {
    sv: "Öppnat i brevlådan men obesvarat: behandlas som vanligt, skickas aldrig automatiskt",
    en: "Opened in the mailbox but unanswered: handled as usual, never sent automatically"
  },
  besvarat_i_brevladan: {
    sv: "Redan besvarat från brevlådan: inget utkast, flyttat till Att hantera som hanterat",
    en: "Already answered from the mailbox: no draft, moved to To handle as handled"
  },
  classified: { sv: "Klassificerat", en: "Classified" },
  escalated: { sv: "Eskalerat till en människa", en: "Escalated to a person" },
  draft_created: { sv: "Utkast skapat", en: "Draft created" },
  auto_sent: { sv: "Autosvar skickat", en: "Auto-reply sent" },
  approved_and_sent: { sv: "Godkänt och skickat", en: "Approved and sent" },
  draft_rejected: { sv: "Utkast avvisat", en: "Draft rejected" },
  draft_omformulerad: { sv: "Utkast omformulerat", en: "Draft rephrased" },
  taken_over: { sv: "Manuellt övertaget", en: "Taken over manually" },
  failed: { sv: "Fel vid bearbetning", en: "Processing error" },
  rule_changed: { sv: "Regel ändrad", en: "Rule changed" },
  befordrad: { sv: "Flyttad till ärenden", en: "Moved to cases" },
  reprocessed: { sv: "Körd igen för hand", en: "Run again by hand" }
};

/** Händelsens namn. Okända händelser (klassning, omklassning, hanterad) visas med sitt rånamn, som i dag. */
export function handelse(event: string): Text {
  return HANDELSER[event] ?? { sv: event, en: event };
}

/** Händelsens ton i loggen: grön när något gick ut, röd vid fel och eskalering. */
export function handelseTon(event: string): "mossa" | "ockra" | "fara" | "bla" | "mineral" {
  if (event === "approved_and_sent" || event === "auto_sent" || event === "befordrad") return "mossa";
  if (event === "reprocessed") return "bla";
  if (event === "failed" || event === "escalated") return "fara";
  if (event === "draft_created" || event === "draft_omformulerad" || event === "last_i_brevladan") return "ockra";
  if (event === "received") return "bla";
  return "mineral";
}

/** Detaljfälten som läggs efter händelsen, i dagens ordning: reasoning, reason, why_not_auto, note. */
export function beslutsdetalj(detail: Record<string, unknown> | null | undefined): string[] {
  if (!detail) return [];
  return (["reasoning", "reason", "why_not_auto", "note"] as const)
    .map((k) => detail[k])
    .filter((v): v is string | number => (typeof v === "string" && v.trim() !== "") || typeof v === "number")
    .map(String);
}

// ---------------------------------------------------------------------------
// Beskeden efter synk och testmail (SU-033, SU-035)
// ---------------------------------------------------------------------------

/** `POST /inbox/sync`. `connected: false` är inget fel, det är ett svar: ingen inkorg är kopplad. */
export function synkutfall(s: { fetched?: number; connected?: boolean; processing?: boolean; error?: string | null } | null): {
  text: Text;
  fel: boolean;
  kopplad: boolean;
  bearbetar: boolean;
} {
  if (s?.connected === false) {
    // Läget är känt: vår egen text, på båda språken (backendens `error` är bara svensk).
    return {
      text: { sv: "Ingen inkorg är kopplad ännu. Koppla er brevlåda under Inställningar, Inkorgar.", en: "No mailbox is connected yet. Connect your mailbox under Settings, Mailboxes." },
      fel: false,
      kopplad: false,
      bearbetar: false
    };
  }
  if (s?.error) return { text: { sv: s.error, en: s.error }, fel: true, kopplad: true, bearbetar: Boolean(s.processing) };
  const n = s?.fetched ?? 0;
  const text: Text =
    n === 0
      ? { sv: "Synk klar: inga nya olästa mail i inkorgen.", en: "Sync done: no new unread email in the inbox." }
      : n === 1
        ? { sv: "1 nytt mail hämtat. Agenten sorterar och skriver utkast nu.", en: "1 new email fetched. The agent is sorting it and writing a draft now." }
        : { sv: `${n} nya mail hämtade. Agenten sorterar och skriver utkast nu.`, en: `${n} new emails fetched. The agent is sorting them and writing drafts now.` };
  return { text, fel: false, kopplad: true, bearbetar: Boolean(s?.processing) };
}

/** `POST /inbox/mock`. En tom kunskapsbas sägs ut: agenten eskalerar då allt, med flit. */
export function testmailutfall(s: { ingested?: number; kb_tom?: boolean; processing?: boolean } | null): { text: Text; varning: boolean; bearbetar: boolean } {
  const bearbetar = Boolean(s?.processing);
  if (s?.kb_tom) {
    return {
      text: {
        sv: "Testmailen är inlästa. Kunskapsbasen är tom, så agenten eskalerar allt tills ni lagt in något. Det är avsiktligt: den gissar aldrig.",
        en: "The test emails are loaded. The knowledge base is empty, so the agent escalates everything until you add something. That is on purpose: it never guesses."
      },
      varning: true,
      bearbetar
    };
  }
  const n = s?.ingested ?? 0;
  return {
    text:
      n === 1
        ? { sv: "1 nytt mail i inkorgen. Agenten sorterar och skriver utkast nu.", en: "1 new email in the inbox. The agent is sorting it and writing a draft now." }
        : { sv: `${n} nya mail i inkorgen. Agenten sorterar och skriver utkast nu.`, en: `${n} new emails in the inbox. The agent is sorting them and writing drafts now.` },
    varning: false,
    bearbetar
  };
}

// ---------------------------------------------------------------------------
// Beskeden till en omladdning, och urvalet i adressen
// ---------------------------------------------------------------------------

/** Ett besked i listans huvud. `pagar`: något pågår ("Hämtar testmail …"), inget utfall. */
export type Listbesked = { text: Text; ton: "ok" | "varning" | "fel"; pagar?: boolean };

/**
 * Det som sparas till en omladdning (SU-036): bara utfall. Ett "pågår"-besked
 * som stod kvar efter en omladdning vore ett grönt besked om något som inte
 * längre pågår; listan bär själva läget.
 */
export function beskedAttSpara<T extends Listbesked>(b: T | null): T | null {
  return b && !b.pagar ? b : null;
}

/** Vyn, statusen och facket ur adressen (`?vy=`, `?status=`, `?fack=`). Dolda har inget statusfilter. */
export function urvalUrAdress(p: { get(nyckel: string): string | null } | null): { vy: Arendevy; status: string; fack: string | null } {
  const v = p?.get("vy");
  const vy: Arendevy = v === "testmail" || v === "dolda" ? v : "arenden";
  const s = p?.get("status");
  const status = vy !== "dolda" && s && STATUSAR.some((x) => x.v === s) ? s : "alla";
  return { vy, status, fack: p?.get("fack") || null };
}

// ---------------------------------------------------------------------------
// Kölägena i Ärenden (SU-032 och SU-042): det dagens Att göra gör i lägena
// `eskalerade` och `att_hantera` (components/snajp/Dashboard.tsx), här under
// statusfiltret. Att göra som egen sida väntar på Antons beslut.
// ---------------------------------------------------------------------------

/** Bulklägets tak i backenden (`inbox.py:sortera`: `list_emails(..., limit=200)`). */
export const SORTERA_BORT_TAK = 200;

/**
 * Sortera bort utskick (SU-032, OV-079) syns bland Ärenden när statusfiltret står
 * på Eskalerat och det finns eskalerade mejl, aldrig i demon. Inte i Testmail eller
 * Dolda, och inte med ett fack, en sökning eller Bara ohanterade valt: bulkläget går
 * över ALLA eskalerade mejl (högst 200, också testmejl) oavsett urval, så knappen får
 * inte se ut att gälla en filtrerad lista.
 */
export function sorteraBortSyns(l: { vy: Arendevy; status: string; demo: boolean; antal: number; fack?: string | null; sok?: string; baraOhanterade?: boolean }): boolean {
  if (l.fack || (l.sok ?? "").trim() || l.baraOhanterade) return false;
  return !l.demo && l.vy === "arenden" && l.status === "escalated" && l.antal > 0;
}

/** `POST /inbox/sortera` i bulkläget (SorteraRequest): bara kodreglerna, utan förbedömningen, högst 200 mejl. */
export function sorteraBortKropp(): { status: "escalated"; tillampa: true } {
  return { status: "escalated", tillampa: true };
}

/**
 * Utfallet i egna ord: det som flyttades, räknat som i dag på förslag som inte är
 * support och inte hoppades över (pipelinen höll dem). Ett mejl en regel säger är
 * ett lead går till leadsinkorgen, inte till Dolda, och sägs för sig.
 */
export function sorteraBortUtfall(forslag: readonly Forslag[]): { text: Text; flyttade: number; taket: boolean } {
  const u = sorteraBortUtfallet(forslag);
  // Gick taket igenom kan fler finnas kvar: backenden läser bara de 200 senaste eskalerade.
  if (forslag.length < SORTERA_BORT_TAK) return { ...u, taket: false };
  return { text: { sv: `${u.text.sv} Fler eskalerade kan finnas kvar. Kör igen.`, en: `${u.text.en} More escalated emails may remain. Run it again.` }, flyttade: u.flyttade, taket: true };
}

function sorteraBortUtfallet(forslag: readonly Forslag[]): { text: Text; flyttade: number } {
  const flyttat = forslag.filter((f) => !f.hoppad && f.klass !== "support");
  const dolda = flyttat.filter((f) => f.klass === "ej_relaterat").length;
  const leads = flyttat.length - dolda;
  const mejl = (n: number): Text => (n === 1 ? { sv: "1 mejl flyttat", en: "1 email moved" } : { sv: `${n} mejl flyttade`, en: `${n} emails moved` });
  if (flyttat.length === 0) {
    return { text: { sv: "Inget mejl flyttades. De eskalerade ser ut som riktiga ärenden.", en: "No email was moved. The escalated ones look like real cases." }, flyttade: 0 };
  }
  if (leads === 0) {
    const m = mejl(dolda);
    return { text: { sv: `${m.sv} till Dolda.`, en: `${m.en} to Hidden.` }, flyttade: dolda };
  }
  if (dolda === 0) {
    const m = mejl(leads);
    return { text: { sv: `${m.sv} till leadsinkorgen.`, en: `${m.en} to the leads inbox.` }, flyttade: leads };
  }
  const m = mejl(dolda);
  return { text: { sv: `${m.sv} till Dolda, och ${leads} till leadsinkorgen.`, en: `${m.en} to Hidden, and ${leads} to the leads inbox.` }, flyttade: flyttat.length };
}

type Larm = { id: string; subject?: string | null; received_at?: string };

const amne = (r: { subject?: string | null }) => r.subject || "";

/**
 * Larm med samma ämne blir en rad (SU-042): den senaste som syns, med antalet i
 * hela gruppen, i den ordning grupperna har sitt senaste larm. `synliga` är det
 * listan visar (Bara ohanterade), `alla` det som räknas, som i dagens Att göra.
 */
export function grupperaLarm<T extends Larm>(synliga: readonly T[], alla: readonly Larm[]): { rad: T; antal: number }[] {
  const antal = new Map<string, number>();
  for (const r of alla) antal.set(amne(r), (antal.get(amne(r)) ?? 0) + 1);
  const senast = new Map<string, T>();
  for (const r of synliga) {
    const nu = senast.get(amne(r));
    if (!nu || (r.received_at ?? "") > (nu.received_at ?? "")) senast.set(amne(r), r);
  }
  return [...senast.values()]
    .sort((a, b) => (b.received_at ?? "").localeCompare(a.received_at ?? ""))
    .map((rad) => ({ rad, antal: Math.max(1, antal.get(amne(rad)) ?? 1) }));
}

/**
 * Gruppen ett öppnat larm hör till (SU-042): hur många larm den bär, vilket som är
 * det senaste, om det öppna är det, och vilken rad listan visar för gruppen (den
 * senaste som syns, som `grupperaLarm`). Raden markeras och får fokus tillbaka
 * också när ett äldre larm i gruppen står öppet. Står larmet inte i listan är det
 * en grupp om ett, sitt eget senaste.
 */
export function larmgrupp(id: string, synliga: readonly Larm[], alla: readonly Larm[]): { antal: number; senaste: string; arSenaste: boolean; rad: string | null } {
  const oppet = alla.find((r) => r.id === id) ?? synliga.find((r) => r.id === id);
  if (!oppet) return { antal: 1, senaste: id, arSenaste: true, rad: null };
  const senastAv = (rader: readonly Larm[]) =>
    rader.filter((r) => amne(r) === amne(oppet)).reduce<Larm | null>((nu, r) => (!nu || (r.received_at ?? "") > (nu.received_at ?? "") ? r : nu), null);
  const gruppen = alla.filter((r) => amne(r) === amne(oppet));
  const senaste = senastAv(alla)?.id ?? id;
  return { antal: Math.max(1, gruppen.length), senaste, arSenaste: senaste === id, rad: senastAv(synliga)?.id ?? null };
}

/** Hur många larm gruppen bär som ett öppnat larm hör till; 1 när det inte står i listan. */
export function gruppstorlek(id: string, alla: readonly Larm[]): number {
  const rad = alla.find((r) => r.id === id);
  if (!rad) return 1;
  return alla.filter((r) => amne(r) === amne(rad)).length;
}
