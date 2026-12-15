/**
 * Funktionsgrafen: Snajp CRM:s funktioner på användarens språk, utan kod (planen
 * docs/crm/plan-2026-12-04/PLAN-STORA-DELAR.md, del J2 steg 7 och 8, och
 * underlag-4-hjalpagenten-och-kodgrafen.md § 3.2 nivå 1).
 *
 * Grafen byggs ur en VITLISTA av källor, och bara ur dem:
 *
 *  - vyerna och kategorierna (lib/crm/vyregister.ts: NAVDATA, KATEGORIDATA),
 *  - inställningarnas sektioner (lib/crm/vyregister.ts: SEKTIONSDATA, INSTALLNINGSGRUPPER),
 *  - felkoderna i klartext (lib/crm/felkoder.ts), med testlägets koder,
 *  - omdirigeringarna från de gamla adresserna (lib/crm/omdirigering.ts),
 *  - tilläggen (lib/addons.ts: namnet och vad kunden får),
 *  - paketens namn och innehåll (lib/pricing.ts), aldrig beloppen.
 *
 * Varje nod har namnet kunden ser, var den finns, vad den kräver, vem som ser den och
 * vilka koder den kan ge. Inga filnamn, inga ändpunkter, inga belopp. Hjälpens artiklar
 * byggs mot grafen (snajp-support/app/tenants/hjalp_funktionsgraf.py), som läser den
 * incheckade filen snajp-support/app/tenants/funktionsgraf.json.
 *
 * Sedan fas 7 i planen för den autonoma supportagenten (underlagets Ä17 och Ä21) bär grafen
 * också vägarna och talen:
 *
 *  - `vagar` på varje plats: varje klick från det första, med exakt de ord som står på
 *    skärmen, i fyra lägen (`LAGEN`): kunden vid en dator, plattformsadminen i sin egen
 *    arbetsyta, plattformsadminen i ett kundbesök, och kunden på en telefon. Vägarna räknas
 *    här med samma regler som sidofältet (lib/crm/navigering.ts, components/crm/app/CrmRam.tsx,
 *    Flikrad.tsx) och inställningarnas meny (lib/crm/installningar.ts, Installningsskal.tsx),
 *    och testet fäller när reglerna där och här går isär.
 *  - `lagen`: hur den som tittar känner igen läget, hur man kommer in och ut, och vad som skiljer.
 *  - `tal`: varje nyckeltal och varje tal i menyn, vad det räknar och var raderna står (lib/crm/talen.ts).
 *
 * Filen skrivs av `node scripts/funktionsgraf.mjs`, och lib/crm/funktionsgraf.test.ts
 * bygger grafen i minnet och fäller när den incheckade filen avviker.
 *
 * Ren modul: bara ren data importeras, så att skriptet och nodens testkörare läser den.
 */
import type { Localized } from "@/lib/i18n";
import { addonCatalog } from "../addons.ts";
import { PAKET, PRODUKTER_FOR_PAKET } from "../pricing.ts";
import { FALTKODER, INTE_TESTKUND_TEXT, KORNINGSFEL, ORSAKER, PROXYKODER, TESTLAGEKODER, testlagetext } from "./felkoder.ts";
import { OMDIRIGERINGAR } from "./omdirigering.ts";
import { TAL, type Tal } from "./talen.ts";
import { INSTALLNINGSGRUPPER, KATEGORIDATA, NAVDATA, SEKTIONSDATA, type Navdata, type Sektionsdata } from "./vyregister.ts";

export type Nodslag = "kategori" | "vy" | "installning" | "tillagg" | "paket" | "kod";

/**
 * Lägena en väg beskrivs i (underlagets avsnitt 5.3). `kund`: en kund vid en dator. `admin`:
 * plattformsadminen i sin egen arbetsyta. `kundbesok`: plattformsadminen i en kunds arbetsyta.
 * `mobil`: en kund på en smal skärm, där sidofältet är en meny bakom en knapp.
 */
export type Lage = "kund" | "admin" | "kundbesok" | "mobil";
export const LAGEN: readonly Lage[] = ["kund", "admin", "kundbesok", "mobil"];

/** Varje klick från det första, ett ord per steg, så som det står på skärmen. */
export type Vag = Localized[];

/** Vem som ser noden: alla med det den kräver, bara plattformsadmin, eller bara ett testkonto. */
export type Vem = "alla" | "plattformsadmin" | "testkonto";

export type Krav = {
  produkt?: string;
  /** Någon av produkterna räcker (Mejl: Leads eller Support). */
  produkter?: string[];
  tillagg?: string;
  /** Produkten ELLER tillägget räcker. */
  produktEllerTillagg?: { produkt: string; tillagg: string };
};

export type Nod = {
  id: string;
  slag: Nodslag;
  namn: Localized;
  /** Var den står för kunden, som en väg i menyn: "Leads › Utkast". */
  meny?: Localized;
  /** Sidans adress i appen. Ingen ändpunkt, bara sidan kunden ser. */
  adress?: string;
  kraver?: Krav;
  vem: Vem;
  /** Falskt för en vy som inte står i menyn men nås med adressen och i Sök eller hoppa till. */
  iMenyn?: boolean;
  /** Byggd och nåbar. En nod som inte är byggd står med för att registret har den, men får ingen artikel. */
  byggd?: boolean;
  /** Koderna vyn kan visa (nodernas id utan prefixet `kod:`). */
  koder?: string[];
  /** De gamla adresserna som leder hit. */
  gamlaAdresser?: string[];
  /** Kort text: sektionens beskrivning, tilläggets nytta, paketets beskrivning eller kodens klartext. */
  text?: Localized;
  /** Paketets innehåll, utan belopp. */
  ingar?: Localized[];
  /** Agenterna paketet ger. */
  produkter?: string[];
  /** Kodens grupp (synk, testlage eller atkomst), eller sektionens grupp i inställningarna (foretaget, iris ...). */
  grupp?: string;
  /** Tillägg som inte är lanserat för kunderna. */
  dold?: boolean;
  /**
   * Vägen dit i varje läge där platsen syns, med orden på skärmen. Ett läge saknas när
   * platsen inte syns där (Plattform för en kund, Team i ett kundbesök) eller inte går att
   * öppna (en sektion som kommer snart).
   */
  vagar?: Partial<Record<Lage, Vag>>;
  /** Rubriken som står ovanför sektionen i inställningarnas meny (Företaget, Iris, Kontot ...). Ingen knapp. */
  grupprubrik?: Localized;
  /** Andra platser vars sista ord på skärmen är detsamma: två poster som heter Kunder. */
  sammaOrd?: string[];
};

/** Ett läge: hur den som tittar känner igen det, hur man kommer in och ut, och vad som skiljer. */
export type Lagesbeskrivning = {
  id: Lage;
  namn: Localized;
  /** Vad som står överst, svaret på kontrollfrågan "Vad står överst i sidofältet just nu?". */
  kannetecken: Localized;
  text: Localized;
  /** Vägen in i läget, när det är ett läge man väljer. */
  in?: Vag;
  /** Vägen ut. */
  ut?: Vag;
  vem: Vem;
};

export type Funktionsgraf = { version: 2; noder: Nod[]; lagen: Lagesbeskrivning[]; tal: Tal[] };

const APPENS_BAS = "/dashboard";
const ADMINROT = "/admin";

const sv = (l: Localized) => l.sv;
const sti = (delar: Localized[]): Localized => ({ sv: delar.map(sv).join(" › "), en: delar.map((d) => d.en).join(" › ") });

const PLATTFORM = KATEGORIDATA.find((k) => k.nyckel === "plattform")!.namn;
const INSTALLNINGAR: Localized = { sv: "Inställningar", en: "Settings" };

/**
 * Orden på skärmen som vägarna och lägena bär utöver registrens namn, var och en läst i sin
 * källa. lib/crm/funktionsgraf.test.ts fäller när källan säger något annat.
 */
export const SKARMORD = {
  /** Arbetsytans egen översikt i plattformsadminens meny (navigering.ts: ARBETSYTAN_KORT). */
  arbetsytan: { sv: "Arbetsytan", en: "Workspace" },
  /** Posten i sidofältets fot (CrmRam.tsx). */
  installningar: INSTALLNINGAR,
  /** Sökraden överst i sidofältet, och knappen i telefonens toppfält (CrmRam.tsx). */
  sok: { sv: "Sök eller hoppa till", en: "Search or jump to" },
  /** Menyknappen i telefonens toppfält: Astryx egen text för skärmläsare (locales, mobileNav.toggle.open). */
  oppnaNavigering: { sv: "Öppna navigering", en: "Open navigation" },
  /** Arbetsytemenyn, som öppnas med arbetsytans namn överst i sidofältet (Arbetsytemeny.tsx). */
  bytKund: { sv: "Byt kund", en: "Switch customer" },
  admin: { sv: "Admin", en: "Admin" },
  /** Banderollen överst i ett kundbesök (Banderoll.tsx). */
  duTestarSom: { sv: "Du testar som", en: "You are testing as" },
  avslutaBesoket: { sv: "Avsluta besöket", en: "End the visit" },
  /** Knappen med ord på kundens egen sida under Plattform › Kunder (admin/kunder/OppnaKund.tsx, KundVy.tsx). */
  oppna: { sv: "Öppna", en: "Open" },
  /** Ögat på kundens rad i listan under Plattform › Kunder: verktygstipset före kundens namn (OppnaKund.tsx). */
  oppnaArbetsytanFor: { sv: "Öppna arbetsytan för", en: "Open the workspace for" }
} as const satisfies Record<string, Localized>;

/** Lägena där plattformens poster syns: plattformsadmin utanför demovyn (navigering.ts: narbar). */
const PLATTFORMSLAGE: Record<Lage, boolean> = { kund: false, admin: true, kundbesok: true, mobil: false };

const etikett = (d: Navdata): Localized => d.kortnamn ?? d.namn;

/**
 * Vägen till en vy genom sidofältet, så som skalet ritar det (CrmRam.tsx, navigering.ts):
 * de fasta posterna överst med sitt kortnamn, en kategori och sedan dess post, en flik under
 * sin menypost (Flikrad.tsx), och en vy utanför menyn genom Sök eller hoppa till.
 * För plattformsadmin är den fasta Översikt Admin-översikten, och arbetsytans egen översikt
 * heter Arbetsytan. På telefonen öppnas menyn först med menyknappen.
 */
function vyvag(d: Navdata, lage: Lage): Vag | undefined {
  if (!d.byggd) return undefined;
  if (d.roll === "plattformsadmin" && !PLATTFORMSLAGE[lage]) return undefined;
  let vag: Vag;
  if (d.iMenyn === false && !d.under) {
    // Kommandopaletten: sökraden i sidofältet, eller knappen i telefonens toppfält.
    return [SKARMORD.sok, d.namn];
  }
  if (!d.kategori) {
    vag = [PLATTFORMSLAGE[lage] && d.nyckel === "oversikt" ? SKARMORD.arbetsytan : etikett(d)];
  } else {
    const kategori = KATEGORIDATA.find((k) => k.nyckel === d.kategori)!.namn;
    const huvud = d.under ? NAVDATA.find((p) => p.nyckel === d.under) : undefined;
    vag = huvud ? [kategori, etikett(huvud), d.fliknamn ?? etikett(d)] : [kategori, etikett(d)];
  }
  return lage === "mobil" ? [SKARMORD.oppnaNavigering, ...vag] : vag;
}

function kategorivag(k: (typeof KATEGORIDATA)[number], lage: Lage): Vag | undefined {
  // En kategori syns när en av dess poster syns i menyn (navigering.ts: synligaKategorier).
  if (!NAVDATA.some((p) => p.kategori === k.nyckel && p.iMenyn !== false && vyvag(p, lage))) return undefined;
  return lage === "mobil" ? [SKARMORD.oppnaNavigering, k.namn] : [k.namn];
}

/**
 * Vägen till en sektion i inställningarna: posten Inställningar i sidofältets fot, och sektionen
 * i sidans egen meny (Installningsskal.tsx), där en underflik står under sin förälder. På telefonen
 * väljs sektionen i listan överst på sidan, där en underflik heter "Mejl › Signatur".
 * Vem som ser sektionen följer menyns regel (installningar.ts: sektionSynlig) för en ägare, för
 * plattformsadmin i sin egen arbetsyta och i ett kundbesök.
 */
function installningsvag(s: Sektionsdata, lage: Lage): Vag | undefined {
  if (!s.byggd || s.kommerSnart) return undefined;
  if (s.adminOnly && lage !== "admin") return undefined;
  if (s.doldIDemo && lage === "kundbesok") return undefined;
  if (s.barTestkund && lage === "admin") return undefined;
  const foralder = s.forelder ? SEKTIONSDATA.find((f) => f.nyckel === s.forelder) : undefined;
  if (lage === "mobil") return [SKARMORD.oppnaNavigering, INSTALLNINGAR, foralder ? sti([foralder.namn, s.namn]) : s.namn];
  return [INSTALLNINGAR, ...(foralder ? [foralder.namn] : []), s.namn];
}

function vagarFor(vag: (lage: Lage) => Vag | undefined): Partial<Record<Lage, Vag>> | undefined {
  const ut: Partial<Record<Lage, Vag>> = {};
  for (const lage of LAGEN) {
    const v = vag(lage);
    if (v) ut[lage] = v;
  }
  return Object.keys(ut).length ? ut : undefined;
}

/**
 * Lägena, med orden på skärmen. Kännetecknet är svaret på kontrollfrågan "Vad står överst i
 * sidofältet just nu?" (underlagets Ä17): det skiljer lägena åt innan en väg beskrivs.
 */
function lagen(): Lagesbeskrivning[] {
  const oversikt = OBJEKTNAMN_OVERSIKT;
  const s = SKARMORD;
  return [
    {
      id: "kund",
      namn: { sv: "Kunden vid en dator", en: "The customer at a computer" },
      kannetecken: {
        sv: `Överst i sidofältet står arbetsytans namn och ${s.sok.sv}, och under dem ${oversikt.sv} och Att göra.`,
        en: `At the top of the sidebar are the workspace's name and ${s.sok.en}, and below them ${oversikt.en} and To do.`
      },
      text: {
        sv:
          `Sidofältet har två nivåer: delarna, till exempel Kunder, Leads och Support, och när du tryckt på en del, ` +
          `delens poster under en rad med delens namn och en pil tillbaka. ${oversikt.sv} och Att göra står alltid överst och ` +
          `${s.installningar.sv} längst ned. En sida som inte står i menyn nås med ${s.sok.sv}. Vilka delar som står där ` +
          "beror på vad arbetsytan har.",
        en:
          `The sidebar has two levels: the sections, for example Customers, Leads and Support, and once you tap a section, ` +
          `its items under a row with the section's name and an arrow back. ${oversikt.en} and To do are always at the top and ` +
          `${s.installningar.en} at the bottom. A page that is not in the menu is reached with ${s.sok.en}. Which sections ` +
          "are there depends on what the workspace has."
      },
      vem: "alla"
    },
    {
      id: "admin",
      namn: { sv: "Plattformsadmin i sin egen arbetsyta", en: "The platform admin in their own workspace" },
      kannetecken: {
        sv: `Överst i sidofältet står ${oversikt.sv} och direkt under den ${s.arbetsytan.sv}.`,
        en: `At the top of the sidebar is ${oversikt.en} and directly below it ${s.arbetsytan.en}.`
      },
      text: {
        sv:
          `${oversikt.sv} överst är Admin-översikten, och ${s.arbetsytan.sv} är arbetsytans egen översikt. Delen ${PLATTFORM.sv} ` +
          `står sist bland delarna, med Snajps kunder, paket och logg. Två poster heter Kunder: delen Kunder är bolagen i ` +
          `arbetsytans register, och ${PLATTFORM.sv} › Kunder är Snajps kunder. ${s.installningar.sv} › Plattformen finns bara ` +
          "i det här läget.",
        en:
          `${oversikt.en} at the top is the Admin overview, and ${s.arbetsytan.en} is the workspace's own overview. The section ` +
          `${PLATTFORM.en} is last among the sections, with Snajp's customers, plans and log. Two items are called Customers: ` +
          `the section Customers is the companies in the workspace's register, and ${PLATTFORM.en} › Customers is Snajp's ` +
          `customers. ${s.installningar.en} › Platform exists only in this mode.`
      },
      in: [{ sv: "arbetsytans namn överst i sidofältet", en: "the workspace's name at the top of the sidebar" }, s.admin],
      vem: "plattformsadmin"
    },
    {
      id: "kundbesok",
      namn: { sv: "Plattformsadmin i ett kundbesök", en: "The platform admin on a customer visit" },
      kannetecken: {
        sv: `Överst på sidan står en rad med ögat: "${s.duTestarSom.sv}" och kundens namn, med knappen ${s.avslutaBesoket.sv}. Sidofältet börjar som i adminens läge, med ${oversikt.sv} och ${s.arbetsytan.sv}.`,
        en: `At the top of the page is a row with an eye: "${s.duTestarSom.en}" and the customer's name, with the button ${s.avslutaBesoket.en}. The sidebar starts as in the admin's mode, with ${oversikt.en} and ${s.arbetsytan.en}.`
      },
      text: {
        sv:
          `Du ser kundens arbetsyta, och allt du kör där är test. Delen ${PLATTFORM.sv} står kvar i sidofältet, så adminens ` +
          `sidor går att öppna mitt i besöket: kontrollera raden överst innan du beskriver en väg. ${s.installningar.sv} › ` +
          `Plattformen och Team står inte i menyn under besöket. Ett besök startas också under ${PLATTFORM.sv} › Kunder: ` +
          `med ögat på kundens rad (${s.oppnaArbetsytanFor.sv} och kundens namn), eller med knappen ${s.oppna.sv} på kundens egen sida.`,
        en:
          `You see the customer's workspace, and everything you run there is a test. The section ${PLATTFORM.en} stays in ` +
          `the sidebar, so the admin's pages can be opened in the middle of the visit: check the row at the top before you ` +
          `describe a path. ${s.installningar.en} › Platform and Team are not in the menu during the visit. A visit can also ` +
          `be started under ${PLATTFORM.en} › Customers: with the eye on the customer's row (${s.oppnaArbetsytanFor.en} and ` +
          `the customer's name), or with the button ${s.oppna.en} on the customer's own page.`
      },
      in: [{ sv: "arbetsytans namn överst i sidofältet", en: "the workspace's name at the top of the sidebar" }, s.bytKund, { sv: "kundens namn", en: "the customer's name" }],
      ut: [s.avslutaBesoket],
      vem: "plattformsadmin"
    },
    {
      id: "mobil",
      namn: { sv: "Kunden på en telefon", en: "The customer on a phone" },
      kannetecken: {
        sv: "Det finns inget sidofält. Överst står ett fält med en knapp för sökning och menyknappen med tre streck.",
        en: "There is no sidebar. At the top is a bar with a search button and the menu button with three lines."
      },
      text: {
        sv:
          `Menyknappen (för en skärmläsare heter den ${s.oppnaNavigering.sv}) öppnar samma meny som sidofältet, med samma ` +
          `delar och poster. Sökknappen öppnar ${s.sok.sv}. I ${s.installningar.sv} väljs sektionen i listan överst på sidan ` +
          "i stället för i en meny till vänster, och en underflik står där som Mejl › Signatur.",
        en:
          `The menu button (a screen reader calls it ${s.oppnaNavigering.en}) opens the same menu as the sidebar, with the ` +
          `same sections and items. The search button opens ${s.sok.en}. In ${s.installningar.en} the section is chosen in ` +
          "the list at the top of the page instead of in a menu on the left, and a sub-tab is listed there as Email › Signature."
      },
      vem: "alla"
    }
  ];
}

const OBJEKTNAMN_OVERSIKT: Localized = NAVDATA.find((p) => p.nyckel === "oversikt")!.namn;

/** Vyns adress: adminens nycklar under /admin, resten under /dashboard (lib/crm/adress.ts). */
function vyadress(nyckel: string): string {
  if (nyckel === "admin") return ADMINROT;
  if (nyckel.startsWith("admin/")) return `${ADMINROT}/${nyckel.slice("admin/".length)}`;
  return `${APPENS_BAS}/${nyckel}`;
}

function krav(d: { produkt?: string; produkter?: readonly string[]; tillagg?: string; produktEllerTillagg?: { produkt: string; tillagg: string } }): Krav | undefined {
  const k: Krav = {};
  if (d.produkt) k.produkt = d.produkt;
  if (d.produkter?.length) k.produkter = [...d.produkter];
  if (d.tillagg) k.tillagg = d.tillagg;
  if (d.produktEllerTillagg) k.produktEllerTillagg = { ...d.produktEllerTillagg };
  return Object.keys(k).length ? k : undefined;
}

/**
 * Testlägets koder per vy: där kunden startar något som skickar, kopplar eller kör i testläge
 * (docs/crm/TESTLAGE.md § 1.2 till 1.4). Synkens koder visas i Synk.
 */
const KODER_PER_VY: Record<string, string[]> = {
  "leads/korningar": ["testlage_dagstak", "testlage_max"],
  "leads/listor": ["testlage_max"],
  "leads/utkast": ["testlage"],
  "leads/konversationer": ["testlage"],
  "leads/uppfoljningar": ["testlage"],
  "leads/kampanjer": ["testlage"],
  "support/testchatt": ["testlage_dagstak", "testlage_meddelanden"],
  "support/arenden": ["testlage"],
  synk: [...Object.keys(KORNINGSFEL), ...Object.keys(ORSAKER), ...Object.keys(FALTKODER)],
  "admin/kunder": ["inte_testkund"]
};
const KODER_PER_SEKTION: Record<string, string[]> = {
  // Inkorgarna står på sidan Mejl sedan P2: i testläget kopplas ingen brevlåda.
  mejl: ["testlage"],
  kanaler: ["testlage"],
  integrationer: ["testlage"]
};

/** De gamla adresserna som leder till en vy, utan exempelposter och sökparametrar. */
function gamlaAdresser(adress: string): string[] {
  const ut = OMDIRIGERINGAR.filter(
    (r) => r.till === adress && !r.fran.includes("?") && !/\/[a-z]-\d/.test(r.fran) && !r.crmTillagg && !r.admin
  ).map((r) => r.fran);
  return [...new Set(ut)].sort();
}

function vynod(d: Navdata): Nod {
  const kategori = KATEGORIDATA.find((k) => k.nyckel === d.kategori);
  const etikett = d.kortnamn ?? d.namn;
  // En vy som står som flik under en annan post (`under`, 2026-12-06) nås genom den: Leads › Konversationer › Samtal.
  const huvud = d.under ? NAVDATA.find((p) => p.nyckel === d.under) : undefined;
  const meny = kategori && huvud ? sti([kategori.namn, huvud.kortnamn ?? huvud.namn, d.fliknamn ?? etikett]) : kategori ? sti([kategori.namn, etikett]) : d.roll === "plattformsadmin" ? sti([PLATTFORM, d.namn]) : d.namn;
  const adress = vyadress(d.nyckel);
  const nod: Nod = {
    id: `vy:${d.nyckel}`,
    slag: "vy",
    namn: d.namn,
    meny,
    adress,
    vem: d.roll === "plattformsadmin" ? "plattformsadmin" : "alla",
    iMenyn: d.iMenyn !== false,
    byggd: d.byggd
  };
  const k = krav(d);
  if (k) nod.kraver = k;
  if (KODER_PER_VY[d.nyckel]) nod.koder = KODER_PER_VY[d.nyckel];
  const gamla = gamlaAdresser(adress);
  if (gamla.length) nod.gamlaAdresser = gamla;
  const vagar = vagarFor((lage) => vyvag(d, lage));
  if (vagar) nod.vagar = vagar;
  return nod;
}

function kategorinod(k: (typeof KATEGORIDATA)[number]): Nod {
  const poster = NAVDATA.filter((p) => p.kategori === k.nyckel && p.byggd);
  const nod: Nod = {
    id: `kategori:${k.nyckel}`,
    slag: "kategori",
    namn: k.namn,
    meny: k.namn,
    // En kategori vars alla poster bara syns för plattformsadmin (Plattform, och Kvitton som vilar) är adminens.
    vem: poster.length > 0 && poster.every((p) => p.roll === "plattformsadmin") ? "plattformsadmin" : "alla"
  };
  const vagar = vagarFor((lage) => kategorivag(k, lage));
  if (vagar) nod.vagar = vagar;
  return nod;
}

function sektionsnod(s: Sektionsdata): Nod {
  const grupp = INSTALLNINGSGRUPPER.find((g) => g.nyckel === s.grupp)!;
  // Företagets sektioner står direkt under Inställningar i hjälpens sidnamn (Företaget, Vad ni säljer ...).
  // En underflik står efter föräldern: Inställningar › Mejl › Signatur.
  const foralder = s.forelder ? SEKTIONSDATA.find((f) => f.nyckel === s.forelder) : undefined;
  const namn = foralder ? [foralder.namn, s.namn] : [s.namn];
  const meny = s.grupp === "foretaget" ? sti([INSTALLNINGAR, ...namn]) : sti([INSTALLNINGAR, grupp.namn, ...namn]);
  const nod: Nod = {
    id: `installning:${s.nyckel}`,
    slag: "installning",
    namn: s.namn,
    meny,
    adress: `${APPENS_BAS}/installningar/${s.nyckel}`,
    vem: s.adminOnly ? "plattformsadmin" : s.barTestkund ? "testkonto" : "alla",
    byggd: s.byggd,
    grupp: s.grupp
  };
  const k = krav(s);
  if (k) nod.kraver = k;
  if (s.beskrivning) nod.text = s.beskrivning;
  if (KODER_PER_SEKTION[s.nyckel]) nod.koder = KODER_PER_SEKTION[s.nyckel];
  nod.grupprubrik = grupp.namn;
  const vagar = vagarFor((lage) => installningsvag(s, lage));
  if (vagar) nod.vagar = vagar;
  return nod;
}

function kodnoder(): Nod[] {
  const noder: Nod[] = [];
  for (const kod of TESTLAGEKODER) {
    const text = kod === "inte_testkund" ? INTE_TESTKUND_TEXT : testlagetext({ kod })!;
    noder.push({ id: `kod:${kod}`, slag: "kod", namn: { sv: kod, en: kod }, grupp: "testlage", text, vem: kod === "inte_testkund" ? "plattformsadmin" : "alla" });
  }
  for (const [kod, text] of Object.entries(PROXYKODER)) {
    noder.push({ id: `kod:${kod}`, slag: "kod", namn: { sv: kod, en: kod }, grupp: "atkomst", text, vem: "alla" });
  }
  for (const tabell of [KORNINGSFEL, ORSAKER, FALTKODER]) {
    for (const [kod, text] of Object.entries(tabell)) {
      noder.push({ id: `kod:${kod}`, slag: "kod", namn: { sv: kod, en: kod }, grupp: "synk", text, vem: "alla" });
    }
  }
  return noder;
}

/** Grafen, alltid i samma ordning: kategorier, vyer, sektioner, tillägg, paket och koder. */
export function byggFunktionsgraf(): Funktionsgraf {
  const noder: Nod[] = [
    ...KATEGORIDATA.map(kategorinod),
    ...NAVDATA.map(vynod),
    ...SEKTIONSDATA.map(sektionsnod),
    ...addonCatalog.map((a) => {
      const nod: Nod = { id: `tillagg:${a.key}`, slag: "tillagg", namn: a.name, text: a.what, vem: "alla" };
      if (a.dold) nod.dold = true;
      return nod;
    }),
    // Paketets namn, beskrivning och innehåll. Priset (prisPerManad) läses aldrig.
    ...PAKET.map(
      (p): Nod => ({
        id: `paket:${p.id}`,
        slag: "paket",
        namn: { sv: p.namn, en: p.namn },
        text: p.beskrivning,
        ingar: p.ingar,
        produkter: [...PRODUKTER_FOR_PAKET[p.id]],
        vem: "alla"
      })
    ),
    ...kodnoder()
  ];
  const sedda = new Set<string>();
  for (const nod of noder) {
    if (sedda.has(nod.id)) throw new Error(`Två noder med id ${nod.id} i funktionsgrafen.`);
    sedda.add(nod.id);
  }
  markeraSammaOrd(noder);
  for (const t of TAL) {
    if (sedda.has(t.id)) throw new Error(`Två noder med id ${t.id} i funktionsgrafen.`);
    sedda.add(t.id);
    for (const id of [t.plats, ...t.rader.map((r) => r.nod), ...(t.lank ? [t.lank] : [])]) {
      if (!noder.some((n) => n.id === id && n.vagar)) throw new Error(`Talet ${t.id} pekar på ${id}, som inte är en plats med en väg.`);
    }
  }
  return { version: 2, noder, lagen: lagen(), tal: TAL };
}

/** Sista ordet på skärmen för en plats: det i adminens läge, där flest platser syns, annars kundens. */
const slutord = (n: Nod): string | undefined => {
  const vag = n.vagar?.admin ?? n.vagar?.kund;
  return vag ? vag[vag.length - 1].sv : undefined;
};

/**
 * Platser som slutar på samma ord på skärmen (underlagets Ä17: två poster heter Kunder). Bara
 * sidofältets platser och inställningarnas sektioner, inte kommandopalettens.
 */
function markeraSammaOrd(noder: Nod[]): void {
  const platser = noder.filter((n) => n.vagar && (n.vagar.admin ?? n.vagar.kund)![0] !== SKARMORD.sok);
  for (const n of platser) {
    const ord = slutord(n);
    const andra = platser.filter((m) => m !== n && slutord(m) === ord).map((m) => m.id);
    if (andra.length) n.sammaOrd = andra;
  }
}

/** Filens innehåll, byte för byte: två blanksteg, LF och en avslutande radbrytning. */
export function funktionsgrafText(graf: Funktionsgraf = byggFunktionsgraf()): string {
  return `${JSON.stringify(graf, null, 2)}\n`;
}

/** Den incheckade filen, relativt repots rot. */
export const FUNKTIONSGRAF_FIL = "snajp-support/app/tenants/funktionsgraf.json";
