"use client";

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
  kicker: { sv: "Paket", en: "Packages" },
  //: Antalet räknas ur PAKET och skrivs inte, så rubriken och korten aldrig går isär.
  rubrik: {
    sv: `${antalPaket.sv} paket.`,
    en: `${antalPaket.en} packages.`
  },
  lede: {
    sv: "Välj en agent eller båda. Paketet anpassas efter er volym och verksamhet.",
    en: "Choose one agent or both. The package is tailored to your volume and business."
  },
  ingar: { sv: "Ingår", en: "Included" },
  populärast: { sv: "Populärast", en: "Most popular" }
} satisfies Record<string, Localized>;

export function PricingSection() {
  const { text } = useLocale();

  return (
    <section id="paket" className="relative scroll-mt-24" aria-labelledby="paket-rubrik">
      {/* Ingen egen grund: på startsidan äger dygnsljuset marken (varmvit här
          nere), och på /kvitton är sidan redan paper. Linjen ritas av rörelsen. */}
      <i aria-hidden="true" data-mo="rule" className="mo-rule" />
      <div className="mx-auto max-w-[1480px] px-6 py-24 md:px-10 md:py-32">
        <p data-mo="up" className="kicker text-mineral">{text(copy.kicker)}</p>
        <h2
          id="paket-rubrik"
          data-mo="lines"
          className="mt-4 max-w-[24ch] font-display text-[clamp(2rem,4.2vw,3.25rem)] font-semibold leading-[1.04] tracking-[-0.03em]"
        >
          {text(copy.rubrik)}
        </h2>
        <p data-mo="up" className="mt-5 max-w-[54ch] text-[1.0625rem] leading-[1.7] text-ink-muted">
          {text(copy.lede)}
        </p>

        {/* Korten i Astryx, med Snajps tema (samma kort som i CRM:et). Temat är
            avgränsat till data-astryx-theme="snajp", så resten av sidan rörs inte,
            och ingen Theme-komponent skriver om <html data-theme> (sidans mörka läge). */}
        <div data-astryx-theme="snajp" className="mt-14 grid gap-6 lg:grid-cols-3">
          {PAKET.map((paket) => (
            <Card
              key={paket.id}
              data-mo="row"
              padding={6}
              elevation={paket.populärast ? "med" : "low"}
              height="100%"
              className={paket.populärast ? "ring-1 ring-ochre/40" : undefined}
            >
              <VStack gap={5}>
                <HStack gap={3} vAlign="center">
                  <StackItem size="fill">
                    <Text as="h3" weight="semibold" className="font-display text-[1.5rem] tracking-[-0.015em]">
                      {paket.namn}
                    </Text>
                  </StackItem>
                  {paket.populärast ? <Token label={text(copy.populärast)} size="sm" className="!bg-ochre/15 !text-warning font-medium" /> : null}
                </HStack>
                <Text color="secondary" className="min-h-[3.25rem]">
                  {text(paket.beskrivning)}
                </Text>
                <VStack gap={3} className="hrule pt-5">
                  <Text type="label" color="secondary">
                    {text(copy.ingar)}
                  </Text>
                  {paket.ingar.map((rad, index) => (
                    <HStack key={index} gap={2} vAlign="start">
                      <Icon icon={Check} size="sm" color="accent" />
                      <Text>{text(rad)}</Text>
                    </HStack>
                  ))}
                </VStack>
              </VStack>
            </Card>
          ))}
        </div>

        <PaketKontakt />
      </div>
    </section>
  );
}
