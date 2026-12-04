/**
 * Förhandsvisningens svar för testkundens läge (steg 7 C, docs/crm/TESTLAGE.md § 2).
 * Samma form som backenden:
 *
 * - `GET /api/snajp-support/testlage` → fälten i § 2.1 (typen `Testlage`, lib/snajp/testlage.ts)
 *
 * och i testläget backendens spärrar, så att flödet går att följa:
 *
 * - `POST /api/snajp-support/leads/runs/batch` och `POST /api/snajp-support/leads/listor`:
 *   429 `testlage_dagstak` med `tak: "korningar"` när dagens körningar är gjorda (med `per_dygn`,
 *   `kvar`, `nollstalls` och `Retry-After`), 422 `testlage_max` över 5 leads eller 25 rader (med
 *   `grans`, `slag`, `bestallt`). Annars räknas en körning av och anropet går vidare.
 * - Supportärendena (§ 1.4), ett eget tak: `POST /api/snajp-support/testchatt` (ett nytt samtal,
 *   alltså en ny `customer_email`, är ett nytt ärende; kundens sjätte meddelande i samma samtal
 *   svarar 429 `testlage_meddelanden` med `max_meddelanden`), `POST /api/snajp-support/inbox/mock`
 *   (varje testmejl är ett ärende) och `POST /api/snajp-support/inbox/{id}/processa-om` (ett
 *   ärende första gången mejlet körs, och högst 5 körningar per mejl). Det elfte ärendet i dag
 *   svarar 429 `testlage_dagstak` med `tak: "arenden"`.
 * - `POST /api/snajp-support/leads/queue/{id}/approve` och `/skicka-nu`: 403 `testlage`.
 * - `GET /api/snajp-support/leads/queue`: varje köpost hålls med regeln `testlage` i
 *   `gate_checks` (§ 2.5), som en köpost i testläget.
 *
 * Läget står i adressen (lib/crm/forhandsvisning.ts: `forhandsTestlage`): `?testlage=1` är
 * testläge med 7 körningar och 8 supportärenden kvar i dag, `?testlage=slut` är båda taken
 * nådda. Utan parametern svarar förhandsvisningen som för en vanlig kund. Aldrig i den publika
 * demon. Talen räknas av tills sidan laddas om. Ett påhittat läge.
 */
import { forhandsTestlage, type Forhandstestlage } from "@/lib/crm/forhandsvisning";
import type { Testlage } from "@/lib/snajp/testlage";

const PER_DYGN = 10;
const ARENDEN_PER_DYGN = 10;
const MAX_MEDDELANDEN = 5;
const MAX_LEADS = 5;
const MAX_RADER = 25;

/** Körningar kvar i dag i läget `kvar`. Räknas av vid varje start, tills sidan laddas om. */
let kvarIdag = 7;
/** Supportärenden kvar i dag i läget `kvar`. */
let arendenKvar = 8;
/** Kundens meddelanden per ärende (testchattens `customer_email`, eller `mejl:<id>`). */
const meddelanden = new Map<string, number>();

function lage(): Forhandstestlage {
  if (typeof window === "undefined") return "av";
  return forhandsTestlage(window.location.pathname, window.location.search);
}

/** Nästa midnatt i svensk tid, i UTC (som backendens `nollstalls`). */
function nastaMidnatt(): string {
  const nu = new Date();
  const datum = new Intl.DateTimeFormat("sv-SE", { timeZone: "Europe/Stockholm", year: "numeric", month: "2-digit", day: "2-digit" }).format(nu);
  const timme = new Intl.DateTimeFormat("en-GB", { timeZone: "Europe/Stockholm", hour: "2-digit", hourCycle: "h23" });
  // Morgondagens 00:00 i UTC, flyttad bakåt tills klockan i Stockholm visar 00 (en timme vintertid, två sommartid).
  const midnatt = new Date(`${datum}T00:00:00Z`);
  midnatt.setUTCDate(midnatt.getUTCDate() + 1);
  for (let i = 0; i < 3 && Number(timme.format(midnatt)) !== 0; i++) midnatt.setUTCHours(midnatt.getUTCHours() - 1);
  return midnatt.toISOString();
}

function besked(l: Forhandstestlage): Testlage {
  const gemensamt = {
    korningar_per_dygn: PER_DYGN,
    arenden_per_dygn: ARENDEN_PER_DYGN,
    max_meddelanden_per_arende: MAX_MEDDELANDEN,
    max_leads_per_korning: MAX_LEADS,
    max_rader_per_lista: MAX_RADER
  };
  if (l === "av") {
    return {
      ...gemensamt,
      testlage: false,
      testkund: false,
      lyft: null,
      provperiod_start: null,
      provperiod_slut: null,
      undantag: false,
      korningar_kvar_idag: null,
      arenden_kvar_idag: null,
      nollstalls: null
    };
  }
  return {
    ...gemensamt,
    testlage: true,
    testkund: true,
    lyft: null,
    provperiod_start: null,
    provperiod_slut: null,
    undantag: false,
    korningar_kvar_idag: l === "slut" ? 0 : kvarIdag,
    arenden_kvar_idag: l === "slut" ? 0 : arendenKvar,
    nollstalls: nastaMidnatt()
  };
}

function json(kropp: unknown, status = 200, rubriker: Record<string, string> = {}) {
  return new Response(JSON.stringify(kropp), { status, headers: { "Content-Type": "application/json", ...rubriker } });
}

const vanta = <T,>(svar: () => T) => new Promise<T>((r) => setTimeout(() => r(svar()), 160));

/** Kroppen som backenden läser den. */
function kropp(init: RequestInit | undefined): Record<string, unknown> {
  try {
    return JSON.parse(String(init?.body ?? "{}")) as Record<string, unknown>;
  } catch {
    return {};
  }
}

function tal(init: RequestInit | undefined, namn: string): number | null {
  const v = kropp(init)[namn];
  return typeof v === "number" ? v : Number.isFinite(Number(v)) ? Number(v) : null;
}

/** § 2.4: felen i samma form som leadsvägarna (`detail.kod`, `code`, `message`, `message_en`, `meddelande`). */
function testlagefel(
  kod: "testlage" | "testlage_dagstak" | "testlage_max" | "testlage_meddelanden",
  status: number,
  sv: string,
  en: string,
  extra: Record<string, unknown> = {},
  rubriker: Record<string, string> = {}
) {
  return json({ detail: { kod, code: kod, message: sv, meddelande: sv, message_en: en, ...extra } }, status, rubriker);
}

/** 429 `testlage_dagstak` för körningarna eller ärendena (`tak` är namnet, talet står i `per_dygn`). */
function dagstak(tak: "korningar" | "arenden"): Promise<Response> {
  const nollstalls = nastaMidnatt();
  const sekunder = Math.max(1, Math.round((new Date(nollstalls).getTime() - Date.now()) / 1000));
  return vanta(() =>
    tak === "arenden"
      ? testlagefel(
          "testlage_dagstak",
          429,
          "I testläge går det att pröva 10 supportärenden per dygn, och dagens är gjorda. Taket nollställs vid midnatt.",
          "In test mode you can try 10 support cases per day, and today's are used. The limit resets at midnight.",
          { tak, per_dygn: ARENDEN_PER_DYGN, kvar: 0, nollstalls },
          { "Retry-After": String(sekunder) }
        )
      : testlagefel(
          "testlage_dagstak",
          429,
          "I testläge går det att göra 10 körningar per dygn, och dagens är gjorda. Taket nollställs vid midnatt.",
          "In test mode you can make 10 runs per day, and today's are used. The limit resets at midnight.",
          { tak, per_dygn: PER_DYGN, kvar: 0, nollstalls },
          { "Retry-After": String(sekunder) }
        )
  );
}

function start(slag: "iris" | "lista", bestallt: number | null, l: Forhandstestlage): Promise<Response> | "vidare" {
  const kvar = l === "slut" ? 0 : kvarIdag;
  if (kvar <= 0) return dagstak("korningar");
  const grans = slag === "iris" ? MAX_LEADS : MAX_RADER;
  if (bestallt != null && bestallt > grans) {
    return vanta(() =>
      slag === "iris"
        ? testlagefel(
            "testlage_max",
            422,
            "I testläge kan en körning ge högst 5 leads. Beställ 5 eller färre, eller starta provperioden.",
            "In test mode a run can give at most 5 leads. Order 5 or fewer, or start the trial.",
            { grans, slag, bestallt }
          )
        : testlagefel(
            "testlage_max",
            422,
            "I testläge kan en lista ha högst 25 rader. Beställ 25 eller färre, eller starta provperioden.",
            "In test mode a list can have at most 25 rows. Order 25 or fewer, or start the trial.",
            { grans, slag, bestallt }
          )
    );
  }
  kvarIdag = Math.max(0, kvarIdag - 1);
  return "vidare";
}

/**
 * Ett meddelande i ett supportärende (`nyckel`): ett nytt ärende kostar en plats av dagens,
 * och kundens sjätte meddelande i samma ärende svarar 429. Annars "vidare".
 */
function meddelande(nyckel: string, l: Forhandstestlage): Promise<Response> | "vidare" {
  const forr = meddelanden.get(nyckel) ?? 0;
  if (forr === 0 && (l === "slut" || arendenKvar <= 0)) return dagstak("arenden");
  if (forr >= MAX_MEDDELANDEN) {
    return vanta(() =>
      testlagefel(
        "testlage_meddelanden",
        429,
        "I testläge kan ett supportärende ha högst 5 meddelanden. Starta ett nytt ärende, eller starta provperioden för att fortsätta utan gräns.",
        "In test mode a support case can have at most 5 messages. Start a new case, or start the trial to continue without a limit.",
        { max_meddelanden: MAX_MEDDELANDEN }
      )
    );
  }
  if (forr === 0) arendenKvar = Math.max(0, arendenKvar - 1);
  meddelanden.set(nyckel, forr + 1);
  return "vidare";
}

/** Köposternas regel i testläget (§ 2.5). */
async function medHallregel(svar: Response): Promise<Response> {
  if (!svar.ok) return svar;
  const k = (await svar.clone().json().catch(() => null)) as { items?: Record<string, unknown>[] } | null;
  if (!k || !Array.isArray(k.items)) return svar;
  const items = k.items.map((i) => ({
    ...i,
    gate_checks: {
      send_guard_regel: "testlage",
      send_guard_skal: "Arbetsytan är i testläge: utkasten skapas och visas, men inget skickas. Starta provperioden för att skicka.",
      send_guard_skal_en: "The workspace is in test mode: drafts are created and shown, but nothing is sent. Start the trial to send."
    }
  }));
  return json({ ...k, items }, svar.status);
}

/**
 * Lindar förhandsvisningens `fetch` (Forhandsvisning.tsx: `fangaAnrop`). Läget läses vid varje
 * anrop, så att en sida som lämnat förhandsvisningen aldrig får testlägets svar.
 */
export function medTestlage(inre: typeof fetch): typeof fetch {
  return (in_: RequestInfo | URL, init?: RequestInit) => {
    if (typeof window === "undefined") return inre(in_, init);
    const url = new URL(typeof in_ === "string" ? in_ : in_ instanceof URL ? in_.href : in_.url, window.location.origin);
    const metod = (init?.method ?? (in_ instanceof Request ? in_.method : "GET")).toUpperCase();
    const vag = url.pathname;
    const l = lage();
    if (vag === "/api/snajp-support/testlage" && metod === "GET" && window.location.pathname.startsWith("/forhandsvisning/")) {
      return vanta(() => json(besked(l)));
    }
    if (l === "av") return inre(in_, init);
    const vidare = (s: Promise<Response> | "vidare") => (s === "vidare" ? inre(in_, init) : s);
    if (vag === "/api/snajp-support/leads/runs/batch" && metod === "POST") return vidare(start("iris", tal(init, "limit"), l));
    if (vag === "/api/snajp-support/leads/listor" && metod === "POST") return vidare(start("lista", tal(init, "antal"), l));
    // Testchatten: ett samtal per `customer_email`. Utan adress är varje anrop ett nytt ärende (§ 1.4).
    if (vag === "/api/snajp-support/testchatt" && metod === "POST") {
      const adress = String(kropp(init).customer_email ?? "") || `utan:${Math.random()}`;
      return vidare(meddelande(`chatt:${adress}`, l));
    }
    // Testmejlen: varje inläst mejl är ett ärende (här ett per tryck, som förhandsvisningens svar läser in).
    if (vag === "/api/snajp-support/inbox/mock" && metod === "POST") {
      if (l === "slut" || arendenKvar <= 0) return dagstak("arenden");
      arendenKvar = Math.max(0, arendenKvar - 1);
      return inre(in_, init);
    }
    const omkorning = vag.match(/^\/api\/snajp-support\/inbox\/([^/]+)\/processa-om$/);
    if (omkorning && metod === "POST") return vidare(meddelande(`mejl:${omkorning[1]}`, l));
    if (/^\/api\/snajp-support\/leads\/queue\/[^/]+\/(approve|skicka-nu)$/.test(vag) && metod === "POST") {
      return vanta(() =>
        testlagefel(
          "testlage",
          403,
          "Arbetsytan är i testläge. Där skickas inget och inga riktiga kopplingar görs. Starta provperioden för att testa alla funktioner i två månader.",
          "The workspace is in test mode. Nothing is sent and no real connections are made. Start the trial to try every feature for two months."
        )
      );
    }
    if (vag === "/api/snajp-support/leads/queue" && metod === "GET") return inre(in_, init).then(medHallregel);
    return inre(in_, init);
  };
}
