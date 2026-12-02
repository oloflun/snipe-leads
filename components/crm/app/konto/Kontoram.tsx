"use client";

// Astryx CSS och CRM:ets egna, i samma ordning som skalet (CrmRam.tsx).
import "@astryxdesign/core/reset.css";
import "@astryxdesign/core/astryx.css";
import "@/lib/crm/astryx/snajp.css";
import "@/components/crm/app/crm.css";
import "@/components/crm/app/konto/konto.css";

import { useEffect, useRef } from "react";
import NextLink from "next/link";
import { Languages } from "lucide-react";
import { Button } from "@astryxdesign/core/Button";
import { Icon } from "@astryxdesign/core/Icon";
import { InternationalizationProvider } from "@astryxdesign/core/i18n";
import { LinkProvider } from "@astryxdesign/core/Link";
import svSE from "@astryxdesign/core/locales/sv-SE.generated.js";
import { Theme } from "@astryxdesign/core/theme";
import { Logo } from "@/components/Logo";
import { snajpTheme } from "@/lib/crm/astryx/snajp";
import { ASTRYX_SVENSKA } from "@/lib/crm/astryx/svenska";
import { useLocale } from "@/lib/i18n";
import { colorScheme, dataTheme, type Tema } from "@/lib/tema";

/**
 * NYTT MÖNSTER (steg 5.17): en egen sida utanför skalet, i CRM:ets form. För
 * inloggningen, återställningen och onboardingen, som visas innan det finns en
 * arbetsyta att rita skalet runt.
 *
 * Samma tema och språk som skalet (CrmRam.tsx): Astryx `Theme` med Snajps tema,
 * `<html data-theme>` stämplat av servern ur cookien `snajp.tema`, Geist och
 * Fraunces från rotlayouten. Den marinblå tvätten och bladet i papper är skalets
 * ytor (konto.css). Överst loggan (till startsidan) och språkvalet.
 *
 * `bredd`: bladets största bredd (inloggningen är smal, onboardingen bred).
 *
 * Temat byts inte här: det följer cookien, som i dag. Vakten nedan gör samma sak
 * som `TemaVakt` i CrmRam.tsx: Astryx rot-tema tar bort `<html data-theme>` när
 * det avmonteras, och vakten sätter tillbaka det temat servern stämplade.
 */
export function Kontoram({
  tema,
  bredd = 440,
  topp,
  fot,
  children
}: Readonly<{
  tema: Tema;
  bredd?: number;
  /** Det som står till höger i raden ovanför bladet, före språkvalet (Logga ut i onboardingen). */
  topp?: React.ReactNode;
  /** Raden under bladet (länkar). */
  fot?: React.ReactNode;
  children: React.ReactNode;
}>) {
  const { locale, text, toggleLocale } = useLocale();
  const senaste = useRef(tema);
  useEffect(() => {
    senaste.current = tema;
  }, [tema]);
  useEffect(
    () => () => {
      window.setTimeout(() => {
        const rot = document.documentElement;
        const varde = dataTheme(senaste.current);
        if (varde) rot.setAttribute("data-theme", varde);
        else rot.removeAttribute("data-theme");
        rot.style.colorScheme = colorScheme(senaste.current);
      }, 0);
    },
    []
  );

  return (
    // Aldrig mode="system": då tar Astryx bort <html data-theme>, som Snajps mörka läge läser.
    <Theme theme={snajpTheme} mode={tema === "morkt" ? "dark" : "light"}>
      <InternationalizationProvider locale={locale === "sv" ? "sv-SE" : "en"} messages={{ "sv-SE": svSE }} overrides={{ "sv-SE": ASTRYX_SVENSKA }}>
        <LinkProvider component={NextLink}>
          <main className="crm-konto">
            <div className="crm-konto-topp" style={{ maxWidth: bredd }}>
              <NextLink href="/" className="crm-logga" aria-label={text({ sv: "Snajp, till startsidan", en: "Snajp, back to home" })}>
                <Logo tone="paper" />
              </NextLink>
              <span className="flex items-center gap-1">
                {topp}
                <Button
                  variant="ghost"
                  size="md"
                  icon={<Icon icon={Languages} size="sm" />}
                  label={text({ sv: "English", en: "Svenska" })}
                  tooltip={text({ sv: "Byt språk till engelska", en: "Change the language to Swedish" })}
                  onClick={toggleLocale}
                />
              </span>
            </div>
            <div className="crm-konto-blad" style={{ maxWidth: bredd }}>
              {children}
            </div>
            {fot ? (
              <div className="crm-konto-fot" style={{ maxWidth: bredd }}>
                {fot}
              </div>
            ) : null}
          </main>
        </LinkProvider>
      </InternationalizationProvider>
    </Theme>
  );
}
