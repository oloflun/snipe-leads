"use client";

import { KvittoGrind } from "@/components/crm/app/kvitton/delar";
import { useLocale, type Localized } from "@/lib/i18n";

const RUBRIK: Record<"oversikt" | "underlag" | "assistenten", Localized> = {
  oversikt: { sv: "Kvitto-översikt", en: "Receipts overview" },
  underlag: { sv: "Kvitton", en: "Receipts" },
  assistenten: { sv: "Kvitto-assistenten", en: "Receipt assistant" }
};

/**
 * Kvittovyerna bakom produktgrinden (KV-03), med vyns rubrik på läsarens språk, så att
 * serversidorna (app/(app)/dashboard/kvitton) och förhandsvisningen ritar samma förklaring när
 * arbetsytan saknar `bookkeeping`.
 */
export function KvittoGrindad({ vy, bas = "/dashboard", children }: Readonly<{ vy: keyof typeof RUBRIK; bas?: string; children: React.ReactNode }>) {
  const { text } = useLocale();
  return (
    <KvittoGrind bas={bas} rubrik={text(RUBRIK[vy])}>
      {children}
    </KvittoGrind>
  );
}
