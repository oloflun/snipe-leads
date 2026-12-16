"use client";

import { useEffect, useState } from "react";
import { MultiSelector } from "@astryxdesign/core/MultiSelector";
import { Selector } from "@astryxdesign/core/Selector";
import { Text } from "@astryxdesign/core/Text";
import { Panelkort } from "@/components/crm/app/kit";
import { Utfallsrad, useIrisKonfig, useKortsparning } from "@/components/crm/app/installningar/iris/delar";
import { LastITestlage } from "@/components/crm/app/testlage/Last";
import {
  MOTESFORMER,
  MOTESKLOCKSLAG,
  MOTESLANGDER,
  VECKODAGAR,
  installningsAnrop,
  type Motesinstallningar,
  type Motesvard,
  type Vardsvar
} from "@/lib/crm/iris/installningar";
import { useLocale } from "@/lib/i18n";

/** Standarden i leads/moten.py (STANDARD_INSTALLNINGAR), när backenden inte svarat med mötena. */
const STANDARD: Motesinstallningar = {
  tidszon: "Europe/Stockholm",
  langd_minuter: 30,
  dagar: [0, 1, 2, 3, 4],
  fran: "09:00",
  till: "16:00",
  form: "teams",
  vard_user_id: null
};

/**
 * Mötena (planen 2026-12-04, del E och F steg 10), i Överlämningen: vem som håller
 * mötena, hur långa de är, när de kan ligga och hur man ses. Backenden har tagit emot
 * värdena sedan del E (`PUT /leads/config {moten}`, normaliserade i leads/moten.py);
 * det här är ytan. Sparas fältvis som resten av Iris inställningar.
 *
 * Vem som håller mötena avgör i vems kalender mötet skapas (antagande 7, agentens
 * förslag): den valda, annars arbetsytans ägare. Listan kommer ur
 * `GET /kalender/vardar` och säger vem som har en kopplad kalender. Utan kopplad
 * kalender får bekräftelsen kalenderfilen som förut. I testläget kopplas ingen kalender,
 * och valet är låst med förklaring, som Kanaler.
 */
export function MotesSektion() {
  const { text } = useLocale();
  const { konfig, spara, skriv, bas } = useIrisKonfig();
  const m = konfig.moten ?? STANDARD;
  const { sparar, utfall, kor } = useKortsparning();
  const [vardar, setVardar] = useState<Motesvard[] | null>(null);
  const [agare, setAgare] = useState<string | null>(null);

  useEffect(() => {
    let levande = true;
    installningsAnrop<Vardsvar>("/kalender/vardar")
      .then((svar) => {
        if (!levande) return;
        setVardar(svar.vardar);
        setAgare(svar.vardar.find((v) => v.roll === "owner")?.user_id ?? null);
      })
      .catch(() => levande && setVardar([]));
    return () => {
      levande = false;
    };
  }, []);

  const andra = (andring: Partial<Motesinstallningar>) => {
    // Backenden tar en tom sträng för arbetsytans ägare (schemas.MotesInstallningarRequest).
    const { vard_user_id, ...ovrigt } = andring;
    const skickas = vard_user_id === undefined ? ovrigt : { ...ovrigt, vard_user_id: vard_user_id ?? "" };
    void kor(() => spara({ moten: skickas }, { moten: { ...m, ...andring } }));
  };
  const lasta = !skriv.far || sparar;
  const skal = skriv.skal ?? undefined;

  const vardnamn = (v: Motesvard) => {
    const delar = [v.email ?? text({ sv: "Okänd användare", en: "Unknown user" })];
    if (v.roll === "owner") delar.push(text({ sv: "ägare", en: "owner" }));
    delar.push(v.kalender ? text({ sv: "kalendern kopplad", en: "calendar connected" }) : text({ sv: "ingen kalender kopplad", en: "no calendar connected" }));
    return delar.join(" · ");
  };
  const agarensRad = vardar?.find((v) => v.user_id === agare);

  return (
    <Panelkort id="iris-moten" titel={text({ sv: "Mötena", en: "The meetings" })}>
      <div className="flex flex-col gap-4">
        <Text type="supporting" color="secondary">
          {text({
            sv: `När ett lead vill ses föreslår Iris en av mötesdagarna här. Är kalendern kopplad föreslår Iris två lediga tider. Bekräftelsen bär tiden. Tiderna gäller ${m.tidszon === "Europe/Stockholm" ? "svensk tid" : m.tidszon}.`,
            en: `When a lead wants to meet, Iris suggests one of the meeting days here. With a connected calendar, Iris suggests two free times. The confirmation carries the time. Times are in ${m.tidszon === "Europe/Stockholm" ? "Swedish time" : m.tidszon}.`
          })}
        </Text>
        <LastITestlage
          bas={bas}
          vad={{
            sv: "I testläget kopplas ingen kalender, så mötena skapas inte i någon kalender. Bekräftelsen bär kalenderfilen som vanligt.",
            en: "In test mode no calendar is connected, so meetings are not created in any calendar. The confirmation carries the calendar file as usual."
          }}
        >
          <div className="flex flex-col gap-2">
            <Selector
              label={text({ sv: "Vem håller mötena", en: "Who hosts the meetings" })}
              description={text({
                sv: "Mötet skapas i den personens kopplade kalender, och inbjudan går därifrån. Utan kopplad kalender bär bekräftelsen en kalenderfil.",
                en: "The meeting is created in that person's connected calendar, and the invitation goes from there. Without a connected calendar the confirmation carries a calendar file."
              })}
              value={m.vard_user_id ?? ""}
              onChange={(v) => andra({ vard_user_id: v ? String(v) : null })}
              options={[
                {
                  value: "",
                  label: agarensRad
                    ? text({ sv: `Arbetsytans ägare (${vardnamn(agarensRad)})`, en: `The workspace owner (${vardnamn(agarensRad)})` })
                    : text({ sv: "Arbetsytans ägare", en: "The workspace owner" })
                },
                ...(vardar ?? []).map((v) => ({ value: v.user_id, label: vardnamn(v) }))
              ]}
              width="100%"
              isDisabled={lasta || vardar == null}
              disabledMessage={skal}
            />
          </div>
        </LastITestlage>
        <div className="grid grid-cols-1 gap-x-4 gap-y-4 sm:grid-cols-2">
          <Selector
            label={text({ sv: "Mötets längd", en: "Meeting length" })}
            value={String(m.langd_minuter)}
            onChange={(v) => v && andra({ langd_minuter: Number(v) })}
            options={MOTESLANGDER.map((l) => ({ value: String(l), label: text({ sv: `${l} minuter`, en: `${l} minutes` }) }))}
            width="100%"
            isDisabled={lasta}
            disabledMessage={skal}
          />
          <Selector
            label={text({ sv: "Förvald form", en: "Default format" })}
            description={text({ sv: "Om inget annat sagts i tråden.", en: "Unless something else was said in the thread." })}
            value={m.form}
            onChange={(v) => v && andra({ form: v as Motesinstallningar["form"] })}
            options={MOTESFORMER.map((f) => ({ value: f.v, label: text(f.namn) }))}
            width="100%"
            isDisabled={lasta}
            disabledMessage={skal}
          />
          <MultiSelector
            label={text({ sv: "Mötesdagar", en: "Meeting days" })}
            options={VECKODAGAR.map((d, i) => ({ value: String(i), label: text(d) }))}
            value={m.dagar.map(String)}
            onChange={(x) => x.length > 0 && andra({ dagar: x.map(Number).sort((a, b) => a - b) })}
            width="100%"
            isDisabled={lasta}
            disabledMessage={skal}
          />
          <div className="grid grid-cols-2 gap-x-4">
            <Selector
              label={text({ sv: "Tidigast", en: "Earliest" })}
              value={m.fran}
              onChange={(v) => v && String(v) < m.till && andra({ fran: String(v) })}
              options={MOTESKLOCKSLAG.filter((k) => k < m.till).map((k) => ({ value: k, label: k }))}
              width="100%"
              isDisabled={lasta}
              disabledMessage={skal}
            />
            <Selector
              label={text({ sv: "Senast slut", en: "Latest end" })}
              value={m.till}
              onChange={(v) => v && String(v) > m.fran && andra({ till: String(v) })}
              options={MOTESKLOCKSLAG.filter((k) => k > m.fran).map((k) => ({ value: k, label: k }))}
              width="100%"
              isDisabled={lasta}
              disabledMessage={skal}
            />
          </div>
        </div>
        <Utfallsrad utfall={utfall} />
      </div>
    </Panelkort>
  );
}
