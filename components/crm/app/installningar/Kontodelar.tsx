"use client";

import { usePathname } from "next/navigation";
import { Lock } from "lucide-react";
import { Icon } from "@astryxdesign/core/Icon";
import { useDashboard } from "@/components/dashboard/DashboardContext";
import { far } from "@/lib/auth/roller";
import { arPublikDemo } from "@/lib/crm/forhandsvisning";
import type { Kontolage } from "@/lib/crm/konto";

/**
 * Det Kontots sektioner (steg 5.5) delar: läget den som tittar är i, och raden
 * som skriver ut varför knapparna är avstängda (samma rad som i Kanaler och
 * Överlämnade, med låset framför).
 */

/** Läsroll, kundbesök, adminens demovy och den publika demon, ur `useDashboard()` och adressen. */
export function useKontolage(): Kontolage {
  const { arLasare, impersonation, vy, roll } = useDashboard();
  const vag = usePathname() ?? "";
  return {
    lasare: arLasare,
    hanterarTeam: roll ? far(roll, "team") : undefined,
    besok: Boolean(impersonation),
    demovy: vy === "demo",
    publikDemo: arPublikDemo(vag)
  };
}

/** Varför något är avstängt, utskrivet. Ingenting när inget är avstängt. */
export function Skalrad({ skal }: Readonly<{ skal: string | null }>) {
  if (!skal) return null;
  return (
    <p className="flex items-start gap-2 pb-1 pt-2 text-[0.8125rem] leading-5 text-ink-muted">
      <span className="mt-0.5 shrink-0">
        <Icon icon={Lock} size="sm" color="inherit" />
      </span>
      <span>{skal}</span>
    </p>
  );
}
