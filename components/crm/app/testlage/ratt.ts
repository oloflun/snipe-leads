"use client";

/**
 * Testläget som skrivrätt (steg 7, punkt 5): en enskild knapp som testläget stänger
 * (Ladda ner CSV, Exportera CSV, Kopiera eller flytta till kund, Ny anslutning) stängs av
 * med skälet som tooltip, i samma form som läsrollens och kundbesökets (`Skrivratt` i
 * kit.tsx, kombineras med `bada`). En hel yta låses i stället med `LastITestlage` (Last.tsx).
 *
 * Skälen står här, så att Last.tsx och knapparna säger samma sak.
 */
import type { Skrivratt } from "@/components/crm/app/kit";
import { useTestlage } from "@/components/crm/app/testlage/kalla";
import { useLocale, type Localized } from "@/lib/i18n";

/** Det allmänna skälet, när ytan inte har ett eget. */
export const TESTLAGE_SKAL: Localized = {
  sv: "I testläget görs inga riktiga kopplingar och inget skickas.",
  en: "In test mode no real connections are made and nothing is sent."
};

/**
 * Exporten och kopieringen (docs/crm/TESTLAGE.md § 1.5): CSV:erna byggs i webbläsaren av
 * rader som redan är hämtade, så backenden kan inte spärra dem. Knappen är det enda låset.
 */
export const EXPORT_SKAL: Localized = {
  sv: "I testläget går det inte att ladda ner eller kopiera listor.",
  en: "In test mode lists cannot be downloaded or copied."
};

/**
 * Får den som tittar göra det testläget stänger, och varför inte. `far` är sant utanför
 * testläget (och innan läget lästs för en arbetsyta som inte är testkund). Skälet säger
 * vad som gäller och vem som kan ändra det: ägaren startar provperioden under
 * Inställningar, övriga får veta att ägaren kan.
 */
export function useTestlageratt(vad: Localized = TESTLAGE_SKAL): Skrivratt {
  const { text } = useLocale();
  const { last, agare } = useTestlage();
  if (!last) return { far: true, skal: null };
  const vag = agare
    ? text({ sv: "Starta provperioden under Inställningar för att göra det.", en: "Start the trial under Settings to do it." })
    : text({ sv: "Arbetsytans ägare kan starta provperioden.", en: "The owner of the workspace can start the trial." });
  return { far: false, skal: `${text(vad)} ${vag}` };
}
