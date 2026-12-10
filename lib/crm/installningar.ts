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
  CalendarDays,
  CreditCard,
  KeyRound,
  Lock,
  Mail,
  MessagesSquare,
  Package,
  PenLine,
  Plug,
  Puzzle,
  Radar,
  Receipt,
  Reply,
  Rocket,
  ScrollText,
  ShieldCheck,
  SunMoon,
  Users,
  type LucideIcon
} from "lucide-react";
import type { AddonKey } from "@/lib/addons";
import type { ProductKey } from "@/lib/routes";
import { far, type Roll } from "../auth/roller.ts";
import { plattformsvy } from "./plattformen.ts";
import { INSTALLNINGSGRUPPER, SEKTIONSALIAS, SEKTIONSDATA, type Sektionsdata } from "./vyregister.ts";

/*
 * Sektionernas rena uppgifter (nyckel, grupp, namn, produkt, tillägg, vem som ser dem)
 * står i lib/crm/vyregister.ts, som går att läsa utan React (funktionsgrafen, planen
 * 2026-12-04 del J2). Här får de sin ikon. En ny sektion läggs i SEKTIONSDATA där och
 * får sin ikon i SEKTIONSIKON nedan.
 */
export { INSTALLNINGSGRUPPER, type Installningsgrupp } from "./vyregister.ts";

export type Installningssektion = Sektionsdata & { ikon: LucideIcon };

/** Varje sektions ikon i undermenyn, per nyckel. */
const SEKTIONSIKON: Record<string, LucideIcon> = {
  foretaget: Building2,
  "vad-ni-saljer": Package,
  kunskapsbas: BookOpen,
  rost: AudioLines,
  mejl: Mail,
  "mejl/signatur": PenLine,
  iris: Radar,
  kundtjanst: Reply,
  kanaler: MessagesSquare,
  integrationer: Plug,
  team: Users,
  plan: CreditCard,
  tillagg: Puzzle,
  provperiod: Rocket,
  notiser: Bell,
  kalender: CalendarDays,
  tema: SunMoon,
  sakerhet: ShieldCheck,
  dataskydd: Lock,
  kvitton: Receipt,
  "plattformen/instruktioner": ScrollText,
  "plattformen/tvasteg": KeyRound
};

export const INSTALLNINGSSEKTIONER: Installningssektion[] = SEKTIONSDATA.map((s) => {
  const ikon = SEKTIONSIKON[s.nyckel];
  if (!ikon) throw new Error(`Sektionen ${s.nyckel} saknar ikon: lägg den i SEKTIONSIKON i lib/crm/installningar.ts.`);
  return { ...s, ikon };
});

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
  /** Rolltabellens roll i den egna arbetsytan (planen P11). Saknas i kundbesöket, demon och förhandsvisningen. */
  roll?: Roll;
};

/**
 * Har arbetsytan det sektionen kräver av produkterna: `produkt` (just den) och `produkter`
 * (någon av dem, som Mejl: Leads eller Support)? Menyn, klienten och sidan på servern frågar här.
 */
export function harSektionensProdukt(sektion: Pick<Sektionsdata, "produkt" | "produkter">, products: readonly ProductKey[]): boolean {
  if (sektion.produkt && !products.includes(sektion.produkt)) return false;
  if (sektion.produkter && !sektion.produkter.some((p) => products.includes(p))) return false;
  return true;
}

/**
 * Rollen i den egna arbetsytan får sektionens handling. Utan handling, eller utan
 * känd roll (kundbesöket, demon), avgör sektionens övriga villkor.
 */
function rollenFar(sektion: Installningssektion, lage: Installningslage): boolean | null {
  if (!sektion.handling || !lage.roll) return null;
  return far(lage.roll, sektion.handling);
}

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
  // Planen P11: Team syns för kundens ägare och admin (rolltabellens `team`), inte bara för
  // plattformsadmin. Demovyn döljer den som förut.
  const rollen = rollenFar(sektion, lage);
  if (rollen === false) return false;
  if (sektion.doldIDemo && vy !== "admin" && !(rollen === true && lage.vy !== "demo")) return false;
  if (!harSektionensProdukt(sektion, lage.products)) return false;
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
  if (!sektion.byggd || sektion.kommerSnart) return false;
  const admin = lage.isPlatformAdmin || (sektion.utanTvafaktorkrav === true && lage.adminUtanTvafaktorkrav === true);
  // Plattformens sektioner: plattformsadmin OCH adminens egen vy, aldrig ett kundbesök,
  // demovyn eller läsrollen (steg 5.6, lib/crm/plattformen.ts). Samma villkor som sidan på servern.
  if (sektion.adminOnly && !(admin && plattformsvy(lage))) return false;
  if (!harSektionensProdukt(sektion, lage.products)) return false;
  if (sektion.tillagg && !lage.addons.includes(sektion.tillagg)) return false;
  if (sektion.doldIDemo && lage.vy === "demo") return false;
  if (rollenFar(sektion, lage) === false) return false;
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

/**
 * En sektion som bytt adress (`inkorgar` står på sidan Mejl sedan P2): den nya nyckeln och
 * ankaret där den gamla sektionens innehåll står. Null för en adress som inte bytt.
 */
export function sektionsalias(delar: readonly string[]): { nyckel: string; ankare: string } | null {
  // Object.hasOwn: `constructor` och `toString` står i varje objekts prototyp (granskningen av P2, småsak).
  const nyckel = delar.join("/");
  return Object.hasOwn(SEKTIONSALIAS, nyckel) ? SEKTIONSALIAS[nyckel] : null;
}

/** Sektionen som öppnas på `/dashboard/installningar` utan sektion, som `/settings` öppnar Företaget i dag. */
export const FORSTA_SEKTION = "foretaget";

/**
 * Den första sektionen den som tittar får öppna: Företaget, eller för en säljare
 * och läsare (som inte ser Företaget, planen P11) den första synliga, som Notiser.
 */
export function forstaSektionen(lage: Installningslage): string {
  const forsta = INSTALLNINGSSEKTIONER.find((s) => s.nyckel === FORSTA_SEKTION);
  if (forsta && sektionTillaten(forsta, lage)) return FORSTA_SEKTION;
  return synligaSektioner(lage).find((s) => sektionTillaten(s, lage))?.nyckel ?? FORSTA_SEKTION;
}

/** Adressen till en sektion under roten (`/dashboard` eller förhandsvisningens). */
export const sektionsvag = (bas: string, nyckel: string) => `${bas}/installningar/${nyckel}`;
