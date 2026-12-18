/**
 * Den anonyma chattens första skyddslinje, i Next-proxyn (2026-12-01).
 *
 * De anonyma routerna under app/api/snajp-support (chat, chat/samtal,
 * jobs/[jobId]) är öppna med flit: besökaren är kundens kund och loggar aldrig
 * in (INV-SEC-010). Kostnadstaken bor i backenden, i databasen
 * (snajp-support/app/api/rate_limit_db.py). Det här är det som står FÖRE dem:
 *
 * - `klientIp`: besökarens adress ur kantproxyns huvuden, som backenden
 *   behöver för sitt tak per adress. Backenden ser annars bara Next-appen.
 * - `franEgetUrsprung`: en annan webbplats ska inte kunna låta sina besökares
 *   webbläsare ställa frågor till en kunds agent.
 * - `Glidfonster`: en skurspärr per adress i processminnet. Den är billig och
 *   omedelbar, och det enda som begränsar läsvägarna (samtal och jobb), som
 *   backenden inte räknar. Den nollställs vid en omstart och delas inte mellan
 *   processer, så den är ett komplement till databastaken, aldrig en ersättning.
 *
 * Ren lövmodul utan Next-importer, så att `node --test` kan köra den.
 */

type Huvuden = { get(namn: string): string | null };

const ADRESSFORM = /^[0-9a-fA-F:.]{3,45}$/;

/**
 * Besökarens adress, eller null när den inte går att läsa ut.
 *
 * `x-real-ip` i första hand: Railways kant sätter den till den anslutande
 * klienten. Annars det SISTA värdet i `x-forwarded-for`, av samma skäl som i
 * backendens demotak (snajp-support/app/api/demo.py): det sista värdet är det
 * proxyn själv lade dit, allt före det har besökaren kunnat skriva.
 *
 * Null hellre än en gissning. Ett tak som räknar på fel värde delas av alla
 * besökare, och då stänger en flitig besökare chatten för alla andra.
 */
export function klientIp(huvuden: Huvuden): string | null {
  const kandidater = [
    huvuden.get("x-real-ip"),
    (huvuden.get("x-forwarded-for") ?? "").split(",").pop()
  ];
  for (const kandidat of kandidater) {
    const varde = (kandidat ?? "").trim();
    if (varde && ADRESSFORM.test(varde)) {
      return varde;
    }
  }
  return null;
}

/**
 * Kommer anropet från en sida på vår egen origin (eller inte från en
 * webbläsare alls)?
 *
 * Webbläsare skickar `Origin` på varje POST och `Sec-Fetch-Site` på varje
 * anrop. Chatten anropar alltid sin egen origin: widgetens iframe ligger hos
 * oss, inte hos kunden. Ett anrop som en webbläsare märkt som korsande, eller
 * vars Origin är en annan värd, kommer alltså från en främmande sida.
 *
 * Saknas båda huvudena släpps anropet igenom. Det är inte en webbläsare, och
 * den som skriver ett eget skript kan ändå sätta vilka huvuden den vill:
 * mot den hjälper taken, inte den här kontrollen.
 */
export function franEgetUrsprung(huvuden: Huvuden): boolean {
  const plats = (huvuden.get("sec-fetch-site") ?? "").trim().toLowerCase();
  if (plats && plats !== "same-origin" && plats !== "none") {
    return false;
  }
  const origin = (huvuden.get("origin") ?? "").trim();
  if (!origin) {
    return true;
  }
  let vard: string;
  try {
    vard = new URL(origin).host.toLowerCase();
  } catch {
    return false;
  }
  const egna = [huvuden.get("x-forwarded-host"), huvuden.get("host")]
    .map((v) => (v ?? "").split(",")[0].trim().toLowerCase())
    .filter(Boolean);
  return egna.includes(vard);
}

/**
 * Skurspärr: högst `max` händelser per nyckel inom `fonsterMs`.
 *
 * Glidande fönster över tidsstämplar. Kartan städas när den vuxit, så att en
 * ström av nya adresser inte kan fylla minnet.
 */
export class Glidfonster {
  private readonly handelser = new Map<string, number[]>();
  private readonly max: number;
  private readonly fonsterMs: number;
  private readonly maxNycklar: number;

  // Utskrivna fält i stället för parameteregenskaper: `node --test` kör filen
  // genom att stryka typerna, och den vägen stöder inte den syntaxen.
  constructor(max: number, fonsterMs: number, maxNycklar = 5000) {
    this.max = max;
    this.fonsterMs = fonsterMs;
    this.maxNycklar = maxNycklar;
  }

  /** Registrerar ett försök. `vantaS` är hur länge den som nekas bör vänta. */
  prova(nyckel: string, nu: number = Date.now()): { tillaten: boolean; vantaS: number } {
    const grans = nu - this.fonsterMs;
    const tidigare = (this.handelser.get(nyckel) ?? []).filter((t) => t > grans);
    if (tidigare.length >= this.max) {
      this.handelser.set(nyckel, tidigare);
      return { tillaten: false, vantaS: Math.max(1, Math.ceil((tidigare[0] + this.fonsterMs - nu) / 1000)) };
    }
    tidigare.push(nu);
    this.handelser.set(nyckel, tidigare);
    if (this.handelser.size > this.maxNycklar) {
      this.stada(grans);
    }
    return { tillaten: true, vantaS: 0 };
  }

  private stada(grans: number): void {
    for (const [nyckel, tider] of this.handelser) {
      if (!tider.some((t) => t > grans)) {
        this.handelser.delete(nyckel);
      }
    }
    // Fortfarande för många aktiva nycklar: släpp de äldsta. Hellre ett
    // nollställt tak för några adresser än ett minne som växer utan gräns.
    for (const nyckel of this.handelser.keys()) {
      if (this.handelser.size <= this.maxNycklar) break;
      this.handelser.delete(nyckel);
    }
  }
}

/**
 * Skurspärrarna för de tre anonyma routerna, per minut.
 *
 * Talen höjdes 2026-12-01: ett kontor eller ett klassrum delar adress, och
 * trettio besökare bakom samma adress ska kunna fråga och vänta på svar
 * samtidigt (docs/PLAN-CHATT-STABILITET-2026-12-01.md). Backendens tak per
 * adress och timme (rate_limit_db.CHATT_ADRESS_TIMME) håller över tid.
 */
export const SKURTAK = {
  /** Nya frågor per adress. Trettio besökare med tre frågor var ryms (det var 20). */
  chatt: new Glidfonster(120, 60_000),
  /** Hämtning av samtalet: vid sidladdning och var fjärde sekund efter en överlämning. */
  samtal: new Glidfonster(60, 60_000),
  /**
   * Pollning av ETT svar, per adress och jobb (se jobbnyckel): som tätast en
   * gång i sekunden. Förut räknades alla jobb på adressen ihop (300), och tre
   * till fyra besökare som väntade samtidigt nådde spärren.
   */
  jobb: new Glidfonster(120, 60_000),
  /** Taket över alla jobb på en adress, mot den som pollar påhittade jobb-id:n. */
  jobbAdress: new Glidfonster(6000, 60_000)
};

/**
 * Loggraden för ett stopp i proxyn: skurspärren, ett främmande ursprung eller
 * en för stor kropp. De här stoppen når aldrig backenden och därmed inte dess
 * larm (snajp-support/app/chattlarm.py), och chatten visar inte längre
 * serverns text. Utan raden syntes de ingenstans. Slag och kund, aldrig
 * besökarens adress. Kunden kommer ur besökarens kropp och klipps till
 * LOGG_KUND_TECKEN tecken, så att en enda fråga inte kan fylla loggen.
 */
export const LOGG_KUND_TECKEN = 64;

export function loggaStopp(slag: string, kund?: string | null): void {
  const klippt = kund == null ? null : Array.from(String(kund)).slice(0, LOGG_KUND_TECKEN).join("");
  console.warn(JSON.stringify({ handelse: "chattstopp_proxy", slag, kund: klippt }));
}

/** Nyckeln för pollningens skurspärr: en räknare per adress och jobb. */
export function jobbnyckel(ip: string, jobbId: string): string {
  return `${ip}:${jobbId}`;
}

export const SKURTEXT = "Det har kommit många frågor på kort tid. Vänta en stund och försök igen.";

/** Största kropp den anonyma chatten tar emot: tre bilder à 6 MB plus text. */
export const MAX_CHATTKROPP_TECKEN = 19_000_000;
