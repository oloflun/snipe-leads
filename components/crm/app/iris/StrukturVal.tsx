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
 * Valet minns inte mellan sessioner: varje panel börjar på `STANDARDVAL`.
 *
 * `iTest` (granskningen av P6, M2): ett uttryckligt A eller B tar en tråd som står i ett
 * test ur testet (snajp-support/app/leads/upplagg.py:spara_val). Panelen säger det före
 * valet: `true` för ett lead vars tråd står i ett test, "kanske" i massåtgärderna, där
 * några av de valda kan stå i ett.
 *
 * Produktens egna upplägg erbjuds inte här, med flit (docs/plan-buddy/p6.md, val 29): de
 * väljs av produktens test eller standard, och ett uttryckligt eget upplägg per lead hade
 * gjort testets mätning ännu svårare att läsa.
 */
export function StrukturVal({
  value,
  onChange,
  etikett,
  isDisabled,
  disabledMessage,
  iTest
}: Readonly<{
  value: Upplaggsval;
  onChange: (s: Upplaggsval) => void;
  /** Etiketten när valet gäller något särskilt, som de automatiska körningarna i Iris inställningar (steg 4.5). */
  etikett?: Localized;
  isDisabled?: boolean;
  disabledMessage?: string;
  /** Står tråden (eller några av de valda) i ett test? */
  iTest?: boolean | "kanske";
}>) {
  const { text } = useLocale();
  const uttryckligt = value !== "produkt";
  const lamnar: Localized | null = !iTest
    ? null
    : iTest === "kanske"
      ? uttryckligt
        ? { sv: "Ett lead som står i ett test lämnar testet och räknas inte i armen.", en: "A lead that is in a test leaves the test and is not counted in its arm." }
        : { sv: "Väljer du A eller B lämnar ett lead som står i ett test testet.", en: "If you choose A or B, a lead that is in a test leaves the test." }
      : uttryckligt
        ? { sv: "Tråden lämnar testet. Mejlet räknas inte i testets arm.", en: "The thread leaves the test. The email is not counted in the test's arm." }
        : { sv: "Tråden står i ett test. Väljer du A eller B lämnar den testet.", en: "The thread is in a test. If you choose A or B, it leaves the test." };
  return (
    <Selector
      label={text(etikett ?? { sv: "Mejlets upplägg", en: "Email format" })}
      description={lamnar && !uttryckligt ? text(lamnar) : undefined}
      status={lamnar && uttryckligt ? { type: "warning", message: text(lamnar) } : undefined}
      value={value}
      onChange={(v) => (v === "produkt" || v === "a" || v === "b") && onChange(v)}
      options={(["produkt", "a", "b"] as const).map((s) => ({ value: s, label: text(UPPLAGGSVALNAMN[s]), description: text(VALVAD[s]) }))}
      width="100%"
      isDisabled={isDisabled}
      disabledMessage={disabledMessage}
    />
  );
}
