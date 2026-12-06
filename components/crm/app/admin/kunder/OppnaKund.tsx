"use client";

/**
 * Öppna en kunds arbetsyta i admin-läge (AD-011): samma kundbesök som Byt kund,
 * genom skalets åtgärd (`bytVy("kund:<slug>")`, components/crm/app/Skalet.tsx), som
 * kör dagens server action med grinden, cookien och loggen `log_admin_impersonation`
 * och sedan öppnar sidan hårt. Förhandsvisningen byter bara läge i adressen.
 *
 * Förloppet står på knappen (laddar) och ett misslyckat byte i en notis, där knappen
 * trycktes. Ett lyckat byte laddar om sidan, och kundbesökets banderoll tar över.
 */
import { useState } from "react";
import { Eye } from "lucide-react";
import { Button } from "@astryxdesign/core/Button";
import { Icon } from "@astryxdesign/core/Icon";
import { useToast } from "@astryxdesign/core/Toast";
import { useSkaletsAtgarder } from "@/components/crm/app/Skalet";
import { useLocale } from "@/lib/i18n";
import { besoksbesked } from "@/lib/snajp/supportatkomst";

/** `ikon`: bara ögat, med hela meningen som namn och tips (kundtabellen och telefonens sidhuvud). */
export function OppnaKund({ slug, namn, variant = "ghost", ikon = false }: Readonly<{ slug: string; namn: string; variant?: "ghost" | "secondary"; ikon?: boolean }>) {
  const { text } = useLocale();
  const { bytVy, kanBesoka } = useSkaletsAtgarder();
  const visa = useToast();
  const [oppnar, setOppnar] = useState(false);

  async function oppna() {
    if (oppnar) return;
    setOppnar(true);
    // Supportåtkomsten (planen P10): utan kundens tillstånd öppnas inget, och beskedet säger varför.
    // En fråga som inte gick fram är inget nej från kunden och får ett eget besked.
    const besked = besoksbesked(await kanBesoka(slug).catch(() => null));
    if (besked) {
      setOppnar(false);
      visa({ type: "error", body: text(besked), uniqueID: "crm-oppna-kund" });
      return;
    }
    const bytt = await bytVy(`kund:${slug}`).catch(() => false);
    if (!bytt) {
      setOppnar(false);
      visa({ type: "error", body: text({ sv: `${namn} gick inte att öppna. Försök igen.`, en: `${namn} could not be opened. Try again.` }), uniqueID: "crm-oppna-kund" });
    }
  }

  return (
    <Button
      size="sm"
      variant={variant}
      tooltip={ikon ? text({ sv: `Öppna arbetsytan för ${namn}`, en: `Open the workspace for ${namn}` }) : text({ sv: "Kundens arbetsyta, som kunden ser den", en: "The customer's workspace, as the customer sees it" })}
      label={text({ sv: `Öppna arbetsytan för ${namn} i admin-läge`, en: `Open the workspace for ${namn} in admin mode` })}
      icon={<Icon icon={Eye} size="sm" />}
      isLoading={oppnar}
      isIconOnly={ikon}
      onClick={() => void oppna()}
    >
      {ikon ? null : text({ sv: "Öppna", en: "Open" })}
    </Button>
  );
}
