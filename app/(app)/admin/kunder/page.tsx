import { redirect } from "next/navigation";
import { KunderVy } from "@/components/crm/app/admin/kunder/KunderVy";
import { ARENDE_PARAM, arendeUrAdress } from "@/lib/crm/adminfelrapporter";
import { APPENS_BAS, adress } from "@/lib/crm/adress";
import type { Sokparametrar } from "@/lib/crm/omdirigering-server";

/**
 * Kunder (steg 5.15, AD-030 till AD-036). Bara plattformsadmin: grinden står i
 * `app/(app)/admin/layout.tsx`. Vyn hämtar själv genom adminproxyn (`/api/admin/tenants`),
 * så att samma vy går att visa i förhandsvisningen.
 *
 * Mejlet om ett eskalerat ärende (snajp-support/app/notifications/prioriterat_mejl.py,
 * `arendelank`) pekar hit med `?arende=<id>`. Listan över eskalerade ärenden står på
 * Admin-översikten, under talet Eskalerade ärenden (components/crm/app/admin/Felrapportlistor.tsx),
 * så länken leds dit med samma id.
 */
export default async function Page({ searchParams }: Readonly<{ searchParams: Promise<Sokparametrar> }>) {
  const varde = (await searchParams)[ARENDE_PARAM];
  const arende = arendeUrAdress(Array.isArray(varde) ? varde[0] : varde);
  if (arende) redirect(adress(APPENS_BAS, `admin?${ARENDE_PARAM}=${encodeURIComponent(arende)}`));
  return <KunderVy />;
}
