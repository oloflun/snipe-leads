"use client";

import { FaqDragspel } from "@/components/marketing/FaqDragspel";
import { SidAvslut, SidRubrik } from "@/components/marketing/InnehallsSida";
import { KONTAKT_MEJL, shared } from "@/components/marketing/copy";
import { useLocale, type Localized } from "@/lib/i18n";

const COPY = {
  rubrik: { sv: "Frågor och svar", en: "Questions and answers" },
  ingress: {
    sv: "Det vi oftast får frågor om, besvarat kort. Hittar du inte svaret tar vi det på en demo i stället.",
    en: "What we are asked most often, answered briefly. If you cannot find the answer, we will go through it in a demo instead."
  },
  avslutRubrik: { sv: "Kvar med en fråga?", en: "Still have a question?" },
  avslutText: {
    sv: "Femton minuter räcker för att se plattformen köra mot era egna ärenden. Vi säger rakt ut om vi tror att det passar er.",
    en: "Fifteen minutes is enough to see the platform run on your own cases. We tell you straight whether we think it suits you."
  }
} satisfies Record<string, Localized>;

/** Innehållet på /faq. Klientkomponent av samma skäl som VartTeam. */
export function FaqInnehall() {
  const { text } = useLocale();
  return (
    <>
      <SidRubrik rubrik={text(COPY.rubrik)} ingress={text(COPY.ingress)} />

      <FaqDragspel />

      <SidAvslut
        rubrik={text(COPY.avslutRubrik)}
        text={text(COPY.avslutText)}
        primar={{ etikett: text(shared.menyBokaDemo), href: "/boka-demo" }}
        sekundar={{ etikett: text(shared.secondaryCta), href: `mailto:${KONTAKT_MEJL}` }}
      />
    </>
  );
}
