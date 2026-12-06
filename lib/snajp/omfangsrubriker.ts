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

/** Insynen som ingen rad i `medlemsinsyn` ger: alla produkter, inte bara tilldelade, ingen körrätt. */
export const STANDARDINSYN: Insyn = { produkter: null, tilldelade: false, korIris: false };

export function omfangsrubriker(tenant: { userId: string; omfang: Omfang }): Omfangsrubriker {
  const { roll, insyn } = tenant.omfang;
  const rubriker: Omfangsrubriker = { "X-Snajp-User": tenant.userId, "X-Snajp-Roll": roll };
  if ((roll === "saljare" || roll === "lasare") && insyn) {
    rubriker["X-Snajp-Insyn"] = JSON.stringify({
      produkter: insyn.produkter,
      tilldelade: insyn.tilldelade,
      kor_iris: insyn.korIris
    });
  }
  return rubriker;
}

/** En rad ur `medlemsinsyn` som insyn. Saknas raden gäller standardinsynen. */
export function insynUr(
  rad: { produkter: string[] | null; bara_tilldelade: boolean; far_kora_iris: boolean } | null | undefined
): Insyn {
  if (!rad) return STANDARDINSYN;
  return {
    produkter: Array.isArray(rad.produkter) ? rad.produkter.map(String) : null,
    tilldelade: rad.bara_tilldelade === true,
    korIris: rad.far_kora_iris === true
  };
}
