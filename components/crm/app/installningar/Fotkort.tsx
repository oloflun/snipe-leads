"use client";

import { useEffect, useState } from "react";
import { Button } from "@astryxdesign/core/Button";
import { Collapsible } from "@astryxdesign/core/Collapsible";
import { Switch } from "@astryxdesign/core/Switch";
import { Text } from "@astryxdesign/core/Text";
import { TextArea } from "@astryxdesign/core/TextArea";
import { TextInput } from "@astryxdesign/core/TextInput";
import { Panelkort, useSkrivratt } from "@/components/crm/app/kit";
import { Mejlfot } from "@/components/crm/app/iris/Mejlfot";
import { useOsparat } from "@/components/crm/app/installningar/Osparat";
import { Utfallsrad, useKortsparning } from "@/components/crm/app/installningar/iris/delar";
import { BEREDSKAP_ANDRAD } from "@/lib/crm/beredskap";
import {
  FOT_MAX_LANKTEXT,
  FOT_MAX_RADER,
  byggEgenFot,
  fotensRader,
  fotexempel,
  likaFot,
  sparaFot,
  type Fotdelar,
  type Fotredigering,
  type Fotsvar,
  type Signaturer
} from "@/lib/crm/signatur";
import { useLocale, type Localized } from "@/lib/i18n";

/**
 * Varför stycket till namngivna personer finns (Anton 2026-12-11, efter Buddys
 * fråga). Kort, med lagrummen, och med ansvaret utskrivet. Hänvisningarna:
 * dataskyddsförordningen (EU) 2016/679 artikel 4.1, 12–14, 21 och 83 samt skäl
 * 14, Artikel 29-gruppens riktlinjer om öppenhet (WP260 rev.01, antagna av
 * EDPB) och marknadsföringslagen (2008:486) 9 och 20 §§. Ändras texten: läs
 * källorna, inte den här kommentaren.
 */
const VARFOR_INLEDNING: Localized = {
  sv: "En adress som pekar ut en person, som fornamn.efternamn@bolaget.se, är en personuppgift också i arbetet (dataskyddsförordningen, GDPR, artikel 4.1). Adresser som info@ hör till bolaget och omfattas inte (skäl 14). Därför står stycket bara i mejl till namngivna personer.",
  en: "An address that identifies a person, such as firstname.lastname@company.se, is personal data at work too (the General Data Protection Regulation, GDPR, Article 4(1)). Addresses such as info@ belong to the company and are not covered (Recital 14). That is why the paragraph is only in emails to named people."
};
const VARFOR_PUNKTER: Localized[] = [
  {
    sv: "Ni har inte fått adressen av personen själv. Då ska hen få veta vem som behandlar uppgiften, varför, varifrån den kommer och vilka rättigheter hen har (artikel 14.1 och 14.2). Det ska ske senast i det första mejlet (artikel 14.3 b).",
    en: "You did not get the address from the person. They must then be told who processes the data, why, where it comes from and what rights they have (Article 14(1) and 14(2)). This must happen in the first email at the latest (Article 14(3)(b))."
  },
  {
    sv: "Rätten att invända mot direktmarknadsföring ska sägas uttryckligen vid den första kontakten, tydligt och skilt från annan information (artikel 21.4). Enbart en länk till policyn gör normalt inte det.",
    en: "The right to object to direct marketing must be stated explicitly at the first contact, clearly and separately from other information (Article 21(4)). A link to the policy alone normally does not do that."
  },
  {
    sv: "Resten får stå i policyn. EU:s dataskyddsmyndigheter godtar information i lager, men det första lagret bör säga vem ni är, varför ni skriver och vilka rättigheter mottagaren har (riktlinjerna om öppenhet, WP260 rev.01, punkt 35 och 36).",
    en: "The rest can be in the policy. The EU data protection authorities accept layered information, but the first layer should say who you are, why you are writing and what rights the recipient has (the transparency guidelines, WP260 rev.01, paragraphs 35 and 36)."
  },
  {
    sv: "Företagsnamnet och avregistreringslänken krävs i alla mejl, också till bolag (marknadsföringslagen 9 § och 20 §).",
    en: "The company name and the unsubscribe link are required in every email, to companies too (the Swedish Marketing Act, sections 9 and 20)."
  }
];
const VARFOR_ANSVAR: Localized = {
  sv: "Ni är personuppgiftsansvariga för era utskick, och Snajp är ert personuppgiftsbiträde. Skriver ni en egen fot utan de här upplysningarna är det ert ansvar att mottagaren får dem på annat sätt, till exempel i policyn som foten länkar till. Brister i informationen kan leda till tillsyn och sanktionsavgift (artikel 83.5 b). Det här är Snajps sammanfattning och ingen juridisk rådgivning.",
  en: "You are the data controller for your outreach, and Snajp is your data processor. If you write a footer of your own without this information, it is your responsibility that the recipient gets it some other way, for example in the policy the footer links to. Shortcomings in the information can lead to supervision and administrative fines (Article 83(5)(b)). This is Snajp's summary and not legal advice."
};

/**
 * Varför kundens sparade fot inte gäller just nu (backendens egen_fot.gallande).
 * Snajps fot går ut tills kunden rättat sin egen och sparat.
 */
const UR_BRUK: Record<NonNullable<Fotredigering["egen_ur_bruk"]>, (foretagsnamn: string) => Localized> = {
  foretagsnamn: (namn) => ({
    sv: `Er egen fot används inte just nu: den säger inte företagsnamnet, ${namn}. Snajps fot går ut tills ni skrivit in namnet och sparat.`,
    en: `Your own footer is not in use right now: it does not state the company name, ${namn}. Snajp's footer goes out until you add the name and save.`
  }),
  policylank: () => ({
    sv: "Er egen fot används inte just nu: länken till er integritetspolicy saknas. Snajps fot går ut tills ni fyllt i länken här ovanför och sparat.",
    en: "Your own footer is not in use right now: the link to your privacy policy is missing. Snajp's footer goes out until you fill in the link above and save."
  }),
  policytext: () => ({
    sv: "Er egen fot används inte just nu: länken till policyn har bytts, och texten på den säger inte längre vad den leder till. Skriv till exempel Integritetspolicy som länktext och spara.",
    en: "Your own footer is not in use right now: the policy link has changed, and its text no longer says what it leads to. Write for example Privacy policy as the link text and save."
  })
};

const VARFOR_STIL = "m-0 text-[0.8125rem] leading-[1.55] text-ink-muted";

/** Den utfällbara förklaringen under exemplet. */
function Varfor() {
  const { text } = useLocale();
  return (
    <Collapsible
      defaultIsOpen={false}
      chevronPosition="start"
      trigger={<span className="text-[0.8125rem] font-semibold text-ink-muted">{text({ sv: "Varför behövs det här?", en: "Why is this needed?" })}</span>}
    >
      {/* Storlek och färg står på varje stycke: ett stycke ärver annars kortets brödtext, inte den här rutans. */}
      <div className="flex flex-col gap-2.5 pt-2" data-fot-varfor>
        <p className={VARFOR_STIL}>{text(VARFOR_INLEDNING)}</p>
        <ul className="flex list-disc flex-col gap-1.5 pl-5">
          {VARFOR_PUNKTER.map((punkt) => (
            <li key={punkt.sv} className={VARFOR_STIL}>
              {text(punkt)}
            </li>
          ))}
        </ul>
        <p className={`rounded-[10px] bg-ink/[0.04] px-3 py-2.5 ${VARFOR_STIL}`}>{text(VARFOR_ANSVAR)}</p>
      </div>
    </Collapsible>
  );
}

/**
 * Snajps fot så som den ser ut i mejlet, med kundens egna uppgifter (Anton
 * 2026-12-11: "standardfoten ska även visas som den ser ut i mailen som
 * exempel, anpassat för kunden"). Backenden bygger den med samma kod som
 * utskicket (leads_tools.provfot) och `Mejlfot` visar den som i mejlet: finstilt,
 * med länktext. Två rutor när foten till en namngiven person skiljer sig från
 * den till en funktionsadress. Har kunden den korta foten är de två lika: då
 * visas den, och under den Snajps hela fot till en namngiven person, så att
 * stycket som förklaringen handlar om alltid går att se (Antons fråga
 * 2026-12-12: hos Buddy stod förklaringen under ett exempel utan stycket).
 * `policyUrl`: länken medan den ändras i fältet ovanför, så att exemplets länk
 * går dit kunden just skrev.
 */
function Standardexempel({ data, somJamforelse, policyUrl }: Readonly<{ data: Signaturer; somJamforelse: boolean; policyUrl: string }>) {
  const { text } = useLocale();
  const sparad = data.fotredigering?.policy_url ?? "";
  const medLank = (fot: string) => (sparad && policyUrl && policyUrl !== sparad ? fot.split(sparad).join(policyUrl) : fot);
  const person = data.fot_standard ? medLank(text(data.fot_standard)) : "";
  const funktion = data.fot_standard_funktion ? medLank(text(data.fot_standard_funktion)) : "";
  const hel = data.fot_fullstandig ? medLank(text(data.fot_fullstandig)) : "";
  if (!person) return null;
  const lage = fotexempel(person, funktion, hel);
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
      {lage === "kort" ? (
        // Den korta foten går till alla. Snajps hela fot står under den, med stycket som förklaringen handlar om.
        <>
          {ruta(person, text({ sv: "Den korta foten, som går till alla adresser hos er", en: "The short footer, which goes to every address for you" }))}
          {ruta(hel, text({ sv: "Snajps hela fot till en namngiven person, med stycket om personuppgifter", en: "Snajp's full footer to a named person, with the paragraph on personal data" }))}
          <Varfor />
        </>
      ) : (
        <>
          {ruta(person, lage === "tva" ? text({ sv: "Till en namngiven person", en: "To a named person" }) : null)}
          <Varfor />
          {lage === "tva" ? ruta(funktion, text({ sv: "Till en adress som info@", en: "To an address such as info@" })) : null}
        </>
      )}
    </div>
  );
}

/** Adressen så som backenden sparar den (kunduppgifter.policy_url_ur): https:// läggs till när det saknas. */
function somAdress(skrivet: string): string {
  const ren = skrivet.trim();
  if (!ren) return "";
  return /^https?:\/\//i.test(ren) ? ren : `https://${ren}`;
}

/**
 * Foten under signaturen (Anton 2026-12-11: "den delen av foten ska också kunna
 * anpassas, så länge den innehåller länkarna som behövs").
 *
 * Samma mönster som signaturkortet bredvid: en växel för en egen, fälten under
 * den, och spara längst ner. Överst står länken till kundens integritetspolicy i
 * ett eget fält (samma fält i kundregistret som under Företaget), så att det går
 * att se vart policylänken leder vad den än heter i foten. Kunden skriver fotens
 * rader och vad de två länkarna säger. Adresserna lägger backenden in, så länkarna
 * går inte att ta bort (snajp-support/app/leads/egen_fot.py prövar det som sparas
 * mot sändspärren). Förhandsvisningen bredvid visar osparade ändringar.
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
  const sparadLank = red?.policy_url ?? "";
  const [pa, setPa] = useState(sparadPa);
  const [v, setV] = useState<Fotdelar>(start);
  const [lank, setLank] = useState(sparadLank);
  const { sparar, utfall, setUtfall, kor } = useKortsparning();

  const nyLank = somAdress(lank);
  const lankAndrad = nyLank !== sparadLank;
  const fotAndrad = pa !== sparadPa || (pa && !likaFot(v, start));
  const andrad = lankAndrad || fotAndrad;
  useOsparat("mejl-fot", { sv: "foten", en: "the footer" }, andrad);

  const provlank = red?.provlank ?? "";
  const standard = data.fot_standard;
  // Förhandsvisningen följer det som står i fälten. Utan ändring gäller den sparade foten.
  useEffect(() => {
    if (!andrad) forhandsvisa(null);
    else if (pa) {
      forhandsvisa({
        fot: { sv: byggEgenFot(v, { policyUrl: nyLank, provlank, sprak: "sv" }), en: byggEgenFot(v, { policyUrl: nyLank, provlank, sprak: "en" }) },
        egen: true
      });
    } else if (standard) {
      // Snajps fot med länken som just skrevs: bara adressen byts, texten är densamma.
      const med = (fot: string) => (sparadLank && nyLank ? fot.split(sparadLank).join(nyLank) : fot);
      forhandsvisa({ fot: { sv: med(standard.sv), en: med(standard.en) }, egen: false });
    } else forhandsvisa(null);
  }, [andrad, pa, v, nyLank, sparadLank, provlank, standard, forhandsvisa]);

  if (!red) return null;

  const utanLank = !nyLank;
  const las = !skriv.far || !data.far_andra;
  const lasSkal = !skriv.far
    ? skriv.skal
    : !data.far_andra
      ? text({ sv: "Bara ägaren och admin kan ändra foten.", en: "Only the owner and admins can change the footer." })
      : null;
  const namn = red.foretagsnamn.toLowerCase().replace(/\s+/g, " ");
  const saknarNamn = pa && !`${v.text} ${v.policytext} ${v.avregistreringstext}`.toLowerCase().replace(/\s+/g, " ").includes(namn);
  const forManga = fotensRader(v.text).length > FOT_MAX_RADER;
  const tomLank = pa && (!v.policytext.trim() || !v.avregistreringstext.trim());

  async function spara() {
    if (las || sparar || !andrad) return;
    const fel = (t: Localized) => setUtfall({ text: t, fel: true });
    if (pa && utanLank) return fel({ sv: "Fyll först i länken till er integritetspolicy. En egen fot behöver den.", en: "First fill in the link to your privacy policy. A footer of your own needs it." });
    if (pa && saknarNamn) return fel({ sv: `Foten behöver säga företagsnamnet, ${red!.foretagsnamn}.`, en: `The footer needs to state the company name, ${red!.foretagsnamn}.` });
    if (pa && forManga) return fel({ sv: `Foten får ha högst ${FOT_MAX_RADER} rader.`, en: `The footer can have at most ${FOT_MAX_RADER} lines.` });
    if (pa && tomLank) return fel({ sv: "Skriv vad båda länkarna ska säga.", en: "Write what both links should say." });
    let svar: Fotsvar | null = null;
    const gick = await kor(async () => {
      svar = await sparaFot({ egen: pa, ...(pa ? v : {}), ...(lankAndrad ? { policy_url: lank.trim() } : {}) });
      uppdatera(svar);
      setPa(Boolean(svar.fotredigering?.egen));
      setV(svar.fotredigering?.egen ?? svar.fotredigering?.standard ?? v);
      setLank(svar.fotredigering?.policy_url ?? "");
      // Policylänken är ett av kraven i Redo att skicka: ytorna som visar dem läser om.
      if (svar.policy_url_andrad) window.dispatchEvent(new Event(BEREDSKAP_ANDRAD));
    });
    // Beskedet säger också hur många utkast som fick den nya foten.
    const antal = (svar as Fotsvar | null)?.utkast_uppdaterade ?? 0;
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

  const rensa = () => {
    if (utfall) setUtfall(null);
  };

  return (
    <Panelkort id="sig-fot" titel={text({ sv: "Foten under signaturen", en: "The footer below the signature" })}>
      <div className="flex flex-col gap-5">
        <div className="flex flex-col gap-1.5">
          <TextInput
            label={text({ sv: "Länken till er integritetspolicy", en: "The link to your privacy policy" })}
            value={lank}
            onChange={(x) => {
              setLank(x.slice(0, 500));
              rensa();
            }}
            placeholder={text({ sv: "bolaget.se/integritetspolicy", en: "company.com/privacy-policy" })}
            width="100%"
            isDisabled={las || sparar}
          />
          <Text type="supporting" color="secondary">
            {text({
              sv: "Hit går policylänken i foten, vad länken än heter där. Samma länk som under Inställningar, Företaget.",
              en: "This is where the policy link in the footer leads, whatever the link is called there. The same link as under Settings, Company."
            })}{" "}
            {nyLank ? (
              <a href={nyLank} target="_blank" rel="noreferrer" className="crm-tidslinje-lank" style={{ textDecoration: "underline", textUnderlineOffset: 3 }}>
                {text({ sv: "Öppna länken", en: "Open the link" })}
              </a>
            ) : null}
          </Text>
        </div>

        <Switch
          label={text({ sv: "Skriv en egen fot", en: "Write your own footer" })}
          description={text({
            sv: "Avstängd går Snajps fot ut, med era uppgifter och de två länkarna. Den står här nedanför.",
            en: "Switched off, Snajp's footer goes out, with your details and the two links. It is shown below."
          })}
          value={pa}
          onChange={(x) => {
            setPa(x);
            rensa();
          }}
          isDisabled={las || (utanLank && !pa)}
        />

        {utanLank ? (
          <Text type="supporting" color="secondary">
            {text({
              sv: "Fyll i länken till er integritetspolicy här ovanför. En egen fot behöver den, och mejl till namngivna personer går inte ut utan den.",
              en: "Fill in the link to your privacy policy above. A footer of your own needs it, and emails to named people do not go out without it."
            })}
          </Text>
        ) : null}

        <Standardexempel data={data} somJamforelse={pa} policyUrl={nyLank} />

        {red.egen_ur_bruk && !andrad ? (
          // Den sparade foten gäller inte längre (namnet eller länken har bytts under Företaget): Snajps fot går ut.
          <span role="alert" className="text-[0.8125rem] leading-5 text-danger" data-fot-ur-bruk={red.egen_ur_bruk}>
            {text(UR_BRUK[red.egen_ur_bruk](red.foretagsnamn))}
          </span>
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
                rensa();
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
                rensa();
              }}
              width="100%"
              isDisabled={las || sparar}
            />
            <TextInput
              label={text({ sv: "Texten på avregistreringslänken", en: "The text of the unsubscribe link" })}
              value={v.avregistreringstext}
              onChange={(x) => {
                setV((f) => ({ ...f, avregistreringstext: x.slice(0, FOT_MAX_LANKTEXT) }));
                rensa();
              }}
              width="100%"
              isDisabled={las || sparar}
            />
            <Text type="supporting" color="secondary">
              {text({
                sv: "Länkarna lägger Snajp in, och de står alltid sist i foten. Skriver ni till namngivna personer ska mottagaren få veta varifrån adressen kom och att hen kan invända: säg det här eller i er policy. Skälen står under Varför behövs det här?",
                en: "Snajp adds the links, and they always come last in the footer. If you write to named people, the recipient must be told where the address came from and that they can object: say it here or in your policy. The reasons are under Why is this needed?"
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
