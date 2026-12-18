import { NextRequest, NextResponse } from "next/server";
import { backendBas } from "@/app/api/snajp-support/_lib";
import { auth } from "@/lib/auth";
import {
  BILJETTEN_GALLER_INTE,
  GRANSKARE_COOKIE,
  arSessionsnyckel,
  biljettUrHuvud,
  granskarePa,
  granskarlageUr,
  sekunderKvar
} from "@/lib/snajp/granskare";

/**
 * Inlösningen av granskarens biljett (den autonoma supportagenten, uppgift 2.1).
 *
 * Fångsttjänsten skickar biljetten hit från granskarens webbläsare, i huvudet
 * `Authorization: Bearer <biljett>`, och får tillbaka kakan `snajp.granskare` med en
 * sessionsnyckel som slutar gälla samtidigt som biljetten. Biljetten tas aldrig ur
 * adressen och skrivs aldrig i en logg eller ett svar (INV-GRANSK-003): varje biljett
 * som inte gäller, felformad, okänd, använd eller gammal, får samma 401.
 *
 * Backenden löser in biljetten under master-nyckeln, som bara servern har, och i samma
 * skrivning som villkoren prövas, så att den bara kan lösas in en gång. Sessionsnyckeln
 * når aldrig klientkod: kakan är httpOnly, och svarets kropp bär bara tiden.
 *
 * Vägen är anonym med flit (INV-SEC-010): granskarens webbläsare har ingen inloggning,
 * och biljetten i huvudet är grinden.
 *
 * En inloggad användare får ingen granskarsession: granskarens läge gäller bara utan
 * inloggning (lib/snajp/tenant.ts), och en kaka som aldrig används ska inte delas ut.
 * Med brytaren GRANSKARE_PA av finns vägen inte.
 */

export const runtime = "nodejs";

function inte(): NextResponse {
  return NextResponse.json({ ...BILJETTEN_GALLER_INTE }, { status: 401, headers: { "Cache-Control": "no-store" } });
}

export async function POST(request: NextRequest) {
  if (!granskarePa()) {
    return NextResponse.json({ error: "Hittades inte." }, { status: 404 });
  }
  const session = await auth().catch(() => null);
  if (session?.user?.id) {
    return NextResponse.json(
      {
        error: "Du är inloggad. Granskarens session öppnas bara i en webbläsare utan inloggning.",
        message: "You are signed in. The reviewer session only opens in a browser without a sign-in.",
        kod: "inloggad"
      },
      { status: 403, headers: { "Cache-Control": "no-store" } }
    );
  }
  const biljett = biljettUrHuvud(request.headers.get("authorization"));
  if (!biljett) return inte();

  const master = process.env.SNAJP_MASTER_API_KEY;
  if (!master) {
    console.error("granskare: SNAJP_MASTER_API_KEY saknas, inlösningen går inte att göra.");
    return NextResponse.json({ error: "Tjänsten är inte inställd.", message: "Not configured." }, { status: 503 });
  }

  const avbryt = new AbortController();
  const timer = setTimeout(() => avbryt.abort(), 8000);
  let svar: Response;
  try {
    svar = await fetch(`${backendBas()}/api/granskare/inlos`, {
      method: "POST",
      headers: { "X-API-Key": master, "X-Snajp-Biljett": biljett },
      cache: "no-store",
      signal: avbryt.signal
    });
  } catch {
    // Felet säger ingenting om biljetten, och biljetten skrivs inte.
    console.error("granskare: inlösningen nådde inte backenden.");
    return NextResponse.json({ error: "Backenden svarar inte.", message: "The backend does not respond." }, { status: 502 });
  } finally {
    clearTimeout(timer);
  }
  if (!svar.ok) return inte();

  const kropp = (await svar.json().catch(() => null)) as Record<string, unknown> | null;
  const nyckel = kropp?.session;
  const lage = granskarlageUr(kropp);
  if (!arSessionsnyckel(nyckel) || !lage) return inte();

  const ut = NextResponse.json({ giltig_till: lage.giltigTill }, { headers: { "Cache-Control": "no-store" } });
  ut.cookies.set(GRANSKARE_COOKIE, nyckel, {
    path: "/",
    httpOnly: true,
    sameSite: "strict",
    secure: request.nextUrl.protocol === "https:",
    maxAge: sekunderKvar(lage.giltigTill)
  });
  return ut;
}
