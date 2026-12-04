/**
 * Anropen för kundens testläge på adminens kundsida (steg 7, docs/crm/TESTLAGE.md § 2.3):
 *
 * - Läsningen: `GET /api/admin/tenants/{id}/testlage` genom adminproxyn (lib/crm/adminanrop.ts).
 * - Undantaget: `PUT /api/admin/testlage/{id}` (app/api/admin/testlage/[id]/route.ts), som går
 *   till backendens `PUT /api/admin/tenants/{id}/testlage` med master-nyckeln.
 *
 * Grinden sitter på servern (plattformsadmin och master-nyckeln), inte här.
 */
import { CrmFel } from "@/lib/crm/api";
import { adminAnrop } from "@/lib/crm/adminanrop";
import type { Undantagssvar } from "@/lib/crm/admintestlage";
import { testlagekod, testlagetext } from "@/lib/crm/felkoder";
import type { Testlage } from "@/lib/snajp/testlage";

export function lasTestlage(tenantId: string): Promise<Testlage> {
  return adminAnrop<Testlage>(`/tenants/${encodeURIComponent(tenantId)}/testlage`);
}

/** Sätter eller tar bort undantaget. Kastar `CrmFel` med text på båda språken. */
export async function sattUndantag(tenantId: string, undantag: boolean): Promise<Undantagssvar> {
  let svar: Response;
  try {
    svar = await fetch(`/api/admin/testlage/${encodeURIComponent(tenantId)}`, {
      method: "PUT",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ undantag }),
      cache: "no-store"
    });
  } catch {
    throw new CrmFel({ sv: "Det gick inte att nå servern. Försök igen.", en: "The server could not be reached. Try again." }, 0, null);
  }
  const kropp = (await svar.json().catch(() => null)) as (Undantagssvar & { detail?: unknown; error?: unknown }) | null;
  if (svar.ok && kropp) return kropp;
  const d = kropp?.detail;
  const text =
    testlagetext(d) ??
    (svar.status === 404
      ? { sv: "Kunden finns inte i backenden.", en: "The customer does not exist in the backend." }
      : {
          // Proxyns förklaring (till exempel vilken variabel som saknas) är skriven för den som rättar miljön och står på svenska.
          sv: typeof kropp?.error === "string" ? kropp.error : `Undantaget gick inte att spara (${svar.status}).`,
          en: `The exemption could not be saved (${svar.status}).`
        });
  throw new CrmFel(text, svar.status, testlagekod(d));
}
