import { NextResponse, type NextRequest } from "next/server";
import { INBJUDNINGSKAKA, arInbjudningstoken } from "@/lib/inbjudan";
import { appBasUrl } from "@/lib/mail";

/**
 * Länken i inbjudningsmejlet (granskningen S3, lib/inbjudan.ts).
 *
 * Lägger token i en kaka som bara servern läser och skickar vidare till Skapa
 * konto. Registreringen (lösenord eller leverantör) sätter tokens hash på
 * kontot, och databasen löser in inbjudan bara när hashen och adressen
 * stämmer (migration 196, punkt 8). Vägen svarar likadant oavsett om token
 * finns: den slår inte upp något och avslöjar inget.
 *
 * Adressen dit byggs ur `appBasUrl()`, aldrig ur requesten: bakom Railways
 * proxy är request.nextUrl.origin den interna adressen.
 *
 * Vägen loggar ingenting, och adressen dit bär inte token. Den första
 * begäran kan ändå stå i värdens åtkomstlogg; länken är en engångslänk som
 * går ut efter 14 dagar (AUTH.md, lib/inbjudningslank.test.ts).
 */
const HUVUDEN = { "Cache-Control": "no-store", "Referrer-Policy": "no-referrer" };

export async function GET(
  _request: NextRequest,
  { params }: { params: Promise<{ token: string }> }
): Promise<NextResponse> {
  const { token } = await params;
  const svar = NextResponse.redirect(new URL("/login?mode=signup", appBasUrl()), { status: 303, headers: HUVUDEN });
  if (arInbjudningstoken(token)) {
    svar.cookies.set(INBJUDNINGSKAKA, token, {
      httpOnly: true,
      secure: appBasUrl().startsWith("https://"),
      sameSite: "lax",
      path: "/",
      // Ett dygn: tid att skapa kontot, inte en kaka som ligger kvar.
      maxAge: 60 * 60 * 24
    });
  }
  return svar;
}
