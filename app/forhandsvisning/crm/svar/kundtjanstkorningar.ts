/**
 * Förhandsvisningens lägen för kundtjänstens körningar i Support-översikten (steg 5.13).
 * Samma form som backenden (snajp-support/app/api/usage.py):
 *
 * - `GET /api/snajp-support/usage?days=` → `{ dagar: [{ datum, korningar, korningar_test, tokens_in, tokens_out }], budget: { tak, forbrukat_24h } }`
 *   (`daily_support_usage`: dagar utan körningar saknas; taket 0 är inget tak)
 *
 * Utan läge svarar Kom igång (svar/komigang.ts) på `/usage` som förut, med en kund som
 * kört: den här filen svarar `null` och krockar alltså inte med den. Lägena i adressen
 * (`?usage=`), aldrig i den publika demon (/demo):
 *
 * - `tom`: inga körningar alls, taket satt.
 * - `fel`: `/usage` går inte att hämta (503); de överlämnade samtalen står kvar.
 * - `utantak`: körningar, men inget dygnstak för arbetsytan.
 * - `nadd`: dygnstaket är nått.
 * - `ejaktiverad`: arbetsytan läggs upp (proxyns 409 `ej_aktiverad`). Proxyn svarar
 *   så på varje anrop, så `/chattar` svarar likadant här (de överlämnade samtalen).
 *
 * Påhittade tal, märkta som exempel här och bara här.
 */
import { arPublikDemo } from "@/lib/crm/forhandsvisning";

type Lage = "tom" | "fel" | "utantak" | "nadd" | "ejaktiverad";

const nu = Date.now();
const datum = (dagar: number) => new Date(nu - dagar * 864e5).toISOString().slice(0, 10);

const json = (kropp: unknown, status = 200) => new Response(JSON.stringify(kropp), { status, headers: { "Content-Type": "application/json" } });
const vanta = (svar: () => Response, ms = 180) => new Promise<Response>((r) => setTimeout(() => r(svar()), ms));

function lage(): Lage | null {
  if (typeof window === "undefined" || arPublikDemo(window.location.pathname)) return null;
  const v = new URLSearchParams(window.location.search).get("usage");
  return v === "tom" || v === "fel" || v === "utantak" || v === "nadd" || v === "ejaktiverad" ? v : null;
}

/** De 60 dygn vyn hämtar, med körningar två dagar av tre och några testkörningar, så att jämförelsen mot förra perioden har något att jämföra med. Exempel. */
function dagar() {
  return Array.from({ length: 60 }, (_, i) => i)
    .filter((i) => i % 3 !== 2)
    .map((i) => ({ datum: datum(i), korningar: 4 + ((i * 5) % 7), korningar_test: i % 4 === 0 ? 1 : 0, tokens_in: 38_000 + i * 700, tokens_out: 7_100 + i * 120 }));
}

const EJ_AKTIVERAD = { error: "Kundtjänsten är inte aktiverad för arbetsytan.", kod: "ej_aktiverad" };

/** Svarar på `/usage` (och `/chattar` i läget ejaktiverad) när ett läge står i adressen, och `null` för allt annat. */
export function svaraKundtjanstkorningar(url: URL, init?: RequestInit): Promise<Response> | null {
  const metod = (init?.method ?? "GET").toUpperCase();
  if (metod !== "GET") return null;
  const l = lage();
  if (!l) return null;
  if (url.pathname === "/api/snajp-support/chattar" && l === "ejaktiverad") return vanta(() => json(EJ_AKTIVERAD, 409));
  if (url.pathname !== "/api/snajp-support/usage") return null;
  if (l === "fel") return vanta(() => json({ detail: "Förbrukningen gick inte att hämta just nu." }, 503));
  if (l === "ejaktiverad") return vanta(() => json(EJ_AKTIVERAD, 409));
  if (l === "tom") return vanta(() => json({ dagar: [], budget: { tak: 400_000, forbrukat_24h: 0 } }));
  if (l === "utantak") return vanta(() => json({ dagar: dagar(), budget: { tak: 0, forbrukat_24h: 47_300 } }));
  return vanta(() => json({ dagar: dagar(), budget: { tak: 400_000, forbrukat_24h: 412_600 } }));
}
