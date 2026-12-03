/**
 * Adminens läsningar i Snajp CRM (steg 5.14): SAMMA läsproxy som dagens adminyta,
 * `/api/admin/[...path]` (AD-013). Ingen ny ändpunkt och ingen väg genom kundproxyn.
 *
 * Proxyn tar bara GET, kräver `getPlatformAdmin()` (annars 404) och
 * `SNAJP_MASTER_API_KEY` (annars 503), och backendens `/api/admin/*` kräver själv
 * master-nyckeln. Den här filen är bara hämtningen; grinden sitter där.
 */
import { CrmFel } from "@/lib/crm/api";
import { readJsonBody } from "@/lib/http/json";

/**
 * Hämtar `/api/admin<vag>` och lämnar fältet `nyckel` ur svaret (`{ tenants }`,
 * `{ events }`, `{ arenden }`). Ett fel blir ett `CrmFel` med texten på båda språken;
 * proxyns egen förklaring (till exempel vilken variabel som saknas) står kvar på svenska,
 * som i dagens adminyta, eftersom den är skriven för den som rättar miljön.
 *
 * Utan `nyckel` lämnas hela svaret, för en väg vars svar inte ligger under en nyckel
 * (`/tenants/{id}/demolank`: `{ besokare, totalt, resultat }`).
 */
export async function adminAnrop<T>(vag: string, nyckel?: string): Promise<T> {
  const svar = await fetch(`/api/admin${vag}`, { cache: "no-store" });
  // Ett tomt svar, HTML från en backend som vaknar eller en trasig kropp blir ett fel med status, aldrig ett kast ur .json().
  const kropp = await readJsonBody<Record<string, unknown>>(svar).catch(() => null);
  if (!svar.ok || !kropp) {
    // Proxyn skriver sina fel i `error`, backenden sina i `detail` ("Körningen finns inte.", "Kunden finns inte.").
    const forklaring = typeof kropp?.error === "string" ? kropp.error : typeof kropp?.detail === "string" ? kropp.detail : null;
    throw new CrmFel(
      {
        sv: forklaring ?? `Adminvyn fick inget svar från backenden (${svar.status}).`,
        en: `The admin view got no answer from the backend (${svar.status}).`
      },
      svar.status,
      null
    );
  }
  return (nyckel === undefined ? kropp : kropp[nyckel]) as T;
}
