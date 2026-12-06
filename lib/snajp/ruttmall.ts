/**
 * Ruttens mall för åtkomstloggen (planen P10, migration 201).
 *
 * Under ett kundbesök loggas varje anrop som Snajps personal gör i kundens
 * arbetsyta. Loggen ska säga VAD som lästes ("ett leads kort", "inkorgen"),
 * aldrig vilket lead, vilken adress eller vad någon sökte på. Därför skrivs
 * vägen om till en mall innan den lämnar webben:
 *
 * - frågesträngen och ankaret tas bort (där står sökord, filter och sidor);
 * - ett led behålls bara om det ser ut som ett ruttnamn (gemener, siffror,
 *   bindestreck och understreck, börjar med en bokstav, högst 40 tecken).
 *   Allt annat, alltså id:n, mejladresser, domäner, tal och kodade värden,
 *   blir `{id}`.
 *
 * Regeln är en vitlista med flit: ett nytt slags värde i en väg hamnar som
 * `{id}` utan att någon behöver komma ihåg att lägga till det.
 */

const RUTTNAMN = /^[a-z][a-z0-9_-]{0,39}$/;
/** Ett id som råkar börja på en bokstav: långa led med siffror är inte ruttnamn. */
const SER_UT_SOM_ID = /^(?=.*\d)[a-z0-9_-]{16,}$/;

export function ruttmall(vag: string): string {
  const utanFraga = (vag ?? "").split("?", 1)[0].split("#", 1)[0];
  const led = utanFraga.split("/").filter(Boolean).slice(0, 12);
  const mall = led.map((l) => (RUTTNAMN.test(l) && !SER_UT_SOM_ID.test(l) ? l : "{id}"));
  return `/${mall.join("/")}`.slice(0, 300);
}
