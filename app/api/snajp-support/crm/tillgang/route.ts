import { NextResponse } from "next/server";
import { tillgangAv } from "@/lib/crm/tillgang";
import { proxyAsTenant } from "../../_auth";

/**
 * Når arbetsytan tillägget Snajp CRM? Skalets fråga (components/crm/app/Tillagg.tsx).
 *
 * Backenden avgör (tillägget, eller en provperiod som inte gått ut), och svarar på
 * `/api/crm/v1/me`: 200, 403 `addon_missing` eller proxyns 409 `ej_aktiverad`. Det
 * är tre väntade besked, inte två fel. Den här vägen frågar åt skalet och svarar
 * 200 med beskedet, så att en Leads-kund utan tillägget inte får ett rött fel i
 * konsolen på varje sida (sett i main 2026-12-01). Ett annat svar (utloggad,
 * backenden nere) skickas vidare som det är.
 *
 * Inloggningen och kundens nyckel bär `proxyAsTenant`, som resten av
 * `/api/snajp-support`. Vägen läser bara, och svarar aldrig med kundens data.
 */

export const runtime = "nodejs";
export const maxDuration = 60;

export async function GET() {
  const svar = await proxyAsTenant("/api/crm/v1/me", { method: "GET" });
  const kropp: unknown = await svar
    .clone()
    .json()
    .catch(() => null);
  const tillgang = tillgangAv(svar.status, kropp);
  if (!tillgang) return svar;

  // Proxyns huvuden följer med (privat, aldrig mellanlagrat, och identitetens huvud, INV-SEC-014).
  const huvud = new Headers(svar.headers);
  huvud.delete("content-length");
  huvud.delete("content-encoding");
  huvud.set("Content-Type", "application/json");
  return NextResponse.json({ tillgang }, { status: 200, headers: huvud });
}
