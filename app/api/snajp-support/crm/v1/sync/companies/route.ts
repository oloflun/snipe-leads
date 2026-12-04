import { NextRequest } from "next/server";
import { requireSnajpTenant, type SnajpTenant } from "@/lib/snajp/tenant";
import { tenantfel, vidarebefordraBilaga } from "../../../_binar";

/**
 * En CSV-export till CRM:et ur gränssnittet (Synk › anslutningen › Ladda upp fil, Anton 2026-12-04:
 * kunder utan utvecklare ska kunna koppla sitt eget CRM). Filen går vidare som den är, bytes och
 * innehållstyp orörda: backenden läser UTF-8, UTF-16, Windows-1252, Mac Roman och CP850
 * (snajp-support/app/api/crm_v1.py: `_las_sats`). Den vanliga proxyn läser kroppen som text och
 * skickar JSON, vilket hade förstört en Excel-export i Windows-1252.
 *
 * Grinden: `requireSnajpTenant` (inloggad, kundens egen nyckel). Läsrollen och kundbesöket skriver
 * inte (`vidarebefordraBilaga`). Bara POST; `?connection=` följer med.
 */
export const runtime = "nodejs";
export const maxDuration = 60;

export async function POST(request: NextRequest) {
  let tenant: SnajpTenant;
  try {
    tenant = await requireSnajpTenant();
  } catch (orsak) {
    return tenantfel(orsak);
  }
  return vidarebefordraBilaga(request, tenant, `/api/crm/v1/sync/companies${request.nextUrl.search}`, "POST");
}
