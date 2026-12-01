import { NextRequest } from "next/server";
import { SKURTAK, SKURTEXT, franEgetUrsprung, klientIp } from "@/lib/snajp/anonymtak";
import { proxyToBackend } from "../../_lib";

export const runtime = "nodejs";
export const maxDuration = 60;

/** Kroppen bär en identitet, en tenant och en tidpunkt. Mer ryms inte här. */
const MAX_KROPP_TECKEN = 2_000;

/**
 * Chattfönstrets hämtning av sitt eget samtal (bd snipe-1fl): medarbetarens
 * svar efter en överlämning, och hela samtalet när en besökare öppnar sin
 * sessionslänk igen.
 *
 * ANONYM av samma skäl som `../route.ts` (INV-SEC-010): kundens kunder
 * loggar inte in. Skyddet är backendens — den läser bara tillbaka
 * sessionsidentiteter (`<uuid>@session.snajp.se`, en slumpad hemlighet som
 * bara besökarens flik känner till), aldrig en riktig e-postadress som går
 * att gissa. POST och inte GET: identiteten ska inte hamna i en URL.
 *
 * Backenden räknar inte läsningar, så skurspärren per adress här
 * (lib/snajp/anonymtak.ts) är det som hindrar någon från att pröva
 * identiteter i hög takt eller bara belasta databasen.
 */
export async function POST(request: NextRequest) {
  if (!franEgetUrsprung(request.headers)) {
    return Response.json({ error: "Samtalet kunde inte hämtas." }, { status: 403 });
  }
  const ip = klientIp(request.headers);
  if (ip) {
    const tak = SKURTAK.samtal.prova(ip);
    if (!tak.tillaten) {
      return Response.json(
        { error: SKURTEXT },
        { status: 429, headers: { "Retry-After": String(tak.vantaS) } }
      );
    }
  }

  const body = await request.text();
  if (body.length > MAX_KROPP_TECKEN) {
    return Response.json({ error: "Samtalet kunde inte hämtas." }, { status: 413 });
  }

  let tenant: string | null = null;
  try {
    tenant = (JSON.parse(body) as { tenant?: string }).tenant ?? null;
  } catch {
    // Ogiltig JSON får backenden avvisa med sitt eget felmeddelande.
  }

  return proxyToBackend("/api/chat/samtal", { method: "POST", body }, tenant);
}
