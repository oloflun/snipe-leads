import "server-only";

import { SNAJP_SUPPORT_URL } from "@/app/api/snajp-support/_lib";
import { startforsoketSparas, type Skanningsprofil } from "@/lib/snajp/skanningsprofiler";
import { omfangsrubriker, type Omfang } from "@/lib/snajp/omfangsrubriker";

/**
 * Startar skanningen av kundens egen webbplats, åt kunden, när onboardingen
 * sparas (Antons beställning 2026-11-18).
 *
 * Backenden (POST /api/kb/skanna med `spara`) läser sajten och sparar
 * artikelutkast som FÖRSLAG. Kunskapsbasen rörs aldrig: ett förslag blir en ny
 * artikel först när kunden lägger till det, och en rubrik som redan finns hos
 * kunden föreslås inte (app/api/kb.py, `nya_forslag`). Förloppet och utfallet
 * sparas (migration 121) och visas i Översikt › Kom igång och Kunskapsbas.
 *
 * Svaret väntas in bara tills backenden tagit emot jobbet (202), aldrig tills
 * skanningen är klar. Det fäller aldrig onboardingen: en skanning som inte
 * kunde starta sparas ändå med skälet, så kunden ser varför. Ett nej från
 * backenden (422) sparar backenden själv. Ett startförsök som aldrig nådde
 * fram (taket, ett fel i tjänsten, ingen kontakt) sparas genom
 * POST /api/kb/skanna/startfel. Före rättningen 2026-12-05 loggades det bara,
 * och kunden såg ingenting. Raden är ett startförsök och inte en hämtning:
 * den förbrukar inte det direkta tillägget och låser ingen webbplats
 * (snajp-support/app/api/kb.py, `spara_startforsok`).
 *
 * Bara här. Inloggningsvägen (fyllStandardinstallningarEnGang) startar aldrig
 * en skanning: en ny hämtning av sajten är tillägget Synkad kunskapsbas, inte
 * uppsättningen (docs/pilot_onboarding.md).
 *
 * `profiler` (P7, lib/snajp/skanningsprofiler.ts) säger vad som tas ut:
 * "support" är artikelutkasten ovan, "salj" är säljfakta till Iris, som
 * backenden vid den första hämtningen lägger till direkt, märkta "från
 * webbplatsen". Utelämnad är den "support", som före P7.
 *
 * Nyckeln har fullt omfång, så anropet bär alltid den inloggades rubriker
 * (`omfangsrubriker`, granskningen M4): backenden prövar rollen som för
 * varje annan väg, och skanningen startas aldrig som hela kunden.
 */
export async function startaWebbplatsskanning(
  apiKey: string,
  webbplats: string,
  anvandare: { userId: string; omfang: Omfang },
  profiler: Skanningsprofil[] = ["support"]
): Promise<void> {
  if (!webbplats.trim()) return;
  let status: number | null = null;
  try {
    const svar = await fetch(`${SNAJP_SUPPORT_URL}/api/kb/skanna`, {
      method: "POST",
      headers: { "Content-Type": "application/json", "X-API-Key": apiKey, ...omfangsrubriker(anvandare) },
      body: JSON.stringify({ webbplats, spara: true, startad_av: "onboarding", profiler }),
      cache: "no-store",
      signal: AbortSignal.timeout(15_000)
    });
    status = svar.status;
  } catch (error) {
    console.error("[onboarding] webbplatsskanningen startade inte:", error);
  }
  if (!startforsoketSparas(status)) return;
  if (status !== null) console.error(`[onboarding] webbplatsskanningen startade inte: ${status}`);
  await sparaStartforsok(apiKey, webbplats, profiler);
}

/**
 * Sparar startförsöket som en rad med skäl, så att Kom igång och Kunskapsbas
 * visar att hämtningen inte startade och kunden kan starta den själv.
 *
 * Bästa försök: svarar inte backenden här heller finns ingenstans att spara,
 * och då loggas det. Onboardingen fälls aldrig.
 */
async function sparaStartforsok(apiKey: string, webbplats: string, profiler: Skanningsprofil[]): Promise<void> {
  try {
    const svar = await fetch(`${SNAJP_SUPPORT_URL}/api/kb/skanna/startfel`, {
      method: "POST",
      headers: { "Content-Type": "application/json", "X-API-Key": apiKey },
      body: JSON.stringify({ webbplats, startad_av: "onboarding", profiler }),
      cache: "no-store",
      signal: AbortSignal.timeout(10_000)
    });
    if (!svar.ok) console.error(`[onboarding] startförsöket kunde inte sparas: ${svar.status}`);
  } catch (error) {
    console.error("[onboarding] startförsöket kunde inte sparas:", error);
  }
}
