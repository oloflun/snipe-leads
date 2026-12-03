import { redirect } from "next/navigation";
import { ADMINSTART, STARTSIDA } from "@/lib/crm/adress";
import { sokstrang, type Sokparametrar } from "@/lib/crm/omdirigering-server";
import { resolveDashboardState } from "@/lib/data/dashboard";

export const dynamic = "force-dynamic";

/**
 * Roten `/dashboard`: startsidan för den inloggade. Hit leder inloggningen, onboardingen,
 * 404-sidans länk, lösenordsbytet och proxyn för en inloggad på `/login`.
 *
 * - En plattformsadmin i sin egen adminvy (inte demovyn, inte ett kundbesök) landar på
 *   Admin-översikten (`/admin`), som `startsidaForInloggad` ledde adminen före steg 7
 *   (granskningen av steg 7, fynd 6). Bara roten: den som själv går till
 *   `/dashboard/oversikt` stannar där.
 * - Alla andra landar på översikten. Sökparametrarna följer med (en gammal länk till `/dashboard?…`).
 *
 * Ingen slinga: adminytans layout (app/(app)/admin/layout.tsx) skickar hit bara den som inte är
 * plattformsadmin (räknat med tvåfaktorkravet) och demovyn, och ingen av dem leds tillbaka till
 * `/admin` här. Leads- och Supportgrindarna (dashboard/leads/layout.tsx, dashboard/support/layout.tsx)
 * leder till översikten, inte hit. `resolveDashboardState()` avgör adminen fail closed.
 */
export default async function Page({ searchParams }: Readonly<{ searchParams: Promise<Sokparametrar> }>) {
  const fraga = sokstrang(await searchParams).toString();
  const state = await resolveDashboardState();
  const start = state.isPlatformAdmin && state.vy === "admin" && !state.impersonation ? ADMINSTART : STARTSIDA;
  redirect(fraga ? `${start}?${fraga}` : start);
}
