/**
 * Snajp CRM:s register som ren data: vyerna i menyn och inställningarnas sektioner,
 * utan ikoner och komponenter (planen docs/crm/plan-2026-12-04/PLAN-STORA-DELAR.md,
 * del J2 steg 6).
 *
 * navigering.ts och installningar.ts läser härifrån och klär på ikoner och färger.
 * Allt annat som bara vill veta vilka vyer som finns, vad de heter och vem som ser
 * dem, läser den här filen: funktionsgrafen (lib/crm/funktionsgraf.ts,
 * scripts/funktionsgraf.mjs), som skriptet och nodens testkörare läser utan React.
 *
 * Därför får filen bara importera typer. En ny vy läggs till här, i NAVDATA, och
 * får sin ikon i navigering.ts; en ny sektion i SEKTIONSDATA och sin ikon i
 * installningar.ts. Funktionsgrafen och hjälpens artiklar följer (funktionsgraf.test.ts,
 * snajp-support/tests/test_hjalp_funktionsgraf.py).
 */
import type { AddonKey } from "@/lib/addons";
import type { Handling } from "@/lib/auth/roller";
import type { Localized } from "@/lib/i18n";
import type { ProductKey } from "@/lib/routes";

// ---------------------------------------------------------------------------
// Vyerna
// ---------------------------------------------------------------------------

/** CRM:ets vyer. Samma nycklar som adressen: `/dashboard/<vy>`. */
export type Objekt =
  | "oversikt" | "attgora" | "bolag" | "personer" | "affarer" | "uppgifter" | "kalender" | "leads" | "utkast"
  | "korningar" | "konversationer" | "uppfoljningar" | "samtal" | "listor" | "kampanjer" | "produkter" | "arenden" | "testchatt"
  | "overlamnade" | "larande" | "kvitton" | "synk" | "sparrar" | "utvecklare" | "installningar" | "paket" | "logg";

/** Vyernas namn, som verktygslådan (components/crm/app/kit.tsx: OBJEKT) och menyn visar dem. */
export const OBJEKTNAMN: Record<Objekt, Localized> = {
  oversikt: { sv: "Översikt", en: "Overview" },
  attgora: { sv: "Att göra", en: "To do" },
  bolag: { sv: "Bolag", en: "Companies" },
  personer: { sv: "Personer", en: "People" },
  affarer: { sv: "Affärer", en: "Deals" },
  uppgifter: { sv: "Uppgifter", en: "Tasks" },
  kalender: { sv: "Kalender", en: "Calendar" },
  leads: { sv: "Leads", en: "Leads" },
  utkast: { sv: "Utkast", en: "Drafts" },
  korningar: { sv: "Körningar", en: "Runs" },
  konversationer: { sv: "Konversationer", en: "Conversations" },
  uppfoljningar: { sv: "Uppföljningar", en: "Follow-ups" },
  samtal: { sv: "Samtal", en: "Calls" },
  listor: { sv: "Listor", en: "Lists" },
  kampanjer: { sv: "Kampanjer", en: "Campaigns" },
  produkter: { sv: "Produkter", en: "Products" },
  arenden: { sv: "Ärenden", en: "Cases" },
  testchatt: { sv: "Testchatt", en: "Test chat" },
  overlamnade: { sv: "Överlämnade", en: "Handed over" },
  larande: { sv: "Lärande", en: "Learning" },
  kvitton: { sv: "Kvitton", en: "Receipts" },
  synk: { sv: "Synk", en: "Sync" },
  sparrar: { sv: "Spärrar", en: "Blocks" },
  utvecklare: { sv: "Utvecklare", en: "Developers" },
  installningar: { sv: "Inställningar", en: "Settings" },
  paket: { sv: "Paket och avtal", en: "Plans and contracts" },
  logg: { sv: "Logg", en: "Log" }
};

/** Sidofältets huvudkategorier, i den ordning de står. */
export type Kategori = "kunder" | "leads" | "kundtjanst" | "kvitton" | "data" | "plattform";

export const KATEGORIDATA: { nyckel: Kategori; namn: Localized }[] = [
  { nyckel: "kunder", namn: { sv: "Kunder", en: "Customers" } },
  { nyckel: "leads", namn: { sv: "Leads", en: "Leads" } },
  { nyckel: "kundtjanst", namn: { sv: "Support", en: "Support" } },
  { nyckel: "kvitton", namn: { sv: "Kvitton", en: "Receipts" } },
  { nyckel: "data", namn: { sv: "Data", en: "Data" } },
  { nyckel: "plattform", namn: { sv: "Plattform", en: "Platform" } }
];

/**
 * Talen som kan stå på en menypost. Skalet räknar dem (Notiser.tsx): olästa notiser, samtal att ringa i dag,
 * överlämnade samtal som väntar på svar och det som väntar i Att göra (`attgora`, räknas bara när posten står i menyn
 * och bär räknaren; i dag bär den den inte, se posten nedan).
 */
export type Raknare = "leadsnotiser" | "ringidag" | "overlamnade" | "attgora";

/** En menypost utan ikon och färg. `objekt` säger vilket objekt i verktygslådan ikonen och färgen kommer ifrån. */
export type Navdata = {
  /** Postens nyckel, vägen under basen (`adress(bas, nyckel)`): `bolag`, `leads/alla`, `admin/kunder`. */
  nyckel: string;
  /** Objektet i verktygslådan posten har ikon och färg ifrån. Saknas: navigering.ts har dem för nyckeln. */
  objekt?: Objekt;
  /** Kategorin posten står i. Saknas för de fasta posterna (Översikt). */
  kategori?: Kategori;
  /** Namnet i kommandopaletten och i sidhuvudet. */
  namn: Localized;
  /** Kortare namn i sidofältet, där kategorin redan står ovanför ("Översikt" under Leads). */
  kortnamn?: Localized;
  /** Syns bara när arbetsytan har produkten (`products` i DashboardState). */
  produkt?: ProductKey;
  /** Syns bara när arbetsytan har tillägget (`addons`). */
  tillagg?: AddonKey;
  /**
   * Syns när arbetsytan har produkten ELLER tillägget (planen 2026-12-04, del H: Kalender, för den som har
   * Leads eller Snajp CRM). Används i stället för `produkt` och `tillagg`, aldrig tillsammans med dem.
   */
  produktEllerTillagg?: { produkt: ProductKey; tillagg: AddonKey };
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
  /**
   * Menyposten vyn står under som en flik (Sebbes beställning 2026-12-06): Utkast under Leads,
   * Uppföljningar och Samtal under Konversationer. Vyn står inte själv i sidofältet; sidofältet
   * markerar posten den står under, och vyerna i gruppen visar flikraden (components/crm/app/Flikrad.tsx).
   * Adressen och kommandopaletten är oförändrade.
   */
  under?: string;
  /** Flikens namn i flikraden när det skiljer sig från `namn` (Konversationer heter Inkorg där). */
  fliknamn?: Localized;
};

/** De vyer som har ett objekt i verktygslådan, med namnet därifrån. */
function fran(objekt: Objekt, kategori?: Kategori, extra?: Partial<Navdata>): Navdata {
  return { nyckel: objekt, objekt, kategori, namn: OBJEKTNAMN[objekt], byggd: true, ...extra };
}

const OVERSIKT_KORT: Localized = { sv: "Översikt", en: "Overview" };
/** Admin-översiktens nyckel: plattformsadminens Översikt, först bland de fasta posterna. */
export const ADMINOVERSIKT = "admin";

export const NAVDATA: Navdata[] = [
  fran("oversikt"),
  // Steg 5.10: Att göra, kön över det som väntar på ett beslut (components/crm/app/AttGoraVy.tsx).
  // I menyn direkt under Översikt sedan steg 7 D (Antons beslut 2026-12-03), för alla inloggade:
  // vyn visar bara köerna för arbetsytans produkter (lib/crm/attgora.ts: `koerFor`).
  // UTAN räknare tills backenden har en lätt räkneväg. Räknaren (`raknare: "attgora"`,
  // attGoraKoer.ts: useAttGoraRaknare, Notiser.tsx) är byggd men hämtar varje minut ALLA köer på
  // varje sida: `/leads/queue` (som skriver vid läsning: leads.py rättar hälsning och signatur i de
  // lagrade utkasten), tre inkorgslistor och, med `bookkeeping`, ett års kvitton. När en ändpunkt
  // med bara antalen per kö finns: koppla krokens hämtning dit och lägg tillbaka `raknare: "attgora"`
  // här. Notiser.tsx hämtar bara när posten både står i menyn och har räknaren.
  fran("attgora", undefined, { nyckel: "att-gora" }),
  // Kunder: registret och arbetet med det. Kunder och Data är tillägget Snajp CRM
  // (steg 6.1, UI-16, funktionslistan "alla med CRM-tillägget"): bara de sju posterna
  // grindas på det, och vyerna visar själva helsidan när det saknas (KraverTillagg).
  fran("bolag", "kunder", { tillagg: "crm" }),
  fran("personer", "kunder", { tillagg: "crm" }),
  fran("affarer", "kunder", { tillagg: "crm" }),
  fran("uppgifter", "kunder", { tillagg: "crm" }),
  // Del H (planen 2026-12-04): Kalender, möten, uppgifter och återkomdatum på en tidslinje
  // (components/crm/app/KalenderVy.tsx). Mötena kommer ur Leads, så en Leads-kund utan tillägget ser
  // den också (antagande 10, agentens förslag). Utan tillägget är det den enda posten under Kunder.
  fran("kalender", "kunder", { produktEllerTillagg: { produkt: "leads", tillagg: "crm" } }),
  // Leads (produkten Leads). Översikten (steg 4.11) leder kategorin.
  {
    nyckel: "leads",
    kategori: "leads",
    namn: { sv: "Leads-översikt", en: "Leads overview" },
    kortnamn: OVERSIKT_KORT,
    produkt: "leads",
    byggd: true
  },
  // Steg 4.2: Iris leads som lista och panel (components/crm/app/iris/LeadsVy.tsx).
  // Sedan 2026-12-06 (Sebbe) med Utkast som flik under sig och en genväg till Körningar i sidhuvudet.
  fran("leads", "leads", { nyckel: "leads/alla", produkt: "leads" }),
  // Steg 4.3: Iris utkast, att granska, skickas snart och skickat (components/crm/app/iris/UtkastVy.tsx).
  // En flik under Leads sedan 2026-12-06 (Sebbe): "Utkast ska in direkt under leadsfliken".
  fran("utkast", "leads", { nyckel: "leads/utkast", produkt: "leads", iMenyn: false, under: "leads/alla" }),
  // Steg 4.6: Iris konversationer, tråd- och inkorgsvyn (components/crm/app/iris/KonversationerVy.tsx).
  // Räknaren för olästa notiser står här, som på dagens flik Konversationer (LR-004), och därmed på kategorin.
  // Sedan 2026-12-06 (Sebbe) samlar posten Konversationer, Uppföljningar och Samtal som tre flikar:
  // Inkorg (svaren), Uppföljningar (mejlen ut) och Samtal (telefonen).
  fran("konversationer", "leads", { nyckel: "leads/konversationer", produkt: "leads", raknare: "leadsnotiser", fliknamn: { sv: "Inkorg", en: "Inbox" } }),
  // Steg 4.7: Iris uppföljningar, väntar på ditt ja, nästa uppföljning och skickade (components/crm/app/iris/UppfoljningarVy.tsx).
  fran("uppfoljningar", "leads", { nyckel: "leads/uppfoljningar", produkt: "leads", iMenyn: false, under: "leads/konversationer" }),
  // Steg 4.8: Iris samtal, återkopplingen och ringlistan (components/crm/app/iris/SamtalVy.tsx), med räknaren "ring i dag",
  // som står på fliken och läggs till talet på Konversationer i sidofältet (CrmRam.tsx: Menypost).
  fran("samtal", "leads", { nyckel: "leads/samtal", produkt: "leads", raknare: "ringidag", iMenyn: false, under: "leads/konversationer" }),
  // Steg 4.4: Iris körningar med förlopp, körningens sida och Kör Iris (components/crm/app/iris/KorningarVy.tsx).
  fran("korningar", "leads", { nyckel: "leads/korningar", produkt: "leads" }),
  // Steg 4.9: Iris listor, import i steg, säljlistan och befintliga kunder (components/crm/app/iris/ListorVy.tsx).
  // Ingen grind på tillägget leadlists: kundlistan (befintliga kunder) gäller Iris också och finns utan det (LK-147).
  fran("listor", "leads", { nyckel: "leads/listor", produkt: "leads" }),
  // Steg 4.10: Iris kampanjer och erbjudanden, två vyer av samma sida (components/crm/app/iris/KampanjerVy.tsx).
  fran("kampanjer", "leads", { nyckel: "leads/kampanjer", produkt: "leads" }),
  // Planen P6 steg 7: produkten som projekt, med målgrupp, erbjudanden, mejlupplägg, test och körningar
  // (components/crm/app/iris/ProdukterVy.tsx och ProduktVy.tsx, `leads/produkter/<id>`).
  fran("produkter", "leads", { nyckel: "leads/produkter", produkt: "leads" }),
  // Support (produkten Support). Översikten först, sedan ärendena (steg 5.7).
  {
    nyckel: "support",
    kategori: "kundtjanst",
    namn: { sv: "Support-översikt", en: "Support overview" },
    kortnamn: OVERSIKT_KORT,
    produkt: "support",
    byggd: true
  },
  // Steg 5.7: ärendena, med vyerna Ärenden, Testmail och Dolda (components/crm/app/kundtjanst/ArendenVy.tsx).
  fran("arenden", "kundtjanst", { nyckel: "support/arenden", produkt: "support" }),
  // Steg 5.8: testchatten, agenten mot arbetsytans egen kunskapsbas (components/crm/app/kundtjanst/TestchattVy.tsx).
  // Syns för läsrollen också: vyn visar då att den bara kan läsas, i stället för att posten försvinner (SU-200).
  fran("testchatt", "kundtjanst", { nyckel: "support/testchatt", produkt: "support" }),
  // Steg 5.9: samtalen supportagenten lämnat över till en människa (components/crm/app/kundtjanst/OverlamnadeVy.tsx),
  // med räknaren för samtal där kunden väntar på svar.
  fran("overlamnade", "kundtjanst", { nyckel: "support/overlamnade", produkt: "support", raknare: "overlamnade" }),
  // Steg 5.11: Lärande, agenternas förslag att godkänna eller avfärda (components/crm/app/LarandeVy.tsx).
  // Som i dag (OV-080, OV-100): utanför menyn, för alla inloggade och utan produktgrind (båda agenterna
  // föreslår). Den nås med adressen, från supportöversiktens luckor och i kommandopaletten.
  fran("larande", undefined, { iMenyn: false }),
  // Steg 5.13: Kvitton (produkten `bookkeeping`). Vilande sedan 2026-10-17 (lib/routes.ts: VILANDE_PRODUKTER):
  // bara plattformsadmin, och bara i en arbetsyta med produkten (KV-01, AD-004, AD-139). Grinden sitter i
  // servern (app/(app)/dashboard/kvitton/layout.tsx) och i kvittoproxyn; att posterna döljs är hövlighet.
  {
    nyckel: "kvitton",
    kategori: "kvitton",
    namn: { sv: "Kvitto-översikt", en: "Receipts overview" },
    kortnamn: OVERSIKT_KORT,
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
    produkt: "bookkeeping",
    roll: "plattformsadmin",
    byggd: true
  },
  fran("synk", "data", { tillagg: "crm" }),
  fran("sparrar", "data", { tillagg: "crm" }),
  // Utvecklare står i Synk sedan 2026-12-04 (Anton: "Lägg även innehållet från Utvecklare under Synk").
  // Posten finns kvar för adressen, som leder till Synk › API och nycklar, men står inte i menyn.
  fran("utvecklare", "data", { tillagg: "crm", iMenyn: false }),
  // Steg 5.14: Plattform, bara plattformsadmin och aldrig i demovyn (AD-001, AD-002, AD-017).
  // Admin-översikten (components/crm/app/admin/AdminOversiktVy.tsx) är en FAST post, inte en post i
  // kategorin: Antons besked 2026-12-03, "det bör vara den stora Översikten man först kommer in på som
  // Admin". `fastaPoster` ställer den först och döper arbetsytans egen översikt till Arbetsytan.
  // Grinden sitter i servern (app/(app)/admin/layout.tsx: getPlatformAdmin); att posten döljs är hövlighet.
  {
    nyckel: ADMINOVERSIKT,
    namn: { sv: "Admin-översikt", en: "Admin overview" },
    kortnamn: OVERSIKT_KORT,
    roll: "plattformsadmin",
    byggd: true
  },
  // Steg 5.15: Kunder, alla registrerade kunder och kundens sida med fyra flikar
  // (components/crm/app/admin/kunder/KunderVy.tsx, KundVy.tsx). Bolagets ikon och ton, som sidhuvudet.
  fran("bolag", "plattform", { nyckel: "admin/kunder", namn: { sv: "Kunder", en: "Customers" }, roll: "plattformsadmin" }),
  // Steg 5.16: Paket och avtal (components/crm/app/admin/paket/AdminPaketVy.tsx) och Loggen med
  // stegspåret (components/crm/app/admin/logg/AdminLoggVy.tsx, KorningsparVy.tsx).
  { nyckel: "admin/paket", kategori: "plattform", namn: { sv: "Paket och avtal", en: "Plans and contracts" }, kortnamn: { sv: "Paket", en: "Plans" }, roll: "plattformsadmin", byggd: true },
  { nyckel: "admin/logg", kategori: "plattform", namn: { sv: "Logg", en: "Log" }, roll: "plattformsadmin", byggd: true }
];

// ---------------------------------------------------------------------------
// Inställningarnas sektioner
// ---------------------------------------------------------------------------

/** Undermenyns grupper, i den ordning de står (funktionslistans tabell). */
export type Installningsgrupp = "foretaget" | "iris" | "support" | "kontot" | "plattformen";

export const INSTALLNINGSGRUPPER: { nyckel: Installningsgrupp; namn: Localized }[] = [
  { nyckel: "foretaget", namn: { sv: "Företaget", en: "Company" } },
  { nyckel: "iris", namn: { sv: "Iris", en: "Iris" } },
  // Kundtjänst heter Support i CRM:ets sidofält (Antons kategorier 2026-11-28), och här likadant.
  { nyckel: "support", namn: { sv: "Support", en: "Support" } },
  { nyckel: "kontot", namn: { sv: "Kontot", en: "Account" } },
  // Plattformens egna reglage, inte kundens: sist, efter Kontot.
  { nyckel: "plattformen", namn: { sv: "Plattformen", en: "Platform" } }
];

/** En sektion utan ikon. Fälten betyder detsamma som i installningar.ts: Installningssektion. */
export type Sektionsdata = {
  /** Sektionens väg under `/dashboard/installningar`: `foretaget`, `iris`, `plattformen/tvasteg`. */
  nyckel: string;
  grupp: Installningsgrupp;
  /** Namnet i undermenyn, i sektionens rubrik och i kommandopaletten. */
  namn: Localized;
  /** En kort rad under rubriken, bara där rubriken inte räcker (IN-010). */
  beskrivning?: Localized;
  /** Syns och öppnas bara när arbetsytan har produkten (IN-007). */
  produkt?: ProductKey;
  /** Syns och öppnas när arbetsytan har NÅGON av produkterna (Mejl: Leads eller Support). Aldrig tillsammans med `produkt`. */
  produkter?: readonly ProductKey[];
  /** Syns och öppnas bara när arbetsytan har tillägget. */
  tillagg?: AddonKey;
  /** Bara plattformsadmin (IN-008). Servern frågar `getPlatformAdmin()`. */
  adminOnly?: boolean;
  /**
   * Tvåstegsverifieringen: sidan grindas på `platform_admins` utan tvåfaktorkravet
   * (IN-008, `getPlatformAdminUtanTvafaktorkrav`), och klienten får serverns svar som
   * `adminUtanTvafaktorkrav` i läget. Sedan steg 7 släpper app/(app)/layout.tsx in varje
   * inloggad, så adressen nås också av en admin som stoppas av tvåfaktorkravet (adminytans
   * grind och inloggningen leder dit genom `/settings/tvafaktor`). Menyn (`sektionSynlig`)
   * visar sektionen bara för `isPlatformAdmin`, räknat MED tvåfaktorkravet.
   */
  utanTvafaktorkrav?: boolean;
  /**
   * Står i menyn märkt "Kommer snart", utan länk, och går inte att öppna (Antons ord 2026-12-07 om
   * Kanaler). Sektionen finns kvar i koden och slås på igen genom att ta bort flaggan.
   */
  kommerSnart?: boolean;
  /** Döljs i demovyn och i kundläge (IN-009): sidan listar arbetsytans riktiga medlemsadresser. */
  doldIDemo?: boolean;
  /**
   * Rolltabellens handling som sektionen hör till (planen P11, lib/auth/roller.ts). En
   * kund ser och öppnar sektionen bara när rollen får handlingen: säljaren och läsaren
   * ser inte företagets, produkternas, mejlvägens eller teamets inställningar, bara sina
   * egna (notiser, kalender, tema) och kontots (plan, tillägg, dataskydd). Team går
   * före `doldIDemo` för en kund i sin egen arbetsyta.
   */
  handling?: Handling;
  /**
   * Står i menyn bara för en arbetsyta som skapades som testkund (`testlage.testkund`,
   * docs/crm/TESTLAGE.md § 2.1), också efter lyftet, då sektionen visar kvittot.
   * Adressen går att öppna för alla: sektionen säger själv vad som gäller, och
   * serveråtgärden prövar testkunden igen (lib/actions/testlage.ts).
   */
  barTestkund?: boolean;
  /**
   * Underflik till en annan sektion (`mejl/signatur` under `mejl`, Sebbe 2026-12-10). Står i
   * menyn indragen direkt under föräldern, och bara när föräldern eller fliken själv är öppen.
   */
  forelder?: string;
  /** Falskt tills steget som bygger sektionen slår på den. En sektion som inte är byggd nås inte. */
  byggd: boolean;
  /**
   * Dagens sida för samma sak (steg 6.1, punkt 6). En sektion som inte är byggd men
   * har en sida i dag står i menyn med en länk dit, märkt att den öppnas i
   * arbetsytan, i stället för att saknas. Ingen sektion använder den sedan steg 7:
   * dagens inställningar nås bara med nödbromsen (app/gamla), och `/settings/...`
   * leder annars hit (lib/crm/omdirigering.ts). Tas bort när sektionen byggs.
   */
  idag?: string;
};

/**
 * Sektioner som bytt adress: den gamla nyckeln, den nya och var på sidan den gamla sektionens
 * innehåll står. Sidan på servern leder vidare (app/(app)/dashboard/installningar/[[...sektion]]/page.tsx),
 * och förhandsvisningen likadant. Sparade länkar och bokmärken ska fortsätta fungera.
 */
export const SEKTIONSALIAS: Readonly<Record<string, { nyckel: string; ankare: string }>> = {
  // P2 (planen 2026-12-04): Inkorgar står på sidan Mejl.
  inkorgar: { nyckel: "mejl", ankare: "mejl-inkorgar" }
};

export const SEKTIONSDATA: Sektionsdata[] = [
  // Företaget: underlaget, som båda agenterna läser.
  // Steg 5.1: arbetsytans namn, paket och vägen till bolagsuppgifterna (IN-012, ForetagetSektion.tsx).
  { nyckel: "foretaget", grupp: "foretaget", handling: "foretag", namn: { sv: "Företaget", en: "Company" }, byggd: true },
  {
    nyckel: "vad-ni-saljer",
    grupp: "foretaget",
    handling: "produkter",
    namn: { sv: "Vad ni säljer", en: "What you sell" },
    beskrivning: { sv: "Och till vem. Båda agenterna läser det här.", en: "And to whom. Both agents read this." },
    // Steg 5.2: VadNiSaljerSektion.tsx (IN-020 till IN-026).
    byggd: true
  },
  // Steg 5.2: KunskapsbasSektion.tsx (IN-030 till IN-037, SU-120 till SU-130).
  { nyckel: "kunskapsbas", grupp: "foretaget", handling: "produkter", namn: { sv: "Kunskapsbas", en: "Knowledge base" }, byggd: true },
  {
    nyckel: "rost",
    grupp: "foretaget",
    handling: "produkter",
    namn: { sv: "Så ska agenten låta", en: "How the agent should sound" },
    beskrivning: { sv: "Tonen i utskick och svar.", en: "The tone of outreach and replies." },
    // Steg 5.2: RostSektion.tsx (IN-040 till IN-042).
    byggd: true
  },
  {
    // Planen 2026-12-04, P2 och tillägg A: MejlSektion.tsx. Hur kundens mejl går (avsändare, svar,
    // de tre sätten) och inkorgarna, som förut var en egen sektion under Support (SEKTIONSALIAS nedan).
    nyckel: "mejl",
    grupp: "foretaget",
    namn: { sv: "Mejl", en: "Email" },
    beskrivning: { sv: "Varifrån era mejl går, vart svaren kommer och vilka inkorgar som är kopplade.", en: "Where your emails go from, where replies arrive and which mailboxes are connected." },
    produkter: ["leads", "support"],
    byggd: true
  },
  {
    // Sebbe 2026-12-10: signaturen under Mejl, som i Gmail (SignaturSektion.tsx). Arbetsytans och
    // varje användares egen; den läggs under leadsmejlen, så sektionen följer Leads. Var och en
    // skriver sin egen, ägaren och admin alla (snajp-support/app/api/leads_signatur.py).
    nyckel: "mejl/signatur",
    grupp: "foretaget",
    forelder: "mejl",
    namn: { sv: "Signatur", en: "Signature" },
    beskrivning: {
      sv: "Det som står sist i era mejl: text, bild och filer. Företagets signatur och var och ens egen.",
      en: "What ends your emails: text, image and files. The company signature and everyone's own."
    },
    produkt: "leads",
    byggd: true
  },
  // Iris: steg 4.5, inlyft i skalet i steg 5.1 (installningar/iris/IrisInstallningarVy.tsx).
  {
    nyckel: "iris",
    grupp: "iris",
    handling: "foretag",
    namn: { sv: "Målgrupp och automation", en: "Audience and automation" },
    produkt: "leads",
    byggd: true
  },
  // Support (produkten Support).
  {
    nyckel: "kundtjanst",
    grupp: "support",
    handling: "foretag",
    namn: { sv: "När agenten får svara själv", en: "When the agent may reply on its own" },
    produkt: "support",
    // Steg 5.3: KundtjanstSektion.tsx (IN-050 till IN-063, SU-141 till SU-151).
    byggd: true
  },
  // Inkorgar (steg 5.3, IN-070 till IN-076) är sedan P2 en del av Mejl under Företaget (InkorgarSektion.tsx
  // ritas där). Den gamla adressen leder dit: SEKTIONSALIAS nedan.
  {
    nyckel: "kanaler",
    grupp: "support",
    handling: "mejl",
    namn: { sv: "Kanaler", en: "Channels" },
    beskrivning: { sv: "WhatsApp, Messenger, Slack och Teams, där supportagenten svarar kunderna.", en: "WhatsApp, Messenger, Slack and Teams, where the support agent answers customers." },
    produkt: "support",
    // Steg 5.4: KanalerSektion.tsx (SU-105, SU-212). SU-106 (ta emot meddelandena) är backend, inte byggd här.
    byggd: true,
    // Antons ord 2026-12-07: "Gör även så att kanaler ligger som Kommer snart".
    kommerSnart: true
  },
  {
    nyckel: "integrationer",
    grupp: "support",
    handling: "foretag",
    namn: { sv: "Integrationer", en: "Integrations" },
    beskrivning: { sv: "Era egna system som supportagenten får som verktyg.", en: "Your own systems the support agent gets as tools." },
    produkt: "support",
    // Steg 5.4: IntegrationerSektion.tsx (SU-107, SU-213, IN-160 till IN-165). IN-166 (agenten använder dem) är backend, inte byggd här.
    byggd: true
  },
  // Kontot: bolaget, pengarna och det personliga.
  // Steg 5.5: TeamSektion.tsx (IN-080 till IN-082; IN-083 saknar skrivväg och byggs inte).
  { nyckel: "team", grupp: "kontot", namn: { sv: "Team", en: "Team" }, doldIDemo: true, handling: "team", byggd: true },
  // Steg 5.5: PlanSektion.tsx (IN-090 till IN-092).
  { nyckel: "plan", grupp: "kontot", namn: { sv: "Plan och fakturering", en: "Plan and billing" }, byggd: true },
  // Steg 5.5: TillaggSektion.tsx (IN-093), med Snajp CRM i samma lista.
  { nyckel: "tillagg", grupp: "kontot", namn: { sv: "Tillägg", en: "Add-ons" }, byggd: true },
  {
    // Steg 7 C: ProvperiodSektion.tsx. Nyckeln är PROVPERIOD_NYCKEL (components/crm/app/testlage/kalla.tsx)
    // utan `installningar/`: banderollen och de låsta ytorna leder hit.
    nyckel: "provperiod",
    grupp: "kontot",
    namn: { sv: "Starta provperioden", en: "Start the trial" },
    barTestkund: true,
    byggd: true
  },
  {
    nyckel: "notiser",
    grupp: "kontot",
    namn: { sv: "Notiser", en: "Notifications" },
    beskrivning: { sv: "Gäller bara dig.", en: "Applies only to you." },
    // Steg 5.5: NotiserSektion.tsx (IN-120 till IN-122).
    byggd: true
  },
  {
    nyckel: "kalender",
    grupp: "kontot",
    namn: { sv: "Kalender", en: "Calendar" },
    beskrivning: { sv: "Gäller bara dig.", en: "Applies only to you." },
    // Planen 2026-12-04, del F: KalenderSektion.tsx, användarens egen kalenderkoppling.
    byggd: true
  },
  {
    nyckel: "tema",
    grupp: "kontot",
    namn: { sv: "Tema", en: "Theme" },
    beskrivning: { sv: "Gäller den här webbläsaren.", en: "Applies to this browser." },
    // Steg 5.5: TemaSektion.tsx (IN-123, IN-124), samma val som arbetsytemenyns Mörkt läge.
    byggd: true
  },
  {
    nyckel: "sakerhet",
    grupp: "kontot",
    namn: { sv: "Säkerhet", en: "Security" },
    beskrivning: {
      sv: "Om Snajps support får öppna arbetsytan, och loggen över varje gång någon gjort det.",
      en: "Whether Snajp support may open the workspace, and the log of every time someone has."
    },
    // Planen P10, steg 7: SakerhetSektion.tsx, supportåtkomsten och åtkomstloggen (snajp-support/app/api/sakerhet.py).
    byggd: true
  },
  {
    nyckel: "dataskydd",
    grupp: "kontot",
    namn: { sv: "Dataskydd", en: "Data protection" },
    beskrivning: { sv: "Vägen för en begäran om en persons uppgifter.", en: "How to send a request about a person's data." },
    // Steg 5.5: DataskyddSektion.tsx (IN-143). Ingen ändpunkt: vägen är ett mejl till Snajp.
    byggd: true
  },
  // IN-145: Kvittohanteraren är vilande och har ingen inställning i dag. Inte byggd.
  { nyckel: "kvitton", grupp: "kontot", namn: { sv: "Kvitton", en: "Receipts" }, produkt: "bookkeeping", byggd: false },
  // Plattformen: bara plattformsadmin.
  {
    nyckel: "plattformen/instruktioner",
    grupp: "plattformen",
    namn: { sv: "Globala agentinstruktioner", en: "Global agent instructions" },
    beskrivning: {
      sv: "Reglerna varje agent läser först, för varje kund. Policy och säkerhet. Ton och röst hör hemma hos kunden.",
      en: "The rules every agent reads first, for every customer. Policy and security. Tone and voice belong to the customer."
    },
    adminOnly: true,
    // Steg 5.6: InstruktionerSektion.tsx (IN-135 till IN-137, AD-110 till AD-115).
    byggd: true
  },
  {
    nyckel: "plattformen/tvasteg",
    grupp: "plattformen",
    namn: { sv: "Tvåstegsverifiering", en: "Two-step verification" },
    beskrivning: { sv: "Gäller bara ditt konto.", en: "Applies only to your account." },
    adminOnly: true,
    utanTvafaktorkrav: true,
    // Steg 5.6: TvastegSektion.tsx (IN-130 till IN-134, AD-116, SK-048).
    byggd: true
  }
];
