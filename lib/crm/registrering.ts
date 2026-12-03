/**
 * Registreringen med valet förifyllt (steg 7 C, docs/crm/bestallningar/steg-7-testlage-ytor.md
 * punkt 1 och 3). Den publika demons banderoll har två vägar, Starta provperioden och
 * Skapa testkonto, och båda leder hit med sitt val i adressen. Valet följer med hela vägen:
 *
 * 1. `/login?mode=signup&vag=testa` öppnar inloggningen i läget Skapa konto
 *    (components/crm/app/konto/Inloggning.tsx läser `vag`).
 * 2. Kontot skapas och servern svarar med `/onboarding`. Inloggningen lägger på valet
 *    (`medVag`) innan sidan byts; via Google eller Microsoft går valet med i `next`.
 * 3. Onboardingen (components/crm/app/konto/Onboarding.tsx) läser `vag` och förväljer
 *    Starta provperioden eller Testa först. Utan val är provperioden förvald.
 *
 * Valet är bara en förifyllning: kunden kan byta det i onboardingen, och servern
 * (lib/actions/onboarding.ts) avgör som förut ur fältet `testkund`.
 *
 * Ren logik utan `@/`-importer, så att nodens testkörare läser filen som den är
 * (registrering.test.ts).
 */

/** De två vägarna i onboardingen: provperioden direkt, eller testläget först. */
export type Registreringsvag = "provperiod" | "testa";

export const REGISTRERINGSVAGAR: readonly Registreringsvag[] = ["provperiod", "testa"];

/** Adressens parameter som bär valet, på inloggningen och på onboardingen. */
export const VAG_PARAM = "vag";

/** Adressen till registreringen med valet förifyllt: `/login?mode=signup&vag=testa`. */
export function registreringsadress(vag: "provperiod" | "testa"): string {
  return `/login?mode=signup&${VAG_PARAM}=${vag}`;
}

/** Valet ur adressen, eller null när det saknas eller är okänt. */
export function lasVag(varde: string | null | undefined): Registreringsvag | null {
  return (REGISTRERINGSVAGAR as readonly string[]).includes(varde ?? "") ? (varde as Registreringsvag) : null;
}

/**
 * Lägger valet på en adress till onboardingen (`/onboarding`, eller förhandsvisningens
 * `/forhandsvisning/crm-konto/onboarding`). Andra adresser, och en adress utan val,
 * lämnas som de är: valet hör bara hemma där det används.
 */
export function medVag(url: string, vag: Registreringsvag | null): string {
  if (!vag) return url;
  const [utanAnkare, ankare] = url.split("#", 2);
  const [sokvag, fraga = ""] = utanAnkare.split("?", 2);
  if (!/(^|\/)onboarding\/?$/.test(sokvag)) return url;
  const param = new URLSearchParams(fraga);
  param.set(VAG_PARAM, vag);
  return `${sokvag}?${param.toString()}${ankare != null ? `#${ankare}` : ""}`;
}
