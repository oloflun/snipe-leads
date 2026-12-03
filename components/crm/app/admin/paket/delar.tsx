"use client";

/** Det Paket och avtal delar mellan listan och kundens panel (steg 5.16). */

import { useCallback } from "react";
import type { Ton } from "@/components/crm/app/kit";
import { a } from "@/lib/admin/sprak";
import type { Kontolage } from "@/lib/crm/adminpaket";
import { useLocale, type Localized } from "@/lib/i18n";
import { formateraPris } from "@/lib/pricing";

/** Kontolägets namn, etikett och färg i ringen (AD-101: aktiv grön, pausad gul, avslutad röd). */
export const KONTOLAGE: Record<Kontolage, { namn: Localized; badge: "green" | "yellow" | "red"; farg: string; ton: Ton | "fara" }> = {
  aktiv: { namn: { sv: "Aktiv", en: "Active" }, badge: "green", farg: "oklch(var(--moss))", ton: "mossa" },
  pausad: { namn: { sv: "Pausad", en: "Paused" }, badge: "yellow", farg: "oklch(var(--chart-ochre))", ton: "ockra" },
  avstangd: { namn: { sv: "Avslutad", en: "Closed" }, badge: "red", farg: "oklch(var(--danger))", ton: "fara" }
};

/** Priset för paketet per månad, eller Pris på förfrågan. Tomt utan paket. */
export function usePris() {
  const { locale } = useLocale();
  return useCallback(
    (pris: number | null | undefined, harPaket: boolean) => {
      if (!harPaket) return "";
      if (pris == null) return a("prisPaForfragan", locale);
      return `${formateraPris(pris, locale === "sv" ? "sv-SE" : "en-GB")}${a("perManad", locale)}`;
    },
    [locale]
  );
}
