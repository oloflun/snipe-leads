"use client";

import { BokaDemoFormular } from "@/components/marketing/BokaDemoFormular";
import { SidRubrik } from "@/components/marketing/InnehallsSida";
import { useLocale, type Localized } from "@/lib/i18n";

const RUBRIK: Localized = { sv: "Boka en demo", en: "Book a demo" };
const INGRESS: Localized = {
  sv: "Femton till tjugo minuter. Vi visar plattformen live mot era egna ärenden, svarar på det ni undrar och säger rakt ut om vi tror att den passar er.",
  en: "Fifteen to twenty minutes. We show the platform live on your own cases, answer your questions and tell you straight whether we think it suits you."
};

const PUNKTER: { rubrik: Localized; text: Localized }[] = [
  {
    rubrik: { sv: "15–20 minuter", en: "15–20 minutes" },
    text: { sv: "Ett möte, inte en säljprocess.", en: "One meeting, not a sales process." }
  },
  {
    rubrik: { sv: "Live, inte bildspel", en: "Live, not slides" },
    text: { sv: "Vi kör agenten mot riktiga exempel.", en: "We run the agent on real examples." }
  },
  {
    rubrik: { sv: "Inga förpliktelser", en: "No obligations" },
    text: { sv: "Passar det inte säger vi det.", en: "If it does not suit you, we say so." }
  }
];

/** Innehållet på /boka-demo. Klientkomponent av samma skäl som VartTeam. */
export function BokaDemoInnehall() {
  const { text } = useLocale();
  return (
    <>
      <SidRubrik rubrik={text(RUBRIK)} ingress={text(INGRESS)} />

      <ul className="mt-10 grid gap-x-8 gap-y-4 sm:grid-cols-3">
        {PUNKTER.map((punkt) => (
          <li key={punkt.rubrik.sv} className="border-t border-ink/15 pt-4">
            <h2 className="text-[1rem] font-semibold leading-snug">{text(punkt.rubrik)}</h2>
            <p className="mt-1.5 text-[0.9375rem] leading-[1.6] text-ink-muted">{text(punkt.text)}</p>
          </li>
        ))}
      </ul>

      <div className="mt-12">
        <BokaDemoFormular />
      </div>
    </>
  );
}
