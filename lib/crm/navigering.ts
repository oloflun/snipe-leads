/**
 * Snajp CRM:s navigering som ett register (docs/crm/MIGRERING-FUNKTIONSLISTA.md
 * § Navigeringen i det nya gränssnittet, DESIGN-CRM.md § Skalet).
 *
 * Sidofältet visar huvudkategorier (Kunder, Leads, Support, Data ...). Ett tryck
 * på en kategori byter sidofältets innehåll mot kategorins poster (Antons
 * beställning 2026-11-28). Översikt, Inställningar och Till arbetsytan står fast.
 *
 * Sidofältet, kommandopaletten, strandningsskyddet och notisräknaren läser alla
 * härifrån, så att en ny vy läggs till på ETT ställe: steget som bygger vyn lägger
 * dess post här (eller slår om `byggd` till sant). Bara poster som gör något visas:
 * en post med `byggd: false` står i registret men syns ingenstans, och en kategori
 * utan synlig post syns inte heller.
 *
 * Vem som ser en post (`produkt`, `tillagg`, `roll`) är en ritregel, inte en
 * grind. Grindarna sitter i servern och i proxyn (Sekretess punkt 5 till 8).
 */
import { Database, Headset, LayoutDashboard, Package, Receipt, ScrollText, ShieldCheck, Sparkles, Users, type LucideIcon } from "lucide-react";
import { OBJEKT, type Objekt, type Ton } from "@/components/crm/app/kit";
import type { AddonKey } from "@/lib/addons";
import type { Localized } from "@/lib/i18n";
import type { ProductKey } from "@/lib/routes";

/** Sidofältets huvudkategorier, i den ordning de står. */
export type Kategori = "kunder" | "leads" | "kundtjanst" | "kvitton" | "data" | "plattform";

export const KATEGORIER: { nyckel: Kategori; namn: Localized; ikon: LucideIcon; ton: Ton }[] = [
  { nyckel: "kunder", namn: { sv: "Kunder", en: "Customers" }, ikon: Users, ton: "bla" },
  { nyckel: "leads", namn: { sv: "Leads", en: "Leads" }, ikon: OBJEKT.leads.ikon, ton: "ockra" },
  { nyckel: "kundtjanst", namn: { sv: "Support", en: "Support" }, ikon: Headset, ton: "mossa" },
  { nyckel: "kvitton", namn: { sv: "Kvitton", en: "Receipts" }, ikon: Receipt, ton: "mineral" },
  { nyckel: "data", namn: { sv: "Data", en: "Data" }, ikon: Database, ton: "sigill" },
  { nyckel: "plattform", namn: { sv: "Plattform", en: "Platform" }, ikon: ShieldCheck, ton: "mineral" }
];

/**
 * Talen som kan stå på en menypost. Skalet räknar dem (Notiser.tsx): olästa notiser, samtal att ringa i dag,
 * överlämnade samtal som väntar på svar och det som väntar i Att göra (`attgora`, räknas bara när posten står i menyn).
 */
export type Raknare = "leadsnotiser" | "ringidag" | "overlamnade" | "attgora";

export type Navpost = {
  /** Postens nyckel, samma som vägen under `/crm`: `bolag`, `iris/leads`. */
  nyckel: string;
  /** Kategorin posten står i. Saknas för de fasta posterna (Översikt). */
  kategori?: Kategori;
  /** Namnet i kommandopaletten och i sidhuvudet. */
  namn: Localized;
  /** Kortare namn i sidofältet, där kategorin redan står ovanför ("Översikt" under Leads). */
  kortnamn?: Localized;
  ikon: LucideIcon;
  ton: Ton;
  /** Syns bara när arbetsytan har produkten (`products` i DashboardState). */
  produkt?: ProductKey;
  /** Syns bara när arbetsytan har tillägget (`addons`). */
  tillagg?: AddonKey;
  /** Syns bara för plattformsadmin. */
  roll?: "plattformsadmin";
  /** Falskt tills steget som bygger vyn slår på den. En post som inte gör något visas aldrig. */
  byggd: boolean;
  /** Ett tal på posten (ockra, som `crm-railtal`). */
  raknare?: Raknare;
  /**
   * Falskt för en vy som inte står i sidofältet men nås med sin adress och i
   * kommandopaletten, som dagens förhandsvyer utanför menyn (OV-100). Saknas: i menyn.
   */
  iMenyn?: boolean;
};

/** De vyer som har ett objekt i verktygslådan (kit.tsx: OBJEKT), med namn, ikon och ton därifrån. */
function fran(objekt: Objekt, kategori?: Kategori, extra?: Partial<Navpost>): Navpost {
  const o = OBJEKT[objekt];
  return { nyckel: objekt, kategori, namn: o.namn, ikon: o.ikon, ton: o.ton, byggd: true, ...extra };
}

const OVERSIKT_KORT: Localized = { sv: "Översikt", en: "Overview" };

export const NAVPOSTER: Navpost[] = [
  fran("oversikt"),
  // Steg 5.10: Att göra, kön över det som väntar på ett beslut (components/crm/app/AttGoraVy.tsx).
  // Var den står i sidofältet avgör Anton: tills dess utanför menyn, som Lärande, och nådd med
  // adressen, i kommandopaletten och från översiktens kort Väntar på dig. Räknaren är byggd
  // (`attgora`, Notiser.tsx) och hämtar först när posten står i menyn. ANTON: ta bort
  // `iMenyn: false` här för att lägga posten under Översikt (ge den `kategori` för en kategori).
  // Det kostar: med posten i menyn hämtar skalet varje minut ALLA köer på varje sida
  // (attGoraKoer.ts: useAttGoraRaknare), alltså `/leads/queue` (som skriver vid läsning:
  // leads.py rättar hälsning och signatur i de lagrade utkasten), tre inkorgslistor och,
  // med `bookkeeping`, ett års kvitton. Räknaren bör därför få en lätt räkneändpunkt i
  // backenden (bara antalen per kö) innan posten läggs i menyn.
  fran("attgora", undefined, { nyckel: "att-gora", iMenyn: false, raknare: "attgora" }),
  // Kunder: registret och arbetet med det. Kunder och Data är tillägget Snajp CRM
  // (steg 6.1, UI-16, funktionslistan "alla med CRM-tillägget"): bara de sju posterna
  // grindas på det, och vyerna visar själva helsidan när det saknas (KraverTillagg).
  fran("bolag", "kunder", { tillagg: "crm" }),
  fran("personer", "kunder", { tillagg: "crm" }),
  fran("affarer", "kunder", { tillagg: "crm" }),
  fran("uppgifter", "kunder", { tillagg: "crm" }),
  // Leads (produkten Leads). Översikten (steg 4.11) leder kategorin.
  {
    nyckel: "iris",
    kategori: "leads",
    namn: { sv: "Leads-översikt", en: "Leads overview" },
    kortnamn: OVERSIKT_KORT,
    ikon: LayoutDashboard,
    ton: "ockra",
    produkt: "leads",
    byggd: true
  },
  // Steg 4.2: Iris leads som lista och panel (components/crm/app/iris/LeadsVy.tsx).
  fran("leads", "leads", { nyckel: "iris/leads", produkt: "leads" }),
  // Steg 4.6: Iris konversationer, tråd- och inkorgsvyn (components/crm/app/iris/KonversationerVy.tsx).
  // Räknaren för olästa notiser står här, som på dagens flik Konversationer (LR-004), och därmed på kategorin.
  fran("konversationer", "leads", { nyckel: "iris/konversationer", produkt: "leads", raknare: "leadsnotiser" }),
  // Steg 4.8: Iris samtal, återkopplingen och ringlistan (components/crm/app/iris/SamtalVy.tsx), med räknaren "ring i dag".
  fran("samtal", "leads", { nyckel: "iris/samtal", produkt: "leads", raknare: "ringidag" }),
  // Steg 4.3: Iris utkast, att granska, skickas snart och skickat (components/crm/app/iris/UtkastVy.tsx).
  fran("utkast", "leads", { nyckel: "iris/utkast", produkt: "leads" }),
  // Steg 4.7: Iris uppföljningar, väntar på ditt ja, nästa uppföljning och skickade (components/crm/app/iris/UppfoljningarVy.tsx).
  fran("uppfoljningar", "leads", { nyckel: "iris/uppfoljningar", produkt: "leads" }),
  // Steg 4.4: Iris körningar med förlopp, körningens sida och Kör Iris (components/crm/app/iris/KorningarVy.tsx).
  fran("korningar", "leads", { nyckel: "iris/korningar", produkt: "leads" }),
  // Steg 4.9: Iris listor, import i steg, säljlistan och befintliga kunder (components/crm/app/iris/ListorVy.tsx).
  // Ingen grind på tillägget leadlists: kundlistan (befintliga kunder) gäller Iris också och finns utan det (LK-147).
  fran("listor", "leads", { nyckel: "iris/listor", produkt: "leads" }),
  // Steg 4.10: Iris kampanjer och erbjudanden, två vyer av samma sida (components/crm/app/iris/KampanjerVy.tsx).
  fran("kampanjer", "leads", { nyckel: "iris/kampanjer", produkt: "leads" }),
  // Support (produkten Support). Översikten först, sedan ärendena (steg 5.7).
  {
    nyckel: "kundtjanst",
    kategori: "kundtjanst",
    namn: { sv: "Support-översikt", en: "Support overview" },
    kortnamn: OVERSIKT_KORT,
    ikon: LayoutDashboard,
    ton: "mossa",
    produkt: "support",
    byggd: true
  },
  // Steg 5.7: ärendena, med vyerna Ärenden, Testmail och Dolda (components/crm/app/kundtjanst/ArendenVy.tsx).
  fran("arenden", "kundtjanst", { nyckel: "kundtjanst/arenden", produkt: "support" }),
  // Steg 5.8: testchatten, agenten mot arbetsytans egen kunskapsbas (components/crm/app/kundtjanst/TestchattVy.tsx).
  // Syns för läsrollen också: vyn visar då att den bara kan läsas, i stället för att posten försvinner (SU-200).
  fran("testchatt", "kundtjanst", { nyckel: "kundtjanst/testchatt", produkt: "support" }),
  // Steg 5.9: samtalen supportagenten lämnat över till en människa (components/crm/app/kundtjanst/OverlamnadeVy.tsx),
  // med räknaren för samtal där kunden väntar på svar.
  fran("overlamnade", "kundtjanst", { nyckel: "kundtjanst/overlamnade", produkt: "support", raknare: "overlamnade" }),
  // Steg 5.11: Lärande, agenternas förslag att godkänna eller avfärda (components/crm/app/LarandeVy.tsx).
  // Som i dag (OV-080, OV-100): utanför menyn, för alla inloggade och utan produktgrind (båda agenterna
  // föreslår). Den nås med adressen, från supportöversiktens luckor och i kommandopaletten.
  fran("larande", undefined, { iMenyn: false }),
  // Steg 5.13: Kvitton (produkten `bookkeeping`). Vilande sedan 2026-10-17 (lib/routes.ts: VILANDE_PRODUKTER):
  // bara plattformsadmin, och bara i en arbetsyta med produkten (KV-01, AD-004, AD-139). Grinden sitter i
  // servern (app/crm/kvitton/layout.tsx) och i kvittoproxyn; att posterna döljs är hövlighet.
  {
    nyckel: "kvitton",
    kategori: "kvitton",
    namn: { sv: "Kvitto-översikt", en: "Receipts overview" },
    kortnamn: OVERSIKT_KORT,
    ikon: LayoutDashboard,
    ton: "mineral",
    produkt: "bookkeeping",
    roll: "plattformsadmin",
    byggd: true
  },
  fran("kvitton", "kvitton", { nyckel: "kvitton/underlag", produkt: "bookkeeping", roll: "plattformsadmin" }),
  {
    nyckel: "kvitton/assistenten",
    kategori: "kvitton",
    namn: { sv: "Kvitto-assistenten", en: "Receipt assistant" },
    kortnamn: { sv: "Assistenten", en: "Assistant" },
    ikon: Sparkles,
    ton: "ockra",
    produkt: "bookkeeping",
    roll: "plattformsadmin",
    byggd: true
  },
  fran("synk", "data", { tillagg: "crm" }),
  fran("sparrar", "data", { tillagg: "crm" }),
  fran("utvecklare", "data", { tillagg: "crm" }),
  // Steg 5.14: Plattform, bara plattformsadmin och aldrig i demovyn (AD-001, AD-002, AD-017).
  // Admin-översikten leder kategorin (components/crm/app/admin/AdminOversiktVy.tsx). Grinden
  // sitter i servern (app/crm/admin/layout.tsx: getPlatformAdmin); att posten döljs är hövlighet.
  {
    nyckel: "admin",
    kategori: "plattform",
    namn: { sv: "Admin-översikt", en: "Admin overview" },
    kortnamn: OVERSIKT_KORT,
    ikon: LayoutDashboard,
    ton: "mineral",
    roll: "plattformsadmin",
    byggd: true
  },
  // Steg 5.15: Kunder, alla registrerade kunder och kundens sida med fyra flikar
  // (components/crm/app/admin/kunder/KunderVy.tsx, KundVy.tsx). Bolagets ikon och ton, som sidhuvudet.
  fran("bolag", "plattform", { nyckel: "admin/kunder", namn: { sv: "Kunder", en: "Customers" }, roll: "plattformsadmin" }),
  // Steg 5.16: Paket och avtal (components/crm/app/admin/paket/AdminPaketVy.tsx) och Loggen med
  // stegspåret (components/crm/app/admin/logg/AdminLoggVy.tsx, KorningsparVy.tsx).
  { nyckel: "admin/paket", kategori: "plattform", namn: { sv: "Paket och avtal", en: "Plans and contracts" }, kortnamn: { sv: "Paket", en: "Plans" }, ikon: Package, ton: "ockra", roll: "plattformsadmin", byggd: true },
  { nyckel: "admin/logg", kategori: "plattform", namn: { sv: "Logg", en: "Log" }, ikon: ScrollText, ton: "sigill", roll: "plattformsadmin", byggd: true }
];

/** Det skalet vet om den som tittar: samma fält som `useDashboard()`. */
export type Navlage = {
  products: readonly ProductKey[];
  addons: readonly AddonKey[];
  isPlatformAdmin: boolean;
  /**
   * Når arbetsytan tillägget Snajp CRM, enligt backenden (Tillagg.tsx: `useTillgang`).
   * Provperioden ger tillgång utan att tillägget står i `addons`, så backendens besked
   * går före. Saknas fältet avgör `addons`.
   */
  crm?: boolean;
  /**
   * Adminens läge (`vy` i DashboardState). I demovyn är adminen en kund bland andra:
   * plattformens poster syns inte (AD-007, AD-017), som i dagens app.
   */
  vy?: string;
};

/** Får den som tittar se posten, bortsett från om den är byggd. */
export function narbar(post: Navpost, lage: Navlage): boolean {
  if (post.produkt && !lage.products.includes(post.produkt)) return false;
  if (post.tillagg === "crm" && lage.crm !== undefined) {
    if (!lage.crm) return false;
  } else if (post.tillagg && !lage.addons.includes(post.tillagg)) return false;
  if (post.roll === "plattformsadmin" && (!lage.isPlatformAdmin || lage.vy === "demo")) return false;
  return true;
}

/** Posterna som syns för den som tittar, i registrets ordning. */
export function synligaPoster(lage: Navlage): Navpost[] {
  return NAVPOSTER.filter((p) => p.byggd && narbar(p, lage));
}

/** Posterna sidofältet visar: de synliga, utom de som står utanför menyn (`iMenyn: false`). */
const iMenyn = (p: Navpost) => p.iMenyn !== false;

/** De fasta posterna överst (Översikt). */
export function fastaPoster(lage: Navlage): Navpost[] {
  return synligaPoster(lage).filter((p) => !p.kategori && iMenyn(p));
}

export type SynligKategori = (typeof KATEGORIER)[number] & { poster: Navpost[] };

/** Kategorierna med sina synliga poster. En kategori utan synlig post är borta. */
export function synligaKategorier(lage: Navlage): SynligKategori[] {
  const poster = synligaPoster(lage).filter(iMenyn);
  return KATEGORIER.map((k) => ({ ...k, poster: poster.filter((p) => p.kategori === k.nyckel) })).filter((k) => k.poster.length > 0);
}

/** Vägen under roten, utan roten och utan snedstreck i ändarna: `/crm/iris/leads` blir `iris/leads`. */
export function vagUnder(vag: string, bas: string): string {
  if (!vag.startsWith(bas)) return "";
  return vag.slice(bas.length).replace(/^\/+|\/+$/g, "");
}

/**
 * Posten adressen hör till: den längsta nyckeln som adressen börjar med, så att
 * `iris/leads/42` hör till `iris/leads` och `iris` till Leads-översikten. Roten
 * är översikten.
 */
export function postForVag(vag: string, bas: string): Navpost | undefined {
  const under = vagUnder(vag, bas) || "oversikt";
  let bast: Navpost | undefined;
  for (const p of NAVPOSTER) {
    if ((under === p.nyckel || under.startsWith(`${p.nyckel}/`)) && (!bast || p.nyckel.length > bast.nyckel.length)) bast = p;
  }
  return bast;
}

/** En post ur registret på nyckeln, byggd eller inte. */
export const navpost = (nyckel: string) => NAVPOSTER.find((p) => p.nyckel === nyckel);
