/**
 * Inställningarnas sektioner som ett register (steg 5.1), i samma anda som
 * navigeringsregistret (lib/crm/navigering.ts). Skalet
 * (components/crm/app/installningar/Installningsskal.tsx), sektionsgrinden på
 * servern (app/(app)/dashboard/installningar/[[...sektion]]/page.tsx), kommandopaletten och
 * förhandsvisningen läser alla härifrån, så att en ny sektion läggs till på ETT
 * ställe: steget som bygger den slår om `byggd` till sant och kopplar in sin
 * komponent i `InstallningarVy`.
 *
 * Grupperna och adresserna följer funktionslistan (MIGRERING-FUNKTIONSLISTA.md
 * § Inställningarna), sektionernas namn och beskrivningar dagens inställningar
 * (lib/routes.ts:settingsGroups, components/WorkspaceViews.tsx: SETTINGS_TITLAR,
 * SETTINGS_BESKRIVNINGAR). Bara byggda sektioner visas och går att öppna: en
 * sektion med `byggd: false` står här för att nästa steg ska veta var den hör
 * hemma, inte för att någon ska kunna nå den.
 *
 * Vem som ser en sektion (`produkt`, `tillagg`, `adminOnly`, `doldIDemo`) är
 * här en ritregel för menyn och paletten. Grinden som räknar sitter på servern
 * i sidan, som i dagens `SettingsSection` (IN-007 till IN-009).
 *
 * Filen läses både av servern och av klienten: den får inte importera något
 * som bara finns i webbläsaren.
 */
import {
  AudioLines,
  Bell,
  BookOpen,
  Building2,
  CreditCard,
  Inbox,
  KeyRound,
  Lock,
  MessagesSquare,
  Package,
  Plug,
  Puzzle,
  Radar,
  Receipt,
  Reply,
  Rocket,
  ScrollText,
  SunMoon,
  Users,
  type LucideIcon
} from "lucide-react";
import type { AddonKey } from "@/lib/addons";
import type { Localized } from "@/lib/i18n";
import type { ProductKey } from "@/lib/routes";
import { plattformsvy } from "./plattformen.ts";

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

export type Installningssektion = {
  /** Sektionens väg under `/dashboard/installningar`: `foretaget`, `iris`, `plattformen/tvasteg`. */
  nyckel: string;
  grupp: Installningsgrupp;
  /** Namnet i undermenyn, i sektionens rubrik och i kommandopaletten. */
  namn: Localized;
  /** En kort rad under rubriken, bara där rubriken inte räcker (IN-010). */
  beskrivning?: Localized;
  ikon: LucideIcon;
  /** Syns och öppnas bara när arbetsytan har produkten (IN-007). */
  produkt?: ProductKey;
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
  /** Döljs i demovyn och i kundläge (IN-009): sidan listar arbetsytans riktiga medlemsadresser. */
  doldIDemo?: boolean;
  /**
   * Står i menyn bara för en arbetsyta som skapades som testkund (`testlage.testkund`,
   * docs/crm/TESTLAGE.md § 2.1), också efter lyftet, då sektionen visar kvittot.
   * Adressen går att öppna för alla: sektionen säger själv vad som gäller, och
   * serveråtgärden prövar testkunden igen (lib/actions/testlage.ts).
   */
  barTestkund?: boolean;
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

export const INSTALLNINGSSEKTIONER: Installningssektion[] = [
  // Företaget: underlaget, som båda agenterna läser.
  // Steg 5.1: arbetsytans namn, paket och vägen till bolagsuppgifterna (IN-012, ForetagetSektion.tsx).
  { nyckel: "foretaget", grupp: "foretaget", namn: { sv: "Företaget", en: "Company" }, ikon: Building2, byggd: true },
  {
    nyckel: "vad-ni-saljer",
    grupp: "foretaget",
    namn: { sv: "Vad ni säljer", en: "What you sell" },
    beskrivning: { sv: "Och till vem. Båda agenterna läser det här.", en: "And to whom. Both agents read this." },
    ikon: Package,
    // Steg 5.2: VadNiSaljerSektion.tsx (IN-020 till IN-026).
    byggd: true
  },
  // Steg 5.2: KunskapsbasSektion.tsx (IN-030 till IN-037, SU-120 till SU-130).
  { nyckel: "kunskapsbas", grupp: "foretaget", namn: { sv: "Kunskapsbas", en: "Knowledge base" }, ikon: BookOpen, byggd: true },
  {
    nyckel: "rost",
    grupp: "foretaget",
    namn: { sv: "Så ska agenten låta", en: "How the agent should sound" },
    beskrivning: { sv: "Tonen i utskick och svar.", en: "The tone of outreach and replies." },
    ikon: AudioLines,
    // Steg 5.2: RostSektion.tsx (IN-040 till IN-042).
    byggd: true
  },
  // Iris: steg 4.5, inlyft i skalet i steg 5.1 (installningar/iris/IrisInstallningarVy.tsx).
  {
    nyckel: "iris",
    grupp: "iris",
    namn: { sv: "Målgrupp och automation", en: "Audience and automation" },
    ikon: Radar,
    produkt: "leads",
    byggd: true
  },
  // Support (produkten Support).
  {
    nyckel: "kundtjanst",
    grupp: "support",
    namn: { sv: "När agenten får svara själv", en: "When the agent may reply on its own" },
    ikon: Reply,
    produkt: "support",
    // Steg 5.3: KundtjanstSektion.tsx (IN-050 till IN-063, SU-141 till SU-151).
    byggd: true
  },
  {
    nyckel: "inkorgar",
    grupp: "support",
    namn: { sv: "Inkorgar", en: "Mailboxes" },
    beskrivning: { sv: "Brevlådorna supportagenten hämtar kundmejlen ur.", en: "The mailboxes the support agent fetches customer email from." },
    ikon: Inbox,
    produkt: "support",
    // Steg 5.3: InkorgarSektion.tsx (IN-070 till IN-076, SU-160 till SU-164).
    byggd: true
  },
  {
    nyckel: "kanaler",
    grupp: "support",
    namn: { sv: "Kanaler", en: "Channels" },
    beskrivning: { sv: "WhatsApp, Messenger, Slack och Teams, där supportagenten svarar kunderna.", en: "WhatsApp, Messenger, Slack and Teams, where the support agent answers customers." },
    ikon: MessagesSquare,
    produkt: "support",
    // Steg 5.4: KanalerSektion.tsx (SU-105, SU-212). SU-106 (ta emot meddelandena) är backend, inte byggd här.
    byggd: true
  },
  {
    nyckel: "integrationer",
    grupp: "support",
    namn: { sv: "Integrationer", en: "Integrations" },
    beskrivning: { sv: "Era egna system som supportagenten får som verktyg.", en: "Your own systems the support agent gets as tools." },
    ikon: Plug,
    produkt: "support",
    // Steg 5.4: IntegrationerSektion.tsx (SU-107, SU-213, IN-160 till IN-165). IN-166 (agenten använder dem) är backend, inte byggd här.
    byggd: true
  },
  // Kontot: bolaget, pengarna och det personliga.
  // Steg 5.5: TeamSektion.tsx (IN-080 till IN-082; IN-083 saknar skrivväg och byggs inte).
  { nyckel: "team", grupp: "kontot", namn: { sv: "Team", en: "Team" }, ikon: Users, doldIDemo: true, byggd: true },
  // Steg 5.5: PlanSektion.tsx (IN-090 till IN-092).
  { nyckel: "plan", grupp: "kontot", namn: { sv: "Plan och fakturering", en: "Plan and billing" }, ikon: CreditCard, byggd: true },
  // Steg 5.5: TillaggSektion.tsx (IN-093), med Snajp CRM i samma lista.
  { nyckel: "tillagg", grupp: "kontot", namn: { sv: "Tillägg", en: "Add-ons" }, ikon: Puzzle, byggd: true },
  {
    // Steg 7 C: ProvperiodSektion.tsx. Nyckeln är PROVPERIOD_NYCKEL (components/crm/app/testlage/kalla.tsx)
    // utan `installningar/`: banderollen och de låsta ytorna leder hit.
    nyckel: "provperiod",
    grupp: "kontot",
    namn: { sv: "Starta provperioden", en: "Start the trial" },
    ikon: Rocket,
    barTestkund: true,
    byggd: true
  },
  {
    nyckel: "notiser",
    grupp: "kontot",
    namn: { sv: "Notiser", en: "Notifications" },
    beskrivning: { sv: "Gäller bara dig.", en: "Applies only to you." },
    ikon: Bell,
    // Steg 5.5: NotiserSektion.tsx (IN-120 till IN-122).
    byggd: true
  },
  {
    nyckel: "tema",
    grupp: "kontot",
    namn: { sv: "Tema", en: "Theme" },
    beskrivning: { sv: "Gäller den här webbläsaren.", en: "Applies to this browser." },
    ikon: SunMoon,
    // Steg 5.5: TemaSektion.tsx (IN-123, IN-124), samma val som arbetsytemenyns Mörkt läge.
    byggd: true
  },
  {
    nyckel: "dataskydd",
    grupp: "kontot",
    namn: { sv: "Dataskydd", en: "Data protection" },
    beskrivning: { sv: "Vägen för en begäran om en persons uppgifter.", en: "How to send a request about a person's data." },
    ikon: Lock,
    // Steg 5.5: DataskyddSektion.tsx (IN-143). Ingen ändpunkt: vägen är ett mejl till Snajp.
    byggd: true
  },
  // IN-145: Kvittohanteraren är vilande och har ingen inställning i dag. Inte byggd.
  { nyckel: "kvitton", grupp: "kontot", namn: { sv: "Kvitton", en: "Receipts" }, ikon: Receipt, produkt: "bookkeeping", byggd: false },
  // Plattformen: bara plattformsadmin.
  {
    nyckel: "plattformen/instruktioner",
    grupp: "plattformen",
    namn: { sv: "Globala agentinstruktioner", en: "Global agent instructions" },
    beskrivning: {
      sv: "Reglerna varje agent läser först, för varje kund. Policy och säkerhet. Ton och röst hör hemma hos kunden.",
      en: "The rules every agent reads first, for every customer. Policy and security. Tone and voice belong to the customer."
    },
    ikon: ScrollText,
    adminOnly: true,
    // Steg 5.6: InstruktionerSektion.tsx (IN-135 till IN-137, AD-110 till AD-115).
    byggd: true
  },
  {
    nyckel: "plattformen/tvasteg",
    grupp: "plattformen",
    namn: { sv: "Tvåstegsverifiering", en: "Two-step verification" },
    beskrivning: { sv: "Gäller bara ditt konto.", en: "Applies only to your account." },
    ikon: KeyRound,
    adminOnly: true,
    utanTvafaktorkrav: true,
    // Steg 5.6: TvastegSektion.tsx (IN-130 till IN-134, AD-116, SK-048).
    byggd: true
  }
];

/** Det skalet vet om den som tittar: samma fält som `useDashboard()`. */
export type Installningslage = {
  products: readonly ProductKey[];
  addons: readonly AddonKey[];
  isPlatformAdmin: boolean;
  vy: "admin" | "demo" | "kund";
  /**
   * Serverns svar från `getPlatformAdminUtanTvafaktorkrav()`, bara för sektioner med
   * `utanTvafaktorkrav`. Saknas det räknas sektionen som de andra, ur `isPlatformAdmin`.
   */
  adminUtanTvafaktorkrav?: boolean;
  /** Kundbesöket (`impersonation`): plattformens sektioner gäller aldrig då (steg 5.6). */
  impersonation?: unknown;
  /** Läsrollen: plattformens sektioner gäller aldrig då (steg 5.6). */
  arLasare?: boolean;
  /** Arbetsytan skapades som testkund (`useTestlage().testlage?.testkund`). Saknas: ingen testkund. */
  testkund?: boolean;
};

/**
 * Får den som tittar se sektionen i menyn, bortsett från om den är byggd. Samma
 * filter som dagens meny (lib/routes.ts: settingsGroupsForProducts, SettingsNav):
 * en vanlig kund räknas som vyn `kund`, så att plattformens sektioner och Team
 * bara syns för plattformsadmin i adminvyn. CRM:et har inget Duo-, Leads- eller
 * Supportläge, så produkten är det enda läget (IN-006).
 */
export function sektionSynlig(sektion: Installningssektion, lage: Installningslage): boolean {
  // Som SettingsNav: `vy` är `admin` som standard även för en kund, så en kund räknas
  // som `kund`. Team (`doldIDemo`) syns alltså bara för plattformsadmin i adminvyn,
  // som i dag (IN-009). Att visa Team för kunder är Antons beslut (app-08, Oklarhet 1).
  const vy = lage.isPlatformAdmin ? lage.vy : "kund";
  if (sektion.adminOnly && !plattformsvy({ ...lage, vy })) return false;
  if (sektion.doldIDemo && vy !== "admin") return false;
  if (sektion.produkt && !lage.products.includes(sektion.produkt)) return false;
  if (sektion.tillagg && !lage.addons.includes(sektion.tillagg)) return false;
  if (sektion.barTestkund && lage.testkund !== true) return false;
  return true;
}

/**
 * Får sektionen öppnas: samma villkor som grinden på servern (sidan, som dagens
 * `SettingsSection`), räknat i klienten ur samma läge. Förhandsvisningen, som
 * saknar server, och skalet, när läget byts medan sidan står öppen, frågar här.
 * Plattformsadminen räknas ur `isPlatformAdmin`; servern frågar `getPlatformAdmin()`.
 * För en sektion med `utanTvafaktorkrav` räcker serverns `adminUtanTvafaktorkrav`.
 */
export function sektionTillaten(sektion: Installningssektion, lage: Installningslage): boolean {
  if (!sektion.byggd) return false;
  const admin = lage.isPlatformAdmin || (sektion.utanTvafaktorkrav === true && lage.adminUtanTvafaktorkrav === true);
  // Plattformens sektioner: plattformsadmin OCH adminens egen vy, aldrig ett kundbesök,
  // demovyn eller läsrollen (steg 5.6, lib/crm/plattformen.ts). Samma villkor som sidan på servern.
  if (sektion.adminOnly && !(admin && plattformsvy(lage))) return false;
  if (sektion.produkt && !lage.products.includes(sektion.produkt)) return false;
  if (sektion.tillagg && !lage.addons.includes(sektion.tillagg)) return false;
  if (sektion.doldIDemo && lage.vy === "demo") return false;
  return true;
}

/** Sektionerna den som tittar ser, i registrets ordning. */
export function synligaSektioner(lage: Installningslage): Installningssektion[] {
  return INSTALLNINGSSEKTIONER.filter((s) => s.byggd && sektionSynlig(s, lage));
}

export type SynligGrupp = (typeof INSTALLNINGSGRUPPER)[number] & { sektioner: Installningssektion[] };

/** Grupperna med sina synliga sektioner. En grupp utan synlig sektion är borta (IN-005). */
export function synligaGrupper(lage: Installningslage): SynligGrupp[] {
  const sektioner = synligaSektioner(lage);
  return INSTALLNINGSGRUPPER.map((g) => ({ ...g, sektioner: sektioner.filter((s) => s.grupp === g.nyckel) })).filter((g) => g.sektioner.length > 0);
}

/**
 * Undermenyns grupper (steg 6.1, punkt 6): de byggda sektionerna, och de som inte
 * är byggda men har en sida i dag (`idag`), som länk dit. En sektion utan någon
 * sida alls syns inte.
 */
export function menyGrupper(lage: Installningslage): SynligGrupp[] {
  const sektioner = INSTALLNINGSSEKTIONER.filter((s) => (s.byggd || s.idag) && sektionSynlig(s, lage));
  return INSTALLNINGSGRUPPER.map((g) => ({ ...g, sektioner: sektioner.filter((s) => s.grupp === g.nyckel) })).filter((g) => g.sektioner.length > 0);
}

/** Roten för det riktiga CRM:et (lib/crm/adress.ts). Bara därifrån leder menyn ut till dagens sidor. */
const APPENS_BAS = "/dashboard";

/**
 * Adressen en sektion i menyn leder till: sektionen här, eller dagens sida när den
 * inte är byggd. Null när en obyggd sektion visas under en annan bas än appens
 * (förhandsvisningen): dagens sida är den riktiga appen med riktiga data, och
 * ingenting i förhandsvisningen får leda dit (UI-29). Posten står då utan länk.
 */
export function menyvag(bas: string, sektion: Installningssektion): string | null {
  if (sektion.byggd || !sektion.idag) return sektionsvag(bas, sektion.nyckel);
  return bas === APPENS_BAS ? sektion.idag : null;
}

/** Sektionen en adress pekar ut, byggd eller inte: `["plattformen", "tvasteg"]` blir `plattformen/tvasteg`. */
export function sektionForVag(delar: readonly string[]): Installningssektion | undefined {
  const nyckel = delar.join("/");
  return INSTALLNINGSSEKTIONER.find((s) => s.nyckel === nyckel);
}

/** Sektionen som öppnas på `/dashboard/installningar` utan sektion, som `/settings` öppnar Företaget i dag. */
export const FORSTA_SEKTION = "foretaget";

/** Adressen till en sektion under roten (`/dashboard` eller förhandsvisningens). */
export const sektionsvag = (bas: string, nyckel: string) => `${bas}/installningar/${nyckel}`;
