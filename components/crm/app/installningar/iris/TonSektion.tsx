"use client";

import { Selector } from "@astryxdesign/core/Selector";
import { Text } from "@astryxdesign/core/Text";
import { Panelkort } from "@/components/crm/app/kit";
import { Utfallsrad, useIrisKonfig, useKortsparning } from "@/components/crm/app/installningar/iris/delar";
import { AVSLUTNINGAR, SVARSTON_STANDARD, TILLTAL, TONER, type Svarston } from "@/lib/crm/iris/installningar";
import { useLocale } from "@/lib/i18n";

/**
 * Tonen i Iris svar och uppföljningar (2026-12-13, backenden leads/svarston.py):
 * hur vardagligt Iris skriver, om hon säger du eller ni, och hälsningen före
 * signaturen. Det första mejlet påverkas inte. Exemplet under tonvalet visar
 * samma svar i den valda tonen, så att valet inte är en gissning.
 */
export function TonSektion() {
  const { text } = useLocale();
  const { konfig, spara, skriv } = useIrisKonfig();
  const s = konfig.svarston ?? SVARSTON_STANDARD;
  const { sparar, utfall, kor } = useKortsparning();
  const andra = (andring: Partial<Svarston>) => void kor(() => spara({ svarston: andring }, { svarston: { ...s, ...andring } }));
  const lasta = !skriv.far || sparar;
  const skal = skriv.skal ?? undefined;
  const exempel = TONER.find((t) => t.v === s.ton)?.exempel;

  return (
    <Panelkort id="iris-ton" titel={text({ sv: "Så låter Iris i svar och uppföljningar", en: "How Iris sounds in replies and follow-ups" })}>
      <div className="flex flex-col gap-4">
        <Text type="supporting" color="secondary">
          {text({
            sv: "Gäller utkasten på inkomna svar och uppföljningarna, från nästa utkast. Det första mejlet påverkas inte.",
            en: "Applies to drafts on incoming replies and to follow-ups, from the next draft. The first email is not affected."
          })}
        </Text>
        <div className="grid grid-cols-1 gap-4 sm:grid-cols-3">
          <Selector
            label={text({ sv: "Ton", en: "Tone" })}
            value={s.ton}
            onChange={(v) => v && andra({ ton: v as Svarston["ton"] })}
            options={TONER.map((t) => ({ value: t.v, label: text(t.namn) }))}
            width="100%"
            isDisabled={lasta}
            disabledMessage={skal}
          />
          <Selector
            label={text({ sv: "Tilltal i svar", en: "Form of address in replies" })}
            value={s.tilltal}
            onChange={(v) => v && andra({ tilltal: v as Svarston["tilltal"] })}
            options={TILLTAL.map((t) => ({ value: t.v, label: text(t.namn) }))}
            width="100%"
            isDisabled={lasta}
            disabledMessage={skal}
          />
          <Selector
            label={text({ sv: "Hälsning före signaturen", en: "Sign-off before the signature" })}
            value={s.avslutning}
            onChange={(v) => v && andra({ avslutning: v as Svarston["avslutning"] })}
            options={AVSLUTNINGAR.map((t) => ({ value: t.v, label: text(t.namn) }))}
            width="100%"
            isDisabled={lasta}
            disabledMessage={skal}
          />
        </div>
        {exempel ? (
          <figure className="crm-kallkort flex flex-col gap-1.5 rounded-[16px] px-4 py-3.5">
            <figcaption className="text-[0.75rem] text-ink-muted">{text({ sv: "Ungefär så här, på ett svar om att det låter intressant", en: "Roughly like this, replying to someone who sounds interested" })}</figcaption>
            <blockquote className="text-[0.9375rem] leading-7 text-ink">{text(exempel)}</blockquote>
          </figure>
        ) : null}
        <Utfallsrad utfall={utfall} />
      </div>
    </Panelkort>
  );
}
