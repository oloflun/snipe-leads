/**
 * Förhandsvisningens svar för Inställningar › Säkerhet (planen P10, steg 7), med
 * backendens fält ordagrant (snajp-support/app/api/sakerhet.py):
 *
 * - `GET /sakerhet/supportatkomst` → `{ kravs, aktiv, tillaten_till, satt_at }`
 * - `PUT /sakerhet/supportatkomst` `{ dagar: 0 | 1 | 7 | 30 }` → samma; under kundbesök 403
 *   `kundbesok` (servern läser `is_test` som proxyn lägger i kroppen)
 * - `GET /sakerhet/atkomstlogg?limit=` → `{ rader: [{ nar, kanal, atgard, resurs, aktor }] }`
 *
 * Adressen styr läget:
 *
 * - utan parameter: tillståndet krävs inte ännu (flaggan av, som i drift i dag), åtkomsten stängd
 * - `?sakerhet=pa`: krävs, och öppen i sju dagar till
 * - `?sakerhet=utgangen`: krävs, och gick ut i förrgår
 * - `?sakerhet=stangd`: krävs, och aldrig öppnad
 * - `?atkomstlogg=tom`: ingen har varit här
 *
 * Loggen bär supportagentens besök som en rad per ärende (planen 2026-12-13, uppgift 2.6,
 * migration 216): F-058 i dag, och adminens blick på granskarens bilder av ärendet strax efter.
 *
 * Adminens besked när kunden inte gett åtkomst visas med `?supportatkomst=nej` i Byt kund
 * och på kundens sida (Forhandsvisning.tsx: FORHANDSATGARDER).
 */

type Supportatkomst = { kravs: boolean; aktiv: boolean; tillaten_till: string | null; satt_at: string | null };
type Atkomstrad = {
  nar: string;
  kanal: "kundbesok" | "master" | "granskare";
  atgard: "oppna" | "las" | "andra" | "granska";
  resurs: string;
  aktor: "support" | "system" | "agent";
};

const nu = Date.now();
const iso = (timmar: number) => new Date(nu + timmar * 36e5).toISOString();

function param(namn: string): string | null {
  if (typeof window === "undefined") return null;
  return new URLSearchParams(window.location.search).get(namn);
}

function start(): Supportatkomst {
  switch (param("sakerhet")) {
    case "pa":
      return { kravs: true, aktiv: true, tillaten_till: iso(7 * 24 - 3), satt_at: iso(-3) };
    case "utgangen":
      return { kravs: true, aktiv: false, tillaten_till: iso(-46), satt_at: iso(-46 - 24) };
    case "stangd":
      return { kravs: true, aktiv: false, tillaten_till: null, satt_at: null };
    default:
      return { kravs: false, aktiv: false, tillaten_till: null, satt_at: null };
  }
}

let lage: Supportatkomst | null = null;

/**
 * Supportagentens besök för ett ärende och adminens blick på bilderna i dag, ett kundbesök i
 * förrgår och en läsning genom adminytan, nyaste först. Mallar, aldrig id:n.
 */
const RADER: Atkomstrad[] = [
  { nar: iso(-1.5), kanal: "master", atgard: "las", resurs: "/api/admin/plattformsarenden/{arende_id}/granskningar/{granskning_id}/bilder/{vy}", aktor: "support" },
  { nar: iso(-2), kanal: "granskare", atgard: "granska", resurs: "arende:F-058", aktor: "agent" },
  { nar: iso(-26), kanal: "kundbesok", atgard: "las", resurs: "/api/leads/listor/{id}/items", aktor: "support" },
  { nar: iso(-26.1), kanal: "kundbesok", atgard: "andra", resurs: "/api/leads/queue/{id}", aktor: "support" },
  { nar: iso(-26.2), kanal: "kundbesok", atgard: "las", resurs: "/api/leads/queue", aktor: "support" },
  { nar: iso(-26.3), kanal: "kundbesok", atgard: "las", resurs: "/api/inbox", aktor: "support" },
  { nar: iso(-26.4), kanal: "kundbesok", atgard: "oppna", resurs: "arbetsyta:exempelbolaget", aktor: "support" },
  { nar: iso(-50), kanal: "master", atgard: "las", resurs: "/api/admin/prospects/{prospect_id}/kedja", aktor: "support" },
  { nar: iso(-30 * 24), kanal: "master", atgard: "las", resurs: "/api/admin/tenants/{tenant_id}/leads-underlag", aktor: "system" }
];

const json = (kropp: unknown, status = 200) => new Response(JSON.stringify(kropp), { status, headers: { "Content-Type": "application/json" } });
const vanta = (svar: () => Response, ms = 220) => new Promise<Response>((r) => setTimeout(() => r(svar()), ms));

/** Svarar på `/sakerhet/...`, och `null` för allt annat. */
export function svaraSakerhet(url: URL, init?: RequestInit): Promise<Response> | null {
  const v = url.pathname.replace("/api/snajp-support", "");
  if (!v.startsWith("/sakerhet/")) return null;
  const metod = (init?.method ?? "GET").toUpperCase();
  lage ??= start();

  if (v === "/sakerhet/supportatkomst" && metod === "GET") {
    const nuvarande = lage;
    return vanta(() => json(nuvarande));
  }
  if (v === "/sakerhet/supportatkomst" && metod === "PUT") {
    if (param("besok") === "1") {
      // Kundbesöket: proxyn lägger `is_test` i kroppen och backenden nekar (sakerhet.py).
      return vanta(() =>
        json(
          {
            detail: {
              code: "kundbesok",
              meddelande: "Du tittar som kunden. Supportåtkomsten ändras bara av kunden själv.",
              message: "You are viewing as the customer. Only the customer changes the support access."
            }
          },
          403
        )
      );
    }
    let dagar: unknown = null;
    try {
      dagar = (JSON.parse(String(init?.body ?? "{}")) as { dagar?: unknown }).dagar;
    } catch {
      dagar = null;
    }
    if (dagar !== 0 && dagar !== 1 && dagar !== 7 && dagar !== 30) {
      return vanta(() => json({ detail: [{ loc: ["body", "dagar"], msg: "Input should be 0, 1, 7 or 30", type: "literal_error" }] }, 422));
    }
    const tid = new Date().toISOString();
    lage = {
      kravs: lage.kravs,
      aktiv: dagar !== 0,
      // Stängt: ingen tid, som i backenden (supportatkomst.till_for ger None för 0 dagar).
      tillaten_till: dagar === 0 ? null : new Date(Date.now() + dagar * 864e5).toISOString(),
      satt_at: tid
    };
    const nytt = lage;
    return vanta(() => json(nytt), 420);
  }
  if (v === "/sakerhet/atkomstlogg" && metod === "GET") {
    const limit = Math.max(1, Math.min(Number(url.searchParams.get("limit") ?? 100) || 100, 500));
    const rader = param("atkomstlogg") === "tom" ? [] : RADER.slice(0, limit);
    return vanta(() => json({ rader }));
  }
  return vanta(() => json({ detail: "Not Found" }, 404));
}
