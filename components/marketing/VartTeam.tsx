"use client";

import { SidAvslut, SidRubrik } from "@/components/marketing/InnehallsSida";
import { KONTAKT_MEJL, shared, varforSnajp } from "@/components/marketing/copy";
import { TeamCitat } from "@/components/marketing/TeamCitat";
import { useLocale, type Localized } from "@/lib/i18n";
import { initialer, TEAM, teametArIfyllt } from "@/lib/team";

const COPY = {
  ingress: {
    sv: "Snajp byggs i Göteborg och Umeå av ett litet team. Vi säljer till svensk B2B, och vi använder produkten själva varje dag.",
    en: "Snajp is built in Gothenburg and Umeå by a small team. We sell to Swedish B2B companies, and we use the product ourselves every day."
  },
  utkast: {
    sv: "Utkast. Någon post saknar namn eller roll. Fyll i lib/team.ts innan sidan publiceras, så försvinner rutan automatiskt.",
    en: "Draft. An entry is missing a name or a role. Fill in lib/team.ts before the page is published and this box goes away."
  },
  varfor: { sv: "Varför Snajp finns", en: "Why Snajp exists" },
  vilka: { sv: "Vilka vi är", en: "Who we are" },
  arbetssatt: { sv: "Så arbetar vi", en: "How we work" },
  avslutRubrik: { sv: "Vill du veta mer om hur vi jobbar?", en: "Want to know more about how we work?" },
  avslutText: {
    sv: "Boka en demo på femton minuter. Vi visar plattformen live mot era egna ärenden och säger rakt ut om vi tror att den passar er.",
    en: "Book a fifteen-minute demo. We show the platform live on your own cases and tell you straight whether we think it suits you."
  }
} satisfies Record<string, Localized>;

const VARDERINGAR: { rubrik: Localized; text: Localized }[] = [
  {
    rubrik: { sv: "Vi bygger det vi själva använder", en: "We build what we use ourselves" },
    text: {
      sv: "Agenterna körs i vår egen verksamhet. Spärrarna sitter där de sitter för att vi själva stått med ett utkast som inte borde gå ut.",
      en: "The agents run in our own business. The safeguards sit where they do because we have had drafts in front of us that should not go out."
    }
  },
  {
    rubrik: {
      sv: "Hellre ett nej i tid än ett ja som inte håller",
      en: "Better an early no than a yes that does not hold"
    },
    text: {
      sv: "Agenten säger ifrån när den saknar underlag i stället för att gissa, och vi säljer hellre rätt paket än det dyraste.",
      en: "The agent speaks up when it lacks the information instead of guessing, and we would rather sell the right package than the most expensive one."
    }
  },
  {
    rubrik: {
      sv: "Det som inte går att kontrollera säger vi inte",
      en: "If it cannot be checked, we do not say it"
    },
    text: {
      sv: "Inga sifferpåståenden utan källa, inga kundlogotyper vi inte har tillstånd för, och underleverantörerna räknas upp med namn i stället för som ”betrodda partners”.",
      en: "No figures without a source, no customer logos we do not have permission to use, and our subcontractors are listed by name instead of as “trusted partners”."
    }
  }
];

/**
 * Innehållet på /vart-team. Klientkomponent för att språkvalet bor i
 * webbläsaren (lib/i18n.tsx); sidan själv behåller metadatan på servern.
 */
export function VartTeam() {
  const { text } = useLocale();
  const ifyllt = teametArIfyllt();

  return (
    <>
      <SidRubrik
        rubrik={text(shared.menyTeam)}
        ingress={text(COPY.ingress)}
      />

      {/* Notisen mäter NAMN och ROLL, inget annat — se teametArIfyllt.
          Foton och bios är valfria, och hade de räknats in vore notisen
          permanent: en varning ingen kan släcka är en varning ingen läser.
          Sedan namnen fylldes i 2026-08-25 renderas den inte, men den står
          kvar för nästa gång någon lägger till en tom post. */}
      {!ifyllt ? (
        <p className="mt-8 rounded-card border border-copper/30 bg-copper/10 px-5 py-4 text-[0.9375rem] leading-[1.6] text-ink">
          {text(COPY.utkast)}
        </p>
      ) : null}

      <section className="mt-16">
        <h2 className="font-display text-[1.75rem] font-semibold leading-snug tracking-[-0.025em]">
          {text(COPY.varfor)}
        </h2>
        {/* Samma stycken står på startsidan under "Byggt i Göteborg"; texten
            bor i copy.ts så att de två inte glider isär. */}
        <div className="mt-5 max-w-[62ch] space-y-5 text-[1.0625rem] leading-[1.7] text-ink-muted">
          {varforSnajp.map((stycke) => (
            <p key={stycke.sv.slice(0, 24)}>{text(stycke)}</p>
          ))}
        </div>
      </section>

      <section className="mt-20">
        <h2 className="font-display text-[1.75rem] font-semibold leading-snug tracking-[-0.025em]">
          {text(COPY.vilka)}
        </h2>
        {/* Två kolumner, inte tre. TEAM har två poster, och lg:grid-cols-3
            hade lämnat en tom tredjedel som läser som en person vi glömt.
            Rutnätet ska följa innehållet, inte tvärtom. */}
        <ul className="mt-8 grid max-w-[760px] gap-x-10 gap-y-12 sm:grid-cols-2">
          {TEAM.map((medlem) => (
            <li key={medlem.id}>
              {/* Bilden renderas bara när det FINNS en. En bildtagg mot en
                  saknad fil ger webbläsarens trasiga ikon, vilket är den
                  sämsta möjliga bilden på en sida om förtroende. */}
              {medlem.foto ? (
                // eslint-disable-next-line @next/next/no-img-element
                <img
                  src={medlem.foto}
                  alt={medlem.namn}
                  loading="lazy"
                  className="aspect-square w-full rounded-card bg-paper2 object-cover"
                />
              ) : (
                <div
                  className="flex aspect-square w-full items-center justify-center rounded-card bg-paper2"
                  aria-hidden
                >
                  <span className="font-display text-[2.5rem] font-semibold text-ink-subtle">
                    {initialer(medlem.namn)}
                  </span>
                </div>
              )}
              <h3 className="mt-5 font-display text-[1.25rem] font-semibold leading-snug tracking-[-0.015em]">
                {medlem.namn}
              </h3>
              {/* En rad sedan 2026-11-19: "Grundare" och befattningen (lib/team.ts). */}
              <p className="mt-1 text-[0.9375rem] font-medium text-mineral">{text(medlem.roll)}</p>
              {/* Tom bio UTELÄMNAS. Ett tomt <p> hade lämnat ett glapp under
                  rollen som ser ut som en text som inte laddat. */}
              {medlem.bio ? (
                <p className="mt-3 text-[0.9375rem] leading-[1.65] text-ink-muted">{medlem.bio}</p>
              ) : null}
              {medlem.citat ? <TeamCitat citat={medlem.citat} /> : null}
            </li>
          ))}
        </ul>
      </section>

      <section className="mt-20">
        <h2 className="font-display text-[1.75rem] font-semibold leading-snug tracking-[-0.025em]">
          {text(COPY.arbetssatt)}
        </h2>
        <ul className="mt-8 grid gap-x-10 gap-y-8 md:grid-cols-3">
          {VARDERINGAR.map((v) => (
            <li key={v.rubrik.sv} className="border-t border-ink/15 pt-5">
              <h3 className="text-[1.0625rem] font-semibold leading-snug">{text(v.rubrik)}</h3>
              <p className="mt-2 text-[0.9375rem] leading-[1.65] text-ink-muted">{text(v.text)}</p>
            </li>
          ))}
        </ul>
      </section>

      <SidAvslut
        rubrik={text(COPY.avslutRubrik)}
        text={text(COPY.avslutText)}
        primar={{ etikett: text(shared.menyBokaDemo), href: "/boka-demo" }}
        sekundar={{ etikett: text(shared.secondaryCta), href: `mailto:${KONTAKT_MEJL}` }}
      />
    </>
  );
}
