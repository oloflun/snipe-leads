/**
 * Vad hämtningen av kundens webbplats ska ta ut, efter kundens paket (P7,
 * planen 2026-12-04).
 *
 * "support" är hämtningen som den var före P7: artikelutkast till
 * supportagentens kunskapsbas. "salj" är säljfakta i sex slag till Iris. En
 * kund med både Leads och Support får båda i samma hämtning, så att sajten
 * läses en gång. Backenden tar emot listan som `profiler` i
 * POST /api/kb/skanna (snajp-support/app/api/schemas.py, KbSkannaRequest).
 *
 * `null` är en kund utan paketval. Den har standardrätten, Leads och Support,
 * och får därför båda hämtningarna. Före
 * granskningen 2026-12-05 gav `null` bara supporthämtningen, och kunden fick
 * aldrig säljfakta till Iris.
 */
export type Skanningsprofil = "support" | "salj";

export function skanningsprofiler(produkter: readonly string[] | null): Skanningsprofil[] {
  if (produkter === null) return ["support", "salj"];
  const profiler: Skanningsprofil[] = [];
  if (produkter.includes("support")) profiler.push("support");
  if (produkter.includes("leads")) profiler.push("salj");
  return profiler;
}

/** Det knapparna "Läs webbplatsen" skickar till POST /api/kb/skanna. */
export type Skanningskropp = {
  webbplats: string;
  spara: true;
  startad_av: "kund";
  profiler?: Skanningsprofil[];
};

/**
 * Kroppen bakom knapparna i Kunskapsbas (båda ytorna), med kundens profiler.
 *
 * Före rättningen 2026-12-05 skickade knapparna ingen profil, och backenden
 * föll till "support": en kund med bara Leads fick supportutkast och inga
 * säljfakta. Har kunden ingen produkt som läser webbplatsen utelämnas fältet,
 * och backenden avgör som förut.
 */
export function skanningskropp(webbplats: string, produkter: readonly string[] | null): Skanningskropp {
  const profiler = skanningsprofiler(produkter);
  const kropp: Skanningskropp = { webbplats: webbplats.trim(), spara: true, startad_av: "kund" };
  if (profiler.length > 0) kropp.profiler = profiler;
  return kropp;
}

/** Det Lägg till sida och Hämta om skickar: bara adresserna, webbplatsen tar backenden ur kundens egen (P7). */
export type Sidkropp = {
  spara: true;
  startad_av: "kund";
  adresser: string[];
  hamta_om?: true;
  profiler?: Skanningsprofil[];
};

/**
 * Kroppen bakom Lägg till sida (`hamtaOm` falskt) och Hämta om på en källa,
 * med kundens profiler som en hel hämtning. `hamta_om` skickas bara när den är
 * sann: då märks källan inte som tillagd av kunden.
 */
export function sidkropp(adresser: readonly string[], produkter: readonly string[] | null, hamtaOm = false): Sidkropp {
  const profiler = skanningsprofiler(produkter);
  const kropp: Sidkropp = { spara: true, startad_av: "kund", adresser: adresser.map((a) => a.trim()).filter(Boolean) };
  if (hamtaOm) kropp.hamta_om = true;
  if (profiler.length > 0) kropp.profiler = profiler;
  return kropp;
}

/**
 * Ska onboardingens startförsök sparas som en rad med skäl?
 *
 * Ett 2xx är en hämtning som startade, och ett 422 är ett nej som backenden
 * redan har sparat med skälet. Allt annat (taket, ett fel i tjänsten, ingen
 * kontakt alls, `null`) nådde aldrig fram till en hämtning, och då ska kunden
 * ändå se att den inte startade (POST /api/kb/skanna/startfel).
 */
export function startforsoketSparas(status: number | null): boolean {
  if (status === null) return true;
  if (status >= 200 && status < 300) return false;
  return status !== 422;
}
