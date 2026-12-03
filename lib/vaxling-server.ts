import "server-only";

import { redirect } from "next/navigation";
import { getPlatformAdmin } from "@/lib/auth/admin";
import { INSTALLNINGSSEKTIONER, sektionTillaten } from "@/lib/crm/installningar";
import { resolveDashboardState } from "@/lib/data/dashboard";
import {
  ADMINSTART_CRM,
  anvanderCrm,
  crmForAdmin,
  crmForKunder,
  nyaKunderTillCrm,
  omdirigering,
  omdirigeringAdmin,
  STARTSIDA_CRM,
  startsidaFor,
  ytaUr,
  type Vem
} from "@/lib/vaxling";
import { getWorkspaceContext, getWorkspaceForUser } from "@/lib/workspace";

/**
 * Växlingens frågor mot databasen (lib/vaxling.ts säger reglerna).
 *
 * Varje funktion svarar FÖRST på flaggan: med `CRM_FOR_KUNDER` av ställs ingen
 * fråga alls, och svaret är dagens. Läget läses ur `workspaces.settings` (migration
 * 169). Finns kolumnen inte än i miljön saknas fältet i raden, och arbetsytan är
 * klassisk: koden får ligga före schemat.
 */

/** Den inloggade, så långt växlingen behöver veta. Null utan session. */
async function inloggad(): Promise<Vem | null> {
  const context = await getWorkspaceContext().catch(() => null);
  if (!context) return null;
  return { yta: ytaUr((context.workspace as { settings?: unknown }).settings), plattformsadmin: context.isPlatformAdmin };
}

/** Ska den inloggade mötas av det nya gränssnittet. */
export async function anvanderCrmForInloggad(): Promise<boolean> {
  if (!crmForKunder()) return false;
  return anvanderCrm(await inloggad());
}

/**
 * Får den inloggade öppna `/crm` (app/crm/layout.tsx): plattformsadmin, eller en
 * växlad kund. `plattformsadmin` är layoutens svar, räknat MED tvåfaktorkravet
 * (`getPlatformAdmin`). En admin som stoppas av kravet är fortfarande admin här
 * och släpps inte in som kund (`anvanderCrm` växlar aldrig en admin).
 */
export async function narCrmForInloggad(plattformsadmin: boolean): Promise<boolean> {
  if (plattformsadmin) return true;
  if (!crmForKunder()) return false;
  return anvanderCrm(await inloggad());
}

/**
 * Onboardingen är klar: med `CRM_NYA_KUNDER` på sätts läget `crm` på kundens egen
 * arbetsyta om läget aldrig satts (migration 170, `ny_kund_till_crm`), och kunden
 * landar direkt i CRM:et. Annars, och om anropet faller, dagens startsida. Svaret
 * räknas ur funktionens svar och inte ur `getWorkspaceContext`, som är cachad för
 * requesten och fortfarande bär läget från före skrivningen.
 */
export async function startsidaEfterOnboarding(userId: string): Promise<string> {
  if (nyaKunderTillCrm()) {
    try {
      const { sqlAsUser } = await import("@/lib/db");
      const rader = await sqlAsUser<{ yta: string | null }>(userId, "select public.ny_kund_till_crm() as yta");
      if (rader[0]?.yta === "crm") return STARTSIDA_CRM;
    } catch (fel) {
      console.error("[vaxling] ny_kund_till_crm föll; kunden landar på dagens startsida", fel);
    }
  }
  return startsidaForInloggad();
}

/**
 * Startsidan för den inloggade: `/dashboard`, CRM:ets översikt för en växlad kund, eller
 * Admin-översikten för plattformsadmin med CRM_FOR_ADMIN=1. `inloggad()` räknar adminen ur
 * `platform_admins` utan tvåfaktorkravet; en admin som stoppas av kravet skulle då skickas
 * till `/crm/admin`, som svarar 404 för den. Inrullningen går före, som vid inloggningen
 * (lib/actions/auth.ts) och i adminytans grind. Med adminflaggan av ställs ingen extra fråga.
 */
export async function startsidaForInloggad(): Promise<string> {
  const start = await startsidaFor(inloggad);
  if (start === ADMINSTART_CRM && !(await getPlatformAdmin())) return "/settings/tvafaktor";
  return start;
}

/**
 * Startsidan för en användare som just loggat in (lib/actions/auth.ts). Sessionen
 * finns inte i requesten än, så arbetsytan slås upp på id:t. Anroparen har redan
 * avgjort att användaren inte är plattformsadmin.
 */
export async function startsidaForKund(userId: string): Promise<string> {
  return startsidaFor(async () => {
    const arbetsyta = await getWorkspaceForUser(userId).catch(() => null);
    return { yta: ytaUr((arbetsyta as { settings?: unknown } | null)?.settings), plattformsadmin: false };
  });
}

const sektionByggd = (nyckel: string) => INSTALLNINGSSEKTIONER.some((s) => s.nyckel === nyckel && s.byggd);

/** Sidans `searchParams`, som Next lämnar dem. */
export type Sokparametrar = Record<string, string | string[] | undefined>;

/**
 * Omdirigeringen från en gammal adress (UI-20 till UI-25), anropad överst i sidorna
 * under `/dashboard`, `/settings` och `/admin`. I sidan och inte i layouten: en layout
 * renderas inte om vid navigering i webbläsaren, och vet inte sin adress. Kastar Nexts
 * omdirigering (307, så att växlingen går att backa) när adressen har ett mål som den
 * inloggade får öppna, och gör ingenting annars.
 *
 * - Med båda flaggorna av: ingen fråga alls.
 * - Kund (`CRM_FOR_KUNDER`, läget `crm`): kundens tabell.
 * - Plattformsadmin (`CRM_FOR_ADMIN`): adminens tabell, i det läge adminen står i (adminvy,
 *   demovy, kundbesök). Adminen avgörs med `getPlatformAdmin()`, alltså MED tvåfaktorkravet,
 *   och frågas bara när arbetsytans kontext säger att den inloggade finns i
 *   `platform_admins`: en kund kostar ingen extra fråga. En admin som stoppas av kravet leds
 *   inte om, så att `/settings/tvafaktor` alltid går att nå.
 */
export async function vaxlaTillCrm(vag: string, sokparametrar: Sokparametrar): Promise<void> {
  const kunder = crmForKunder();
  const admin = crmForAdmin();
  if (!kunder && !admin) return;
  const context = await getWorkspaceContext().catch(() => null);
  if (!context) return;
  const sok = new URLSearchParams();
  for (const [nyckel, varde] of Object.entries(sokparametrar)) {
    for (const v of Array.isArray(varde) ? varde : varde === undefined ? [] : [varde]) sok.append(nyckel, v);
  }
  if (context.isPlatformAdmin) {
    // `anvanderCrm` växlar aldrig en admin, så kundens tabell gäller aldrig här.
    if (!admin || !(await getPlatformAdmin())) return;
    const state = await resolveDashboardState();
    const lage = { ...state, isPlatformAdmin: true };
    const mal = omdirigeringAdmin(true, vag, sok, {
      // Tillägget och inställningarnas villkor i den arbetsyta och det läge adminen står i,
      // samma villkor som sidan i det nya prövar (app/crm/installningar/[[...sektion]]/page.tsx).
      crmTillagg: state.addons.includes("crm"),
      sektionByggd: (nyckel) => INSTALLNINGSSEKTIONER.some((s) => s.nyckel === nyckel && sektionTillaten(s, lage)),
      vy: state.vy
    });
    // I adminvyn hör adminen inte hemma i dagens arbetsyta (app/dashboard/layout.tsx): en
    // adress där utan mål leder till Admin-översikten, som dagens leder till /admin.
    const reserv = state.vy === "admin" && /^\/dashboard(\/|$)/.test(vag) ? ADMINSTART_CRM : null;
    const till = mal ?? reserv;
    if (till) redirect(till);
    return;
  }
  if (!kunder) return;
  const vem: Vem = { yta: ytaUr((context.workspace as { settings?: unknown }).settings), plattformsadmin: false };
  const mal = omdirigering(vem, vag, sok, { crmTillagg: (context.workspace.addons ?? []).includes("crm"), sektionByggd });
  if (mal) redirect(mal);
}
