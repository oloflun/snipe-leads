/**
 * Förhandsvisningens svar för kalenderkopplingen (planen 2026-12-04, del F), i backendens
 * form (snajp-support/app/api/kalenderkoppling.py):
 *
 * - `GET    /kalender/kopplingar` → `{ kopplingar, leverantorer, testlage }`, aldrig nycklar
 * - `POST   /kalender/kopplingar/{leverantör}/start` → `{ adress }`. Här leder adressen
 *   tillbaka till samma sida med `?kalender=kopplad`, som återanropet gör efter samtycket.
 * - `DELETE /kalender/kopplingar/{id}` → frånkopplingen; Microsoft med var åtkomsten tas bort
 * - `GET    /kalender/vardar` → vem som kan hålla mötena, och vem som gör det nu
 *
 * Lägen i adressen, för bilderna: `?kalenderkoppling=kopplad` (Microsoft 365 kopplad),
 * `?kalenderkoppling=omkoppling` (behöver kopplas om). Utan parametern: inte kopplad. Aldrig i
 * den publika demon. Allt är påhittat (Exempelbolaget AB, domänen .test).
 */
import { arPublikDemo } from "@/lib/crm/forhandsvisning";
import type { Kalenderkoppling, Kopplingssvar } from "@/lib/crm/kalenderkoppling";

const lage = () =>
  typeof window === "undefined" || arPublikDemo(window.location.pathname) ? null : new URLSearchParams(window.location.search).get("kalenderkoppling");

function json(kropp: unknown, status = 200) {
  return new Response(JSON.stringify(kropp), { status, headers: { "Content-Type": "application/json" } });
}

const vanta = (svar: () => Response, ms = 260) => new Promise<Response>((r) => setTimeout(() => r(svar()), ms));

const KIM = "00000000-0000-4000-8000-00000000c001";
const ROBIN = "00000000-0000-4000-8000-00000000c002";

let frankopplad = false;

function kopplingar(): Kalenderkoppling[] {
  const l = lage();
  if (frankopplad || (l !== "kopplad" && l !== "omkoppling")) return [];
  return [
    {
      id: "00000000-0000-4000-8000-00000000ca01",
      leverantor: "microsoft",
      leverantor_namn: "Microsoft 365",
      konto_epost: "kim@exempelbolaget.test",
      behorigheter: ["Calendars.ReadWrite", "offline_access"],
      lage: l === "omkoppling" ? "behover_kopplas_om" : "aktiv",
      senaste_fel: l === "omkoppling" ? "nycklarna_avvisades" : null,
      kopplad_at: new Date(Date.now() - 12 * 864e5).toISOString(),
      aterkallas_hos_leverantoren: false
    }
  ];
}

/** Svarar på kalenderkopplingens vägar, och `null` för allt annat. */
export function svaraKalenderkoppling(url: URL, init?: RequestInit): Promise<Response> | null {
  const v = url.pathname.replace(/^\/api\/snajp-support/, "");
  if (!v.startsWith("/kalender/kopplingar") && v !== "/kalender/vardar") return null;
  const metod = (init?.method ?? "GET").toUpperCase();

  if (v === "/kalender/kopplingar" && metod === "GET") {
    return vanta(() =>
      json({
        kopplingar: kopplingar(),
        leverantorer: [
          { namn: "microsoft", visningsnamn: "Microsoft 365" },
          { namn: "google", visningsnamn: "Google Kalender" }
        ],
        testlage: false
      } satisfies Kopplingssvar)
    );
  }
  const start = v.match(/^\/kalender\/kopplingar\/(microsoft|google|pahittad)\/start$/);
  if (start && metod === "POST") {
    return vanta(() => {
      const tillbaka = new URL(window.location.href);
      tillbaka.searchParams.set("kalender", "kopplad");
      tillbaka.searchParams.set("kalenderkoppling", "kopplad");
      frankopplad = false;
      return json({ adress: tillbaka.pathname + tillbaka.search });
    }, 500);
  }
  if (/^\/kalender\/kopplingar\/[^/]+$/.test(v) && metod === "DELETE") {
    return vanta(() => {
      frankopplad = true;
      return json({
        frankopplad: true,
        leverantor: "microsoft",
        aterkallad: false,
        ta_bort_atkomst_hos: ["https://myapps.microsoft.com", "https://account.live.com/consent/Manage"]
      });
    }, 500);
  }
  if (v === "/kalender/vardar" && metod === "GET") {
    const kopplad = lage() === "kopplad" && !frankopplad;
    return vanta(() =>
      json({
        vardar: [
          { user_id: KIM, email: "kim@exempelbolaget.test", roll: "owner", kalender: kopplad ? "microsoft" : null },
          { user_id: ROBIN, email: "robin@exempelbolaget.test", roll: "member", kalender: null }
        ],
        vard_user_id: KIM
      })
    );
  }
  return null;
}
