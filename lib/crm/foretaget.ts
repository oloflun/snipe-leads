/**
 * Företagets underlag i inställningarna (steg 5.2): Vad ni säljer, Kunskapsbas
 * och Så ska agenten låta. Samma vägar som dagens inställningar:
 *
 * - Vad ni säljer: server actions i `lib/actions/affarskontext.ts`, som själva
 *   grindar inloggning och läsroll och väljer väg i demo och kundbesök (IN-020
 *   till IN-024). Vyn tar källan som ett värde (`Affarskalla`), så att
 *   förhandsvisningen kan svara ur minnet med exakt samma form, som säljlistan.
 * - Kunskapsbasen: `/kb`, `/kb/forslag`, `/kb/skanna` och `/kb/forslag/beslut`
 *   genom proxyn (snajp-support/app/api/kb.py).
 * - Röstdokumentet: `GET`/`PUT /leads/soul`, och versionerna ur
 *   `GET /leads/context-docs?kind=soul` (varje sparning är en ny version).
 *
 * Inget här räknar ut något åt backenden: gränserna nedan är backendens egna
 * (schemas.KbArticle, KbArticleRequest, SoulRequest), så att ett fel kan sägas
 * vid fältet innan anropet faller.
 */
import { hamtaAffarskontext, sparaAffarskontext, type Affarskontextfalt, type AffarskontextResultat } from "@/lib/actions/affarskontext";
import { CrmFel } from "@/lib/crm/api";
import { installningsAnrop } from "@/lib/crm/iris/installningar";
import type { Andring, Bakning, Dokumentlage, Forhandsgranskningsanrop } from "@/lib/crm/onskemal";
import type { Localized } from "@/lib/i18n";
import { KANDA_KODER, kodtext, type Belagg, type Forlopp } from "@/lib/crm/saljfakta";
import { sidkropp, skanningskropp } from "@/lib/snajp/skanningsprofiler";

// ---------------------------------------------------------------------------
// Vad ni säljer
// ---------------------------------------------------------------------------

export type { Affarskontextfalt };

/** Var affärskontexten läses och sparas. */
export type Affarskalla = {
  hamta: () => Promise<Affarskontextfalt | null>;
  spara: (falt: Affarskontextfalt) => Promise<AffarskontextResultat>;
};

/** Den riktiga källan: server actions med grinden i varje funktion. */
export const SERVERKALLA: Affarskalla = { hamta: hamtaAffarskontext, spara: sparaAffarskontext };

/** Serverns meningar är svenska; de kända får sitt engelska par här. En okänd visas som den står. */
const AFFARSBESKED: { monster: RegExp; en: (m: RegExpMatchArray) => string }[] = [
  { monster: /^Du måste vara inloggad\.$/, en: () => "You must be signed in." },
  { monster: /^Ditt konto har läsbehörighet/, en: () => "Your account has read access. You can follow everything, but not change anything." },
  { monster: /^Skriv en rad om vad ni säljer\./, en: () => "Write a line about what you sell. That is what the agents will sell." },
  { monster: /^Kunde inte hämta affärskontexten\.$/, en: () => "Could not load the business context." },
  {
    monster: /^Sparat\. Agenterna hämtar texten först när backenden svarar igen \((\d+)\)\.$/,
    en: (m) => `Saved. The agents pick up the text once the service responds again (${m[1]}).`
  },
  {
    monster: /^Sparat i arbetsytan\. Agenterna kunde inte nås just nu/,
    en: () => "Saved in the workspace. The agents could not be reached right now and will read the text on the next attempt."
  }
];

export function affarsbesked(sv: string): Localized {
  for (const { monster, en } of AFFARSBESKED) {
    const traff = sv.match(monster);
    if (traff) return { sv, en: en(traff) };
  }
  return { sv, en: sv };
}

/** Serverns fel när Vad ni säljer är tomt: det hör till fältet, inte till kortet. */
export const arProduktfel = (sv: string) => sv.startsWith("Skriv en rad om vad ni säljer.");

// ---------------------------------------------------------------------------
// Kunskapsbasen
// ---------------------------------------------------------------------------

/** En artikel som `GET /kb` lämnar den (storage.list_kb). */
export type Artikel = {
  id: string;
  title: string;
  content: string;
  category: string | null;
  source_url: string | null;
  /** Efter dagen lämnar sökningen inte ut artikeln till agenten (migration 117). */
  giltig_till: string | null;
  /** Exempelbasen i en testarbetsyta. Försvinner när eget innehåll läggs till (SU-133). */
  is_placeholder: boolean;
  created_at: string | null;
  /** Säljfakta (migration 191, P7): ett av de sex slagen, null för en säljartikel från före P7. */
  slag?: string | null;
  /** Kundens produkt faktan gäller, null för hela företaget. */
  produkt?: string | null;
  /** Varje faktum med sitt ordagranna citat och sidan det står på. */
  belagg?: Belagg[] | null;
  /**
   * `webbplats`: lagd direkt ur onboardingens första hämtning, inte granskad av kunden (märket
   * "från webbplatsen"). `forslag`: ett förslag kunden lagt till. null: kundens egen.
   */
  ursprung?: "webbplats" | "forslag" | null;
  uppdaterad_at?: string | null;
};

/** Märket "från webbplatsen": tillagd direkt, inte granskad. Kunden ska se den och kunna ta bort den (p7.md). */
export const arOgranskad = (a: Pick<Artikel, "ursprung">) => a.ursprung === "webbplats";

export type NyArtikel = { title: string; content: string; category?: string; slag?: string; produkt?: string };

/** `POST /kb`: de sparade, och hur många som fick en sökvektor (SU-123). */
export type Sparsvar = { created: Artikel[]; embeddings: number; utan_vektor: number };

/** Webbplatsskanningen (migration 121, `ss_kb_skanningar`). */
export type Skanning = {
  id: string;
  webbplats: string;
  status: "pagar" | "klar" | "fel";
  startad_av: "onboarding" | "kund";
  sidor: number | null;
  lasbara_sidor: number | null;
  forslag: number;
  redan_fanns: number;
  fel: string | null;
  startad_at: string;
  klar_at: string | null;
  /** P7: vad hämtningen tog ut (`support`, `salj`) och vilka enskilda sidor den gällde. */
  profiler?: string[] | null;
  adresser?: string[] | null;
  /** Under hämtningen; null innan första sidan är läst. */
  forlopp?: Forlopp | null;
  /** När den är klar. */
  utfall?: Hamtutfall | null;
  /** Vid `fel` (migration 192): se lib/crm/saljfakta.ts. null för rader från före 192. */
  fel_kod?: string | null;
};

/** Hämtningens utfall (`skanning.utfall`, p7.md "Förlopp och utfall"). */
export type Hamtutfall = {
  profiler?: string[];
  adresser?: string[];
  sidor?: {
    lasta?: { url: string; via?: string; lasbar?: boolean }[];
    blockerade?: string[];
    /** `orsak_kod` (och `http_status`, `till`) sedan granskningen S5; `orsak` är backendens svenska mening. */
    fel?: { url: string; orsak?: string; orsak_kod?: string | null; http_status?: number | null; till?: string | null }[];
    over_sidtaket?: string[];
    tiden_ute?: string[];
    over_anropstaket?: string[];
  } | null;
  js?: { lage?: string; behovde?: string[]; hamtade?: string[]; ej_hamtade?: string[]; anrop?: number; misslyckade?: number } | null;
  support?: { forslag?: number; redan_fanns?: number } | null;
  salj?: {
    fakta?: number;
    per_slag?: Record<string, number>;
    kasserade_antal?: number;
    kasserade?: { slag?: string; text?: string; source_url?: string; skal?: string; kod?: string }[];
    oforandrade?: number;
    foraldrade?: { artikel_id?: string; title?: string; text?: string; citat?: string; source_url?: string }[];
    foreslagna_produkter?: { namn: string; fakta?: number; kallor?: string[]; beskrivning?: string }[];
    tillagda?: number;
    forslag?: number;
    andrade?: number;
    redan_fanns?: number;
    direkt?: boolean;
  } | null;
};

/** Ett förslag som väntar på kundens beslut (`ss_kb_forslag`, status `vantar`). */
export type Forslag = {
  id: string;
  title: string;
  content: string;
  category: string;
  source_url: string | null;
  confidence: number | null;
  varningar: string[];
  /** Var förslaget kom ifrån (migration 157). `chatt` är Hjälprutan. */
  kalla?: "skanning" | "chatt" | "agent";
  /** Säljfakta (P7). Ett supportförslag har null här. */
  slag?: string | null;
  produkt?: string | null;
  belagg?: Belagg[] | null;
  /** Ett förslag som ändrar en artikel: den gamla bredvid (null för ett nytt förslag). */
  ersatter_artikel_id?: string | null;
  ersatter?: (Pick<Artikel, "id" | "title" | "content" | "source_url" | "slag" | "produkt" | "belagg" | "ursprung" | "created_at" | "uppdaterad_at">) | null;
};

/** Svaret på en start (`POST /kb/skanna`, 202). `kod: "pagar"`: en hämtning pågår redan, ingen ny startades. */
export type Startsvar = { job_id: string | null; status: string; webbplats: string; skanning: Skanning | null; kod?: string; profiler?: string[]; adresser?: string[]; direkt?: boolean };

/** Luckorna per produkt (`GET /kb/salj/luckor`). */
export type Lucka = { produkt: string | null; kand: boolean; finns: Record<string, number>; vantar: Record<string, number>; saknas: string[] };
export type Luckor = {
  slag: { slag: string; rubrik: string }[];
  foretaget: Lucka;
  produkter: Lucka[];
  fakta_utan_produkt: { produkt: string; artiklar: number; forslag: number }[];
  utan_slag: number;
};

/** Källorna (`GET /kb/kallor`). */
export type Kalla = { url: string; artiklar: number; forslag: number; tillagd_av_kund: boolean; senast_hamtad: string | null; via: string | null; lasbar: boolean | null };
export type Kallor = { webbplats: string | null; kallor: Kalla[]; tillagda: number; tillagda_tak: number };

/** Flytten (`POST /kb/salj/produkt`). */
export type Flyttsvar = { fran: string; till: string | null; flyttade: number; forslag: number; krockar: { artikel_id?: string; forslag_id?: string; title: string; slag?: string; kod: string }[] };

export type Forslagslage = { skanning: Skanning | null; forslag: Forslag[] };
export type Beslutssvar = { tillagda: string[]; avvisade: string[]; fanns_redan: string[] };

/** Backendens gränser per artikel och anrop (schemas.KbArticle, KbArticleRequest). */
export const RUBRIK_MIN = 3;
export const RUBRIK_MAX = 200;
export const TEXT_MIN = 10;
export const TEXT_MAX = 8000;
export const PER_ANROP = 50;
/** Uppladdningen skickas i satser om så här många, så att förloppet syns och en sats som faller inte tar de andra med sig. */
export const SATS = 10;

/** Hur ofta skanningens läge hämtas medan den pågår. Den tar en till tre minuter. */
export const SKANNING_POLL_MS = 4000;

export const kb = {
  lista: () => installningsAnrop<{ articles?: Artikel[] }>("/kb"),
  laggTill: (articles: NyArtikel[]) => installningsAnrop<Sparsvar>("/kb", { method: "POST", body: JSON.stringify({ articles }) }),
  taBort: (id: string) => installningsAnrop<{ deleted: string }>(`/kb/${encodeURIComponent(id)}`, { method: "DELETE" }),
  forslag: () => installningsAnrop<Partial<Forslagslage>>("/kb/forslag"),
  /**
   * `produkter` är kundens produkter (useDashboard().products). De avgör vad
   * hämtningen tar ut: artikelutkast med Support, säljfakta till Iris med
   * Leads (lib/snajp/skanningsprofiler.ts). Utan dem fick varje kund
   * supporthämtningen, också den som bara har Leads.
   */
  skanna: (webbplats: string, produkter: readonly string[] | null) =>
    installningsAnrop<Startsvar>("/kb/skanna", {
      method: "POST",
      body: JSON.stringify(skanningskropp(webbplats, produkter))
    }),
  /**
   * Lägg till sida och Hämta om (P7): bara de här sidorna hämtas, ingen
   * genomsökning. Webbplatsen utelämnas: backenden tar kundens egen.
   */
  sidor: (adresser: readonly string[], produkter: readonly string[] | null, hamtaOm = false) =>
    installningsAnrop<Startsvar>("/kb/skanna", {
      method: "POST",
      body: JSON.stringify(sidkropp(adresser, produkter, hamtaOm))
    }),
  luckor: () => installningsAnrop<Luckor>("/kb/salj/luckor"),
  kallor: () => installningsAnrop<Kallor>("/kb/kallor"),
  flytta: (fran: string, till: string | null) => installningsAnrop<Flyttsvar>("/kb/salj/produkt", { method: "POST", body: JSON.stringify({ fran, till }) }),
  besluta: (ids: string[], beslut: "lagg_till" | "avvisa") =>
    installningsAnrop<Beslutssvar>("/kb/forslag/beslut", { method: "POST", body: JSON.stringify({ ids, beslut }) })
};

/** Backendens kända meningar i kunskapsbasen, med sitt engelska par (kb.py). */
const KB_BESKED: Localized[] = [
  { sv: "Artikeln finns inte.", en: "The article does not exist." },
  { sv: "För många skanningar den senaste timmen. Försök igen senare.", en: "Too many scans in the last hour. Try again later." }
];

/** Felets text. Ett nej med kod får kodens text (lib/crm/saljfakta.ts); backendens kända meningar sitt engelska par. */
export function kbFeltext(e: unknown): Localized {
  if (e instanceof CrmFel && e.kod && KANDA_KODER.includes(e.kod)) return kodtext(e.kod, e.detalj ?? {}, e.text);
  if (e instanceof CrmFel) return KB_BESKED.find((b) => b.sv === e.text.sv) ?? e.text;
  return { sv: "Det gick inte. Försök igen om en stund.", en: "It did not work. Try again in a moment." };
}

/** Rubriken ur ett filnamn: utan ändelse, som i dagens uppladdning (SU-121). */
export const rubrikUrFilnamn = (namn: string) => namn.replace(/\.[^.]+$/, "").trim();

// ---------------------------------------------------------------------------
// Röstdokumentet
// ---------------------------------------------------------------------------

/** Backendens tak (SOUL_MAX_CHARS, SoulRequest). */
export const ROST_MAX = 4000;

type Kontextdokument = { id: string; content: string; version: number | null; source?: string | null; created_at: string | null };

/** Före och efter för hela dokumentet. Röstdokumentet bakas inte om av en modell: det kunden skriver är det agenten läser. */
function jamfor(fore: string, efter: string): Andring[] {
  const f = fore.trim();
  const e = efter.trim();
  if (f === e) return [];
  if (!f) return [{ typ: "lagg_till", ny: e }];
  if (!e) return [{ typ: "ta_bort", befintlig: f }];
  return [{ typ: "ersatt", befintlig: f, ny: e }];
}

/**
 * Anropen `Forhandsgranskning` tar emot, för röstdokumentet. Historiken är
 * dokumentets versioner (nyast först). Återställ sparar den gamla texten som en
 * ny version, på samma enda skrivväg (`PUT /leads/soul`, IN-042).
 */
export function rostAnrop(): Forhandsgranskningsanrop {
  let versioner: Kontextdokument[] = [];
  let aktuellt = "";
  return {
    async hamta(): Promise<Dokumentlage> {
      const [nu, lista] = await Promise.all([
        installningsAnrop<{ content?: string; max_chars?: number }>("/leads/soul"),
        // Versionerna är en artighet: faller listan visas dokumentet ändå.
        installningsAnrop<{ docs?: Kontextdokument[] }>("/leads/context-docs?kind=soul").catch(() => ({ docs: [] as Kontextdokument[] }))
      ]);
      versioner = [...(lista.docs ?? [])].sort((a, b) => (b.version ?? 0) - (a.version ?? 0));
      aktuellt = nu.content ?? "";
      return {
        dokument: aktuellt,
        max_tecken: nu.max_chars ?? ROST_MAX,
        historik: versioner.map((d) => ({ id: d.id, created_at: d.created_at, content: d.content, feedback: d.version != null ? `Version ${d.version}` : "" }))
      };
    },
    async forhandsgranska(text: string): Promise<Bakning> {
      return { dokument: text.trim(), andringar: jamfor(aktuellt, text) };
    },
    // Det som sparades gäller från och med nu, också om hämtningen efteråt faller: nästa jämförelse utgår från det.
    async spara(_text, dokument) {
      const svar = await installningsAnrop("/leads/soul", { method: "PUT", body: JSON.stringify({ content: dokument }) });
      aktuellt = dokument;
      return svar;
    },
    async aterstall(id: string) {
      const gammal = versioner.find((v) => v.id === id);
      if (!gammal) throw new CrmFel({ sv: "Versionen finns inte längre. Ladda om sidan.", en: "The version no longer exists. Reload the page." }, 404, null);
      const svar = await installningsAnrop("/leads/soul", { method: "PUT", body: JSON.stringify({ content: gammal.content }) });
      aktuellt = gammal.content;
      return svar;
    }
  };
}
