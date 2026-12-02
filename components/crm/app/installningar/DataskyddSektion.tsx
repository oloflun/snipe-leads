"use client";

import { FileText, Mail } from "lucide-react";
import { Button } from "@astryxdesign/core/Button";
import { Icon } from "@astryxdesign/core/Icon";
import { Panelkort } from "@/components/crm/app/kit";
import { Sektion } from "@/components/crm/app/installningar/Installningsskal";
import { KONTAKT_MEJL, mejlaOss } from "@/components/marketing/copy";
import { useLocale } from "@/lib/i18n";

/**
 * Dataskydd (steg 5.5, IN-143): hur en begäran om registerutdrag, rättelse,
 * radering eller begränsning för en person går till. Det finns ingen kundyta och
 * ingen ändpunkt för det i dag: Snajp kör `scripts/gdpr_radera.py` (sök, export,
 * radering, begränsning) på kundens begäran. Sektionen säger därför vad som görs
 * och vad som står kvar, och vägen dit är ett mejl till Snajp. Inget skrivs här,
 * och ingen knapp lovar en radering som appen inte gör.
 *
 * Det som står kvar efter en radering är skriptets egna undantag: spärrlistan
 * (adressen finns där för att den aldrig ska kontaktas igen) och
 * bokföringsunderlag. Webbplatsbedömningen nämns inte (hemlig, CLAUDE.md).
 */
export function DataskyddSektion() {
  const { text } = useLocale();

  return (
    <Sektion>
      <div className="grid grid-cols-1 gap-4 pt-2 lg:grid-cols-2">
        <Panelkort
          titel={text({ sv: "En begäran om en person", en: "A request about a person" })}
          fot={text({ sv: `Eller skriv till ${KONTAKT_MEJL}.`, en: `Or write to ${KONTAKT_MEJL}.` })}
        >
          <div className="flex flex-col gap-4">
            <p className="max-w-[62ch] text-[0.875rem] leading-relaxed text-ink2">
              {text({
                sv: "Ber någon er om ett registerutdrag, en rättelse, en radering eller att behandlingen begränsas, skicka begäran vidare till oss med personens e-postadress. Vi söker igenom allt som finns om adressen och lämnar ett utdrag, raderar eller begränsar, inom den månad lagen ger.",
                en: "If someone asks you for a copy of their data, a correction, an erasure or a restriction of processing, forward the request to us with the person's email address. We search everything held about the address and provide a copy, erase or restrict, within the month the law allows."
              })}
            </p>
            <p className="max-w-[62ch] text-[0.875rem] leading-relaxed text-ink2">
              {text({
                sv: "En begränsning betyder att uppgifterna ligger kvar men att inget mejl går till adressen hos någon kund så länge den gäller.",
                en: "A restriction means the data stays but no email goes to the address at any customer while it applies."
              })}
            </p>
            <div className="flex flex-wrap gap-2">
              <Button
                variant="secondary"
                size="sm"
                label={text({ sv: "Mejla en begäran", en: "Email a request" })}
                icon={<Icon icon={Mail} size="sm" />}
                href={mejlaOss(text({ sv: "Dataskydd: begäran om en person", en: "Data protection: request about a person" }))}
              />
            </div>
          </div>
        </Panelkort>

        <Panelkort titel={text({ sv: "Det som står kvar efter en radering", en: "What remains after an erasure" })}>
          <div className="flex flex-col gap-4">
            <ul className="flex list-disc flex-col gap-2 pl-5 text-[0.875rem] leading-relaxed text-ink2 marker:text-ink-muted">
              <li>
                {text({
                  sv: "Spärrlistan. En adress som bett att inte kontaktas står kvar där, annars kunde nästa körning mejla samma person igen.",
                  en: "The block list. An address that asked not to be contacted stays there, otherwise the next run could email the same person again."
                })}
              </li>
              <li>
                {text({
                  sv: "Bokföringsunderlag, som lagen kräver att vi sparar.",
                  en: "Accounting records, which the law requires us to keep."
                })}
              </li>
            </ul>
            <p className="max-w-[62ch] text-[0.875rem] leading-relaxed text-ink2">
              {text({
                sv: "Snajp är personuppgiftsbiträde åt er. Hur vi behandlar uppgifter står i integritetspolicyn.",
                en: "Snajp is your data processor. How we process data is set out in the privacy policy."
              })}
            </p>
            <div className="flex flex-wrap gap-2">
              <Button
                variant="secondary"
                size="sm"
                label={text({ sv: "Integritetspolicyn", en: "Privacy policy" })}
                icon={<Icon icon={FileText} size="sm" />}
                href="/integritetspolicy"
              />
            </div>
          </div>
        </Panelkort>
      </div>
    </Sektion>
  );
}
