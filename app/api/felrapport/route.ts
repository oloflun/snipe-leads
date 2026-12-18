import { granskarePa, rapportkropp } from "@/lib/felrapport";
import { skickaTillBackenden } from "@/lib/felrapport-server";
import { getWorkspaceContext } from "@/lib/workspace";

/**
 * Webbläsarens felrapport (lib/felrapport.ts) vidare till backenden, där den
 * blir ett plattformsärende och ett mejl till Snajp (snajp-support/app/felrapport.py).
 *
 * Bara för en inloggad användare, och bara från vår egen sida: vägen skapar
 * ärenden, och utan de två kraven kunde vem som helst fylla adminytan. Fel hos
 * en utloggad besökare fångas när servern ritar sidan (instrumentation.ts).
 *
 * Kroppen tvättas en gång till här (`rapportkropp`): klienten får inte välja
 * källa eller kund. Kunden är arbetsytans slug ur sessionen, aldrig ur kroppen.
 * Kraschens spår (`spar`) bär bara filnamn, funktionsnamn och rader, aldrig
 * felmeddelandet, och följer med bara när `GRANSKARE_PA` är på.
 *
 * Svaret är alltid 204. Användaren har redan fått sitt besked, och ett svar som
 * säger om rapporten gick fram vore bara en väg att pröva sig fram på.
 */
export const dynamic = "force-dynamic";

const KLART = () => new Response(null, { status: 204, headers: { "Cache-Control": "private, no-store" } });

/** Högst så här stor kropp läses: en rapport är fem korta fält och ett spår på högst åtta rader. */
const MAXLANGD = 4000;

export async function POST(request: Request): Promise<Response> {
  try {
    // Samma ursprung: en annan sajt ska inte kunna låta en inloggad användares webbläsare skapa ärenden.
    const ursprung = request.headers.get("origin");
    const vard = request.headers.get("x-forwarded-host") ?? request.headers.get("host");
    if (!ursprung || !vard || new URL(ursprung).host !== vard) return KLART();

    const context = await getWorkspaceContext();
    if (!context) return KLART();

    const text = await request.text();
    if (text.length > MAXLANGD) return KLART();
    const ra = JSON.parse(text) as { kod?: unknown; vag?: unknown; metod?: unknown; referens?: unknown; feltyp?: unknown; felnamn?: unknown; spar?: unknown };
    const kropp = rapportkropp({
      kod: typeof ra.kod === "number" ? ra.kod : null,
      vag: typeof ra.vag === "string" ? ra.vag : "",
      metod: typeof ra.metod === "string" ? ra.metod : null,
      referens: typeof ra.referens === "string" ? ra.referens : null,
      feltyp: ra.feltyp === "felgrans" ? "felgrans" : "fetch",
      felnamn: typeof ra.felnamn === "string" ? ra.felnamn : null,
      // Spåret (filnamn, funktioner, rader) tvättas rad för rad i `rapportkropp`, och går
      // vidare bara när GRANSKARE_PA är på.
      spar: granskarePa() && typeof ra.spar === "string" ? ra.spar : null
    });
    if (!kropp) return KLART();

    // Backenden har ett fält för sorten: felgränsens felklass står där, "felgrans: TypeError".
    const { felnamn, ...rest } = kropp;
    const feltyp = felnamn ? `${rest.feltyp}: ${felnamn}` : rest.feltyp;
    await skickaTillBackenden({ ...rest, feltyp, kalla: "webb", ...kundfalt(context.workspace.slug) });
  } catch {
    // En rapport som inte går att läsa eller skicka är inget användaren ska märka.
  }
  return KLART();
}

function kundfalt(slug: string | null | undefined): { kund?: string } {
  return slug && /^[a-z0-9][a-z0-9-]{0,99}$/.test(slug) ? { kund: slug } : {};
}
