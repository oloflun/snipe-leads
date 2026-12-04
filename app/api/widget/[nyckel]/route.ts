import { NextResponse, type NextRequest } from "next/server";
import { arProduktion } from "@/lib/miljo";
import { getTenantByPublicKey } from "@/lib/tenants";
import { corsOrigin, tolkaExtraOrigins, widgetKonfig } from "@/lib/tenants/widget";

/**
 * Widgetens inställningar: GET /api/widget/<publik nyckel>.
 *
 * public/widget.js hämtar dem från kundens sajt när sidan är färdigladdad,
 * så att knappen får kundens färg och reservläget kundens kontaktvägar UTAN
 * att chatten (iframen) behöver laddas. Före 2026-11-30 kom färgen från
 * iframen, vilket tvingade den att laddas på varje sidvisning hos kunden.
 *
 * ANONYM MED FLIT (INV-SEC-010, ANON_ALLOWLIST). Den som frågar är kundens
 * besökare, som aldrig loggar in, och frågan ställs innan någon chatt finns.
 * Svaret är offentligt till sitt innehåll (lib/tenants/widget.ts,
 * widgetKonfig): färger, visningsnamn, inbjudans text och kontaktvägar som
 * redan står på kundens sajt. Ingen nyckel, ingen slug, inget ur databasen
 * och inget anrop till backenden — registret är ren kod, så svaret tål att
 * backenden är nere. CORS släpper ändå bara igenom kundens egna domäner:
 * ingen annan har anledning att läsa det.
 */

function extraOrigins(): string[] {
  // Förhandsvisningar och lokal utveckling. Aldrig i produktion: där är
  // kundens lista hela sanningen.
  return arProduktion() ? [] : tolkaExtraOrigins(process.env.WIDGET_DEV_ORIGINS);
}

function huvuden(request: NextRequest, nyckel: string): Headers {
  const tenant = getTenantByPublicKey(nyckel);
  const headers = new Headers({
    // Samma korta cache som widget.js: en ändrad färg eller text ska nå
    // kundens besökare inom minuter.
    "Cache-Control": "public, max-age=300",
    Vary: "Origin",
    "X-Robots-Tag": "noindex, nofollow"
  });
  const tillaten = corsOrigin(tenant, request.headers.get("origin"), extraOrigins());
  if (tillaten) {
    headers.set("Access-Control-Allow-Origin", tillaten);
  }
  return headers;
}

export async function GET(request: NextRequest, context: { params: Promise<{ nyckel: string }> }) {
  const { nyckel } = await context.params;
  const tenant = getTenantByPublicKey(nyckel);
  const headers = huvuden(request, nyckel);
  if (!tenant) {
    return NextResponse.json({ error: "Okänd nyckel.", message: "Unknown key." }, { status: 404, headers });
  }
  return NextResponse.json(widgetKonfig(tenant), { headers });
}

export async function OPTIONS(request: NextRequest, context: { params: Promise<{ nyckel: string }> }) {
  const { nyckel } = await context.params;
  const headers = huvuden(request, nyckel);
  headers.set("Access-Control-Allow-Methods", "GET");
  return new NextResponse(null, { status: 204, headers });
}
