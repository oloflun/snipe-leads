"use client";

import { Selector } from "@astryxdesign/core/Selector";
import { useLocale, type Localized } from "@/lib/i18n";
import type { Struktur, Upplaggsval } from "@/lib/leads/struktur";

/** Strukturernas namn, samma överallt där en körning eller ett utkast visar sin struktur. */
export const STRUKTURNAMN: Record<Struktur, Localized> = {
  a: { sv: "A, utförlig", en: "A, detailed" },
  b: { sv: "B, kort och rakt på", en: "B, short and direct" }
};

/** Valets namn, med produktens upplägg först (planen P6). */
export const UPPLAGGSVALNAMN: Record<Upplaggsval, Localized> = {
  produkt: { sv: "Produktens upplägg", en: "The product's format" },
  ...STRUKTURNAMN
};

/** Vad varje val är, i valets förklaring. */
const VALVAD: Record<Upplaggsval, Localized> = {
  produkt: {
    sv: "Leadets tidigare upplägg, annars produktens test eller standardupplägg.",
    en: "The lead's earlier format, otherwise the product's test or default format."
  },
  a: { sv: "En ingång om dem, vad agenten gör, erbjudandet och en inbjudan.", en: "An opening about them, what the agent does, the offer and an invitation." },
  b: { sv: "Ett kort mejl som slutar med en fråga om vad agenten kan ge dem.", en: "A short email that ends with a question about what the agent can do for them." }
};

/**
 * Valet av utkastets upplägg (LK-135, LR-074, planen P6): EN komponent för Skriv om i
 * utkastredigeraren, Skapa utkast i leadets panel och Iris-listans Skapa utkast, så att
 * namnen och förklaringarna aldrig skiljer sig åt. Produktens upplägg är standard; A och
 * B står kvar som uttryckliga val. Kör Iris har inget val: körningen följer produkten.
 * Den minns inget själv: den som använder den sparar valet (`sparaUpplaggsval`).
 */
export function StrukturVal({
  value,
  onChange,
  etikett,
  isDisabled,
  disabledMessage
}: Readonly<{
  value: Upplaggsval;
  onChange: (s: Upplaggsval) => void;
  /** Etiketten när valet gäller något särskilt, som de automatiska körningarna i Iris inställningar (steg 4.5). */
  etikett?: Localized;
  isDisabled?: boolean;
  disabledMessage?: string;
}>) {
  const { text } = useLocale();
  return (
    <Selector
      label={text(etikett ?? { sv: "Mejlets upplägg", en: "Email format" })}
      value={value}
      onChange={(v) => (v === "produkt" || v === "a" || v === "b") && onChange(v)}
      options={(["produkt", "a", "b"] as const).map((s) => ({ value: s, label: text(UPPLAGGSVALNAMN[s]), description: text(VALVAD[s]) }))}
      width="100%"
      isDisabled={isDisabled}
      disabledMessage={disabledMessage}
    />
  );
}
