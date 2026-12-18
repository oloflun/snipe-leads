/**
 * Dirigentens interna händelse i felrapportpanelens Händelser, på valt språk.
 *
 * Backenden (`snajp-support/app/ka/dirigent.py`) sparar raden på svenska med koden:
 * "Den kodande agenten eskalerade (kod)." eller "Sorteringen lämnade över (kod).". Utan
 * översättning stod den så även i den engelska vyn. Raden känns igen bara på exakt den formen;
 * all annan text (till exempel adminens eget meddelande) visas som den skrevs. Koden får
 * adminytans ord (`frKaEsk_…` i lib/admin/sprak.ts), och en okänd kod visas som den kom.
 */
import type { Locale, Localized } from "@/lib/i18n";
import { ADMIN } from "../admin/sprak.ts";

const FORM = /^(Den kodande agenten eskalerade|Sorteringen lämnade över) \(([a-z0-9_]+)\)\.$/;

const VEM: Record<string, Localized> = {
  "Den kodande agenten eskalerade": { sv: "Den kodande agenten eskalerade", en: "The coding agent escalated" },
  "Sorteringen lämnade över": { sv: "Sorteringen lämnade över", en: "The triage handed over" }
};

export function handelsetext(meddelande: string, locale: Locale): string {
  const m = FORM.exec(meddelande.trim());
  if (!m) return meddelande;
  const skal = ADMIN[`frKaEsk_${m[2]}`];
  return `${VEM[m[1]][locale]}: ${skal ? skal[locale] : m[2]}`;
}
