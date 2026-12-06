import { losIn } from "@/lib/avregistrering";
import { ettKlickStatus } from "@/lib/avregistreringsutfall";

export const dynamic = "force-dynamic";

/**
 * Anonym med flit (INV-SEC-010): mottagaren har inget konto. Ett klick utan bekräftelse (RFC 8058): mejlprogrammets "Avregistrera" skickar
 * `POST` hit med `List-Unsubscribe=One-Click`, utifrån huvudet `List-Unsubscribe`
 * som bara utskicken till ett lead bär (snajp-support/app/leads/scheduler.py,
 * `_avregistreringshuvuden`; aldrig mejl till kunden, granskningen 2026-12-06 M1).
 * Publik: mottagaren har inget konto.
 *
 * Svaret är 200 också för en okänd kod, så att adressen inte går att använda för att
 * pröva vilka koder som finns (`ettKlickStatus`).
 */
export async function POST(_request: Request, { params }: { params: Promise<{ kod: string }> }) {
  const { kod } = await params;
  const utfall = await losIn(kod);
  return new Response(null, { status: ettKlickStatus(utfall) });
}

/**
 * GET avregistrerar ingen: länkskanners och förhandsvisningar följer adresser i mejl,
 * och RFC 8058 kräver POST just därför. Ett mejlprogram utan one-click öppnar däremot
 * List-Unsubscribe-adressen i webbläsaren (RFC 2369), och den människan skickas vidare
 * till `/a/<kod>`, som har knappen (granskningen 2026-12-06, S4; förut en tom 405).
 * Omdirigeringen har ingen sidoeffekt.
 */
export async function GET(_request: Request, { params }: { params: Promise<{ kod: string }> }) {
  const { kod } = await params;
  return new Response(null, { status: 303, headers: { Location: `/a/${encodeURIComponent(kod)}` } });
}
