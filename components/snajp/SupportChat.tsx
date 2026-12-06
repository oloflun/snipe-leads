"use client";

import { Check, FileText, ImagePlus, Loader2, Send, ThumbsDown, ThumbsUp, X } from "lucide-react";
import { useCallback, useEffect, useRef, useState } from "react";
import { btnLiten, btnPrimary, btnSecondary, etikett, meta } from "@/components/ui";
import { AgentMenu } from "@/components/snajp/AgentMenu";
import { LÄSBARA, läsbar } from "@/components/settings/Kunskapsbas";
import { HttpJsonError, felmeddelande, kroppsbesked, readJsonBody } from "@/lib/http/json";
import { useLocale, type Locale, type Localized } from "@/lib/i18n";
import { harSessionsId, sessionsId } from "@/lib/sessionslagring";
import { chattbesked, kodUrSvar } from "@/lib/snajp/chattbesked";
import {
  EFTERPOLL_FORSOK,
  EFTERPOLL_PAUS_MS,
  POLL_FORSOK,
  efterpollUtfall,
  fastext,
  pollpaus
} from "@/lib/snajp/chattfas";
import { hamtaLagesbild } from "@/lib/snajp/lagesbildKlient";
import { laggInSvar } from "@/lib/snajp/samtalslista";
import { getTenant } from "@/lib/tenants";
import { cn } from "@/lib/utils";

type KbSource = { title: string; similarity: number };

type AgentMeta = {
  category_label?: string;
  sentiment?: number | null;
  escalated?: boolean;
  escalation_reason?: string | null;
  kb_sources?: KbSource[];
  simulation?: boolean;
  ticket_id?: string | null;
  // Fas 5 (Testchatt, plan §6.2/6.3): utan run_id går ett agentsvar inte att
  // koppla till en rad i agent_runs, och feedbacken (tumme upp/ned) har
  // ingenstans att peka. Backenden skickar fältet sedan 2026-08-29; saknas
  // det (t.ex. gammal deploy) döljs bara feedback-raden för det svaret.
  run_id?: string | null;
};

type ChatMessage = {
  id: string;
  // "human" = en medarbetare som tagit över samtalet (bd snipe-1fl). Samma
  // bubbla som agentens, med en etikett — kunden ska se att det är en människa.
  role: "user" | "agent" | "human" | "system";
  content: string;
  imagePreview?: string;
  meta?: AgentMeta;
};

/** En rad ur POST /api/chat/samtal (snajp-support/app/api/chat.py). */
type SamtalsRad = {
  id: string;
  author: "customer" | "agent" | "human";
  content: string;
  created_at?: string | null;
};

type SamtalsSvar = { overlamnad?: boolean; meddelanden?: SamtalsRad[] };

/**
 * Pollningen efter medarbetarens svar (bd snipe-1fl). Tätt de första två
 * minuterna — det är då en medarbetare som fått ärendet oftast svarar — sedan
 * glesare, och helt slut efter en halvtimme: en flik som står öppen över
 * natten ska inte fråga backenden var tionde sekund. Kunden som återvänder
 * till sin sessionslänk får hela samtalet igen vid sidladdningen.
 */
const POLL_TAT_MS = 4000;
const POLL_GLES_MS = 10000;
const POLL_TAT_FONSTER_MS = 2 * 60 * 1000;
const POLL_MAX_MS = 30 * 60 * 1000;

function tillChattRoll(author: SamtalsRad["author"]): ChatMessage["role"] {
  return author === "customer" ? "user" : author === "human" ? "human" : "agent";
}

/**
 * Testchatt-lägets två kortyper (Fas 5.4/5.5/5.6), i SAMMA flöde som
 * chattbubblorna och inte en parallell lista — de ska visas i den ordning de
 * tillkom, mellan meddelandena, och en andra array att sammanfläta vid
 * rendering är bara en plats till att få ordningen fel.
 */
type KbForhandsvisningKort = {
  id: string;
  role: "kb-forhandsvisning";
  kalla: "textfil" | "pdf";
  filnamn: string;
  titel: string;
  innehall: string;
  sidor?: number;
  varning?: string | null;
  status: "extraherar" | "forhandsvisning" | "sparar" | "sparad" | "fel";
  fel?: string | null;
};

type ForslagKort = {
  id: string;
  role: "forslag-kort";
  suggestionId: string;
  kind: string;
  rubrik: string;
  brodtext: string;
  status: "oppet" | "sparar" | "sparat" | "avfardar" | "avfardat" | "arende" | "fel";
  fel?: Localized | null;
};

/**
 * Hjälprutans kort (kunskapskortet, felkortet) i samma flöde som bubblorna.
 * Kortets innehåll och tillstånd ägs av HjalpRuta; flödet bär bara platsen.
 */
type HjalpKortPlats = { id: string; role: "hjalp-kort" };

type FeedItem = ChatMessage | KbForhandsvisningKort | ForslagKort | HjalpKortPlats;

/** Hjälpen saknar sin nyckel i miljön (lib/snajp/hjalp.ts, kod "hjalp_av"). */
export const HJALP_AV_TEXT: Localized = {
  sv: "Hjälpen är inte påslagen här ännu. Skriv till snajpsupport@gmail.com så länge.",
  en: "Help is not switched on here yet. Write to snajpsupport@gmail.com in the meantime."
};

/** Rått svar från GET /api/agent/forslag — se components/leads/AgentLarande.tsx,
 * som listar samma resurs i lärande-vyn och tolkar samma content-form. */
type RaForslag = {
  id: string;
  kind: string;
  title: string;
  content:
    | { title?: string; content?: string; gap?: string; icp_adjustment?: string }
    | string;
  status: string;
  created_at: string;
};

function tolkaJson(s: string): Record<string, unknown> {
  try {
    return JSON.parse(s) as Record<string, unknown>;
  } catch {
    return {};
  }
}

function forslagsInnehall(f: RaForslag): { rubrik: string; brodtext: string } {
  const c = typeof f.content === "string" ? tolkaJson(f.content) : f.content;
  if (f.kind === "kb_article") {
    return { rubrik: (c.title as string) || f.title, brodtext: (c.content as string) || "" };
  }
  return {
    rubrik: f.title,
    brodtext: [c.gap, c.icp_adjustment].filter(Boolean).join("\n\n")
  };
}

type FeedbackLage = {
  fas: "vila" | "rattar" | "skickar" | "skickad" | "fel";
  verdict?: "good" | "bad";
  text?: string;
  fel?: Localized;
};

const examplePrompts: Localized[] = [
  {
    sv: "Min faktura drogs två gånger från kortet, vad gör jag?",
    en: "My invoice was charged twice to my card, what do I do?"
  },
  {
    sv: "Mitt paket är försenat och spårningen har inte uppdaterats på fyra dagar.",
    en: "My parcel is late and the tracking has not updated in four days."
  },
  {
    sv: "Jag får felkod E-101 i kassan när jag försöker betala.",
    en: "I get error code E-101 at checkout when I try to pay."
  },
  {
    sv: "Varan kom fram trasig. Jag vill ha pengarna tillbaka NU!",
    en: "The item arrived broken. I want my money back NOW!"
  }
];

/**
 * Testchattens förslag. Demons frågor ovan hör till en påhittad butik (dubbel
 * kortdragning, felkod E-101 i kassan); en nyregistrerad kund som säljer något
 * helt annat fick dem ändå som förslag i sin egen testchatt, och den sista
 * ("pengarna tillbaka NU!") lämnar dessutom över samtalet till en människa
 * och låser testchatten i överlämnat läge. De här passar vilket bolag som
 * helst och besvaras ur kundens egen kunskapsbas.
 */
const testPrompts: Localized[] = [
  { sv: "Vad kan ni hjälpa mig med?", en: "What can you help me with?" },
  { sv: "Vad kostar det?", en: "What does it cost?" },
  { sv: "Hur kommer jag igång?", en: "How do I get started?" },
  { sv: "Hur kommer jag i kontakt med er?", en: "How do I get in touch with you?" }
];

export async function downscaleImage(file: File, maxSize = 1024): Promise<string> {
  const dataUrl = await new Promise<string>((resolve, reject) => {
    const reader = new FileReader();
    reader.onload = () => resolve(String(reader.result));
    reader.onerror = () => reject(new Error("Kunde inte läsa filen")); // inte-copy
    reader.readAsDataURL(file);
  });

  const image = await new Promise<HTMLImageElement>((resolve, reject) => {
    const element = new Image();
    element.onload = () => resolve(element);
    element.onerror = () => reject(new Error("Kunde inte tolka bilden"));
    element.src = dataUrl;
  });

  const scale = Math.min(1, maxSize / Math.max(image.width, image.height));
  if (scale === 1 && dataUrl.length < 1_500_000) {
    return dataUrl;
  }
  const canvas = document.createElement("canvas");
  canvas.width = Math.round(image.width * scale);
  canvas.height = Math.round(image.height * scale);
  canvas.getContext("2d")?.drawImage(image, 0, 0, canvas.width, canvas.height);
  return canvas.toDataURL("image/jpeg", 0.85);
}

/**
 * `tenant` och `session` sätts av den publika supportlänken
 * (/chat/<kund>/<session>). Utan dem beter sig komponenten som demon på
 * marknadsföringssidan gjorde tidigare — samma kod, två användningar.
 */
export type SupportChatProps = {
  tenant?: string;
  session?: string;
  /**
   * Testchatt-fliken (Fas 5, plan 2026-08-28 §6, bd snipe-0r9): samma
   * komponent mot den INLOGGADE tenanten i stället för demo eller en publik
   * länk. Default AV, av flit — den PUBLIKA widgeten (denna komponent utan
   * props, och /chat/[tenant]/[session]) ska aldrig få tummar, filbilaga
   * mot kunskapsbasen eller förslagskort. Slår på fyra saker tillsammans:
   * autentiserad routning (session avgör tenant, ingen slug behövs),
   * is_test: true i chattkroppen, feedback-UI (6.3), och
   * KB-filbilaga/PDF-extraktion/förslagskort (6.4-6.6).
   */
  testMode?: boolean;
  /** Bara i testMode: namnet som visas i chatthuvudet i stället för ett
   * kundvarumärke — det finns inget varumärke i test, bara arbetsytan. */
  workspaceLabel?: string;
  /**
   * "kort" (default) är den fristående rutan med fast meddelandehöjd, som på
   * /chat och marknadssidan. "fyll" fyller förälderns hela höjd — widgetens
   * iframe (/embed) har en egen, varierande höjd och en fast 420px-lista
   * hade lämnat ett dött fält under fältet. Ingen funktionsskillnad i övrigt.
   */
  layout?: "kort" | "fyll";
  /**
   * Hjälprutan (components/snajp/HjalpRuta.tsx, planen 2026-11-25 del 1):
   * den inloggade kundens samtal med SNAJPS egen supportagent. Default AV.
   * Går mot app/api/snajp-support/hjalp/*, där servern sätter identiteten
   * och hjälpens nyckel. Historiken hämtas från servern vid varje montering,
   * inte ur sessionStorage, så samtalet finns kvar efter omladdning och i en
   * ny flik. Rutan har eget huvud, så chattens huvud och meny ritas inte.
   */
  hjalpMode?: boolean;
  /** Bara i hjalpMode: tomt läge (startvalen). */
  hjalpTomt?: (handlingar: { skicka: (fraga: string) => void; fokusera: () => void }) => React.ReactNode;
  /** Bara i hjalpMode: kort som står fast överst (ärenden som väntar på kunden). */
  hjalpFast?: React.ReactNode;
  /** Bara i hjalpMode: id:n för HjalpRutas kort. Ett nytt id läggs sist i flödet. */
  hjalpKort?: readonly string[];
  /** Bara i hjalpMode: ritar kortet med ett id ur hjalpKort. */
  renderHjalpKort?: (id: string) => React.ReactNode;
  /** Bara i hjalpMode: en fråga som skickas vid monteringen. */
  hjalpStartFraga?: string;
  /** Bara i hjalpMode: en fråga som står osänd i fältet (Fråga Snajp i felraden). */
  hjalpUtkast?: string;
  /** Bara i hjalpMode: rutans genvägar ovanför fältet när samtalet har innehåll. */
  hjalpVerktyg?: React.ReactNode;
};

/**
 * Ett id per flik för demon, som saknar session i URL:en.
 *
 * Alla demobesökare delade tidigare EN kundidentitet hos backenden. Så länge
 * agenten bara fick ANTALET tidigare kontakter var det ofarligt. Nu följer
 * utskriften av samtalet med in i prompten, och då hade nästa besökare fått
 * föregående besökares repliker som kontext.
 *
 * Läses vid utskick och inte i en effekt, så att det aldrig finns ett fönster
 * där identiteten är null och adressen blir "null@session.snajp.se".
 */
/**
 * Fel visas som en mening en människa kan agera på — aldrig `error.message`
 * från ett kastat undantag. Den vägen visade tidigare stringifierade
 * Python-undantag ("'ascii' codec can't encode character…") och webbläsarens
 * "Failed to fetch" i den publika chattens röda bubbla. Små pooler i stället
 * för en konstant, så att tre fel i rad inte läser som en papegoja.
 */
const FELTEXTER: Localized[] = [
  {
    sv: "Jag fick inte fram ett svar den här gången. Prova gärna att skicka frågan igen om en liten stund.",
    en: "I could not get an answer this time. Try sending the question again in a little while."
  },
  {
    sv: "Något hakade upp sig på vägen, och frågan kom aldrig hela vägen fram. Skicka den gärna en gång till.",
    en: "Something got stuck on the way and the question never arrived. Please send it once more."
  },
  {
    sv: "Där tappade jag tråden. Ställ gärna frågan igen, eller formulera den på ett annat sätt så gör jag ett nytt försök.",
    en: "I lost the thread there. Ask again, or phrase it another way, and I will try once more."
  }
];

const TIMEOUT_TEXTER: Localized[] = [
  {
    sv: "Det här svaret tog längre tid än det borde. Skicka gärna frågan igen. Andra försöket brukar gå fortare.",
    en: "This answer took longer than it should. Send the question again. The second try is usually faster."
  },
  {
    sv: "Svaret hann inte bli klart. Prova igen om en liten stund, så tar jag det därifrån.",
    en: "The answer did not finish in time. Try again in a little while and I will pick it up from there."
  }
];

function slumpad(texter: Localized[], locale: Locale): string {
  return texter[Math.floor(Math.random() * texter.length)][locale];
}

/** Ett fel vars text är skriven för kunden och därför FÅR visas ordagrant. */
class VisbartFel extends Error {}

const DEMOSESSION = "snajp.demo.session";
const TESTCHATTSESSION = "snajp.testchatt.session";

function demoSessionId(): string {
  // sessionsId kastar aldrig, se lib/sessionslagring.ts.
  return sessionsId(DEMOSESSION);
}

/** Samma mönster som demoSessionId, EGEN nyckel: en testchatt-flik ska inte
 * dela identitet med demon på marknadssidan (skilda sessionStorage-poster i
 * samma webbläsare), och tenanten är ändå alltid den inloggades — sessionen
 * avgör det, inte det här id:t. */
function testchattSessionId(): string {
  return sessionsId(TESTCHATTSESSION);
}

/**
 * Hämtning med tidsgräns. Utan den kunde ett anrop som aldrig fick svar
 * (ett nät som tappar paket, en mobil som byter mast) hålla chatten på
 * "arbetar" hur länge som helst: slingorna nedan räknar försök, inte tid.
 */
async function hamtaMedTidsgrans(url: string, init: RequestInit, ms: number): Promise<Response> {
  const avbryt = new AbortController();
  const timer = setTimeout(() => avbryt.abort(), ms);
  try {
    return await fetch(url, { ...init, signal: avbryt.signal });
  } finally {
    clearTimeout(timer);
  }
}

/** Fel som går över av sig själva: nätet, vår egen tidsgräns, eller ett 5xx. */
function arTransientNatfel(fel: unknown): boolean {
  return (
    fel instanceof TypeError ||
    (fel instanceof DOMException && fel.name === "AbortError") ||
    (fel instanceof HttpJsonError && fel.status >= 500)
  );
}

//: Skickandet av ett meddelande i den anonyma chatten: tidsgräns per försök
//: (en bild på ett långsamt mobilnät tar tid) och pauserna mellan omförsöken.
const SAND_TIDSGRANS_MS = 45_000;
const SANDFORSOK_PAUS_MS = [2000, 5000, 9000];
//: Proxyn gör själv om en jobbfråga i upp till 51 s mot en backend som startar.
//: Klientens gräns är kortare: hellre ett nytt anrop än en flik som väntar.
const POLL_TIDSGRANS_MS = 25_000;
const SAMTAL_TIDSGRANS_MS = 20_000;

//: R1.5 — pollningen mot jobbet ska tåla ett transient 5xx/nätfel under en
//: deploy (Railway rullar en ny container, ett anrop hinner slå fel mitt i)
//: i stället för att direkt ge upp på EN missad kontroll av 90. Tre extra
//: försök, 1/2/4 sekunder, innan felet får gå vidare till den vanliga
//: felhanteringen i send().
const JOBBPOLL_BACKOFF_MS = [1000, 2000, 4000];

type JobbSvar = {
  /** Svarets HTTP-status. Kroppen läses oavsett status, så den måste följa med. */
  httpStatus?: number;
  offline?: boolean;
  error?: string;
  /** Felets kod (GET /api/jobs). Den anonyma chatten visar kodens text, aldrig `error`. */
  error_kod?: string;
  status?: string;
  /** Vad agenten gör just nu, medan jobbet går (lib/snajp/chattfas.ts). */
  fas?: string;
  result?: {
    simulation?: boolean;
    reply: string;
    run_id?: string | null;
    /** Sant när en människa äger samtalet — chattfönstret börjar hämta hennes svar. */
    overlamnad?: boolean;
  };
};

async function hamtaJobbstatusMedRetry(url: string): Promise<JobbSvar> {
  for (let forsok = 0; ; forsok += 1) {
    try {
      const response = await hamtaMedTidsgrans(url, {}, POLL_TIDSGRANS_MS);
      return { ...((await readJsonBody<JobbSvar>(response)) ?? {}), httpStatus: response.status };
    } catch (fel) {
      if (!arTransientNatfel(fel) || forsok >= JOBBPOLL_BACKOFF_MS.length) {
        throw fel;
      }
      await new Promise((resolve) => setTimeout(resolve, JOBBPOLL_BACKOFF_MS[forsok]));
    }
  }
}

export function SupportChat({
  tenant,
  session,
  testMode = false,
  workspaceLabel,
  layout = "kort",
  hjalpMode = false,
  hjalpTomt,
  hjalpFast,
  hjalpKort,
  renderHjalpKort,
  hjalpStartFraga,
  hjalpUtkast,
  hjalpVerktyg
}: SupportChatProps = {}) {
  // Demons varumärke och exempelfrågor gäller demon. På en kunds supportsida är
  // "Nordlys Handel" och frågor om felkoder i kassan direkt vilseledande — de
  // namnger en påhittad butik och ett sortiment kunden inte har. I testMode
  // finns inget varumärke att visa — bara arbetsytans eget namn, om det gavs.
  const tenantConfig = tenant ? getTenant(tenant) : null;
  const { text, locale } = useLocale();
  // Läses i fetch-callbacks via ref, så att de inte behöver locale som beroende:
  // en systembubbla tar språket som gällde när den skrevs.
  const localeRef = useRef<Locale>(locale);
  localeRef.current = locale;
  const brandLabel = testMode
    ? (workspaceLabel ?? text({ sv: "Din arbetsyta", en: "Your workspace" }))
    : (tenantConfig?.visningsnamn ?? tenantConfig?.name ?? "Nordlys Handel");
  const intro = testMode
    ? text({
        sv: "Testa agenten mot din egen kunskapsbas. Körningar här märks som test och räknas inte som kundtrafik.",
        en: "Test the agent against your own knowledge base. Runs here are marked as test and do not count as customer traffic."
      })
    : (tenantConfig?.supportIntro ?? null);
  const prompts = tenantConfig?.supportPrompts ?? (testMode ? testPrompts : examplePrompts).map(text);

  // The poll loop runs up to 90 iterations; without this it keeps writing state
  // after the component is gone.
  //
  // alive ÅTERSTÄLLS i effektkroppen, inte bara i cleanupen: StrictMode i dev
  // monterar om komponenten (mount → unmount → mount), och utan raden blev
  // alive false för alltid efter dubbelmonteringen — varje kodväg som
  // kontrollerar alive.current (offline-omförsöket, jobbpollningen) avbröts
  // då tyst i dev. Samma mönster som `avbrutet` i Dashboard.tsx.
  const alive = useRef(true);
  useEffect(() => {
    alive.current = true;
    return () => { alive.current = false; };
  }, []);
  const [messages, setMessages] = useState<FeedItem[]>([]);
  const [input, setInput] = useState("");
  const [attachment, setAttachment] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  // Sant medan vi ger backenden en andra chans att vakna ur viloläge — då
  // byter arbetsindikatorn text så att väntan har en förklaring.
  const [vaknar, setVaknar] = useState(false);
  const [fas, setFas] = useState<string | null>(null);
  const [mode, setMode] = useState<"unknown" | "simulation" | "live" | "offline">("unknown");
  const scrollRef = useRef<HTMLDivElement>(null);
  const fileRef = useRef<HTMLInputElement>(null);
  const inputRef = useRef<HTMLTextAreaElement>(null);
  // Meddelandet som senast INTE kom fram, med sitt klient-id. Skickas samma
  // text igen går den med samma id, så att backenden känner igen den om det
  // första försöket trots allt hann tas emot.
  const misslyckatRef = useRef<{ text: string; klientId: string; bild: string | null; frageId: string } | null>(null);
  // Testchatt-läget bara nedanför:
  const kbFileRef = useRef<HTMLInputElement>(null);
  const [feedbackByMsg, setFeedbackByMsg] = useState<Record<string, FeedbackLage>>({});
  // Tidpunkten fliken öppnades: förslag som fanns SEDAN INNAN ska inte dyka
  // upp som om agenten just hittade dem (6.6, "tillkommit sedan chatten
  // öppnades"). ID:n för redan visade förslag hindrar dubbletter vid nästa
  // uppdatering.
  const testchattOppnadRef = useRef<number>(Date.now());
  const kandaForslagRef = useRef<Set<string>>(new Set());

  // -- Sömlös överlämning (bd snipe-1fl) ------------------------------------
  // Medarbetarens svar hämtas från samma samtal och visas i samma fönster.
  // Id:na för redan visade rader hindrar dubbletter mellan två hämtningar.
  const visadeRaderRef = useRef<Set<string>>(new Set());
  const pollTimerRef = useRef<ReturnType<typeof setTimeout> | null>(null);
  const pollStartRef = useRef<number>(0);
  useEffect(
    () => () => {
      if (pollTimerRef.current) clearTimeout(pollTimerRef.current);
    },
    []
  );

  /** Samma identitet och samma route-familj som send() använder. */
  const hamtaSamtal = useCallback(async (): Promise<SamtalsSvar | null> => {
    // Hjälprutan: servern vet vem som frågar; kroppen bär ingen identitet.
    const sessionId = hjalpMode ? "" : testMode ? testchattSessionId() : (session ?? demoSessionId());
    const url = hjalpMode
      ? "/api/snajp-support/hjalp/samtal"
      : testMode
        ? "/api/snajp-support/testchatt/samtal"
        : "/api/snajp-support/chat/samtal";
    try {
      const response = await hamtaMedTidsgrans(
        url,
        {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: hjalpMode ? "{}" : JSON.stringify({ customer_email: `${sessionId}@session.snajp.se`, tenant })
        },
        SAMTAL_TIDSGRANS_MS
      );
      if (!response.ok) return null;
      return (await readJsonBody<SamtalsSvar>(response)) ?? null;
    } catch {
      // En missad hämtning är ingenting kunden behöver se — nästa varv försöker igen.
      return null;
    }
  }, [session, tenant, testMode, hjalpMode]);

  const startaPollning = useCallback(() => {
    if (pollTimerRef.current) return;
    pollStartRef.current = Date.now();
    const varv = async () => {
      pollTimerRef.current = null;
      if (!alive.current) return;
      const svar = await hamtaSamtal();
      if (!alive.current) return;
      const nya = (svar?.meddelanden ?? []).filter(
        (rad) => rad.author === "human" && !visadeRaderRef.current.has(rad.id)
      );
      if (nya.length) {
        nya.forEach((rad) => visadeRaderRef.current.add(rad.id));
        setMessages((current) => [
          ...current,
          ...nya.map((rad) => ({ id: rad.id, role: "human" as const, content: rad.content }))
        ]);
      }
      const gatt = Date.now() - pollStartRef.current;
      // Samtalet lämnat tillbaka till agenten, eller fönstret har stått för länge.
      if ((svar && !svar.overlamnad) || gatt > POLL_MAX_MS) return;
      pollTimerRef.current = setTimeout(
        () => void varv(),
        gatt < POLL_TAT_FONSTER_MS ? POLL_TAT_MS : POLL_GLES_MS
      );
    };
    pollTimerRef.current = setTimeout(() => void varv(), POLL_TAT_MS);
  }, [hamtaSamtal]);

  // Återvänder besökaren till sin sessionslänk (eller laddar om fliken) visas
  // hela samtalet igen — inklusive ett medarbetarsvar som kom medan fönstret
  // var stängt. Kunden ska aldrig behöva börja om.
  useEffect(() => {
    // En besökare som aldrig chattat i den här fliken har inget samtal att hämta.
    // Förut gick frågan till backenden ändå, vid varje visning av startsidan
    // (där chatten ligger långt ned): ett onödigt anrop per besök, och ett rött
    // konsolfel hos besökaren om backenden just då startade om. En sessionslänk
    // (`session`) hämtas alltid.
    // Hjälprutans samtal bor på servern under den inloggades identitet och
    // hämtas alltid: det ska finnas kvar efter omladdning och i en ny flik.
    if (!hjalpMode && !session && !harSessionsId(testMode ? TESTCHATTSESSION : DEMOSESSION)) return;
    let avbruten = false;
    void (async () => {
      const svar = await hamtaSamtal();
      if (avbruten || !svar?.meddelanden?.length) return;
      const rader = svar.meddelanden;
      rader.forEach((rad) => visadeRaderRef.current.add(rad.id));
      setMessages((current) => {
        const historik = rader.map((rad) => ({ id: rad.id, role: tillChattRoll(rad.author), content: rad.content }));
        if (!current.length) return historik;
        // Ett kort som hjälprutan öppnade innan historiken kom ställs efter den.
        if (hjalpMode && current.every((item) => item.role === "hjalp-kort")) return [...historik, ...current];
        return current;
      });
      if (svar.overlamnad) startaPollning();
    })();
    return () => {
      avbruten = true;
    };
  }, [hamtaSamtal, startaPollning, session, testMode, hjalpMode]);

  // Hjälprutans kort läggs sist i flödet när de öppnas, i den ordning de kom.
  // Ett kort som rutan tagit bort (avbrutet) tas bort också här, så att ingen
  // tom plats blir kvar och tomt läge kommer tillbaka när flödet är tomt.
  useEffect(() => {
    if (!hjalpMode) return;
    const onskade = new Set(hjalpKort ?? []);
    setMessages((current) => {
      const kvar = current.filter((item) => item.role !== "hjalp-kort" || onskade.has(item.id));
      const finns = new Set(kvar.map((item) => item.id));
      const nya = (hjalpKort ?? []).filter((id) => !finns.has(id));
      if (!nya.length && kvar.length === current.length) return current;
      return [...kvar, ...nya.map((id): HjalpKortPlats => ({ id, role: "hjalp-kort" }))];
    });
  }, [hjalpMode, hjalpKort]);


  useEffect(() => {
    // Bara när det finns meddelanden att scrolla till. På en tom chatt scrollade
    // detta förbi introtexten och startfrågorna, vilket på smala skärmar såg ut
    // som att sidan var avklippt i överkant.
    if (messages.length === 0) {
      return;
    }
    scrollRef.current?.scrollTo({ top: scrollRef.current.scrollHeight, behavior: "smooth" });
  }, [messages, busy]);

  // Chatten har slutat vänta aktivt, men jobbet får ta upp till tio minuter.
  // Svaret hämtas vidare i bakgrunden medan fältet är upplåst, och läggs in
  // efter sin fråga när det kommer. Förut visades ett sent svar aldrig, bara
  // efter en omladdning (2026-12-01).
  const hamtaSentSvar = useCallback(
    async (jobbadress: string, frageId: string, vanteId: string, kontakt: string) => {
      for (let forsok = 0; forsok < EFTERPOLL_FORSOK; forsok += 1) {
        await new Promise((resolve) => setTimeout(resolve, EFTERPOLL_PAUS_MS));
        if (!alive.current) return;
        let jobb: JobbSvar;
        try {
          jobb = await hamtaJobbstatusMedRetry(jobbadress);
        } catch {
          // Nätet eller backenden krånglar just nu. Nästa försök om fem sekunder.
          continue;
        }
        if (!alive.current) return;
        const utfall = efterpollUtfall(jobb);
        if (utfall === "vantar") continue;
        if (utfall === "klart" && jobb.result) {
          const resultat = jobb.result;
          setMessages((nu) =>
            resultat.reply
              ? laggInSvar(
                  nu,
                  frageId,
                  { id: crypto.randomUUID(), role: "agent", content: resultat.reply, meta: resultat },
                  vanteId
                )
              : nu.filter((m) => m.id !== vanteId)
          );
          if (resultat.overlamnad) {
            startaPollning();
          }
          return;
        }
        break;
      }
      // Jobbet föll, finns inte längre, eller blev aldrig klart: väntebeskedet
      // byts mot det allmänna, så att besökaren vet att frågan får ställas om.
      setMessages((nu) =>
        nu.map((m) =>
          m.id === vanteId ? { ...m, content: chattbesked("allmant", localeRef.current) + kontakt } : m
        )
      );
    },
    [startaPollning]
  );

  const send = useCallback(
    async (messageText: string) => {
      const trimmed = messageText.trim();
      if (!trimmed || busy) {
        return;
      }
      // Samma text som nyss inte kom fram är ett omförsök: samma klient-id,
      // samma bild, och ingen andra bubbla för samma fråga.
      const omforsok =
        misslyckatRef.current && misslyckatRef.current.text === trimmed ? misslyckatRef.current : null;
      const klientId = omforsok?.klientId ?? crypto.randomUUID();
      const bild = omforsok ? omforsok.bild : attachment;
      // Frågans id i samtalet: ett sent svar läggs in efter just den bubblan.
      const frageId = omforsok?.frageId ?? crypto.randomUUID();
      misslyckatRef.current = null;
      if (!omforsok) {
        const userMessage: ChatMessage = {
          id: frageId,
          role: "user",
          content: trimmed,
          imagePreview: bild ?? undefined
        };
        setMessages((current) => [...current, userMessage]);
      }
      setInput("");
      const attachments = bild ? [{ data_url: bild }] : [];
      setAttachment(null);
      setBusy(true);
      setFas(null);
      // Sant när backenden tagit emot frågan (ett jobb finns). Före det har
      // ingenting sparats någonstans, och texten läggs tillbaka i fältet.
      let mottaget = false;
      // Kundens egna kontaktvägar efter ett fel, så att besökaren alltid har
      // en väg fram. Bara i en kunds chatt: demon och arbetsytan har ingen kund.
      const kontaktrad = (): string => {
        const foretag = tenantConfig?.company;
        if (!foretag || testMode || hjalpMode) return "";
        const vagar = [foretag.email, foretag.phones[0]].filter(Boolean);
        if (!vagar.length) return "";
        return {
          sv: ` Du når oss också direkt på ${vagar.join(" eller ")}.`,
          en: ` You can also reach us directly at ${vagar.join(" or ")}.`
        }[localeRef.current];
      };

      // Den anonyma chatten (widgeten, kundernas chattlänkar och demon) visar
      // bara besked ur chattens egen tabell (lib/snajp/chattbesked.ts), på
      // besökarens språk. Serverns text, statuskoder och webbläsarens
      // felmeddelanden når aldrig en kunds kund. Testchatten och hjälprutan
      // har inloggade användare och behåller sina texter.
      const anonym = !hjalpMode && !testMode;
      const besked = (kod: unknown, annars: () => string): string =>
        anonym ? chattbesked(kod, localeRef.current) : annars();
      // Adressen jobbet hämtas från, sparad för hämtningen i bakgrunden.
      let jobbadress = "";

      try {
        const posta = async () => {
          // Testchatt går via en EGEN, autentiserad proxy: tenanten kommer
          // ur sessionen (proxyAsTenant), inte ur en slug som klienten
          // skickar — den publika /chat-routen är anonym med flit
          // (INV-SEC-010) och löser bara kända, konfigurerade tenants.
          //
          // Hjälprutan har sin egen väg med samma resonemang, och servern
          // skriver om kroppen (lib/snajp/hjalp.ts): bara texten, bilden och
          // sidans sökväg följer med härifrån. Sökvägen säger vilket av Snajps
          // två gränssnitt kunden står i, så att svaret beskriver rätt knappar.
          // Söksträngen följer med bredvid (`sok`), men servern behåller bara
          // värden ur fasta listor (fliken, vyn) och gör ett id till att en panel
          // är öppen (lib/snajp/hjalplage.ts). Ingenting ur den når agenten som text.
          if (hjalpMode) {
            // Kundens signerade tal (planen 2026-12-04 del K), hämtade på kundens
            // egen väg och skickade med orörda. Null när talen inte går att få:
            // frågan går då fram utan dem (lib/snajp/lagesbildKlient.ts).
            const lagesbild = await hamtaLagesbild();
            const response = await fetch("/api/snajp-support/hjalp", {
              method: "POST",
              headers: { "Content-Type": "application/json" },
              body: JSON.stringify({
                message: trimmed,
                attachments,
                sida: window.location.pathname.slice(0, 300),
                sok: window.location.search.slice(0, 1000),
                sprak: localeRef.current,
                ...(lagesbild ? { lagesbild } : {})
              })
            });
            const payload =
              (await readJsonBody<{
                offline?: boolean;
                error?: string;
                detail?: string;
                job_id?: string;
                kod?: string;
              }>(response)) ?? {};
            return { response, payload };
          }
          const chatUrl = testMode ? "/api/snajp-support/testchatt" : "/api/snajp-support/chat";
          const sessionId = testMode ? testchattSessionId() : (session ?? demoSessionId());
          const response = await hamtaMedTidsgrans(
            chatUrl,
            {
            method: "POST",
            headers: { "Content-Type": "application/json" },
            body: JSON.stringify({
              message: trimmed,
              // Samma id vid varje omförsök av just det här meddelandet:
              // backenden ger då samma jobb tillbaka i stället för att låta
              // agenten svara två gånger (app/api/chat.py, klient_id).
              klient_id: klientId,
              channel: "web",
              // En besökare identifieras av sitt session-id tills hen uppger något
              // mer. Demon får ett eget id per flik (demoSession) i stället för en
              // delad identitet, så att ingen ser spår av föregående besökare.
              // Testchatten har sin egen sessionsnyckel av samma skäl.
              customer_email: `${sessionId}@session.snajp.se`,
              customer_name: testMode ? "Testchatt" : session ? "Webbesökare" : "Demo Kund", // inte-copy
              session_key: sessionId,
              tenant,
              attachments,
              // Fas 5.1/6.1: märker körningen i agent_runs, se
              // app/api/schemas.ChatRequest.is_test. Alltid false utanför
              // testMode — ingen annan anropare ska kunna sätta den.
              is_test: testMode
            })
            },
            SAND_TIDSGRANS_MS
          );
          // readJsonBody behåller offline-läget (503 med `offline: true`) som ett
          // läge i UI:t, men kastar läsbart om kroppen är tom eller inte JSON.
          const payload =
            (await readJsonBody<{
              offline?: boolean;
              error?: string;
              /** FastAPI:s HTTPException lägger texten i `detail`, inte `error`.
               *  Rate limit-429:an (chat.py) går den vägen; LLM-kvotens 429 går
               *  via `error`. Båda ska nå användaren — se throw nedan. */
              detail?: string;
              job_id?: string;
              kod?: string;
            }>(response)) ?? {};
          return { response, payload };
        };

        // Offline betyder oftast kallstart eller en deploy, och det läker av
        // sig själv inom en minut. Nya försök i det tysta — med en förklarande
        // arbetstext — är bättre än att direkt be besökaren försöka själv.
        //
        // Den anonyma chatten gör också om ett anrop som aldrig fick svar
        // (nätfel, tidsgräns, 5xx), tre gånger med växande paus. Det är
        // ofarligt där, eftersom klient-id:t gör att backenden ger samma jobb
        // tillbaka om det första försöket hann fram. Testchatten och
        // hjälprutan har inget sådant skydd på sina vägar och gör bara om det
        // som säkert inte kördes: offline-svaret, en gång.
        const kanGorasOm = !hjalpMode && !testMode;
        const pauser = kanGorasOm ? SANDFORSOK_PAUS_MS : [5000];
        let svar: Awaited<ReturnType<typeof posta>> | null = null;
        let natfel: unknown = null;
        try {
          for (let forsok = 0; ; forsok += 1) {
            natfel = null;
            try {
              svar = await posta();
            } catch (fel) {
              if (!kanGorasOm || !arTransientNatfel(fel)) throw fel;
              natfel = fel;
              svar = null;
            }
            const trasigt = svar === null || svar.payload.offline === true;
            if (!trasigt || forsok >= pauser.length) break;
            setVaknar(true);
            await new Promise((resolve) => setTimeout(resolve, pauser[forsok]));
            if (!alive.current) return;
          }
        } finally {
          setVaknar(false);
        }
        if (svar === null) throw natfel;
        const { response, payload } = svar;

        if (payload.offline) {
          setMode("offline");
          setMessages((current) => [
            ...current,
            {
              id: crypto.randomUUID(),
              role: "system",
              content:
                besked(
                  "offline",
                  () =>
                    payload.error ??
                    {
                      sv: "Assistenten är inte tillgänglig just nu. Försök gärna igen om en liten stund.",
                      en: "The assistant is not available right now. Please try again in a little while."
                    }[localeRef.current]
                ) + kontaktrad()
            }
          ]);
          return;
        }
        if (hjalpMode && payload.kod === "hjalp_av") {
          // Hjälpens nyckel saknas i miljön: ett läge, inte "försök igen".
          throw new VisbartFel(HJALP_AV_TEXT[localeRef.current]);
        }
        if (!response.ok || !payload.job_id) {
          // 429 bär backendens egen, väl formulerade text. Allt annat får en
          // kuraterad mening — payload.error kan i värsta fall vara teknisk.
          // Uppmätt i drift 2026-08-27: rate limit-429:an kommer som `detail`
          // (FastAPI HTTPException), LLM-kvotens som `error` — utan båda
          // fälten visades "Okänt fel" i stället för kvottexten.
          const kvottext = payload.error ?? payload.detail;
          // 403 hör hit sedan avtalsgrinden (snajp-support/app/avtalsgrind.py):
          // dess detail är en kundvänd mening, och "försök igen om en stund"
          // hade varit fel besked för en stängd dörr.
          throw new VisbartFel(
            besked(kodUrSvar(response.status, payload), () =>
              (response.status === 429 || response.status === 403) && kvottext
                ? kvottext
                : slumpad(FELTEXTER, localeRef.current)
            )
          );
        }

        // Frågan är mottagen: härifrån finns den hos backenden, också om
        // svaret skulle dröja eller pollningen fela.
        mottaget = true;

        for (let attempt = 0; attempt < POLL_FORSOK; attempt += 1) {
          await new Promise((resolve) => setTimeout(resolve, pollpaus(attempt)));
          // Tenanten måste med: jobbet skapades med kundens nyckel, och utan
          // den pollar vi demo-tenanten där jobbet inte finns. Testchatten
          // har sin egen, autentiserade pollningsroute (session avgör
          // tenanten, ingen ?tenant= behövs eller godtas där).
          const jobUrl = hjalpMode
            ? `/api/snajp-support/hjalp/jobb/${encodeURIComponent(payload.job_id)}`
            : testMode
            ? `/api/snajp-support/testchatt/jobb/${payload.job_id}`
            : tenant
              ? `/api/snajp-support/jobs/${payload.job_id}?tenant=${encodeURIComponent(tenant)}`
              : `/api/snajp-support/jobs/${payload.job_id}`;
          // R1.5: retry med backoff INUTI varje pollningsförsök — en enstaka
          // transient 5xx/nätfel under en deploy ska inte avsluta hela
          // väntan, bara den här kontrollen.
          jobbadress = jobUrl;
          const job = await hamtaJobbstatusMedRetry(jobUrl);
          if (job.httpStatus === 404) {
            // Jobbet finns inte längre (städat, eller backenden startade om
            // utan sitt jobblager). Det kommer inte tillbaka: säg det nu, i
            // stället för att fråga efter det i tre minuter till.
            throw new VisbartFel(besked("allmant", () => slumpad(FELTEXTER, localeRef.current)));
          }
          if (job.httpStatus === 429) {
            // Proxyns skurspärr. Vänta ut den i stället för att fråga tätare.
            await new Promise((resolve) => setTimeout(resolve, 5000));
            if (!alive.current) return;
            continue;
          }
          if (job.offline) {
            setMode("offline");
            setMessages((current) => [
              ...current,
              {
                id: crypto.randomUUID(),
                role: "system",
                content:
                  besked(
                    "offline",
                    () =>
                      job.error ??
                      {
                        sv: "Supporten är inte tillgänglig just nu. Försök igen om en stund.",
                        en: "Support is not available right now. Try again in a moment."
                      }[localeRef.current]
                  ) + kontaktrad()
              }
            ]);
            return;
          }
          if (!alive.current) return;
          if (job.fas) {
            setFas(job.fas);
          } else if (job.status === "processing") {
            // Frågan har lämnat kön men agenten har inte börjat sitt första
            // steg: "står på tur" ska inte stå kvar.
            setFas((nu) => (nu === "ko" ? null : nu));
          }
          if (job.status === "completed" && job.result) {
            // Lokal bindning: inuti setMessages-callbacken kan TS inte behålla
            // avsmalningen av job.result.
            const resultat = job.result;
            setMode(resultat.simulation ? "simulation" : "live");
            // Tomt svar = en medarbetare är redan i samtalet och agenten
            // tiger (bd snipe-1fl). Ingen tom bubbla — svaret kommer från
            // människan, via pollningen nedan.
            if (resultat.reply) {
              setMessages((current) => [
                ...current,
                {
                  id: crypto.randomUUID(),
                  role: "agent",
                  content: resultat.reply,
                  meta: resultat
                }
              ]);
            }
            if (resultat.overlamnad) {
              startaPollning();
            }
            // Fas 5.6: agentens föreslagna KB-ändringar dyker upp som kort
            // strax efter svaret. En bakgrundshämtning som inte blockerar
            // eller kan fela chatten — förslag är en bonus i flödet.
            if (testMode) {
              void uppdateraForslag();
            }
            return;
          }
          if (job.status === "failed") {
            // job.error var tidigare det stringifierade Python-undantaget och
            // visades ordagrant — därför kastades det bort och en slumpad
            // "försök igen"-mening visades i stället. Det skyddet blev en
            // lögn vid kreditslut: backenden skrev ärligt "vi har larmats och
            // fyller på", och kunden läste "skicka frågan igen" (testaren
            // 2026-09-13). Sedan dess sätter chattjobbets felväg
            // (app/api/chat.py:_process) BARA kuraterade meningar, och
            // GET /api/jobs översätter leverantörens råtext vid läsning
            // (kvotfel.oversatt_felstext). Backendens text vinner alltså när
            // den finns; poolen är reserven för ett jobb utan feltext.
            const backendtext = typeof job.error === "string" ? job.error.trim() : "";
            throw new VisbartFel(
              besked(job.error_kod ?? "allmant", () => backendtext || slumpad(FELTEXTER, localeRef.current))
            );
          }
        }
        if (anonym && jobbadress) {
          // Svaret dröjer, men jobbet lever. Besökaren får veta det, fältet
          // låses upp, och svaret hämtas vidare i bakgrunden.
          const vanteId = crypto.randomUUID();
          setMessages((current) => [
            ...current,
            { id: vanteId, role: "system", content: chattbesked("vantar_lange", localeRef.current) }
          ]);
          void hamtaSentSvar(jobbadress, frageId, vanteId, kontaktrad());
          return;
        }
        throw new VisbartFel(slumpad(TIMEOUT_TEXTER, localeRef.current));
      } catch (error) {
        // VisbartFel är skrivet för kunden. HttpJsonError/AbortError/TypeError
        // får sina svenska texter via felmeddelande. Allt annat — okända
        // undantag med tekniska meddelanden — blir en kuraterad mening, och
        // detaljen går till konsolen i stället för till chattbubblan.
        if (!(error instanceof VisbartFel)) {
          console.error("SupportChat:", error);
        }
        const content =
          error instanceof VisbartFel
            ? error.message
            : besked("allmant", () =>
                error instanceof HttpJsonError || (error instanceof DOMException && error.name === "AbortError") || error instanceof TypeError
                  ? felmeddelande(error, slumpad(FELTEXTER, localeRef.current))
                  : slumpad(FELTEXTER, localeRef.current)
              );
        setMessages((current) => [
          ...current,
          { id: crypto.randomUUID(), role: "system", content: content + kontaktrad() }
        ]);
      } finally {
        setBusy(false);
        if (!mottaget) {
          // Frågan kom aldrig fram. Texten läggs tillbaka i fältet (om
          // besökaren inte redan börjat skriva något nytt), så att den inte
          // behöver skrivas om, och nästa försök känns igen som samma fråga.
          misslyckatRef.current = { text: trimmed, klientId, bild, frageId };
          setInput((nu) => nu || trimmed);
        }
      }
    },
    // uppdateraForslag är MEDVETET inte med här: den deklareras längre ned i
    // komponenten (efter send), så en referens till den i den här arrayen
    // hade evaluerats innan den konstanten är initierad — en TDZ-krasch vid
    // varje rendering, inte bara en saknad lint-rad. send() anropar den
    // ändå korrekt, eftersom anropet sker långt efter att hela komponenten
    // (och därmed uppdateraForslag) har initierats klart.
    [attachment, busy, testMode, hjalpMode, startaPollning, hamtaSentSvar]
  );

  // Förhandsvisningen öppnar rutan mitt i en fråga. En gång per montering.
  const startFragaSkickadRef = useRef(false);
  useEffect(() => {
    if (!hjalpMode || !hjalpStartFraga || startFragaSkickadRef.current) return;
    startFragaSkickadRef.current = true;
    void send(hjalpStartFraga);
  }, [hjalpMode, hjalpStartFraga, send]);

  // Fråga Snajp i felraden: frågan om kravet står i fältet men skickas inte. Kunden
  // skickar den själv, eller skriver om den; det kunden redan skrivit skrivs inte över.
  useEffect(() => {
    if (!hjalpMode || !hjalpUtkast) return;
    setInput((nu) => nu || hjalpUtkast);
  }, [hjalpMode, hjalpUtkast]);

  const onFile = useCallback(async (file: File | undefined) => {
    if (!file) {
      return;
    }
    if (!file.type.startsWith("image/")) {
      return;
    }
    try {
      setAttachment(await downscaleImage(file));
    } catch {
      setAttachment(null);
    }
  }, []);

  // -- Testchatt-läget: KB-filbilaga (6.4/6.5) -----------------------------

  const laggTillIKb = useCallback(
    async (kortId: string) => {
      const kort = messages.find((item) => item.id === kortId);
      if (!kort || kort.role !== "kb-forhandsvisning") return;
      setMessages((current) =>
        current.map((item) =>
          item.id === kortId && item.role === "kb-forhandsvisning" ? { ...item, status: "sparar", fel: null } : item
        )
      );
      try {
        // Samma väg Kunskapsbas-inställningarna använder (POST /api/kb, se
        // components/settings/Kunskapsbas.tsx) — människans klick HÄR är
        // godkännandet, INV-LEARN-001 hålls: agenten skriver ingenting själv.
        const response = await fetch("/api/snajp-support/kb", {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify({ articles: [{ title: kort.titel, content: kort.innehall }] })
        });
        const kropp = await readJsonBody<{ error?: string; detail?: string }>(response);
        if (!response.ok) {
          throw new Error(
            kroppsbesked(kropp) ??
              {
                sv: "Texten gick inte att spara. Försök igen om en stund.",
                en: "The text could not be saved. Try again in a moment."
              }[localeRef.current]
          );
        }
        setMessages((current) =>
          current.map((item) =>
            item.id === kortId && item.role === "kb-forhandsvisning" ? { ...item, status: "sparad" } : item
          )
        );
      } catch (cause) {
        setMessages((current) =>
          current.map((item) =>
            item.id === kortId && item.role === "kb-forhandsvisning"
              ? { ...item, status: "fel", fel: felmeddelande(cause) }
              : item
          )
        );
      }
    },
    [messages]
  );

  const hanteraPdf = useCallback(async (file: File) => {
    // Kunden ser gränsen direkt, före uppladdningen — backendens
    // MAX_PDF_BYTES (app/api/kb.py) är den exakta, verkställda kontrollen.
    if (file.size > 8 * 1024 * 1024) {
      setMessages((current) => [
        ...current,
        {
          id: crypto.randomUUID(),
          role: "system",
          content: {
            sv: `${file.name} är för stor. Taket för PDF är ungefär 8 MB.`,
            en: `${file.name} is too large. The limit for PDF is about 8 MB.`
          }[localeRef.current]
        }
      ]);
      return;
    }
    const kortId = crypto.randomUUID();
    setMessages((current) => [
      ...current,
      {
        id: kortId,
        role: "kb-forhandsvisning",
        kalla: "pdf",
        filnamn: file.name,
        titel: file.name.replace(/\.[^.]+$/, ""),
        innehall: "",
        status: "extraherar"
      }
    ]);
    try {
      const dataUrl = await new Promise<string>((resolve, reject) => {
        const reader = new FileReader();
        reader.onload = () => resolve(String(reader.result));
        reader.onerror = () =>
          reject(
            new Error({ sv: "Kunde inte läsa filen.", en: "Could not read the file." }[localeRef.current])
          );
        reader.readAsDataURL(file);
      });
      const response = await fetch("/api/snajp-support/kb/extrahera", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ filename: file.name, data_url: dataUrl })
      });
      const kropp = await readJsonBody<{
        text?: string;
        sidor?: number;
        varning?: string | null;
        error?: string;
        detail?: string;
      }>(response);
      if (!response.ok) {
        throw new Error(
          kroppsbesked(kropp) ??
            {
              sv: "PDF:en gick inte att läsa. Prova en annan fil, eller klistra in texten.",
              en: "The PDF could not be read. Try another file, or paste the text."
            }[localeRef.current]
        );
      }
      setMessages((current) =>
        current.map((item) =>
          item.id === kortId && item.role === "kb-forhandsvisning"
            ? {
                ...item,
                status: "forhandsvisning",
                innehall: kropp?.text ?? "",
                sidor: kropp?.sidor,
                varning: kropp?.varning ?? null
              }
            : item
        )
      );
    } catch (cause) {
      setMessages((current) =>
        current.map((item) =>
          item.id === kortId && item.role === "kb-forhandsvisning"
            ? { ...item, status: "fel", fel: felmeddelande(cause) }
            : item
        )
      );
    }
  }, []);

  const onKbFile = useCallback(
    async (file: File | undefined) => {
      if (!file) return;
      const namn = file.name;
      if (namn.toLowerCase().endsWith(".pdf")) {
        await hanteraPdf(file);
        return;
      }
      if (!läsbar(namn)) {
        setMessages((current) => [
          ...current,
          {
            id: crypto.randomUUID(),
            role: "system",
            content: {
              sv: `Filformatet stöds inte. Läsbara format är ${LÄSBARA.join(", ")} samt PDF.`,
              en: `The file format is not supported. Readable formats are ${LÄSBARA.join(", ")} and PDF.`
            }[localeRef.current]
          }
        ]);
        return;
      }
      // KLIENTSIDIG läsning, exakt som components/settings/Kunskapsbas.tsx —
      // innehållet går ALDRIG in i chattmeddelandet, bara till förhands-
      // visningskortet nedan.
      const innehall = (await file.text()).trim();
      if (!innehall) {
        setMessages((current) => [
          ...current,
          { id: crypto.randomUUID(), role: "system", content: `${namn} verkar vara tom och lades inte till.` }
        ]);
        return;
      }
      setMessages((current) => [
        ...current,
        {
          id: crypto.randomUUID(),
          role: "kb-forhandsvisning",
          kalla: "textfil",
          filnamn: namn,
          titel: namn.replace(/\.[^.]+$/, ""),
          innehall,
          status: "forhandsvisning"
        }
      ]);
    },
    [hanteraPdf]
  );

  // -- Testchatt-läget: agentens förslag (6.6) -----------------------------

  const uppdateraForslag = useCallback(async () => {
    try {
      const response = await fetch("/api/snajp-support/agent/forslag?status=ny", { cache: "no-store" });
      if (!response.ok) return;
      const kropp = await readJsonBody<{ suggestions?: RaForslag[] }>(response);
      const nya = (kropp?.suggestions ?? []).filter((f) => {
        if (kandaForslagRef.current.has(f.id)) return false;
        const tid = new Date(f.created_at).getTime();
        return Number.isFinite(tid) && tid > testchattOppnadRef.current;
      });
      if (nya.length === 0 || !alive.current) return;
      nya.forEach((f) => kandaForslagRef.current.add(f.id));
      setMessages((current) => [
        ...current,
        ...nya.map((f): ForslagKort => {
          const { rubrik, brodtext } = forslagsInnehall(f);
          return {
            id: crypto.randomUUID(),
            role: "forslag-kort",
            suggestionId: f.id,
            kind: f.kind,
            rubrik,
            brodtext,
            status: "oppet"
          };
        })
      ]);
    } catch {
      // Förslag är en bonus i flödet, inte en kritisk väg — chatten ska
      // fungera precis lika bra om den här hämtningen misslyckas tyst.
    }
  }, []);

  const avgorForslag = useCallback(async (kortId: string, suggestionId: string, handling: "godkann" | "avfard" | "arende") => {
    setMessages((current) =>
      current.map((item) =>
        item.id === kortId && item.role === "forslag-kort"
          ? { ...item, status: handling === "avfard" ? "avfardar" : "sparar", fel: null }
          : item
      )
    );
    try {
      const slutt = handling === "arende" ? "arende" : handling;
      const response = await fetch(`/api/snajp-support/agent/forslag/${suggestionId}/${slutt}`, {
        method: "POST"
      });
      if (!response.ok) {
        throw new Error();
      }
      setMessages((current) =>
        current.map((item) =>
          item.id === kortId && item.role === "forslag-kort"
            ? {
                ...item,
                status: handling === "godkann" ? "sparat" : handling === "arende" ? "arende" : "avfardat"
              }
            : item
        )
      );
    } catch {
      setMessages((current) =>
        current.map((item) =>
          item.id === kortId && item.role === "forslag-kort"
            ? { ...item, status: "fel", fel: { sv: "Kunde inte spara. Försök igen.", en: "Could not save. Try again." } }
            : item
        )
      );
    }
  }, []);

  // -- Testchatt-läget: feedback per svar (6.3) ----------------------------

  const uppdateraFeedback = useCallback((messageId: string, patch: Partial<FeedbackLage>) => {
    setFeedbackByMsg((current) => ({
      ...current,
      [messageId]: { ...(current[messageId] ?? { fas: "vila" }), ...patch }
    }));
  }, []);

  const skickaFeedback = useCallback(
    async (messageId: string, runId: string, verdict: "good" | "bad", correctedOutput?: string) => {
      uppdateraFeedback(messageId, { fas: "skickar", verdict });
      try {
        const response = await fetch("/api/snajp-support/agent/feedback", {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify({
            run_id: runId,
            verdict,
            corrected_output: correctedOutput?.trim() ? correctedOutput.trim() : undefined
          })
        });
        if (!response.ok) {
          throw new Error();
        }
        uppdateraFeedback(messageId, { fas: "skickad", verdict });
      } catch {
        uppdateraFeedback(messageId, {
          fas: "fel",
          verdict,
          fel: { sv: "Kunde inte skicka. Försök igen.", en: "Could not send. Try again." }
        });
      }
    },
    [uppdateraFeedback]
  );

  // Bara uppe eller nere. Om svaret kom från en riktig modell eller en simulering
  // är vår information, inte kundens — "Online · Live-AI" bredvid företagsnamnet
  // säger ingenting kunden kan använda och avslöjar hur vi kör tjänsten.
  const statusLabel =
    mode === "offline"
      ? text({ sv: "Offline", en: "Offline" })
      : text({ sv: "Online", en: "Online" });

  return (
    <div
      className={cn(
        "overflow-hidden bg-paper",
        layout === "fyll" ? "flex h-full min-h-0 flex-col" : "rounded-card"
      )}
    >
      {/* Hjälprutan bär huvudet själv (namnet, AI-upplysningen och flikarna). */}
      {hjalpMode ? null : (
      <div className="flex items-center justify-between gap-4 bg-paper2/70 px-5 py-4">
        <div className="flex items-center gap-3">
          <span className="relative flex h-2.5 w-2.5">
            <span
              className={cn(
                "absolute inline-flex h-full w-full animate-ping rounded-full opacity-60",
                mode === "offline" ? "bg-danger" : "bg-moss"
              )}
            />
            <span
              className={cn(
                "relative inline-flex h-2.5 w-2.5 rounded-full",
                mode === "offline" ? "bg-danger" : "bg-moss"
              )}
            />
          </span>
          {/* AI-upplysningen (AI-förordningen art. 50.1) står i huvudet och
              inte i menyn: huvudet syns före och under hela samtalet, också i
              kundernas inbäddade widget. Kod, aldrig modellens ord. */}
          <p className="text-sm font-semibold">
            {/* På en kunds chatt står kundens namn, inte vårt (TENANTS.md:
                inget "Snajp" utom "Powered by Snajp"). */}
            {tenantConfig && !testMode ? brandLabel : "Snajp Support"}
            <span className="ml-2 font-normal text-ink-subtle">
              {text({ sv: "AI-assistent", en: "AI assistant" })} · {statusLabel}
            </span>
          </p>
        </div>
        <div className="flex items-center gap-3">
          {tenantConfig && !testMode ? null : (
            <span className="hidden text-sm text-ink-subtle md:block">{brandLabel}</span>
          )}
          {/* Menyn sitter i chattens huvud och inte i sidfoten: den som vill
              anmäla ett felaktigt svar eller läsa dataskyddstexten letar
              uppåt, inte nedanför en scrollande meddelandelista. */}
          <AgentMenu yta="kundservice" kontext={tenant ? `tenant=${tenant}` : "demo"} />
        </div>
      </div>
      )}

      <div
        ref={scrollRef}
        // En skärmläsare ska få veta att ett svar kommit utan att besökaren
        // letar efter det: nya meddelanden läses upp, ett i taget.
        role="log"
        aria-live="polite"
        aria-label={text({ sv: "Samtal", en: "Conversation" })}
        className={cn(
          hjalpMode
            ? "space-y-4 overflow-y-auto px-4 py-4"
            : // Widgetens panel är 600 px hög: med py-6 fick tomt läge (intro och
              // fem startfrågor) en rullist för några pixlars skull.
              layout === "fyll"
              ? "space-y-4 overflow-y-auto px-5 py-3"
              : "space-y-4 overflow-y-auto px-5 py-6",
          layout === "fyll" ? "min-h-0 flex-1" : "h-[420px]"
        )}
      >
        {hjalpMode && hjalpFast ? hjalpFast : null}

        {hjalpMode && messages.length === 0 ? (
          hjalpTomt?.({
            skicka: (fraga) => void send(fraga),
            fokusera: () => inputRef.current?.focus()
          }) ?? null
        ) : messages.length === 0 ? (
          // m-auto i stället för justify-center: i en scrollcontainer gör
          // justify-center att överskottet ovanför blir oåtkomligt, och vid 320px
          // kapades introtextens första rad. Auto-marginaler centrerar när det
          // finns plats och släpper taget när det inte gör det.
          <div className="flex min-h-full flex-col items-center text-center">
            <div className="m-auto flex flex-col items-center gap-5 py-2">
            <p className="max-w-md text-[0.9375rem] leading-6 text-ink-muted">
              {intro ??
                text({
                  sv: "Du kan också ladda upp en skärmdump eller en bild på en skadad vara.",
                  en: "You can also upload a screenshot or a photo of a damaged item."
                })}
            </p>
            <div className="flex max-w-lg flex-wrap justify-center gap-2">
              {prompts.map((prompt) => (
                <button
                  key={prompt}
                  type="button"
                  onClick={() => send(prompt)}
                  className="focus-ring min-h-11 rounded-input bg-paper2/80 px-3 py-2 text-left text-[0.8125rem] leading-5 text-ink-muted transition-colors hover:bg-paper2 hover:text-ink"
                >
                  {prompt}
                </button>
              ))}
            </div>
            </div>
          </div>
        ) : null}

        {messages.map((message) => {
          if (message.role === "hjalp-kort") {
            return hjalpMode && renderHjalpKort ? <div key={message.id}>{renderHjalpKort(message.id)}</div> : null;
          }
          if (message.role === "kb-forhandsvisning") {
            return <KbForhandsvisningKortVy key={message.id} kort={message} onLaggTill={() => void laggTillIKb(message.id)} />;
          }
          if (message.role === "forslag-kort") {
            return (
              <ForslagKortVy
                key={message.id}
                kort={message}
                onArende={() => void avgorForslag(message.id, message.suggestionId, "arende")}
                onGodkann={() => void avgorForslag(message.id, message.suggestionId, "godkann")}
                onAvfard={() => void avgorForslag(message.id, message.suggestionId, "avfard")}
              />
            );
          }
          return (
            <div key={message.id} className={cn("flex flex-col", message.role === "user" ? "items-end" : "items-start")}>
              <div
                // Rollen som attribut: e2e-testet (tests/e2e) hittar agentens svar och
                // en röd systembubbla utan att gissa på färgklasser.
                data-chatt-roll={message.role}
                className={cn(
                  "max-w-[85%] rounded-card px-4 py-3 text-[0.9375rem] leading-6",
                  message.role === "user"
                    ? "bg-ink text-paper"
                    : message.role === "system"
                      ? "bg-danger/10 text-ink-muted"
                      : "bg-paper2/80 text-ink"
                )}
              >
                {message.imagePreview ? (
                  // eslint-disable-next-line @next/next/no-img-element
                  <img
                    src={message.imagePreview}
                    alt="Bifogad bild"
                    className="mb-2 max-h-40 rounded-input"
                  />
                ) : null}
                {/* Ren chattbubbla. Kategori, sentiment, eskaleringsflagga, demo-märke
                    och källartikel renderades här tidigare — allt tillsammans en
                    intern bedömning av kunden, visad FÖR kunden. "Sentiment 0.1"
                    bredvid ett svar om ett dödsfall är det tydligaste exemplet.

                    Datat finns kvar i message.meta och används av den interna vyn
                    (components/snajp/Dashboard.tsx:497-536) och av admin-spårningen.
                    Ingen prop styr det här: en kundvänd komponent ska inte gå att
                    konfigurera till att läcka. */}
                {message.role === "human" ? (
                  // bd snipe-1fl: kunden ska se att det nu är en människa som
                  // svarar — samma bubbla, en rad text, ingen ny komponent.
                  <p className={cn(etikett, "mb-1")}>
                    {text({ sv: "Medarbetare", en: "Team member" })}
                  </p>
                ) : null}
                {/* text-inherit: i Snajp CRM ger designsystemets återställning varje <p> en egen
                    textfärg (:where(p) i lagret reset). Utan den ärver stycket inte bubblans färg,
                    och kundens egen fråga stod mörk på mörk bubbla i Hjälp och fel (sett i bild
                    2026-11-30). */}
                <p dir="auto" className="whitespace-pre-wrap break-words text-inherit">{message.content}</p>
              </div>
              {/* Feedback (6.3) — BARA i testMode och BARA på ett svar som bär
                  ett run_id. Den publika widgeten ska aldrig få tummar. */}
              {testMode && message.role === "agent" && message.meta?.run_id ? (
                <FeedbackRad
                  messageId={message.id}
                  lage={feedbackByMsg[message.id] ?? { fas: "vila" }}
                  onBra={() => void skickaFeedback(message.id, message.meta!.run_id as string, "good")}
                  onDaligOppna={() => uppdateraFeedback(message.id, { fas: "rattar" })}
                  onTextAndring={(varde) => uppdateraFeedback(message.id, { text: varde })}
                  onDaligSkicka={() =>
                    void skickaFeedback(
                      message.id,
                      message.meta!.run_id as string,
                      "bad",
                      feedbackByMsg[message.id]?.text
                    )
                  }
                  onDaligHoppaOver={() => void skickaFeedback(message.id, message.meta!.run_id as string, "bad")}
                />
              ) : null}
            </div>
          );
        })}

        {busy ? (
          <div className="flex justify-start">
            <div role="status" className="inline-flex items-center gap-2 rounded-card bg-paper2/80 px-4 py-3 text-[0.9375rem] text-ink-muted">
              <Loader2 className="h-4 w-4 animate-spin" aria-hidden />
              {vaknar
                ? text({
                    sv: "Assistenten vaknar. Det kan ta upp till en minut.",
                    en: "The assistant is waking up. This can take up to a minute."
                  })
                : text(fastext(fas))}
            </div>
          </div>
        ) : null}
      </div>

      <div className={hjalpMode ? "border-t border-ink/10 bg-paper2/40 px-4 py-3" : "bg-paper2/40 px-5 py-4"}>
        {hjalpMode && messages.length > 0 ? hjalpVerktyg : null}
        {attachment ? (
          <div className="mb-3 inline-flex items-center gap-2 rounded-input bg-paper p-1.5 pr-2">
            {/* eslint-disable-next-line @next/next/no-img-element */}
            <img src={attachment} alt={text({ sv: "Förhandsvisning", en: "Preview" })} className="h-10 w-10 rounded-[6px] object-cover" />
            <span className={meta}>{text({ sv: "Bild bifogad", en: "Image attached" })}</span>
            <button
              type="button"
              onClick={() => setAttachment(null)}
              className="focus-ring rounded-full p-1 text-ink-subtle hover:text-danger"
              aria-label={text({ sv: "Ta bort bild", en: "Remove image" })}
            >
              <X className="h-3.5 w-3.5" />
            </button>
          </div>
        ) : null}
        <form
          // Bryter till två rader under 360px. Uppmätt vid 320: formuläret har
          // 198px att dela på, knapparna tar 44 + 56 + 16 i mellanrum, och
          // textfältet blev 82px — innehållsytan 50px efter px-4. Platshållaren
          // radbröts och andra raden kapades (scrollHeight 68 mot clientHeight 44).
          // Vid 360px och uppåt är raden oförändrad; det är bara den smalaste
          // skärmen som inte rymmer allt bredvid varandra.
          //
          // Omordningen ligger på max-[359px] och inte på det breda läget, så att
          // tabbordningen följer den synliga ordningen överallt utom på den
          // smalaste skärmen. DOM-ordningen är oförändrad.
          className="flex flex-wrap items-end gap-2"
          onSubmit={(event) => {
            event.preventDefault();
            void send(input);
          }}
        >
          <input
            ref={fileRef}
            type="file"
            accept="image/*"
            className="hidden"
            onChange={(event) => {
              void onFile(event.target.files?.[0]);
              event.target.value = "";
            }}
          />
          <button
            type="button"
            onClick={() => fileRef.current?.click()}
            className="focus-ring inline-flex h-11 w-11 shrink-0 items-center justify-center rounded-input bg-paper text-ink-muted transition-colors hover:text-ink max-[359px]:order-2"
            aria-label={text({ sv: "Bifoga bild", en: "Attach image" })}
          >
            <ImagePlus className="h-4 w-4" />
          </button>
          {testMode ? (
            <>
              <input
                ref={kbFileRef}
                type="file"
                accept={[...LÄSBARA, ".pdf"].join(",")}
                className="hidden"
                onChange={(event) => {
                  void onKbFile(event.target.files?.[0]);
                  event.target.value = "";
                }}
              />
              <button
                type="button"
                onClick={() => kbFileRef.current?.click()}
                className="focus-ring inline-flex h-11 w-11 shrink-0 items-center justify-center rounded-input bg-paper text-ink-muted transition-colors hover:text-ink max-[359px]:order-2"
                aria-label="Lägg till dokument i kunskapsbasen"
                title="Textfil eller PDF till kunskapsbasen"
              >
                <FileText className="h-4 w-4" />
              </button>
            </>
          ) : null}
          <textarea
            ref={inputRef}
            value={input}
            onChange={(event) => setInput(event.target.value)}
            onKeyDown={(event) => {
              if (event.key === "Enter" && !event.shiftKey) {
                event.preventDefault();
                void send(input);
              }
            }}
            rows={1}
            maxLength={2000}
            // Kort med flit: fältet är en textarea med fast höjd, så en längre
            // platshållare radbryts och andra raden kapas på mobil.
            placeholder={text({ sv: "Skriv här…", en: "Type here…" })}
            aria-label={text({ sv: "Skriv ditt meddelande", en: "Write your message" })}
            // 16px floor: iOS Safari force-zooms a focused input below it, which throws
            // the whole demo layout off on the device most visitors arrive on.
            className="focus-ring min-h-11 flex-1 resize-none rounded-input bg-paper px-4 py-2.5 text-[1rem] outline-none placeholder:text-ink/60 max-[359px]:order-1 max-[359px]:w-full max-[359px]:flex-none"
          />
          <button
            type="submit"
            disabled={busy || !input.trim()}
            // Ordet "Skicka" åt sig 120px av 327 vid 375px bredd, så textfältet
            // krympte till 114px och platshållaren kapades mitt i ordet. Ikonen
            // ensam räcker på små skärmar; aria-label bär betydelsen.
            aria-label={text({ sv: "Skicka", en: "Send" })}
            // Kroken som widgeten färgar i kundens accent (app/embed).
            data-chatt-skicka
            className={cn(btnPrimary, "max-[359px]:order-3 max-[359px]:ml-auto")}
          >
            <Send className="h-4 w-4" />
            <span className="hidden sm:inline">{text({ sv: "Skicka", en: "Send" })}</span>
          </button>
        </form>
      </div>
    </div>
  );
}

/**
 * Textfil eller PDF på väg in i kunskapsbasen (6.4/6.5) — förhandsvisning
 * FÖRST, godkännande av en människa sist. Det är den synliga motsvarigheten
 * till den tysta risken components/settings/Kunskapsbas.tsx beskriver: en
 * halvläst PDF citerad av agenten som om den vore korrekt. Här ser kunden
 * exakt vad som lästes ut, inklusive varningen när textlagret är tunt, och
 * texten går ingenstans förrän knappen nedan trycks.
 */
function KbForhandsvisningKortVy({
  kort,
  onLaggTill
}: Readonly<{ kort: KbForhandsvisningKort; onLaggTill: () => void }>) {
  const { text } = useLocale();
  return (
    <div className="flex justify-start">
      <div className="max-w-[90%] rounded-card border border-ink/12 bg-paper2/60 px-4 py-3 text-[0.875rem] leading-6">
        <p className={etikett}>
          {kort.kalla === "pdf" ? "PDF" : text({ sv: "Textfil", en: "Text file" })} · {kort.filnamn}
        </p>
        {kort.status === "extraherar" ? (
          <p className="mt-2 flex items-center gap-2 text-ink-muted">
            <Loader2 className="h-3.5 w-3.5 animate-spin" aria-hidden />
            {text({ sv: "Läser ut texten…", en: "Extracting the text…" })}
          </p>
        ) : kort.status === "fel" ? (
          <p className="mt-2 text-danger">{kort.fel}</p>
        ) : (
          <>
            <p className="mt-2 font-semibold text-ink">{kort.titel}</p>
            {kort.varning ? (
              <p className="mt-1.5 max-w-[65ch] text-warning">{kort.varning}</p>
            ) : null}
            <div className="mt-2 max-h-40 overflow-y-auto whitespace-pre-wrap rounded-input bg-paper px-3 py-2 text-ink-muted">
              {kort.innehall || text({ sv: "(ingen text hittades i filen)", en: "(no text found in the file)" })}
            </div>
            {kort.sidor ? (
              <p className={cn(meta, "mt-1")}>
                {kort.sidor}{" "}
                {kort.sidor === 1 ? text({ sv: "sida", en: "page" }) : text({ sv: "sidor", en: "pages" })}
              </p>
            ) : null}
            <div className="mt-3">
              {kort.status === "sparad" ? (
                <p className="text-moss">{text({ sv: "Tillagt i kunskapsbasen.", en: "Added to the knowledge base." })}</p>
              ) : (
                <button
                  type="button"
                  disabled={kort.status === "sparar"}
                  onClick={onLaggTill}
                  className={cn(btnSecondary, "min-h-9 disabled:opacity-50")}
                >
                  <Check className="h-3.5 w-3.5" aria-hidden />
                  {kort.status === "sparar"
                    ? text({ sv: "Sparar…", en: "Saving…" })
                    : text({ sv: "Lägg till i kunskapsbasen", en: "Add to knowledge base" })}
                </button>
              )}
            </div>
          </>
        )}
      </div>
    </div>
  );
}

/**
 * Agentens undersökningsförslag i testchatten. Primärt öppnas ett ärende
 * att återkomma till — inte en tyst skrivning i kunskapsbasen, som lät som
 * att kunden just laddat upp affärskontext.
 */
function ForslagKortVy({
  kort,
  onArende,
  onGodkann,
  onAvfard
}: Readonly<{ kort: ForslagKort; onArende: () => void; onGodkann: () => void; onAvfard: () => void }>) {
  const { text } = useLocale();
  return (
    <div className="flex justify-start">
      <div className="max-w-[90%] rounded-card border border-ochre/30 bg-ochre/5 px-4 py-3 text-[0.875rem] leading-6">
        <p className={etikett}>
          {text({
            sv: "Agenten behöver undersöka det här innan den svarar",
            en: "The agent needs to look into this before it answers"
          })}
        </p>
        <p className="mt-2 font-semibold text-ink">{kort.rubrik}</p>
        {kort.brodtext ? <p className="mt-1 whitespace-pre-wrap text-ink-muted">{kort.brodtext}</p> : null}
        {kort.status === "arende" ? (
          <p className="mt-3 text-moss">
            {text({
              sv: "Öppnat som ärende. Det ligger under Testkörningar tills ni har underlag att svara med.",
              en: "Opened as a case. It stays under Test runs until you have source material to answer with."
            })}
          </p>
        ) : kort.status === "sparat" ? (
          <p className="mt-3 text-moss">
            {text({ sv: "Sparad som kunskapsartikel.", en: "Saved as a knowledge article." })}
          </p>
        ) : kort.status === "avfardat" ? (
          <p className="mt-3 text-ink-subtle">{text({ sv: "Avfärdat.", en: "Dismissed." })}</p>
        ) : (
          <div className="mt-3 flex flex-wrap items-center gap-2">
            <button
              type="button"
              disabled={kort.status === "sparar" || kort.status === "avfardar"}
              onClick={onArende}
              className="focus-ring inline-flex min-h-9 items-center gap-1.5 rounded-input bg-ink px-3 text-[0.8125rem] font-medium text-paper disabled:opacity-50"
            >
              <Check className="h-3.5 w-3.5" aria-hidden />
              {kort.status === "sparar"
                ? text({ sv: "Öppnar…", en: "Opening…" })
                : text({ sv: "Öppna som ärende", en: "Open as case" })}
            </button>
            <button
              type="button"
              disabled={kort.status === "sparar" || kort.status === "avfardar"}
              onClick={onGodkann}
              className="focus-ring inline-flex min-h-9 items-center gap-1.5 rounded-input bg-paper2 px-3 text-[0.8125rem] font-medium disabled:opacity-50"
            >
              {text({ sv: "Spara som kunskapsartikel", en: "Save as knowledge article" })}
            </button>
            <button
              type="button"
              disabled={kort.status === "sparar" || kort.status === "avfardar"}
              onClick={onAvfard}
              className="focus-ring inline-flex min-h-9 items-center gap-1.5 rounded-input bg-paper2 px-3 text-[0.8125rem] font-medium disabled:opacity-50"
            >
              <X className="h-3.5 w-3.5" aria-hidden />
              {kort.status === "avfardar"
                ? text({ sv: "Avfärdar…", en: "Dismissing…" })
                : text({ sv: "Avfärda", en: "Dismiss" })}
            </button>
          </div>
        )}
        {kort.fel ? <p className="mt-2 text-danger">{text(kort.fel)}</p> : null}
      </div>
    </div>
  );
}

/**
 * Feedbackraden under ett agentsvar (6.3). Tumme upp skickar direkt — inget
 * att korrigera på ett bra svar. Tumme ned öppnar en rättningsruta i
 * stället för att skicka direkt: den TOMMA domen ("bad", inget rättat) är
 * en svagare signal än en med corrected_output, och kunden ska hinna skriva
 * den innan något går iväg.
 */
function FeedbackRad({
  messageId,
  lage,
  onBra,
  onDaligOppna,
  onTextAndring,
  onDaligSkicka,
  onDaligHoppaOver
}: Readonly<{
  // Går in i rättningsrutans id/htmlFor. Utan den delade flera samtidigt
  // öppna rättningsrutor SAMMA id — ogiltig HTML, och en label-klick hade
  // fokuserat fel textarea.
  messageId: string;
  lage: FeedbackLage;
  onBra: () => void;
  onDaligOppna: () => void;
  onTextAndring: (varde: string) => void;
  onDaligSkicka: () => void;
  onDaligHoppaOver: () => void;
}>) {
  const { text } = useLocale();
  if (lage.fas === "skickad") {
    return (
      <p className={cn(meta, "mt-1.5")}>
        {text({
          sv: "Återkopplingen är sparad. Nästa testsvar tar hänsyn till den.",
          en: "The feedback is saved. The next test answer takes it into account."
        })}
      </p>
    );
  }

  return (
    <div className="mt-1.5 max-w-[85%]">
      <div className="flex items-center gap-1">
        <button
          type="button"
          onClick={onBra}
          disabled={lage.fas === "skickar"}
          aria-label={text({ sv: "Bra svar", en: "Good answer" })}
          className="focus-ring inline-flex h-8 w-8 items-center justify-center rounded-input text-ink-subtle transition-colors hover:bg-paper2 hover:text-moss disabled:opacity-50"
        >
          <ThumbsUp className="h-3.5 w-3.5" />
        </button>
        <button
          type="button"
          onClick={onDaligOppna}
          disabled={lage.fas === "skickar"}
          aria-label={text({ sv: "Dåligt svar", en: "Bad answer" })}
          aria-expanded={lage.fas === "rattar"}
          className={cn(
            "focus-ring inline-flex h-8 w-8 items-center justify-center rounded-input transition-colors hover:bg-paper2 hover:text-danger disabled:opacity-50",
            lage.fas === "rattar" ? "text-danger" : "text-ink-subtle"
          )}
        >
          <ThumbsDown className="h-3.5 w-3.5" />
        </button>
      </div>
      {lage.fas === "rattar" ? (
        <div className="mt-2 rounded-input border border-ink/12 bg-paper p-3">
          <label className={etikett} htmlFor={`feedback-rattning-${messageId}`}>
            {text({ sv: "Vad borde agenten ha svarat? (frivilligt)", en: "What should the agent have answered? (optional)" })}
          </label>
          <textarea
            id={`feedback-rattning-${messageId}`}
            value={lage.text ?? ""}
            onChange={(event) => onTextAndring(event.target.value)}
            rows={2}
            maxLength={4000}
            className="focus-ring mt-1.5 w-full resize-y rounded-input border border-ink/12 bg-paper2/40 px-2.5 py-2 text-[1rem] leading-6 outline-none"
          />
          <div className="mt-2 flex gap-2">
            <button
              type="button"
              onClick={onDaligSkicka}
              className={cn(btnPrimary, btnLiten)}
            >
              {text({ sv: "Skicka rättning", en: "Send correction" })}
            </button>
            <button
              type="button"
              onClick={onDaligHoppaOver}
              className={cn(btnSecondary, btnLiten)}
            >
              {text({ sv: "Hoppa över", en: "Skip" })}
            </button>
          </div>
        </div>
      ) : null}
      {lage.fas === "fel" ? <p className="mt-1 text-[0.8125rem] text-danger">{lage.fel ? text(lage.fel) : null}</p> : null}
    </div>
  );
}
