/**
 * Förhandsvisningens svar för översiktens Kom igång (steg 5.12). Samma form som backenden:
 *
 * - `GET /api/snajp-support/usage?days=` → `{ dagar: [{ datum, korningar, korningar_test, tokens_in, tokens_out }], budget: { tak, forbrukat_24h } }`
 *   (usage.py, `daily_support_usage`; dagar utan körningar saknas)
 * - `GET /kb` → `{ tenant_name, articles }` och `GET /kb/forslag` → `{ skanning, forslag }` (kb.py)
 * - `GET /leads/korningar?limit=` → `{ korningar }`, `/leads/konversationer`, `/leads/queue`, `/leads/uppgifter`,
 *   `/analytics/weekly` och `/support/oversikt` som en arbetsyta utan aktivitet ser dem
 *
 * Lägena i adressen (`?komigang=`), aldrig i den publika demon (/demo):
 * - `ny`: inget gjort. Inga körningar, tom kunskapsbas (bara exempelraderna), ingen skanning.
 * - `halv`: kunskapsbasen har kundens egna artiklar och skanningen lämnat tre förslag. Ingen körning än.
 * - `pagar`: webbplatsskanningen från onboardingen pågår; den blir klar efter tolv sekunder med två förslag.
 * Utan läge: en kund som kört (kortet visas inte), och `/usage` svarar med kundtjänstens dagar.
 *
 * Påhittade data, märkta som exempel här och bara här.
 */
import { arPublikDemo } from "@/lib/crm/forhandsvisning";
import { readJsonBody } from "@/lib/http/json";
import { svaraOversikt } from "./oversikt";

type Lage = "ny" | "halv" | "pagar";

const nu = Date.now();
const iso = (minuter: number) => new Date(nu - minuter * 6e4).toISOString();
const datum = (dagar: number) => new Date(nu - dagar * 864e5).toISOString().slice(0, 10);

function json(kropp: unknown, status = 200) {
  return new Response(JSON.stringify(kropp), { status, headers: { "Content-Type": "application/json" } });
}
const vanta = (svar: () => unknown, ms = 180) => new Promise<Response>((r) => setTimeout(() => r(json(svar())), ms));

function lage(): Lage | null {
  if (typeof window === "undefined" || arPublikDemo(window.location.pathname)) return null;
  const v = new URLSearchParams(window.location.search).get("komigang");
  return v === "ny" || v === "halv" || v === "pagar" ? v : null;
}

/** Exempelraderna en ny testarbetsyta får (`is_placeholder`): de räknas inte som kundens egna. */
const EXEMPEL = [
  { id: "kbx-1", title: "Exempel: Leveranstider", content: "Exempel: Vi levererar inom tre arbetsdagar.", category: "leverans", source_url: null, giltig_till: null, is_placeholder: true, created_at: iso(60 * 24) },
  { id: "kbx-2", title: "Exempel: Returer", content: "Exempel: Varor kan returneras inom 30 dagar.", category: "retur_reklamation", source_url: null, giltig_till: null, is_placeholder: true, created_at: iso(60 * 24) }
];
const EGNA = [
  { id: "kbe-1", title: "Öppettider", content: "Exempel: Kundtjänsten svarar vardagar 08 till 17.", category: "ovrigt", source_url: null, giltig_till: null, is_placeholder: false, created_at: iso(90) },
  { id: "kbe-2", title: "Priser och villkor", content: "Exempel: Priserna gäller tills vidare och anges utan moms.", category: "betalning", source_url: null, giltig_till: null, is_placeholder: false, created_at: iso(80) },
  { id: "kbe-3", title: "Fakturafrågor", content: "Exempel: Fakturan skickas med e-post och betalas inom 30 dagar.", category: "betalning", source_url: null, giltig_till: null, is_placeholder: false, created_at: iso(70) }
];

const forslag = (id: string, title: string, content: string, category: string, sida: string) => ({
  id,
  title,
  content,
  category,
  source_url: `https://exempelbolaget.test/${sida}`,
  confidence: 0.72,
  varningar: [],
  kalla: "skanning"
});

const skanning = (status: "pagar" | "klar", antal: number) => ({
  id: "skan-1",
  webbplats: "https://www.exempelbolaget.test",
  status,
  startad_av: "onboarding",
  sidor: status === "klar" ? 11 : null,
  lasbara_sidor: status === "klar" ? 10 : null,
  forslag: antal,
  redan_fanns: 0,
  fel: null,
  startad_at: iso(4),
  klar_at: status === "klar" ? iso(1) : null
});

/** När skanningen i läget `pagar` blir klar: tolv sekunder efter första frågan. */
let klarVid: number | null = null;

/** Kundtjänstens dagar för en kund som kört: tre veckor med körningar och några testkörningar. */
function usagedagar() {
  return Array.from({ length: 21 }, (_, i) => ({ datum: datum(i), korningar: 6 + ((i * 7) % 9), korningar_test: i % 5 === 0 ? 2 : 0, tokens_in: 52_000 + i * 900, tokens_out: 9_400 + i * 150 }));
}

/** Översiktens svar för en arbetsyta utan aktivitet: samma form som svaret med aktivitet, med nollor. */
async function nollat(url: URL, init: RequestInit | undefined, nolla: (kropp: Record<string, unknown>) => unknown): Promise<Response> {
  const svar = await svaraOversikt(url, init);
  if (!svar) return json({ detail: "Not Found" }, 404);
  const kropp = await readJsonBody<Record<string, unknown>>(svar);
  return json(nolla(kropp ?? {}));
}

/** Svarar på Kom igångs vägar, och `null` för allt annat. */
export function svaraKomIgang(url: URL, init?: RequestInit): Promise<Response> | null {
  const metod = (init?.method ?? "GET").toUpperCase();
  if (metod !== "GET" || !url.pathname.startsWith("/api/snajp-support/")) return null;
  const v = url.pathname.slice("/api/snajp-support".length);
  const l = lage();

  if (v === "/usage") return vanta(() => ({ dagar: l ? [] : usagedagar(), budget: { tak: 400_000, forbrukat_24h: l ? 0 : 61_200 } }));
  if (!l) return null;

  if (v === "/kb") return vanta(() => ({ tenant_name: "Exempelbolaget AB", articles: l === "halv" ? [...EGNA] : [...EXEMPEL] }));
  if (v === "/kb/forslag") {
    if (l === "ny") return vanta(() => ({ skanning: null, forslag: [] }));
    if (l === "halv") {
      return vanta(() => ({
        skanning: skanning("klar", 3),
        forslag: [
          forslag("fk-1", "Leveranstid till norra Sverige", "Exempel: Leveranser norr om Sundsvall tar en dag extra.", "leverans", "leverans"),
          forslag("fk-2", "Garanti på tillbehör", "Exempel: Tillbehör har ett års garanti.", "garanti", "garanti"),
          forslag("fk-3", "Byte av storlek", "Exempel: Storleken går att byta kostnadsfritt inom 14 dagar.", "retur_reklamation", "byten")
        ]
      }));
    }
    klarVid ??= Date.now() + 12_000;
    const klar = Date.now() >= klarVid;
    return vanta(() =>
      klar
        ? {
            skanning: skanning("klar", 2),
            forslag: [
              forslag("fp-1", "Öppettider för kundtjänst", "Exempel: Kundtjänsten svarar vardagar 08 till 17.", "ovrigt", "kontakt"),
              forslag("fp-2", "Frakt och leverans", "Exempel: Fri frakt över 500 kronor.", "leverans", "frakt")
            ]
          }
        : { skanning: skanning("pagar", 0), forslag: [] }
    );
  }
  if (v === "/leads/korningar") return vanta(() => ({ korningar: [] }));
  if (v === "/leads/uppgifter") return vanta(() => ({ uppgifter: [] }));
  if (v === "/leads/queue") return vanta(() => ({ items: [] }));
  if (v === "/leads/konversationer") {
    return vanta(() => ({
      konversationer: [],
      antal: { alla: 0, att_gora: 0, utkast: 0, svarat: 0, mote: 0, aterkom: 0, ej_intresserad: 0, kontakta_inte: 0 },
      sammanfattning: { nya_svar: 0, utkast_vantar: 0, moten: 0, aterkom_idag: 0 }
    }));
  }
  if (v === "/analytics/weekly") {
    return nollat(url, init, (k) => ({
      ...k,
      weeks: ((k.weeks as Record<string, unknown>[]) ?? []).map((w) => ({ ...w, new_leads: 0, replies: 0, sent: 0, tickets: 0, resolved: 0, escalated: 0 }))
    }));
  }
  if (v === "/support/oversikt") {
    return nollat(url, init, (k) => {
      const noll = { inkomna: 0, auto: 0, godkant: 0, manniska: 0, vantar: 0, svarstid_median: null, inom_timme: null, kb_traff: null };
      const drift = (k.drift ?? {}) as Record<string, unknown>;
      return {
        ...k,
        veckor: ((k.veckor as Record<string, unknown>[]) ?? []).map((w) => ({ ...w, inkomna: 0, besvarade: 0, eskalerade: 0, svarstid_median: null })),
        nu: noll,
        forra: noll,
        kategorier: [],
        svarstider: ((k.svarstider as Record<string, unknown>[]) ?? []).map((h) => ({ ...h, antal: 0 })),
        vantande: { antal: 0, aldsta: null },
        kb_luckor: { antal: 0, rader: [] },
        drift: { ...drift, korningar: 0, tokens_in: 0, tokens_out: 0, cache: 0, kb_artiklar: l === "halv" ? EGNA.length : EXEMPEL.length }
      };
    });
  }
  return null;
}
