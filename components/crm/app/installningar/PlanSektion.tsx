"use client";

import { Mail } from "lucide-react";
import { Button } from "@astryxdesign/core/Button";
import { Icon } from "@astryxdesign/core/Icon";
import { Panelkort } from "@/components/crm/app/kit";
import { Sektion } from "@/components/crm/app/installningar/Installningsskal";
import { KONTAKT_MEJL, mejlaOss } from "@/components/marketing/copy";
import { useDashboard } from "@/components/dashboard/DashboardContext";
import { useTestlage } from "@/components/crm/app/testlage/kalla";
import { addonCatalog } from "@/lib/addons";
import { planlage, produktnamn, type Text } from "@/lib/crm/konto";
import { useLocale } from "@/lib/i18n";
import { KVITTO_TILLAGG, PAKET } from "@/lib/pricing";

/**
 * Produkternas namn för en manuellt satt plan (IN-091): paketens namn för Leads och
 * Support, och tilläggets namn för Kvittohanteraren (lib/pricing.ts), aldrig nycklarna.
 */
const PRODUKTNAMN: Record<string, Text> = Object.fromEntries([
  ...PAKET.filter((p) => p.id === "leads" || p.id === "support").map((p) => [p.id, { sv: p.namn, en: p.namn }] as const),
  [KVITTO_TILLAGG.produkt, KVITTO_TILLAGG.namn] as const
]);

/**
 * Plan och fakturering (steg 5.5, IN-090 till IN-092): paketet arbetsytan har,
 * vad som ingår, och vägen till ett byte eller ändrade fakturauppgifter. Facit
 * för beteendet: components/settings/PlanSettings.tsx. Allt läses ur
 * `useDashboard()` (produkterna och tilläggen, som servern redan läst) och
 * lib/pricing.ts; inget skrivs.
 *
 * Fakturering är manuell hos Snajp (beslutet 2026-09-21): inga belopp (Antons
 * beslut 2026-11-29), ingen kortbetalning, inget planbyte i appen. Byt paket och
 * Fakturering öppnar e-postprogrammet mot Snajp, som dagens sida.
 *
 * En avvikelse från facit: aktiva tillägg och produkterna i en manuellt satt plan
 * står med sina namn (lib/addons.ts, lib/pricing.ts), inte med nycklarna (`inbox,
 * vision`, `leads, bookkeeping`) som dagens sida visar (app-08, Oklarhet 6).
 * IN-094 och IN-095 (plattformsadmin slår på tillägg och byter paket per kund)
 * hör till adminytan och byggs inte här.
 */
export function PlanSektion() {
  const { text } = useLocale();
  const { products, addons, workspaceName } = useDashboard();
  // En testkund har varken avtal eller faktura än (genomgången 2026-12-03): rutan säger det i stället.
  const { last: testlaget } = useTestlage();
  const plan = planlage(products);
  const paket = plan.slag === "paket" ? PAKET.find((p) => p.id === plan.id) : undefined;
  const tillagg = addonCatalog.filter((a) => addons.includes(a.key)).map((a) => text(a.name));

  return (
    <Sektion>
      <div className="grid grid-cols-1 gap-4 pt-2 lg:grid-cols-2">
        <Panelkort titel={text({ sv: "Ert paket", en: "Your plan" })}>
          <div className="flex flex-col gap-4">
            {paket ? (
              <div className="flex flex-col gap-1">
                <p className="text-[1rem] font-semibold text-ink">{paket.namn}</p>
                <p className="max-w-[58ch] text-[0.875rem] leading-relaxed text-ink2">{text(paket.beskrivning)}</p>
              </div>
            ) : (
              <p className="max-w-[58ch] text-[0.875rem] leading-relaxed text-ink2">
                {plan.slag === "ingen"
                  ? text({ sv: "Ingen aktiv produkt.", en: "No active product." })
                  : text({ sv: "Manuellt satt plan. Kontakta oss om ni vill byta.", en: "Plan set manually. Contact us if you want to change it." })}
              </p>
            )}
            {plan.slag === "manuell" ? (
              <p className="text-[0.875rem] leading-relaxed text-ink2">
                <span className="font-semibold text-ink">{text({ sv: "Produkter: ", en: "Products: " })}</span>
                {produktnamn(products, PRODUKTNAMN)
                  .map((n) => text(n))
                  .join(", ")}
              </p>
            ) : null}
            {paket ? (
              <div className="flex flex-col gap-2">
                <p className="text-[0.8125rem] font-semibold text-ink">{text({ sv: "Det här ingår", en: "What is included" })}</p>
                <ul className="flex list-disc flex-col gap-1.5 pl-5 text-[0.875rem] leading-relaxed text-ink2 marker:text-ink-muted">
                  {paket.ingar.map((rad) => (
                    <li key={rad.sv}>{text(rad)}</li>
                  ))}
                </ul>
              </div>
            ) : null}
            <p className="text-[0.875rem] leading-relaxed text-ink2">
              <span className="font-semibold text-ink">{text({ sv: "Tillägg: ", en: "Add-ons: " })}</span>
              {tillagg.length > 0 ? tillagg.join(", ") : text({ sv: "inga", en: "none" })}
            </p>
          </div>
        </Panelkort>

        <Panelkort
          titel={text({ sv: "Fakturering", en: "Billing" })}
          fot={text({ sv: `Eller skriv till ${KONTAKT_MEJL}.`, en: `Or write to ${KONTAKT_MEJL}.` })}
        >
          <div className="flex flex-col gap-4">
            {testlaget ? (
              <p className="max-w-[62ch] text-[0.875rem] leading-relaxed text-ink2">
                {text({
                  sv: "I testläget faktureras ingenting. Provperioden startar ni under Starta provperioden: två månader utan kostnad, och priset avtalar vi med er innan perioden tar slut.",
                  en: "Nothing is invoiced in test mode. You start the trial under Start the trial: two months at no cost, and we agree the price with you before the period ends."
                })}
              </p>
            ) : (
              <p className="max-w-[62ch] text-[0.875rem] leading-relaxed text-ink2">
                {text({ sv: "Vi skickar e-faktura till ", en: "We send an e-invoice to " })}
                {workspaceName ? <strong className="font-semibold text-ink">{workspaceName}</strong> : text({ sv: "er arbetsyta", en: "your workspace" })}
                {text({
                  sv: ". Priset står i ert avtal, och ingen kortbetalning görs här i appen.",
                  en: ". The price is set out in your agreement, and no card payment is made here in the app."
                })}
              </p>
            )}
            <p className="max-w-[62ch] text-[0.875rem] leading-relaxed text-ink2">
              {text({
                sv: "Vill ni byta paket, ändra fakturauppgifter eller säga upp, hör av er så ordnar vi det.",
                en: "To change plan, change billing details or cancel, get in touch and we will sort it out."
              })}
            </p>
            <div className="flex flex-wrap gap-2">
              <Button
                variant="secondary"
                size="sm"
                label={text({ sv: "Byt paket", en: "Change plan" })}
                icon={<Icon icon={Mail} size="sm" />}
                href={mejlaOss(`${text({ sv: "Byte av paket", en: "Plan change" })}${workspaceName ? `: ${workspaceName}` : ""}`)}
              />
              <Button
                variant="secondary"
                size="sm"
                label={text({ sv: "Fakturauppgifter", en: "Billing details" })}
                icon={<Icon icon={Mail} size="sm" />}
                href={mejlaOss(text({ sv: "Fakturering", en: "Billing" }))}
              />
            </div>
          </div>
        </Panelkort>
      </div>
    </Sektion>
  );
}
