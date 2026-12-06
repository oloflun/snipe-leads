import type { Roll } from "../auth/roller.ts";

/**
 * Användarens omfång till backenden (planen P11, docs/plan-buddy/p11.md).
 *
 * Varje anrop med kundens nyckel som görs åt en inloggad användare bär
 * `X-Snajp-User`, `X-Snajp-Roll` och, för säljare och läsare med begränsad
 * insyn, `X-Snajp-Insyn`. Backenden (`snajp-support/app/omfang.py`) gör dem
 * till ett omfång som lagringen filtrerar på och som avgör skrivrätten. Den
 * litar på dem bara med en nyckel med fullt omfång, som bara servern har.
 *
 * En användare utan roll är en läsare utan insyn i backenden: ett anrop som
 * glömmer rubrikerna ser ingenting och skriver ingenting. Därför byggs
 * rubrikerna bara här, och `lib/snajp/omfangsrubriker.test.ts` fäller en fil
 * som anropar backenden med kundens nyckel utan dem (eller står i registret
 * med skäl, som maskinanropen utan användare).
 */

/** Insyn för en säljare eller läsare (tabellen `medlemsinsyn`, migration 196). */
export type Insyn = {
  /** null: alla produkter. En lista: bara de produkterna, och aldrig ett lead utan produkt. */
  produkter: string[] | null;
  /** Bara leads där användaren är ansvarig, och bara körningar den startat. */
  tilldelade: boolean;
  /** Säljaren får köra Iris. */
  korIris: boolean;
};

export type Omfang = { roll: Roll; insyn: Insyn | null };

export type Omfangsrubriker = {
  "X-Snajp-User": string;
  "X-Snajp-Roll": Roll;
  "X-Snajp-Insyn"?: string;
};

/** Ägarens omfång: kundbesöket och demovyn (agentens val 6 i p11.md). */
export const AGARENS_OMFANG: Omfang = { roll: "agare", insyn: null };

/** Alla produkter, inte bara tilldelade, ingen körrätt: Teams förval när en insyn väljs. */
export const STANDARDINSYN: Insyn = { produkter: null, tilldelade: false, korIris: false };

/**
 * Insynen utan rad i `medlemsinsyn`, utan adress eller utan tabellen: ingenting
 * (granskningen S1). Insynen är nycklad på adressen, så en säljare vars adress
 * inte stämmer med raden hade annars sett allt. Gränssnittet säger det
 * (`harIngenInsyn`), och ägaren eller en admin väljer insyn under Team.
 */
export const INGEN_INSYN: Insyn = { produkter: [], tilldelade: false, korIris: false };

/** Saknar säljaren eller läsaren insyn helt (ingen produkt vald)? */
export function harIngenInsyn(roll: Roll | null | undefined, insyn: Insyn | null | undefined): boolean {
  if (roll !== "saljare" && roll !== "lasare") return false;
  return !insyn || (Array.isArray(insyn.produkter) && insyn.produkter.length === 0);
}

export function omfangsrubriker(tenant: { userId: string; omfang: Omfang }): Omfangsrubriker {
  const { roll, insyn } = tenant.omfang;
  const rubriker: Omfangsrubriker = { "X-Snajp-User": tenant.userId, "X-Snajp-Roll": roll };
  if (roll === "saljare" || roll === "lasare") {
    // Alltid med rubriken: utan insyn skickas den tomma, så att backenden aldrig gissar.
    const i = insyn ?? INGEN_INSYN;
    rubriker["X-Snajp-Insyn"] = JSON.stringify({
      produkter: i.produkter,
      tilldelade: i.tilldelade,
      kor_iris: i.korIris
    });
  }
  return rubriker;
}

/** En rad ur `medlemsinsyn` som insyn. Saknas raden är insynen ingenting (`INGEN_INSYN`). */
export function insynUr(
  rad: { produkter: string[] | null; bara_tilldelade: boolean; far_kora_iris: boolean } | null | undefined
): Insyn {
  if (!rad) return INGEN_INSYN;
  return {
    produkter: Array.isArray(rad.produkter) ? rad.produkter.map(String) : null,
    tilldelade: rad.bara_tilldelade === true,
    korIris: rad.far_kora_iris === true
  };
}
