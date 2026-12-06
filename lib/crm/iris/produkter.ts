/**
 * Leads › Produkter (planen P6): produkten som projekt, med egen målgrupp, egna
 * erbjudanden, egna mejlupplägg, ett test mellan två till fyra upplägg och egna
 * körningar.
 *
 * Typerna är backendens svar i exakt den form API:t lämnar dem
 * (snajp-support/app/api/leads_produkter.py, `produkter.for_kunden`,
 * `upplagg.for_kunden`, `upplaggsexempel.for_kunden`, `upplaggstest.sammanstall`).
 * Funktionerna här är rena: anropen står i produktanrop.ts, så att
 * produkter.test.ts kan köras av node utan sökvägsalias.
 *
 * Ingen affärsregel räknas om här. Ledaren, p-värdet och om ett prov är avbrutet
 * avgör backenden; vyn sätter ord på det. Det som prövas i förväg (armarnas antal,
 * dubbletter, delarna) är samma regler som backenden har, för att kunden ska få
 * beskedet innan knappen trycks. Backenden prövar ändå.
 */
import type { Localized } from "@/lib/i18n";

// ---------------------------------------------------------------------------
// Produkten
// ---------------------------------------------------------------------------

export type Lank = { etikett: string; url: string };
export type Segment = { bransch: string; varfor: string };
export type Malgrupp = { segment: Segment[]; offentlig_sektor: boolean };

/** Upplägget som produktlistan visar det (`_med_lage`). */
export type UpplaggKort = { id: string; namn: string; bas: Bas; standard: boolean };
/** Testets läge som produktlistan visar det (`_med_lage`). */
export type TestKort = { id: string; status: Teststatus; armar: number };

export type Produkt = {
  /** Null bara för en kund vars produkter ännu står i den gamla listan (demokontot). */
  id: string | null;
  namn: string;
  nytta: string;
  instruktion: string;
  lankar: Lank[];
  malgrupp: Malgrupp;
  avsandare_id: string | null;
  ordning: number;
  arkiverad: boolean;
  created_at: string | null;
  updated_at: string | null;
  upplagg: UpplaggKort[];
  test: TestKort | null;
};

/** `GET /leads/produkter`. */
export type Produktlista = { produkter: Produkt[]; max: number };

/** Samma tak som backenden (app/leads/produkter.py). */
export const PRODUKT_NAMN_MAX = 80;
export const NYTTA_MAX = 400;
export const INSTRUKTION_MAX = 600;
export const MAX_LANKAR = 5;
export const ETIKETT_MAX = 60;
export const URL_MAX = 300;
export const MAX_SEGMENT = 6;
export const BRANSCH_MAX = 80;
export const VARFOR_MAX = 240;

const URL = /^https?:\/\/[^\s<>"']{4,}$/i;
export const giltigUrl = (url: string) => URL.test(url.trim());

/**
 * En kund med EN produkt landar direkt på den (planen P6 steg 7). Svarar med
 * produktens id, eller null när listan ska visas (ingen, flera, eller en utan id).
 */
export function landning(lista: readonly Pick<Produkt, "id" | "arkiverad">[]): string | null {
  const aktiva = lista.filter((p) => !p.arkiverad);
  return aktiva.length === 1 && aktiva[0].id ? aktiva[0].id : null;
}

/** Produktens sida, med fliken när den inte är Översikt. */
export function produktvag(bas: string, id: string, flik?: Produktflik | null): string {
  const vag = `${bas}/leads/produkter/${encodeURIComponent(id)}`;
  return flik && flik !== "oversikt" ? `${vag}?flik=${flik}` : vag;
}

// ---------------------------------------------------------------------------
// Flikarna (`?flik=`)
// ---------------------------------------------------------------------------

export const FLIKAR = ["oversikt", "malgrupp", "erbjudanden", "mejl", "korningar"] as const;
export type Produktflik = (typeof FLIKAR)[number];
export const FLIKNAMN: Record<Produktflik, Localized> = {
  oversikt: { sv: "Översikt", en: "Overview" },
  malgrupp: { sv: "Målgrupp", en: "Audience" },
  erbjudanden: { sv: "Erbjudanden", en: "Offers" },
  mejl: { sv: "Mejl", en: "Emails" },
  korningar: { sv: "Körningar", en: "Runs" }
};
export const flikUr = (v: string | null | undefined): Produktflik => (FLIKAR as readonly string[]).includes(v ?? "") ? (v as Produktflik) : "oversikt";

// ---------------------------------------------------------------------------
// Uppläggen
// ---------------------------------------------------------------------------

export type Bas = "a" | "b" | "eget";
export type Langd = "kort" | "mellan" | "utforlig";
export type Oppning = "verksamhet" | "handelse" | "fraga" | "erbjudande";
export type Del = "ingang" | "vad_vi_gor" | "bevis" | "erbjudande" | "avslut";
export type Avslut = "fraga" | "mote" | "demo" | "mjukt";
export type Amnesrad = "fraga" | "pastaende" | "bolag_nytta";
export type Delrad = { del: Del; pa: boolean };

/** Ett eget uppläggs fält (app/leads/upplagg.py: STANDARD). */
export type Falt = {
  langd: Langd;
  oppning: Oppning;
  delar: Delrad[];
  avslut: Avslut;
  amnesrad: Amnesrad;
  instruktion: string;
  forebild: string;
};

/** Provutkastets förlopp och utfall (`upplaggsexempel.for_kunden`). `avbrutet`: pågick i över fem minuter. */
export type Exempelstatus = "pagar" | "klar" | "fel" | "avbrutet";
export type Exempel = {
  status: Exempelstatus;
  startad_at: string | null;
  klar_at: string | null;
  bolag: string;
  amne: string;
  text: string;
  /** `beskrivning` är stilkontrollens svenska mening, `beskrivning_en` samma sak på engelska ur koden. */
  fynd: { kod: string; beskrivning: string; beskrivning_en?: string }[];
  /** En kod (upplaggsexempel.FELKODER), aldrig felklassens namn. */
  fel: string | null;
};

/** Felet när provet inte gick att skriva. Ett okänt eller äldre värde läses som okänt. */
export const EXEMPELFEL: Record<"tidsgrans" | "leverantor" | "okant", Localized> = {
  tidsgrans: { sv: "Modellen svarade inte i tid.", en: "The model did not answer in time." },
  leverantor: { sv: "Modelleverantören svarade med ett fel.", en: "The model provider answered with an error." },
  okant: { sv: "Något gick fel när provet skrevs.", en: "Something went wrong while the sample was written." }
};
export function exempelfel(kod: string | null | undefined): Localized {
  return kod === "tidsgrans" || kod === "leverantor" ? EXEMPELFEL[kod] : EXEMPELFEL.okant;
}

/** Fyndets text på användarens språk. Ett fynd utan engelsk text får en allmän mening, aldrig den svenska. */
export function fyndtext(f: Exempel["fynd"][number], locale: string): string {
  if (locale === "en") return f.beskrivning_en || "The style check made a note on the email.";
  return f.beskrivning;
}

export type Upplagg = {
  id: string;
  produkt_id: string;
  namn: string;
  bas: Bas;
  last: boolean;
  standard: boolean;
  arkiverad: boolean;
  /** Null för A och B: de byggs av de låsta funktionerna. */
  falt: Falt | null;
  /**
   * Brödtextens tak för ett eget upplägg. Null för A och B (`upplagg.for_kunden`): deras tak
   * följer erbjudandets form och sätts av Snajp. Läs det genom `langdtext`, aldrig direkt.
   */
  ordtak: number | null;
  exempel: Exempel | null;
  created_at: string | null;
  updated_at: string | null;
};

/** Valen som finns (`_VAL`), så att vyn inte bär en egen kopia av listorna. */
export type Upplaggsval = {
  langd: { varde: Langd; ordtak: number }[];
  oppning: Oppning[];
  delar: Del[];
  avslut: Avslut[];
  amnesrad: Amnesrad[];
  instruktion_max: number;
  forebild_max: number;
  namn_max: number;
};

/** `GET /leads/produkter/{id}/upplagg`. */
export type Upplaggslista = { upplagg: Upplagg[]; max_egna: number; val: Upplaggsval };

/** Det ett nytt upplägg börjar med (upplagg.STANDARD): beviset av, eftersom det kräver ett belägg. */
export const STANDARDFALT: Falt = {
  langd: "mellan",
  oppning: "verksamhet",
  delar: [
    { del: "ingang", pa: true },
    { del: "vad_vi_gor", pa: true },
    { del: "bevis", pa: false },
    { del: "erbjudande", pa: true },
    { del: "avslut", pa: true }
  ],
  avslut: "mote",
  amnesrad: "pastaende",
  instruktion: "",
  forebild: ""
};

/** De låsta uppläggens namn. Backenden sparar dem på svenska (produkter.LASTA_UPPLAGG). */
const LASTA: Record<"a" | "b", Localized> = {
  a: { sv: "A, utförlig", en: "A, detailed" },
  b: { sv: "B, kort och rakt på", en: "B, short and direct" }
};
export function upplaggsnamn(u: Pick<Upplagg, "bas" | "last" | "namn">): Localized {
  if (u.last && (u.bas === "a" || u.bas === "b")) return LASTA[u.bas];
  return { sv: u.namn, en: u.namn };
}

/**
 * Uppläggets längd i ord. A och B har inget tak i svaret (ordtak null): deras längd sätts av
 * Snajp. Ett `null` lästes förut som ett tal och fällde fliken Mejl för varje produkt med de
 * låsta uppläggen (felrutan "Vyn kunde inte visas", 2026-12-06).
 */
export function langdtext(u: Pick<Upplagg, "ordtak">, tal: (n: number) => string): Localized {
  return typeof u.ordtak === "number" && Number.isFinite(u.ordtak)
    ? { sv: `Högst ${tal(u.ordtak)} ord`, en: `At most ${tal(u.ordtak)} words` }
    : { sv: "Längden sätts av Snajp", en: "Length set by Snajp" };
}

export const BASNAMN: Record<Bas, Localized> = {
  a: { sv: "Låst, Snajps utförliga mejl", en: "Locked, Snajp's detailed email" },
  b: { sv: "Låst, Snajps korta mejl som slutar med en fråga", en: "Locked, Snajp's short email that ends with a question" },
  eget: { sv: "Eget upplägg", en: "Your own format" }
};

export const LANGDNAMN: Record<Langd, Localized> = {
  kort: { sv: "Kort", en: "Short" },
  mellan: { sv: "Mellan", en: "Medium" },
  utforlig: { sv: "Utförlig", en: "Detailed" }
};
export const OPPNINGSNAMN: Record<Oppning, { namn: Localized; om: Localized }> = {
  verksamhet: { namn: { sv: "Något ur deras verksamhet", en: "Something from their business" }, om: { sv: "En konkret iakttagelse om vilka kunder de har eller vad kunderna frågar om.", en: "A concrete observation about who their customers are or what customers ask about." } },
  handelse: { namn: { sv: "En händelse hos dem", en: "Something that happened" }, om: { sv: "En ny tjänst, en etablering eller en rekrytering som står i researchen.", en: "A new service, a new site or a hire that the research mentions." } },
  fraga: { namn: { sv: "En fråga", en: "A question" }, om: { sv: "En kort fråga om något i deras vardag.", en: "A short question about their day-to-day work." } },
  erbjudande: { namn: { sv: "Erbjudandet direkt", en: "The offer right away" }, om: { sv: "Mejlet börjar med det ni erbjuder dem.", en: "The email starts with what you offer them." } }
};
export const DELNAMN: Record<Del, Localized> = {
  ingang: { sv: "Ingång", en: "Opening" },
  vad_vi_gor: { sv: "Vad ni gör", en: "What you do" },
  bevis: { sv: "Bevis", en: "Proof" },
  erbjudande: { sv: "Erbjudande", en: "Offer" },
  avslut: { sv: "Avslut", en: "Ending" }
};
export const AVSLUTSNAMN: Record<Avslut, Localized> = {
  fraga: { sv: "En fråga", en: "A question" },
  mote: { sv: "Förslag på ett möte", en: "Suggest a meeting" },
  demo: { sv: "Erbjud en demo", en: "Offer a demo" },
  mjukt: { sv: "Mjukt, utan krav", en: "Soft, no ask" }
};
export const AMNESRADSNAMN: Record<Amnesrad, Localized> = {
  fraga: { sv: "En fråga", en: "A question" },
  pastaende: { sv: "Ett påstående", en: "A statement" },
  bolag_nytta: { sv: "Bolagets namn och nyttan", en: "The company's name and the benefit" }
};

/** Minst en av de här delarna ska vara på (upplagg.validera_falt). */
const BARANDE: readonly Del[] = ["vad_vi_gor", "erbjudande"];
export const delarGiltiga = (delar: readonly Delrad[]) => delar.some((d) => d.pa && BARANDE.includes(d.del));

/** Delen på plats `i` flyttad ett steg upp (-1) eller ned (1). Utanför listan: oförändrad. */
export function flyttaDel(delar: readonly Delrad[], i: number, steg: -1 | 1): Delrad[] {
  const j = i + steg;
  if (i < 0 || i >= delar.length || j < 0 || j >= delar.length) return [...delar];
  const ut = [...delar];
  [ut[i], ut[j]] = [ut[j], ut[i]];
  return ut;
}

/** Delen påslagen eller avslagen. */
export const vaxlaDel = (delar: readonly Delrad[], del: Del, pa: boolean): Delrad[] => delar.map((d) => (d.del === del ? { ...d, pa } : d));

/** Har fälten ändrats mot det sparade? Ordningen på delarna räknas. */
export function faltAndrade(a: Falt | null, b: Falt | null): boolean {
  return JSON.stringify(a) !== JSON.stringify(b);
}

/** Pågår ett provutkast? Då hämtas upplägget om tills det är klart. */
export const exempelPagar = (u: Pick<Upplagg, "exempel"> | null | undefined) => u?.exempel?.status === "pagar";

/** Det upplägg nya utkast skrivs i när inget test pågår. */
export const standardupplagg = <T extends { standard: boolean; arkiverad?: boolean }>(lista: readonly T[]) => lista.find((u) => u.standard && !u.arkiverad) ?? null;

// ---------------------------------------------------------------------------
// Testet
// ---------------------------------------------------------------------------

export type Teststatus = "aktivt" | "pausat" | "avslutat";

/** En arm i ett test (`sammanstall`): upplägget, erbjudandet, vikten och räkningen. */
export type Testarm = {
  nyckel: string;
  namn: string;
  upplagg_id: string;
  erbjudande: string | null;
  erbjudande_namn: string | null;
  vikt: number;
  utkast: number;
  skickade: number;
  svar: number;
  positiva: number;
  moten: number;
  ja: number;
  nej: number;
  kanske: number;
  fragor: number;
  svarsfrekvens: number | null;
  positiv_andel: number | null;
  ja_andel: number | null;
  nej_andel: number | null;
  kanske_andel: number | null;
  fragor_andel: number | null;
  lage: "leder" | "for_tidigt";
};

export type Test = {
  id: string;
  produkt_id: string;
  status: Teststatus;
  startat: string | null;
  avslutat: string | null;
  armar: Testarm[];
  ledare: string | null;
  p_varde: number | null;
  min_skickade: number;
};

/** `GET /leads/produkter/{id}/test`. */
export type Testsvar = {
  test: Test | null;
  tidigare: Test[];
  erbjudanden: { nyckel: string; namn: string }[];
  min_armar: number;
  max_armar: number;
  min_skickade: number;
};

/** En arm som kunden ställer upp den innan testet startar. */
export type Armval = { upplagg_id: string; erbjudande: string | null; vikt: number };

export const MIN_VIKT = 1;
export const MAX_VIKT = 10;

/**
 * Går armarna att starta? Samma regler som backenden (upplaggstest.validera_armar):
 * två till fyra, vikt 1 till 10, ett upplägg i varje, ingen arm med erbjudande i ett
 * upplägg som har delen Erbjudande avslagen (`utanErbjudande`, uppläggens id), och
 * ingen arm två gånger. Svarar med skälet, eller null.
 */
export function armfel(
  armar: readonly Armval[],
  min = 2,
  max = 4,
  utanErbjudande: ReadonlySet<string> = new Set()
): Localized | null {
  if (armar.length < min || armar.length > max) return { sv: `Ett test har ${min} till ${max} armar.`, en: `A test has ${min} to ${max} arms.` };
  if (armar.some((a) => !a.upplagg_id)) return { sv: "Välj ett upplägg för varje arm.", en: "Choose a format for every arm." };
  if (armar.some((a) => !Number.isInteger(a.vikt) || a.vikt < MIN_VIKT || a.vikt > MAX_VIKT)) return { sv: `Vikten är ${MIN_VIKT} till ${MAX_VIKT}.`, en: `The weight is ${MIN_VIKT} to ${MAX_VIKT}.` };
  if (armar.some((a) => a.erbjudande && utanErbjudande.has(a.upplagg_id)))
    return {
      sv: "Ett upplägg har delen Erbjudande avslagen, så armens erbjudande hamnar aldrig i mejlet. Slå på delen i upplägget eller välj Iris väljer som vanligt.",
      en: "A format has the Offer part turned off, so the arm's offer never reaches the email. Turn the part on in the format or choose Iris chooses as usual."
    };
  const sedda = new Set(armar.map((a) => `${a.upplagg_id}|${a.erbjudande ?? ""}`));
  if (sedda.size !== armar.length) return { sv: "Två armar är likadana. Byt upplägg eller erbjudande i den ena, annars mäter testet slumpen.", en: "Two arms are the same. Change the format or the offer in one of them, otherwise the test measures chance." };
  return null;
}

/** Uppläggen där ett erbjudande aldrig hamnar i mejlet: egna med delen Erbjudande avslagen. */
export function upplaggUtanErbjudande(upplagg: readonly Pick<Upplagg, "id" | "bas" | "falt">[]): Set<string> {
  return new Set(
    upplagg.filter((u) => u.bas === "eget" && !(u.falt?.delar ?? []).some((d) => d.del === "erbjudande" && d.pa)).map((u) => u.id)
  );
}

/** Armens andel av de nya leadsen, i hela procent, efter vikten. */
export function viktandel(armar: readonly Pick<Armval, "vikt">[], i: number): number {
  const summa = armar.reduce((s, a) => s + Math.max(0, a.vikt), 0);
  return summa > 0 && armar[i] ? Math.round((Math.max(0, armar[i].vikt) / summa) * 100) : 0;
}

/**
 * Testets läge i ett ord, för listan och fliken: `inget` utan test, `pausat`,
 * `ledare` när backenden utsett en, annars `tidigt` (för tidigt att säga).
 */
export type Testlage = "inget" | "pausat" | "ledare" | "tidigt";
export function testlage(test: Pick<Test, "status" | "ledare"> | null | undefined): Testlage {
  if (!test || test.status === "avslutat") return "inget";
  if (test.status === "pausat") return "pausat";
  return test.ledare ? "ledare" : "tidigt";
}

/** Hur många skickade armen har kvar till gränsen där ett utslag alls prövas. */
export const kvarTillUtslag = (arm: Pick<Testarm, "skickade">, min: number) => Math.max(0, min - arm.skickade);

/** Andel som heltalsprocent, eller streck när den inte är räknad. */
export const procent = (andel: number | null | undefined) => (andel == null ? "-" : `${Math.round(andel * 100)} %`);

// ---------------------------------------------------------------------------
// Körningen och produkten
// ---------------------------------------------------------------------------

/**
 * Körningens upplägg som det står i tillståndet (`korning.struktur`): `a`, `b`,
 * ett uppläggs id eller inget (produkten avgör per utkast). Svarar med namnet,
 * eller null när produkten avgör.
 */
export function korningensUpplagg(struktur: string | null | undefined, upplagg: readonly Pick<Upplagg, "id" | "bas" | "last" | "namn">[] = []): Localized | null {
  if (!struktur) return null;
  if (struktur === "a" || struktur === "b") return LASTA[struktur];
  const u = upplagg.find((x) => x.id === struktur);
  return u ? upplaggsnamn(u) : { sv: "Ett eget upplägg", en: "A format of your own" };
}
