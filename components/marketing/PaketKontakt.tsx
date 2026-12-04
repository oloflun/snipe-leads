"use client";

/* Snajp · genre: nordic-editorial · design-system: DESIGN.md · designed-as-app */

import Link from "next/link";
import { useLocale, type Localized } from "@/lib/i18n";
import { mejlaOss } from "@/components/marketing/copy";

/**
 * Demon och prisförslaget, under paketkorten i PricingSection (Anton
 * 2026-11-30: paketen tillbaka utan priser, och texten om demo och
 * prisförslag nedanför, utan rubriken "Pris och offert").
 *
 * <!-- OFFERT: text, hårlinje, två vägar under korten; NOT en egen sektion -->
 */

const copy = {
  text: {
    sv: "Kontakta oss så bokar vi en demo där vi går igenom era behov och vilket paket som passar er bäst: hur många nya leads ni vill nå varje dag, hur mycket kundtjänst agenten ska ta hand om, eller båda agenterna tillsammans. Efter demon får ni ett prisförslag.",
    en: "Contact us and we'll book a demo where we go through your needs and which package suits you best: how many new leads you want to reach each day, how much customer service the agent should handle, or both agents together. After the demo you'll get a price proposal."
  },
  demo: { sv: "Boka en demo", en: "Book a demo" },
  knapp: { sv: "Begär offert", en: "Request a quote" },
  amne: { sv: "Offertförfrågan", en: "Quote request" }
} satisfies Record<string, Localized>;

export function PaketKontakt() {
  const { text } = useLocale();

  return (
    <div id="offert" className="mt-14 scroll-mt-24">
      <p data-mo="up" className="max-w-[64ch] text-[1.125rem] leading-[1.7] text-ink-muted">
        {text(copy.text)}
      </p>
      <div data-mo="row" className="hrule mt-9 flex flex-wrap items-center gap-x-7 gap-y-4 pt-8">
        <Link
          href="/boka-demo"
          className="focus-ring inline-flex min-h-12 items-center justify-center whitespace-nowrap rounded-input bg-ink px-8 text-[0.9375rem] font-semibold text-paper transition-colors hover:bg-ink2 active:bg-ink2"
        >
          {text(copy.demo)}
        </Link>
        <a
          href={mejlaOss(text(copy.amne))}
          className="focus-ring whitespace-nowrap text-[0.9375rem] font-medium underline underline-offset-4 hover:text-warning"
        >
          {text(copy.knapp)}
        </a>
      </div>
    </div>
  );
}
