/**
 * Testchatten i Kundtjänst (`/crm/kundtjanst/testchatt`, steg 5.8, SU-070 till
 * SU-088): logiken utan gränssnitt, prövad i chatt.test.ts. Inga `@/`-importer,
 * så att rotens testkörare kan läsa filen.
 *
 * Beteendet är dagens `components/snajp/SupportChat.tsx` i läget `testMode`:
 * samma kropp, samma pollningsschema (`lib/snajp/chattfas.ts`, återanvänt och
 * inte kopierat), samma omförsök och samma felbesked. Svarens form är
 * backendens (`snajp-support/app/api/chat.py`) och proxyns
 * (`app/api/snajp-support/_auth.ts` och `_lib.ts`). Inget här avgör något
 * backenden avgör: tenanten, `is_test` och `arbetsyta` sätter den inloggade
 * rutten `app/api/snajp-support/testchatt/route.ts`.
 */
export { POLL_FORSOK, fastext, pollpaus } from "../snajp/chattfas.ts";

/** Text på båda språken (samma form som `Localized` i lib/i18n.tsx). */
export type Text = { sv: string; en: string };

/**
 * Testchattens sessionsnyckel i sessionStorage, samma som i dagens app (SU-079):
 * en egen nyckel, så att testchatten aldrig delar identitet med demon på
 * marknadssidan. Tenanten avgörs ändå alltid av inloggningen.
 */
export const SESSIONSNYCKEL = "snajp.testchatt.session";

/** Frågans längd i fönstret (backenden tar 8000, SU-085). */
export const MAX_FRAGA = 2000;
/** Rättningen efter en tumme ned (SU-081). */
export const MAX_RATTNING = 4000;

/**
 * Besökarens identitet hos backenden. Adressen är en hemlighet: den som känner
 * den kan läsa samtalet. Den visas aldrig och loggas aldrig.
 */
export function identitet(sessionId: string): string {
  return `${sessionId}@session.snajp.se`;
}

/** Får frågan skickas: inte tom, och inte medan ett svar väntar (SU-070). */
export function kanSkicka(fraga: string, upptagen: boolean): boolean {
  return !upptagen && fraga.trim().length > 0;
}

/**
 * Kroppen till `POST /api/snajp-support/testchatt` (SU-070). `is_test` är alltid
 * sant här (SU-084); tenanten och `arbetsyta` sätter rutten (SU-087), så de
 * skickas inte. `klient_id` är samma vid ett omförsök av samma fråga, så att
 * backenden ger samma jobb tillbaka i stället för att svara två gånger.
 */
export function chattkropp({
  fraga,
  klientId,
  sessionId,
  bild
}: {
  fraga: string;
  klientId: string;
  sessionId: string;
  bild: string | null;
}) {
  return {
    message: fraga.trim(),
    klient_id: klientId,
    channel: "web",
    customer_email: identitet(sessionId),
    customer_name: "Testchatt",
    session_key: sessionId,
    attachments: bild ? [{ data_url: bild }] : [],
    is_test: true
  };
}

// ---------------------------------------------------------------------------
// Texterna
// ---------------------------------------------------------------------------

/** Ett fel utan egen mening: tre varianter, så att tre fel i rad inte läser som en papegoja (SU-073). */
export const FELTEXTER: Text[] = [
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

/** När svaret inte blev klart på omkring tre minuter (SU-071). */
export const TIMEOUT_TEXTER: Text[] = [
  {
    sv: "Det här svaret tog längre tid än det borde. Skicka gärna frågan igen. Andra försöket brukar gå fortare.",
    en: "This answer took longer than it should. Send the question again. The second try is usually faster."
  },
  {
    sv: "Svaret hann inte bli klart. Prova igen om en liten stund, så tar jag det därifrån.",
    en: "The answer did not finish in time. Try again in a little while and I will pick it up from there."
  }
];

/** En av meningarna. `r` är ett tal i [0, 1), slumpat om inget ges. */
export function slumpad(texter: Text[], r: number = Math.random()): Text {
  return texter[Math.min(texter.length - 1, Math.floor(r * texter.length))];
}

/** Medan backenden vaknar ur viloläge (SU-072). */
export const VAKNAR: Text = {
  sv: "Assistenten vaknar. Det kan ta upp till en minut.",
  en: "The assistant is waking up. This can take up to a minute."
};

/** Offline utan proxyns egen text (SU-072). */
const OFFLINE_RESERV: Text = {
  sv: "Assistenten är inte tillgänglig just nu. Försök gärna igen om en liten stund.",
  en: "The assistant is not available right now. Please try again in a little while."
};

/** Offline mitt i pollningen, utan proxyns egen text. */
const OFFLINE_JOBB_RESERV: Text = {
  sv: "Supporten är inte tillgänglig just nu. Försök igen om en stund.",
  en: "Support is not available right now. Try again in a moment."
};

/**
 * Backendens och proxyns kundvända meningar är svenska. De som är kända får en
 * engelsk motsvarighet här, så att den engelska ytan aldrig visar svenska; den
 * svenska texten visas som backenden skrev den.
 */
const KANDA: Record<string, string> = {
  // app/api/snajp-support/_lib.ts: offlineResponse
  "Assistenten har svårt att nå sin motor just nu — den brukar vara tillbaka inom en minut. Vänta en liten stund och skicka gärna frågan igen.":
    "The assistant is having trouble reaching its engine right now. It is usually back within a minute. Wait a moment and send the question again.",
  // snajp-support/app/avtalsgrind.py: KUNDTEXT_AVTAL
  "Tjänsten är inte öppnad ännu. Vi aktiverar den så snart allt är på plats med företaget — försök gärna igen senare.":
    "The service is not open yet. We activate it as soon as everything is in place with the company. Please try again later.",
  // snajp-support/app/api/rate_limit_db.py: _KUNDTEXT
  "Agenten har nått sitt tak för den här timmen. Försök igen om en stund.": "The agent has reached its limit for this hour. Try again in a while.",
  "Det har kommit många frågor på kort tid. Vänta en stund och försök igen.": "There have been many questions in a short time. Wait a while and try again.",
  // snajp-support/app/budget.py: KUNDTEXT_BUDGET
  "Chatten har nått sitt kapacitetstak för dygnet. Kontakta oss gärna via mejl så återkommer vi — eller försök igen i morgon.":
    "The chat has reached its capacity for today. Email us and we will get back to you, or try again tomorrow.",
  // snajp-support/app/api/chat.py: _process, annat fel
  "Svaret gick inte att ta fram den här gången. Prova gärna igen om en liten stund.": "The answer could not be produced this time. Please try again in a little while."
};

/**
 * En svensk mening från backenden på båda språken: den kända engelskan, annars
 * `reserv.en`. Ett tankstreck mellan två led blir ett kommatecken (INV-UI-001:
 * inga tankstreck i gränssnittets text); meningen i övrigt står som den skrevs.
 */
export function backendtext(sv: string, reserv: Text): Text {
  const t = sv.trim();
  return { sv: t.replace(/\s+—\s+/g, ", "), en: KANDA[t] ?? reserv.en };
}

/** Engelskan för en 429 eller 403 vars mening inte är känd. */
const SPARR_RESERV: Record<429 | 403, Text> = {
  429: { sv: "", en: "The agent cannot take more questions right now. Try again later." },
  403: { sv: "", en: "The agent cannot answer here yet. Please try again later." }
};

// ---------------------------------------------------------------------------
// Sändningen och jobbet
// ---------------------------------------------------------------------------

/** Pausen före ett nytt försök när proxyn svarar offline: en gång, efter 5 s (SU-072). */
export const SAND_OMFORSOK_MS = [5000];

/** Ett tillfälligt fel per hämtning av jobbet prövas om efter 1, 2 och 4 s (SU-071). */
export const JOBBPOLL_OMFORSOK_MS = [1000, 2000, 4000];

type Kropp = Record<string, unknown> | null | undefined;

const strang = (v: unknown): string | null => (typeof v === "string" && v.trim() ? v.trim() : null);

export type Sandutfall =
  | { slag: "jobb"; jobId: string }
  | { slag: "offline"; text: Text }
  /** Läsrollen: proxyn tar ingen skrivning från den (SU-200). Ett läge, inte ett fel. */
  | { slag: "lasroll" }
  /** Arbetsytan är inte kopplad till agenterna än (SU-008). */
  | { slag: "ej_aktiverad" }
  /** `text` är backendens kundvända mening; null betyder att vyn slumpar en av `FELTEXTER`. */
  | { slag: "fel"; text: Text | null };

/** Svaret på `POST /api/snajp-support/testchatt`. */
export function tolkaSandsvar(status: number, kropp: Kropp): Sandutfall {
  const k = kropp ?? {};
  if (k.offline === true) return { slag: "offline", text: strang(k.error) ? backendtext(strang(k.error) as string, OFFLINE_RESERV) : OFFLINE_RESERV };
  if (k.kod === "lasroll") return { slag: "lasroll" };
  if (k.kod === "ej_aktiverad") return { slag: "ej_aktiverad" };
  const jobId = strang(k.job_id);
  if (status >= 200 && status < 300 && jobId) return { slag: "jobb", jobId };
  // 429 (taken, budgeten) och 403 (avtalsgrinden) bär backendens kundvända mening:
  // FastAPI lägger den i `detail`, LLM-kvoten i `error`. Allt annat kan vara tekniskt.
  if (status === 429 || status === 403) {
    const t = strang(k.error) ?? strang(k.detail);
    if (t) return { slag: "fel", text: backendtext(t, SPARR_RESERV[status]) };
  }
  return { slag: "fel", text: null };
}

/**
 * Ska en hämtning av jobbet göras om? Nätfel och vår egen tidsgräns (status
 * null) och ett 5xx som inte är proxyns offline-läge.
 */
export function omforsokbar(status: number | null, kropp: Kropp): boolean {
  if (status == null) return true;
  return status >= 500 && kropp?.offline !== true;
}

export type Jobbutfall =
  | { slag: "vantar"; fas: string | null }
  | { slag: "klart"; svar: string; runId: string | null; overlamnad: boolean }
  /** `text` är backendens kuraterade mening, `kod` dess stabila kod (`error_kod`). */
  | { slag: "misslyckat"; text: string | null; kod: string | null }
  /** Jobbet finns inte längre: det kommer inte tillbaka. */
  | { slag: "borta" }
  /** Proxyns skurspärr: vänta ut den. */
  | { slag: "skur" }
  | { slag: "offline"; text: Text };

/**
 * Svaret på `GET /api/snajp-support/testchatt/jobb/{id}`. Ett klart jobb bär
 * bara svaret, körningens id och överlämningen: fack, sentiment,
 * eskaleringsflagga och källor stannar här och når aldrig bubblan (SU-077).
 */
export function tolkaJobb(status: number, kropp: Kropp): Jobbutfall {
  const k = kropp ?? {};
  if (k.offline === true) return { slag: "offline", text: strang(k.error) ? backendtext(strang(k.error) as string, OFFLINE_JOBB_RESERV) : OFFLINE_JOBB_RESERV };
  if (status === 404) return { slag: "borta" };
  if (status === 429) return { slag: "skur" };
  if (k.status === "completed" && k.result && typeof k.result === "object") {
    const r = k.result as Record<string, unknown>;
    return {
      slag: "klart",
      svar: typeof r.reply === "string" ? r.reply : "",
      runId: strang(r.run_id),
      overlamnad: r.overlamnad === true
    };
  }
  if (k.status === "failed") return { slag: "misslyckat", text: strang(k.error), kod: strang(k.error_kod) };
  return { slag: "vantar", fas: strang(k.fas) };
}

// ---------------------------------------------------------------------------
// Överlämningen och samtalet efter omladdning
// ---------------------------------------------------------------------------

const POLL_TAT_MS = 4000;
const POLL_GLES_MS = 10_000;
const POLL_TAT_FONSTER_MS = 2 * 60_000;
const POLL_MAX_MS = 30 * 60_000;

/**
 * Pausen till nästa hämtning av medarbetarens svar, efter `gattMs` sedan
 * pollningen började (SU-078). Null: fönstret har stått för länge, sluta.
 */
export function nastaSamtalspaus(gattMs: number): number | null {
  if (gattMs > POLL_MAX_MS) return null;
  return gattMs < POLL_TAT_FONSTER_MS ? POLL_TAT_MS : POLL_GLES_MS;
}

/** En rad ur `POST /api/chat/samtal` (backendens `hamta_samtal`). */
export type Samtalsrad = { id: string; author: "customer" | "agent" | "human"; content: string; created_at?: string | null };

/** Ett inlägg i chattflödet som kommer ur samtalet. */
export type Historikinlagg = { id: string; slag: "egen" | "agent" | "medarbetare"; text: string };

/** Hela samtalet som inlägg, i backendens ordning (SU-079). */
export function historik(rader: Samtalsrad[]): Historikinlagg[] {
  return rader.map((r) => ({
    id: r.id,
    slag: r.author === "customer" ? "egen" : r.author === "human" ? "medarbetare" : "agent",
    text: r.content
  }));
}

/** Medarbetarsvaren som inte redan visas (SU-078). */
export function nyaMedarbetarsvar(rader: Samtalsrad[], visade: ReadonlySet<string>): Samtalsrad[] {
  return rader.filter((r) => r.author === "human" && !visade.has(r.id));
}

/**
 * Historiken efter en omladdning ersätter bara ett tomt flöde: har användaren
 * hunnit skriva något medan den hämtades står det kvar (SU-079).
 */
export function sammanfoga<T>(nu: T[], hamtad: T[]): T[] {
  return nu.length ? nu : hamtad;
}

// ---------------------------------------------------------------------------
// Bilden
// ---------------------------------------------------------------------------

const BILD_MAX_PX = 1024;
const BILD_MAX_LANGD = 1_500_000;

/**
 * Behöver bilden skalas ned, och med hur mycket (SU-074)? Längsta sidan högst
 * 1024 px; en bild som redan ryms men vars data-URL är större än 1,5 MB kodas om
 * (JPEG 85 %) i samma storlek.
 */
export function nedskalning(bredd: number, hojd: number, dataUrlLangd: number, max: number = BILD_MAX_PX): { behovs: boolean; skala: number } {
  const skala = Math.min(1, max / Math.max(bredd, hojd, 1));
  return { behovs: skala < 1 || dataUrlLangd >= BILD_MAX_LANGD, skala };
}

// ---------------------------------------------------------------------------
// Dokument till kunskapsbasen
// ---------------------------------------------------------------------------

/** PDF:ens tak före uppladdningen; backenden prövar det exakta (SU-082). */
const PDF_TAK = 8 * 1024 * 1024;

/** Vad dokumentknappen gör med filen: läser den i webbläsaren, extraherar på servern, eller säger nej (SU-082). */
export function kbFilslag(namn: string, lasbara: readonly string[]): "text" | "pdf" | "stods_inte" {
  const liten = namn.toLowerCase();
  if (liten.endsWith(".pdf")) return "pdf";
  return lasbara.some((a) => liten.endsWith(a)) ? "text" : "stods_inte";
}

export function pdfForStor(storlek: number): boolean {
  return storlek > PDF_TAK;
}

/** Filnamnet utan ändelse blir artikelns rubrik. */
export function titelUrFilnamn(namn: string): string {
  return namn.replace(/\.[^.]+$/, "");
}

// ---------------------------------------------------------------------------
// Agentens förslag
// ---------------------------------------------------------------------------

/** Ett förslag ur `GET /api/agent/forslag?status=ny`. */
export type RaForslag = {
  id: string;
  kind: string;
  title: string;
  content: { title?: string; content?: string; gap?: string; icp_adjustment?: string } | string;
  status: string;
  created_at: string;
};

function tolkaJson(s: string): Record<string, unknown> {
  try {
    const v: unknown = JSON.parse(s);
    return v && typeof v === "object" ? (v as Record<string, unknown>) : {};
  } catch {
    return {};
  }
}

/** Förslagen som är nya sedan fliken öppnades och inte redan står i flödet (SU-083). */
export function nyaForslag(lista: RaForslag[], kanda: ReadonlySet<string>, oppnadMs: number): RaForslag[] {
  return lista.filter((f) => {
    if (kanda.has(f.id)) return false;
    const tid = new Date(f.created_at).getTime();
    return Number.isFinite(tid) && tid > oppnadMs;
  });
}

/** Rubriken och texten som kortet visar: kunskapsartikelns, annars luckan och justeringen. */
export function forslagsinnehall(f: RaForslag): { rubrik: string; brodtext: string } {
  const c = typeof f.content === "string" ? tolkaJson(f.content) : (f.content as Record<string, unknown>);
  if (f.kind === "kb_article") {
    return { rubrik: strang(c.title) ?? f.title, brodtext: typeof c.content === "string" ? c.content : "" };
  }
  return { rubrik: f.title, brodtext: [c.gap, c.icp_adjustment].filter((x) => typeof x === "string" && x).join("\n\n") };
}

// ---------------------------------------------------------------------------
// Verktygen per läge
// ---------------------------------------------------------------------------

export type Chattverktyg = { fraga: boolean; bild: boolean; dokument: boolean; tummar: boolean; forslagsval: boolean };

/**
 * Vad den som tittar får göra i testchatten. Läsrollen skriver ingenting (proxyn
 * svarar 403 på varje POST, SU-200). Under ett kundbesök går frågan som test
 * (proxyn märker den `is_test`), men kunskapsbasen, återkopplingen och förslagen
 * är kundens riktiga data och ändras inte. Knapparna stängs av med skälet; de göms inte.
 */
export function chattverktyg({ lasare, besok }: { lasare: boolean; besok: boolean }): Chattverktyg {
  if (lasare) return { fraga: false, bild: false, dokument: false, tummar: false, forslagsval: false };
  if (besok) return { fraga: true, bild: true, dokument: false, tummar: false, forslagsval: false };
  return { fraga: true, bild: true, dokument: true, tummar: true, forslagsval: true };
}
