import { NextResponse, type NextRequest } from "next/server";
import { sql } from "@/lib/db";
import { TOKEN, handelsetyp, malMedBesok, varden } from "@/lib/demo/provalank";
import { appBasUrl } from "@/lib/mail";

/**
 * Den spårade länken i utskicken: `/prova/<token>` (Antons beställning
 * 2026-11-15 och 2026-12-03, docs/crm/SPARAD-LANK.md).
 *
 * ## Två nivåer: klick och besök
 *
 * GET loggar ett KLICK och skickar vidare till demon. Ett klick bevisar inte
 * att en människa varit där: e-postskydd (Safe Links, Mimecast, Gmails proxy)
 * följer länkar i inkommande mejl innan mottagaren ser dem. Därför får
 * demosidan en `besok=<token>` i adressen, och klientkomponenten
 * components/demo/DemoBesok.tsx skickar ett POST hit vid första riktiga
 * interaktionen (klick, tangent, hjul, touch). Det är ett BESÖK, och det är
 * det listan "Vilka har besökt demon" räknar som besökt.
 *
 * ## Kundens egen webbplats (tillägget webblank)
 *
 * Länken i mejlet går direkt till kundens sajt med `?snajp_besok=<token>`,
 * utan omväg hit (GET leder bara demolänkar vidare). Skriptet där
 * (public/besok.js) postar klicket och besöket hit (`?typ=klick|besok`).
 * Slaget avgörs av tokenen i databasen (`lank_handelse`, migration 173), inte
 * av anroparen; webbläsarens `Origin` följer med och prövas bara för en
 * webbplatstoken, mot tokenens webbplats. `Origin: null` avvisas där.
 *
 * ## Varför mottagaren aldrig får ett fel
 *
 * Länken står i ett säljmejl. Ett 500 eller en okänd token ska ändå landa på
 * demon, så varje fel blir en redirect till `/demo`. Token är ogenomskinlig,
 * precis som avregistreringslänken (app/avregistrera/[token]), och inlösen
 * sker i security definer-funktioner (migration 116 och 173) så att den
 * oinloggade besökaren aldrig får läsa tabellerna. POST svarar alltid 204
 * utan innehåll: ingenting om tokenen eller mottagaren lämnar vägen.
 */

const HUVUDEN = {
  "Cache-Control": "no-store",
  "X-Robots-Tag": "noindex, nofollow"
} as const;

/**
 * Sajtens publika origin, ur appBasUrl (SITE_URL eller Railways domän) och
 * aldrig ur requesten: bakom Railways proxy är request.nextUrl.origin
 * containerns interna adress, och en redirect dit hade landat mottagaren på
 * en död länk.
 */
function publikOrigin(request: NextRequest): string {
  try {
    return new URL(appBasUrl()).origin;
  } catch {
    return request.nextUrl.origin;
  }
}

/** Sajtens egna värdnamn: den publika basens och proxyns. */
function egnaVardar(request: NextRequest): Set<string> {
  const vardar = new Set<string>();
  vardar.add(varden(new URL(publikOrigin(request)).host));
  vardar.add(varden(request.headers.get("x-forwarded-host")?.split(",")[0]));
  vardar.add(varden(request.headers.get("host")));
  vardar.delete("");
  return vardar;
}

function demoAdress(request: NextRequest): URL {
  return new URL("/demo", publikOrigin(request));
}

function vidare(url: URL): NextResponse {
  return NextResponse.redirect(url, { status: 302, headers: HUVUDEN });
}

export async function GET(
  request: NextRequest,
  { params }: { params: Promise<{ token: string }> }
): Promise<NextResponse> {
  const { token } = await params;
  if (!TOKEN.test(token)) return vidare(demoAdress(request));
  try {
    const ua = (request.headers.get("user-agent") ?? "").slice(0, 300);
    const rader = await sql<{ mal: string | null }>("select public.demolank_klick($1, $2) as mal", [token, ua]);
    const mal = rader[0]?.mal;
    const url = mal ? malMedBesok(mal, publikOrigin(request), egnaVardar(request), token) : null;
    return vidare(url ?? demoAdress(request));
  } catch {
    return vidare(demoAdress(request));
  }
}

/** Länkskannrar frågar ofta med HEAD först: vidare utan att logga något. */
export async function HEAD(request: NextRequest): Promise<NextResponse> {
  return vidare(demoAdress(request));
}

/**
 * Besöket från DemoBesok.tsx, eller klicket och besöket från skriptet på kundens sajt.
 * Alltid 204 utan innehåll: beaconen läser aldrig svaret, och ingen ska kunna fråga
 * vägen om en token finns.
 */
export async function POST(
  request: NextRequest,
  { params }: { params: Promise<{ token: string }> }
): Promise<NextResponse> {
  const { token } = await params;
  if (TOKEN.test(token)) {
    const ua = (request.headers.get("user-agent") ?? "").slice(0, 300);
    // DemoBesok skickar ingen typ: ett besök. Skriptet på kundens sajt skickar `klick` eller `besok`.
    const parameter = request.nextUrl.searchParams.get("typ");
    const typ = parameter == null ? "besok" : handelsetyp(parameter);
    const origin = request.headers.get("origin");
    try {
      if (typ) await sql("select public.lank_handelse($1, $2, $3, $4)", [token, typ, origin ? origin.slice(0, 300) : null, ua]);
    } catch {
      // Ett tappat besök är bättre än ett fel i besökarens konsol.
    }
  }
  return new NextResponse(null, { status: 204, headers: HUVUDEN });
}
