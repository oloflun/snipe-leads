/**
 * Onboardingen i CRM:ets form (steg 5.17): stegen, valideringen per steg och
 * inskickningens form, utan gränssnitt. Ren logik utan `@/`-importer, så att
 * nodens testkörare läser filen som den är (onboarding.test.ts).
 *
 * Reglerna är dagens (components/auth/OnboardingWizard.tsx). Servern
 * (lib/actions/onboarding.ts:saveBusinessContext) gör om samma kontroller och är
 * det som skyddar; det här finns för att felet ska stå vid fältet innan något
 * skickas. Inget skickas förrän sista steget, och inget sparas lokalt.
 */

import { BRANSCHER } from "../bransch.ts";
import { orgnrFel } from "../orgnr.ts";

/** Text på båda språken (samma form som `Localized` i lib/i18n.tsx). */
export type Text = { sv: string; en: string };

export type Steg = "foretag" | "bransch" | "kontakt" | "malgrupp" | "rost" | "paket";

/** Dagens sex steg, i dagens ordning (SK-110). */
export const STEG: readonly Steg[] = ["foretag", "bransch", "kontakt", "malgrupp", "rost", "paket"];

/** Stegens namn i framsteget och rubriken i steget. */
export const ONBOARDINGSTEG: readonly { steg: Steg; namn: Text; rubrik: Text }[] = [
  { steg: "foretag", namn: { sv: "Företaget", en: "Company" }, rubrik: { sv: "Berätta om företaget", en: "Tell us about the company" } },
  { steg: "bransch", namn: { sv: "Bransch", en: "Industry" }, rubrik: { sv: "Vilken bransch är ni i?", en: "Which industry are you in?" } },
  { steg: "kontakt", namn: { sv: "Kontaktperson", en: "Contact person" }, rubrik: { sv: "Vem pratar vi med hos er?", en: "Who do we talk to at your company?" } },
  { steg: "malgrupp", namn: { sv: "Målgrupp", en: "Target group" }, rubrik: { sv: "Vilka bolag vill Iris hitta?", en: "Which companies should Iris find?" } },
  { steg: "rost", namn: { sv: "Röst och ton", en: "Voice and tone" }, rubrik: { sv: "Hur ska agenterna låta?", en: "How should the agents sound?" } },
  { steg: "paket", namn: { sv: "Paket", en: "Plan" }, rubrik: { sv: "Välj era agenter", en: "Choose your agents" } }
];

export type Paketval = "support" | "leads" | "duo";

/**
 * Stegen för ett valt paket: alltid alla sex. Målgruppen står före paketet och
 * visas alltid, med bara valfria fält; utan leadsagenten används den inte. Ett steg
 * som kom och gick efter ett senare val hade gjort framsteget opålitligt (dagens
 * beslut, OnboardingWizard.tsx).
 */
export function stegForPaket(_paket: Paketval): readonly Steg[] {
  return STEG;
}

/** Allt som fylls i, som text, i dagens fält. */
export type Utkast = {
  foretag: string;
  orgnr: string;
  testkund: boolean;
  webbplats: string;
  produkt: string;
  faktGata: string;
  faktPostnr: string;
  faktOrt: string;
  bransch: string | null;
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
  paket: Paketval;
  notiser: boolean;
  villkor: boolean;
};

export type Faltnamn =
  | "foretag"
  | "orgnr"
  | "webbplats"
  | "produkt"
  | "faktGata"
  | "faktPostnr"
  | "faktOrt"
  | "kontaktNamn"
  | "kontaktMejl"
  | "anstMin"
  | "anstMax"
  | "villkor";

/**
 * Startvärdena (SK-046): kontots namn och adress i kontaktsteget, målgruppens
 * standard och röstens utkast. Duo är förvalt, notiserna på, villkoren
 * OKRYSSADE: ett förkryssat samtycke är inget samtycke.
 *
 * `vag` är valet ur adressen (lib/crm/registrering.ts): Testa först ger en
 * testarbetsyta (`testkund`). Utan val är Starta provperioden förvald (steg 7 C).
 */
export function tomtUtkast(start: {
  namn: string | null;
  epost: string | null;
  roller: readonly string[];
  anstallda: readonly [number, number];
  rost: string;
  vag?: "provperiod" | "testa" | null;
}): Utkast {
  return {
    foretag: "",
    orgnr: "",
    testkund: start.vag === "testa",
    webbplats: "",
    produkt: "",
    faktGata: "",
    faktPostnr: "",
    faktOrt: "",
    bransch: null,
    kontaktNamn: start.namn ?? "",
    kontaktRoll: "",
    kontaktMejl: start.epost ?? "",
    kontaktTelefon: "",
    branscher: "",
    orter: "",
    anstMin: String(start.anstallda[0]),
    anstMax: String(start.anstallda[1]),
    roller: start.roller.join(", "),
    undvik: "",
    fokus: "",
    erbjudanden: "",
    rost: start.rost,
    paket: "duo",
    notiser: true,
    villkor: false
  };
}

/**
 * Exemplet på organisationsnummer i fältet och i felen: ett påhittat nummer ur
 * den 5599-serie förhandsvisningen använder för sina påhittade bolag
 * (app/forhandsvisning/crm/Forhandsvisning.tsx: `bolag`), med giltig
 * kontrollsiffra, så att exemplet går att skriva av utan att få fel. Aldrig ett
 * nummer som kan höra till ett riktigt bolag.
 */
export const EXEMPEL_ORGNR = "559900-0006";

/** Exemplet dagens delade fel (lib/orgnr.ts) skriver; här byts det mot `EXEMPEL_ORGNR`. */
const DAGENS_EXEMPEL = "556824-9022";

/**
 * Villkorsrutans etikett (SK-119), ordagrant den sats användaren kryssar för.
 * Samma sats som dagens guide (components/auth/OnboardingWizard.tsx), och det
 * servern skriver in i beviskedjan (lib/actions/onboarding.ts: "användarvillkoren
 * samt informationen om distansavtalslagen och ångerrätt"). `lankar` är de delar
 * av satsen som leder till texten de nämner.
 */
export const VILLKORSSATS = {
  hel: {
    sv: "Jag godkänner användarvillkoren och har tagit del av informationen om distansavtalslagen och ångerrätt.",
    en: "I accept the terms of service and have read the information about the Distance Contracts Act and the right of withdrawal."
  },
  lankar: [
    { href: "/villkor", text: { sv: "användarvillkoren", en: "terms of service" } },
    { href: "/angerratt", text: { sv: "informationen om distansavtalslagen och ångerrätt", en: "information about the Distance Contracts Act and the right of withdrawal" } }
  ]
} satisfies { hel: Text; lankar: { href: string; text: Text }[] };

const T = {
  felForetag: { sv: "Fyll i företagets namn.", en: "Enter the company name." },
  felOrgnrTomt: { sv: "Fyll i organisationsnumret.", en: "Enter the registration number." },
  felOrgnrLangd: { sv: `Ett organisationsnummer har tio siffror. Skriv det som ${EXEMPEL_ORGNR}.`, en: `A registration number has ten digits. Write it as ${EXEMPEL_ORGNR}.` },
  felOrgnrKontroll: {
    sv: "Kontrollsiffran stämmer inte, vilket nästan alltid betyder ett skrivfel. Kontrollera numret mot en faktura eller registreringsbeviset.",
    en: "The check digit does not match, which almost always means a typo. Check the number against an invoice or the certificate of registration."
  },
  felWebbplats: { sv: "Fyll i webbplatsen. Det är den agenterna läser för att förstå er.", en: "Enter the website. It is what the agents read to understand you." },
  felWebbadress: { sv: "Adressen går inte att läsa. Skriv den som exempel.se.", en: "The address cannot be read. Write it as example.se." },
  felProdukt: { sv: "Skriv en rad om vad ni säljer. Det är det agenterna ska sälja.", en: "Write a line about what you sell. That is what the agents will sell." },
  felGata: { sv: "Fyll i gatuadressen fakturan ska till.", en: "Enter the street address for the invoice." },
  felPostnummer: { sv: "Postnumret ska ha fem siffror.", en: "The postcode must have five digits." },
  felOrt: { sv: "Fyll i orten.", en: "Enter the city." },
  felBransch: { sv: "Välj den bransch som ligger närmast. Annat funkar också.", en: "Pick the closest industry. Other works too." },
  felKontaktNamn: { sv: "Fyll i vem som är kontaktperson hos er.", en: "Enter who your contact person is." },
  felKontaktMejl: { sv: "Fyll i kontaktpersonens e-postadress.", en: "Enter the contact person's email address." },
  felHeltal: { sv: "Skriv antalet som ett heltal, eller lämna fältet tomt.", en: "Enter the number as a whole number, or leave the field empty." },
  felMinMax: { sv: "Minsta antal anställda är större än största.", en: "The minimum number of employees is larger than the maximum." },
  felVillkor: {
    sv: "Kryssa i att ni godkänner villkoren för att kunna starta gratisperioden.",
    en: "Tick the box to accept the terms so you can start the free period."
  },
  felSpara: { sv: "Kunde inte spara. Försök igen.", en: "Could not save. Try again." }
} satisfies Record<string, Text>;

/** Heltal eller tomt, samma regel som serverns tolkning. */
const HELTAL = /^\d*$/;
const EPOST = /^[^\s@]+@[^\s@]+\.[^\s@]+$/;

/** "exempel.se" blir "https://exempel.se". Samma regel som serverns. */
export function medProtokoll(ra: string): string {
  const t = ra.trim();
  if (!t) return "";
  return /^https?:\/\//i.test(t) ? t : `https://${t}`;
}

/** En adress som går att slå upp: en punkt i värdnamnet. */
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

/** lib/orgnr.ts svarar på svenska. Här får beskedet sitt engelska par. */
export function orgnrBesked(fel: string): Text {
  if (fel.startsWith("Fyll i")) return T.felOrgnrTomt;
  if (fel.startsWith("Kontrollsiffran")) return T.felOrgnrKontroll;
  // Längdfelet bär antalet siffror på svenska; engelskan säger regeln. Exemplet byts mot det påhittade.
  return { sv: fel.split(DAGENS_EXEMPEL).join(EXEMPEL_ORGNR), en: T.felOrgnrLangd.en };
}

/** Organisationsnumrets fel vid fältet, eller null. Ett tomt fält är inget fel förrän man går vidare. */
export function orgnrFaltfel(orgnr: string): Text | null {
  if (!orgnr.trim()) return null;
  const fel = orgnrFel(orgnr);
  return fel ? orgnrBesked(fel) : null;
}

/** Bolagsuppgifterna provperioden kräver: organisationsnummer och faktureringsadress. */
export type Bolagsfalt = "orgnr" | "faktGata" | "faktPostnr" | "faktOrt";

/**
 * Bolagsfältens etiketter, förklaringar och exempel. Delas av onboardingen och
 * sektionen Starta provperioden (components/crm/app/installningar/ProvperiodSektion.tsx),
 * så att samma fält har samma ord på båda ställena.
 */
export const BOLAGSFALT = {
  orgnr: {
    etikett: { sv: "Organisationsnummer", en: "Company registration number" },
    beskrivning: { sv: "Identifierar er, och krävs enligt lag i sidfoten på varje utskick.", en: "Identifies you, and is required by law in the footer of every email sent." }
  },
  faktGata: {
    etikett: { sv: "Faktureringsadress", en: "Billing address" },
    beskrivning: { sv: "Hit går fakturan. Först efter gratisperioden, alltid i efterhand.", en: "Where the invoice goes. Only after the free period, always in arrears." },
    exempel: { sv: "Exempelgatan 1", en: "Exempelgatan 1" }
  },
  faktPostnr: { etikett: { sv: "Postnummer", en: "Postcode" } },
  faktOrt: { etikett: { sv: "Ort", en: "City" }, exempel: { sv: "Exempelby", en: "Exempelby" } }
} satisfies Record<Bolagsfalt, { etikett: Text; beskrivning?: Text; exempel?: Text }>;

/** Exemplet i postnummerfältet. */
export const EXEMPEL_POSTNUMMER = "111 22";

/**
 * Bolagsfältens fel, i fältens ordning: samma regler som servern
 * (lib/actions/onboarding.ts och lib/snajp/testlage.ts: valideraProvperiod).
 */
export function bolagsfel(u: Pick<Utkast, Bolagsfalt>): Partial<Record<Bolagsfalt, Text>> {
  const falt: Partial<Record<Bolagsfalt, Text>> = {};
  const orgFel = orgnrFel(u.orgnr);
  if (orgFel) falt.orgnr = orgnrBesked(orgFel);
  if (!u.faktGata.trim()) falt.faktGata = T.felGata;
  if (!/^\d{5}$/.test(u.faktPostnr.replace(/\s/g, ""))) falt.faktPostnr = T.felPostnummer;
  if (!u.faktOrt.trim()) falt.faktOrt = T.felOrt;
  return falt;
}

/**
 * Alla fel i ett steg, i fältens ordning (det första får fokus). `allmant` är
 * ett fel som inte hör till ett fält (branschvalet). Steget går vidare när
 * båda är tomma.
 *
 * Första steget: namn, webbplats och vad ni säljer gäller båda vägarna. Valet
 * Starta provperioden kräver dessutom bolagsuppgifterna, som står under valet;
 * Testa först kräver inga (steg 7 C).
 */
export function valideraSteg(index: number, u: Utkast): { falt: Partial<Record<Faltnamn, Text>>; allmant: Text | null } {
  const falt: Partial<Record<Faltnamn, Text>> = {};
  let allmant: Text | null = null;
  const steg = STEG[index];
  if (steg === "foretag") {
    if (u.foretag.trim().length < 2) falt.foretag = T.felForetag;
    if (!u.webbplats.trim()) falt.webbplats = T.felWebbplats;
    else if (!arWebbadress(u.webbplats)) falt.webbplats = T.felWebbadress;
    if (!u.produkt.trim()) falt.produkt = T.felProdukt;
    if (!u.testkund) Object.assign(falt, bolagsfel(u));
  }
  if (steg === "bransch" && !(u.bransch && (BRANSCHER as readonly string[]).includes(u.bransch))) allmant = T.felBransch;
  if (steg === "kontakt") {
    if (!u.kontaktNamn.trim()) falt.kontaktNamn = T.felKontaktNamn;
    if (!EPOST.test(u.kontaktMejl.trim())) falt.kontaktMejl = T.felKontaktMejl;
  }
  if (steg === "malgrupp") {
    const min = u.anstMin.trim();
    const max = u.anstMax.trim();
    if (!HELTAL.test(min)) falt.anstMin = T.felHeltal;
    if (!HELTAL.test(max)) falt.anstMax = T.felHeltal;
    if (!falt.anstMin && !falt.anstMax && min && max && Number(min) > Number(max)) falt.anstMax = T.felMinMax;
  }
  if (steg === "paket" && !u.villkor) falt.villkor = T.felVillkor;
  return { falt, allmant };
}

/** Inskickningen i exakt dagens form (lib/actions/onboarding.ts: OnboardingInput). */
export type Inskickning = {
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

/** Det som skickas, byggt som dagens guide bygger det (OnboardingWizard.tsx: skickaIn). */
export function tillInskickning(u: Utkast): Inskickning {
  return {
    foretag: u.foretag,
    orgnr: u.testkund ? "" : u.orgnr,
    webbplats: u.webbplats,
    produkt: u.produkt,
    fokus: u.fokus,
    erbjudanden: u.erbjudanden,
    rost: u.rost,
    malgrupp: { branscher: u.branscher, orter: u.orter, undvik: u.undvik, roller: u.roller, anstalldaMin: u.anstMin, anstalldaMax: u.anstMax },
    bransch: u.bransch ?? "",
    kontaktNamn: u.kontaktNamn,
    kontaktRoll: u.kontaktRoll,
    kontaktMejl: u.kontaktMejl,
    kontaktTelefon: u.kontaktTelefon,
    paket: u.paket,
    testkund: u.testkund,
    notiser: u.notiser,
    villkorGodkanda: u.villkor,
    faktureringsadress: u.testkund ? null : { gata: u.faktGata, postnummer: u.faktPostnr, ort: u.faktOrt }
  };
}

/** Serverns svenska besked (SK-120, SK-121) med sitt engelska par där texten är känd. */
const SERVERTEXTER: Record<string, string> = {
  "Du måste vara inloggad.": "You must be signed in.",
  "Ditt konto saknar en arbetsyta. Kontakta support.": "Your account has no workspace. Contact support.",
  "Fyll i företagets namn.": T.felForetag.en,
  [T.felWebbplats.sv]: T.felWebbplats.en,
  "Webbadressen går inte att läsa. Skriv den som exempel.se.": "The web address cannot be read. Write it as example.se.",
  [T.felProdukt.sv]: T.felProdukt.en,
  [T.felMinMax.sv]: T.felMinMax.en,
  "Välj er bransch i listan.": "Choose your industry in the list.",
  [T.felKontaktNamn.sv]: T.felKontaktNamn.en,
  [T.felKontaktMejl.sv]: T.felKontaktMejl.en,
  [T.felVillkor.sv]: T.felVillkor.en,
  "Fyll i faktureringsadressen. Dit går fakturan efter gratisperioden.": "Enter the billing address. The invoice goes there after the free period.",
  [T.felPostnummer.sv]: T.felPostnummer.en,
  "Uppgifterna gick inte att spara just nu. Försök igen om en stund. Det du fyllt i ligger kvar.":
    "The details could not be saved right now. Try again in a while. What you filled in is still here."
};

/** Ett serverbesked på båda språken; okända (orgnr, läsrollen, okänt paket) står ordagrant i båda halvorna. */
export function onboardingsvar(varde: string): Text {
  const en = SERVERTEXTER[varde.trim()];
  return en ? { sv: varde, en } : { sv: varde, en: varde };
}

/** Felet efter en misslyckad inskickning (SK-118). */
export function onboardingfel(svar: { success: boolean; error?: string }): Text {
  return svar.error ? onboardingsvar(svar.error) : T.felSpara;
}
