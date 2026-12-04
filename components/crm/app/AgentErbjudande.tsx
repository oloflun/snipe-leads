"use client";

import { ArrowRight, Check, Headset } from "lucide-react";
import { Button } from "@astryxdesign/core/Button";
import { Card } from "@astryxdesign/core/Card";
import { Icon } from "@astryxdesign/core/Icon";
import { Objektikon, OBJEKT } from "@/components/crm/app/kit";
import { Sida } from "@/components/crm/app/Sida";
import { APPENS_BAS, adress } from "@/lib/crm/adress";
import type { Saljbar } from "@/lib/crm/erbjudande";
import { DEMO_BAS } from "@/lib/crm/forhandsvisning";
import { sektionsvag } from "@/lib/crm/installningar";
import { useLocale, type Localized } from "@/lib/i18n";
import { PAKET } from "@/lib/pricing";

/**
 * Agentens erbjudande: vyn bakom den låsta menyposten för en agent arbetsytan inte har
 * (lib/crm/erbjudande.ts). Står på agentens rotadress (`/dashboard/leads`, `/dashboard/support`),
 * och servergrindarna (app/(app)/dashboard/leads|support/layout.tsx) visar den i stället för varje
 * vy under den, så att ingen vy och inget anrop för produkten når kunden.
 *
 * Dagens AgentLast (components/dashboard/AgentLast.tsx) är facit för innehållet och åtgärderna:
 * paketets namn, att agenten inte ingår ännu, vad den gör, paketets rader (lib/pricing.ts: PAKET),
 * att den läggs till på befintligt paket, och två vägar. Lägg till i ert paket leder till Plan och
 * fakturering (dagens /settings/billing), där paketet byts; ingen grind öppnas här. Prova i demon
 * först öppnar den publika demons del för agenten i en ny flik. Inget belopp: priset sätts per kund
 * (Antons beslut 2026-11-29). Formen är TillaggSaknas (Tillagg.tsx): `Sida` med ett kort.
 */
const AGENT: Record<Saljbar, { paketId: "leads" | "support"; vad: Localized }> = {
  leads: {
    paketId: "leads",
    vad: {
      sv: "Iris hittar rätt bolag för er, gör researchen och skriver första mejlet. Ni läser igenom och godkänner innan något går ut.",
      en: "Iris finds the right companies for you, does the research and writes the first email. You read it through and approve it before anything goes out."
    }
  },
  support: {
    paketId: "support",
    vad: {
      sv: "Supportagenten svarar era kunder ur er egen kunskapsbas, dygnet runt, och lämnar över till en människa när det behövs.",
      en: "The support agent answers your customers from your own knowledge base, around the clock, and hands over to a person when needed."
    }
  }
};

export function AgentErbjudande({ agent, bas = APPENS_BAS }: Readonly<{ agent: Saljbar; bas?: string }>) {
  const { text } = useLocale();
  const a = AGENT[agent];
  const paket = PAKET.find((p) => p.id === a.paketId);
  if (!paket) return null;
  const ikon = agent === "leads" ? OBJEKT.leads.ikon : Headset;
  const ton = agent === "leads" ? "ockra" : "mossa";

  return (
    <Sida rubrik={paket.namn} utfyllnad="sida">
      <div className="pt-4">
        <Card padding={8} className="crm-kort">
          <section aria-labelledby="crm-erbjudande-rubrik" className="flex max-w-[40rem] flex-col gap-4">
            <div className="flex items-center gap-3">
              <Objektikon ikon={ikon} ton={ton} storlek={32} />
              <h2 id="crm-erbjudande-rubrik" className="font-sans text-[1.0625rem] font-semibold tracking-normal text-ink">
                {text({ sv: "Ingår inte i ert paket ännu.", en: "Not included in your plan yet." })}
              </h2>
            </div>
            <p className="max-w-[62ch] text-[0.9375rem] leading-relaxed text-ink2">{text(a.vad)}</p>
            <ul className="flex flex-col" aria-label={text({ sv: `Det här ingår i ${paket.namn}`, en: `What ${paket.namn} includes` })}>
              {paket.ingar.map((rad) => (
                <li key={rad.sv} className="flex items-center gap-3 border-t border-ink/[0.08] py-2.5 text-[0.9375rem] text-ink">
                  <span className="text-moss" aria-hidden>
                    <Icon icon={Check} size="sm" color="inherit" />
                  </span>
                  {text(rad)}
                </li>
              ))}
            </ul>
            <p className="text-[0.875rem] leading-relaxed text-ink-muted">
              {text({
                sv: "Läggs till på ert befintliga paket. Bytet gäller direkt, och er gratisperiod påverkas inte.",
                en: "Added to your current plan. The change applies right away and your free trial is not affected."
              })}
            </p>
            <div className="flex flex-wrap gap-2 pt-2">
              <Button
                variant="primary"
                label={text({ sv: "Lägg till i ert paket", en: "Add to your plan" })}
                endContent={<Icon icon={ArrowRight} size="sm" />}
                href={sektionsvag(bas, "plan")}
              />
              <Button
                variant="secondary"
                label={text({ sv: "Prova i demon först", en: "Try the demo first" })}
                href={adress(DEMO_BAS, agent)}
                target="_blank"
                rel="noopener"
              />
            </div>
          </section>
        </Card>
      </div>
    </Sida>
  );
}
