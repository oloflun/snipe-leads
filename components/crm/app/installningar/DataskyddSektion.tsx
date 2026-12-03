"use client";

import { FileText, Mail } from "lucide-react";
import { Button } from "@astryxdesign/core/Button";
import { Icon } from "@astryxdesign/core/Icon";
import { Panelkort } from "@/components/crm/app/kit";
import { Sektion } from "@/components/crm/app/installningar/Installningsskal";
import { KONTAKT_MEJL, mejlaOss } from "@/components/marketing/copy";
import { useLocale } from "@/lib/i18n";

/**
 * Dataskydd (steg 5.5, IN-143): vägen för en begäran om en persons uppgifter. Det
 * finns ingen kundyta och ingen ändpunkt för det i dag: Snajp handlägger begäran
 * med `scripts/gdpr_radera.py` (sök, utdrag, radering, begränsning). Inget skrivs
 * här, och ingen knapp lovar något appen inte gör.
 *
 * Varje mening ska gå att belägga i `scripts/gdpr_radera.py` eller
 * `app/integritetspolicy/IntegritetspolicySida.tsx` (granskningen av steg 5.5).
 * Därför ingen fullständig lista över vad som står kvar (skriptet har MANUELLT,
 * NAMNS_MANUELLT, KOPIOR_SOM_INTE_NAS och fritexten, som avgörs per begäran), bara
 * exempel och en hänvisning till integritetspolicyn. Bokföringsunderlaget är
 * kundens (BFL), så en begäran om det går till kunden. Webbplatsbedömningen nämns
 * inte (hemlig, CLAUDE.md).
 */
export function DataskyddSektion() {
  const { text } = useLocale();
  const stycke = "max-w-[62ch] text-[0.875rem] leading-relaxed text-ink2";

  return (
    <Sektion>
      <div className="grid grid-cols-1 gap-4 pt-2 lg:grid-cols-2">
        <Panelkort
          titel={text({ sv: "En begäran om en person", en: "A request about a person" })}
          fot={text({ sv: `Eller skriv till ${KONTAKT_MEJL}.`, en: `Or write to ${KONTAKT_MEJL}.` })}
        >
          <div className="flex flex-col gap-4">
            <p className={stycke}>
              {text({
                sv: "Ber någon er om ett registerutdrag, en radering eller att behandlingen begränsas, skicka begäran vidare till oss med personens e-postadress. En begäran om rättelse tas emot på samma väg.",
                en: "If someone asks you for a copy of their data, an erasure or a restriction of processing, forward the request to us with the person's email address. A request for correction is received the same way."
              })}
            </p>
            <p className={stycke}>
              {text({
                sv: "Vi söker efter adressen i våra system och svarar inom en månad. Svaret säger vad som hittats, rättats eller raderats.",
                en: "We search our systems for the address and reply within one month. The reply says what was found, corrected or erased."
              })}
            </p>
            <p className={stycke}>
              {text({
                sv: "En begränsning betyder att uppgifterna ligger kvar, men så länge den gäller går inga utskick till adressen, och mejl från adressen läggs i Att hantera utan att supportagenten skriver ett utkast.",
                en: "A restriction means the data stays, but while it applies no outreach goes to the address, and email from the address is placed in To handle without the support agent writing a draft."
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

        <Panelkort titel={text({ sv: "Det som inte raderas", en: "What is not erased" })}>
          <div className="flex flex-col gap-4">
            <p className={stycke}>{text({ sv: "En del står kvar efter en radering, till exempel:", en: "Some things remain after an erasure, for example:" })}</p>
            <ul className="flex list-disc flex-col gap-2 pl-5 text-[0.875rem] leading-relaxed text-ink2 marker:text-ink-muted">
              <li>
                {text({
                  sv: "Spärrlistan, så att adressen inte kontaktas igen.",
                  en: "The block list, so that the address is not contacted again."
                })}
              </li>
              <li>
                {text({
                  sv: "Uppgifter som lagen kräver ska sparas, som kvitton i ert bokföringsunderlag. Underlaget är ert, så en begäran om det går till er.",
                  en: "Data that the law requires to be kept, such as receipts in your accounting records. The records are yours, so a request about them goes to you."
                })}
              </li>
            </ul>
            <p className={stycke}>
              {text({
                sv: "När ni använder Snajp för kundtjänst eller utskick är Snajp personuppgiftsbiträde åt er. Resten står i integritetspolicyn.",
                en: "When you use Snajp for customer service or outreach, Snajp is your data processor. The rest is set out in the privacy policy."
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
