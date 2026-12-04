"use client";

import {
  CheckCircle2,
  Image as ImageIcon,
  Inbox,
  Link2,
  Loader2,
  Mail,
  RefreshCw,
  Scissors,
  Search,
  Send,
  Settings2,
  ShieldAlert,
  Smile,
  Sparkles,
  UserRound,
  X
} from "lucide-react";
import Link from "next/link";
import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import { useArbetsvag } from "@/components/AppShell";
import { EjAktiverad, arEjAktiverad } from "@/components/EjAktiverad";
import { Badge, btnPrimary, btnSecondary, btnLiten, faltTatt } from "@/components/ui";
import { mejlaOss } from "@/components/marketing/copy";
import { createDemoSupportApi } from "@/lib/demo/support-inbox";
import { kroppsbesked, readJsonBody } from "@/lib/http/json";
import { useLocale, type Localized } from "@/lib/i18n";
import { useSmal } from "@/components/leads/smal";
import { cn } from "@/lib/utils";

type Classification = {
  category: string;
  priority: string;
  sentiment: number | null;
  confidence: number;
  escalate: boolean;
  escalation_reason?: string | null;
  reasoning?: string;
  kb_sources: { title: string; similarity: number }[];
  /** Pilotflaggorna (migration 071): mailet ber om pris/offert respektive
   * uttrycker utbildningsintresse. Oberoende av facket. */
  offertforfragan?: boolean;
  utbildningsintresse?: boolean;
};

type Draft = {
  id: string;
  content: string;
  status: "pending" | "approved" | "rejected" | "auto_sent";
  auto: boolean;
  confidence: number;
};

type EmailRow = {
  id: string;
  from_email: string;
  from_name: string | null;
  subject: string;
  body_text: string;
  received_at: string;
  status: string;
  classification: Classification | null;
  draft: Draft | null;
  has_image: boolean;
  attachment_count: number;
  is_test?: boolean;
  /** Manuell avbockning (migration 071). Null/undefined = ohanterad. */
  hanterad_at?: string | null;
  /** Klassningen (migration 084): support | lead | ej_relaterat, och vem som avgjorde. */
  klass?: string | null;
  klass_kalla?: string | null;
  /** Mejlet var läst på servern när Snajp hämtade det (migration 150): en
   *  människa har öppnat det i brevlådan. Det får utkast som vanligt men
   *  skickas aldrig av sig självt. */
  last_i_brevladan?: boolean;
  /** Mejlet var dessutom besvarat från brevlådan: inget utkast, avbockat. */
  besvarat_i_brevladan?: boolean;
};

type EmailDetail = EmailRow & {
  attachments: { id: string; filename: string; content_type: string; data_url: string | null; is_image: boolean }[];
  decisions: { event: string; detail: Record<string, unknown>; created_at: string }[];
};

// Måste spegla CATEGORIES i snajp-support/app/config.py. Backenden (som
// deployas från development) klassar numera i garanti och utbildning; utan
// dem här visades facken utan etikett i den här vyn.
/** Klassen (migration 084) visas bara när den avviker från support, eller när
 *  Jev avgjorde: då ska människan kunna se och rätta. */
const KLASS_ETIKETT: Record<string, Localized> = {
  lead: { sv: "Lead", en: "Lead" },
  ej_relaterat: { sv: "Ej relaterat", en: "Unrelated" },
  support: { sv: "Support", en: "Support" },
  kontomejl: { sv: "Rör ert konto hos en leverantör", en: "About your account with a supplier" }
};
const KLASS_KALLA_ETIKETT: Record<string, Localized> = {
  regel: { sv: "regel", en: "rule" },
  jev: { sv: "Jev", en: "Jev" },
  syfte: { sv: "brevlådans syfte", en: "mailbox purpose" },
  standard: { sv: "standard", en: "default" },
  manuell: { sv: "manuellt", en: "manual" }
};

/** Provsortera (POST /inbox/sortera): klassningens förslag, inte skrivet än. */
type Forslag = {
  email_id: string;
  nuvarande: string | null;
  klass: string;
  kalla: string;
  jev: { klass: string; konfidens: number } | null;
  hoppad?: boolean;
};

const CATEGORY_LABELS: Record<string, Localized> = {
  teknisk_support: { sv: "Teknisk support", en: "Technical support" },
  garanti: { sv: "Garanti", en: "Warranty" },
  leverans: { sv: "Leverans & frakt", en: "Delivery & shipping" },
  utbildning: { sv: "Utbildning & användarstöd", en: "Training & user help" },
  retur_reklamation: { sv: "Reklamation & retur", en: "Complaints & returns" },
  betalning: { sv: "Betalning & faktura", en: "Payment & invoices" },
  orderstatus: { sv: "Orderstatus", en: "Order status" },
  ovrigt: { sv: "Övrigt", en: "Other" }
};

const STATUS_META: Record<string, { label: Localized; tone: "neutral" | "good" | "warn" | "danger" }> = {
  new: { label: { sv: "Ny", en: "New" }, tone: "neutral" },
  processing: { label: { sv: "Bearbetas", en: "Processing" }, tone: "neutral" },
  awaiting_approval: { label: { sv: "Väntar på godkännande", en: "Awaiting approval" }, tone: "warn" },
  auto_sent: { label: { sv: "Autosvar skickat", en: "Auto-reply sent" }, tone: "good" },
  sent: { label: { sv: "Besvarat", en: "Answered" }, tone: "good" },
  escalated: { label: { sv: "Eskalerat", en: "Escalated" }, tone: "danger" },
  rejected: { label: { sv: "Utkast avvisat", en: "Draft rejected" }, tone: "neutral" },
  taken_over: { label: { sv: "Manuellt övertaget", en: "Taken over manually" }, tone: "neutral" },
  failed: { label: { sv: "Fel", en: "Error" }, tone: "danger" },
  // Eskaleringslarm och notiser från Snajp (migration 078). Egen flik,
  // aldrig ett utkast — se processor.ar_snajp_notis.
  att_hantera: { label: { sv: "Att hantera", en: "To handle" }, tone: "warn" }
};

const EVENT_LABELS: Record<string, Localized> = {
  received: { sv: "Mail mottaget", en: "Mail received" },
  notis: { sv: "Larm från Snajp, flyttat till Att hantera", en: "Alert from Snajp, moved to To handle" },
  last_i_brevladan: {
    sv: "Öppnat i brevlådan men obesvarat: behandlas som vanligt, skickas aldrig automatiskt",
    en: "Opened in the mailbox but unanswered: handled as usual, never sent automatically"
  },
  besvarat_i_brevladan: {
    sv: "Redan besvarat från brevlådan: inget utkast, flyttat till Att hantera som hanterat",
    en: "Already answered from the mailbox: no draft, moved to To handle as handled"
  },
  classified: { sv: "Klassificerat", en: "Classified" },
  escalated: { sv: "Eskalerat till människa", en: "Escalated to a person" },
  draft_created: { sv: "Utkast skapat", en: "Draft created" },
  auto_sent: { sv: "Autosvar skickat", en: "Auto-reply sent" },
  approved_and_sent: { sv: "Godkänt & skickat", en: "Approved & sent" },
  draft_rejected: { sv: "Utkast avvisat", en: "Draft rejected" },
  draft_omformulerad: { sv: "Utkast omformulerat", en: "Draft rephrased" },
  taken_over: { sv: "Manuellt övertaget", en: "Taken over manually" },
  failed: { sv: "Fel vid bearbetning", en: "Processing error" },
  rule_changed: { sv: "Regel ändrad", en: "Rule changed" },
  befordrad: { sv: "Flyttad till ärenden", en: "Moved to cases" }
};

const T = {
  kundtjanst: { sv: "Kundtjänst", en: "Customer service" },
  offline: {
    sv: "Tjänsten är inte tillgänglig just nu. Försök igen om en stund.",
    en: "The service is not available right now. Try again in a moment."
  },
  okantFel: { sv: "Okänt fel", en: "Unknown error" },
  hamtaFel: { sv: "Kunde inte hämta inkorgen.", en: "Could not load the inbox." },
  oppnaFel: { sv: "Kunde inte öppna mailet.", en: "Could not open the mail." },
  nagotFel: { sv: "Något gick fel.", en: "Something went wrong." },
  omformuleraFel: { sv: "Kunde inte skriva om utkastet.", en: "Could not rewrite the draft." },
  kbTom: {
    sv: "Testmailen är inlästa. Kunskapsbasen är tom, så agenterna eskalerar allt tills ni lagt in något — det är avsiktligt, de gissar aldrig.",
    en: "The test mails are loaded. The knowledge base is empty, so the agents escalate everything until you add something. That is on purpose: they never guess."
  },
  ingenInkorg: { sv: "Ingen inkorg är kopplad ännu.", en: "No inbox is connected yet." },
  synkTom: { sv: "Synk klar: inga nya olästa mail i inkorgen.", en: "Sync done: no new unread mail in the inbox." },
  hamtaTestmail: { sv: "Hämta testmail", en: "Fetch test mail" },
  synkaTitel: {
    sv: "Hämtar olästa mail från er kopplade Gmail- eller Outlook-inkorg",
    en: "Fetches unread mail from your connected Gmail or Outlook inbox"
  },
  synka: { sv: "Synka inkorg", en: "Sync inbox" },
  koppla: { sv: "Koppla inkorg", en: "Connect inbox" },
  lasOm: { sv: "Läser om inkorgen", en: "Reloads the inbox" },
  nyaFack: { sv: "Hämtar nya testmail till det här facket", en: "Fetches new test mail for this category" },
  nyaAlla: { sv: "Hämtar nya testmail till alla fack", en: "Fetches new test mail for all categories" },
  uppdatera: { sv: "Uppdatera", en: "Refresh" },
  sok: { sv: "Sök avsändare, ämne eller innehåll…", en: "Search sender, subject or content…" },
  allaStatusar: { sv: "Alla statusar", en: "All statuses" },
  regler: { sv: "Regler", en: "Rules" },
  alla: { sv: "Alla", en: "All" },
  baraOhanterade: { sv: "Bara ohanterade", en: "Unhandled only" },
  inkorgenTom: { sv: "Inkorgen är tom", en: "The inbox is empty" },
  klickaPa: { sv: "Klicka på", en: "Click" },
  testmailTomt: {
    sv: "för att skicka testärenden mot den här profilens kunskapsbas och se hur agenten svarar.",
    en: "to send test cases against this profile's knowledge base and see how the agent replies."
  },
  ingaArenden: {
    sv: "Inga ärenden ännu. När en inkorg är kopplad hamnar kundmailen här.",
    en: "No cases yet. When an inbox is connected, customer mail lands here."
  },
  kopplaRiktig: {
    sv: "Vill ni koppla er riktiga inkorg? Koppla Gmail, Outlook eller iCloud under",
    en: "Want to connect your real inbox? Connect Gmail, Outlook or iCloud under"
  },
  installningarInkorgar: { sv: "Inställningar → Inkorgar", en: "Settings → Inboxes" },
  saHamtas: { sv: ", så hämtas era olästa kundmail hit.", en: " and your unread customer mail is fetched here." },
  agentenLaser: { sv: "Agenten läser…", en: "Agent is reading…" },
  utanAmne: { sv: "(utan ämne)", en: "(no subject)" },
  hanterat: { sv: "Hanterat", en: "Handled" },
  oppnat: { sv: "· Öppnat, obesvarat", en: "· Opened, unanswered" },
  oppnatText: {
    sv: "Mejlet låg öppnat men obesvarat i brevlådan när Snajp hämtade det. Agenten behandlar det som vanligt, så att det inte glöms, men svaret skickas aldrig av sig självt: det väntar på ditt ja.",
    en: "This email was opened but unanswered in the mailbox when Snajp fetched it. The agent handles it as usual so it is not forgotten, but the reply is never sent on its own: it waits for your yes."
  },
  besvaratIBrevladan: { sv: "· Besvarat i brevlådan", en: "· Answered in the mailbox" },
  besvaratText: {
    sv: "Mejlet var redan besvarat från brevlådan när Snajp hämtade det. Agenten skriver inget utkast ovanpå ett svar som redan gått, och mejlet står här som hanterat.",
    en: "This email was already answered from the mailbox when Snajp fetched it. The agent writes no draft on top of a reply that has gone out, and the email is listed here as handled."
  },
  offert: { sv: "· Offert", en: "· Quote" },
  utbildning: { sv: "· Utbildning", en: "· Training" },
  stang: { sv: "Stäng", en: "Close" },
  markeraOhanterat: { sv: "Markera som ohanterat", en: "Mark as unhandled" },
  markeraHanterat: { sv: "Markera som hanterat", en: "Mark as handled" },
  flyttaTillArenden: { sv: "Flytta till ärenden", en: "Move to cases" },
  agentenSkriver: {
    sv: "Agenten läser mailet och skriver ett utkast…",
    en: "The agent is reading the mail and writing a draft…"
  },
  offertforfragan: { sv: "Offertförfrågan", en: "Quote request" },
  utbildningsintresse: { sv: "Utbildningsintresse", en: "Training interest" },
  eskalerat: { sv: "Eskalerat", en: "Escalated" },
  kallor: { sv: "Källor:", en: "Sources:" },
  autosvarSkickat: { sv: "Autosvar (skickat)", en: "Auto-reply (sent)" },
  skickatSvar: { sv: "Skickat svar", en: "Sent reply" },
  avvisatUtkast: { sv: "Avvisat utkast", en: "Rejected draft" },
  vantarGodkannande: { sv: "AI-utkast, väntar på godkännande", en: "AI draft, awaiting approval" },
  godkann: { sv: "Godkänn & skicka", en: "Approve & send" },
  avvisa: { sv: "Avvisa", en: "Reject" },
  taOver: { sv: "Ta över ärendet", en: "Take over the case" },
  forbattra: { sv: "Förbättra", en: "Improve" },
  kortare: { sv: "Kortare", en: "Shorter" },
  personligare: { sv: "Mer personlig", en: "More personal" },
  beslutslogg: { sv: "Beslutslogg", en: "Decision log" },
  besvarat: { sv: "Ärendet är besvarat och stängt i CRM:et.", en: "The case is answered and closed in the CRM." }
} satisfies Record<string, Localized>;

/** Ett fel med färdig text på båda språken. Backendens egna meddelanden har
 * bara ett språk och visas som de kom. */
class CopyFel extends Error {
  copy: Localized;
  constructor(copy: Localized) {
    super(copy.sv);
    this.copy = copy;
    this.name = "CopyFel";
  }
}

function tillCopy(caught: unknown, reserv: Localized): Localized {
  if (caught instanceof CopyFel) return caught.copy;
  if (caught instanceof Error) return { sv: caught.message, en: caught.message };
  return reserv;
}

/** Markör så refresh() kan skilja väntläget från riktiga fel utan texttolkning. */
class EjAktiveradFel extends Error {
  constructor() {
    super("Arbetsytan är inte aktiverad ännu."); // inte-copy
    this.name = "EjAktiveradFel";
  }
}

function ConfidenceBar({ value }: Readonly<{ value: number }>) {
  const { text } = useLocale();
  const percent = Math.round(value * 100);
  return (
    <span
      className="inline-flex items-center gap-2"
      title={`${text({ sv: "Konfidens", en: "Confidence" })} ${percent}%`}
    >
      <span className="h-1.5 w-16 overflow-hidden rounded-full bg-ink/10">
        <span
          className={cn(
            "block h-full rounded-full",
            value >= 0.75 ? "bg-moss" : value >= 0.5 ? "bg-copper" : "bg-danger"
          )}
          style={{ width: `${percent}%` }}
        />
      </span>
      <span className="font-mono text-[11px] text-ink-subtle">{percent}%</span>
    </span>
  );
}

/**
 * `demo` byter ut backend-anropen mot exempeldata i webbläsaren.
 *
 * Den inloggade vägen går genom requireSnajpTenant(), som härleder tenanten ur
 * SESSIONEN och inte har någon demo-väg — med flit. En anonym besökare får
 * därför alltid 401 på /api/snajp-support/*, och /demo renderade tidigare ett
 * felmeddelande mitt i produktdemon. Grinden står kvar orörd; det är indatan
 * som byts, precis som app/demo/[[...slug]]/page.tsx föreskriver.
 */
export function Dashboard({
  demo = false,
  lager = "arenden",
  onMeta,
  tak,
  onAntal,
  oppnaId = null
}: Readonly<{
  /** Ärendet som ska öppnas direkt, t.ex. en rad översikten klickades på (demon). */
  oppnaId?: string | null;
  demo?: boolean;
  /** "leads" (migration 084): leadsmejlen, klass=lead. "vantar" (Snajp Suite
   *  2026-10-03): bara utkast som väntar på godkännande, för Att göra;
   *  "eskalerade" på samma sätt för ärenden agenten lämnat över. */
  lager?: "arenden" | "testmail" | "att_hantera" | "leads" | "vantar" | "eskalerade" | "ej_relaterat";
  onMeta?: (meta: { visar_test_i_arenden: boolean }) => void;
  /** Visa högst så många rader tills användaren ber om alla (Att göra). */
  tak?: number;
  /** Antalet mejl i vyn och när de kom, för Att görasummeringen (köns ålder). */
  onAntal?: (antal: number, rader: { received_at: string; subject: string }[]) => void;
}>) {
  const vag = useArbetsvag();
  const { text, locale } = useLocale();
  // Kölägena (Att göra): bara poster som väntar på ett beslut, utan
  // inkorgens verktygsrad, statusfilter och fack.
  const arKo = lager === "att_hantera" || lager === "vantar" || lager === "eskalerade";
  // Leads och Dolda: läsvyer utan testmail, provsortering och statusfilter.
  const smalVy = lager === "leads" || lager === "ej_relaterat";
  const [emails, setEmails] = useState<EmailRow[]>([]);
  const [categoryCounts, setCategoryCounts] = useState<Record<string, number>>({});
  const [selected, setSelected] = useState<EmailDetail | null>(null);
  const [draftText, setDraftText] = useState("");
  const [busy, setBusy] = useState<string | null>(null);
  const [error, setError] = useState<Localized | null>(null);
  const [ejAktiverad, setEjAktiverad] = useState(false);
  const [syncInfo, setSyncInfo] = useState<Localized | null>(null);
  const [search, setSearch] = useState("");
  /**
   * Söktexten som faktiskt ligger till grund för en fråga till backenden.
   *
   * `search` uppdateras vid varje tangenttryck, och `refresh` hänger på den.
   * Utan den här fördröjningen blev "paket" fem anrop genom proxyn till
   * backenden, var och en med en fullständig omrendering av listan medan man
   * skrev — det är den hackighet som märks efter en stunds klickande, och
   * inget som syns i ett enskilt klick.
   */
  const [sokning, setSokning] = useState("");

  useEffect(() => {
    const id = window.setTimeout(() => setSokning(search), 300);
    return () => window.clearTimeout(id);
  }, [search]);
  const [categoryFilter, setCategoryFilter] = useState<string | null>(null);
  const [statusFilter, setStatusFilter] = useState<string | null>(null);
  /** Klientfilter: visa bara mail utan hanterad-stämpel. Listan är redan
   * hämtad (max 50 rader), så det behövs ingen serverresa för filtret. */
  const [baraOhanterade, setBaraOhanterade] = useState(false);
  /** True medan bakgrundsklassningen av nyss hämtade testmail pågår. */
  const [bearbetas, setBearbetas] = useState(false);
  const [sortering, setSortering] = useState<{ jev: string; forslag: Record<string, Forslag> } | null>(null);
  /** Demo-/testkonton visar testmail under Ärenden. null = inte hämtat än. */
  const [visarTestIArenden, setVisarTestIArenden] = useState<boolean | null>(null);
  const onMetaRef = useRef(onMeta);
  onMetaRef.current = onMeta;


  // En instans per monterad vy, så att demons tillstånd inte delas mellan
  // flikar eller återställs vid varje omrendering.
  // Sätts när komponenten avmonteras. Utan den fortsätter pollningen efter
  // att kunden bytt flik, och varje varv sätter state på en borttagen vy.
  const avbrutet = useRef(false);
  useEffect(() => {
    avbrutet.current = false;
    return () => {
      avbrutet.current = true;
    };
  }, []);

  const demoApi = useRef<ReturnType<typeof createDemoSupportApi> | null>(null);
  if (demo && !demoApi.current) {
    demoApi.current = createDemoSupportApi();
  }

  // Generisk med samma tillåtande default som tidigare (helpern returnerade
  // resultatet av response.json(), alltså any). Enda skillnaden är att kroppen
  // numera läses säkert.
  // eslint-disable-next-line @typescript-eslint/no-explicit-any
  const api = useCallback(async <T = any,>(path: string, init?: RequestInit): Promise<T> => {
    if (demo && demoApi.current) {
      return demoApi.current<T>(path, init);
    }

    const response = await fetch(`/api/snajp-support${path}`, {
      headers: { "Content-Type": "application/json" },
      ...init
    });
    // Gemensam väg för hela dashboardens API-anrop — en oskyddad .json() här
    // slog igenom på varje yta som använder helpern.
    const payload =
      (await readJsonBody<T & { offline?: boolean; error?: string; detail?: string }>(response)) ??
      ({} as T & { offline?: boolean; error?: string; detail?: string });
    if (payload.offline) {
      if (payload.error) throw new Error(payload.error);
      throw new CopyFel(T.offline);
    }
    if (!response.ok) {
      // Ej aktiverad är ett VÄNTLÄGE, inte ett fel — samma gräns som i
      // Svar/Bolagsregister/Kontakter. Utan den här grenen visades
      // driftinstruktionen ur requireSnajpTenant() i en röd banner för en
      // nyregistrerad kund, i den vy som är supportkundens huvudvy.
      if (arEjAktiverad(response.status, payload)) {
        throw new EjAktiveradFel();
      }
      const besked = kroppsbesked(payload);
      if (besked) throw new Error(besked);
      throw new CopyFel(T.okantFel);
    }
    return payload;
  }, [demo]);

  // Första svaret (eller felet) har kommit. Före det är listan tom för att
  // den inte hämtats, och Att göra ska inte hinna visa "inget väntar".
  const [hamtad, setHamtad] = useState(false);

  const refresh = useCallback(async () => {
    try {
      setError(null);
      const params = new URLSearchParams();
      if (sokning) params.set("q", sokning);
      if (statusFilter) params.set("status", statusFilter);
      if (categoryFilter) params.set("category", categoryFilter);
      if (lager === "testmail") params.set("is_test", "true");
      // "Att hantera" är en egen status, inte ett filter i listan: fliken
      // visar BARA larmen, och huvudlistan utesluter dem (backenden).
      if (lager === "att_hantera") params.set("status", "att_hantera");
      if (lager === "vantar") params.set("status", "awaiting_approval");
      if (lager === "eskalerade") params.set("status", "escalated");
      // Leads-inkorgen (084): raderna Jev eller reglerna klassat som lead.
      if (lager === "leads") params.set("klass", "lead");
      // Dolda (plan 2026-10-05): utskick och notiser som klassningen lyfte
      // ur kundtjänsten. Utan den här vyn försvann de spårlöst.
      if (lager === "ej_relaterat") params.set("klass", "ej_relaterat");
      const data = await api(`/inbox?${params.toString()}`);
      // Ett svar utan listan (ett 503 med felkropp, en trasig proxy) satte
      // förut `undefined` här, och `emails.filter` i renderingen blankade
      // hela sidan (Fas 0-fyndet H8). En tom lista är ett läsbart läge.
      setEmails(Array.isArray(data?.emails) ? data.emails : []);
      setCategoryCounts(data?.category_counts ?? {});
      if (typeof data.visar_test_i_arenden === "boolean") {
        setVisarTestIArenden(data.visar_test_i_arenden);
        onMetaRef.current?.({ visar_test_i_arenden: data.visar_test_i_arenden });
      }
    } catch (caught) {
      if (caught instanceof EjAktiveradFel) {
        setEjAktiverad(true);
        return;
      }
      setError(tillCopy(caught, T.hamtaFel));
    } finally {
      setHamtad(true);
    }
  }, [api, sokning, statusFilter, categoryFilter, lager]);

  useEffect(() => {
    void refresh();
  }, [refresh]);

  /**
   * Är en riktig inkorg kopplad?
   *
   * `null` betyder "vet inte än" och renderar ingen knapp alls. Att gissa
   * `true` hade gett samma fel som fanns förut: en knapp som ser tryckbar ut
   * och alltid svarar med ett konfigurationsfel. Att gissa `false` hade dolt
   * knappen ett ögonblick för kunder som HAR en inkorg, vilket blinkar.
   */
  const [inkorgKopplad, setInkorgKopplad] = useState<boolean | null>(null);

  useEffect(() => {
    // Kölägena (Att göra) visar varken synk- eller kopplingsknappen, och varje
    // villkor som läser inkorgKopplad kortsluts av arKo. Att göra monterar tre
    // köer: tre onödiga anrop, och brevlådelistan var sidans långsammaste
    // (~0,4 s, uppmätt 2026-10-10).
    if (arKo) return;
    let avbruten = false;
    void (async () => {
      try {
        const svar = await api<{ kan_synka?: boolean }>("/inbox/mailboxes");
        if (!avbruten) setInkorgKopplad(Boolean(svar?.kan_synka));
      } catch {
        // Ett fel här är inte kundens problem och ska inte visas som ett.
        // Utan svar vet vi inte, och då är rätt beteende att inte lova något:
        // knappen uteblir och texten under säger hur man kopplar en inkorg.
        if (!avbruten) setInkorgKopplad(false);
      }
    })();
    return () => {
      avbruten = true;
    };
  }, [api, arKo]);

  const openEmail = useCallback(
    async (id: string) => {
      try {
        const detail = (await api(`/inbox/${id}`)) as EmailDetail;
        setSelected(detail);
        setDraftText(detail.draft?.content ?? "");
      } catch (caught) {
        setError(tillCopy(caught, T.oppnaFel));
      }
    },
    [api]
  );

  // Ett ärende valt utifrån (översiktens rad) öppnas direkt, som ett klick i
  // listan, och detaljen rullas fram: under xl står den under listan.
  const detaljRef = useRef<HTMLDivElement>(null);
  const rullaTillDetalj = useRef(false);
  useEffect(() => {
    if (!oppnaId) return;
    rullaTillDetalj.current = true;
    void openEmail(oppnaId);
  }, [oppnaId, openEmail]);
  useEffect(() => {
    if (!selected || !rullaTillDetalj.current) return;
    rullaTillDetalj.current = false;
    detaljRef.current?.scrollIntoView({ behavior: "smooth", block: "start" });
  }, [selected]);

  const act = useCallback(
    async (label: string, run: () => Promise<unknown>) => {
      setBusy(label);
      setError(null);
      try {
        await run();
        await refresh();
        if (selected) {
          await openEmail(selected.id);
        }
      } catch (caught) {
        setError(tillCopy(caught, T.nagotFel));
      } finally {
        setBusy(null);
      }
    },
    [refresh, openEmail, selected]
  );

  /**
   * Hämtar nya testmail och läser om listan medan agenten arbetar.
   *
   * ## Varför den pollar
   *
   * Backenden svarar numera så fort mailen är inlästa och klassificerar dem i
   * en bakgrundsuppgift — den ändringen gjordes för att knappen annars
   * snurrade i över en minut och dödades av proxyns 60-sekundersgräns. Följden
   * här: ärendena syns direkt men utan fack och utkast, och listan måste läsas
   * om några gånger för att fyllas i.
   *
   * Pollningen är BEGRÄNSAD med flit — åtta försök, växande mellanrum, sedan
   * slut. En obegränsad `setInterval` mot ett API är hur en flik som legat
   * öppen över natten blir en lastgenerator, och den sortens bakgrundsarbete
   * är också vad som får en sida att hacka efter tio minuters klickande.
   */
  const pollaTills = useCallback(
    async (forsok = 8) => {
      setBearbetas(true);
      try {
        for (let i = 0; i < forsok; i += 1) {
          await new Promise((r) => setTimeout(r, 1500 + i * 1000));
          if (avbrutet.current) return;
          await refresh();
        }
      } finally {
        if (!avbrutet.current) setBearbetas(false);
      }
    },
    [refresh]
  );

  /**
   * `category` skickas med: står kunden i ett fack ska nya mail hamna DÄR.
   * Utan den bytte varje klick ut hela testinkorgen, och det fack man tittade
   * på kunde få noll nya mail medan de andra fylldes på.
   */
  const seedMock = (kategori: string | null = categoryFilter) =>
    act("seed", async () => {
      const svar = await api<{ kb_tom?: boolean; ingested?: number; processing?: boolean }>(
        "/inbox/mock",
        { method: "POST", body: JSON.stringify(kategori ? { category: kategori } : {}) }
      );
      setSelected(null);
      // `kb_tom` sägs ut. Utan den läser kunden sex eskalerade rader som ett
      // produktfel, när agenterna i själva verket vägrade gissa ur en tom bas —
      // vilket är rätt beteende och fel intryck.
      setSyncInfo(
        svar?.kb_tom
          ? T.kbTom
          : {
              sv: `${svar?.ingested ?? 0} nya mail i inkorgen. Agenterna sorterar och skriver utkast nu.`,
              en: `${svar?.ingested ?? 0} new mails in the inbox. The agents are sorting them and writing drafts now.`
            }
      );
      if (svar?.processing) void pollaTills();
    });

  // Provsortera: samma klassning som inkorgen kör, på de synliga mejlen,
  // utan att skriva. Människan ser förslaget innan något flyttas.
  const provsortera = () =>
    act("sortera", async () => {
      const ids = (baraOhanterade ? emails.filter((e) => !e.hanterad_at) : emails).slice(0, 25).map((e) => e.id);
      const svar = await api<{ jev: string; forslag: Forslag[] }>("/inbox/sortera", {
        method: "POST",
        body: JSON.stringify({ email_ids: ids })
      });
      setSortering({ jev: svar.jev, forslag: Object.fromEntries(svar.forslag.map((f) => [f.email_id, f])) });
    });

  // Ett oklassat mejl (från före 084) går redan supportvägen: "support" är
  // inget byte för det.
  const byterKlass = (f: Forslag) => f.klass !== (f.nuvarande ?? "support");
  // Mejl som pipelinen inte släppt än klassar den själv strax (backenden
  // hoppar över dem vid tillämpning), så de räknas inte här.
  const iPipelinen = new Set(emails.filter((e) => e.status === "new" || e.status === "processing").map((e) => e.id));
  const andrade = sortering
    ? Object.values(sortering.forslag).filter((f) => byterKlass(f) && !iPipelinen.has(f.email_id))
    : [];

  const tillampaSortering = () =>
    act("tillampa", async () => {
      await api("/inbox/sortera", {
        method: "POST",
        body: JSON.stringify({ email_ids: andrade.map((f) => f.email_id), tillampa: true })
      });
      setSortering(null);
    });

  const forslagText = (f: Forslag) => {
    const tal = (n: number) => (locale === "sv" ? n.toFixed(2).replace(".", ",") : n.toFixed(2));
    const kalla =
      f.kalla === "jev" && f.jev
        ? `Jev ${tal(f.jev.konfidens)}`
        : text(KLASS_KALLA_ETIKETT[f.kalla] ?? { sv: f.kalla, en: f.kalla });
    const gissning =
      f.kalla !== "jev" && f.jev
        ? text({ sv: `, Jev gissade ${text(KLASS_ETIKETT[f.jev.klass])} ${tal(f.jev.konfidens)}`, en: `, Jev guessed ${text(KLASS_ETIKETT[f.jev.klass])} ${tal(f.jev.konfidens)}` })
        : "";
    return `${text({ sv: "Förslag", en: "Suggested" })}: ${text(KLASS_ETIKETT[f.klass])} (${kalla}${gissning})`;
  };

  const syncInbox = () =>
    act("sync", async () => {
      setSyncInfo(null);
      const result = await api<{
        fetched: number;
        processed: number;
        connected?: boolean;
        processing?: boolean;
        error?: string;
      }>("/inbox/sync", { method: "POST" });
      // `connected: false` är inte ett fel — det är ett svar. Att kasta här
      // gav en röd felruta för ett läge som bara betyder "vi har inte kopplat
      // er inkorg ännu", och den rutan såg ut som en krasch.
      if (result.connected === false) {
        setInkorgKopplad(false);
        setSyncInfo(result.error ? { sv: result.error, en: result.error } : T.ingenInkorg);
        return;
      }
      if (result.error) {
        throw new Error(result.error);
      }
      // Backenden svarar när mailen är HÄMTADE; klassificering och utkast
      // körs i bakgrunden (samma mönster som testmailen). Listan läses om
      // medan agenten arbetar, annars ser nya rader ut att sakna fack.
      setSyncInfo(
        result.fetched === 0
          ? T.synkTom
          : {
              sv: `${result.fetched} nya mail hämtade. Agenten sorterar och skriver utkast nu.`,
              en: `${result.fetched} new mails fetched. The agent is sorting them and writing drafts now.`
            }
      );
      if (result.processing) void pollaTills();
    });

  const approve = () =>
    selected?.draft &&
    act("approve", () =>
      api(`/drafts/${selected.draft!.id}/approve`, {
        method: "POST",
        body: JSON.stringify(
          draftText !== selected.draft!.content ? { edited_content: draftText } : {}
        )
      })
    );

  /**
   * Skriver om texten i rutan i vald riktning (Förbättra/Kortare/Mer
   * personlig). Egen väg i stället för act(): act() läser om listan och
   * ärendet, och en omhämtning här hade skrivit över precis den text kunden
   * just fick omformulerad. Inget skickas och det sparade utkastet rörs inte
   * — det som godkänns är som alltid innehållet i rutan.
   */
  const omformulera = async (lage: string) => {
    if (!selected?.draft) return;
    setBusy(`omformulera-${lage}`);
    setError(null);
    try {
      const svar = await api<{ content?: string }>(
        `/drafts/${selected.draft.id}/omformulera`,
        { method: "POST", body: JSON.stringify({ lage, content: draftText }) }
      );
      if (svar?.content) setDraftText(svar.content);
    } catch (caught) {
      setError(tillCopy(caught, T.omformuleraFel));
    } finally {
      setBusy(null);
    }
  };

  const reject = () =>
    selected?.draft &&
    act("reject", () =>
      api(`/drafts/${selected.draft!.id}/reject`, { method: "POST", body: "{}" })
    );

  const takeover = () =>
    selected &&
    act("takeover", () => api(`/inbox/${selected.id}/takeover`, { method: "POST" }));

  /** Tillbaka från Dolda: mejlet var ett ärende ändå. Backenden sätter det
   * till 'new' så nästa bearbetning tar det, och beslutet blir lärdata. */
  const tillbakaTillKundtjanst = () =>
    selected &&
    act("klassa", async () => {
      await api(`/inbox/${selected.id}/klassa`, { method: "POST", body: JSON.stringify({ klass: "support" }) });
      setSelected(null);
    });

  /** Sortera om hela den eskalerade kön med kodreglerna (utskick, notiser,
   * maskinadresser). Ärenden och utkast följer med bort. */
  const [omsorterat, setOmsorterat] = useState<number | null>(null);
  const sorteraBortUtskick = () =>
    act("omsortera", async () => {
      const svar = await api<{ forslag: Forslag[] }>("/inbox/sortera", {
        method: "POST",
        body: JSON.stringify({ status: "escalated", tillampa: true })
      });
      setOmsorterat(svar.forslag.filter((f) => f.klass !== "support" && !f.hoppad).length);
    });

  const flyttaTillArenden = () =>
    selected &&
    act("befordra", async () => {
      await api(`/inbox/${selected.id}/befordra`, { method: "POST" });
      setSelected(null);
    });

  /** Avbockningen (migration 071) — skild från status: en medarbetare ska
   * kunna bocka av ett eskalerat mail som lösts i telefon. */
  const vaxlaHanterad = () =>
    selected &&
    act("hanterad", () =>
      api(`/inbox/${selected.id}/hanterad`, {
        method: "POST",
        body: JSON.stringify({ hanterad: !selected.hanterad_at })
      })
    );

  // Kölägena i Att göra (plan 2026-10-05, fas 5): larm med samma ämne blir en
  // rad med räknare i stället för tolv likadana, och listan visar `tak` rader
  // tills man ber om alla.
  const [visaAlla, setVisaAlla] = useState(false);
  const larmgrupper = useMemo(() => {
    const grupper = new Map<string, EmailRow[]>();
    if (lager !== "att_hantera") return grupper;
    for (const e of emails) {
      const nyckel = e.subject || "";
      grupper.set(nyckel, [...(grupper.get(nyckel) ?? []), e]);
    }
    return grupper;
  }, [emails, lager]);
  const allaRader = useMemo(() => {
    const bas = baraOhanterade ? emails.filter((e) => !e.hanterad_at) : emails;
    if (lager !== "att_hantera") return bas;
    const sedda = new Set<string>();
    return bas.filter((e) => {
      const nyckel = e.subject || "";
      if (sedda.has(nyckel)) return false;
      sedda.add(nyckel);
      return true;
    });
  }, [emails, baraOhanterade, lager]);
  const radertotalt = allaRader.length;
  const synligaRader = tak && !visaAlla ? allaRader.slice(0, tak) : allaRader;
  const onAntalRef = useRef(onAntal);
  onAntalRef.current = onAntal;
  useEffect(() => {
    if (hamtad) onAntalRef.current?.(emails.length, emails);
  }, [emails, hamtad]);
  // Att göra ställer köerna i kolumner: där får detaljpanelen hamna under
  // listan, inte bredvid den i en halv kolumn.
  const smal = useSmal();

  const totalPending = useMemo(
    () => emails.filter((e) => e.status === "awaiting_approval").length,
    [emails]
  );
  const totalEscalated = useMemo(
    () => emails.filter((e) => e.status === "escalated").length,
    [emails]
  );

  const canReview = selected?.draft?.status === "pending";

  if (ejAktiverad) {
    return <EjAktiverad yta={text(T.kundtjanst)} />;
  }

  return (
    <div className="space-y-6">
      {/* Åtgärdsrad. Inte i kölägena (Att göra): där upprepades den per sektion. */}
      {arKo ? null : (
      <div className="flex flex-wrap items-center gap-3">
        {/* Alltid alla fack: knappen ska visa hur en hel inkorg ser ut. Det
            fackvisa läget hör till "Uppdatera" bredvid.

            Göms när en riktig inkorg är kopplad. Testmail bland en kunds
            verkliga ärenden är inte en demo, det är skräp i deras inkorg —
            och de har redan sett hur produkten fungerar. */}
        {inkorgKopplad || arKo || smalVy || (lager === "arenden" && visarTestIArenden === false) ? null : (
          <button
            type="button"
            onClick={() => void seedMock(null)}
            disabled={busy !== null}
            className={cn(btnSecondary, btnLiten)}
          >
            {busy === "seed" ? <Loader2 className="h-4 w-4 animate-spin" /> : <Inbox className="h-4 w-4" />}
            {text(T.hamtaTestmail)}
          </button>
        )}
        {/* Knappen finns bara när det finns en inkorg att synka. Den satt
            förut alltid framme och svarade "IMAP är inte konfigurerat
            (IMAP_HOST/USER/PASSWORD)" för varje kund — en felutskrift om
            miljövariabler kunden varken kan se eller sätta. */}
        {inkorgKopplad ? (
          <button
            type="button"
            onClick={syncInbox}
            disabled={busy !== null}
            title={text(T.synkaTitel)}
            className={cn(btnSecondary, btnLiten)}
          >
            {busy === "sync" ? <Loader2 className="h-4 w-4 animate-spin" /> : <Mail className="h-4 w-4" />}
            {text(T.synka)}
          </button>
        ) : inkorgKopplad === false && !demo ? (
          /* Utan kopplad inkorg leder knappen till guiden i stället för att
             försvinna — annars hittar ett nytt konto aldrig vägen dit. */
          <Link href={vag("/settings/mailboxes")} className={cn(btnSecondary, btnLiten)}>
            <Link2 className="h-4 w-4" />
            {text(T.koppla)}
          </Link>
        ) : null}
        {/* "Uppdatera" hämtar NYA testmail när inkorgen är en sandlåda: står
            kunden i ett fack fylls det facket på, står de i "Alla" byts hela
            testinkorgen ut.

            MEN bara då. Är en riktig inkorg kopplad betyder "Uppdatera" läs om
            listan, ingenting annat — att skriva in påhittade kundmail bland en
            kunds verkliga ärenden vore att förstöra deras inkorg med en knapp
            som ser ut att bara ladda om. */}
        <button
          type="button"
          onClick={() =>
            inkorgKopplad || arKo || smalVy || (lager === "arenden" && visarTestIArenden === false)
              ? void refresh()
              : void seedMock(categoryFilter)
          }
          disabled={busy !== null}
          title={
            inkorgKopplad || arKo || smalVy || (lager === "arenden" && visarTestIArenden === false)
              ? text(T.lasOm)
              : categoryFilter
                ? text(T.nyaFack)
                : text(T.nyaAlla)
          }
          className={cn(btnSecondary, btnLiten)}
        >
          {busy === "seed" && !inkorgKopplad ? (
            <Loader2 className="h-4 w-4 animate-spin" />
          ) : (
            <RefreshCw className="h-4 w-4" />
          )}
          {text(T.uppdatera)}
        </button>
        {demo || arKo || smalVy || emails.length === 0 ? null : (
          <button
            type="button"
            onClick={provsortera}
            disabled={busy !== null}
            title={text({
              sv: "Visar hur mejlen hade sorterats i support, lead och ej relaterat. Inget flyttas förrän du tillämpar.",
              en: "Shows how the emails would be sorted into support, lead and unrelated. Nothing moves until you apply."
            })}
            className={cn(btnSecondary, btnLiten)}
          >
            {busy === "sortera" ? <Loader2 className="h-4 w-4 animate-spin" /> : <Sparkles className="h-4 w-4" />}
            {text({ sv: "Provsortera", en: "Test sorting" })}
          </button>
        )}
        <div className="relative min-w-[220px] flex-1">
          <Search className="pointer-events-none absolute left-3 top-1/2 h-4 w-4 -translate-y-1/2 text-ink-subtle" />
          <input
            value={search}
            onChange={(event) => setSearch(event.target.value)}
            placeholder={text(T.sok)}
            className="focus-ring h-9 w-full rounded-input border border-ink/15 bg-paper pl-9 pr-3 text-[1rem] outline-none placeholder:text-ink/35"
          />
        </div>
        {arKo || smalVy ? null : (
          <select
          value={statusFilter ?? ""}
          onChange={(event) => setStatusFilter(event.target.value || null)}
          className={faltTatt}
        >
          <option value="">{text(T.allaStatusar)}</option>
          {Object.entries(STATUS_META).map(([value, meta]) => (
            <option key={value} value={value}>
              {text(meta.label)}
            </option>
          ))}
          </select>
        )}
        {/* Reglerna bor numera under Inställningar, bredvid leads-agentens
            motsvarande kontroll. Se components/settings/SupportRegler.tsx. */}
        {demo || arKo || smalVy ? null : (
          <Link href={vag("/settings/regler")} className={cn(btnSecondary, btnLiten)}>
            <Settings2 className="h-4 w-4" />
            {text(T.regler)}
          </Link>
        )}
      </div>
      )}

      {error ? (
        <div className="rounded-[8px] border border-danger/25 bg-danger/5 px-4 py-3 text-sm text-ink-muted">{text(error)}</div>
      ) : null}
      {syncInfo ? (
        <div
          className={
            syncInfo === T.kbTom
              ? "rounded-[8px] border border-ochre/40 bg-ochre/10 px-4 py-3 text-sm text-ink-muted"
              : "rounded-[8px] border border-moss/25 bg-moss/5 px-4 py-3 text-sm text-ink-muted"
          }
        >
          {text(syncInfo)}
        </div>
      ) : null}
      {sortering ? (
        <div className="flex flex-wrap items-center gap-x-4 gap-y-2 rounded-[8px] border border-ink/12 bg-paper2/60 px-4 py-3 text-sm text-ink-muted">
          <span className="min-w-0 flex-1" role="status">
            {text({
              sv: `Förslag för ${Object.keys(sortering.forslag).length} mejl, ${andrade.length} skulle flyttas.`,
              en: `Suggestions for ${Object.keys(sortering.forslag).length} emails, ${andrade.length} would move.`
            })}{" "}
            {sortering.jev === "off"
              ? text({ sv: "Jev är avstängd i inkorgen, så bara reglerna har sorterat.", en: "Jev is off for the inbox, so only the rules sorted." })
              : text({ sv: "Reglerna först, sedan Jev när den är säker (minst 0,90).", en: "Rules first, then Jev when it is confident (0.90 or more)." })}
          </span>
          {andrade.length > 0 ? (
            <button
              type="button"
              onClick={tillampaSortering}
              disabled={busy !== null}
              className={cn(btnPrimary, btnLiten)}
            >
              {busy === "tillampa" ? <Loader2 className="h-4 w-4 animate-spin" /> : null}
              {text({ sv: `Tillämpa ${andrade.length}`, en: `Apply ${andrade.length}` })}
            </button>
          ) : null}
          <button type="button" onClick={() => setSortering(null)} className={cn(btnSecondary, btnLiten)}>
            {text({ sv: "Stäng", en: "Close" })}
          </button>
        </div>
      ) : null}

      {/* Fack-översikt. Bara fack som HAR ärenden visas (plus det valda):
          nio chips där sju står på (0) var den största delen av bruset i
          inkorgen (kundtest 2026-09-22). Summeringen till höger är text, inte
          fler färgade rutor. Döljs i Att hantera: larmen har inga fack. */}
      {arKo ? null : (
        <div className="flex flex-wrap items-center gap-1.5">
          {[
            { id: null as string | null, label: text(T.alla), antal: emails.length },
            ...Object.entries(CATEGORY_LABELS)
              .map(([id, label]) => ({ id: id as string | null, label: text(label), antal: categoryCounts[id] ?? 0 }))
              .filter((f) => f.antal > 0 || categoryFilter === f.id)
          ].map((f) => (
            <button
              key={f.id ?? "alla"}
              type="button"
              onClick={() => setCategoryFilter(f.id === null || categoryFilter === f.id ? null : f.id)}
              className={cn(
                "focus-ring rounded-full px-3 py-1.5 text-[0.8125rem] font-medium transition",
                categoryFilter === f.id
                  ? "bg-ink text-paper"
                  : "text-ink-muted hover:bg-paper2/70 hover:text-ink"
              )}
            >
              {f.label}
              <span className={cn("ml-1.5 tabular-nums", categoryFilter === f.id ? "text-paper-muted" : "text-ink-subtle")}>
                {f.antal}
              </span>
            </button>
          ))}
          <span aria-hidden className="mx-1 h-4 w-px bg-ink/15" />
          <button
            type="button"
            onClick={() => setBaraOhanterade((v) => !v)}
            className={cn(
              "focus-ring rounded-full px-3 py-1.5 text-[0.8125rem] font-medium transition",
              baraOhanterade ? "bg-ink text-paper" : "text-ink-muted hover:bg-paper2/70 hover:text-ink"
            )}
          >
            {text(T.baraOhanterade)}
          </button>
          {totalPending > 0 || totalEscalated > 0 ? (
            <span className="ml-auto text-[0.8125rem] text-ink-muted">
              {[
                totalPending > 0
                  ? text({ sv: `${totalPending} väntar på dig`, en: `${totalPending} waiting for you` })
                  : null,
                totalEscalated > 0
                  ? text({ sv: `${totalEscalated} eskalerade`, en: `${totalEscalated} escalated` })
                  : null
              ]
                .filter(Boolean)
                .join(" · ")}
            </span>
          ) : null}
        </div>
      )}

      {lager === "eskalerade" && !demo && emails.length > 0 ? (
        <div className="flex flex-wrap items-center gap-3">
          <button
            type="button"
            onClick={sorteraBortUtskick}
            disabled={busy !== null}
            title={text({
              sv: "Flyttar nyhetsbrev, notiser och automatiska utskick till Dolda under Kundtjänst. Riktiga ärenden står kvar.",
              en: "Moves newsletters, notices and automated mail to Hidden under Customer service. Real cases stay."
            })}
            className={cn(btnSecondary, btnLiten)}
          >
            {busy === "omsortera" ? <Loader2 className="h-4 w-4 animate-spin" /> : <Sparkles className="h-4 w-4" />}
            {text({ sv: "Sortera bort utskick", en: "Clear out automated mail" })}
          </button>
          {omsorterat !== null ? (
            <p role="status" className="text-[0.875rem] text-ink-subtle">
              {text({
                sv: `${omsorterat} mejl flyttade till Dolda.`,
                en: `${omsorterat} emails moved to Hidden.`
              })}
            </p>
          ) : null}
        </div>
      ) : null}

      <div className={cn("grid grid-cols-1 gap-6", !smal && "xl:grid-cols-12")}>
        {/* Maillista */}
        <div className={cn("min-w-0", selected ? "xl:col-span-6" : "xl:col-span-12")}>
          {emails.length === 0 && arKo && error ? null : emails.length === 0 && (arKo || lager === "ej_relaterat") ? (
            <p className="text-[0.875rem] leading-6 text-ink-subtle">
              {lager === "ej_relaterat"
                ? text({ sv: "Inget har sorterats bort. Nyhetsbrev och automatiska utskick hamnar här.", en: "Nothing has been sorted out. Newsletters and automated mail land here." })
                : lager === "vantar"
                ? text({ sv: "Inga svar väntar på godkännande.", en: "No replies are waiting for approval." })
                : lager === "eskalerade"
                  ? text({ sv: "Inga eskalerade ärenden.", en: "No escalated tickets." })
                  : text({ sv: "Inga larm.", en: "No alerts." })}
            </p>
          ) : emails.length === 0 ? (
            <div className="rounded-card border border-dashed border-ink/15 bg-paper/45 p-10 text-center">
              <Inbox className="mx-auto h-6 w-6 text-mineral" />
              <h3 className="mt-4 font-semibold">
                {text(T.inkorgenTom)}
              </h3>
              {/* Stod: "koppla en riktig inkorg (Gmail/Outlook via IMAP) i
                  backendens miljövariabler". En instruktion till oss, tryckt i
                  kundens vy — kunden har varken tillgång till backenden eller
                  anledning att veta vad IMAP är. */}
              <p className="mx-auto mt-2 max-w-md text-sm leading-6 text-ink-muted">
                {lager === "testmail" || visarTestIArenden !== false ? (
                  <>
                    {text(T.klickaPa)} <strong>{text(T.hamtaTestmail)}</strong> {text(T.testmailTomt)}
                  </>
                ) : (
                  <>{text(T.ingaArenden)}</>
                )}
              </p>
              {inkorgKopplad || arKo || smalVy ? null : (
                <p className="mx-auto mt-3 max-w-md text-sm leading-6 text-ink-subtle">
                  {text(T.kopplaRiktig)}{" "}
                  <Link
                    href={vag("/settings/mailboxes")}
                    className="focus-ring rounded-input underline underline-offset-4 hover:text-ochre"
                  >
                    {text(T.installningarInkorgar)}
                  </Link>
                  {text(T.saHamtas)}
                </p>
              )}
            </div>
          ) : (
            /* Två rader text och EN tyst status (kundtest 2026-09-22: sex
               etiketter per rad — fack, Offert, Utbildning, konfidensstapel,
               sköld, statusruta — gjorde inkorgen svårläst). Fack och flaggor
               står som text i metaraden; konfidensen och motiveringen finns
               kvar i detaljpanelen, där de faktiskt läses. */
            <div className="divide-y divide-ink/10 overflow-hidden rounded-card bg-paper">
              {synligaRader.map((email) => {
                const meta = STATUS_META[email.status] ?? STATUS_META.new;
                const likadana = larmgrupper.get(email.subject || "")?.length ?? 1;
                const lasesNu = bearbetas && !email.classification;
                const statusText = lasesNu ? text(T.agentenLaser) : text(meta.label);
                const prick = lasesNu
                  ? "bg-ink/25"
                  : { neutral: "bg-ink/25", good: "bg-moss", warn: "bg-ochre", danger: "bg-danger" }[meta.tone];
                const detaljer = [
                  email.from_name || email.from_email,
                  email.classification && CATEGORY_LABELS[email.classification.category]
                    ? text(CATEGORY_LABELS[email.classification.category])
                    : null,
                  email.klass && (email.klass !== "support" || email.klass_kalla === "jev") && KLASS_ETIKETT[email.klass]
                    ? `${text(KLASS_ETIKETT[email.klass])}${
                        email.klass_kalla && KLASS_KALLA_ETIKETT[email.klass_kalla]
                          ? ` (${text(KLASS_KALLA_ETIKETT[email.klass_kalla])})`
                          : ""
                      }`
                    : null
                ].filter(Boolean);
                return (
                  <button
                    key={email.id}
                    type="button"
                    onClick={() => void openEmail(email.id)}
                    className={cn(
                      "focus-ring grid w-full grid-cols-[minmax(0,1fr)_auto] items-baseline gap-x-4 px-4 py-3 text-left transition hover:bg-paper2/50",
                      selected?.id === email.id ? "bg-paper2/70" : ""
                    )}
                  >
                    <span className="flex min-w-0 items-center gap-2">
                      <span className={cn("truncate text-sm", email.hanterad_at ? "font-medium text-ink-muted" : "font-semibold")}>
                        {email.subject || text(T.utanAmne)}
                      </span>
                      {email.has_image ? <ImageIcon className="h-3.5 w-3.5 shrink-0 text-ink-subtle" /> : null}
                      {email.is_test ? <span className="kicker shrink-0 text-mineral">Test</span> : null}
                      {likadana > 1 ? (
                        <span
                          className="num shrink-0 rounded-[6px] bg-paper2 px-1.5 text-[0.75rem] font-medium tabular-nums text-ink-muted"
                          aria-label={text({ sv: `${likadana} likadana`, en: `${likadana} identical` })}
                        >
                          ×{likadana}
                        </span>
                      ) : null}
                    </span>
                    <span className="flex items-center gap-1.5 whitespace-nowrap text-[0.8125rem] text-ink-muted">
                      {email.hanterad_at ? (
                        <CheckCircle2 className="h-3.5 w-3.5 text-moss" aria-label={text(T.hanterat)} />
                      ) : (
                        <span aria-hidden className={cn("h-1.5 w-1.5 rounded-full", prick)} />
                      )}
                      {statusText}
                    </span>
                    <span className="col-span-2 mt-0.5 flex min-w-0 items-center gap-1.5 text-[0.8125rem] text-ink-subtle">
                      <span className="truncate">{detaljer.join(" · ")}</span>
                      {sortering?.forslag[email.id] ? (
                        <span
                          className={cn(
                            "shrink-0",
                            byterKlass(sortering.forslag[email.id])
                              ? "font-medium text-ink"
                              : "text-ink-subtle"
                          )}
                        >
                          {forslagText(sortering.forslag[email.id])}
                        </span>
                      ) : null}
                      {email.besvarat_i_brevladan ? (
                        <span className="shrink-0 font-medium text-ink-muted">{text(T.besvaratIBrevladan)}</span>
                      ) : email.last_i_brevladan ? (
                        <span className="shrink-0 font-medium text-warning">{text(T.oppnat)}</span>
                      ) : null}
                      {email.classification?.offertforfragan ? (
                        <span className="shrink-0 font-medium text-warning">{text(T.offert)}</span>
                      ) : null}
                      {email.classification?.utbildningsintresse ? (
                        <span className="shrink-0 font-medium text-moss">{text(T.utbildning)}</span>
                      ) : null}
                    </span>
                  </button>
                );
              })}
              {tak && radertotalt > tak ? (
                <button
                  type="button"
                  onClick={() => setVisaAlla((v) => !v)}
                  aria-expanded={visaAlla}
                  className="focus-ring w-full px-4 py-2.5 text-left text-[0.8125rem] font-medium text-ink-muted transition hover:bg-paper2/50 hover:text-ink"
                >
                  {visaAlla
                    ? text({ sv: "Visa färre", en: "Show fewer" })
                    : text({ sv: `Visa alla (${radertotalt})`, en: `Show all (${radertotalt})` })}
                </button>
              ) : null}
            </div>
          )}
        </div>

        {/* Detaljpanel */}
        {selected ? (
          <div ref={detaljRef} className="min-w-0 scroll-mt-24 xl:col-span-6">
            <div className="space-y-5 rounded-card bg-paper p-5">
              <div className="flex items-start justify-between gap-3">
                <div className="min-w-0">
                  <h3 className="break-words font-semibold">{selected.subject || text(T.utanAmne)}</h3>
                  <p className="mt-1 font-mono text-xs text-ink-subtle">
                    {selected.from_name ? `${selected.from_name} · ` : ""}
                    {selected.from_email}
                  </p>
                </div>
                <button
                  type="button"
                  onClick={() => setSelected(null)}
                  className="focus-ring rounded-full p-1.5 text-ink-subtle hover:text-ink"
                  aria-label={text(T.stang)}
                >
                  <X className="h-4 w-4" />
                </button>
              </div>

              {selected.besvarat_i_brevladan || selected.last_i_brevladan ? (
                <p className="rounded-input bg-ochre/10 px-4 py-3 text-sm leading-6 text-ink-muted">
                  {text(selected.besvarat_i_brevladan ? T.besvaratText : T.oppnatText)}
                </p>
              ) : null}

              <div className="rounded-input bg-ink/[0.03] p-4 text-sm leading-6 text-ink-muted">
                <p className="whitespace-pre-wrap">{selected.body_text}</p>
                {selected.attachments.filter((a) => a.is_image && a.data_url).length > 0 ? (
                  <div className="mt-3 flex flex-wrap gap-2">
                    {selected.attachments
                      .filter((a) => a.is_image && a.data_url)
                      .map((a) => (
                        // eslint-disable-next-line @next/next/no-img-element
                        <img
                          key={a.id}
                          src={a.data_url!}
                          alt={a.filename}
                          title={a.filename}
                          className="h-20 max-w-40 rounded-input border border-ink/10 object-cover"
                        />
                      ))}
                  </div>
                ) : null}
              </div>

              <div className="flex flex-wrap gap-2">
                <button
                  type="button"
                  onClick={() => void vaxlaHanterad()}
                  disabled={busy !== null}
                  className={btnSecondary}
                >
                  {busy === "hanterad" ? (
                    <Loader2 className="h-4 w-4 animate-spin" />
                  ) : (
                    <CheckCircle2
                      className={cn("h-4 w-4", selected.hanterad_at ? "text-moss" : "")}
                    />
                  )}
                  {selected.hanterad_at ? text(T.markeraOhanterat) : text(T.markeraHanterat)}
                </button>
                {lager === "ej_relaterat" ? (
                  <button
                    type="button"
                    onClick={() => void tillbakaTillKundtjanst()}
                    disabled={busy !== null}
                    className={btnSecondary}
                  >
                    {busy === "klassa" ? <Loader2 className="h-4 w-4 animate-spin" /> : null}
                    {text({ sv: "Flytta till kundtjänst", en: "Move to customer service" })}
                  </button>
                ) : null}
                {selected.is_test ? (
                  <button
                    type="button"
                    onClick={() => void flyttaTillArenden()}
                    disabled={busy !== null}
                    className={btnSecondary}
                  >
                    {busy === "befordra" ? <Loader2 className="h-4 w-4 animate-spin" /> : null}
                    {text(T.flyttaTillArenden)}
                  </button>
                ) : null}
              </div>

              {!selected.classification && bearbetas ? (
                <p className="text-sm leading-6 text-ink-subtle">{text(T.agentenSkriver)}</p>
              ) : null}

              {selected.classification ? (
                <div className="rounded-input border border-ink/10 bg-paper2/50 p-4">
                  <div className="flex flex-wrap items-center gap-2">
                    <Badge tone="neutral">
                      {CATEGORY_LABELS[selected.classification.category]
                        ? text(CATEGORY_LABELS[selected.classification.category])
                        : null}
                    </Badge>
                    {selected.classification.offertforfragan ? (
                      <Badge tone="warn">{text(T.offertforfragan)}</Badge>
                    ) : null}
                    {selected.classification.utbildningsintresse ? (
                      <Badge tone="good">{text(T.utbildningsintresse)}</Badge>
                    ) : null}
                    <ConfidenceBar value={selected.classification.confidence} />
                    {typeof selected.classification.sentiment === "number" ? (
                      <Badge
                        tone={
                          selected.classification.sentiment < 0.3
                            ? "danger"
                            : selected.classification.sentiment > 0.6
                              ? "good"
                              : "warn"
                        }
                      >
                        Sentiment {selected.classification.sentiment.toFixed(1)}
                      </Badge>
                    ) : null}
                    {selected.classification.escalate ? (
                      <Badge tone="danger">
                        <ShieldAlert className="h-3 w-3" />
                        {text(T.eskalerat)}
                      </Badge>
                    ) : null}
                  </div>
                  {selected.classification.reasoning ? (
                    <p className="mt-3 text-xs leading-5 text-ink-muted">{selected.classification.reasoning}</p>
                  ) : null}
                  {selected.classification.escalation_reason ? (
                    <p className="mt-2 text-xs leading-5 text-danger">
                      {selected.classification.escalation_reason}
                    </p>
                  ) : null}
                  {selected.classification.kb_sources.length > 0 ? (
                    <p className="mt-2 text-xs text-ink-subtle">
                      {text(T.kallor)} {selected.classification.kb_sources.map((s) => s.title).join(" · ")}
                    </p>
                  ) : null}
                </div>
              ) : null}

              {selected.draft ? (
                <div className="rounded-input border border-moss/20 bg-moss/5 p-4">
                  <div className="flex items-center justify-between gap-2">
                    <p className="text-[0.8125rem] font-medium text-moss">
                      {selected.draft.status === "auto_sent"
                        ? text(T.autosvarSkickat)
                        : selected.draft.status === "approved"
                          ? text(T.skickatSvar)
                          : selected.draft.status === "rejected"
                            ? text(T.avvisatUtkast)
                            : text(T.vantarGodkannande)}
                    </p>
                    <ConfidenceBar value={selected.draft.confidence} />
                  </div>
                  {canReview ? (
                    <textarea
                      value={draftText}
                      onChange={(event) => setDraftText(event.target.value)}
                      rows={8}
                      className="focus-ring mt-3 w-full resize-y rounded-input bg-paper p-3 text-sm leading-6 outline-none"
                    />
                  ) : (
                    <p className="mt-3 whitespace-pre-wrap text-sm leading-6 text-ink-muted">
                      {selected.draft.content}
                    </p>
                  )}
                  {canReview ? (
                    <div className="mt-3 flex flex-wrap gap-2">
                      <button
                        type="button"
                        onClick={approve}
                        disabled={busy !== null}
                        className={btnPrimary}
                      >
                        {busy === "approve" ? (
                          <Loader2 className="h-4 w-4 animate-spin" />
                        ) : (
                          <Send className="h-4 w-4" />
                        )}
                        {text(T.godkann)}
                      </button>
                      <button
                        type="button"
                        onClick={reject}
                        disabled={busy !== null}
                        className="focus-ring inline-flex min-h-10 items-center gap-2 rounded-input border border-danger/30 px-4 py-2 text-sm font-semibold text-danger transition hover:bg-danger/10 disabled:opacity-40"
                      >
                        <X className="h-4 w-4" />
                        {text(T.avvisa)}
                      </button>
                      <button
                        type="button"
                        onClick={takeover}
                        disabled={busy !== null}
                        className="focus-ring inline-flex min-h-10 items-center gap-2 rounded-input border border-ink/15 px-4 py-2 text-sm font-semibold text-ink-muted transition hover:text-ink disabled:opacity-40"
                      >
                        <UserRound className="h-4 w-4" />
                        {text(T.taOver)}
                      </button>
                      {/* Omformuleringarna, avskilda med en tunn linje: de
                          ändrar bara texten i rutan, aldrig ärendets
                          tillstånd. Samma trio som support-portalens inkorg. */}
                      <span aria-hidden className="mx-0.5 hidden self-center h-5 w-px bg-ink/15 sm:block" />
                      {(
                        [
                          ["forbattra", T.forbattra, Sparkles],
                          ["kortare", T.kortare, Scissors],
                          ["personligare", T.personligare, Smile]
                        ] as const
                      ).map(([lage, etikett, Ikon]) => (
                        <button
                          key={lage}
                          type="button"
                          onClick={() => void omformulera(lage)}
                          disabled={busy !== null}
                          title={text({
                            sv: `Skriv om utkastet: ${etikett.sv.toLowerCase()}. Inget skickas förrän du godkänner.`,
                            en: `Rewrite the draft: ${etikett.en.toLowerCase()}. Nothing is sent until you approve.`
                          })}
                          className="focus-ring inline-flex min-h-10 items-center gap-1.5 rounded-input border border-ink/15 px-3 py-2 text-[0.8125rem] font-semibold text-ink-muted transition hover:text-ink disabled:opacity-40"
                        >
                          {busy === `omformulera-${lage}` ? (
                            <Loader2 className="h-3.5 w-3.5 animate-spin" />
                          ) : (
                            <Ikon className="h-3.5 w-3.5" />
                          )}
                          {text(etikett)}
                        </button>
                      ))}
                    </div>
                  ) : null}
                </div>
              ) : null}

              {selected.decisions.length > 0 ? (
                <div>
                  <p className="text-[0.8125rem] font-medium text-ink-subtle">{text(T.beslutslogg)}</p>
                  <ol className="mt-3 space-y-2 border-l border-ink/10 pl-4">
                    {selected.decisions.map((decision, index) => (
                      <li key={index} className="relative text-xs leading-5 text-ink-muted">
                        <span className="absolute -left-[21px] top-1.5 h-2 w-2 rounded-full bg-ochre" />
                        <span className="font-semibold text-ink-muted">
                          {EVENT_LABELS[decision.event] ? text(EVENT_LABELS[decision.event]) : decision.event}
                        </span>
                        {decision.detail?.reasoning ? <>. {String(decision.detail.reasoning)}</> : null}
                        {decision.detail?.reason ? <>. {String(decision.detail.reason)}</> : null}
                        {decision.detail?.why_not_auto ? <>. {String(decision.detail.why_not_auto)}</> : null}
                        {decision.detail?.note ? <>. {String(decision.detail.note)}</> : null}
                      </li>
                    ))}
                  </ol>
                </div>
              ) : null}

              {selected.status === "sent" || selected.status === "auto_sent" ? (
                <p className="flex items-center gap-2 text-xs text-ink-subtle">
                  <CheckCircle2 className="h-4 w-4 text-moss" />
                  {text(T.besvarat)}
                </p>
              ) : null}
            </div>
          </div>
        ) : null}
      </div>
    </div>
  );
}
