/**
 * Iris listor i CRM:et (steg 4.9): typerna, anropen och de rena reglerna för
 * `/dashboard/leads/listor` och listans egen sida.
 *
 * Samma backend och samma ändpunkter som dagens Leads › Listor
 * (components/leads/LeadslistorView.tsx), genom proxyn med `irisAnrop`:
 *
 *   GET    /leads/listor                               → { lists }
 *   GET    /leads/listor/{id}                          → { list, items }
 *   POST   /leads/listor            {titel, antal, overrides, mal?}   → 202 { list_id, job_id }
 *   POST   /leads/listor/kombinera  {titel, list_ids, kontaktfilter}  → 201 { list, items, dubbletter_bort }
 *   DELETE /leads/listor/{id}                          → { id, raderad }
 *   POST   /leads/listor/{id}/utkast  {item_ids}       → 202 { count, batch_id, processering }
 *   POST   /leads/listor/{id}/omprova {item_ids}       → 202 { rader, processering }
 *   POST   /leads/listor/{id}/items/{item}/prospekt    → { prospect, skapad }
 *   POST   /leads/import/granska    {kalla, rader}     → { flaggor }
 *   POST   /leads/import            {titel|list_id, rader, kalla, importinfo, ta_med_leads} → 201
 *
 * **Webbplatsbedömningen är hemlig** (CLAUDE.md, funktionslistans Sekretess).
 * Servern tar bort `webbniva` och `webbrevision` för kunder som inte får se den,
 * men lämnar `lan` och webbpoolsradens `signal_detalj` (som ÄR bedömningen i
 * klartext). Därför visar gränssnittet län, nivå och webbpoolens skäl bara när
 * svaret bär nivån eller revisionen (`bedomningSynlig`), och CSV-filen bär dem
 * aldrig: samma fält som en kopia till en annan kund (`admin_listor.py:LISTRADSFALT`).
 */
import { irisAnrop } from "@/lib/crm/iris/anrop";
import type { Lead } from "@/lib/crm/iris/lead";
import type { Kontaktspar } from "@/lib/crm/iris/kontaktspar";
import type { Locale, Localized } from "@/lib/i18n";
import type { Utkastfalt } from "@/lib/leads/utkast";

// ---------------------------------------------------------------------------
// Typerna, i backendens form
// ---------------------------------------------------------------------------

/** Hur många som hoppades över och varför (importens kvitto). */
export type Hoppade = {
  utan_bolag: number;
  dubbletter: number;
  redan_kund: number;
  redan_lead: number;
  sparrade: number;
  /** Den skyddade listan: rader som bara bar en allmän domän (gmail, hotmail). */
  allman_doman?: number;
};

/** Importens kvitto, sparat på listan (`lead_lists.importinfo`, migration 152). */
export type Importinfo = {
  fil: string;
  format: string;
  rader_i_fil: number;
  importerade: number;
  hoppade: Hoppade;
  anmarkningar: number;
  kolumner: Record<string, string>;
  importerad_at: string;
};

/** Processa om eller Skapa utkast: förloppet står kvar på listan (migration 110). */
export type Processering = {
  typ: "processa" | "utkast";
  status: "pagar" | "klar" | "fallen";
  startad: string;
  senast?: string | null;
  klar_at?: string | null;
  totalt: number;
  klara: number;
  utfall?: { mejl?: number; telefon?: number; utan?: number; avvecklade?: number } | null;
  levererade?: number | null;
  job_id?: string | null;
  sammanfattning?: string | null;
  rader?: string[] | null;
  fel?: string | null;
};

/** `sok` beställd, `kombinerad`, `import`, `crm` (befintliga kunder), `webbpool`, `saljlista` (dold), `listspar`. */
export type Lista = {
  id: string;
  titel: string;
  antal: number;
  status: "bestalld" | "byggs" | "klar" | "fel" | string;
  felorsak?: string | null;
  created_at?: string | null;
  completed_at?: string | null;
  item_count?: number | null;
  kalla?: string | null;
  kallistor?: string[] | null;
  kontaktfilter?: string | null;
  is_test?: boolean | null;
  processering?: Processering | null;
  importinfo?: Importinfo | null;
  /** En skyddad kundlista (migration 200): bara kontrollsummor, inga rader att öppna eller exportera. */
  skyddad?: boolean | null;
};

/** De fyra bedömda nivåerna (regel 18): de enda som har en etikett, ett filter och en plats i sorteringen. */
export type BedomdNiva = "akut" | "dalig" | "bra" | "mycket_bra";
/**
 * Nivån som backenden skriver. Utöver de fyra skriver webbpoolen `okand` (sajten
 * gick inte att bedöma, t.ex. en skymd bild) och `avvecklad` (bolaget avvecklas;
 * skälet står i `platshallare`), och ett framtida värde ska inte heller fälla vyn.
 */
export type Webbniva = BedomdNiva | "okand" | "avvecklad" | (string & {});

export type Listrad = {
  id: string;
  company_name: string;
  website?: string | null;
  ort?: string | null;
  contact_name?: string | null;
  contact_role?: string | null;
  contact_email?: string | null;
  contact_phone?: string | null;
  orgnr?: string | null;
  contact_level?: string | null;
  source_name?: string | null;
  source_url?: string | null;
  signal?: string | null;
  signal_detalj?: string | null;
  /** Webbpoolen (migration 108). Bara hos kunder som får se bedömningen bär raden nivån och revisionen. */
  lan?: string | null;
  webbniva?: Webbniva | null;
  webbrevision?: { modernitet?: number | null; brister?: string[] | null; platshallare?: string | null } | null;
  prospect_id?: string | null;
  kallor?: string[] | null;
  processad_at?: string | null;
  utkast_status?: Utkastfalt | null;
  avtalsslut?: string | null;
  extra?: Record<string, string | number | null> | null;
  /** P8: efterkontrollens spår på listspårets rader (ringlistan, ej kvalificerade). Bär aldrig webbplatsbedömningen. */
  kontaktspar?: Kontaktspar | null;
};

// ---------------------------------------------------------------------------
// Anropen
// ---------------------------------------------------------------------------

const enc = encodeURIComponent;

export const hamtaListor = () => irisAnrop<{ lists?: Lista[] }>("/leads/listor").then((s) => s?.lists ?? []);

export const hamtaLista = (id: string) => irisAnrop<{ list?: Lista; items?: Listrad[] }>(`/leads/listor/${enc(id)}`);

/**
 * Titeln STYR sökningen (`must_have`), som i dagens beställning. `mal: "saljlista"` lägger raderna i säljlistan.
 * `isTest`: adminens demovy beställer som test, som dagens app (LeadsListaRequest.is_test); ett kundbesök märks av proxyn.
 */
export const bestallLista = (titel: string, antal: number, mal: "lista" | "saljlista" = "lista", isTest = false) =>
  irisAnrop<{ list_id: string; job_id?: string }>("/leads/listor", {
    method: "POST",
    body: JSON.stringify({ titel, antal, overrides: { must_have: [titel] }, ...(mal === "saljlista" ? { mal } : {}), ...(isTest ? { is_test: true } : {}) })
  });

export type Kontaktfilter = "alla" | "telefon" | "mejl" | "bada";

export const kombineraListor = (titel: string, listIds: string[], kontaktfilter: Kontaktfilter) =>
  irisAnrop<{ list: Lista; items: Listrad[]; dubbletter_bort: number }>("/leads/listor/kombinera", {
    method: "POST",
    body: JSON.stringify({ titel, list_ids: listIds, kontaktfilter })
  });

export const taBortLista = (id: string) => irisAnrop<{ id: string; raderad: boolean }>(`/leads/listor/${enc(id)}`, { method: "DELETE" });

export const startaListutkast = (id: string, itemIds: string[]) =>
  irisAnrop<{ count: number; processering?: Processering }>(`/leads/listor/${enc(id)}/utkast`, { method: "POST", body: JSON.stringify({ item_ids: itemIds }) });

export const startaOmprova = (id: string, itemIds: string[]) =>
  irisAnrop<{ rader: number; processering?: Processering }>(`/leads/listor/${enc(id)}/omprova`, { method: "POST", body: JSON.stringify({ item_ids: itemIds }) });

/** Radens lead: skapas idempotent om raden saknar ett, och raden stannar i listan (LR-126). */
export const radensLead = (listId: string, itemId: string) =>
  irisAnrop<{ prospect?: Lead; skapad?: boolean }>(`/leads/listor/${enc(listId)}/items/${enc(itemId)}/prospekt`, { method: "POST" });

// ---------------------------------------------------------------------------
// Listans egenskaper
// ---------------------------------------------------------------------------

/** Status som betyder att agenten fortfarande arbetar: de hämtas om. */
export const PAGAENDE = new Set(["bestalld", "byggs"]);

/** En säljlistebeställning (105) är ingen lista att öppna, och kundlistan (098) står i sin egen vy. */
export const arEgenLista = (l: Lista) => l.kalla !== "saljlista" && l.kalla !== "crm";

/** Samma tak som backendens `_PROCESSERING_MAX_S`: en Processa om som stått still så länge dog med processen. */
const STILLA_MS = 45 * 60_000;

/** Pågår förloppet? Processa om räknas som dött när det stått still; Skapa utkast avgörs av körningen. */
export function pagar(p: Processering | null | undefined): boolean {
  if (p?.status !== "pagar") return false;
  if (p.typ !== "processa") return true;
  const senast = Date.parse(p.senast ?? p.startad);
  return Number.isNaN(senast) || Date.now() - senast < STILLA_MS;
}

export const LISTSTATUS: Record<string, Localized> = {
  bestalld: { sv: "Beställd", en: "Ordered" },
  byggs: { sv: "Byggs", en: "Building" },
  klar: { sv: "Klar", en: "Done" },
  fel: { sv: "Fel", en: "Failed" }
};

/**
 * Listans källa i en rad. En webbpoollista heter neutralt "Tilldelad lista" i
 * översikten: att den kommer ur webbpoolen är en del av den hemliga bedömningen,
 * och en kopierad webbpoollista behåller sin källa hos mottagaren (LR-131).
 */
export function kallText(l: Lista, text: (v: Localized) => string): string {
  if (l.kalla === "kombinerad") {
    const n = l.kallistor?.length ?? 0;
    return text({ sv: `Kombinerad av ${n} listor`, en: `Combined from ${n} lists` });
  }
  if (l.skyddad) return text({ sv: "Befintliga kunder som kontrollsummor, utesluts från Iris och listor", en: "Existing customers as checksums, excluded from Iris and lists" });
  if (l.kalla === "crm") return text({ sv: "Befintliga kunder, utesluts från Iris och listor", en: "Existing customers, excluded from Iris and lists" });
  if (l.kalla === "import") return l.importinfo?.fil ? text({ sv: `Importerad ur ${l.importinfo.fil}`, en: `Imported from ${l.importinfo.fil}` }) : text({ sv: "Import", en: "Import" });
  if (l.kalla === "webbpool") return text({ sv: "Tilldelad lista", en: "Assigned list" });
  return l.antal === 1 ? text({ sv: "1 beställd", en: "1 ordered" }) : text({ sv: `${l.antal} beställda`, en: `${l.antal} ordered` });
}

// ---------------------------------------------------------------------------
// Tider (Europe/Stockholm)
// ---------------------------------------------------------------------------

export const TIDSZON = "Europe/Stockholm";

/** Backenden skriver ibland "2026-10-06 09:00:00.123456+00:00": Safari tolkar bara formen med T. */
export function tolkaTid(iso: string | null | undefined): Date | null {
  if (!iso) return null;
  const d = new Date(iso.length === 10 ? `${iso}T12:00:00` : iso.replace(" ", "T").replace(/(\.\d{3})\d+/, "$1"));
  return Number.isNaN(d.getTime()) ? null : d;
}

/** "8 okt. 2026" i Stockholm. */
export function datumText(iso: string | null | undefined, locale: Locale): string | null {
  const d = tolkaTid(iso);
  return d ? d.toLocaleDateString(locale === "en" ? "en-GB" : "sv-SE", { day: "numeric", month: "short", year: "numeric", timeZone: TIDSZON }) : null;
}

/** "8 okt. 14:05" i Stockholm. */
export function klockslag(iso: string | null | undefined, locale: Locale): string {
  const d = tolkaTid(iso);
  return d ? d.toLocaleString(locale === "en" ? "en-GB" : "sv-SE", { day: "numeric", month: "short", hour: "2-digit", minute: "2-digit", timeZone: TIDSZON }) : "";
}

/** Dagens datum i Stockholm som ÅÅÅÅ-MM-DD. */
export const idagISO = () => new Date().toLocaleDateString("sv-SE", { timeZone: TIDSZON });

// ---------------------------------------------------------------------------
// Raderna: kontaktväg, filter och sortering (LR-125)
// ---------------------------------------------------------------------------

export type Kontaktvag = "telefon" | "mejl" | "bada";

export function kontaktvag(rad: Listrad): Kontaktvag | null {
  const tel = Boolean(rad.contact_phone);
  const mejl = Boolean(rad.contact_email);
  if (tel && mejl) return "bada";
  if (tel) return "telefon";
  if (mejl) return "mejl";
  return null;
}

export const KONTAKTVAG_ETIKETT: Record<Kontaktvag, Localized> = {
  telefon: { sv: "Telefon", en: "Phone" },
  mejl: { sv: "Mejl", en: "Email" },
  bada: { sv: "Båda", en: "Both" }
};

export const KONTAKTNIVA: Record<string, Localized> = {
  named_role_match: { sv: "Namngiven beslutsfattare", en: "Named decision maker" },
  named_other: { sv: "Namngiven kontakt", en: "Named contact" },
  role_address: { sv: "Rolladress", en: "Role address" },
  contact_form: { sv: "Kontaktformulär", en: "Contact form" }
};

export function kontaktniva(rad: Listrad, locale: Locale): string | null {
  if (!rad.contact_level) return null;
  return KONTAKTNIVA[rad.contact_level]?.[locale] ?? rad.contact_level;
}

/** Avtalsslutet (import, migration 152) som fack. Facken överlappar inte. */
export type Avtalsfack = "utgangna" | "3" | "6" | "12" | "senare" | "utan";
export const AVTALSFACK: { v: Avtalsfack; namn: Localized }[] = [
  { v: "utgangna", namn: { sv: "Har gått ut", en: "Ended" } },
  { v: "3", namn: { sv: "Går ut inom 3 månader", en: "Ends within 3 months" } },
  { v: "6", namn: { sv: "Om 3 till 6 månader", en: "In 3 to 6 months" } },
  { v: "12", namn: { sv: "Om 6 till 12 månader", en: "In 6 to 12 months" } },
  { v: "senare", namn: { sv: "Senare än 12 månader", en: "Later than 12 months" } },
  { v: "utan", namn: { sv: "Utan datum", en: "No date" } }
];

export function avtalsfack(avtalsslut: string | null | undefined, idag: string): Avtalsfack {
  if (!avtalsslut) return "utan";
  if (avtalsslut < idag) return "utgangna";
  const om = (manader: number) => {
    const d = new Date(`${idag}T12:00:00`);
    d.setMonth(d.getMonth() + manader);
    return `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, "0")}-${String(d.getDate()).padStart(2, "0")}`;
  };
  if (avtalsslut <= om(3)) return "3";
  if (avtalsslut <= om(6)) return "6";
  if (avtalsslut <= om(12)) return "12";
  return "senare";
}

export const NIVAORDNING: Record<BedomdNiva, number> = { akut: 0, dalig: 1, mycket_bra: 2, bra: 3 };
export const NIVAETIKETT: Record<BedomdNiva, Localized> = {
  akut: { sv: "Akut", en: "Urgent" },
  dalig: { sv: "Dålig", en: "Poor" },
  bra: { sv: "Bra", en: "Good" },
  mycket_bra: { sv: "Inspiration", en: "Inspiration" }
};
/** De bedömda nivåerna i sorteringens ordning. */
export const BEDOMDA_NIVAER = Object.keys(NIVAORDNING) as BedomdNiva[];
const arBedomd = (n: Webbniva | null | undefined): n is BedomdNiva => n != null && Object.prototype.hasOwnProperty.call(NIVAORDNING, n);
/** Etiketten för en bedömd nivå; `okand`, `avvecklad` och okända värden har ingen. */
export const nivaEtikett = (n: Webbniva | null | undefined): Localized | null => (arBedomd(n) ? NIVAETIKETT[n] : null);
/** Plats i sorteringen: de bedömda i ordning, allt annat (`okand`, `avvecklad`, saknad nivå) sist. */
export const nivaPlats = (n: Webbniva | null | undefined): number => (arBedomd(n) ? NIVAORDNING[n] : 9);
export const LANNAMN: Record<string, Localized> = {
  "vastra-gotalands-lan": { sv: "Västra Götaland", en: "Västra Götaland" },
  "hallands-lan": { sv: "Halland", en: "Halland" },
  "gavleborgs-lan": { sv: "Gävleborg", en: "Gävleborg" },
  "jamtlands-lan": { sv: "Jämtland", en: "Jämtland" },
  "vasternorrlands-lan": { sv: "Västernorrland", en: "Västernorrland" },
  "vasterbottens-lan": { sv: "Västerbotten", en: "Västerbotten" },
  "norrbottens-lan": { sv: "Norrbotten", en: "Norrbotten" }
};

/**
 * Får listan visa webbplatsbedömningen? Bara när servern släppt fram nivån eller
 * revisionen på någon rad (`webbpool.far_se`). Gränssnittet räknar aldrig ut den.
 */
export const bedomningSynlig = (items: readonly Listrad[]) => items.some((r) => r.webbniva != null || r.webbrevision != null);

/** En webbpoolsrad: dess `signal_detalj` ÄR bedömningen ("Akut · modernitet 3/10 · …"). Samma test som admin_listor.py. */
export const arWebbpoolsrad = (rad: Listrad, lista: Pick<Lista, "kalla"> | null) => rad.source_name === "webbpool" || lista?.kalla === "webbpool";

export type Radfilter = {
  kontakt: "alla" | Kontaktvag;
  webb: "alla" | "med" | "utan";
  avtal: "alla" | Avtalsfack;
  niva: "alla" | BedomdNiva;
  lan: string;
};
export const INGET_FILTER: Radfilter = { kontakt: "alla", webb: "alla", avtal: "alla", niva: "alla", lan: "alla" };

export type Radsortering = "niva" | "avtal" | "kontakt" | "bolag";

/**
 * Filtrerade och sorterade rader. Nivå och län filtreras bara när bedömningen
 * får synas (`synlig`): annars finns inget val att göra, och inget filter gäller.
 */
export function synligaRader(items: readonly Listrad[], f: Radfilter, sortering: Radsortering, sok: string, synlig: boolean, idag: string): Listrad[] {
  const ordning: Record<string, number> = { bada: 0, telefon: 1, mejl: 2 };
  const q = sok.trim().toLocaleLowerCase("sv");
  const kvar = items.filter(
    (r) =>
      (f.kontakt === "alla" || kontaktvag(r) === f.kontakt) &&
      (f.webb === "alla" || Boolean(r.website) === (f.webb === "med")) &&
      (f.avtal === "alla" || avtalsfack(r.avtalsslut, idag) === f.avtal) &&
      (!synlig || f.niva === "alla" || r.webbniva === f.niva) &&
      (!synlig || f.lan === "alla" || r.lan === f.lan) &&
      (!q || [r.company_name, r.contact_name, r.contact_email, r.ort, r.orgnr].some((v) => v?.toLocaleLowerCase("sv").includes(q)))
  );
  return [...kvar].sort((a, b) => {
    if (sortering === "avtal") {
      const d = (a.avtalsslut ?? "9999").localeCompare(b.avtalsslut ?? "9999");
      if (d !== 0) return d;
    }
    if (sortering === "niva" && synlig) {
      const d = nivaPlats(a.webbniva) - nivaPlats(b.webbniva);
      if (d !== 0) return d;
      const m = (a.webbrevision?.modernitet ?? 11) - (b.webbrevision?.modernitet ?? 11);
      if (m !== 0) return m;
    }
    if (sortering === "kontakt") {
      const d = (ordning[kontaktvag(a) ?? "z"] ?? 3) - (ordning[kontaktvag(b) ?? "z"] ?? 3);
      if (d !== 0) return d;
    }
    return a.company_name.localeCompare(b.company_name, "sv");
  });
}

// ---------------------------------------------------------------------------
// Signalen (LR-128)
// ---------------------------------------------------------------------------

/** Ringlistans kända extrafält (api/leads.py:_ringlistrad). Övriga nycklar är kundens egna kolumner. */
export const KANDA_EXTRA: Record<string, Localized> = {
  anstallda: { sv: "Anställda", en: "Employees" },
  omsattning: { sv: "Omsättning", en: "Revenue" }
};

function extraText(nyckel: string, varde: string | number | null, text: (s: Localized) => string, locale: Locale): string | null {
  if (nyckel === "anstallda") {
    if (varde === null || varde === "") return text({ sv: "anställda okänt", en: "employees unknown" });
    return Number(varde) === 1 ? text({ sv: "1 anställd", en: "1 employee" }) : text({ sv: `${varde} anställda`, en: `${varde} employees` });
  }
  if (nyckel === "omsattning") {
    if (varde === null || varde === "") return null;
    const tal = Number(varde);
    if (!Number.isFinite(tal)) return `${text(KANDA_EXTRA.omsattning)}: ${varde}`;
    return text({ sv: `omsättning ${tal.toLocaleString("sv-SE")} kr`, en: `revenue SEK ${tal.toLocaleString(locale === "en" ? "en-GB" : "sv-SE")}` });
  }
  return varde === null || varde === "" ? null : `${nyckel}: ${varde}`;
}

/**
 * Radens signal som den visas. En webbpoolsrad visar nivå, modernitet och första
 * brist bara när bedömningen får synas; annars varken nivån eller den råa
 * `signal_detalj` (som är samma bedömning i klartext).
 */
export function signaltext(rad: Listrad, lista: Lista | null, text: (s: Localized) => string, locale: Locale): string | null {
  if (rad.webbniva) {
    // `okand` och `avvecklad` har ingen etikett: då står bara det backenden bär (modernitet, skäl).
    const etikett = nivaEtikett(rad.webbniva);
    const m = rad.webbrevision?.modernitet;
    const detalj = rad.webbrevision?.platshallare ?? rad.webbrevision?.brister?.[0];
    return [etikett ? text(etikett) : null, typeof m === "number" ? text({ sv: `modernitet ${m}/10`, en: `modernity ${m}/10` }) : null, detalj].filter(Boolean).join(" · ") || null;
  }
  const detalj = arWebbpoolsrad(rad, lista) ? null : rad.signal_detalj;
  const signal = rad.signal === "ring" ? [text({ sv: "Ring", en: "Call" }), detalj].filter(Boolean).join(", ") : [rad.signal, detalj].filter(Boolean).join(", ");
  const avtal = rad.avtalsslut ? text({ sv: `Avtalet går ut ${rad.avtalsslut}`, en: `Contract ends ${rad.avtalsslut}` }) : null;
  const extra = Object.entries(rad.extra ?? {})
    .sort(([a], [b]) => Number(b in KANDA_EXTRA) - Number(a in KANDA_EXTRA))
    .slice(0, 3)
    .map(([k, v]) => extraText(k, v, text, locale));
  return [avtal, signal || null, ...extra].filter(Boolean).join(" · ") || null;
}

// ---------------------------------------------------------------------------
// CSV (LR-129)
// ---------------------------------------------------------------------------

const CSV_RUBRIKER: Localized[] = [
  { sv: "Bolag", en: "Company" },
  { sv: "Org.nr", en: "Org. no." },
  { sv: "Ort", en: "City" },
  { sv: "Kontakt", en: "Contact" },
  { sv: "Telefon", en: "Phone" },
  { sv: "Kontaktnivå", en: "Contact level" },
  { sv: "Signal", en: "Signal" },
  { sv: "Källa", en: "Source" },
  { sv: "Källänk", en: "Source link" },
  { sv: "Webbplats", en: "Website" },
  { sv: "E-post", en: "Email" }
];
const AVTALSSLUT: Localized = { sv: "Avtalsslut", en: "Contract end" };

/** RFC 4180-citering. Semikolon och BOM: svensk Excel öppnar annars filen i en kolumn. */
const csvFalt = (v: string | null | undefined) => {
  const s = v ?? "";
  return /[";\n\r]/.test(s) ? `"${s.replace(/"/g, '""')}"` : s;
};

/**
 * Listan som CSV: alla rader, inte bara de filtrerade. Webbnivå, revision och
 * län följer aldrig med, och en webbpoolsrads `signal_detalj` lämnas tom: filen
 * bär samma fält som en kopia till en annan kund (`LISTRADSFALT`), plus
 * importens egna kolumner som är kundens egna. Att en rad kommer ur webbpoolen
 * (`source_name`) står bara med när bedömningen får synas (`synlig`).
 */
export function byggListCsv(lista: Lista, items: readonly Listrad[], locale: Locale, synlig = false): string {
  const medAvtal = items.some((r) => r.avtalsslut);
  const extrarubriker = [...new Set(items.flatMap((r) => Object.keys(r.extra ?? {})))];
  const rader = [
    [...CSV_RUBRIKER.map((r) => r[locale]), ...(medAvtal ? [AVTALSSLUT[locale]] : []), ...extrarubriker.map((r) => KANDA_EXTRA[r]?.[locale] ?? r)],
    ...items.map((r) => [
      r.company_name,
      r.orgnr ?? "",
      r.ort ?? "",
      [r.contact_name, r.contact_role].filter(Boolean).join(", ") || r.contact_email || "",
      r.contact_phone ?? "",
      kontaktniva(r, locale) ?? "",
      [r.signal, arWebbpoolsrad(r, lista) ? null : r.signal_detalj].filter(Boolean).join(" - "),
      arWebbpoolsrad(r, lista) && !synlig ? "" : (r.source_name ?? ""),
      r.source_url ?? "",
      r.website ?? "",
      r.contact_email ?? "",
      ...(medAvtal ? [r.avtalsslut ?? ""] : []),
      ...extrarubriker.map((k) => String(r.extra?.[k] ?? ""))
    ])
  ];
  return "﻿" + rader.map((rad) => rad.map(csvFalt).join(";")).join("\r\n");
}

/** Laddar ner en textfil, namngiven efter titeln så att den går att hitta i en mapp. */
export function laddaNer(titel: string, reserv: string, innehall: string) {
  const blob = new Blob([innehall], { type: "text/csv;charset=utf-8" });
  const url = URL.createObjectURL(blob);
  const a = document.createElement("a");
  a.href = url;
  a.download = `${titel.replace(/[^\p{L}\p{N} _-]/gu, "").trim() || reserv}.csv`;
  document.body.appendChild(a);
  a.click();
  a.remove();
  URL.revokeObjectURL(url);
}
