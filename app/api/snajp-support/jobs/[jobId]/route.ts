import { NextRequest } from "next/server";
import { SKURTAK, SKURTEXT, jobbnyckel, klientIp, loggaStopp } from "@/lib/snajp/anonymtak";
import { proxyToBackend } from "../../_lib";

export const runtime = "nodejs";
// Render free-tier tar ~1 min att vakna. Utan detta dödar Vercel
// funktionen efter 10 s och en frisk backend ser ut att vara nere.
export const maxDuration = 60;

/** Ett jobb-id är ett UUID. Allt annat är inte ett jobb vi har skapat. */
const JOBB_ID = /^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$/i;

/**
 * ANONYM MED FLIT (INV-SEC-010). Routen pollar ett jobb som den lika anonyma
 * chat-routen startade — hade den krävt session hade den publika demon aldrig
 * kunnat hämta sitt eget svar.
 *
 * Ytan är smal: bara läsning, bara ett jobb, och backenden kontrollerar att
 * jobbet tillhör den tenant nyckeln pekar på. En skurspärr per adress
 * (lib/snajp/anonymtak.ts) håller pollningen i en takt som en chatt behöver:
 * taket ligger långt över vad flera öppna flikar tillsammans frågar.
 */
export async function GET(
  request: NextRequest,
  { params }: { params: Promise<{ jobId: string }> }
) {
  const { jobId } = await params;

  if (!JOBB_ID.test(jobId)) {
    // Samma svar som backenden ger för ett jobb som inte finns.
    return Response.json({ error: "Jobbet finns inte eller har städats bort." }, { status: 404 });
  }

  const ip = klientIp(request.headers);
  if (ip) {
    // Per jobb först, sedan adressens tak över alla jobb. Ett kontor med
    // trettio väntande besökare delar adress men inte jobb.
    const perJobb = SKURTAK.jobb.prova(jobbnyckel(ip, jobId));
    const tak = perJobb.tillaten ? SKURTAK.jobbAdress.prova(ip) : perJobb;
    if (!tak.tillaten) {
      loggaStopp(perJobb.tillaten ? "skursparr_pollning_adress" : "skursparr_pollning_jobb");
      return Response.json(
        { error: SKURTEXT, kod: "tak_timme" },
        { status: 429, headers: { "Retry-After": String(tak.vantaS) } }
      );
    }
  }

  // Tenanten MÅSTE följa med hit. Jobbet skapades med kundens egen nyckel av
  // chat-routen, och backenden slår upp jobb inom en tenant — pollar vi med
  // demonyckeln finns jobbet inte, och chatten fastnar på "Agenten arbetar" i
  // evighet. Felet syns inte i drift så länge kundens nyckel saknas i env,
  // eftersom båda anropen då faller tillbaka på samma demonyckel.
  //
  // Sluggen kommer från klienten, precis som i chat-routen. Jobb-id:t är ett
  // UUID, så en förfalskad slug ger ingen väg in i någon annans data.
  const tenant = request.nextUrl.searchParams.get("tenant");

  return proxyToBackend(
    `/api/jobs/${encodeURIComponent(jobId)}`,
    { method: "GET" },
    tenant
  );
}
