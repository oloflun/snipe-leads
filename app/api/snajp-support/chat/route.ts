import { NextRequest } from "next/server";
import {
  MAX_CHATTKROPP_TECKEN,
  SKURTAK,
  SKURTEXT,
  franEgetUrsprung,
  klientIp,
  loggaStopp
} from "@/lib/snajp/anonymtak";
import { getTenant } from "@/lib/tenants";
import { proxyToBackend } from "../_lib";

export const runtime = "nodejs";
// Render free-tier tar ~1 min att vakna. Utan detta dödar Vercel
// funktionen efter 10 s och en frisk backend ser ut att vara nere.
export const maxDuration = 60;

/**
 * ANONYM MED FLIT (INV-SEC-010). Den här routen är den publika demon,
 * kundernas egna chattlänkar och widgeten på kundernas sajter. Kunden
 * publicerar chatten själv — att kräva inloggning här hade varit att kräva
 * inloggning av kundens kunder, alltså att ta bort produkten.
 *
 * Skyddet är därför ett annat, i två led (2026-12-01):
 *
 * 1. HÄR, före backenden: anropet ska komma från en sida på vår egen origin,
 *    kroppen har ett storlekstak, och en skurspärr per adress i processminnet
 *    stoppar den som skickar frågor i en takt ingen människa skriver i
 *    (lib/snajp/anonymtak.ts).
 * 2. I BACKENDEN, i databasen: tak per chattsession och per adress, räknade i
 *    LLM-anrop och bokförda redan när frågan tas emot, ovanpå tenant-taket och
 *    supportens dygnsbudget (snajp-support/app/api/rate_limit_db.py,
 *    anonyma_chattscopes). Adressen skickas dit i X-Snajp-Klient-Ip.
 *
 * Före det datumet stod här att skyddet var "rate limit per IP i databasen".
 * Det fanns inget sådant tak på den här vägen, bara på /api/demo.
 *
 * Ingen session, ingen kunddata, ingen administrativ yta — routen får bara
 * starta ett chattjobb.
 */
const SESSIONSDOMAN = "@session.snajp.se";

/** Saknad identitet är tillåten (en besökare utan session får ingen historik). */
function arSessionsidentitet(varde: unknown): boolean {
  if (varde === undefined || varde === null) return true;
  return typeof varde === "string" && varde.trim().toLowerCase().endsWith(SESSIONSDOMAN);
}

// Varje avvisning härifrån bär en kod. Chatten översätter koden till sin egen
// text på besökarens språk (lib/snajp/chattbesked.ts); texten i `error` är
// svensk och går bara till en äldre klient. Förut stod svenska och engelska i
// samma rad här, eftersom routen inte vet vilket språk besökaren läser.
const KUNDE_INTE_STARTA =
  "Chatten kunde inte starta. Ladda om sidan och försök igen.";
const FOR_STOR = "Meddelandet är för stort. Skicka en mindre bild.";

export async function POST(request: NextRequest) {
  // En främmande sida ska inte kunna låta sina besökares webbläsare ställa
  // frågor till en kunds agent. Chatten anropar alltid sin egen origin.
  if (!franEgetUrsprung(request.headers)) {
    loggaStopp("framande_ursprung");
    return Response.json({ error: KUNDE_INTE_STARTA, kod: "kunde_inte_starta" }, { status: 403 });
  }

  const ip = klientIp(request.headers);
  if (ip) {
    const tak = SKURTAK.chatt.prova(ip);
    if (!tak.tillaten) {
      loggaStopp("skursparr_fragor");
      return Response.json(
        { error: SKURTEXT, kod: "tak_timme" },
        { status: 429, headers: { "Retry-After": String(tak.vantaS) } }
      );
    }
  }

  // Storlekstaket prövas på Content-Length FÖRE läsningen, så att en jättekropp
  // inte ens tas emot, och på den lästa texten efteråt för den som ljuger om längden.
  const angiven = Number(request.headers.get("content-length") ?? "0");
  if (Number.isFinite(angiven) && angiven > MAX_CHATTKROPP_TECKEN) {
    loggaStopp("for_stor");
    return Response.json({ error: FOR_STOR, kod: "for_stor" }, { status: 413 });
  }
  const body = await request.text();
  if (body.length > MAX_CHATTKROPP_TECKEN) {
    loggaStopp("for_stor");
    return Response.json({ error: FOR_STOR, kod: "for_stor" }, { status: 413 });
  }

  // Tenanten kommer från klientens payload och avgör vilken API-nyckel som
  // används. Den är inte känslig i sig — nyckeln finns bara på servern, så en
  // förfalskad slug ger på sin höjd fel kunds publika kunskapsbas, aldrig
  // åtkomst till någons data.
  let tenant: string | null = null;
  let payload = body;
  try {
    const parsed = JSON.parse(body) as {
      tenant?: string;
      arbetsyta?: unknown;
      is_test?: unknown;
      customer_email?: unknown;
    };
    tenant = parsed.tenant ?? null;
    // Besökaren är anonym och får bara vara sin egen chattsession
    // (`<uuid>@session.snajp.se`, se SupportChat.tsx). Backenden laddar
    // kundens tidigare samtal och sparade fakta in i agentens kontext utifrån
    // adressen — med en riktig mejladress härifrån hade vem som helst kunnat
    // fråga agenten om en annan kunds ärenden (Fas 0-fyndet H1, 2026-11-09).
    // Samma regel som backendens läsväg /api/chat/samtal redan har. En kund
    // som integrerar /api/chat med riktiga adresser gör det med sin egen
    // nyckel mot backenden, inte genom den här anonyma vägen.
    if (!arSessionsidentitet(parsed.customer_email)) {
      loggaStopp("inte_en_chattsession", tenant);
      return Response.json({ error: KUNDE_INTE_STARTA, kod: "kunde_inte_starta" }, { status: 422 });
    }
    // `arbetsyta` ger agenten tenantens interna nyckeltal och får BARA
    // sättas av den autentiserade testchatt-routen. Här är vem som helst —
    // fältet strippas, oavsett värde (2026-10-05).
    //
    // `is_test` märker körningen som test, så att den inte räknas som
    // kundvolym. Också det får bara testchatten sätta: härifrån hade vem som
    // helst kunnat gömma riktig trafik bland testerna (2026-12-01).
    const rensad = parsed as Record<string, unknown>;
    let andrad = false;
    for (const falt of ["arbetsyta", "is_test"]) {
      if (falt in rensad) {
        delete rensad[falt];
        andrad = true;
      }
    }
    if (andrad) {
      payload = JSON.stringify(rensad);
    }
  } catch {
    // Ogiltig JSON får backenden avvisa med sitt eget felmeddelande.
  }

  // Backendens tak per adress (rate_limit_db.chatt_ip_id). Huvudet sätts här
  // på servern ur kantproxyns huvuden, aldrig ur något klienten skickat i kroppen.
  // Chatten utan kund (eller med en okänd slug) är den publika demon: den går
  // med demonyckeln och behåller sina lägre tak i backenden
  // (rate_limit_db.anonyma_chattscopes). En registrerad kund får aldrig huvudet.
  const demochatt = !tenant || !getTenant(tenant);
  const init: RequestInit = {
    method: "POST",
    body: payload,
    headers: {
      ...(ip ? { "X-Snajp-Klient-Ip": ip } : {}),
      ...(demochatt ? { "X-Snajp-Demochatt": "1" } : {})
    }
  };
  return proxyToBackend("/api/chat", init, tenant);
}
