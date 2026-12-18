import { omfangsrubriker } from "@/lib/snajp/omfangsrubriker";
import { NextRequest, NextResponse } from "next/server";
import { proxyWithApiKey } from "@/app/api/snajp-support/_lib";
import { kalenderAterkomstMal, KALENDER_LEVERANTORER } from "@/lib/crm/kalenderkoppling";
import { requireSnajpTenant, SnajpTenantError } from "@/lib/snajp/tenant";
import { appBasUrl } from "@/lib/mail";
// Återadressen byggs ur appens publika adress (SITE_URL/RAILWAY_PUBLIC_DOMAIN), aldrig ur requesten:
// bakom Railways proxy är requestens origin https://localhost:8080 (Anton 2026-12-08).

/**
 * Återanropet från Microsoft eller Google efter samtyckesrutan (planen 2026-12-04,
 * del F steg 4): `/api/kalender/aterkomst/<leverantör>?code=…&state=…`. Adressen
 * registreras hos leverantören och byggs av backenden ur PUBLIK_BAS_URL
 * (snajp-support/app/kalender/leverantor.py: omdirigering).
 *
 * Vägen kräver session: tenanten och användaren kommer ur sessionen, aldrig ur
 * adressen. Koden och tillståndet lämnas vidare till backenden
 * (`POST /api/kalender/kopplingar/aterkomst`) med sessionens användare i
 * X-Snajp-User. Backenden prövar att tillståndet är signerat för just den kunden
 * och den användaren och att det inte använts förut, och byter koden mot nycklar.
 * Klientens hemlighet finns bara där. En annan inloggad användare än den som
 * startade får alltså nej, också med samma länk.
 *
 * Under ett kundbesök kopplas ingenting: användaren är då plattformsadminen.
 * Utfallet går tillbaka till Inställningar › Kalender i adressen (`?kalender=`),
 * så att det står kvar efter omladdningen.
 */

export const runtime = "nodejs";
export const maxDuration = 30;

type Params = { params: Promise<{ leverantor: string }> };

export async function GET(request: NextRequest, { params }: Params) {
  const { leverantor } = await params;
  const tillbaka = (utfall: string) => NextResponse.redirect(new URL(kalenderAterkomstMal(utfall), appBasUrl()));

  if (!KALENDER_LEVERANTORER.includes(leverantor as (typeof KALENDER_LEVERANTORER)[number])) {
    return tillbaka("ej_tillganglig");
  }
  const sok = request.nextUrl.searchParams;
  // Användaren sa nej i samtyckesrutan, eller leverantören avbröt.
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
    "/api/kalender/kopplingar/aterkomst",
    { method: "POST", body: JSON.stringify({ leverantor, kod, tillstand }) },
    tenant.apiKey,
    omfangsrubriker(tenant),
    tenant.isDemo
  );
  if (svar.ok) return tillbaka("kopplad");
  // Ingen JSON (tom kropp, en HTML-sida): det allmänna beskedet.
  const kropp = (await svar.json().catch(() => null)) as { detail?: { kod?: string } } | null;
  return tillbaka(typeof kropp?.detail?.kod === "string" ? kropp.detail.kod : "ogiltigt_tillstand");
}
