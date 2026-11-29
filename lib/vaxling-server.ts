import "server-only";

import { redirect } from "next/navigation";
import { INSTALLNINGSSEKTIONER } from "@/lib/crm/installningar";
import { anvanderCrm, crmForKunder, omdirigering, startsida, ytaUr, type Vem } from "@/lib/vaxling";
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

/** Startsidan för den inloggade: `/dashboard`, eller CRM:ets översikt för en växlad kund. */
export async function startsidaForInloggad(): Promise<string> {
  if (!crmForKunder()) return startsida(null);
  return startsida(await inloggad());
}

/**
 * Startsidan för en användare som just loggat in (lib/actions/auth.ts). Sessionen
 * finns inte i requesten än, så arbetsytan slås upp på id:t. Anroparen har redan
 * avgjort att användaren inte är plattformsadmin.
 */
export async function startsidaForKund(userId: string): Promise<string> {
  if (!crmForKunder()) return startsida(null);
  const arbetsyta = await getWorkspaceForUser(userId).catch(() => null);
  return startsida({ yta: ytaUr((arbetsyta as { settings?: unknown } | null)?.settings), plattformsadmin: false });
}

const sektionByggd = (nyckel: string) => INSTALLNINGSSEKTIONER.some((s) => s.nyckel === nyckel && s.byggd);

/**
 * Omdirigeringen från en gammal adress (UI-20 till UI-24), anropad överst i
 * `/dashboard` och `/settings`. Kastar Nexts omdirigering (307, så att växlingen går
 * att backa) när den inloggade är växlad och adressen har ett mål som finns, och gör
 * ingenting annars.
 */
export async function vaxlaTillCrm(vag: string, sokparametrar: Record<string, string | string[] | undefined>): Promise<void> {
  if (!crmForKunder()) return;
  const context = await getWorkspaceContext().catch(() => null);
  if (!context) return;
  const vem: Vem = { yta: ytaUr((context.workspace as { settings?: unknown }).settings), plattformsadmin: context.isPlatformAdmin };
  const sok = new URLSearchParams();
  for (const [nyckel, varde] of Object.entries(sokparametrar)) {
    for (const v of Array.isArray(varde) ? varde : varde === undefined ? [] : [varde]) sok.append(nyckel, v);
  }
  const mal = omdirigering(vem, vag, sok, { crmTillagg: (context.workspace.addons ?? []).includes("crm"), sektionByggd });
  if (mal) redirect(mal);
}
