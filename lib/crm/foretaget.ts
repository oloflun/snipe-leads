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
import { skanningskropp } from "@/lib/snajp/skanningsprofiler";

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
};

export type NyArtikel = { title: string; content: string; category?: string };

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
};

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
    installningsAnrop<{ status: string; webbplats: string; skanning: Skanning | null }>("/kb/skanna", {
      method: "POST",
      body: JSON.stringify(skanningskropp(webbplats, produkter))
    }),
  besluta: (ids: string[], beslut: "lagg_till" | "avvisa") =>
    installningsAnrop<Beslutssvar>("/kb/forslag/beslut", { method: "POST", body: JSON.stringify({ ids, beslut }) })
};

/** Backendens kända meningar i kunskapsbasen, med sitt engelska par (kb.py). */
const KB_BESKED: Localized[] = [
  { sv: "Artikeln finns inte.", en: "The article does not exist." },
  { sv: "För många skanningar den senaste timmen. Försök igen senare.", en: "Too many scans in the last hour. Try again later." }
];

/** Felets text. Backendens kända meningar får sitt engelska par. */
export function kbFeltext(e: unknown): Localized {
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
