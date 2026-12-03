/**
 * Testchatten i Kundtjänst (`/dashboard/support/testchatt`, steg 5.8, SU-070 till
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
 *
 * Sändningen och pollningen (`skickaOchVanta`, `hamtaJobb`, `samtalspollning`)
 * står här som ren logik med injicerad hämtfunktion och klocka, så att
 * omförsöken, kallstarten och överlämningskedjan går att pröva utan webbläsare.
 */
import { POLL_FORSOK, fastext, pollpaus } from "../snajp/chattfas.ts";
import { KUNDFELKODER } from "../leads/felkoder.ts";
import { testlagetext } from "./felkoder.ts";

export { POLL_FORSOK, fastext, pollpaus };

/** Text på båda språken (samma form som `Localized` i lib/i18n.tsx). */
export type Text = { sv: string; en: string };

/** Backendens mönster för `klient_id` (`schemas.ChatRequest`): annars 422. */
export const KLIENT_ID_MONSTER = /^[A-Za-z0-9_-]{8,64}$/;

/** Ett nytt klient-id för en fråga: en UUID, 36 tecken av bokstäver, siffror och bindestreck. */
export function nyttKlientId(): string {
  return crypto.randomUUID();
}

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
  "Svaret gick inte att ta fram den här gången. Prova gärna igen om en liten stund.": "The answer could not be produced this time. Please try again in a little while.",
  // snajp-support/app/api/kb.py: extrahera_pdf, varningarna
  "Textlagret är tomt. Det här är troligen en skannad PDF utan maskinläsbar text. Klistra in texten för hand i stället.":
    "The text layer is empty. This is probably a scanned PDF without machine-readable text. Paste the text by hand instead.",
  "Textlagret är mycket glest i förhållande till sidantalet. Läs igenom förhandsvisningen noga innan du lägger till den, det kan vara en delvis skannad eller bildbaserad PDF.":
    "The text layer is very thin for the number of pages. Read the preview carefully before you add it, it may be a partly scanned or image-based PDF.",
  // snajp-support/app/api/kb.py: extrahera_pdf, felen
  "Filen är tom.": "The file is empty.",
  "PDF:en gick inte att läsa. Den kan vara skadad eller lösenordsskyddad. Prova en annan fil, eller klistra in texten.":
    "The PDF could not be read. It may be damaged or password protected. Try another file, or paste the text.",
  "PDF:en har inga sidor.": "The PDF has no pages."
};

/**
 * Backendens meningar med ett varierande led (kb.py: extrahera_pdf). Ledet är
 * tekniskt (mimetypen, avkodningens orsak) och visas inte; storleken visas.
 */
const KANDA_MONSTER: [RegExp, (m: RegExpMatchArray) => Text][] = [
  [/^Bara PDF stöds här, filen är .+\.$/, () => ({ sv: "Bara PDF går att läsa här. Välj en PDF-fil.", en: "Only PDF can be read here. Choose a PDF file." })],
  [/^Ogiltig fil: .+$/, () => ({ sv: "Filen gick inte att läsa. Prova en annan fil.", en: "The file could not be read. Try another file." })],
  [
    /^Filen är (\d+) MB, taket är (\d+) MB\.$/,
    (m) => ({ sv: `Filen är ${m[1]} MB, taket är ${m[2]} MB.`, en: `The file is ${m[1]} MB, the limit is ${m[2]} MB.` })
  ]
];

/** En känd mening från backenden på båda språken, annars null (en okänd kan vara teknisk). */
export function kandText(sv: string): Text | null {
  const t = sv.trim();
  if (Object.prototype.hasOwnProperty.call(KANDA, t)) return { sv: t.replace(/\s+—\s+/g, ", "), en: KANDA[t] };
  for (const [monster, gor] of KANDA_MONSTER) {
    const m = t.match(monster);
    if (m) return gor(m);
  }
  return null;
}

/**
 * En svensk mening från backenden på båda språken: den kända engelskan, annars
 * `reserv.en`. Ett tankstreck mellan två led blir ett kommatecken (INV-UI-001:
 * inga tankstreck i gränssnittets text); meningen i övrigt står som den skrevs.
 */
export function backendtext(sv: string, reserv: Text): Text {
  const t = sv.trim();
  return kandText(t) ?? { sv: t.replace(/\s+—\s+/g, ", "), en: reserv.en };
}

/**
 * Proxyns tenantfel (`lib/snajp/tenant.ts`, `svarForTenantfel`): koden är
 * kontraktet, texten här är kundens mening på båda språken. `ej_aktiverad` är
 * ett eget läge (SU-008) och står inte här.
 */
const TENANTFEL: Record<string, Text> = {
  ej_inloggad: {
    sv: "Du är inte inloggad längre. Ladda om sidan och logga in igen.",
    en: "You are no longer signed in. Reload the page and sign in again."
  },
  nyckel_saknas: {
    sv: "Arbetsytan gick inte att öppna just nu. Felet ligger hos oss och är loggat. Försök igen om en stund.",
    en: "The workspace could not be opened right now. The fault is ours and has been logged. Try again in a while."
  }
};

/** Kundens mening för en tenantkod från proxyn, annars null. */
export function tenantbesked(kod: unknown): Text | null {
  return typeof kod === "string" && Object.prototype.hasOwnProperty.call(TENANTFEL, kod) ? TENANTFEL[kod] : null;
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
  // Proxyns tenantfel (401 ej_inloggad, 409/503 nyckel_saknas) bär en kod: kundens mening, aldrig en slumpad (SU-073).
  const tenant = tenantbesked(k.kod) ?? (status === 401 ? tenantbesked("ej_inloggad") : null);
  if (tenant) return { slag: "fel", text: tenant };
  const jobId = strang(k.job_id);
  if (status >= 200 && status < 300 && jobId) return { slag: "jobb", jobId };
  // Testlägets spärrar (TESTLAGE.md § 2.4): dagens ärenden (429 `testlage_dagstak`, `tak: "arenden"`),
  // meddelandena i ärendet (429 `testlage_meddelanden`) och widgetens 403 `testlage`: felkoder.ts egna texter.
  const testlage = testlagetext(k.detail);
  if (testlage) return { slag: "fel", text: testlage };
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
  // Ett tenantfel (503 nyckel_saknas) är ett svar, inte en hicka: det blir inte bättre av fler försök.
  return status >= 500 && kropp?.offline !== true && !tenantbesked(kropp?.kod);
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
  // Varje annat fel (401 utgången session, 409, 5xx som inte görs om) är ett misslyckande,
  // aldrig "väntar": annars stod "Agenten arbetar" kvar i tre och en halv minut (SU-073).
  if (status >= 400) return { slag: "misslyckat", text: null, kod: strang(k.kod) ?? (status === 401 ? "ej_inloggad" : null) };
  if (k.status === "completed") {
    // Klart utan resultat är ett trasigt svar, inte ett jobb som pågår.
    if (!k.result || typeof k.result !== "object") return { slag: "misslyckat", text: null, kod: null };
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

/**
 * Meningen för ett misslyckat jobb: en känd felkod har sin text på båda
 * språken, ett tenantfel sin, annars backendens kuraterade mening. Null: vyn
 * slumpar en av `FELTEXTER`.
 */
export function jobbesked(jobb: { text: string | null; kod: string | null }): Text | null {
  if (jobb.kod && Object.prototype.hasOwnProperty.call(KUNDFELKODER, jobb.kod)) return KUNDFELKODER[jobb.kod];
  const tenant = tenantbesked(jobb.kod);
  if (tenant) return tenant;
  return jobb.text ? backendtext(jobb.text, slumpad(FELTEXTER, 0)) : null;
}

// ---------------------------------------------------------------------------
// Sändningen som kedja: frågan, kallstarten, jobbet (SU-070 till SU-073)
// ---------------------------------------------------------------------------

/** Det kedjan behöver av omvärlden. Injicerat, så att testerna styr nätet och klockan. */
export type Miljo = {
  /** Ett anrop med tidsgräns i millisekunder; kastar vid nätfel och tidsgräns. */
  hamta: (url: string, init: RequestInit, ms: number) => Promise<Response>;
  vila: (ms: number) => Promise<void>;
  /** Falskt när vyn har lämnats: kedjan slutar utan att göra något mer. */
  levande: () => boolean;
};

/** Kroppen som JSON; en tom kropp, en HTML-sida eller en 204 blir null. */
const lasKropp = async (r: Response): Promise<Record<string, unknown> | null> =>
  ((await r.json().catch(() => null)) as Record<string, unknown> | null) ?? null;

/** Ett jobb, med omförsök efter 1, 2 och 4 s vid nätfel och 5xx (SU-071). Kastar när försöken är slut. */
export async function hamtaJobb(url: string, m: Miljo): Promise<Jobbutfall> {
  for (let forsok = 0; ; forsok += 1) {
    let status: number | null = null;
    let kropp: Record<string, unknown> | null = null;
    try {
      const r = await m.hamta(url, { method: "GET" }, 25_000);
      status = r.status;
      kropp = await lasKropp(r);
    } catch {
      status = null;
    }
    if (status != null && !omforsokbar(status, kropp)) return tolkaJobb(status, kropp);
    if (forsok >= JOBBPOLL_OMFORSOK_MS.length) throw new Error(`Testchatt: jobb gick inte att hamta (${status ?? "natfel"})`);
    await m.vila(JOBBPOLL_OMFORSOK_MS[forsok]);
  }
}

/** Kedjans utgång. `mottaget` säger om frågan kom fram till backenden (ett jobb skapades). */
export type Sandutgang =
  | { slag: "svar"; svar: string; runId: string | null; overlamnad: boolean }
  | { slag: "offline"; text: Text; mottaget: boolean }
  | { slag: "lasroll" }
  | { slag: "ej_aktiverad" }
  /** `text` null: vyn slumpar en av `FELTEXTER`. `orsak` går till konsolen, aldrig till bubblan. */
  | { slag: "fel"; text: Text | null; mottaget: boolean; orsak?: unknown }
  | { slag: "tidsgrans" }
  | { slag: "avbruten" };

/** Vägarna kedjan går genom. Testchattens inloggade rutter, om inget annat sägs. */
export type Chattvagar = { sand: string; jobb: (jobId: string) => string };
export const TESTCHATT_VAGAR: Chattvagar = {
  sand: "/api/snajp-support/testchatt",
  jobb: (id) => `/api/snajp-support/testchatt/jobb/${encodeURIComponent(id)}`
};

/**
 * Skickar frågan och väntar ut svaret: kallstarten görs om en gång efter 5 s
 * (SU-072), jobbet hämtas enligt schemat i `chattfas.ts` med omförsök per
 * hämtning (SU-071), och varje utgång är en mening för människor (SU-073).
 * `vaknar` och `fas` säger vad väntbubblan ska visa medan kedjan går.
 */
export async function skickaOchVanta({
  kropp,
  miljo: m,
  vagar = TESTCHATT_VAGAR,
  vaknar,
  fas
}: {
  kropp: unknown;
  miljo: Miljo;
  vagar?: Chattvagar;
  vaknar?: (ja: boolean) => void;
  fas?: (fas: string | null) => void;
}): Promise<Sandutgang> {
  let utfall: Sandutfall = { slag: "fel", text: null };
  try {
    for (let forsok = 0; ; forsok += 1) {
      const r = await m.hamta(vagar.sand, { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(kropp) }, 45_000);
      utfall = tolkaSandsvar(r.status, await lasKropp(r));
      if (utfall.slag !== "offline" || forsok >= SAND_OMFORSOK_MS.length) break;
      vaknar?.(true);
      await m.vila(SAND_OMFORSOK_MS[forsok]);
      if (!m.levande()) return { slag: "avbruten" };
    }
  } catch (orsak) {
    return { slag: "fel", text: null, mottaget: false, orsak };
  } finally {
    vaknar?.(false);
  }
  if (!m.levande()) return { slag: "avbruten" };
  if (utfall.slag === "offline") return { slag: "offline", text: utfall.text, mottaget: false };
  if (utfall.slag === "lasroll") return { slag: "lasroll" };
  if (utfall.slag === "ej_aktiverad") return { slag: "ej_aktiverad" };
  if (utfall.slag === "fel") return { slag: "fel", text: utfall.text, mottaget: false };

  const url = vagar.jobb(utfall.jobId);
  try {
    for (let forsok = 0; forsok < POLL_FORSOK; forsok += 1) {
      await m.vila(pollpaus(forsok));
      if (!m.levande()) return { slag: "avbruten" };
      const jobb = await hamtaJobb(url, m);
      if (!m.levande()) return { slag: "avbruten" };
      if (jobb.slag === "borta") return { slag: "fel", text: null, mottaget: true };
      if (jobb.slag === "skur") {
        await m.vila(5000);
        continue;
      }
      if (jobb.slag === "offline") return { slag: "offline", text: jobb.text, mottaget: true };
      if (jobb.slag === "vantar") {
        if (jobb.fas) fas?.(jobb.fas);
        continue;
      }
      if (jobb.slag === "misslyckat") return { slag: "fel", text: jobbesked(jobb), mottaget: true };
      return { slag: "svar", svar: jobb.svar, runId: jobb.runId, overlamnad: jobb.overlamnad };
    }
  } catch (orsak) {
    return { slag: "fel", text: null, mottaget: true, orsak };
  }
  return { slag: "tidsgrans" };
}

/** En fråga som inte kom fram: texten, bilden och klient-id:t den skickades med (SU-074). */
export type Misslyckad = { text: string; bild: string | null; klientId: string };

/**
 * Är nästa sändning ett omförsök av frågan som inte kom fram? Bara när både
 * texten och bilden är oförändrade: då går samma `klient_id` (backenden ger
 * samma jobb tillbaka) och ingen andra bubbla. Annars är det en ny fråga.
 */
export function nastaSandning(
  misslyckad: Misslyckad | null,
  fraga: string,
  bild: string | null,
  nytt: () => string = nyttKlientId
): { klientId: string; omforsok: boolean } {
  const text = fraga.trim();
  if (misslyckad && misslyckad.text === text && misslyckad.bild === bild) return { klientId: misslyckad.klientId, omforsok: true };
  return { klientId: nytt(), omforsok: false };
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
 * Historiken efter en omladdning läggs FÖRE det som redan står i flödet: har
 * användaren hunnit skriva något (eller lagt ett dokument) medan den hämtades
 * står det kvar efter samtalet, och det tidigare samtalet försvinner inte
 * (SU-079). Ett inlägg som redan står (samma id) läggs inte dit en gång till.
 */
export function sammanfoga<T extends { id: string }>(nu: T[], hamtad: T[]): T[] {
  const finns = new Set(nu.map((i) => i.id));
  return [...hamtad.filter((h) => !finns.has(h.id)), ...nu];
}

/** Svaret på `POST /api/snajp-support/testchatt/samtal`. */
export type Samtalssvar = { overlamnad?: boolean; meddelanden?: Samtalsrad[] };

/** Klockan pollningen går på. Injicerad, så att testerna styr tiden. */
export type Klocka = {
  nu: () => number;
  satt: (gor: () => void, ms: number) => unknown;
  rensa: (id: unknown) => void;
};

/**
 * Hämtningen av medarbetarens svar medan samtalet är överlämnat (SU-078): var
 * 4:e s i två minuter, sedan var 10:e, slut efter 30 min eller när samtalet
 * lämnats tillbaka till agenten.
 *
 * Kedjan är EN: `igang` är sann från `starta` tills kedjan slutar, också medan
 * ett varv väntar på svaret, så att en andra överlämning under tiden inte
 * startar en andra kedja. `stoppa` (avmonteringen) rensar timern och gör att
 * ett varv som redan väntar inte schemalägger något mer.
 *
 * `synlig` (valfri, steg 5.9): ett varv medan den ger falskt hämtar ingenting
 * utan väntar sin paus och frågar igen, så att en dold flik inte läser samtalet
 * och varven tas upp när fliken syns. Utan den (testchatten) hämtar varje varv.
 */
export function samtalspollning({
  hamta,
  paSvar,
  klocka,
  synlig
}: {
  hamta: () => Promise<Samtalssvar | null>;
  paSvar: (svar: Samtalssvar | null) => void;
  klocka: Klocka;
  synlig?: () => boolean;
}) {
  let igang = false;
  let stoppad = false;
  let timer: unknown = null;
  let start = 0;
  const slut = () => {
    igang = false;
    timer = null;
  };
  const varv = async () => {
    timer = null;
    if (stoppad) return slut();
    if (synlig && !synlig()) {
      const vila = nastaSamtalspaus(klocka.nu() - start);
      if (vila == null) return slut();
      timer = klocka.satt(() => void varv(), vila);
      return;
    }
    const svar = await hamta();
    if (stoppad) return slut();
    paSvar(svar);
    const paus = nastaSamtalspaus(klocka.nu() - start);
    // Samtalet lämnat tillbaka till agenten, eller fönstret har stått för länge.
    if ((svar && !svar.overlamnad) || paus == null) return slut();
    timer = klocka.satt(() => void varv(), paus);
  };
  return {
    starta() {
      if (igang || stoppad) return;
      igang = true;
      start = klocka.nu();
      timer = klocka.satt(() => void varv(), nastaSamtalspaus(0) ?? POLL_TAT_MS);
    },
    stoppa() {
      stoppad = true;
      if (timer != null) klocka.rensa(timer);
      slut();
    },
    get igang() {
      return igang;
    }
  };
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

/** Backendens gränser för en artikel (`schemas.KbArticle`, `KbArticleRequest`). */
export const KB_RUBRIK_MIN = 3;
export const KB_RUBRIK_MAX = 200;
export const KB_TEXT_MIN = 10;
export const KB_TEXT_MAX = 8000;
export const KB_MAX_ARTIKLAR = 50;

/** Varför texten inte kan sparas som den står. */
export type KbHinder = "rubrik_kort" | "rubrik_lang" | "text_tom" | "text_kort" | "for_manga";

export type KbPlan = { artiklar: { title: string; content: string }[]; delar: number; hinder: KbHinder | null };

/**
 * Var i `text` (mellan `lag` och `hog`) en del helst slutar: vid ett stycke, en
 * rad, en mening eller ett ord, så nära `ideal` som möjligt.
 */
function brytpunkt(text: string, lag: number, ideal: number, hog: number): number {
  for (const sep of ["\n\n", "\n", ". ", " "]) {
    const kandidater = [text.lastIndexOf(sep, ideal), text.indexOf(sep, ideal)]
      .map((p) => (p < 0 ? -1 : sep === ". " ? p + 1 : p))
      .filter((p) => p >= lag && p <= hog)
      .sort((a, b) => Math.abs(a - ideal) - Math.abs(b - ideal));
    if (kandidater.length) return kandidater[0];
  }
  return ideal;
}

/**
 * Texten i så få delar som ryms (högst `max` tecken var), ungefär lika stora och
 * brutna vid ett stycke, en rad, en mening eller ett ord. Ingen del blir kort:
 * varje del är minst hälften av en jämn delning.
 */
export function delaText(text: string, max: number = KB_TEXT_MAX): string[] {
  const t = text.trim();
  if (!t) return [];
  const n = Math.ceil(t.length / max);
  const delar: string[] = [];
  let start = 0;
  for (let k = 0; k < n - 1; k += 1) {
    const kvar = n - k;
    const storlek = (t.length - start) / kvar;
    const ideal = Math.round(start + storlek);
    // Resten måste rymmas i de delar som är kvar, och ingen del får bli för kort eller för lång.
    const lag = Math.max(t.length - (kvar - 1) * max, Math.ceil(start + storlek / 2));
    const hog = Math.min(start + max, Math.floor(ideal + storlek / 2));
    const snitt = brytpunkt(t, lag, ideal, hog);
    delar.push(t.slice(start, snitt).trim());
    start = snitt;
  }
  delar.push(t.slice(start).trim());
  return delar.filter(Boolean);
}

/**
 * Vad som sparas i kunskapsbasen ur ett dokumentkort (SU-082): en artikel, eller
 * en per del när texten är längre än backendens 8000 tecken, med rubriken och
 * `delord` ("del 1 av 3") i parentes. Rubriken kortas så att den med delordet
 * ryms i 200 tecken. `hinder` säger varför inget går att spara.
 */
export function kbArtiklar(titel: string, innehall: string, delord: (i: number, n: number) => string = (i, n) => `del ${i} av ${n}`): KbPlan {
  const rubrik = titel.trim();
  const delar = delaText(innehall);
  const n = delar.length;
  const hinder: KbHinder | null = !n
    ? "text_tom"
    : rubrik.length < KB_RUBRIK_MIN
      ? "rubrik_kort"
      : rubrik.length > KB_RUBRIK_MAX
        ? "rubrik_lang"
        : delar.some((d) => d.length < KB_TEXT_MIN)
          ? "text_kort"
          : n > KB_MAX_ARTIKLAR
            ? "for_manga"
            : null;
  if (hinder) return { artiklar: [], delar: n, hinder };
  if (n === 1) return { artiklar: [{ title: rubrik, content: delar[0] }], delar: 1, hinder: null };
  const artiklar = delar.map((content, i) => {
    const svans = ` (${delord(i + 1, n)})`;
    return { title: rubrik.slice(0, KB_RUBRIK_MAX - svans.length).trimEnd() + svans, content };
  });
  return { artiklar, delar: n, hinder: null };
}

// ---------------------------------------------------------------------------
// Agentens förslag
// ---------------------------------------------------------------------------

/**
 * Ett förslag ur `GET /api/agent/forslag` (agent_suggestions, migration 051). Samma
 * typ i testchatten och i Lärande (lib/crm/larande.ts). `content` är jsonb: en
 * kunskapsartikel bär `{title, content, category}`, en marknadsinsikt `{gap,
 * icp_adjustment, evidence}`. Bara de fälten läses, aldrig något annat.
 */
export type RaForslag = {
  id: string;
  /** `support` eller `leads` (migration 051 tillåter inget annat). */
  agent_type?: string;
  kind: string;
  title: string;
  content: { title?: string; content?: string; category?: string; gap?: string; icp_adjustment?: string; evidence?: unknown[] } | string;
  /** `ny`, `godkand` eller `avfard`. */
  status: string;
  created_at: string;
};

/** jsonb kan nå klienten som sträng beroende på proxyled: ett objekt, eller tomt. */
export function tolkaJson(s: string): Record<string, unknown> {
  try {
    const v: unknown = JSON.parse(s);
    return v && typeof v === "object" ? (v as Record<string, unknown>) : {};
  } catch {
    return {};
  }
}

/**
 * Förslagen som är nya sedan fliken öppnades och inte redan står i flödet (SU-083).
 * Bara supportens kunskapsartiklar: `GET /agent/forslag` bär också Iris
 * marknadsinsikter, och de hör inte hemma i supportens testchatt.
 */
export function nyaForslag(lista: RaForslag[], kanda: ReadonlySet<string>, oppnadMs: number): RaForslag[] {
  return lista.filter((f) => {
    if (f.kind !== "kb_article") return false;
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

/** Bilden följer frågan: den som får fråga får bifoga en bild, så den har ingen egen flagga. */
export type Chattverktyg = { fraga: boolean; dokument: boolean; tummar: boolean; forslagsval: boolean };

/**
 * Vad den som tittar får göra i testchatten. Läsrollen skriver ingenting (proxyn
 * svarar 403 på varje POST, SU-200). Under ett kundbesök går frågan som test
 * (proxyn märker den `is_test`), men kunskapsbasen, återkopplingen och förslagen
 * är kundens riktiga data och ändras inte. Knapparna stängs av med skälet; de göms inte.
 */
export function chattverktyg({ lasare, besok }: { lasare: boolean; besok: boolean }): Chattverktyg {
  if (lasare) return { fraga: false, dokument: false, tummar: false, forslagsval: false };
  if (besok) return { fraga: true, dokument: false, tummar: false, forslagsval: false };
  return { fraga: true, dokument: true, tummar: true, forslagsval: true };
}
