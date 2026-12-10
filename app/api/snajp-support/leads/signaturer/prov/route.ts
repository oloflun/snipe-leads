import { NextRequest, NextResponse } from "next/server";
import { getWorkspaceContext } from "@/lib/workspace";
import { proxyAsTenant } from "../../../_auth";

export const runtime = "nodejs";
export const maxDuration = 60;

/**
 * Signaturens testmejl (Inställningar › Mejl › Signatur, Sebbe 2026-12-10).
 *
 * Testmejlet går till den inloggades egen adress. Backenden känner inte
 * användarnas adresser, så adressen läses här ur sessionen och följer med som
 * `X-Snajp-Egen-Adress`. Den generella proxyn skickar aldrig vidare klientens
 * rubriker, och backenden litar på rubriken bara när anropet bär ett
 * användaromfång, som bara servern kan sätta (snajp-support/app/api/leads_signatur.py).
 * Kundbesöket stoppas i proxyn som provmejlet (`UTSKICK_VAGAR` i _auth.ts).
 */
export async function POST(request: NextRequest) {
  const context = await getWorkspaceContext();
  const epost = context?.user.email?.trim();
  if (!context || !epost) {
    return NextResponse.json(
      { detail: { code: "ej_inloggad", message: "You must be signed in.", meddelande: "Du måste vara inloggad." } },
      { status: 401 }
    );
  }
  const body = await request.text();
  return proxyAsTenant("/api/leads/signaturer/prov", {
    method: "POST",
    body: body || undefined,
    headers: { "X-Snajp-Egen-Adress": epost }
  });
}
