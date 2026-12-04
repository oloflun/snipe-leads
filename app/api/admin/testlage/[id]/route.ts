import { NextRequest, NextResponse } from "next/server";
import { getPlatformAdmin } from "@/lib/auth/admin";
import { proxyWithApiKey } from "@/app/api/snajp-support/_lib";

/**
 * Plattformsadminens undantag från testläget (steg 7, docs/crm/TESTLAGE.md § 2.3):
 * `PUT /api/admin/testlage/{tenant_id}` med `{ "undantag": true | false }` går till
 * backendens `PUT /api/admin/tenants/{tenant_id}/testlage`. Läsningen
 * (`GET /api/admin/tenants/{id}/testlage`) går genom den vanliga adminproxyn
 * (`app/api/admin/[...path]`), som med flit bara tar GET: det här är en egen väg för
 * en enda skrivning, med samma två grindar som proxyn.
 *
 * 1. `getPlatformAdmin()` på servern. Den som inte är plattformsadmin får 404, inte 403
 *    (ett 403 bekräftar att ytan finns).
 * 2. Master-nyckeln finns bara här, och backendens `/api/admin/*` kräver den själv.
 *    `proxyWithApiKey` lägger adminens id i `X-Snajp-Admin`, så att åtkomstloggen och
 *    plattformsloggens händelse (`admin.testlage`) säger vem som undantog kunden.
 *
 * Kroppen byggs om här: bara `undantag` som bool går vidare, aldrig klientens kropp
 * som den är. Backendens svar (läget efter skrivningen och `andrat`, eller 404, 409
 * `inte_testkund`, 422) lämnas som det är.
 */

export const runtime = "nodejs";
export const maxDuration = 60;

const NOT_FOUND = NextResponse.json({ error: "Hittades inte." }, { status: 404 });
const UUID = /^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$/i;

type Params = { params: Promise<{ id: string }> };

export async function PUT(request: NextRequest, { params }: Params) {
  if (!(await getPlatformAdmin())) return NOT_FOUND;
  const { id } = await params;
  if (!UUID.test(id)) return NOT_FOUND;

  const kropp = (await request.json().catch(() => null)) as { undantag?: unknown } | null;
  if (typeof kropp?.undantag !== "boolean") {
    return NextResponse.json({ error: "Kroppen ska vara { undantag: true | false }." }, { status: 422 });
  }

  const masterKey = process.env.SNAJP_MASTER_API_KEY;
  if (!masterKey) {
    return NextResponse.json(
      { error: "SNAJP_MASTER_API_KEY är inte satt i den här miljön. Adminvyn kan inte nå backenden förrän den finns.", configured: false },
      { status: 503 }
    );
  }

  const svar = await proxyWithApiKey(
    `/api/admin/tenants/${encodeURIComponent(id)}/testlage`,
    { method: "PUT", body: JSON.stringify({ undantag: kropp.undantag }) },
    masterKey
  );
  svar.headers.set("X-Content-Type-Options", "nosniff");
  return svar;
}
