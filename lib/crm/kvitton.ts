/**
 * Kvitton i CRM:et (steg 5.13, `/dashboard/kvitton`, KV-01 till KV-208): logiken utan
 * gränssnitt, prövad i kvitton.test.ts. Ren fil utan beroenden, så att nodens
 * testkörare läser den som den är.
 *
 * Beteendet är dagens kvittoyta (components/kvitton/KvittoYta.tsx, KvittoOversikt.tsx,
 * KvittoChatt.tsx) och svaren backendens (snajp-support/app/api/kvitton.py). Inget här
 * avgör något backenden avgör: summorna för översikten räknas ur listan med samma regel
 * som `sammanstall` (bara status `klar` bidrar med belopp), i ören och aldrig i flyttal,
 * så att talen blir desamma som backendens Decimal-summor.
 *
 * Produkten är vilande (lib/routes.ts: VILANDE_PRODUKTER) och syns bara för plattformsadmin.
 */

/** Text på båda språken (samma form som `Localized` i lib/i18n.tsx). */
export type Text = { sv: string; en: string };
export type Sprak = "sv" | "en";
export type Riktning = "kostnad" | "intakt";

/** Ett underlag som `GET /api/kvitton` svarar det (kvitton.py: `_kvitto_ut`). Belopp är strängar hela vägen. */
export type Kvitto = {
  id: string;
  datum: string | null;
  motpart: string | null;
  filnamn: string | null;
  brutto: string | null;
  momssats: string | null;
  kategori: string | null;
  kategorietikett: string;
  /** `intakt` är företagets egen faktura till en kund (sedan 2026-10-07). Saknas: kostnad. */
  riktning?: Riktning;
  status: string;
  betalstatus: string | null;
  kalla: string;
  mejl_amne: string | null;
  mejl_avsandare: string | null;
  valuta: string;
  belopp_original: string | null;
  anmarkning: string;
  /** Kvittohanterarens granskning (migration 096). Saknas på rader inlästa före 2026-10-06. */
  granskningsstatus?: string | null;
  klass?: string | null;
  dokumenttyp?: string | null;
  flaggor?: string[];
  intern_notering?: string;
  mojlig_dubblett_av?: string | null;
  dokumentnummer?: string | null;
  forfallodatum?: string | null;
};

export type Mejlkonto = { kopplad: boolean; leverantor?: string; adress?: string };

export type Intakter = { antal: number; antal_klara: number; antal_granska: number; totalt: string; moms: string; antal_obetalda: number; obetalt: string };

/** `GET /api/kvitton/sammanfattning` (sammanfattning.py: `sammanstall` och `summeringstext`). */
export type Sammanfattning = {
  antal: number;
  antal_klara: number;
  antal_granska: number;
  totalt: string;
  moms: string;
  per_kategori: { kategori: string; etikett: string; antal: number; summa: string }[];
  intakter?: Intakter;
  text?: string;
};

/** En händelse per genomläst mejl i skanningens svar (skanning.py). `fel`: prövas igen nästa skanning. */
export type Handelse = {
  mejl_id: string;
  avsandare: string;
  amne: string;
  datum: string;
  utfall: "kvitto" | "kvitto_granska" | "ej_kvitto" | "redan_last" | "fel";
  belopp?: string | null;
  belopp_original?: string | null;
  kategori?: string | null;
  motpart?: string | null;
  granskningsstatus?: string | null;
};

/** `GET /api/kvitton/skanning/{id}` (jobs/bakgrund.py: `lasa`). */
export type Skanningsjobb = {
  status: string;
  forlopp?: { lasta: number; totalt: number } | null;
  result?: { handelser?: Handelse[]; kvitton?: Kvitto[]; sammanfattning?: Sammanfattning; text?: string } | null;
  error?: string | null;
};

// ---------------------------------------------------------------------------
// Status, granskning och flaggor
// ---------------------------------------------------------------------------

export const PRIORITERAD = "PRIORITERAD_GRANSKNING";
export const MANUELL_HAMTNING = "KRÄVER_MANUELL_HÄMTNING";
/** Status för ett underlag i granskningskön (kvitton.py). Bara där går riktningen att byta (KV-36, KV-79). */
export const I_GRANSKNING = "granska_manuellt";

export const arIntakt = (k: Pick<Kvitto, "riktning">) => k.riktning === "intakt";
/** Väntar på en människa: allt som inte är klart (samma regel som översikten och Att göra). */
export const vantar = (k: Pick<Kvitto, "status">) => k.status !== "klar";

export type Statusnyckel = "klar" | "granska" | "hamta" | "prioriterad";

/** Det skarpaste skälet, ett märke per rad (KV-33): Prioriterad, Hämta själv, Granska eller Klar. */
export function statusAv(k: Pick<Kvitto, "status" | "granskningsstatus">): Statusnyckel {
  if (k.status === "klar") return "klar";
  if (k.granskningsstatus === PRIORITERAD) return "prioriterad";
  if (k.granskningsstatus === MANUELL_HAMTNING) return "hamta";
  return "granska";
}

export const STATUS: Record<Statusnyckel, { namn: Text; badge: "green" | "yellow" | "blue" | "red"; prick: "mossa" | "ockra" | "bla" | "fara" }> = {
  klar: { namn: { sv: "Klar", en: "Done" }, badge: "green", prick: "mossa" },
  granska: { namn: { sv: "Granska", en: "Review" }, badge: "yellow", prick: "ockra" },
  hamta: { namn: { sv: "Hämta själv", en: "Fetch it" }, badge: "blue", prick: "bla" },
  prioriterad: { namn: { sv: "Prioriterad", en: "Priority" }, badge: "red", prick: "fara" }
};

const ORDNING: Record<string, number> = {
  PRIORITERAD_GRANSKNING: 0,
  "KRÄVER_MANUELL_HÄMTNING": 1,
  "BEHÖVER_GRANSKNING": 2,
  "KLAR_FÖR_GRANSKNING": 3
};

/** Prioriterade först, sedan de som kräver hämtning, sedan resten (KV-31, KV-54). */
export const granskningsordning = (k: Pick<Kvitto, "granskningsstatus">) => ORDNING[k.granskningsstatus ?? ""] ?? 2;

/** De som väntar, mest angelägna först och sedan nyast datum (KV-54). */
export function sorteraGranska<T extends Pick<Kvitto, "granskningsstatus" | "datum">>(rader: readonly T[]): T[] {
  return [...rader].sort((a, b) => granskningsordning(a) - granskningsordning(b) || (b.datum ?? "").localeCompare(a.datum ?? ""));
}

/** Flaggorna ur grundpromptens avsnitt 9.1 (KV-34). Okända flaggor visas inte. */
export const FLAGGOR: Record<string, Text> = {
  "oläsligt": { sv: "Svårläst", en: "Hard to read" },
  "belopp_stämmer_inte": { sv: "Beloppen går inte ihop", en: "Amounts don't add up" },
  saknar_moms: { sv: "Moms saknas", en: "VAT missing" },
  "saknar_obligatoriska_fält": { sv: "Uppgifter saknas", en: "Details missing" },
  "utländsk_valuta": { sv: "Utländsk valuta", en: "Foreign currency" },
  "utländsk_leverantör": { sv: "Utländsk leverantör", en: "Foreign supplier" },
  "omvänd_skattskyldighet": { sv: "Omvänd skattskyldighet", en: "Reverse charge" },
  tvetydigt_datum: { sv: "Tvetydigt datum", en: "Ambiguous date" },
  "osäker_klassning": { sv: "Osäker klassning", en: "Uncertain classification" },
  "osäker_dokumenttyp": { sv: "Osäker dokumenttyp", en: "Uncertain document type" },
  fel_mottagare: { sv: "Annan mottagare", en: "Different recipient" },
  "möjligt_privat_köp": { sv: "Möjligt privat köp", en: "Possible private purchase" },
  "möjlig_dubblett": { sv: "Möjlig dubblett", en: "Possible duplicate" },
  "misstänkt_bedrägeri": { sv: "Kontrollera betalningsuppgifterna", en: "Check the payment details" },
  "instruktion_i_innehåll": { sv: "Innehåller instruktioner", en: "Contains instructions" },
  "många_rader": { sv: "Många rader", en: "Many lines" },
  "förfaller_snart": { sv: "Förfaller snart", en: "Due soon" },
  "förfallen": { sv: "Förfallen", en: "Overdue" }
};

export const kandaFlaggor = (flaggor?: readonly string[] | null) => (flaggor ?? []).filter((f) => FLAGGOR[f]);

// ---------------------------------------------------------------------------
// Kategorier
// ---------------------------------------------------------------------------

/** Kontoplanens nycklar på båda språken (KV-53). Okänd nyckel: backendens etikett. */
export const KATEGORI: Record<string, Text> = {
  drivmedel: { sv: "Drivmedel", en: "Fuel" },
  biljett: { sv: "Resor & transport", en: "Travel & transport" },
  kost_och_logi: { sv: "Logi", en: "Accommodation" },
  representation: { sv: "Representation", en: "Entertainment" },
  kontorsmateriel: { sv: "Kontorsmateriel", en: "Office supplies" },
  programvara: { sv: "Prenumerationer & programvara", en: "Subscriptions & software" },
  it_tjanst: { sv: "IT-tjänster", en: "IT services" },
  forbrukningsinventarier: { sv: "Verktyg & förbrukning", en: "Tools & consumables" },
  varuinkop: { sv: "Varuinköp", en: "Goods purchased" },
  mobiltelefon: { sv: "Telefoni", en: "Phone" },
  datakommunikation: { sv: "Datakommunikation", en: "Data communication" },
  forsakring: { sv: "Försäkringar", en: "Insurance" },
  bankkostnad: { sv: "Bankkostnader", en: "Bank charges" },
  annonsering: { sv: "Annonsering", en: "Advertising" },
  lokalhyra: { sv: "Lokalhyra", en: "Premises rent" },
  ovrig_extern_kostnad: { sv: "Övrigt", en: "Other" }
};
export const KUNDFAKTURA: Text = { sv: "Kundfaktura", en: "Customer invoice" };
export const OKATEGORISERAT: Text = { sv: "Okategoriserat", en: "Uncategorised" };

export function kategoriAv(k: Pick<Kvitto, "kategori" | "kategorietikett" | "riktning">): Text {
  if (arIntakt(k)) return KUNDFAKTURA;
  if (!k.kategori) return OKATEGORISERAT;
  return KATEGORI[k.kategori] ?? { sv: k.kategorietikett || k.kategori, en: k.kategorietikett || k.kategori };
}

/** De kategorier godkännandet tar (`KOSTNADSKATEGORIER` i kvitton.py, samma åtta som dagens fråga i KV-35). */
export const GODKANN_KATEGORIER = [
  "drivmedel",
  "biljett",
  "kost_och_logi",
  "representation",
  "kontorsmateriel",
  "programvara",
  "forbrukningsinventarier",
  "ovrig_extern_kostnad"
] as const;

/** Underlagets namn i listor: motpart, ämne, filnamn, annars Kundfaktura eller Kvitto. */
export function namnAv(k: Pick<Kvitto, "motpart" | "mejl_amne" | "filnamn" | "riktning">): Text {
  const namn = k.motpart || k.mejl_amne || k.filnamn;
  if (namn) return { sv: namn, en: namn };
  return arIntakt(k) ? KUNDFAKTURA : { sv: "Kvitto", en: "Receipt" };
}

export const kallaText = (kalla: string): Text => (kalla === "mejl" ? { sv: "Mejl", en: "Email" } : { sv: "Uppladdad", en: "Uploaded" });

// ---------------------------------------------------------------------------
// Belopp
// ---------------------------------------------------------------------------

/** "1234.5" blir "1 234,50 kr" (engelska "1,234.50 kr"). Strängen formateras som den är, aldrig som flyttal. */
export function kronor(varde: string | null | undefined, sprak: Sprak = "sv"): string {
  if (varde == null || varde === "") return "-";
  const negativt = varde.startsWith("-");
  const [heltal, decimaler = "00"] = varde.replace("-", "").split(".");
  const grupperat = heltal.replace(/\B(?=(\d{3})+(?!\d))/g, sprak === "en" ? "," : " ");
  return `${negativt ? "−" : ""}${grupperat}${sprak === "en" ? "." : ","}${decimaler.padEnd(2, "0").slice(0, 2)} kr`;
}

/** Beloppet som det står i listorna: en intäkt med plustecken, utan kronor originalbeloppet (KV-32). */
export function radbelopp(k: Pick<Kvitto, "brutto" | "belopp_original" | "riktning">, sprak: Sprak = "sv"): string {
  if (k.brutto === null) return k.belopp_original ?? "-";
  return `${arIntakt(k) ? "+" : ""}${kronor(k.brutto, sprak)}`;
}

/** "0.250" blir "0.25"; okända satser blir null. */
export function normaliseradSats(sats: string | null | undefined): string | null {
  if (sats == null) return null;
  const s = sats.includes(".") ? sats.replace(/0+$/, "").replace(/\.$/, "") : sats;
  return s === "0.25" || s === "0.12" || s === "0.06" || s === "0" ? s : null;
}

/** Momssatsen som "25 %", annars "-" (KV-32). */
export function satsEtikett(sats: string | null | undefined): string {
  const s = normaliseradSats(sats);
  return s == null ? "-" : `${Math.round(Number(s) * 100)} %`;
}

/** "623.50" blir 62350. Siffra för siffra, aldrig som flyttal. */
export function ore(varde: string | null | undefined): number | null {
  if (varde == null || varde === "") return null;
  const negativt = varde.startsWith("-");
  const [heltal, decimaler = ""] = varde.replace("-", "").split(".");
  if (!/^\d+$/.test(heltal) || !/^\d*$/.test(decimaler)) return null;
  const n = Number(heltal) * 100 + Number((decimaler + "00").slice(0, 2));
  return negativt ? -n : n;
}

export const bruttoOre = (k: Pick<Kvitto, "brutto">) => ore(k.brutto) ?? 0;

/** Momsen ur bruttot, öresavrundad: brutto × sats ÷ (1 + sats). */
export function momsOre(k: Pick<Kvitto, "brutto" | "momssats">): number {
  const b = ore(k.brutto);
  const s = normaliseradSats(k.momssats);
  if (b === null || s === null || s === "0") return 0;
  const procent = Math.round(Number(s) * 100);
  return Math.round((b * procent) / (100 + procent));
}

export function oreTillStrang(n: number): string {
  const a = Math.abs(n);
  return `${n < 0 ? "-" : ""}${Math.floor(a / 100)}.${String(a % 100).padStart(2, "0")}`;
}

/** Ören som hela kronor: "12 346 kr". */
export function helaKronor(n: number, sprak: Sprak = "sv"): string {
  const avrundat = Math.round(n / 100);
  return `${avrundat < 0 ? "−" : ""}${Math.abs(avrundat).toLocaleString(sprak === "en" ? "en-GB" : "sv-SE")} kr`;
}

// ---------------------------------------------------------------------------
// Datum och perioder
// ---------------------------------------------------------------------------

const DAG = /^\d{4}-\d{2}-\d{2}$/;
export const arDag = (v: string | null | undefined): v is string => typeof v === "string" && DAG.test(v);

const utc = (dag: string) => {
  const [a, m, d] = dag.slice(0, 10).split("-").map(Number);
  return new Date(Date.UTC(a, m - 1, d));
};
const isoDag = (d: Date) => d.toISOString().slice(0, 10);
const lokalDag = (d: Date) => `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, "0")}-${String(d.getDate()).padStart(2, "0")}`;

export const idagLokalt = (nu = new Date()) => lokalDag(nu);

/** Innevarande kalendermånad, lokal tid (KV-20). */
export function innevarandeManad(nu = new Date()): { fran: string; till: string } {
  return { fran: lokalDag(new Date(nu.getFullYear(), nu.getMonth(), 1)), till: lokalDag(new Date(nu.getFullYear(), nu.getMonth() + 1, 0)) };
}

/** Perioden ur adressen (`?fran=&till=`), annars innevarande månad. */
export function periodUrAdress(fran: string | null | undefined, till: string | null | undefined, nu = new Date()): { fran: string; till: string } {
  const standard = innevarandeManad(nu);
  return { fran: arDag(fran) ? fran : standard.fran, till: arDag(till) ? till : standard.till };
}

/**
 * Periodväljarens förval (KV-20), i vyraden som de andra listornas val. En period som inte
 * är ett förval är `egen` och väljs med två datumfält under vyraden.
 */
export type Periodval = "manad" | "forra" | "kvartal" | "ar" | "tolv";
export const PERIODVAL: { v: Periodval; namn: Text }[] = [
  { v: "manad", namn: { sv: "Den här månaden", en: "This month" } },
  { v: "forra", namn: { sv: "Förra månaden", en: "Last month" } },
  { v: "kvartal", namn: { sv: "Senaste tre månaderna", en: "Last three months" } },
  { v: "ar", namn: { sv: "I år", en: "This year" } },
  { v: "tolv", namn: { sv: "Senaste tolv månaderna", en: "Last twelve months" } }
];

export function periodFor(val: Periodval, nu = new Date()): { fran: string; till: string } {
  const a = nu.getFullYear();
  const m = nu.getMonth();
  if (val === "forra") return { fran: lokalDag(new Date(a, m - 1, 1)), till: lokalDag(new Date(a, m, 0)) };
  if (val === "kvartal") return { fran: lokalDag(new Date(a, m - 2, 1)), till: lokalDag(new Date(a, m + 1, 0)) };
  if (val === "ar") return { fran: `${a}-01-01`, till: `${a}-12-31` };
  if (val === "tolv") return { fran: lokalDag(new Date(a - 1, m, nu.getDate())), till: lokalDag(nu) };
  return innevarandeManad(nu);
}

/** Vilket förval perioden är, eller `egen`. */
export function periodvalFor(p: { fran: string; till: string }, nu = new Date()): Periodval | "egen" {
  return PERIODVAL.find((x) => {
    const f = periodFor(x.v, nu);
    return f.fran === p.fran && f.till === p.till;
  })?.v ?? "egen";
}

export function mandagFor(dag: string): string {
  const d = utc(dag);
  d.setUTCDate(d.getUTCDate() - ((d.getUTCDay() + 6) % 7));
  return isoDag(d);
}

export function isoVecka(dag: string): number {
  const d = utc(dag);
  d.setUTCDate(d.getUTCDate() + 3 - ((d.getUTCDay() + 6) % 7));
  const forsta = new Date(Date.UTC(d.getUTCFullYear(), 0, 4));
  return 1 + Math.round(((d.getTime() - forsta.getTime()) / 86_400_000 - 3 + ((forsta.getUTCDay() + 6) % 7)) / 7);
}

/** Översiktens tolv veckor och fyra veckors period (KV-51 till KV-58). */
export const VECKOR = 12;
export const PERIOD = 4;

/** Måndagarna för de tolv veckorna som slutar med veckan för `idag`, äldst först. */
export function mandagar(idag: string): string[] {
  const sista = utc(mandagFor(idag));
  return Array.from({ length: VECKOR }, (_, i) => {
    const d = new Date(sista);
    d.setUTCDate(d.getUTCDate() - 7 * (VECKOR - 1 - i));
    return isoDag(d);
  });
}

/** Kort datum i läsarens språk ("3 dec."). */
export function datumKort(dag: string | null | undefined, sprak: Sprak): string {
  if (!arDag(dag)) return "-";
  return new Intl.DateTimeFormat(sprak === "en" ? "en-GB" : "sv-SE", { day: "numeric", month: "short", timeZone: "UTC" }).format(utc(dag));
}

// ---------------------------------------------------------------------------
// Översiktens tal (allt ur ETT svar: listan för tolv veckor)
// ---------------------------------------------------------------------------

/** Summor i ören för en uppsättning underlag; bara klara räknas (`sammanstall`). */
export type Summor = { in: number; ut: number; utgaende: number; ingaende: number };

export function summor(rader: readonly Kvitto[]): Summor {
  const s: Summor = { in: 0, ut: 0, utgaende: 0, ingaende: 0 };
  for (const k of rader) {
    if (k.status !== "klar") continue;
    if (arIntakt(k)) {
      s.in += bruttoOre(k);
      s.utgaende += momsOre(k);
    } else {
      s.ut += bruttoOre(k);
      s.ingaende += momsOre(k);
    }
  }
  return s;
}

/** In minus ut, båda exklusive moms, i ören. */
export const over = (s: Summor) => s.in - s.utgaende - (s.ut - s.ingaende);

export type Vecka = { week: string; intakter: number; utlagg: number; momsnetto: number; underlag: number };

export type Statistik = {
  veckor: Vecka[];
  klara: Kvitto[];
  granska: Kvitto[];
  /** De fyra senaste veckornas underlag. */
  period: Kvitto[];
  nu: Summor;
  forra: Summor;
  antalNu: { kvitton: number; fakturor: number };
};

export function berakna(kvitton: readonly Kvitto[], idag: string): Statistik {
  const man = mandagar(idag);
  const index = new Map(man.map((m, i) => [m, i]));
  const per = man.map(() => [] as Kvitto[]);
  for (const k of kvitton) {
    const i = arDag(k.datum) ? index.get(mandagFor(k.datum)) : undefined;
    if (i !== undefined) per[i].push(k);
  }
  const veckor = man.map((m, i) => {
    const s = summor(per[i]);
    return { week: `v${isoVecka(m)}`, intakter: Math.round(s.in / 100), utlagg: Math.round(s.ut / 100), momsnetto: Math.round((s.utgaende - s.ingaende) / 100), underlag: per[i].length };
  });
  const start = VECKOR - PERIOD;
  const period = per.slice(start).flat();
  const forra = per.slice(start - PERIOD, start).flat();
  return {
    veckor,
    klara: kvitton.filter((k) => k.status === "klar"),
    granska: kvitton.filter(vantar),
    period,
    nu: summor(period),
    forra: summor(forra),
    antalNu: {
      kvitton: period.filter((k) => k.status === "klar" && !arIntakt(k)).length,
      fakturor: period.filter((k) => k.status === "klar" && arIntakt(k)).length
    }
  };
}

/** Förändringen mot förra perioden i hela procent, eller null när förra perioden var tom. */
export function forandring(nu: number, forr: number): number | null {
  if (!forr) return null;
  return Math.round(((nu - forr) / Math.abs(forr)) * 100);
}

/** Moms per sats för periodens klara underlag: utgående (fakturorna) och ingående (kvittona), i ören (KV-55). */
export function momsPerSats(period: readonly Kvitto[]) {
  const klara = period.filter((k) => k.status === "klar");
  const rader = (["0.25", "0.12", "0.06", "0"] as const).map((sats) => {
    const deras = klara.filter((k) => normaliseradSats(k.momssats) === sats);
    return {
      sats,
      etikett: `${Math.round(Number(sats) * 100)} %`,
      ut: deras.filter(arIntakt).reduce((a, k) => a + momsOre(k), 0),
      in: deras.filter((k) => !arIntakt(k)).reduce((a, k) => a + momsOre(k), 0)
    };
  });
  const utgaende = rader.reduce((a, r) => a + r.ut, 0);
  const ingaende = rader.reduce((a, r) => a + r.in, 0);
  return { rader, utgaende, ingaende, netto: utgaende - ingaende };
}

/** Periodens klara utlägg per kategori, störst först, i ören (KV-53). */
export function perKategori(period: readonly Kvitto[]): { nyckel: string; etikett: Text; ore: number }[] {
  const per = new Map<string, { nyckel: string; etikett: Text; ore: number }>();
  for (const k of period) {
    if (k.status !== "klar" || arIntakt(k)) continue;
    const nyckel = k.kategori ?? "";
    const post = per.get(nyckel) ?? { nyckel: nyckel || "okategoriserat", etikett: kategoriAv(k), ore: 0 };
    post.ore += bruttoOre(k);
    per.set(nyckel, post);
  }
  return [...per.values()].sort((a, b) => b.ore - a.ore);
}

/** Motparterna summerade, största först, med andelen av totalen (KV-57). */
export function topplista(rader: readonly Kvitto[], tak: number): { namn: string; antal: number; ore: number; andel: number }[] {
  const per = new Map<string, { namn: string; antal: number; ore: number }>();
  for (const k of rader) {
    const namn = k.motpart || k.filnamn || "-";
    const post = per.get(namn) ?? { namn, antal: 0, ore: 0 };
    post.antal += 1;
    post.ore += bruttoOre(k);
    per.set(namn, post);
  }
  const total = rader.reduce((s, k) => s + bruttoOre(k), 0) || 1;
  return [...per.values()]
    .sort((a, b) => b.ore - a.ore)
    .slice(0, tak)
    .map((p) => ({ ...p, andel: p.ore / total }));
}

/** Klara, obetalda och med förfallodag, äldst förfallodag först (KV-57). */
export function obetalda(kvitton: readonly Kvitto[]): Kvitto[] {
  return kvitton
    .filter((k) => k.status === "klar" && k.betalstatus === "obetald" && k.forfallodatum)
    .sort((a, b) => (a.forfallodatum ?? "").localeCompare(b.forfallodatum ?? ""));
}

/** De femton senaste underlagen, nyast först (KV-56). Odaterade sist. */
export const senaste = (kvitton: readonly Kvitto[], antal = 15) => [...kvitton].sort((a, b) => (b.datum ?? "").localeCompare(a.datum ?? "")).slice(0, antal);

/** Andelen lästa utan anmärkning: klara utan flaggor av de som har granskningsstatus (KV-52, KV-58). */
export function utanAnmarkning(kvitton: readonly Kvitto[]): { rena: number; av: number; andel: number | null } {
  const med = kvitton.filter((k) => k.granskningsstatus);
  const rena = med.filter((k) => k.status === "klar" && (k.flaggor ?? []).length === 0).length;
  return { rena, av: med.length, andel: med.length ? rena / med.length : null };
}

/** Avläsningsrutan för plattformsadmin (KV-58, AD-138): källorna, det som saknas och de vanligaste flaggorna. */
export function avlasning(kvitton: readonly Kvitto[]) {
  const flaggor = new Map<string, number>();
  for (const k of kvitton) for (const f of k.flaggor ?? []) flaggor.set(f, (flaggor.get(f) ?? 0) + 1);
  const mejl = kvitton.filter((k) => k.kalla === "mejl").length;
  return {
    ...utanAnmarkning(kvitton),
    mejl,
    uppladdat: kvitton.length - mejl,
    utanKategori: kvitton.filter((k) => !arIntakt(k) && !k.kategori).length,
    utanMoms: kvitton.filter((k) => k.momssats === null).length,
    utanDatum: kvitton.filter((k) => !k.datum).length,
    flaggor: [...flaggor.entries()]
      .sort((a, b) => b[1] - a[1])
      .slice(0, 5)
      .map(([flagga, antal]) => ({ flagga, antal, andel: antal / Math.max(1, kvitton.length) }))
  };
}

/** "I korthet" (KV-57): meningar byggda ur talen, i kod och aldrig av en modell. */
export function korthet(s: Statistik): Text | null {
  const periodKlara = s.period.filter((k) => k.status === "klar");
  const fakturor = periodKlara.filter(arIntakt).length;
  const kvitton = periodKlara.filter((k) => !arIntakt(k)).length;
  const topp = perKategori(s.period)[0];
  const delar: Text[] = [];
  if (fakturor) {
    delar.push({
      sv: `${fakturor} ${fakturor === 1 ? "kundfaktura" : "kundfakturor"} på ${helaKronor(s.nu.in, "sv")} de senaste fyra veckorna, med ${helaKronor(s.nu.utgaende, "sv")} i utgående moms.`,
      en: `${fakturor} ${fakturor === 1 ? "customer invoice" : "customer invoices"} for ${helaKronor(s.nu.in, "en")} over the last four weeks, with ${helaKronor(s.nu.utgaende, "en")} in output VAT.`
    });
  }
  if (kvitton) {
    delar.push({
      sv: `${kvitton} ${kvitton === 1 ? "avläst kvitto" : "avlästa kvitton"} på ${helaKronor(s.nu.ut, "sv")}, varav ${helaKronor(s.nu.ingaende, "sv")} ingående moms.`,
      en: `${kvitton} ${kvitton === 1 ? "receipt" : "receipts"} read for ${helaKronor(s.nu.ut, "en")}, including ${helaKronor(s.nu.ingaende, "en")} input VAT.`
    });
  }
  if (topp) {
    delar.push({
      sv: `Mest gick till ${topp.etikett.sv.toLowerCase()} (${helaKronor(topp.ore, "sv")}).`,
      en: `Most went to ${topp.etikett.en.toLowerCase()} (${helaKronor(topp.ore, "en")}).`
    });
  }
  if (s.granska.length) {
    delar.push(
      s.granska.length === 1
        ? { sv: "1 underlag väntar på granskning och räknas inte in förrän du godkänt det.", en: "1 document is waiting for review and is not counted until you approve it." }
        : {
            sv: `${s.granska.length} underlag väntar på granskning och räknas inte in förrän du godkänt dem.`,
            en: `${s.granska.length} documents are waiting for review and are not counted until you approve them.`
          }
    );
  }
  return delar.length ? { sv: delar.map((d) => d.sv).join(" "), en: delar.map((d) => d.en).join(" ") } : null;
}

// ---------------------------------------------------------------------------
// Godkännandet (KV-35, KV-78)
// ---------------------------------------------------------------------------

export type Godkannfalt = "brutto" | "momssats" | "datum" | "motpart" | "kategori" | "betalstatus";

/** Fälten människan måste fylla i: bara det som saknas, i dagens ordning. Kategori frågas inte för en intäkt. */
export function saknadeFalt(k: Kvitto): Godkannfalt[] {
  const falt: Godkannfalt[] = [];
  if (k.brutto === null) falt.push("brutto");
  if (k.momssats === null) falt.push("momssats");
  if (k.datum === null) falt.push("datum");
  if (k.motpart === null) falt.push("motpart");
  if (k.kategori === null && !arIntakt(k)) falt.push("kategori");
  // Betalstatus gissas aldrig: den avgör om kvittot bokas mot banken eller som en obetald skuld.
  if (k.betalstatus === null) falt.push("betalstatus");
  return falt;
}

export type Godkannvarden = Partial<Record<Godkannfalt, string>>;

const SATS: Record<string, string> = { "25": "0.25", "12": "0.12", "6": "0.06", "0": "0" };

/**
 * Kroppen till `POST /kvitton/{id}/godkann` ur dialogens fält, eller felen per fält.
 * Samma prövning som backenden gör, så att felet står vid fältet innan anropet.
 */
export function godkannKropp(falt: readonly Godkannfalt[], v: Godkannvarden): { kropp: Record<string, string> } | { fel: Partial<Record<Godkannfalt, Text>> } {
  const kropp: Record<string, string> = {};
  const fel: Partial<Record<Godkannfalt, Text>> = {};
  for (const f of falt) {
    const varde = (v[f] ?? "").trim();
    if (f === "brutto") {
      const tal = varde.replace(/\s/g, "").replace(",", ".");
      if (!/^\d+(\.\d{1,2})?$/.test(tal) || Number(tal) <= 0) fel.brutto = varde ? { sv: "Beloppet går inte att tolka. Skriv till exempel 495,00.", en: "The amount cannot be read. Write for example 495.00." } : { sv: "Ange beloppet i kronor.", en: "Enter the amount in SEK." };
      else kropp.brutto = tal;
    } else if (f === "momssats") {
      if (!SATS[varde]) fel.momssats = { sv: "Momssatsen ska vara 25, 12, 6 eller 0.", en: "The VAT rate must be 25, 12, 6 or 0." };
      else kropp.momssats = SATS[varde];
    } else if (f === "datum") {
      if (!arDag(varde)) fel.datum = { sv: "Ange köpdatum.", en: "Enter the purchase date." };
      else kropp.datum = varde;
    } else if (f === "motpart") {
      if (!varde) fel.motpart = { sv: "Ange vem underlaget gäller.", en: "Enter who the document is with." };
      else kropp.motpart = varde;
    } else if (f === "kategori") {
      if (!(GODKANN_KATEGORIER as readonly string[]).includes(varde)) fel.kategori = { sv: "Välj en kategori.", en: "Choose a category." };
      else kropp.kategori = varde;
    } else if (f === "betalstatus") {
      if (varde !== "betald" && varde !== "obetald") fel.betalstatus = { sv: "Välj om underlaget är betalt.", en: "Choose whether the document is paid." };
      else kropp.betalstatus = varde;
    }
  }
  return Object.keys(fel).length ? { fel } : { kropp };
}

/** Vilket fält backendens 422 gäller (kvitton.py: godkann), så att felet står vid fältet. */
export function faltForFel(meddelande: string): Godkannfalt | null {
  const m = meddelande.toLowerCase();
  if (m.startsWith("betalstatus")) return "betalstatus";
  if (m.startsWith("datum")) return "datum";
  if (m.startsWith("beloppet")) return "brutto";
  if (m.startsWith("momssatsen")) return "momssats";
  if (m.includes("kategori")) return "kategori";
  return null;
}

/** Grinden sa nej (`godkand: false`): bristerna i klartext (KV-35). Backendens brister är svenska. */
export function ejGodkant(brister: readonly string[] | undefined): Text {
  const lista = (brister ?? []).join("; ");
  return {
    sv: `Kvittot kunde inte godkännas ännu: ${lista || "fält saknas."}`,
    en: `The receipt could not be approved yet: ${lista || "fields missing."}`
  };
}

// ---------------------------------------------------------------------------
// Uppladdning, skanning, export och rensning
// ---------------------------------------------------------------------------

/** Speglar `LASBARA_MIMETYPER` i app/bookkeeping/underlag.py (KV-26). */
export const LASBARA = ".pdf,image/jpeg,image/png,image/webp,image/heic";

/**
 * Uppladdningens utfall (KV-28). Sparas efter varje fil med `kvar` (filerna som ännu inte
 * fått ett svar), så att en avbruten uppladdning visar vad som hann in och vad som inte gjorde
 * det. Utan `kvar`, eller med en tom lista, är uppladdningen klar.
 */
export type Uppladdningsutfall = { riktning: Riktning; in: number; fel: { filnamn: string; skal: Text }[]; nar: string; kvar?: string[] };

/** Utfallet i en mening (KV-28), med de filer som aldrig fick ett svar när uppladdningen avbröts. */
export function uppladdningstext(u: Pick<Uppladdningsutfall, "in" | "fel" | "kvar">): Text {
  const inne = u.in === 1 ? { sv: "1 fil kom in", en: "1 file got in" } : { sv: `${u.in} filer kom in`, en: `${u.in} files got in` };
  const delar = [inne];
  if (u.fel.length) delar.push(u.fel.length === 1 ? { sv: "1 fil kom inte in", en: "1 file did not get in" } : { sv: `${u.fel.length} filer kom inte in`, en: `${u.fel.length} files did not get in` });
  const kvar = u.kvar?.length ?? 0;
  if (kvar) delar.push(kvar === 1 ? { sv: "1 fil hann inte bekräftas", en: "1 file was not confirmed" } : { sv: `${kvar} filer hann inte bekräftas`, en: `${kvar} files were not confirmed` });
  return { sv: `${delar.map((d) => d.sv).join(", ")}.`, en: `${delar.map((d) => d.en).join(", ")}.` };
}

/** En period där från-datumet ligger efter till-datumet: avvisas i fälten, och rensas aldrig (KV-20, KV-30). */
export const omvandPeriod = (p: { fran: string; till: string }) => p.fran > p.till;

/**
 * Om Rensa får användas (KV-30). Bekräftelsen listar det som raderas, så listan måste vara
 * den visade periodens: inte medan den laddas, inte efter ett hämtfel (då är listan inte
 * periodens), inte för en omvänd period och inte när det inte finns något att rensa.
 */
export function kanRensa(l: { far: boolean; laddar: boolean; fel: boolean; antal: number; rensar: boolean; period: { fran: string; till: string } }): boolean {
  return l.far && !l.laddar && !l.fel && !l.rensar && l.antal > 0 && !omvandPeriod(l.period);
}

/**
 * Löpnummer för hämtningar: bara det senaste anropet för den period som visas får skriva
 * till vyn. Ett äldre svar, eller ett svar för en period som inte längre visas, kastas.
 */
export function hamtningar() {
  let senaste = 0;
  let visad = "";
  return {
    /** Ett nytt anrop för perioden; null när perioden inte är den som visas (ett gammalt anrop). */
    starta(period: string): number | null {
      if (period !== visad) return null;
      senaste += 1;
      return senaste;
    },
    /** Om svaret på anrop `nr` för perioden får skrivas till vyn. */
    galler: (nr: number, period: string) => nr === senaste && period === visad,
    /** Perioden byts: allt som är på väg blir ogiltigt. */
    visa(period: string) {
      if (period === visad) return;
      visad = period;
      senaste += 1;
    }
  };
}

/** Skanningsknappens text medan den går (KV-24). */
export function skanningstext(forlopp: { lasta: number; totalt: number } | null | undefined): Text {
  if (!forlopp?.totalt) return { sv: "Hämtar inkorgen", en: "Fetching mailbox" };
  return { sv: `Läser mejl ${forlopp.lasta} av ${forlopp.totalt}`, en: `Reading email ${forlopp.lasta} of ${forlopp.totalt}` };
}

/** Ett genomläst mejls utfall (KV-25). `badge` null: dämpad text i stället för märke. */
export function handelseUtfall(h: Pick<Handelse, "utfall" | "granskningsstatus">): { namn: Text; badge: "green" | "yellow" | "red" | null } {
  if (h.utfall === "kvitto") return { namn: { sv: "Kvitto", en: "Receipt" }, badge: "green" };
  if (h.utfall === "kvitto_granska" && h.granskningsstatus === PRIORITERAD) return { namn: { sv: "Prioriterad", en: "Priority" }, badge: "red" };
  if (h.utfall === "kvitto_granska") return { namn: { sv: "Granska", en: "Review" }, badge: "yellow" };
  if (h.utfall === "redan_last") return { namn: { sv: "Redan inläst", en: "Already read" }, badge: null };
  if (h.utfall === "fel") return { namn: { sv: "Gick inte att läsa", en: "Could not be read" }, badge: "red" };
  return { namn: { sv: "Inte ett kvitto", en: "Not a receipt" }, badge: null };
}

/** Filnamnet ur `Content-Disposition`, annars periodens namn som backenden ger det. */
export function exportfilnamn(rubrik: string | null | undefined, fran: string, till: string): string {
  const m = /filename="?([^";]+)"?/i.exec(rubrik ?? "");
  return m?.[1] ?? `kvitton-${fran}-${till}.csv`;
}

/** Rensningens bekräftelse (KV-30): odaterade underlag raderas i varje periodrensning (KV-191). */
export function rensatext(antal: number, odaterade: number): Text {
  const n = antal === 1 ? { sv: "1 underlag raderas", en: "1 document will be deleted" } : { sv: `${antal} underlag raderas`, en: `${antal} documents will be deleted` };
  const utan =
    odaterade === 0
      ? { sv: "", en: "" }
      : odaterade === 1
        ? { sv: " Det gäller också 1 underlag utan datum, som står i varje period.", en: " This includes 1 document without a date, which shows in every period." }
        : { sv: ` Det gäller också ${odaterade} underlag utan datum, som står i varje period.`, en: ` This includes ${odaterade} documents without a date, which show in every period.` };
  return {
    sv: `${n.sv}, med sina verifikatförslag.${utan.sv} Det går inte att ångra.`,
    en: `${n.en}, with their voucher suggestions.${utan.en} This cannot be undone.`
  };
}

// ---------------------------------------------------------------------------
// Assistenten (KV-60 till KV-64)
// ---------------------------------------------------------------------------

export const FORSLAG: readonly Text[] = [
  { sv: "Hur mycket har vi lagt på resor den här månaden?", en: "How much have we spent on travel this month?" },
  { sv: "Vilka kvitton behöver granskas?", en: "Which receipts need review?" },
  { sv: "Hur mycket ingående moms finns i kvittona?", en: "How much input VAT is in the receipts?" }
];

export const NATFEL: readonly Text[] = [
  { sv: "Kunde inte nå assistenten. Försök igen.", en: "Could not reach the assistant. Try again." },
  { sv: "Anropet kom inte fram. Försök igen.", en: "The request did not get through. Try again." }
];

export const SVARSFEL: readonly Text[] = [
  { sv: "Inget svar den här gången. Försök igen.", en: "No answer this time. Try again." },
  { sv: "Något gick fel. Skicka frågan igen.", en: "Something went wrong. Send the question again." }
];

/** Historiken som följer med varje fråga: bara klientens minne, borta vid omladdning (KV-60). */
export type Chattrad = { roll: "kund" | "assistent"; text: string; grundad?: boolean };

export function chattkropp(meddelande: string, rader: readonly Chattrad[]) {
  return { meddelande, historik: rader.map((r) => ({ roll: r.roll, text: r.text })) };
}
