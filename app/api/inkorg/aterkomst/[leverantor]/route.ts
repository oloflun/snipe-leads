import { omfangsrubriker } from "@/lib/snajp/omfangsrubriker";
import { NextRequest, NextResponse } from "next/server";
import { proxyWithApiKey } from "@/app/api/snajp-support/_lib";
import { arInkorgsleverantor, inkorgAterkomstMal } from "@/lib/crm/inkorgkoppling";
import { requireSnajpTenant, SnajpTenantError } from "@/lib/snajp/tenant";
import { appBasUrl } from "@/lib/mail";
// Återadressen byggs ur appens publika adress (SITE_URL/RAILWAY_PUBLIC_DOMAIN), aldrig ur requesten:
// bakom Railways proxy är requestens origin https://localhost:8080 (Anton 2026-12-08).

/**
 * Återanropet från Google eller Microsoft när kunden loggat in för att koppla
 * sin inkorg (Buddy 2026-12-08): `/api/inkorg/aterkomst/<leverantör>?code=…&state=…`.
 * Adressen registreras hos leverantören och byggs av backenden ur PUBLIK_BAS_URL
 * (snajp-support/app/email_pipeline/inkorg_oauth.py: omdirigering).
 *
 * Samma mönster som kalenderns återanrop: vägen kräver session, tenanten och
 * användaren kommer ur sessionen, och koden och tillståndet lämnas till backenden
 * (`POST /api/inbox/oauth/aterkomst`), som prövar att tillståndet är signerat för
 * just den kunden och byter koden mot nycklar. Klientens hemlighet finns bara där.
 * Utfallet går tillbaka till Inställningar › Mejl i adressen (`?inkorg=`).
 */

export const runtime = "nodejs";
export const maxDuration = 30;

type Params = { params: Promise<{ leverantor: string }> };

export async function GET(request: NextRequest, { params }: Params) {
  const { leverantor } = await params;
  const tillbaka = (utfall: string) => NextResponse.redirect(new URL(inkorgAterkomstMal(utfall), appBasUrl()));

  if (!arInkorgsleverantor(leverantor)) return tillbaka("ej_tillganglig");
  const sok = request.nextUrl.searchParams;
  // Kunden sa nej i samtyckesrutan, eller leverantören avbröt.
  if (sok.get("error")) return tillbaka("nekad_av_leverantoren");
  const kod = sok.get("code") ?? "";
  const tillstand = sok.get("state") ?? "";
  if (!kod || !tillstand) return tillbaka("ogiltigt_tillstand");

  let tenant;
  try {
    tenant = await requireSnajpTenant();
  } catch (fel) {
    if (fel instanceof SnajpTenantError && fel.kod === "ej_inloggad") {
      // Utan session: logga in och börja om. Koden får inte ligga kvar i en adress.
      return NextResponse.redirect(new URL("/login", appBasUrl()));
    }
    return tillbaka("ogiltigt_tillstand");
  }
  if (tenant.impersonerar) return tillbaka("kundbesok");
  // Granskarens session (K2) kopplar ingenting: den läser bara, vilken roll rapportören än har.
  if (tenant.granskare) return tillbaka("ogiltigt_tillstand");

  const svar = await proxyWithApiKey(
    "/api/inbox/oauth/aterkomst",
    { method: "POST", body: JSON.stringify({ leverantor, kod, tillstand }) },
    tenant.apiKey,
    omfangsrubriker(tenant),
    tenant.isDemo
  );
  if (svar.ok) return tillbaka("kopplad");
  const kropp = (await svar.json().catch(() => null)) as { detail?: { kod?: string } } | null;
  return tillbaka(typeof kropp?.detail?.kod === "string" ? kropp.detail.kod : "ogiltigt_tillstand");
}
