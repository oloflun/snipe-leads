"use client";

import { NumberInput } from "@astryxdesign/core/NumberInput";
import { Text } from "@astryxdesign/core/Text";
import { Panelkort } from "@/components/crm/app/kit";
import { Utfallsrad, Vaxelrad, useIrisKonfig, useKortsparning } from "@/components/crm/app/installningar/iris/delar";
import { MotesSektion } from "@/components/crm/app/installningar/iris/MotesSektion";
import { TonSektion } from "@/components/crm/app/installningar/iris/TonSektion";
import type { Eskalering } from "@/lib/crm/iris/installningar";
import { useLocale } from "@/lib/i18n";

/**
 * Överlämningen (IN-101, IN-102): när Iris lämnar över till en människa i
 * stället för att hantera vidare själv. Fyra val som gäller direkt, och tröskeln
 * för osäker kvalificering när det valet är på. Sparas fältvis
 * (`PUT /leads/config {eskalering}`) och tas tillbaka om sparningen faller.
 * Facit för beteendet: components/leads/IrisEskalering.tsx.
 */
export function OverlamningSektion() {
  const { text } = useLocale();
  const { konfig, spara, skriv } = useIrisKonfig();
  const r = konfig.eskalering;
  const { sparar, utfall, kor } = useKortsparning();
  const andra = (andring: Partial<Eskalering>) => void kor(() => spara({ eskalering: andring }, { eskalering: { ...r, ...andring } }));

  return (
    <div className="flex flex-col gap-4 pt-2">
      <Panelkort id="iris-overlamning" titel={text({ sv: "När Iris lämnar över till dig", en: "When Iris hands over to you" })}>
        <div className="flex flex-col gap-3">
          <Text type="supporting" color="secondary">
            {text({
              sv: "Iris hanterar körningarna och svaren själv, utom i de lägen som är på här. Vad som händer då står vid varje val.",
              en: "Iris handles the runs and the replies itself, except in the situations switched on here. What happens then is described with each choice."
            })}
          </Text>
          <div className="grid grid-cols-1 gap-x-10 lg:grid-cols-2">
            <div className="flex flex-col">
            <Vaxelrad
              etikett={text({ sv: "Osäker kvalificering", en: "Uncertain qualification" })}
              beskrivning={text({
                sv: "Ett bolag vars träffsäkerhet ligger under tröskeln får inget utkast och blir inget lead.",
                en: "A company whose confidence is below the threshold gets no draft and does not become a lead."
              })}
              varde={r.osaker_kvalificering}
              onByt={(osaker_kvalificering) => andra({ osaker_kvalificering })}
              upptagen={sparar}
              skriv={skriv}
            />
            {r.osaker_kvalificering ? (
              <div className="pb-3">
                <NumberInput
                  label={text({ sv: "Träffsäkerhetströskel", en: "Confidence threshold" })}
                  description={text({ sv: "0 till 100. Sparas när du lämnar fältet.", en: "0 to 100. Saved when you leave the field." })}
                  value={r.kvalificeringstroskel}
                  onChange={(v) => v !== r.kvalificeringstroskel && andra({ kvalificeringstroskel: v })}
                  min={0}
                  max={100}
                  step={5}
                  isIntegerOnly
                  hasNumberSteppers={false}
                  units={text({ sv: "procent", en: "percent" })}
                  width={300}
                  isDisabled={!skriv.far || sparar}
                  disabledMessage={skriv.skal ?? undefined}
                />
              </div>
            ) : null}
            </div>
            <div className="flex flex-col">
            <Vaxelrad
              etikett={text({ sv: "Pris och budget", en: "Price and budget" })}
              beskrivning={text({
                sv: "Frågar någon om pris skriver Iris ett utkast, och du får ett mejl för att läsa det noga. Vill de förhandla skriver Iris inget, oavsett valet.",
                en: "When someone asks about price, Iris writes a draft and you get an email to read it carefully. If they want to negotiate, Iris writes nothing, whatever the choice."
              })}
              varde={r.prisfragor}
              onByt={(prisfragor) => andra({ prisfragor })}
              upptagen={sparar}
              skriv={skriv}
            />
            <Vaxelrad
              etikett={text({ sv: "Negativt svar", en: "Negative reply" })}
              beskrivning={text({
                sv: "Du får ett mejl när ett bolag svarar avvisande. Uppföljningen mot bolaget stoppas oavsett valet.",
                en: "You get an email when a company replies negatively. The follow-up to the company stops whatever the choice."
              })}
              varde={r.negativt_svar}
              onByt={(negativt_svar) => andra({ negativt_svar })}
              upptagen={sparar}
              skriv={skriv}
            />
            <Vaxelrad
              etikett={text({ sv: "Avtal, juridik och personuppgifter", en: "Contracts, legal matters and personal data" })}
              beskrivning={text({
                sv: "Ett svar om avtal, juridik eller personuppgifter får inget utkast. Du får ett mejl och svaret väntar på dig.",
                en: "A reply about contracts, legal matters or personal data gets no draft. You get an email and the reply waits for you."
              })}
              varde={r.juridik}
              onByt={(juridik) => andra({ juridik })}
              upptagen={sparar}
              skriv={skriv}
            />
            </div>
          </div>
          <Utfallsrad utfall={utfall} />
        </div>
      </Panelkort>
      <TonSektion />
      <MotesSektion />
    </div>
  );
}
