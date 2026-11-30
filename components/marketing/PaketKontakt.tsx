"use client";

/* Snajp · genre: nordic-editorial · design-system: DESIGN.md · designed-as-app */

import Link from "next/link";
import { useLocale, type Localized } from "@/lib/i18n";
import { mejlaOss } from "@/components/marketing/copy";

/**
 * Pris och offert, utan priser (Antons beslut 2026-11-29: inga priser i någon
 * vy, sektionen om paketen bort helt). Första versionen, med ett markerat ord
 * och en numrerad lista, var "för klyschig" (Anton samma kväll): det här är en
 * rubrik, två meningar och två vägar: boka en demo (Antons lydelse) eller
 * mejla efter en offert.
 *
 * <!-- PRIS: rubrikspalt + text, hårlinje, två vägar; NOT paketkort -->
 */

const copy = {
  //: Ett markerat ord, som sidans andra rubriker (`*ord*`, Anton 2026-11-29: "samma utseende som resten").
  rubrik: { sv: "Pris och *offert*.", en: "Pricing and *quotes*." },
  text: {
    sv: "Kontakta oss så bokar vi en demo där vi går igenom era behov och vilket paket som passar er bäst. Efter demon får ni ett prisförslag.",
    en: "Contact us and we'll book a demo where we go through your needs and which package suits you best. After the demo you'll get a price proposal."
  },
  demo: { sv: "Boka en demo", en: "Book a demo" },
  knapp: { sv: "Begär offert", en: "Request a quote" },
  amne: { sv: "Offertförfrågan", en: "Quote request" }
} satisfies Record<string, Localized>;

/** Rubriken med sitt markerade ord, samma form som `Display` i LandingPhoto.tsx. */
function Rubrik({ varde }: Readonly<{ varde: string }>) {
  return (
    <>
      {varde.split(/\*([^*]+)\*/g).map((del, i) =>
        i % 2 === 1 ? (
          <span key={i} className="italic-disp text-warning">
            {del}
          </span>
        ) : (
          <span key={i}>{del}</span>
        )
      )}
    </>
  );
}

export function PaketKontakt() {
  const { text, locale } = useLocale();

  return (
    <section id="paket" className="relative scroll-mt-24" aria-labelledby="paket-rubrik">
      {/* Ingen egen grund: dygnsljuset äger marken på startsidan. Linjen ritas av rörelsen. */}
      <i aria-hidden="true" data-mo="rule" className="mo-rule" />
      {/* Samma uppdelning som frågesektionen: rubriken i fyra spalter, innehållet
          från sjätte, och en hårlinje som skiljer texten från vägarna vidare. */}
      <div className="mx-auto grid max-w-[1480px] grid-cols-12 gap-y-8 px-6 py-24 md:px-10 md:py-32 lg:gap-x-14">
        <h2
          key={locale}
          id="paket-rubrik"
          data-mo="lines"
          className="col-span-12 max-w-[14ch] font-display text-[clamp(1.875rem,3.6vw,2.875rem)] font-semibold leading-[1.06] tracking-[-0.028em] lg:col-span-4"
        >
          <Rubrik varde={text(copy.rubrik)} />
        </h2>
        <div className="col-span-12 lg:col-span-7 lg:col-start-6">
          <p data-mo="up" className="max-w-[54ch] text-[1.125rem] leading-[1.7] text-ink-muted">{text(copy.text)}</p>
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
      </div>
    </section>
  );
}
