import type { Localized } from "@/lib/i18n";

/**
 * Raden vid ett korts knapp när sparningen föll (`useKortsparning` i
 * components/crm/app/installningar/iris/delar.tsx).
 *
 * Ett fel som kortet redan satt vid sitt fält ska inte stå en gång till vid
 * knappen (orkestratörens bildfynd 2026-12-06 på sidan Företaget): kortet kastar
 * då `VisatVidFalt`, och raden säger bara att ändringen inte sparades. Ett fel
 * utan fält bär sin mening vid knappen som förut.
 */

/** Ett fel som redan står vid sitt fält. `orsak` är det ursprungliga felet. */
export class VisatVidFalt extends Error {
  readonly orsak: unknown;
  constructor(orsak: unknown) {
    super("visat vid fältet");
    this.orsak = orsak;
  }
}

export const SPARADES_INTE: Localized = { sv: "Ändringen sparades inte.", en: "The change was not saved." };

/** `mening` är `feltext` ur lib/crm/iris/installningar.ts (läser `CrmFel`); den skickas in så att modulen går att pröva utan aliasen. */
export function sparfeltext(orsak: unknown, mening: (e: unknown) => Localized): Localized {
  if (orsak instanceof VisatVidFalt) return SPARADES_INTE;
  const f = mening(orsak);
  return { sv: `Ändringen sparades inte: ${f.sv}`, en: `The change was not saved: ${f.en}` };
}

/** Kontrollen före sparningen: hur många fält som har fel, i stället för alltid "ett fält". */
export function faltAttRatta(antal: number): Localized {
  return antal === 1
    ? { sv: "Ett fält behöver rättas innan uppgifterna kan sparas.", en: "A field needs fixing before the details can be saved." }
    : { sv: `${antal} fält behöver rättas innan uppgifterna kan sparas.`, en: `${antal} fields need fixing before the details can be saved.` };
}
