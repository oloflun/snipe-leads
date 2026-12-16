/**
 * Iris inställningar i CRM:et (steg 4.5, `/dashboard/installningar/iris`): typerna för
 * `GET/PUT /leads/config`, `GET /leads/profil`, `GET /leads/jev/statistik` och
 * `GET /integrationer`, och anropet som behåller backendens fältfel.
 *
 * Samma backend och samma ändpunkter som dagens Inställningar › Iris
 * (components/leads/IrisInstallningar.tsx). Formen på svaren är backendens
 * (snajp-support/app/api/leads.py:get_leads_config, put_leads_config).
 */
import { CrmFel, type Faltfel } from "@/lib/crm/api";
import { PROXYKODER, testlagekod, testlagetext } from "@/lib/crm/felkoder";
import type { Localized } from "@/lib/i18n";
import type { IcpNyckel } from "@/lib/leads/icpLabels";

export type Autonomi = "draft" | "first_contact" | "meeting" | "auto_send";

export type Icp = {
  industries: string[];
  exclude_industries: string[];
  geography: string[];
  roles: string[];
  must_have: string[];
  deal_breakers: string[];
  company_size: { min: number | null; max: number | null };
  geo: string[];
  sni_codes: string[];
  exclude_sni: string[];
  exclude_domains: string[];
  size: { anstallda_min: number | null; anstallda_max: number | null; omsattning_min: number | null; omsattning_max: number | null };
  max_prospects_per_run: number;
};

export type Eskalering = {
  osaker_kvalificering: boolean;
  kvalificeringstroskel: number;
  prisfragor: boolean;
  negativt_svar: boolean;
  juridik: boolean;
};

export type LeadTyp = "iris" | "lista" | "import" | "inkorg";
export type PerTyp = { utkast_auto: boolean; uppfoljning_dagar: number };
export type Automation = {
  per_typ: Record<LeadTyp, PerTyp>;
  jev_bortval: boolean;
  autopilot: { pa: boolean; leads_per_dag: number };
  struktur: "produkt" | "a" | "b";
  /** Högst så många uppföljningar utan svar, 0 till 4. Saknas i en äldre backend. */
  max_uppfoljningar?: number;
};

/** Tonen i Iris svar och uppföljningar (2026-12-13, leads/svarston.py). */
export type Svarston = {
  ton: "avslappnad" | "neutral" | "formell";
  tilltal: "spegla" | "du" | "ni";
  avslutning: "halsningar" | "mvh" | "vanliga_halsningar";
};
/** Backendens standard (svarston.STANDARD), när svaret saknar fältet. */
export const SVARSTON_STANDARD: Svarston = { ton: "avslappnad", tilltal: "spegla", avslutning: "halsningar" };
export const TONER: { v: Svarston["ton"]; namn: Localized; exempel: Localized }[] = [
  {
    v: "avslappnad",
    namn: { sv: "Avslappnad", en: "Relaxed" },
    exempel: {
      sv: "Kul att höra! Jag tänker att vi bokar in ett möte under nästa vecka, hur ser det ut för dig på tisdag?",
      en: "Great to hear! How about we book a meeting next week, does Tuesday work for you?"
    }
  },
  {
    v: "neutral",
    namn: { sv: "Neutral", en: "Neutral" },
    exempel: {
      sv: "Tack för svaret. Ska vi ta ett kort möte nästa vecka? Tisdag passar bra för min del.",
      en: "Thanks for your reply. Shall we have a short meeting next week? Tuesday works well for me."
    }
  },
  {
    v: "formell",
    namn: { sv: "Formell", en: "Formal" },
    exempel: {
      sv: "Tack för ditt svar. Jag föreslår att vi bokar ett kort möte under nästa vecka. Skulle tisdag passa dig?",
      en: "Thank you for your reply. I suggest we arrange a short meeting next week. Would Tuesday suit you?"
    }
  }
];
export const TILLTAL: { v: Svarston["tilltal"]; namn: Localized }[] = [
  { v: "spegla", namn: { sv: "Som de själva skriver", en: "The way they write" } },
  { v: "du", namn: { sv: "Alltid du", en: "Always \"du\" (informal)" } },
  { v: "ni", namn: { sv: "Alltid ni", en: "Always \"ni\" (formal)" } }
];
export const AVSLUTNINGAR: { v: Svarston["avslutning"]; namn: Localized }[] = [
  { v: "halsningar", namn: { sv: "Hälsningar,", en: "Hälsningar, (Best,)" } },
  { v: "mvh", namn: { sv: "Mvh,", en: "Mvh, (Best,)" } },
  { v: "vanliga_halsningar", namn: { sv: "Vänliga hälsningar,", en: "Vänliga hälsningar, (Best regards,)" } }
];
export type CrmSynk = { leverantor: "hubspot" | "pipedrive" | null; integration_id: string | null };

/** `settings.signatur` som backenden normaliserat den (app/leads/signatur.py). `null` när den saknas eller är avstängd. */
export type Signaturfalt = {
  namn?: string;
  titel?: string;
  verksamhet?: string;
  telefon?: string;
  epost?: string;
  ort?: string;
  webb?: string;
  bolag?: string;
  logotyp_url?: string;
};

/** Mötesinställningarna (planen 2026-12-04, del E och F), i backendens normaliserade form (leads/moten.py). */
export type Motesform = "teams" | "meet" | "telefon" | "besok" | "lank";
export type Motesinstallningar = {
  tidszon: string;
  langd_minuter: number;
  /** Veckodagar som Python räknar dem: måndag 0 till söndag 6. */
  dagar: number[];
  fran: string;
  till: string;
  form: Motesform;
  /** Den som håller mötena. null = arbetsytans ägare. */
  vard_user_id: string | null;
};
export const MOTESLANGDER = [15, 20, 30, 45, 60, 90] as const;
export const MOTESFORMER: { v: Motesform; namn: Localized }[] = [
  { v: "teams", namn: { sv: "Teams", en: "Teams" } },
  { v: "meet", namn: { sv: "Google Meet", en: "Google Meet" } },
  { v: "telefon", namn: { sv: "Telefon", en: "Phone" } },
  { v: "besok", namn: { sv: "Besök", en: "In person" } },
  { v: "lank", namn: { sv: "Egen länk", en: "Own link" } }
];
export const VECKODAGAR: Localized[] = [
  { sv: "Måndag", en: "Monday" },
  { sv: "Tisdag", en: "Tuesday" },
  { sv: "Onsdag", en: "Wednesday" },
  { sv: "Torsdag", en: "Thursday" },
  { sv: "Fredag", en: "Friday" },
  { sv: "Lördag", en: "Saturday" },
  { sv: "Söndag", en: "Sunday" }
];
/** Klockslagen att välja mellan, varje halvtimme 07:00 till 19:00 (koden godtar möten mellan 7 och 19). */
export const MOTESKLOCKSLAG: string[] = Array.from({ length: 25 }, (_, i) => {
  const minuter = 7 * 60 + i * 30;
  return `${String(Math.floor(minuter / 60)).padStart(2, "0")}:${minuter % 60 === 0 ? "00" : "30"}`;
});

/** `GET /kalender/vardar`: vem som kan hålla mötena. */
export type Motesvard = { user_id: string; email: string | null; roll: string | null; kalender: string | null };
export type Vardsvar = { vardar: Motesvard[]; vard_user_id: string | null };

export type Produkt = { namn: string; nytta: string };
export type Segment = { bransch: string; varfor: string };

/** `GET /leads/config`. PUT svarar med en delmängd (autonomi, icp, eskalering, automation, crm_synk, signatur). */
export type Konfig = {
  autonomy: Autonomi;
  autonomy_description: string;
  autonomy_levels: { value: Autonomi; description: string }[];
  icp: Icp;
  eskalering: Eskalering;
  automation: Automation;
  crm_synk: CrmSynk;
  signatur: Signaturfalt | null;
  produkter: Produkt[];
  segment: Segment[];
  offentlig_sektor: boolean;
  webbplats_kravs: boolean;
  behov: string;
  /** Saknas i ett svar från en backend före del E. */
  moten?: Motesinstallningar;
  /** Saknas i ett svar från en backend före 2026-12-13. */
  svarston?: Svarston;
  options: {
    geo: { value: string; label: string }[];
    sni: { value: string; label: string }[];
    max_prospects_per_run_tak: number;
    smaforetag_anstallda: [number, number];
  };
};

/** Det PUT /leads/config tar emot. Bara skickade fält ändras (leads.py:put_leads_config slår ihop). */
export type Konfigandring = Partial<{
  autonomy: Autonomi;
  icp: Partial<Icp>;
  eskalering: Partial<Eskalering>;
  automation: Partial<{ per_typ: Partial<Record<LeadTyp, Partial<PerTyp>>>; jev_bortval: boolean; autopilot: Partial<Automation["autopilot"]>; struktur: "produkt" | "a" | "b"; max_uppfoljningar: number }>;
  svarston: Partial<Svarston>;
  crm_synk: CrmSynk;
  signatur: Signaturfalt & { aktiv: boolean };
  produkter: Produkt[];
  segment: Segment[];
  offentlig_sektor: boolean;
  webbplats_kravs: boolean;
  behov: string;
  /** `vard_user_id: ""` = arbetsytans ägare. */
  moten: Partial<Omit<Motesinstallningar, "vard_user_id">> & { vard_user_id?: string };
}>;

/** Iris-profilen (`GET /leads/profil`, app/leads/profil.py). */
export type Profil = {
  kalla: "ai" | "regler";
  anmarkning?: string;
  egen_bransch: string | null;
  erbjudande: string;
  malgrupp: string;
  branscher: string[];
  undvik_branscher: string[];
  kommuner: string[];
  omraden?: string[];
  geo_prioritet: { etikett: string; postnr_prefix: string[] }[];
  anstallda_min: number | null;
  anstallda_max: number | null;
  utan_webbplats: boolean;
  kriterier: { id: string; text: string; krav: "maste" | "bor"; kallmening: string }[];
  uteslut: { text: string; kallmening: string }[];
  roller: string[];
  otolkat?: string[];
};

/** Förbedömningens träffsäkerhet (`GET /leads/jev/statistik`, app/leads/jev.py:statistik). */
export type Forbedomning = {
  lage: "off" | "skugga" | "pa" | string;
  triagerade: number;
  jev_skulle_falla: number;
  falska_bortval: number;
  falska_bortval_andel: number | null;
  klassade: number;
  klassning_overens_med_niva: number | null;
};

/** `GET /integrationer`: `hemligheter` bär bara NAMNEN (maskerade värden), aldrig värdena. Värdena läses aldrig här. */
export type Integration = { id: string; namn: string; typ: string; aktiv: boolean; hemligheter?: Record<string, string> };

// ---------------------------------------------------------------------------
// Gränserna backenden håller (api/schemas.py)
// ---------------------------------------------------------------------------

export const MAX_PRODUKTER = 8;
export const MAX_SEGMENT = 6;
export const PRODUKTNAMN_MAX = 80;
export const NYTTA_MAX = 400;
export const BRANSCH_MAX = 80;
export const VARFOR_MAX = 240;
export const SIGNATURFALT_MAX = 200;
export const LOGOTYP_MAX = 500;
export const BEHOV_MAX = 240;
export const LEADS_PER_DAG = { min: 1, max: 50 } as const;
export const UPPFOLJNING_DAGAR = { min: 0, max: 60 } as const;
/** Högsta antalet uppföljningar (automation.MAX_UPPFOLJNINGAR), och standarden när inget valts. */
export const UPPFOLJNINGAR_MAX = { min: 0, max: 4, standard: 2 } as const;

export const LEAD_TYPER: LeadTyp[] = ["iris", "lista", "import", "inkorg"];
export const LEAD_TYP_NAMN: Record<LeadTyp, Localized> = {
  iris: { sv: "Iris", en: "Iris" },
  lista: { sv: "Listor", en: "Lists" },
  import: { sv: "Import", en: "Import" },
  inkorg: { sv: "Inkorg", en: "Inbox" }
};

export const AUTONOMI_NAMN: Record<Autonomi, Localized> = {
  draft: { sv: "Bara utkast", en: "Drafts only" },
  first_contact: { sv: "Första kontakten", en: "First contact" },
  meeting: { sv: "Till bokat möte", en: "Up to a booked meeting" },
  auto_send: { sv: "Skickar automatiskt", en: "Sends automatically" }
};

/** Målgruppens fritextfält, i formulärets ordning. Etiketterna kommer ur lib/leads/icpLabels.ts. */
export const ICP_LISTFALT: IcpNyckel[] = ["industries", "exclude_industries", "geography", "roles", "must_have", "deal_breakers"];

/** "Bygg, tillverkning" blir ["Bygg", "tillverkning"]. */
export const somLista = (v: string) =>
  v
    .split(",")
    .map((x) => x.trim())
    .filter(Boolean);

// ---------------------------------------------------------------------------
// Anropet
// ---------------------------------------------------------------------------

/** Pydantics feltyper, på läsarens språk. Fältet står bredvid, så meningen säger bara vad som är fel. */
const PYDANTISKA: Record<string, Localized> = {
  string_too_short: { sv: "Fältet får inte vara tomt.", en: "The field cannot be empty." },
  string_too_long: { sv: "Texten är för lång.", en: "The text is too long." },
  too_long: { sv: "Det är för många rader.", en: "There are too many rows." },
  greater_than_equal: { sv: "Talet är för litet.", en: "The number is too small." },
  less_than_equal: { sv: "Talet är för stort.", en: "The number is too large." },
  int_parsing: { sv: "Värdet är inte ett heltal.", en: "The value is not a whole number." },
  missing: { sv: "Fältet saknas.", en: "The field is missing." },
  extra_forbidden: { sv: "Fältet känns inte igen.", en: "The field is not recognised." }
};

export const pydantiskText = (kod: string): Localized => PYDANTISKA[kod] ?? { sv: "Värdet går inte att spara.", en: "The value cannot be saved." };

type Felkropp = { detail?: unknown; error?: string; kod?: string };

/**
 * Skrivvakten (INV-SEC-014): en inställningssida som öppnats för en kund får
 * aldrig spara hos en annan. `OsparatSkydd` (components/crm/app/installningar/
 * Osparat.tsx) sätter den medan sidan visas; den kastar när identiteten bytts
 * sedan sidan renderades, och varje anrop som skriver (allt utom GET) går
 * igenom den först.
 */
let skrivvakt: (() => Promise<void>) | null = null;

export function sattSkrivvakt(vakt: () => Promise<void>): () => void {
  skrivvakt = vakt;
  return () => {
    if (skrivvakt === vakt) skrivvakt = null;
  };
}

/**
 * Som `irisAnrop`, men backendens fältfel följer med som `falt`: pydantics 422
 * har `loc` (`["body", "signatur", "namn"]`), som blir `signatur.namn`, med
 * feltypen som kod. Ett fel som bara är en mening (målgruppens validering)
 * kommer som text; `icpFalt` pekar ut fältet den gäller.
 */
export async function installningsAnrop<T>(vag: string, init?: RequestInit): Promise<T> {
  const metod = (init?.method ?? "GET").toUpperCase();
  if (metod !== "GET" && skrivvakt) await skrivvakt();
  const svar = await fetch(`/api/snajp-support${vag}`, {
    cache: "no-store",
    ...init,
    headers: init?.body ? { "Content-Type": "application/json", ...init.headers } : init?.headers
  });
  if (svar.status === 204) return null as T;
  const kropp = (await svar.json().catch(() => null)) as (T & Felkropp) | null;
  if (svar.ok) return kropp as T;
  // Testläget (docs/crm/TESTLAGE.md § 2.4): koppla, synka och prova svarar 403 `testlage` med en egen text (felkoder.ts).
  const testlage = testlagetext(kropp?.detail);
  if (testlage) throw new CrmFel(testlage, svar.status, testlagekod(kropp?.detail));
  const kod = typeof kropp?.kod === "string" ? kropp.kod : null;
  const detalj = kropp?.detail;
  const falt: Faltfel[] = [];
  let mening: string | null = null;
  if (typeof detalj === "string") mening = detalj;
  else if (Array.isArray(detalj)) {
    for (const d of detalj) {
      if (!d || typeof d !== "object") continue;
      const loc = (d as { loc?: unknown }).loc;
      const typ = String((d as { type?: unknown }).type ?? "");
      if (Array.isArray(loc) && loc.length > 1) falt.push({ field: loc.slice(1).map(String).join("."), code: typ });
    }
    mening = detalj.map((d) => (d && typeof d === "object" && "msg" in d ? String((d as { msg: unknown }).msg) : "")).filter(Boolean).join("; ") || null;
  } else if (detalj && typeof detalj === "object") {
    // Kunskapsbasens nej (P7): `{kod, code, message, meddelande, message_en}`. Koden följer med, och
    // meningen står på sitt språk. Ytan väljer helst text på koden (lib/crm/saljfakta.ts).
    const d = detalj as { kod?: unknown; code?: unknown; message?: unknown; meddelande?: unknown; message_en?: unknown };
    const kodIDetalj = typeof d.kod === "string" ? d.kod : typeof d.code === "string" ? d.code : null;
    const sv = typeof d.meddelande === "string" ? d.meddelande : typeof d.message === "string" ? d.message : null;
    const en = typeof d.message_en === "string" ? d.message_en : typeof d.message === "string" ? d.message : sv;
    if (kodIDetalj && sv) throw new CrmFel({ sv, en: en ?? sv }, svar.status, kodIDetalj, [], null, detalj as Record<string, unknown>);
    if (typeof d.message === "string") mening = d.message;
  }
  const okant: Localized = { sv: `Anropet gick inte igenom (HTTP ${svar.status}).`, en: `The request failed (HTTP ${svar.status}).` };
  // Serverns egna meningar är svenska; de visas som de står på båda språken, som i dagens inställningar.
  const text: Localized = falt.length
    ? { sv: "Några fält behöver rättas.", en: "Some fields need fixing." }
    : mening
      ? { sv: mening, en: mening }
      : ((kod ? PROXYKODER[kod] : undefined) ?? okant);
  throw new CrmFel(text, svar.status, kod, falt);
}

/** Felets text, eller en allmän mening när det inte är ett känt fel. */
export const feltext = (e: unknown): Localized => (e instanceof CrmFel ? e.text : { sv: "Det gick inte att spara. Försök igen.", en: "Could not save. Try again." });

/**
 * Målgruppens fält som en mening från `validate_icp` gäller (LK-137), så att
 * felet står vid fältet. Meningarna är backendens (app/leads/icp.py), och det som
 * inte går att knyta till ett fält visas överst i kortet.
 */
export type Malgruppsfalt = IcpNyckel | "geo" | "sni_codes" | "anstallda" | "max_prospects_per_run";

/** Målgruppsfälten som står i formuläret. Taket per körning (`max_prospects_per_run`) har inget fält, så ett fel om det visas som backendens mening. */
export const SYNLIGA_MALGRUPPSFALT: readonly Malgruppsfalt[] = [...ICP_LISTFALT, "geo", "sni_codes", "anstallda"];

export function icpFalt(mening: string): Malgruppsfalt | null {
  const falt = mening.match(/^Fältet '([a-z_]+)'/);
  if (falt) {
    const f = falt[1];
    if (f === "geo" || f === "sni_codes") return f;
    if (f === "exclude_sni") return "sni_codes";
    return (["industries", "exclude_industries", "geography", "roles", "must_have", "deal_breakers"] as const).find((x) => x === f) ?? null;
  }
  if (/^Okänd region/.test(mening)) return "geo";
  if (/SNI-kod/.test(mening)) return "sni_codes";
  if (/anställda|anstallda|[Bb]olagsstorlek|Storleksfältet/.test(mening)) return "anstallda";
  if (/prospekt per körning/.test(mening)) return "max_prospects_per_run";
  return null;
}
