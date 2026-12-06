"use client";

import { useEffect, useMemo, useRef, useState } from "react";
import { AtSign, Ban, CalendarClock, Shapes } from "lucide-react";
import { Button } from "@astryxdesign/core/Button";
import { CheckboxInput } from "@astryxdesign/core/CheckboxInput";
import { Icon } from "@astryxdesign/core/Icon";
import { MetadataList, MetadataListItem } from "@astryxdesign/core/MetadataList";
import { Text } from "@astryxdesign/core/Text";
import { TextInput } from "@astryxdesign/core/TextInput";
import { Krocklank, Panelkort, useSmal } from "@/components/crm/app/kit";
import { useBeredskap } from "@/components/crm/app/beredskap";
import { Mejlsvans } from "@/components/crm/app/iris/Utkastredigerare";
import { UPPLAGGSVALNAMN } from "@/components/crm/app/iris/StrukturVal";
import { useOsparat } from "@/components/crm/app/installningar/Osparat";
import { Utfallsrad, useIrisKonfig, useKortsparning } from "@/components/crm/app/installningar/iris/delar";
import { CrmFel } from "@/lib/crm/api";
import { LOGOTYP_MAX, SIGNATURFALT_MAX, pydantiskText, type Signaturfalt } from "@/lib/crm/iris/installningar";
import type { Signatur } from "@/lib/crm/iris/utkast";
import { useLocale, type Localized } from "@/lib/i18n";
import { useNarCrm } from "@/components/crm/app/Tillagg";

/**
 * Utskicken (IN-110, IN-144, LU-179): mejlsignaturen som koden lägger under
 * varje leadsmejl, och det som styr när och från vem mejlen går. Signaturen
 * sparas med en knapp (`PUT /leads/config {signatur}`). Avsändaren ställs in
 * under Inställningar › Mejl sedan P2 (planen 2026-12-04): här står det
 * verkliga läget ur beredskapen och vägen dit. Schemat har ingen ändpunkt för
 * kunden och visas som det är. Spärrlistan bor i Spärrar.
 */

type Falt = keyof Signaturfalt;
type Varden = Record<Falt, string> & { aktiv: boolean };

const FALT: Falt[] = ["namn", "titel", "verksamhet", "telefon", "epost", "ort", "webb", "bolag", "logotyp_url"];

function fran(s: Signaturfalt | null): Varden {
  return { aktiv: s != null, ...(Object.fromEntries(FALT.map((k) => [k, s?.[k] ?? ""])) as Record<Falt, string>) };
}

/** Signaturens textblock som koden bygger det (app/leads/signatur.py: namn, titel, verksamhet, telefon, e-post). */
function somSignatur(v: Varden): Signatur | null {
  if (!v.aktiv || !v.namn.trim()) return null;
  const ren = Object.fromEntries(FALT.map((k) => [k, v[k].trim() || undefined])) as Signaturfalt;
  const text = (["namn", "titel", "verksamhet", "telefon", "epost"] as const)
    .map((k) => ren[k])
    .filter(Boolean)
    .join("\n");
  // Bara https bäddas in i mejlet: en annan adress tas bort av backenden.
  const logotyp_url = ren.logotyp_url?.startsWith("https://") ? ren.logotyp_url : undefined;
  return { ...ren, logotyp_url, namn: ren.namn ?? "", text };
}

export function UtskickSektion() {
  return (
    <div className="flex flex-col gap-4 pt-2">
      <SignaturKort />
      <AvsandareKort />
    </div>
  );
}

function SignaturKort() {
  const { text } = useLocale();
  const { konfig, spara, skriv } = useIrisKonfig();
  const start = useMemo(() => fran(konfig.signatur), [konfig.signatur]);
  const [v, setV] = useState<Varden>(start);
  const [falt, setFalt] = useState<Partial<Record<Falt, Localized>>>({});
  const { sparar, utfall, setUtfall, kor } = useKortsparning();
  // GET och PUT svarar `signatur: null` när den är avstängd, utan fälten. Formuläret tar därför bara in det
  // sparade när det faktiskt ändrats, och en avstängd signatur behåller fälten man skrivit (de skickades med
  // och ligger kvar i backenden), så att en påslagning inte sparar bara namnet.
  const sparatNu = useRef(JSON.stringify(start));
  const egenSparning = useRef(false);
  useEffect(() => {
    const nyckel = JSON.stringify(start);
    if (!egenSparning.current && nyckel === sparatNu.current) return;
    egenSparning.current = false;
    sparatNu.current = nyckel;
    setV((f) => (start.aktiv ? start : { ...f, aktiv: false }));
  }, [start]);
  // Avstängd mot avstängd är oförändrad: fälten går inte att ändra då, och backenden visar dem inte.
  const andrad = v.aktiv || start.aktiv ? JSON.stringify(v) !== JSON.stringify(start) : false;
  useOsparat("iris-signatur", { sv: "signaturen", en: "the signature" }, andrad);
  const las = !skriv.far;
  const forhand = somSignatur(v);

  const satt = (k: Falt, x: string) => {
    setV((f) => ({ ...f, [k]: x.slice(0, k === "logotyp_url" ? LOGOTYP_MAX : SIGNATURFALT_MAX) }));
    if (falt[k]) setFalt((f) => ({ ...f, [k]: undefined }));
  };
  const status = (k: Falt) => (falt[k] ? { type: "error" as const, message: text(falt[k]!) } : undefined);

  async function sparaSignatur(e: React.FormEvent) {
    e.preventDefault();
    if (sparar || !andrad) return;
    const lokala: Partial<Record<Falt, Localized>> = {};
    if (!v.namn.trim()) lokala.namn = { sv: "Signaturen behöver ett namn. Utan namn läggs ingen signatur på.", en: "The signature needs a name. Without a name no signature is added." };
    if (v.logotyp_url.trim() && !v.logotyp_url.trim().startsWith("https://")) {
      lokala.logotyp_url = { sv: "Adressen ska börja med https://, annars visas ingen logotyp i mejlet.", en: "The address must start with https://, otherwise no logo shows in the email." };
    }
    if (Object.keys(lokala).length) {
      setFalt(lokala);
      setUtfall({ text: { sv: "Ett fält behöver rättas innan signaturen kan sparas.", en: "A field needs fixing before the signature can be saved." }, fel: true });
      return;
    }
    setFalt({});
    const signatur = { aktiv: v.aktiv, ...(Object.fromEntries(FALT.map((k) => [k, v[k].trim() || undefined])) as Signaturfalt), namn: v.namn.trim() };
    await kor(
      async () => {
        egenSparning.current = true;
        try {
          await spara({ signatur });
        } catch (orsak) {
          egenSparning.current = false;
          if (orsak instanceof CrmFel && orsak.falt.length) {
            setFalt(Object.fromEntries(orsak.falt.map((f) => [f.field.replace(/^signatur\./, ""), pydantiskText(f.code)])));
          }
          throw orsak;
        }
      },
      v.aktiv
        ? { sv: "Signaturen är sparad. Den läggs under varje mejl som köas från och med nu.", en: "The signature is saved. It is added below every email queued from now on." }
        : { sv: "Signaturen är avstängd. Mejlen som köas från och med nu går utan den.", en: "The signature is turned off. Emails queued from now on go without it." }
    );
  }

  const textfalt = (k: Falt, etikett: Localized, mer?: Partial<React.ComponentProps<typeof TextInput>>, hel = false) => (
    <div className={hel ? "sm:col-span-2" : undefined} data-falt={k}>
      <TextInput
        label={text(etikett)}
        value={v[k]}
        onChange={(x) => satt(k, x)}
        width="100%"
        status={status(k)}
        isDisabled={las || !v.aktiv}
        disabledMessage={skriv.skal ?? (!v.aktiv ? text({ sv: "Signaturen är avstängd.", en: "The signature is turned off." }) : undefined)}
        isOptional={k !== "namn"}
        isRequired={k === "namn"}
        {...mer}
      />
    </div>
  );

  return (
    <div className="grid grid-cols-1 items-start gap-4 lg:grid-cols-2">
      <Panelkort id="iris-signatur" titel={text({ sv: "Signatur", en: "Signature" })}>
        <form onSubmit={sparaSignatur} noValidate className="flex flex-col gap-5">
          <Text type="supporting" color="secondary">
            {text({
              sv: "Koden lägger signaturen under varje leadsmejl, efter texten och före den lagstadgade foten. Iris skriver aldrig om den.",
              en: "The code adds the signature below every lead email, after the text and before the legal footer. Iris never rewrites it."
            })}
          </Text>
          <CheckboxInput
            label={text({ sv: "Lägg signaturen under varje mejl", en: "Add the signature below every email" })}
            description={
              !start.aktiv
                ? text({
                    sv: "När signaturen är avstängd går fälten inte att läsa tillbaka efter en omladdning. Slår du på den efter en omladdning, fyll i alla fält du vill ha med innan du sparar.",
                    en: "While the signature is turned off, its fields cannot be read back after a reload. If you turn it on after a reload, fill in every field you want before saving."
                  })
                : undefined
            }
            value={v.aktiv}
            onChange={(x) => setV((f) => ({ ...f, aktiv: x }))}
            isDisabled={las}
          />
          <div className="grid grid-cols-1 gap-x-4 gap-y-4 sm:grid-cols-2">
            {textfalt("namn", { sv: "Namn", en: "Name" }, { autoComplete: "name" })}
            {textfalt("titel", { sv: "Titel", en: "Title" })}
            {textfalt("verksamhet", { sv: "Raden under titeln", en: "The line below the title" }, { placeholder: text({ sv: "Exempelbolaget | Bygg och service", en: "Example Company | Construction and service" }) }, true)}
            {textfalt("telefon", { sv: "Telefon", en: "Phone" }, { type: "tel" })}
            {textfalt("epost", { sv: "E-post", en: "Email" }, { type: "email" })}
            {textfalt("ort", { sv: "Ort", en: "City" })}
            {textfalt("webb", { sv: "Webbplats", en: "Website" }, { placeholder: "exempelbolaget.test" })}
            {textfalt("bolag", { sv: "Bolagsnamn", en: "Company name" }, undefined, true)}
            {textfalt(
              "logotyp_url",
              { sv: "Logotypens adress", en: "Logo address" },
              { type: "url", placeholder: "https://", description: text({ sv: "Visas i mejlets HTML-del. Bara https.", en: "Shows in the HTML part of the email. Only https." }) },
              true
            )}
          </div>
          <Utfallsrad utfall={utfall}>
            <Button
              type="submit"
              variant="primary"
              label={text({ sv: "Spara signaturen", en: "Save the signature" })}
              isLoading={sparar}
              isDisabled={las || !andrad}
              tooltip={skriv.skal ?? (!andrad ? text({ sv: "Inget är ändrat.", en: "Nothing has changed." }) : undefined)}
            />
          </Utfallsrad>
        </form>
      </Panelkort>

      <Panelkort id="iris-signatur-forhand" titel={text({ sv: "Så ser mottagaren den", en: "How the recipient sees it" })}>
        {forhand ? (
          <Mejlsvans signatur={forhand} svans={forhand.text} />
        ) : (
          <Text type="supporting" color="secondary">
            {v.aktiv
              ? text({ sv: "Skriv ett namn så visas signaturen här.", en: "Enter a name and the signature shows here." })
              : text({ sv: "Signaturen är avstängd. Mejlen slutar med texten och den lagstadgade foten.", en: "The signature is turned off. The emails end with the text and the legal footer." })}
          </Text>
        )}
      </Panelkort>
    </div>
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
