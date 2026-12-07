import { NextRequest, NextResponse } from "next/server";
import { komprimera } from "@/lib/http/komprimera";
import { arTestkundSlug, mejlsparr } from "@/lib/crm/mejl";
import { requireSnajpTenant } from "@/lib/snajp/tenant";
import { aktivVy } from "@/lib/vy";
import { proxyAsTenant } from "../../_auth";

/**
 * Mejlinställningarnas proxy (planen 2026-12-04, P2 och tillägg A): `GET /api/mejl`,
 * `PUT /api/mejl/val` och `PUT /api/mejl/avsandare/{id}` i backenden
 * (snajp-support/app/api/mejl.py).
 *
 * En egen route, före den generella (`../[...path]/route.ts`), för att valet av hur
 * kunden skickar bara får göras av arbetsytans ägare och admin (tillägg A punkt 2,
 * rolltabellens `mejl`, beslutet 2026-12-06). Alla inloggade läser; en skrivning från
 * någon annan svarar 403 `bara_agare` innan något når
 * backenden (lib/crm/mejl.ts: `mejlsparr`, prövad i mejl.test.ts). Läsrollen och kundbesöket
 * släpps vidare till `proxyAsTenant` och backenden, som svarar med sina egna besked
 * (`lasroll`, `kundbesok`). Den generella proxyn nekar varje annan skrivning av samma väg
 * (`Mejl`, `%6Dejl`, `leads/../mejl`): lib/crm/kvittosparr.ts `EGNA_PROXYER`.
 *
 * Inget här skickar mejl: vägarna står inte i `UTSKICK_VAGAR` (INV-SEC-015).
 */

export const runtime = "nodejs";
export const maxDuration = 60;

function backendPath(path: string[] | undefined, search: string): string {
  const svans = path?.length ? `/${path.map(encodeURIComponent).join("/")}` : "";
  return `/api/mejl${svans}${search}`;
}

/** Spärren för en skrivning, eller null. Utan inloggning svarar `proxyAsTenant` felet (401). */
async function sparr(metod: string): Promise<NextResponse | null> {
  let tenant;
  try {
    tenant = await requireSnajpTenant();
  } catch {
    return null;
  }
  // Adminens demovy bär adminens egen roll och isDemo false, men skriver med
  // demonyckeln: den ska vara lika stängd som demoarbetsytan (P2 fynd 12).
  const nej = mejlsparr(metod, {
    roll: tenant.roll,
    impersonerar: tenant.impersonerar,
    demo: tenant.isDemo || (await aktivVy()).vy === "demo",
    // En testkund bär isDemo tills provperioden startar men väljer ändå (Antons fynd 2026-12-06).
    // Aldrig i adminens demovy: där skrivs med demonyckeln.
    testkund: arTestkundSlug(tenant.slug) && !tenant.impersonerar && (await aktivVy()).vy !== "demo",
  });
  return nej ? NextResponse.json(nej.kropp, { status: nej.status }) : null;
}

type Params = { params: Promise<{ path?: string[] }> };

export async function GET(request: NextRequest, { params }: Params) {
  const { path } = await params;
  return komprimera(request, await proxyAsTenant(backendPath(path, request.nextUrl.search), { method: "GET" }));
}

export async function PUT(request: NextRequest, { params }: Params) {
  const nej = await sparr("PUT");
  if (nej) return nej;
  const { path } = await params;
  const body = await request.text();
  return komprimera(request, await proxyAsTenant(backendPath(path, request.nextUrl.search), { method: "PUT", body: body || undefined }));
}

// Backenden har inga andra metoder under /api/mejl. De står här för att en framtida väg
// inte ska bli skrivbar för alla av misstag: spärren gäller varje skrivning.
export async function POST(request: NextRequest, { params }: Params) {
  const nej = await sparr("POST");
  if (nej) return nej;
  const { path } = await params;
  const body = await request.text();
  return komprimera(request, await proxyAsTenant(backendPath(path, request.nextUrl.search), { method: "POST", body: body || undefined }));
}

export async function PATCH(request: NextRequest, { params }: Params) {
  const nej = await sparr("PATCH");
  if (nej) return nej;
  const { path } = await params;
  const body = await request.text();
  return komprimera(request, await proxyAsTenant(backendPath(path, request.nextUrl.search), { method: "PATCH", body: body || undefined }));
}

export async function DELETE(request: NextRequest, { params }: Params) {
  const nej = await sparr("DELETE");
  if (nej) return nej;
  const { path } = await params;
  return komprimera(request, await proxyAsTenant(backendPath(path, request.nextUrl.search), { method: "DELETE" }));
}
