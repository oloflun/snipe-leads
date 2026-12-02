"use client";

import { useMemo } from "react";
import { Badge } from "@astryxdesign/core/Badge";
import { Link } from "@astryxdesign/core/Link";
import { List, ListItem } from "@astryxdesign/core/List";
import { Objektikon } from "@/components/crm/app/kit";
import { useTillgang } from "@/components/crm/app/Tillagg";
import { Sektion } from "@/components/crm/app/installningar/Installningsskal";
import { mejlaOss } from "@/components/marketing/copy";
import { useDashboard } from "@/components/dashboard/DashboardContext";
import { addonCatalog } from "@/lib/addons";
import { crmbesked, tillaggsrader, type Tillaggslage } from "@/lib/crm/konto";
import { useLocale, type Localized } from "@/lib/i18n";
import { Puzzle } from "lucide-react";
// .crm-tabellram, också när sidan öppnas direkt.
import "@/components/crm/app/crm-vyer.css";

const LAGE: Record<Tillaggslage, { etikett: Localized; badge: "yellow" | "neutral" | "blue" }> = {
  ingar: { etikett: { sv: "Ingår", en: "Included" }, badge: "yellow" },
  provperiod: { etikett: { sv: "Provperiod", en: "Trial" }, badge: "blue" },
  tillval: { etikett: { sv: "Tillval", en: "Optional" }, badge: "neutral" },
  kontrolleras: { etikett: { sv: "Kontrolleras", en: "Checking" }, badge: "neutral" },
  aktiveras: { etikett: { sv: "Aktiveras", en: "Being activated" }, badge: "neutral" }
};

/**
 * Tillägg (steg 5.5, IN-093): alla tilläggstjänster i EN lista, med vilka som
 * ingår och vilka som är tillval. Facit för beteendet:
 * components/settings/AddonSettings.tsx (katalogen i lib/addons.ts, i fast
 * ordning, ett dolt tillägg bara när det gäller arbetsytan, "Hör av er" som
 * mejl). Snajp CRM står på samma lista som de andra, med skalets besked om
 * tillgången (Tillagg.tsx: `useTillgang`), eftersom provperioden bara räknas i
 * backenden. Bara backendens ja blir Provperiod: kom inget besked (5xx, nätfel)
 * står Kontrolleras, och en arbetsyta som inte är kopplad till agenterna än står
 * som Aktiveras (lib/crm/konto.ts: `crmbesked`). Kunden slår inte på något själv:
 * inget skrivs här.
 *
 * IN-094 (plattformsadmin slår på och av tillägg per kund) är adminytans och
 * byggs inte här; plattformsadmin får en rad om var det görs.
 */
export function TillaggSektion() {
  const { text, locale } = useLocale();
  const { addons, isPlatformAdmin } = useDashboard();
  const crm = crmbesked(useTillgang(), addons);
  const rader = useMemo(() => tillaggsrader(addonCatalog, addons, crm, isPlatformAdmin), [addons, crm, isPlatformAdmin]);
  const ingar = rader.filter((r) => r.lage === "ingar" || r.lage === "provperiod").length;
  const tillval = rader.filter((r) => r.lage === "tillval").length;
  const tal = (n: number) => n.toLocaleString(locale === "sv" ? "sv-SE" : "en-GB");

  return (
    <Sektion>
      <div className="crm-tabellram mt-2">
        <List hasDividers density="balanced" edge="padded" aria-label={text({ sv: "Tilläggstjänster", en: "Add-on services" })}>
          {rader.map(({ spec, lage }) => {
            const l = LAGE[lage];
            return (
              <ListItem
                key={spec.key}
                startContent={<Objektikon ikon={Puzzle} ton={lage === "ingar" || lage === "provperiod" ? "ockra" : "mineral"} storlek={28} />}
                label={<span className="font-semibold text-ink">{text(spec.name)}</span>}
                description={
                  <span className="flex flex-col gap-1.5 pt-0.5">
                    <span className="max-w-[72ch] text-[0.8125rem] leading-5 text-ink2">{text(spec.what)}</span>
                    {lage === "provperiod" ? (
                      <span className="text-[0.8125rem] leading-5 text-ink-muted">
                        {text({ sv: "Ingår fritt under provperioden.", en: "Included free during the trial." })}
                      </span>
                    ) : null}
                    {lage === "aktiveras" ? (
                      <span className="text-[0.8125rem] leading-5 text-ink-muted">
                        {text({ sv: "Snajp CRM är redo när arbetsytan kopplats till agenterna.", en: "Snajp CRM is ready once the workspace has been connected to the agents." })}
                      </span>
                    ) : null}
                    {lage === "tillval" ? (
                      <span className="text-[0.8125rem] leading-5">
                        <Link href={mejlaOss(text({ sv: `Tillägg: ${spec.name.sv}`, en: `Add-on: ${spec.name.en}` }))}>
                          {text({ sv: `Hör av er om ${spec.name.sv.toLowerCase()}`, en: `Get in touch about ${spec.name.en.toLowerCase()}` })}
                        </Link>
                      </span>
                    ) : null}
                  </span>
                }
                endContent={<Badge variant={l.badge} label={text(l.etikett)} />}
              />
            );
          })}
        </List>
        <div className="crm-raknefot">
          <span>
            <span className="crm-raknefot-tal">{tal(ingar)}</span>
            <span className="crm-raknefot-etikett">{text({ sv: " ingår", en: " included" })}</span>
            <span className="crm-raknefot-etikett">{text({ sv: ", ", en: ", " })}</span>
            <span className="crm-raknefot-tal">{tal(tillval)}</span>
            <span className="crm-raknefot-etikett">{text({ sv: " tillval", en: " optional" })}</span>
          </span>
          <span className="crm-raknefot-etikett">
            {isPlatformAdmin
              ? text({
                  sv: "Tilläggen slås på och av per kund under Admin, kunden, Tillägg. Kunden kan inte slå på något själv.",
                  en: "Add-ons are turned on and off per customer under Admin, the customer, Add-ons. The customer cannot turn anything on."
                })
              : text({
                  sv: "Ett tillägg sätts upp av oss. Hör av er, så berättar vi vad det innebär för er.",
                  en: "An add-on is set up by us. Get in touch and we will tell you what it means for you."
                })}
          </span>
        </div>
      </div>
    </Sektion>
  );
}
