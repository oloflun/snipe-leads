/**
 * Förhandsvisningens svar för tillägget Spårad webbplatslänk (docs/crm/SPARAD-LANK.md):
 *
 * - `GET  /leads/webblank` → inställningen, skriptets läge och besökarna
 * - `POST /leads/webblank/prov` → `{ lank }`, kundens sida med en provtoken
 * - händelserna `webbesok` i två leads historik (svar/iris.ts läser `webbesokFor`)
 *
 * Adressen styr läget, bara i förhandsvisningen och aldrig i den publika demon (/demo), som
 * saknar tillägget:
 *
 * - utan parameter: tillägget finns, adressen är sparad och raden på sajten har hörts av
 * - `?webblank=tyst`: tillägget finns men raden har inte hörts av, och inga besök än
 * - `?webblank=av`: tillägget saknas (`{ tillagg: false }`), och sidan är som förut
 *
 * Påhittade bolag och adresser (domänen .test), samma som svar/iris.ts.
 */

import { arPublikDemo } from "@/lib/crm/forhandsvisning";
import { BOLAG } from "./iris-utkast";

type Lage = "pa" | "tyst" | "av";

function lage(): Lage {
  if (typeof window === "undefined" || arPublikDemo(window.location.pathname)) return "av";
  const v = new URLSearchParams(window.location.search).get("webblank");
  return v === "av" ? "av" : v === "tyst" ? "tyst" : "pa";
}

const nu = Date.now();
const iso = (timmar: number) => new Date(nu - timmar * 36e5).toISOString();
const ascii = (s: string) => s.toLowerCase().replace(/[åä]/g, "a").replace(/ö/g, "o").replace(/é/g, "e").replace(/[^a-z]+/g, "");
/** Samma id och adress som svar/iris.ts ger bolaget på plats `i`. */
const prospektId = (i: number) => `00000000-0000-4000-8000-${String(100000000000 + i).slice(-12)}`;
function mottagare(i: number) {
  const [namn, , kontakt] = BOLAG[i];
  const doman = `${ascii(namn.replace(/ AB$/, ""))}.test`;
  return { foretag: namn, kontakt, epost: kontakt ? `${ascii(kontakt.split(" ")[0])}@${doman}` : `info@${doman}` };
}

/** Två kontaktade bolag (8 och 16 i svar/iris.ts): det ena besökte sajten två gånger, det andra öppnade bara länken. */
const BESOK: Record<number, { typ: "klick" | "besok"; timmar: number }[]> = {
  8: [
    { typ: "klick", timmar: 26 },
    { typ: "besok", timmar: 25.9 },
    { typ: "klick", timmar: 3.2 },
    { typ: "besok", timmar: 3.1 }
  ],
  16: [{ typ: "klick", timmar: 40 }]
};

let adress: string | Record<string, string> | null = { Företagsväxel: "https://exempelbolaget.test/foretagsvaxel" };
let hort: string | null = iso(2);

/** Händelserna i leadets historik (`GET /leads/prospects/{id}/tidslinje`), nyast sist. */
export function webbesokFor(prospectId: string): { typ: string; nar: string; rubrik: string; text: null; id: string; klar: null }[] {
  if (lage() !== "pa") return [];
  const i = Object.keys(BESOK).map(Number).find((n) => prospektId(n) === prospectId);
  if (i === undefined) return [];
  return BESOK[i].map((h, n) => ({ typ: "webbesok", nar: iso(h.timmar), rubrik: h.typ, text: null, id: `w-${i}-${n}`, klar: null }));
}

function besokare() {
  return Object.entries(BESOK).map(([nyckel, handelser]) => {
    const i = Number(nyckel);
    const klick = handelser.filter((h) => h.typ === "klick").map((h) => iso(h.timmar));
    const besok = handelser.filter((h) => h.typ === "besok").map((h) => iso(h.timmar));
    return {
      prospect_id: prospektId(i),
      ...mottagare(i),
      erbjudande: i === 8 ? "Testa gratis" : "Höstpris på växeln",
      klick: klick.length,
      besok: besok.length,
      forsta_klick: klick.at(-1) ?? null,
      senaste_klick: klick[0] ?? null,
      forsta_besok: besok.at(-1) ?? null,
      senaste_besok: besok[0] ?? null,
      skanner_misstankt: false
    };
  });
}

/** PUT /leads/erbjudanden med `webbplats`: svar/kampanjer.ts sparar resten och ropar hit. */
export function sparaWebbplats(varde: unknown) {
  adress = typeof varde === "string" || (varde && typeof varde === "object") ? (varde as string | Record<string, string>) : null;
}

/** Den sparade adressen, för erbjudandesvaret. `undefined` utan tillägget. */
export function webbplatsen(): string | Record<string, string> | null | undefined {
  return lage() === "av" ? undefined : adress;
}

const json = (kropp: unknown, status = 200) => new Response(JSON.stringify(kropp), { status, headers: { "Content-Type": "application/json" } });
const vanta = (svar: () => Response, ms = 200) => new Promise<Response>((r) => setTimeout(() => r(svar()), ms));

/** Svarar på tilläggets vägar, och `null` för allt annat. */
export function svaraWebblank(url: URL, init?: RequestInit): Promise<Response> | null {
  const v = url.pathname.replace("/api/snajp-support/leads", "");
  if (!url.pathname.startsWith("/api/snajp-support/leads/") || (v !== "/webblank" && v !== "/webblank/prov")) return null;
  const metod = (init?.method ?? "GET").toUpperCase();
  const l = lage();
  if (v === "/webblank" && metod === "GET") {
    if (l === "av") return vanta(() => json({ tillagg: false }));
    return vanta(() =>
      json({
        tillagg: true,
        webbplats: adress,
        produkter: ["Företagsväxel", "Mobilabonnemang"],
        skriptrad: `<script src="${window.location.origin}/besok.js" async></script>`,
        skript_hort: l === "tyst" ? null : hort,
        besokare: l === "tyst" ? [] : besokare(),
        totalt: l === "tyst" ? { lankar: 6, klickade: 0, besokta: 0 } : { lankar: 14, klickade: 2, besokta: 1 }
      })
    );
  }
  if (v === "/webblank/prov" && metod === "POST") {
    if (l === "av") {
      return vanta(() =>
        json({ detail: { code: "addon_missing", meddelande: "Spårad webbplatslänk är ett tillägg. Hör av er till oss så slår vi på det.", message: "Tracked website link is an add-on. Get in touch and we will switch it on." } }, 403)
      );
    }
    const forsta = typeof adress === "string" ? adress : Object.values(adress ?? {})[0];
    if (!forsta) return vanta(() => json({ detail: "Spara adressen till er webbplats först." }, 422));
    // Provet hörs av direkt i förhandsvisningen: ingen riktig sajt svarar här.
    hort = new Date().toISOString();
    return vanta(() => json({ lank: `${forsta}${forsta.includes("?") ? "&" : "?"}snajp_besok=prov-exempel` }), 300);
  }
  return null;
}
