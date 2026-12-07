import { NextResponse, type NextRequest } from "next/server";
import {
  KUND_KAKA,
  dekrypteraKundsession,
  krypteraKundsession,
  sessionUrBiljett,
  tillatnaBackends,
  type Biljett
} from "@/lib/kundsession";
import { basUrl } from "@/lib/session";

/**
 * Löser in Snajp-webbens biljett mot en kundsession — se lib/kundsession.ts
 * för hela kedjan. Biljetten är engångsartad i praktiken (60 s livstid);
 * kakan den byts mot bär en dags arbete.
 *
 * Varje fel landar på /logga-in?fel=sso med samma yttre beteende — vilken
 * kontroll som fällde är ingenting en URL-fifflare ska kunna mäta sig till.
 */

export const runtime = "nodejs";

const BILJETT_MAX_MS = 60_000;

export async function GET(request: NextRequest) {
  const bas = basUrl(request);
  const hemlighet = process.env.AGENTSAJT_SSO_SECRET;
  const till = (svar: string) =>
    NextResponse.redirect(new URL(svar, bas), 303);

  if (!hemlighet) return till("/logga-in?fel=sso");

  const rå = request.nextUrl.searchParams.get("b") ?? "";
  const biljett = await dekrypteraKundsession<Biljett>(rå, hemlighet);
  const backend = (biljett?.b ?? "").replace(/\/$/, "");
  const giltig =
    biljett &&
    typeof biljett.k === "string" &&
    biljett.k.length > 0 &&
    typeof biljett.exp === "number" &&
    Date.now() < biljett.exp &&
    Date.now() > biljett.exp - BILJETT_MAX_MS * 2 &&
    tillatnaBackends().includes(backend);

  if (!giltig || !biljett) return till("/logga-in?fel=sso");

  // Ett kundbesök (biljettens `v`) ger en session som bara läser och som lever
  // högst till besökets slut (`t`); utan slut ingen session (lib/kundsession.ts).
  const ut = sessionUrBiljett(biljett, backend, Date.now());
  if (!ut) return till("/logga-in?fel=sso");

  const svar = till("/");
  svar.cookies.set(KUND_KAKA, await krypteraKundsession(ut.session, hemlighet), {
    httpOnly: true,
    secure: bas.startsWith("https:"),
    sameSite: "lax",
    path: "/",
    maxAge: ut.maxAgeS
  });
  return svar;
}
