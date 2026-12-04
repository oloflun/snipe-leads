import { NextRequest, NextResponse } from "next/server";
import { backendBas } from "@/app/api/snajp-support/_lib";

/**
 * Snajp CRM:s publika API på webbens egen domän: `https://<domän>/api/crm/v1/...`.
 *
 * Antons beställning 2026-12-04: "Se även till att vi kan tillhandahålla faktiska API-nycklar för
 * varje kund som de hittar bland sina inställningar, istället för 'X-api key' och att det faktiskt
 * fungerar att använda dem." Förut visade Synk › API bara `/api/crm/v1` utan värd, och API:t svarade
 * bara på API-tjänstens interna adress (docs/crm/KOPPLINGAR-VERIFIERING-2026-12-03.md, rad 52). Den
 * här vägen ger kunden en adress som fungerar utan en egen DNS-post: samma domän som appen.
 *
 * Vägen är en genomgång och avgör ingenting själv. Backendens `require_crm_nyckel` prövar nyckeln,
 * omfånget, tillägget och taket (snajp-support/app/api/crm_v1.py: `kraev`). Två spärrar här:
 *
 * - Bara en kunds CRM-nyckel (`snajp_crm_…`) går igenom. Plattformens egna nycklar (master, intern,
 *   demo) och kundernas appnycklar ska aldrig kunna användas genom en publik väg.
 * - Bara `/api/crm/v1/...` nås, aldrig någon annan del av backenden.
 *
 * Ingen session och ingen kaka läses eller skickas vidare: anropet bär bara kundens nyckel. Routen är
 * alltså anonym med flit i INV-SEC-010:s mening (tests/invariants/test_inv_sec_010.py): skyddet är
 * nyckeln, inte inloggningen.
 */

export const dynamic = "force-dynamic";

/** Prefixet på en kunds CRM-nyckel (snajp-support/app/crm/nycklar.py). */
const CRM_PREFIX = "snajp_crm_";
/** Rubriker från klienten som backenden läser. Allt annat stannar här. */
const IN_RUBRIKER = ["content-type", "accept", "idempotency-key", "if-match", "if-none-match"];
/** Rubriker från backenden som kunden behöver. */
const UT_RUBRIKER = ["content-type", "content-disposition", "location", "retry-after", "x-ratelimit-limit", "x-ratelimit-remaining", "etag", "x-request-id"];
const TIDSGRANS_MS = 60_000;
const MAX_KROPP = 11 * 1024 * 1024;

function fel(status: number, code: string, message: string, meddelande: string) {
  return NextResponse.json({ detail: { code, message, meddelande } }, { status, headers: { "Cache-Control": "no-store" } });
}

async function vidare(request: NextRequest, { params }: { params: Promise<{ path?: string[] }> }): Promise<Response> {
  const nyckel = (request.headers.get("x-api-key") ?? "").trim();
  if (!nyckel) {
    return fel(401, "key_missing", "Send your Snajp CRM key in the X-API-Key header.", "Skicka er Snajp CRM-nyckel i rubriken X-API-Key.");
  }
  if (!nyckel.startsWith(CRM_PREFIX)) {
    return fel(401, "key_invalid", "Only a Snajp CRM key (snajp_crm_…) works here. Create one under Sync › API.", "Bara en Snajp CRM-nyckel (snajp_crm_…) fungerar här. Skapa en under Synk › API.");
  }

  const delar = (await params).path ?? [];
  if (delar.some((d) => d === ".." || d === "." || d.includes("/") || d.includes("\\"))) {
    return fel(400, "bad_path", "The path is not valid.", "Sökvägen är inte giltig.");
  }
  const vag = `/api/crm/v1${delar.length ? `/${delar.map(encodeURIComponent).join("/")}` : ""}${request.nextUrl.search}`;

  const metod = request.method.toUpperCase();
  let kropp: ArrayBuffer | undefined;
  if (metod !== "GET" && metod !== "HEAD") {
    if (Number(request.headers.get("content-length") ?? "0") > MAX_KROPP) {
      return fel(413, "body_too_large", "The request body is larger than 10 MB.", "Anropets kropp är större än 10 MB.");
    }
    kropp = await request.arrayBuffer();
    if (kropp.byteLength > MAX_KROPP) {
      return fel(413, "body_too_large", "The request body is larger than 10 MB.", "Anropets kropp är större än 10 MB.");
    }
  }

  const rubriker: Record<string, string> = { "X-API-Key": nyckel };
  for (const r of IN_RUBRIKER) {
    const v = request.headers.get(r);
    if (v) rubriker[r] = v;
  }

  let svar: Response;
  try {
    svar = await fetch(`${backendBas()}${vag}`, {
      method: metod,
      headers: rubriker,
      body: kropp && kropp.byteLength ? kropp : undefined,
      signal: AbortSignal.timeout(TIDSGRANS_MS),
      cache: "no-store",
      redirect: "manual"
    });
  } catch {
    return fel(503, "unavailable", "Snajp CRM did not answer. Try again in a minute.", "Snajp CRM svarade inte. Försök igen om en minut.");
  }

  const ut = new Headers({ "Cache-Control": "no-store" });
  for (const r of UT_RUBRIKER) {
    const v = svar.headers.get(r);
    if (v) ut.set(r, v);
  }
  const data = metod === "HEAD" || svar.status === 204 ? null : await svar.arrayBuffer();
  return new Response(data, { status: svar.status, headers: ut });
}

export const GET = vidare;
export const HEAD = vidare;
export const POST = vidare;
export const PUT = vidare;
export const PATCH = vidare;
export const DELETE = vidare;
