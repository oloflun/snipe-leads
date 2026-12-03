/**
 * En sparad demoförfrågan når Snajp (Antons beslut 2026-12-03, docs/BESLUT.md:
 * "Notis i Snajp och mejl till oss").
 *
 * `lib/actions/demo.ts:bokaDemo` sparar förfrågan i `demo_requests` som förut
 * och lämnar den sedan hit, efter svaret till besökaren (`after`). Härifrån går
 * den till backenden (`POST /api/demoforfragningar`, snajp-support/app/demoforfragan.py),
 * som gör den till ett plattformsärende i adminytan och mejlar Snajp. Ingen ny
 * mejlväg och inget nytt notissystem: samma ärenden och samma prioriterade mejl
 * som felrapporterna.
 *
 * Faller anropet når felet oss genom felrapporten (lib/felrapport-server.ts),
 * och besökarens förfrågan finns ändå kvar i tabellen. Ingenting här kastar.
 * Ren logik med beroendena som argument, så att `node --test` kan pröva den.
 */
import { Glidfonster } from "../snajp/anonymtak.ts";

/**
 * Sidorna formuläret står på. Det dolda fältet `kalla` styrs av besökaren, så
 * bara de här behålls; annat blir tomt. Samma lista som `KANDA_KALLOR` i
 * snajp-support/app/demoforfragan.py.
 */
export const KANDA_KALLOR: readonly string[] = ["/boka-demo"];

export function kandKalla(varde: string): string {
  return KANDA_KALLOR.includes(varde) ? varde : "";
}

/** Ett ensamt surrogattecken (hälften av ett tecken utanför BMP). */
const ENSAMT_SURROGAT = /^[\uD800-\uDFFF]$/;

/**
 * Trimmad och klippt till `tak` hela tecken (kodpunkter), inte UTF-16-enheter:
 * en emoji vid gränsen ska inte lämna ett ensamt surrogattecken som fäller
 * skrivningen. Ensamma surrogattecken som redan finns tas bort.
 */
export function putsaFalt(varde: string | null | undefined, tak: number): string {
  if (typeof varde !== "string") return "";
  const hela = Array.from(varde.trim()).filter((t) => !ENSAMT_SURROGAT.test(t));
  return hela.slice(0, tak).join("").trim();
}

/**
 * Hastighetsgränsen per besökare för formuläret: högst fem förfrågningar per
 * adress och tio minuter. Samma skurspärr som den anonyma chattens
 * (lib/snajp/anonymtak.ts), i processminnet: den nollställs vid en omstart och
 * delas inte mellan processer. Backendens tak och adressfönster står bakom den.
 */
export const BOKNINGSTAK = new Glidfonster(5, 10 * 60_000);

/** Backendens väg för förfrågningarna. */
export const FORFRAGAN_VAG = "/api/demoforfragningar";

/** Så länge väntar vi på backenden. Förfrågan är redan sparad; det här är bara notisen. */
export const TIDSTAK_MS = 4000;

export type Forfragan = {
  namn: string;
  foretag: string;
  epost: string;
  onskad_tid: string;
  meddelande: string;
  kalla: string;
};

export type Beroenden = {
  fetch: typeof fetch;
  /** Backendens bas-URL (`backendBas()`). */
  bas: string;
  /** Master-nyckeln, eller undefined där den inte är satt. */
  nyckel: string | undefined;
  /** Felrapporten (`skickaTillBackenden`): blir ett eget ärende och ett eget mejl. */
  rapportera: (kropp: Record<string, string | number>) => Promise<void>;
  /** Loggraden när inte ens felrapporten går att skicka. */
  logga?: (rad: string) => void;
};

export type Utfall = "skickad" | "rapporterad" | "utan_nyckel";

/** Felrapportens kropp för en notis som inte nådde backenden. Bara felets yttre form, aldrig förfrågan. */
export function felkropp(status: number | null): Record<string, string | number> {
  const kropp: Record<string, string | number> = { kalla: "webbserver", vag: FORFRAGAN_VAG, metod: "POST", feltyp: "demoforfragan" };
  if (status != null && status >= 400 && status <= 599) kropp.kod = status;
  return kropp;
}

/** Kroppen till backenden: fälten som formuläret tog emot, tomma fält som null. */
export function forfraganskropp(f: Forfragan): Record<string, string | null> {
  return {
    namn: f.namn,
    foretag: f.foretag || null,
    epost: f.epost,
    onskad_tid: f.onskad_tid || null,
    meddelande: f.meddelande || null,
    kalla: f.kalla || null
  };
}

/** Skickar förfrågan till Snajp. Kastar aldrig. */
export async function meddelaSnajp(f: Forfragan, d: Beroenden): Promise<Utfall> {
  const logga = d.logga ?? ((rad: string) => console.error(rad));
  if (!d.nyckel) {
    // Utan nyckeln når varken notisen eller felrapporten backenden: felrapporten prövas
    // ändå (den skriver sin egen rad om nyckeln), och raden här är spåret som alltid finns.
    logga("demoforfragan: SNAJP_MASTER_API_KEY är inte satt i den här miljön; förfrågan finns bara i demo_requests.");
    try {
      await d.rapportera(felkropp(null));
    } catch {
      // Felrapportens väg kräver samma nyckel.
    }
    return "utan_nyckel";
  }
  let status: number | null = null;
  try {
    const svar = await d.fetch(`${d.bas}${FORFRAGAN_VAG}`, {
      method: "POST",
      headers: { "Content-Type": "application/json", "X-API-Key": d.nyckel },
      body: JSON.stringify(forfraganskropp(f)),
      cache: "no-store",
      signal: AbortSignal.timeout(TIDSTAK_MS)
    });
    if (svar.ok) return "skickad";
    status = svar.status;
  } catch {
    // Nätet eller tidstaket: felet rapporteras utan kod.
  }
  try {
    await d.rapportera(felkropp(status));
  } catch {
    logga("demoforfragan: varken notisen eller felrapporten nådde backenden; förfrågan finns bara i demo_requests.");
  }
  return "rapporterad";
}
