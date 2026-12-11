"use client";

import { useEffect, useState } from "react";
import { Button } from "@astryxdesign/core/Button";
import { Switch } from "@astryxdesign/core/Switch";
import { Text } from "@astryxdesign/core/Text";
import { TextArea } from "@astryxdesign/core/TextArea";
import { TextInput } from "@astryxdesign/core/TextInput";
import { Panelkort, useSkrivratt } from "@/components/crm/app/kit";
import { Mejlfot } from "@/components/crm/app/iris/Mejlfot";
import { useOsparat } from "@/components/crm/app/installningar/Osparat";
import { Utfallsrad, useKortsparning } from "@/components/crm/app/installningar/iris/delar";
import {
  FOT_MAX_LANKTEXT,
  FOT_MAX_RADER,
  aterstallFot,
  byggEgenFot,
  likaFot,
  sparaFot,
  type Fotdelar,
  type Fotsvar,
  type Signaturer
} from "@/lib/crm/signatur";
import { useLocale } from "@/lib/i18n";

/**
 * Snajps fot så som den ser ut i mejlet, med kundens egna uppgifter (Anton
 * 2026-12-11: "standardfoten ska även visas som den ser ut i mailen som
 * exempel, anpassat för kunden"). Backenden bygger den med samma kod som
 * utskicket (leads_tools.provfot) och `Mejlfot` visar den som i mejlet: finstilt,
 * med länktext. Två rutor när foten till en namngiven person skiljer sig från
 * den till en funktionsadress; en när de är lika (den minimala foten).
 */
function Standardexempel({ data, somJamforelse }: Readonly<{ data: Signaturer; somJamforelse: boolean }>) {
  const { text } = useLocale();
  const person = data.fot_standard ? text(data.fot_standard) : "";
  const funktion = data.fot_standard_funktion ? text(data.fot_standard_funktion) : "";
  if (!person) return null;
  const tva = Boolean(funktion) && funktion !== person;
  const ruta = (fot: string, etikett: string | null) => (
    <figure className="m-0 flex flex-col gap-1.5">
      {etikett ? <figcaption className="text-[0.75rem] text-ink-muted">{etikett}</figcaption> : null}
      <div className="crm-sig-forhand crm-fot-exempel">
        <div className="crm-sig-forhand-kropp">
          <Mejlfot fot={fot} />
        </div>
      </div>
    </figure>
  );
  return (
    <div className="flex flex-col gap-3" data-fot-exempel>
      <span className="text-[0.875rem] font-semibold text-ink">
        {somJamforelse ? text({ sv: "Snajps fot, som exempel", en: "Snajp's footer, as an example" }) : text({ sv: "Så ser Snajps fot ut i era mejl", en: "How Snajp's footer looks in your emails" })}
      </span>
      {ruta(person, tva ? text({ sv: "Till en namngiven person", en: "To a named person" }) : null)}
      {tva ? ruta(funktion, text({ sv: "Till en adress som info@", en: "To an address such as info@" })) : null}
    </div>
  );
}

/**
 * Foten under signaturen (Anton 2026-12-11: "den delen av foten ska också kunna
 * anpassas, så länge den innehåller länkarna som behövs").
 *
 * Samma mönster som signaturkortet bredvid: en växel för en egen, fälten under
 * den, och spara längst ner. Kunden skriver fotens rader och vad de två länkarna
 * säger. Adresserna (policyn och avregistreringen) lägger backenden in, så
 * länkarna går inte att ta bort (snajp-support/app/leads/egen_fot.py prövar det
 * som sparas mot sändspärren). Förhandsvisningen bredvid visar osparade ändringar.
 */
export function Fotkort({
  data,
  uppdatera,
  forhandsvisa
}: Readonly<{
  data: Signaturer;
  uppdatera: (svar: Fotsvar) => void;
  /** Foten medan den ändras: texten per språk, och om det är kundens egen. `null`: den sparade foten gäller. */
  forhandsvisa: (utkast: { fot: { sv: string; en: string }; egen: boolean } | null) => void;
}>) {
  const { text } = useLocale();
  const skriv = useSkrivratt("skicka");
  const red = data.fotredigering ?? null;
  const sparadPa = Boolean(red?.egen);
  const start: Fotdelar = red?.egen ?? red?.standard ?? { text: "", policytext: "", avregistreringstext: "" };
  const [pa, setPa] = useState(sparadPa);
  const [v, setV] = useState<Fotdelar>(start);
  const { sparar, utfall, setUtfall, kor } = useKortsparning();

  const andrad = pa !== sparadPa || (pa && !likaFot(v, start));
  useOsparat("mejl-fot", { sv: "foten", en: "the footer" }, andrad);

  const policyUrl = red?.policy_url ?? "";
  const provlank = red?.provlank ?? "";
  // Förhandsvisningen följer det som står i fälten. Utan ändring gäller den sparade foten.
  useEffect(() => {
    if (!andrad) forhandsvisa(null);
    else if (!pa) forhandsvisa(data.fot_standard ? { fot: data.fot_standard, egen: false } : null);
    else {
      forhandsvisa({
        fot: { sv: byggEgenFot(v, { policyUrl, provlank, sprak: "sv" }), en: byggEgenFot(v, { policyUrl, provlank, sprak: "en" }) },
        egen: true
      });
    }
  }, [andrad, pa, v, policyUrl, provlank, data.fot_standard, forhandsvisa]);

  if (!red) return null;

  const utanPolicy = !policyUrl;
  const las = !skriv.far || !data.far_andra || utanPolicy;
  const lasSkal = !skriv.far
    ? skriv.skal
    : !data.far_andra
      ? text({ sv: "Bara ägaren och admin kan ändra foten.", en: "Only the owner and admins can change the footer." })
      : null;
  const rader = v.text.split("\n").filter((rad) => rad.trim()).length;
  const saknarNamn = pa && !`${v.text} ${v.policytext} ${v.avregistreringstext}`.toLowerCase().replace(/\s+/g, " ").includes(red.foretagsnamn.toLowerCase().replace(/\s+/g, " "));
  const forManga = rader > FOT_MAX_RADER;
  const tomLank = pa && (!v.policytext.trim() || !v.avregistreringstext.trim());

  async function spara() {
    if (las || sparar || !andrad) return;
    if (pa && saknarNamn) {
      setUtfall({ text: { sv: `Foten behöver säga företagsnamnet, ${red!.foretagsnamn}.`, en: `The footer needs to state the company name, ${red!.foretagsnamn}.` }, fel: true });
      return;
    }
    if (pa && (tomLank || forManga)) {
      setUtfall({
        text: forManga
          ? { sv: `Foten får ha högst ${FOT_MAX_RADER} rader.`, en: `The footer can have at most ${FOT_MAX_RADER} lines.` }
          : { sv: "Skriv vad båda länkarna ska säga.", en: "Write what both links should say." },
        fel: true
      });
      return;
    }
    let antal = 0;
    const gick = await kor(async () => {
      const svar = pa ? await sparaFot(v) : await aterstallFot();
      antal = svar.utkast_uppdaterade;
      uppdatera(svar);
      setPa(Boolean(svar.fotredigering?.egen));
      setV(svar.fotredigering?.egen ?? svar.fotredigering?.standard ?? v);
    });
    // Beskedet säger också hur många utkast som fick den nya foten.
    if (gick) {
      setUtfall({
        text: {
          sv: `Foten är sparad${antal ? ` och bytt i ${antal} utkast som inte har skickats` : ""}.`,
          en: `The footer is saved${antal ? ` and replaced in ${antal} unsent drafts` : ""}.`
        },
        fel: false
      });
    }
  }

  return (
    <Panelkort id="sig-fot" titel={text({ sv: "Foten under signaturen", en: "The footer below the signature" })}>
      <div className="flex flex-col gap-5">
        <Switch
          label={text({ sv: "Skriv en egen fot", en: "Write your own footer" })}
          description={text({
            sv: "Avstängd går Snajps fot ut, med era uppgifter och de två länkarna. Den står här nedanför.",
            en: "Switched off, Snajp's footer goes out, with your details and the two links. It is shown below."
          })}
          value={pa}
          onChange={(x) => {
            setPa(x);
            if (utfall) setUtfall(null);
          }}
          isDisabled={las}
        />

        <Standardexempel data={data} somJamforelse={pa} />

        {utanPolicy ? (
          <Text type="supporting" color="secondary">
            {text({
              sv: "Lägg först in länken till er integritetspolicy under Inställningar, Företaget. En egen fot behöver den.",
              en: "First add the link to your privacy policy under Settings, Company. A footer of your own needs it."
            })}
          </Text>
        ) : null}

        {red.egen_ur_bruk ? (
          <Text type="supporting" color="secondary">
            {text({
              sv: `Er egen fot används inte just nu: den säger inte företagsnamnet, ${red.foretagsnamn}. Skriv in namnet och spara, så gäller den igen.`,
              en: `Your own footer is not in use right now: it does not state the company name, ${red.foretagsnamn}. Add the name and save, and it applies again.`
            })}
          </Text>
        ) : null}

        {pa ? (
          <>
            <TextArea
              label={text({ sv: "Fotens rader", en: "The footer lines" })}
              description={text({
                sv: `Till exempel företagsnamn och organisationsnummer. Företagsnamnet ska stå med, och högst ${FOT_MAX_RADER} rader.`,
                en: `For example company name and registration number. The company name must be included, and at most ${FOT_MAX_RADER} lines.`
              })}
              value={v.text}
              onChange={(x) => {
                setV((f) => ({ ...f, text: x }));
                if (utfall) setUtfall(null);
              }}
              rows={3}
              maxLength={600}
              width="100%"
              isDisabled={las || sparar}
            />
            <TextInput
              label={text({ sv: "Texten på länken till er integritetspolicy", en: "The text of the link to your privacy policy" })}
              value={v.policytext}
              onChange={(x) => {
                setV((f) => ({ ...f, policytext: x.slice(0, FOT_MAX_LANKTEXT) }));
                if (utfall) setUtfall(null);
              }}
              width="100%"
              isDisabled={las || sparar}
            />
            <TextInput
              label={text({ sv: "Texten på avregistreringslänken", en: "The text of the unsubscribe link" })}
              value={v.avregistreringstext}
              onChange={(x) => {
                setV((f) => ({ ...f, avregistreringstext: x.slice(0, FOT_MAX_LANKTEXT) }));
                if (utfall) setUtfall(null);
              }}
              width="100%"
              isDisabled={las || sparar}
            />
            <Text type="supporting" color="secondary">
              {text({
                sv: "Länkarna lägger Snajp in, och de står alltid sist i foten. Skriver ni till namngivna personer ska mottagaren få veta varifrån adressen kom och att hen kan invända: säg det här eller i er policy.",
                en: "Snajp adds the links, and they always come last in the footer. If you write to named people, the recipient must be told where the address came from and that they can object: say it here or in your policy."
              })}
            </Text>
          </>
        ) : null}

        <div className="flex flex-col gap-2 border-t border-ink/[0.08] pt-4">
          <Utfallsrad utfall={utfall}>
            <Button
              variant="primary"
              label={text({ sv: "Spara foten", en: "Save the footer" })}
              isLoading={sparar}
              isDisabled={las || !andrad}
              tooltip={lasSkal ?? (!andrad ? text({ sv: "Inget är ändrat.", en: "Nothing has changed." }) : undefined)}
              onClick={() => void spara()}
            />
          </Utfallsrad>
        </div>
      </div>
    </Panelkort>
  );
}
