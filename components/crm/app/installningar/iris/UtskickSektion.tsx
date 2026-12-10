"use client";

import { AtSign, Ban, CalendarClock, PenLine, Shapes } from "lucide-react";
import { Icon } from "@astryxdesign/core/Icon";
import { MetadataList, MetadataListItem } from "@astryxdesign/core/MetadataList";
import { Text } from "@astryxdesign/core/Text";
import { Krocklank, Panelkort, useSmal } from "@/components/crm/app/kit";
import { useBeredskap } from "@/components/crm/app/beredskap";
import { UPPLAGGSVALNAMN } from "@/components/crm/app/iris/StrukturVal";
import { useIrisKonfig } from "@/components/crm/app/installningar/iris/delar";
import { useLocale } from "@/lib/i18n";
import { useNarCrm } from "@/components/crm/app/Tillagg";

/**
 * Utskicken (IN-110, IN-144, LU-179): det som styr när och från vem mejlen går.
 * Signaturen skrivs sedan 2026-12-10 under Inställningar › Mejl › Signatur
 * (SignaturSektion.tsx), med text, bild och filer, per användare och för nya
 * utskick eller uppföljningar. Här står bara vägen dit: två formulär för samma
 * signatur hade skrivit över varandra. Avsändaren ställs in under
 * Inställningar › Mejl sedan P2 (planen 2026-12-04): här står det verkliga
 * läget ur beredskapen och vägen dit. Schemat har ingen ändpunkt för kunden
 * och visas som det är. Spärrlistan bor i Spärrar.
 */
export function UtskickSektion() {
  return (
    <div className="flex flex-col gap-4 pt-2">
      <SignaturLank />
      <AvsandareKort />
    </div>
  );
}

/** Vägen till signaturen, som bor under Inställningar › Mejl › Signatur. */
function SignaturLank() {
  const { text } = useLocale();
  const { bas } = useIrisKonfig();
  return (
    <Panelkort id="iris-signatur" titel={text({ sv: "Signatur", en: "Signature" })} hoger={<Icon icon={PenLine} size="sm" color="secondary" />}>
      <div className="flex flex-col items-start gap-2">
        <Text type="supporting" color="secondary">
          {text({
            sv: "Signaturen läggs under varje leadsmejl, efter texten och före den lagstadgade foten. Du skriver den under Inställningar, Mejl, Signatur: med bild, per användare och för nya utskick eller uppföljningar.",
            en: "The signature is added below every lead email, after the text and before the legal footer. You write it under Settings, Email, Signature: with an image, per user and for new outreach or follow-ups."
          })}
        </Text>
        <Krocklank etikett={text({ sv: "Öppna Signatur", en: "Open Signature" })} href={`${bas}/installningar/mejl/signatur`} />
      </div>
    </Panelkort>
  );
}

/** Avsändaren, schemat, strukturen och spärrarna (IN-144): det som styr utskicken men inte ställs in här. */
function AvsandareKort() {
  const { text } = useLocale();
  const { konfig, bas } = useIrisKonfig();
  const harCrm = useNarCrm();
  const smal = useSmal();
  const ikon = (i: typeof AtSign) => <Icon icon={i} size="sm" color="inherit" />;
  const etikett = { position: smal ? ("top" as const) : ("start" as const), width: 160 };
  // Det verkliga läget, samma krav som Kom igång och Godkänn läser (lib/crm/beredskap.ts): valet,
  // avsändaren och vart svaren går. Går beredskapen inte att läsa står bara vägen till sidan.
  const { beredskap } = useBeredskap();
  const kravet = (nyckel: string) => beredskap?.krav.find((k) => k.nyckel === nyckel);
  const mejlval = kravet("mejlval");
  const avsandare = kravet("avsandare");
  const svarsvag = kravet("svarsvag");
  const valt = mejlval?.uppfyllt === true;
  return (
    <Panelkort id="iris-avsandare" titel={text({ sv: "Avsändare, schema och spärrar", en: "Sender, schedule and blocks" })}>
      <MetadataList label={etikett}>
        <MetadataListItem label={text({ sv: "Avsändare", en: "Sender" })} icon={ikon(AtSign)}>
          <span className="flex flex-col items-start gap-1" data-mejl="avsandarlage">
            <span>
              {mejlval && !valt
                ? text(mejlval.lage)
                : avsandare
                  ? text(avsandare.lage)
                  : text({ sv: "Avsändaren och svaren ställs in under Inställningar, Mejl.", en: "The sender and replies are set under Settings, Email." })}
            </span>
            {valt && svarsvag ? <span>{text(svarsvag.lage)}</span> : null}
            <Krocklank etikett={text({ sv: "Öppna Mejl", en: "Open Email" })} href={`${bas}/installningar/mejl#mejl-satt`} />
          </span>
        </MetadataListItem>
        <MetadataListItem label={text({ sv: "Schema", en: "Schedule" })} icon={ikon(CalendarClock)}>
          {text({
            sv: "Autopiloten startar en körning varje vardag från 06:00, utom helgdagar. Schemat är fast.",
            en: "The autopilot starts a run every weekday from 06:00, except public holidays. The schedule is fixed."
          })}
        </MetadataListItem>
        <MetadataListItem label={text({ sv: "Upplägg i automatiska körningar", en: "Format in automatic runs" })} icon={ikon(Shapes)}>
          {text(UPPLAGGSVALNAMN[konfig.automation.struktur === "a" || konfig.automation.struktur === "b" ? konfig.automation.struktur : "produkt"])}
        </MetadataListItem>
        <MetadataListItem label={text({ sv: "Spärrlistan", en: "The block list" })} icon={ikon(Ban)}>
          <span className="flex flex-col items-start gap-1">
            <span>{text({ sv: "Spärrade adresser, domäner och nummer får inga mejl, i något utskick.", en: "Blocked addresses, domains and numbers get no emails, in any sending." })}</span>
            {/* Spärrar ligger under Data och kräver tillägget Snajp CRM: utan det leder länken bara till sidan om tillägget. */}
            {harCrm ? <Krocklank etikett={text({ sv: "Öppna Spärrar", en: "Open Blocks" })} href={`${bas}/sparrar`} /> : null}
          </span>
        </MetadataListItem>
      </MetadataList>
    </Panelkort>
  );
}
