/**
 * Onboardingen i CRM:ets form (steg 5.17, SK-110 till SK-127, SK-184). Ren logik
 * utan `@/`-importer, så att nodens testkörare läser filen som den är
 * (onboarding.test.ts).
 *
 * Facit för beteendet är dagens `components/auth/OnboardingWizard.tsx`, och
 * serverns kontroller i `lib/actions/onboarding.ts:saveBusinessContext` gäller
 * oförändrade: allt här görs om där. Klienten säger felen vid fälten innan något
 * skickas, och inget skickas förrän sista steget.
 */
import { BRANSCHER } from "../bransch.ts";
import { formateraOrgnr, orgnrFel } from "../orgnr.ts";

/** Text på båda språken (samma form som `Localized` i lib/i18n.tsx). */
export type Text = { sv: string; en: string };

export type PaketId = "support" | "leads" | "duo";

/** Stegen i ordning: namnet i stegraden och frågan som rubrik (SK-110). */
export const STEGEN: readonly { namn: Text; rubrik: Text }[] = [
  { namn: { sv: "Företaget", en: "Company" }, rubrik: { sv: "Berätta om företaget", en: "Tell us about the company" } },
  { namn: { sv: "Bransch", en: "Industry" }, rubrik: { sv: "Vilken bransch är ni i?", en: "Which industry are you in?" } },
  {
    namn: { sv: "Kontaktperson", en: "Contact person" },
    rubrik: { sv: "Vem pratar vi med hos er?", en: "Who do we talk to at your company?" }
  },
  {
    namn: { sv: "Målgrupp", en: "Target group" },
    rubrik: { sv: "Vilka bolag vill Iris hitta?", en: "Which companies should Iris find?" }
  },
  { namn: { sv: "Röst och ton", en: "Voice and tone" }, rubrik: { sv: "Hur ska agenterna låta?", en: "How should the agents sound?" } },
  { namn: { sv: "Paket", en: "Plan" }, rubrik: { sv: "Välj era agenter", en: "Choose your agents" } }
];

export const SISTA_STEGET = STEGEN.length - 1;

/**
 * Etiketten per bransch (SK-113). Värdet som sparas är alltid den svenska nyckeln ur
 * lib/bransch.ts; bara etiketten översätts. Samma par som dagens guide.
 */
export const BRANSCH_ETIKETT: Record<string, Text> = {
  "Bygg & hantverk": { sv: "Bygg & hantverk", en: "Construction & trades" },
  "Industri & tillverkning": { sv: "Industri & tillverkning", en: "Industry & manufacturing" },
  "IT & mjukvara": { sv: "IT & mjukvara", en: "IT & software" },
  "E-handel & detaljhandel": { sv: "E-handel & detaljhandel", en: "E-commerce & retail" },
  Utbildning: { sv: "Utbildning", en: "Education" },
  "Vård & omsorg": { sv: "Vård & omsorg", en: "Health & social care" },
  "Hotell & restaurang": { sv: "Hotell & restaurang", en: "Hotels & restaurants" },
  "Transport & logistik": { sv: "Transport & logistik", en: "Transport & logistics" },
  Fastighet: { sv: "Fastighet", en: "Real estate" },
  "Ekonomi & juridik": { sv: "Ekonomi & juridik", en: "Finance & legal" },
  "Marknadsföring & media": { sv: "Marknadsföring & media", en: "Marketing & media" },
  Konsulttjänster: { sv: "Konsulttjänster", en: "Consulting" },
  "Offentlig sektor & föreningar": { sv: "Offentlig sektor & föreningar", en: "Public sector & associations" },
  Annat: { sv: "Annat", en: "Other" }
};

/** Branscherna i listans ordning, med etikett. En bransch utan par visas som den heter. */
export function branschval(): { varde: string; etikett: Text }[] {
  return BRANSCHER.map((b) => ({ varde: b, etikett: BRANSCH_ETIKETT[b] ?? { sv: b, en: b } }));
}

/** Röstdokumentets tak, samma som i inställningarna (SK-116). */
export const ROST_TAK = 4000;

/** Allt guiden håller i minnet. Inget sparas lokalt och inget skickas före sista steget. */
export type Onboardingvarden = {
  foretag: string;
  orgnr: string;
  testkund: boolean;
  webbplats: string;
  produkt: string;
  faktGata: string;
  faktPostnr: string;
  faktOrt: string;
  /** Den svenska nyckeln ur lib/bransch.ts, eller tomt när inget är valt. */
  bransch: string;
  kontaktNamn: string;
  kontaktRoll: string;
  kontaktMejl: string;
  kontaktTelefon: string;
  branscher: string;
  orter: string;
  anstMin: string;
  anstMax: string;
  roller: string;
  undvik: string;
  fokus: string;
  erbjudanden: string;
  rost: string;
  paket: PaketId;
  notiser: boolean;
  villkor: boolean;
};

export type Onboardingfalt =
  | "foretag"
  | "webbplats"
  | "orgnr"
  | "produkt"
  | "faktGata"
  | "faktPostnr"
  | "faktOrt"
  | "bransch"
  | "kontaktNamn"
  | "kontaktMejl"
  | "anstMin"
  | "anstMax"
  | "villkor";

/** Fältens ordning på sidan: det första felet i den ordningen får fokus (SK-111). */
export const FALTORDNING: readonly Onboardingfalt[] = [
  "foretag",
  "webbplats",
  "orgnr",
  "produkt",
  "faktGata",
  "faktPostnr",
  "faktOrt",
  "bransch",
  "kontaktNamn",
  "kontaktMejl",
  "anstMin",
  "anstMax",
  "villkor"
];

/**
 * Startvärdena. Kontaktpersonen förifylls med kontots namn och adress (den som
 * registrerar sig är oftast den), målgruppen med standardinställningarnas roller
 * och storlek, och rösten med utkastet. Duo är förvalt och notiserna på; villkoren
 * är okryssade, eftersom ett förkryssat samtycke inte är något samtycke.
 */
export function startvarden(grund: {
  epost?: string | null;
  namn?: string | null;
  roller: readonly string[];
  anstallda: readonly [number, number];
  rost: string;
}): Onboardingvarden {
  return {
    foretag: "",
    orgnr: "",
    testkund: false,
    webbplats: "",
    produkt: "",
    faktGata: "",
    faktPostnr: "",
    faktOrt: "",
    bransch: "",
    kontaktNamn: grund.namn ?? "",
    kontaktRoll: "",
    kontaktMejl: grund.epost ?? "",
    kontaktTelefon: "",
    branscher: "",
    orter: "",
    anstMin: String(grund.anstallda[0]),
    anstMax: String(grund.anstallda[1]),
    roller: grund.roller.join(", "),
    undvik: "",
    fokus: "",
    erbjudanden: "",
    rost: grund.rost,
    paket: "duo",
    notiser: true,
    villkor: false
  };
}

export const ONBOARDINGTEXT = {
  felForetag: { sv: "Fyll i företagets namn.", en: "Enter the company name." },
  felOrgnrTomt: { sv: "Fyll i organisationsnumret.", en: "Enter the registration number." },
  felOrgnrLangd: {
    sv: "Ett organisationsnummer har tio siffror. Skriv det som 556824-9022.",
    en: "A registration number has ten digits. Write it as 556824-9022."
  },
  felOrgnrKontroll: {
    sv: "Kontrollsiffran stämmer inte, vilket nästan alltid betyder ett skrivfel. Kontrollera numret mot en faktura eller registreringsbeviset.",
    en: "The check digit does not match, which almost always means a typo. Check the number against an invoice or the certificate of registration."
  },
  felWebbplats: {
    sv: "Fyll i webbplatsen. Det är den agenterna läser för att förstå er.",
    en: "Enter the website. It is what the agents read to understand you."
  },
  felWebbadress: {
    sv: "Adressen går inte att läsa. Skriv den som exempel.se.",
    en: "The address cannot be read. Write it as example.se."
  },
  felProdukt: {
    sv: "Skriv en rad om vad ni säljer. Det är det agenterna ska sälja.",
    en: "Write a line about what you sell. That is what the agents will sell."
  },
  felGata: { sv: "Fyll i gatuadressen fakturan ska till.", en: "Enter the street address for the invoice." },
  felPostnummer: { sv: "Postnumret ska ha fem siffror.", en: "The postcode must have five digits." },
  felOrt: { sv: "Fyll i orten.", en: "Enter the city." },
  felBransch: {
    sv: "Välj den bransch som ligger närmast. Annat funkar också.",
    en: "Pick the closest industry. Other works too."
  },
  felKontaktNamn: { sv: "Fyll i vem som är kontaktperson hos er.", en: "Enter who your contact person is." },
  felKontaktMejl: { sv: "Fyll i kontaktpersonens e-postadress.", en: "Enter the contact person's email address." },
  felHeltal: {
    sv: "Skriv antalet som ett heltal, eller lämna fältet tomt.",
    en: "Enter the number as a whole number, or leave the field empty."
  },
  felMinMax: {
    sv: "Minsta antal anställda är större än största.",
    en: "The minimum number of employees is larger than the maximum."
  },
  felVillkor: {
    sv: "Kryssa i att ni godkänner villkoren för att kunna starta gratisperioden.",
    en: "Tick the box to accept the terms so you can start the free period."
  },
  felSpara: { sv: "Kunde inte spara. Försök igen.", en: "Could not save. Try again." }
} satisfies Record<string, Text>;

/** lib/orgnr.ts svarar på svenska. Här får beskedet sitt engelska par. */
export function orgnrBesked(fel: string): Text {
  if (fel.startsWith("Fyll i")) return ONBOARDINGTEXT.felOrgnrTomt;
  if (fel.startsWith("Kontrollsiffran")) return ONBOARDINGTEXT.felOrgnrKontroll;
  // Längdfelet bär antalet siffror på svenska; engelskan säger regeln.
  return { sv: fel, en: ONBOARDINGTEXT.felOrgnrLangd.en };
}

/** "exempel.se" blir "https://exempel.se". Samma regel som serversidans. */
export function medProtokoll(ra: string): string {
  const text = ra.trim();
  if (!text) return "";
  return /^https?:\/\//i.test(text) ? text : `https://${text}`;
}

/** En adress med en punkt i värdnamnet. Mer prövas inte (serverns regel). */
export function arWebbadress(ra: string): boolean {
  try {
    const { hostname } = new URL(medProtokoll(ra));
    return hostname.includes(".") && !hostname.endsWith(".");
  } catch {
    return false;
  }
}

/** "41101" blir "411 01". Allt annat lämnas, så att felet syns. */
export function formateraPostnummer(ra: string): string {
  const siffror = ra.replace(/\s/g, "");
  return /^\d{5}$/.test(siffror) ? `${siffror.slice(0, 3)} ${siffror.slice(3)}` : ra.trim();
}

/** Organisationsnumret när fältet lämnas: formaterat om det håller, annars felet. */
export function orgnrVidBlur(ra: string): { varde: string; fel: Text | null } {
  if (!ra.trim()) return { varde: ra, fel: null };
  const fel = orgnrFel(ra);
  return fel ? { varde: ra, fel: orgnrBesked(fel) } : { varde: formateraOrgnr(ra), fel: null };
}

const HELTAL = /^\d*$/;
const EPOST = /^[^\s@]+@[^\s@]+\.[^\s@]+$/;

/**
 * Alla fel i ett steg på en gång (SK-111). Testarbetsytan hoppar över
 * organisationsnumret och faktureringsadressen (SK-112). Målgruppen är valfri utom
 * att antalen ska vara heltal och minst inte större än högst (SK-115). Sista steget
 * prövar villkorsrutan som de andra stegen prövar sina fält (SK-184).
 */
export function valideraSteg(steg: number, v: Onboardingvarden): Partial<Record<Onboardingfalt, Text>> {
  const fel: Partial<Record<Onboardingfalt, Text>> = {};
  if (steg === 0) {
    if (v.foretag.trim().length < 2) fel.foretag = ONBOARDINGTEXT.felForetag;
    if (!v.webbplats.trim()) fel.webbplats = ONBOARDINGTEXT.felWebbplats;
    else if (!arWebbadress(v.webbplats)) fel.webbplats = ONBOARDINGTEXT.felWebbadress;
    const orgFel = v.testkund ? null : orgnrFel(v.orgnr);
    if (orgFel) fel.orgnr = orgnrBesked(orgFel);
    if (!v.produkt.trim()) fel.produkt = ONBOARDINGTEXT.felProdukt;
    if (!v.testkund) {
      if (!v.faktGata.trim()) fel.faktGata = ONBOARDINGTEXT.felGata;
      if (!/^\d{5}$/.test(v.faktPostnr.replace(/\s/g, ""))) fel.faktPostnr = ONBOARDINGTEXT.felPostnummer;
      if (!v.faktOrt.trim()) fel.faktOrt = ONBOARDINGTEXT.felOrt;
    }
  }
  if (steg === 1 && !(BRANSCHER as readonly string[]).includes(v.bransch)) fel.bransch = ONBOARDINGTEXT.felBransch;
  if (steg === 2) {
    if (!v.kontaktNamn.trim()) fel.kontaktNamn = ONBOARDINGTEXT.felKontaktNamn;
    if (!EPOST.test(v.kontaktMejl.trim())) fel.kontaktMejl = ONBOARDINGTEXT.felKontaktMejl;
  }
  if (steg === 3) {
    const min = v.anstMin.trim();
    const max = v.anstMax.trim();
    if (!HELTAL.test(min)) fel.anstMin = ONBOARDINGTEXT.felHeltal;
    if (!HELTAL.test(max)) fel.anstMax = ONBOARDINGTEXT.felHeltal;
    if (!fel.anstMin && !fel.anstMax && min && max && Number(min) > Number(max)) fel.anstMax = ONBOARDINGTEXT.felMinMax;
  }
  if (steg === SISTA_STEGET && !v.villkor) fel.villkor = ONBOARDINGTEXT.felVillkor;
  return fel;
}

/**
 * Det som skickas, i den form `saveBusinessContext` tar emot (`OnboardingInput` i
 * lib/actions/onboarding.ts). Typen upprepas här så att filen förblir ren logik;
 * vid växlingen ges serveråtgärden direkt som komponentens `spara`, och
 * typkontrollen säger till om formerna glider isär.
 */
export type Onboardingsvar = {
  foretag: string;
  orgnr: string;
  webbplats: string;
  produkt: string;
  fokus: string;
  erbjudanden?: string;
  rost?: string;
  malgrupp?: { branscher: string; orter: string; undvik: string; roller: string; anstalldaMin: string; anstalldaMax: string };
  bransch: string;
  kontaktNamn: string;
  kontaktRoll?: string;
  kontaktMejl: string;
  kontaktTelefon?: string;
  paket?: string;
  testkund?: boolean;
  notiser?: boolean;
  villkorGodkanda?: boolean;
  faktureringsadress?: { gata: string; postnummer: string; ort: string } | null;
};

/** Värdena som de skickas, i ett enda anrop (SK-120 till SK-127). */
export function inskickning(v: Onboardingvarden): Onboardingsvar {
  return {
    foretag: v.foretag,
    orgnr: v.testkund ? "" : v.orgnr,
    webbplats: v.webbplats,
    produkt: v.produkt,
    fokus: v.fokus,
    erbjudanden: v.erbjudanden,
    rost: v.rost,
    malgrupp: {
      branscher: v.branscher,
      orter: v.orter,
      undvik: v.undvik,
      roller: v.roller,
      anstalldaMin: v.anstMin,
      anstalldaMax: v.anstMax
    },
    bransch: v.bransch,
    kontaktNamn: v.kontaktNamn,
    kontaktRoll: v.kontaktRoll,
    kontaktMejl: v.kontaktMejl,
    kontaktTelefon: v.kontaktTelefon,
    paket: v.paket,
    testkund: v.testkund,
    notiser: v.notiser,
    villkorGodkanda: v.villkor,
    faktureringsadress: v.testkund ? null : { gata: v.faktGata, postnummer: v.faktPostnr, ort: v.faktOrt }
  };
}
