"use client";

import { useLayoutEffect, useRef } from "react";
import { useLocale } from "@/lib/i18n";
import type { Localized } from "@/lib/i18n";
import "@astryxdesign/core/astryx.css";
import "@/lib/crm/astryx/snajp.css";
import { Check } from "lucide-react";
import { Card } from "@astryxdesign/core/Card";
import { Icon } from "@astryxdesign/core/Icon";
import { HStack, StackItem, VStack } from "@astryxdesign/core/Stack";
import { Text } from "@astryxdesign/core/Text";
import { Token } from "@astryxdesign/core/Token";
import { Theme } from "@astryxdesign/core/theme";
import { snajpTheme } from "@/lib/crm/astryx/snajp";
import { PAKET } from "@/lib/pricing";
import { PaketKontakt } from "@/components/marketing/PaketKontakt";

/**
 * Paketen, utan priser (Antons beslut 2026-11-30: rubriken och de tre paketen
 * tillbaka, beloppen bort; paket och pris avtalas per kund). Under korten
 * står texten om demon och prisförslaget, utan egen rubrik (PaketKontakt.tsx).
 *
 * Innehållet kommer ur `lib/pricing.ts` (namn, beskrivning, vad som ingår).
 * Inga belopp läses här: INV-SEO-001 fäller ett pris i en publik vy.
 */

/**
 * Räkneord, inte siffra. Rubriken är display-typografi och "5 paket." läser
 * som ett formulärfält — men en handskriven rubrik är precis det som gick
 * fel förut, så ordet slås upp ur antalet i stället för att skrivas.
 * Utanför tabellen faller den tillbaka på siffran, vilket är fult men sant.
 */
const RAKNEORD: Record<number, Localized> = {
  1: { sv: "Ett", en: "One" },
  2: { sv: "Två", en: "Two" },
  3: { sv: "Tre", en: "Three" },
  4: { sv: "Fyra", en: "Four" },
  5: { sv: "Fem", en: "Five" },
  6: { sv: "Sex", en: "Six" }
};

const antalPaket = RAKNEORD[PAKET.length] ?? {
  sv: String(PAKET.length),
  en: String(PAKET.length)
};

const copy = {
  //: Antalet räknas ur PAKET och skrivs inte, så rubriken och korten aldrig går isär.
  rubrik: {
    sv: `${antalPaket.sv} paket.`,
    en: `${antalPaket.en} packages.`
  },
  lede: {
    sv: "Välj en agent eller båda. Paketet anpassas efter er volym och verksamhet.",
    en: "Choose one agent or both. The package is tailored to your volume and business."
  },
  populärast: { sv: "Populärast", en: "Most popular" }
} satisfies Record<string, Localized>;

type Rot = { theme: string | null; astryx: string | null; scheme: string };

function lasRot(): Rot | null {
  if (typeof document === "undefined") return null;
  const r = document.documentElement;
  return { theme: r.getAttribute("data-theme"), astryx: r.getAttribute("data-astryx-theme"), scheme: r.style.colorScheme };
}

function skrivRot(rot: Rot) {
  const r = document.documentElement;
  if (rot.theme == null) r.removeAttribute("data-theme");
  else r.setAttribute("data-theme", rot.theme);
  if (rot.astryx == null) r.removeAttribute("data-astryx-theme");
  else r.setAttribute("data-astryx-theme", rot.astryx);
  r.style.colorScheme = rot.scheme;
}

/**
 * Astryx tema runt korten utan att röra resten av sidan. Ett Theme utan förälder
 * är ett rot-tema: det skriver data-theme och data-astryx-theme på <html> och tar
 * bort dem när det avmonteras (Theme.js: useRootThemeSync). På <html> hade
 * data-astryx-theme="snajp" lagt Snajps CRM-tema över hela marknadssidan, och
 * borttaget data-theme hade släckt sidans mörka läge. Vakten läser <html> innan
 * temat monterats och skriver tillbaka det i en layout-effekt (efter temats egen,
 * före ritning), och igen när temat avmonteras. Samma princip som TemaVakt i
 * components/crm/app/CrmRam.tsx.
 */
function AstryxYta({ children }: Readonly<{ children: React.ReactNode }>) {
  const fore = useRef<Rot | null>(lasRot());
  const mode = fore.current?.theme === "dark" ? "dark" : "light";
  useLayoutEffect(() => {
    const rot = fore.current;
    if (rot) skrivRot(rot);
  });
  useLayoutEffect(
    () => () => {
      const rot = fore.current;
      if (rot) window.setTimeout(() => skrivRot(rot), 0);
    },
    []
  );
  return (
    <Theme theme={snajpTheme} mode={mode}>
      {children}
    </Theme>
  );
}

export function PricingSection() {
  const { text } = useLocale();

  return (
    <section id="paket" className="relative scroll-mt-24" aria-labelledby="paket-rubrik">
      {/* Ingen egen grund: på startsidan äger dygnsljuset marken (varmvit här
          nere), och på /kvitton är sidan redan paper. Linjen ritas av rörelsen. */}
      <i aria-hidden="true" data-mo="rule" className="mo-rule" />
      <div className="mx-auto max-w-[1480px] px-6 py-24 md:px-10 md:py-32">
        <h2
          id="paket-rubrik"
          data-mo="lines"
          className="max-w-[24ch] font-display text-[clamp(2rem,4.2vw,3.25rem)] font-semibold leading-[1.04] tracking-[-0.03em]"
        >
          {text(copy.rubrik)}
        </h2>
        <p data-mo="up" className="mt-5 max-w-[54ch] text-[1.0625rem] leading-[1.7] text-ink-muted">
          {text(copy.lede)}
        </p>

        {/* Korten i Astryx med Snajps tema, samma kort som i CRM:et: solid yta,
            ikonplatta, rubrik, etikett och en lista med bockar. */}
        <AstryxYta>
          <div className="mt-14 grid gap-6 lg:grid-cols-3">
            {PAKET.map((paket) => (
              <Card
                key={paket.id}
                data-mo="row"
                padding={6}
                elevation={paket.populärast ? "med" : "low"}
                height="100%"
                // Ljusare än sidans papper och lyft med skugga, så att korten står ut från ytan
                // (Anton 2026-11-30). Blandat ur --paper, så att mörkt läge får en ljusare mörk yta.
                className={
                  paket.populärast
                    ? "!bg-[color-mix(in_oklch,oklch(var(--paper)),white_55%)] !shadow-lift ring-1 ring-ochre/50"
                    : "!bg-[color-mix(in_oklch,oklch(var(--paper)),white_55%)] !shadow-lift ring-1 ring-ink/10"
                }
              >
                <VStack gap={5}>
                  <HStack gap={3} vAlign="center">
                    <StackItem size="fill">
                      <Text as="h3" weight="semibold" className="font-display text-[1.5rem] tracking-[-0.015em]">
                        {/* Bara Support, Leads och Duo på korten (Anton 2026-11-30); namnet i övriga vyer är orört. */}
                        {paket.namn.replace(/^Snajp /, "")}
                      </Text>
                    </StackItem>
                    {paket.populärast ? (
                      <Token label={text(copy.populärast)} size="sm" className="!bg-ochre/15 !text-warning font-medium" />
                    ) : null}
                  </HStack>
                  <Text color="secondary" className="min-h-[3rem] text-[0.9375rem] leading-[1.6]">
                    {text(paket.beskrivning)}
                  </Text>
                  <VStack gap={3} className="border-t border-ink/10 pt-5">
                    {paket.ingar.map((rad, index) => (
                      <HStack key={index} gap={3} vAlign="center">
                        <span aria-hidden className="inline-flex h-5 w-5 shrink-0 items-center justify-center rounded-full bg-moss/15 text-moss">
                          <Icon icon={Check} size="xsm" color="inherit" />
                        </span>
                        <Text className="text-[0.9375rem]">{text(rad)}</Text>
                      </HStack>
                    ))}
                  </VStack>
                </VStack>
              </Card>
            ))}
          </div>
        </AstryxYta>

        <PaketKontakt />
      </div>
    </section>
  );
}
