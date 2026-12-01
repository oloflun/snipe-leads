import { getToken } from "next-auth/jwt";
import { NextResponse, type NextRequest } from "next/server";
import { isAuthRoute, isProtectedRoute } from "@/lib/routes";
import { frameAncestors, getTenantByPublicKey } from "@/lib/tenants";
import { tolkaExtraOrigins } from "@/lib/tenants/widget";

/**
 * Proxyn läser Auth.js sessions-JWT i stället för Supabases cookie.
 *
 * Den gjorde förut TVÅ databasfrågor per skyddad request för att avgöra om
 * användaren var onboardad. Den frågan ställs numera i layouten i stället, där
 * svaret är färskt, och proxyn gör noll frågor. Det är också vad som gör att
 * den kan köra på Edge, där `pg` inte finns.
 */
export async function proxy(request: NextRequest) {
  const { pathname } = request.nextUrl;

  // Miljön `crm` hos Railway (scripts/railway_crm_miljo.py) har ingen databas
  // och ingen inloggning: den finns för att se layout och struktur. Där leder
  // den inloggade ytan till förhandsvisningen i stället för till /login, som
  // bara kan svara att databasen saknas. Påslaget med en variabel som bara
  // den miljön bär; utan den händer ingenting här.
  if (process.env.CRM_FORHANDSVISNING === "1") {
    const url = request.nextUrl.clone();
    const rest = pathname.startsWith("/crm/") ? pathname.slice("/crm".length) : "";
    url.pathname = `/forhandsvisning/crm${rest}`;
    return NextResponse.redirect(url);
  }

  // Widgetens inbäddningssida: domän-allowlisten per tenant sätts som CSP
  // frame-ancestors HÄR, eftersom en app-router-sida inte kan sätta sina
  // egna svarshuvuden. Det är webbläsaren som upprätthåller listan — läcker
  // den publika nyckeln renderas widgeten ändå inte på en främmande domän.
  // Grenen ligger FÖRE auth-logiken: sidan är publik (kundens kunder), och
  // en redirect till /login hade varit fel svar. Ingen tenant-data läses —
  // uppslaget är registret i lib/tenants, ren kod, Edge-säkert.
  if (pathname.startsWith("/embed/")) {
    const nyckel = pathname.split("/")[2] ?? "";
    const response = NextResponse.next({ request });
    // WIDGET_DEV_ORIGINS: förhandsvisningar och lokal utveckling av kundens
    // sajt (t.ex. http://localhost:3002). Aldrig i produktion — där är
    // kundens egen lista hela sanningen. Samma grind som lib/miljo.ts
    // (arProduktion), utskriven här eftersom den modulen är server-only.
    const produktion =
      (process.env.RAILWAY_ENVIRONMENT_NAME || process.env.ENVIRONMENT || "").trim().toLowerCase() === "main";
    const extra = produktion ? [] : tolkaExtraOrigins(process.env.WIDGET_DEV_ORIGINS);
    response.headers.set("Content-Security-Policy", frameAncestors(getTenantByPublicKey(nyckel), extra));
    // En inbäddningsadress ska aldrig hamna i ett sökindex — samma beslut
    // som sessionssidorna i /chat.
    response.headers.set("X-Robots-Tag", "noindex, nofollow");
    return response;
  }

  // Utan AUTH_SECRET finns ingen session att validera — men det betyder INTE
  // att skyddade routes ska stå öppna. Tvärtom: utan secret är ALLA oinloggade,
  // så skyddade routes redirectas till /login i stället för att släppas igenom.
  // Publika produktsidor fortsätter rendera. Att kasta här tog förut ner varenda
  // route inklusive marknadsföringssidorna; en redirect bara för skyddade routes
  // har inte det problemet. Det här är fail-CLOSED, inte fail-open.
  if (!process.env.AUTH_SECRET) {
    if (isProtectedRoute(pathname)) {
      const loginUrl = request.nextUrl.clone();
      loginUrl.pathname = "/login";
      loginUrl.search = "";
      loginUrl.searchParams.set("next", pathname + request.nextUrl.search);
      return NextResponse.redirect(loginUrl);
    }
    return NextResponse.next({ request });
  }

  const token = await getToken({
    req: request,
    secret: process.env.AUTH_SECRET,
    secureCookie: request.nextUrl.protocol === "https:"
  });

  if (isProtectedRoute(pathname) && !token) {
    const loginUrl = request.nextUrl.clone();
    loginUrl.pathname = "/login";
    // Söksträngen följer med (?vy=korningar), men nollställs först i klonen:
    // annars bar /login också sidans egna parametrar.
    loginUrl.search = "";
    loginUrl.searchParams.set("next", pathname + request.nextUrl.search);
    return NextResponse.redirect(loginUrl);
  }

  if (token && pathname === "/login") {
    const dashboardUrl = request.nextUrl.clone();
    dashboardUrl.pathname = "/dashboard";
    dashboardUrl.search = "";
    return NextResponse.redirect(dashboardUrl);
  }

  // Onboardingdirigeringen bor INTE här. Den låg här och läste ett anspråk ur
  // sessions-token, vilket gav en loop i drift: raden skrevs, cookien sa
  // fortfarande false. Proxyn avgör numera bara EN sak — finns det en session —
  // och det är den enda frågan vars svar inte kan hinna bli inaktuellt.
  // Se lib/auth/onboarding-gate.ts.

  if (token && isAuthRoute(pathname) && pathname !== "/login") {
    return NextResponse.next({ request });
  }

  return NextResponse.next({ request });
}

// Namnet är inte valfritt: Next läser matchern från en export som heter `config`
// (parseMiddlewareConfig i next/dist/build/analysis/get-page-static-info.js).
// Som `proxyConfig` ignorerades den, och proxyn körde auth-anrop på varenda
// request — inklusive anonym trafik på marknadsföringssidorna.
export const config = {
  // Only the authenticated surface. The old matcher still listed /leads, /companies,
  // /emails and friends, which are now either public product pages or 308s into
  // /dashboard, so the proxy was running on anonymous marketing traffic.
  matcher: [
    "/dashboard/:path*",
    "/settings/:path*",
    "/onboarding/:path*",
    // Snajp CRM: egen app bredvid arbetsytan, samma inloggning.
    "/crm/:path*",
    // /admin: proxyn skickar en besökare utan session till /login?next=…,
    // som för /dashboard (protectedRoutePrefixes, INV-AUTH-002). Den gjorde
    // förut ingenting här, och en utgången session fick layoutens 404.
    // Behörigheten avgörs i app/admin/layout.tsx; /api/admin täcks medvetet
    // INTE (en redirect till /login är fel svarsform för ett API-anrop och
    // skulle dölja 404:an där).
    "/admin/:path*",
    "/login",
    // Publik, men behöver per-tenant CSP frame-ancestors (se embed-grenen
    // överst i proxy()) — en statisk headers()-post i next.config kan inte
    // variera per nyckel.
    "/embed/:path*"
  ]
};
