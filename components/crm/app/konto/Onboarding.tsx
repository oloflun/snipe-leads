"use client";

import { useEffect, useRef, useState, useTransition } from "react";
import { Check, Loader2, LogOut } from "lucide-react";
import { Badge } from "@astryxdesign/core/Badge";
import { Button } from "@astryxdesign/core/Button";
import { Card } from "@astryxdesign/core/Card";
import { CheckboxInput } from "@astryxdesign/core/CheckboxInput";
import { Heading } from "@astryxdesign/core/Heading";
import { Icon } from "@astryxdesign/core/Icon";
import { Link } from "@astryxdesign/core/Link";
import { RadioList, RadioListItem } from "@astryxdesign/core/RadioList";
import { Text } from "@astryxdesign/core/Text";
import { TextArea } from "@astryxdesign/core/TextArea";
import { TextInput } from "@astryxdesign/core/TextInput";
import { Stegrubrik } from "@/components/crm/app/Importguide";
import { Stegguide } from "@/components/crm/app/Stegguide";
import { KontoRam } from "@/components/crm/app/konto/KontoRam";
import {
  FALTORDNING,
  ONBOARDINGTEXT,
  ROST_TAK,
  SISTA_STEGET,
  STEGEN,
  arWebbadress,
  branschval,
  formateraPostnummer,
  inskickning,
  medProtokoll,
  orgnrVidBlur,
  startvarden,
  valideraSteg,
  type Onboardingfalt,
  type Onboardingsvar,
  type Onboardingvarden,
  type PaketId,
  type Text as Tvasprakig
} from "@/lib/crm/onboarding";
import { useLocale } from "@/lib/i18n";
import { PAKET } from "@/lib/pricing";
import type { Tema } from "@/lib/tema";

/**
 * Onboardingen i CRM:ets form (steg 5.17, SK-110 till SK-127, SK-184).
 *
 * Facit för beteendet är dagens `components/auth/OnboardingWizard.tsx`: sex steg
 * (företaget, branschen, kontaktpersonen, målgruppen, röst och ton, paketet), alla
 * fel i ett steg på en gång vid sina fält, inget skickat förrän sista knappen, och
 * en väntan som säger vad som händer medan arbetsytan läggs upp. Formen är
 * stegguiden (`Stegguide`, steg 5.3) som hela sidan, i ett blad på den marinblå
 * tvätten (`KontoRam`), med Logga ut i ramen och villkorslänkarna under varje steg.
 *
 * `spara` är `saveBusinessContext` (lib/actions/onboarding.ts) och `loggaUt`
 * `loggaUtOchOppna`, så att växlingen blir att byta komponent på `/onboarding`.
 * Servern gör om varje kontroll och svarar med ett enda besked, som visas ordagrant;
 * lyckas den skickar den själv vidare till arbetsytan.
 *
 * Skillnader mot dagens, med skäl:
 * - Stegraden är Astryx `Stepper` i stegguiden: ett avklarat steg går att klicka på
 *   för att gå tillbaka, aldrig framåt (dagens lät en hoppa fram till ett steg man
 *   redan nått). Under 640 px visar den bara det aktiva steget.
 * - Förklaringen till två fält i bredd står under fältet, så att fälten står på
 *   samma höjd (fas 4:s lärdom). Ett fält i hela bredden har den över fältet.
 * - Branschfelet står vid valet, inte under formuläret.
 */

/** Startläget, för förhandsvisningen. Växlingens sida sätter inget här. */
export type Onboardingsstart = {
  /** Steget att börja på (0 till 5). Stegen före räknas som nådda. */
  steg?: number;
  varden?: Partial<Onboardingvarden>;
  /** Visa stegets fel som efter ett tryck på Fortsätt. */
  faltfel?: boolean;
  fel?: Tvasprakig;
  /** Visa väntan som när arbetsytan läggs upp. */
  upptagen?: boolean;
};

const T = {
  sidrubrik: { sv: "Lägg upp er arbetsyta", en: "Set up your workspace" },
  sidtext: {
    sv: "Sex korta steg. Inget sparas förrän ni öppnar arbetsytan i sista steget.",
    en: "Six short steps. Nothing is saved until you open the workspace in the last step."
  },
  guiden: { sv: "Uppstarten", en: "Setup" },
  loggaUt: { sv: "Logga ut", en: "Sign out" },
  loggarUt: { sv: "Loggar ut…", en: "Signing out…" },
  intro0: {
    sv: "Agenterna läser er webbplats och lär sig resten själva: hur ni beskriver er, vad ni säljer och vilka ord er bransch använder.",
    en: "The agents read your website and learn the rest on their own: how you describe yourselves, what you sell and which words your industry uses."
  },
  foretag: { sv: "Företagets namn", en: "Company name" },
  foretagHint: {
    sv: "Så heter er arbetsyta, och så står ni som avsändare i sidfoten på utskicken.",
    en: "This names your workspace, and it is how you appear as sender in the footer of the emails."
  },
  webbplats: { sv: "Webbplats", en: "Website" },
  webbplatsHint: {
    sv: "Den här läser agenterna. Utan den vet de bara ert nummer.",
    en: "This is what the agents read. Without it they only know your number."
  },
  orgnr: { sv: "Organisationsnummer", en: "Company registration number" },
  orgnrHint: {
    sv: "Identifierar er, och krävs enligt lag i sidfoten på varje utskick.",
    en: "Identifies you, and is required by law in the footer of every email sent."
  },
  orgnrAv: { sv: "En testarbetsyta har inget organisationsnummer.", en: "A test workspace has no registration number." },
  testarbetsyta: { sv: "Testarbetsyta", en: "Test workspace" },
  testarbetsytaText: {
    sv: "Hoppa över organisationsnumret. Bara för test, arbetsytan märks som testkund.",
    en: "Skip the registration number. For testing only; the workspace is marked as a test customer."
  },
  produkt: { sv: "Vad ni säljer", en: "What you sell" },
  produktHint: { sv: "En rad räcker. Agenterna fyller på från sajten.", en: "One line is enough. The agents fill in the rest from the site." },
  faktura: { sv: "Faktureringsadress", en: "Billing address" },
  fakturaHint: {
    sv: "Hit går fakturan. Först efter gratisperioden, alltid i efterhand.",
    en: "Where the invoice goes. Only after the free period, always in arrears."
  },
  postnummer: { sv: "Postnummer", en: "Postcode" },
  ort: { sv: "Ort", en: "City" },
  intro1: {
    sv: "Branschen ger agenterna rätt ordförråd från första dagen. En offert i bygg låter inte som en i vården.",
    en: "The industry gives the agents the right vocabulary from day one. A quote in construction does not sound like one in healthcare."
  },
  bransch: { sv: "Bransch", en: "Industry" },
  intro2: {
    sv: "Er kontakt hos oss är en människa, inte en kö. Vi hör av oss när agenterna behöver ett beslut, och innan er gratisperiod tar slut.",
    en: "Your contact with us is a person, not a queue. We get in touch when the agents need a decision, and before your free period ends."
  },
  namn: { sv: "Namn", en: "Name" },
  namnHint: { sv: "Den hos er som äger frågan om agenterna.", en: "The person at your company who owns the agents." },
  roll: { sv: "Roll", en: "Role" },
  rollHint: { sv: "Till exempel VD, marknadschef eller kontorsansvarig.", en: "For example CEO, marketing manager or office manager." },
  rollExempel: { sv: "VD", en: "CEO" },
  epost: { sv: "E-post", en: "Email" },
  epostHint: { sv: "Hit går besked som rör kontot. Aldrig reklam.", en: "Account notices go here. Never advertising." },
  epostExempel: { sv: "kim@exempelbolaget.se", en: "kim@examplecompany.com" },
  telefon: { sv: "Telefon", en: "Phone" },
  telefonHint: { sv: "Om något brådskar ringer vi hellre än mejlar.", en: "If something is urgent we would rather call than email." },
  intro3: {
    sv: "Iris, leadsagenten, letar bolag inom de här ramarna. Allt är valfritt och går att ändra när som helst. Tomt betyder att Iris inte filtrerar på det. Utan leadsagenten i paketet används det inte.",
    en: "Iris, the leads agent, looks for companies within these limits. Everything is optional and can be changed at any time. Empty means Iris does not filter on it. Without the leads agent in your plan, none of this is used."
  },
  branscher: { sv: "Branscher att söka i", en: "Industries to search" },
  branscherHint: { sv: "Skilj med komma. Tomt betyder alla branscher.", en: "Separate with commas. Empty means all industries." },
  branscherExempel: { sv: "Bygg, Fastighetsförvaltning", en: "Construction, Property management" },
  orter: { sv: "Orter och områden", en: "Towns and areas" },
  orterHint: { sv: "Skilj med komma. Tomt betyder hela Sverige.", en: "Separate with commas. Empty means all of Sweden." },
  orterExempel: { sv: "Exempelstad, Exempelby", en: "Exampletown, Examplevillage" },
  anstMin: { sv: "Anställda, minst", en: "Employees, at least" },
  anstMinHint: { sv: "Tomt betyder ingen nedre gräns.", en: "Empty means no lower limit." },
  anstMax: { sv: "Anställda, högst", en: "Employees, at most" },
  anstMaxHint: { sv: "Tomt betyder ingen övre gräns.", en: "Empty means no upper limit." },
  roller: { sv: "Roller att nå", en: "Roles to reach" },
  rollerHint: { sv: "Vem mejlet ska till. Skilj med komma.", en: "Who the email should go to. Separate with commas." },
  undvik: { sv: "Undvik", en: "Avoid" },
  undvikHint: { sv: "Branscher eller bolag Iris ska hoppa över. Skilj med komma.", en: "Industries or companies Iris should skip. Separate with commas." },
  undvikExempel: { sv: "Offentlig sektor, Konkurrent AB", en: "Public sector, Competitor AB" },
  fokus: { sv: "Särskilt fokus", en: "Particular focus" },
  fokusHint: {
    sv: "En nisch, ett segment ni vill åt, eller något Iris ska veta om vilka som brukar köpa.",
    en: "A niche, a segment you want to reach, or something Iris should know about who tends to buy."
  },
  erbjudanden: { sv: "Erbjudandet i utskicken", en: "The offer in the emails" },
  erbjudandenHint: {
    sv: "Det Iris ska erbjuda bolagen: vad de får, vad det kostar och hur de går vidare. Har ni flera, skriv ett per stycke med en tom rad emellan, så testar Iris dem mot varandra. Ni ändrar dem senare under Leads, Erbjudanden.",
    en: "What Iris should offer the companies: what they get, what it costs and how they take the next step. If you have several, write one per paragraph with a blank line in between, and Iris tests them against each other. You change them later under Leads, Offers."
  },
  introTon: {
    sv: "Båda agenterna skriver efter de här reglerna, i utskick och i svar. Texten är ett utkast: skriv om den så att den låter som ni.",
    en: "Both agents write by these rules, in emails and in replies. The text is a draft: rewrite it until it sounds like you."
  },
  rost: { sv: "Röst och tonläge", en: "Voice and tone" },
  rostHint: {
    sv: "Går att ändra senare under Inställningar. Töms fältet gäller utkastet.",
    en: "You can change it later under Settings. If you clear the field, the draft applies."
  },
  intro4: {
    sv: "Alla paket börjar med två månader gratis, utan betalningsuppgifter nu. Byta paket går när som helst under Inställningar, Plan.",
    en: "Every plan starts with two months free, and no payment details now. You can change plan at any time under Settings, Plan."
  },
  paket: { sv: "Paket", en: "Plan" },
  popularast: { sv: "Populärast", en: "Most popular" },
  osakra: { sv: "Osäkra?", en: "Not sure?" },
  utforska: { sv: "Utforska agenterna i demon", en: "Explore the agents in the demo" },
  nyFlik: { sv: "(öppnas i en ny flik)", en: "(opens in a new tab)" },
  gratisRubrik: { sv: "Testa gratis i 2 månader", en: "Try free for 2 months" },
  gratisText: {
    sv: "Gratisperioden börjar direkt och löper i två kalendermånader. Ingen bindningstid, inget kort. Vi hör av oss i god tid innan perioden tar slut, och att sluta kostar ingenting.",
    en: "The free period starts right away and runs for two calendar months. No minimum term and no card. We get in touch well before the period ends, and stopping costs nothing."
  },
  villkor: {
    sv: "Jag godkänner användarvillkoren och har tagit del av informationen om distansavtalslagen och ångerrätt.",
    en: "I accept the terms of service and have read the information about the Distance Contracts Act and the right of withdrawal."
  },
  notiser: { sv: "Notiser", en: "Notifications" },
  jaMejla: { sv: "Ja, mejla mig", en: "Yes, email me" },
  notiserText: {
    sv: "När ett nytt lead landar eller när kundtjänstagenten lämnar över ett ärende till en människa. Inget annat.",
    en: "When a new lead arrives or when the support agent hands a case over to a human. Nothing else."
  },
  oppnaMed: { sv: "Öppna arbetsytan med", en: "Open workspace with" },
  laggerUpp: { sv: "Lägger upp er arbetsyta", en: "Setting up your workspace" },
  laggerUppText: {
    sv: "Vi sparar uppgifterna och ställer in agenterna. Det brukar gå på under en halv minut. Stäng inte fliken.",
    en: "We are saving your details and setting up the agents. It usually takes less than half a minute. Keep this tab open."
  },
  ingetSkickas: {
    sv: "Inget skickas till någon mottagare av det här. Agenterna läser er sajt och förbereder underlag. Utskick kräver att ni själva slår på det, och de tre första granskas alltid av en människa.",
    en: "Nothing is sent to anyone by this. The agents read your site and prepare material. Sending requires you to switch it on yourselves, and the first three are always reviewed by a human."
  },
  villkorNav: { sv: "Villkor och juridisk information", en: "Terms and legal information" },
  lankVillkor: { sv: "Användarvillkor", en: "Terms of service" },
  lankAngerratt: { sv: "Distansavtal och ångerrätt", en: "Distance contracts and withdrawal" },
  lankPolicy: { sv: "Integritetspolicy", en: "Privacy policy" },
  lankCookies: { sv: "Cookies", en: "Cookies" }
} satisfies Record<string, Tvasprakig>;

export function Onboarding({
  tema,
  spara,
  loggaUt,
  epost,
  namn,
  standardMalgrupp,
  standardRost,
  demo = "/demo",
  startsida = "/",
  start
}: Readonly<{
  tema: Tema;
  /** `saveBusinessContext`. Lyckas den skickar servern vidare; ett fel visas ordagrant. */
  spara: (svar: Onboardingsvar) => Promise<{ success: boolean; error?: string }>;
  loggaUt: () => Promise<void> | void;
  /** Kontots adress och namn, som förifyller kontaktpersonen (SK-114). */
  epost?: string | null;
  namn?: string | null;
  /** Målgruppens förifyllning ur lib/snajp/standard.ts (server-only, därför en prop). */
  standardMalgrupp: { roller: string[]; anstallda: [number, number] };
  /** Röstdokumentets utkast ur samma fil (SK-116). */
  standardRost: string;
  demo?: string;
  startsida?: string;
  start?: Onboardingsstart;
}>) {
  const { text } = useLocale();
  const forstaSteg = Math.min(Math.max(start?.steg ?? 0, 0), SISTA_STEGET);
  const [steg, setSteg] = useState(forstaSteg);
  const [v, setV] = useState<Onboardingvarden>(() => ({
    ...startvarden({ epost, namn, roller: standardMalgrupp.roller, anstallda: standardMalgrupp.anstallda, rost: standardRost }),
    ...start?.varden
  }));
  const [faltfel, setFaltfel] = useState<Partial<Record<Onboardingfalt, Tvasprakig>>>({});
  const [fel, setFel] = useState<Tvasprakig | null>(start?.fel ?? null);
  const [pagar, startTransition] = useTransition();
  const [loggarUt, startUtloggning] = useTransition();
  const upptagen = pagar || Boolean(start?.upptagen);
  const yta = useRef<HTMLDivElement>(null);

  // Startläget med fel visar dem som efter ett tryck på Fortsätt.
  const visaStartfel = useRef(Boolean(start?.faltfel));
  useEffect(() => {
    if (!visaStartfel.current) return;
    visaStartfel.current = false;
    setFaltfel(valideraSteg(forstaSteg, v));
  }, [forstaSteg, v]);

  /** Sätter ett värde och släcker fältets fel och serverns besked i samma tag. */
  function satt<K extends keyof Onboardingvarden>(nyckel: K, varde: Onboardingvarden[K], falt?: Onboardingfalt) {
    setV((nu) => ({ ...nu, [nyckel]: varde }));
    setFel(null);
    const kalla = falt ?? (nyckel as Onboardingfalt);
    setFaltfel((nu) => {
      if (!nu[kalla]) return nu;
      const { [kalla]: _borta, ...kvar } = nu;
      return kvar;
    });
  }

  function satFaltfel(falt: Onboardingfalt, varde: Tvasprakig | null) {
    setFaltfel((nu) => {
      const { [falt]: _borta, ...kvar } = nu;
      return varde ? { ...kvar, [falt]: varde } : kvar;
    });
  }

  /** Sant när steget håller. Annars står felen vid fälten och det första får fokus (SK-111). */
  function haller(index: number): boolean {
    const nya = valideraSteg(index, v);
    setFaltfel(nya);
    setFel(null);
    const forsta = FALTORDNING.find((f) => nya[f]);
    if (forsta) {
      // Mitt i skärmen, inte i överkanten: annars klipps fältets etikett.
      const mal = yta.current?.querySelector<HTMLElement>(`[data-falt="${forsta}"] input, [data-falt="${forsta}"] textarea`);
      mal?.focus({ preventScroll: true });
      mal?.scrollIntoView({ block: "center" });
    }
    return !forsta;
  }

  function gaTill(index: number) {
    setFaltfel({});
    setFel(null);
    setSteg(index);
    window.scrollTo({ top: 0 });
  }

  function skickaIn() {
    if (upptagen || !haller(SISTA_STEGET)) return;
    startTransition(async () => {
      const svar = await spara(inskickning(v));
      if (!svar.success) setFel(svar.error ? { sv: svar.error, en: svar.error } : ONBOARDINGTEXT.felSpara);
    });
  }

  const status = (falt: Onboardingfalt) => (faltfel[falt] ? { type: "error" as const, message: text(faltfel[falt]!) } : undefined);
  const valtPaket = PAKET.find((p) => p.id === v.paket);

  /** Ett fält i ett rutnät. `under` är förklaringen under fältet, för två fält i bredd. */
  const falt = (id: string, barn: React.ReactNode, mer?: { hel?: boolean; under?: Tvasprakig; onBlur?: () => void }) => (
    <div data-falt={id} onBlur={mer?.onBlur} className={`flex flex-col gap-1.5 ${mer?.hel ? "sm:col-span-2" : ""}`}>
      {barn}
      {mer?.under ? (
        <Text type="supporting" color="secondary">
          {text(mer.under)}
        </Text>
      ) : null}
    </div>
  );

  const rutnat = (barn: React.ReactNode) => <div className="grid grid-cols-1 gap-x-5 gap-y-5 sm:grid-cols-2">{barn}</div>;

  const stegen: React.ReactNode[] = [
    // Steg 1: företaget (SK-112).
    rutnat(
      <>
        {falt(
          "foretag",
          <TextInput label={text(T.foretag)} value={v.foretag} onChange={(x) => satt("foretag", x)} placeholder="Exempelbolaget AB" autoComplete="organization" width="100%" status={status("foretag")} />,
          { under: T.foretagHint }
        )}
        {falt(
          "webbplats",
          // Text och inte type="url": webbläsarens kontroll nekar "exempel.se", som servern godtar.
          <TextInput
            label={text(T.webbplats)}
            value={v.webbplats}
            onChange={(x) => satt("webbplats", x)}
            placeholder="exempelbolaget.se"
            inputMode="url"
            autoComplete="url"
            autoCapitalize="none"
            width="100%"
            status={status("webbplats")}
          />,
          {
            under: T.webbplatsHint,
            onBlur: () => {
              if (!v.webbplats.trim()) return;
              if (arWebbadress(v.webbplats)) satt("webbplats", medProtokoll(v.webbplats));
              else satFaltfel("webbplats", ONBOARDINGTEXT.felWebbadress);
            }
          }
        )}
        {falt(
          "orgnr",
          <TextInput
            label={text(T.orgnr)}
            value={v.orgnr}
            onChange={(x) => satt("orgnr", x)}
            placeholder="556824-9022"
            inputMode="numeric"
            autoComplete="off"
            width="100%"
            isDisabled={v.testkund}
            disabledMessage={text(T.orgnrAv)}
            status={v.testkund ? undefined : status("orgnr")}
          />,
          {
            under: T.orgnrHint,
            onBlur: () => {
              if (v.testkund) return;
              const { varde, fel: orgfel } = orgnrVidBlur(v.orgnr);
              if (varde !== v.orgnr) setV((nu) => ({ ...nu, orgnr: varde }));
              satFaltfel("orgnr", orgfel);
            }
          }
        )}
        <div className="flex items-start sm:pt-7">
          <CheckboxInput
            label={text(T.testarbetsyta)}
            description={text(T.testarbetsytaText)}
            value={v.testkund}
            onChange={(pa) => {
              setV((nu) => ({ ...nu, testkund: pa }));
              if (pa) for (const f of ["orgnr", "faktGata", "faktPostnr", "faktOrt"] as const) satFaltfel(f, null);
            }}
          />
        </div>
        {falt(
          "produkt",
          <TextArea
            label={text(T.produkt)}
            description={text(T.produktHint)}
            value={v.produkt}
            onChange={(x) => satt("produkt", x)}
            rows={2}
            width="100%"
            placeholder={text({ sv: "Utbildning i första hjälpen för arbetsplatser", en: "First aid training for workplaces" })}
            status={status("produkt")}
          />,
          { hel: true }
        )}
        {/* Faktureringsadressen döljs för en testarbetsyta: inget bolag, ingen faktura. */}
        {v.testkund ? null : (
          <>
            {falt(
              "faktGata",
              <TextInput
                label={text(T.faktura)}
                description={text(T.fakturaHint)}
                value={v.faktGata}
                onChange={(x) => satt("faktGata", x)}
                placeholder="Exempelgatan 1"
                autoComplete="street-address"
                width="100%"
                status={status("faktGata")}
              />,
              { hel: true }
            )}
            {falt(
              "faktPostnr",
              <TextInput
                label={text(T.postnummer)}
                value={v.faktPostnr}
                onChange={(x) => satt("faktPostnr", x)}
                placeholder="111 22"
                inputMode="numeric"
                autoComplete="postal-code"
                width="100%"
                status={status("faktPostnr")}
              />,
              { onBlur: () => setV((nu) => ({ ...nu, faktPostnr: formateraPostnummer(nu.faktPostnr) })) }
            )}
            {falt(
              "faktOrt",
              <TextInput label={text(T.ort)} value={v.faktOrt} onChange={(x) => satt("faktOrt", x)} placeholder="Exempelstad" autoComplete="address-level2" width="100%" status={status("faktOrt")} />
            )}
          </>
        )}
      </>
    ),

    // Steg 2: branschen (SK-113). Valet går inte vidare av sig självt.
    <div key="bransch" data-falt="bransch" className="crm-konto-bransch">
      <RadioList label={text(T.bransch)} isLabelHidden value={v.bransch} onChange={(x) => satt("bransch", x)} status={status("bransch")} width="100%">
        {branschval().map((b) => (
          <RadioListItem key={b.varde} value={b.varde} label={text(b.etikett)} />
        ))}
      </RadioList>
    </div>,

    // Steg 3: kontaktpersonen (SK-114).
    rutnat(
      <>
        {falt(
          "kontaktNamn",
          <TextInput label={text(T.namn)} value={v.kontaktNamn} onChange={(x) => satt("kontaktNamn", x)} placeholder="Kim Exempel" autoComplete="name" width="100%" status={status("kontaktNamn")} />,
          { under: T.namnHint }
        )}
        {falt(
          "kontaktRoll",
          <TextInput label={text(T.roll)} isOptional value={v.kontaktRoll} onChange={(x) => satt("kontaktRoll", x)} placeholder={text(T.rollExempel)} autoComplete="organization-title" width="100%" />,
          { under: T.rollHint }
        )}
        {falt(
          "kontaktMejl",
          <TextInput
            label={text(T.epost)}
            type="email"
            value={v.kontaktMejl}
            onChange={(x) => satt("kontaktMejl", x)}
            placeholder={text(T.epostExempel)}
            autoComplete="email"
            autoCapitalize="none"
            width="100%"
            status={status("kontaktMejl")}
          />,
          { under: T.epostHint }
        )}
        {falt(
          "kontaktTelefon",
          <TextInput label={text(T.telefon)} isOptional type="tel" value={v.kontaktTelefon} onChange={(x) => satt("kontaktTelefon", x)} placeholder="070-174 06 00" autoComplete="tel" width="100%" />,
          { under: T.telefonHint }
        )}
      </>
    ),

    // Steg 4: målgruppen för Iris (SK-115). Allt valfritt.
    <div key="malgrupp" className="flex flex-col gap-5">
      {rutnat(
        <>
          {falt("branscher", <TextInput label={text(T.branscher)} value={v.branscher} onChange={(x) => satt("branscher", x)} placeholder={text(T.branscherExempel)} width="100%" />, {
            under: T.branscherHint
          })}
          {falt("orter", <TextInput label={text(T.orter)} value={v.orter} onChange={(x) => satt("orter", x)} placeholder={text(T.orterExempel)} width="100%" />, { under: T.orterHint })}
        </>
      )}
      {/* Antalen står två i bredd också på telefon (SK-184). */}
      <div className="grid grid-cols-2 gap-x-3 gap-y-5 sm:gap-x-5">
        {falt(
          "anstMin",
          <TextInput label={text(T.anstMin)} value={v.anstMin} onChange={(x) => satt("anstMin", x)} placeholder={String(standardMalgrupp.anstallda[0])} inputMode="numeric" autoComplete="off" width="100%" status={status("anstMin")} />,
          { under: T.anstMinHint }
        )}
        {falt(
          "anstMax",
          <TextInput label={text(T.anstMax)} value={v.anstMax} onChange={(x) => satt("anstMax", x)} placeholder={String(standardMalgrupp.anstallda[1])} inputMode="numeric" autoComplete="off" width="100%" status={status("anstMax")} />,
          { under: T.anstMaxHint }
        )}
      </div>
      {falt("roller", <TextInput label={text(T.roller)} description={text(T.rollerHint)} value={v.roller} onChange={(x) => satt("roller", x)} width="100%" />)}
      {falt("undvik", <TextInput label={text(T.undvik)} description={text(T.undvikHint)} value={v.undvik} onChange={(x) => satt("undvik", x)} placeholder={text(T.undvikExempel)} width="100%" />)}
      {falt("fokus", <TextArea label={text(T.fokus)} description={text(T.fokusHint)} value={v.fokus} onChange={(x) => satt("fokus", x)} rows={3} width="100%" />)}
      {falt("erbjudanden", <TextArea label={text(T.erbjudanden)} description={text(T.erbjudandenHint)} value={v.erbjudanden} onChange={(x) => satt("erbjudanden", x)} rows={4} width="100%" />)}
    </div>,

    // Steg 5: röst och ton (SK-116).
    falt(
      "rost",
      <TextArea
        label={text(T.rost)}
        description={text(T.rostHint)}
        value={v.rost}
        onChange={(x) => satt("rost", x.slice(0, ROST_TAK))}
        maxLength={ROST_TAK}
        rows={8}
        width="100%"
        placeholder={standardRost.split("\n")[0] ?? ""}
      />
    ),

    // Steg 6: paket, villkor och notiser (SK-117).
    <div key="paket" className="flex flex-col gap-5">
      <RadioList label={text(T.paket)} value={v.paket} onChange={(x) => satt("paket", x as PaketId)} isDisabled={upptagen}>
        {PAKET.map((p) => (
          <RadioListItem
            key={p.id}
            value={p.id}
            align="first-line"
            // Inget belopp: priset sätts per kund och står i avtalet (Antons beslut 2026-11-29).
            label={<span className="font-semibold">{p.namn}</span>}
            endContent={p.populärast ? <Badge variant="yellow" label={text(T.popularast)} /> : undefined}
            description={
              <span className="flex flex-col gap-2">
                <span>{text(p.beskrivning)}</span>
                {v.paket === p.id ? (
                  <span className="flex flex-wrap gap-x-4 gap-y-1">
                    {p.ingar.map((rad) => (
                      <span key={rad.sv} className="inline-flex items-center gap-1.5 text-[0.8125rem] text-ink-muted">
                        <Icon icon={Check} size="sm" color="success" />
                        {text(rad)}
                      </span>
                    ))}
                  </span>
                ) : null}
              </span>
            }
          />
        ))}
      </RadioList>
      <Text type="supporting" color="secondary">
        {text(T.osakra)}{" "}
        <Link href={demo} isExternalLink newTabLabel={text(T.nyFlik)} type="inherit">
          {text(T.utforska)}
        </Link>
      </Text>

      {/* Den enda framhävda rutan på sidan: gratisperioden och villkoren. Okryssad från början. */}
      <Card variant="yellow" padding={5}>
        <div data-falt="villkor" className="flex flex-col gap-3">
          <Text as="h3" weight="semibold">
            {text(T.gratisRubrik)}
          </Text>
          <Text color="secondary">{text(T.gratisText)}</Text>
          <CheckboxInput
            label={text(T.villkor)}
            value={v.villkor}
            onChange={(pa) => satt("villkor", pa)}
            isDisabled={upptagen}
            status={faltfel.villkor ? { type: "error", message: text(faltfel.villkor) } : undefined}
          />
          <span className="flex flex-wrap gap-x-5 gap-y-1 text-[0.875rem]">
            <Link href="/villkor" isExternalLink newTabLabel={text(T.nyFlik)} type="inherit">
              {text(T.lankVillkor)}
            </Link>
            <Link href="/angerratt" isExternalLink newTabLabel={text(T.nyFlik)} type="inherit">
              {text(T.lankAngerratt)}
            </Link>
          </span>
        </div>
      </Card>

      <Card padding={5} className="crm-kort">
        <div className="flex flex-col gap-3">
          <Text as="h3" weight="semibold">
            {text(T.notiser)}
          </Text>
          <CheckboxInput label={text(T.jaMejla)} description={text(T.notiserText)} value={v.notiser} onChange={(pa) => satt("notiser", pa)} isDisabled={upptagen} />
        </div>
      </Card>

      {/* Väntan medan arbetsytan läggs upp (SK-118): tio till femton sekunder, så en snurra i knappen räcker inte. */}
      {upptagen ? (
        <Card padding={5} variant="muted">
          <div className="flex items-start gap-3">
            <Loader2 className="mt-0.5 h-5 w-5 shrink-0 animate-spin text-warning" aria-hidden />
            <div className="flex flex-col gap-1">
              <Text weight="semibold">{text(T.laggerUpp)}</Text>
              <Text color="secondary">{text(T.laggerUppText)}</Text>
            </div>
          </div>
        </Card>
      ) : null}

      <Text type="supporting" color="secondary">
        {text(T.ingetSkickas)}
      </Text>
    </div>
  ];

  const intro = [T.intro0, T.intro1, T.intro2, T.intro3, T.introTon, T.intro4][steg];

  return (
    <KontoRam
      tema={tema}
      bredd="bred"
      startsida={startsida}
      hoger={
        <Button
          variant="ghost"
          label={text(loggarUt ? T.loggarUt : T.loggaUt)}
          icon={<Icon icon={LogOut} size="sm" />}
          isLoading={loggarUt}
          isDisabled={upptagen}
          onClick={() => startUtloggning(async () => void (await loggaUt()))}
        />
      }
    >
      <div className="flex flex-col gap-6">
        <div className="flex flex-col gap-2">
          <Heading level={1}>{text(T.sidrubrik)}</Heading>
          <Text color="secondary">{text(T.sidtext)}</Text>
        </div>

        <div ref={yta}>
          <Stegguide
            som="sida"
            titel={text(T.guiden)}
            steg={STEGEN.map((s) => text(s.namn))}
            aktivt={steg}
            onSteg={gaTill}
            validera={haller}
            utanAvbryt
            upptagen={upptagen}
            handling={
              steg === SISTA_STEGET
                ? {
                    label: `${text(T.oppnaMed)} ${valtPaket?.namn ?? ""}`.trim(),
                    onClick: skickaIn,
                    isLoading: upptagen
                  }
                : undefined
            }
            stang={() => {}}
          >
            <Stegrubrik rubrik={text(STEGEN[steg].rubrik)} rad={text(intro)} />
            {stegen[steg]}
            {/* Serverns besked, ordagrant, i en region som finns hela tiden. Det ifyllda står kvar. */}
            <p role="status" className={fel ? "break-words text-[0.9375rem] font-medium text-danger" : "sr-only"}>
              {fel ? text(fel) : ""}
            </p>
          </Stegguide>
        </div>

        {/* Villkorslänkarna på samma plats i varje steg (SK-119), i ny flik så att det ifyllda står kvar. */}
        <nav aria-label={text(T.villkorNav)} className="flex flex-wrap gap-x-6 gap-y-2 border-t border-ink/[0.08] pt-4 text-[0.875rem]">
          {(
            [
              ["/villkor", T.lankVillkor],
              ["/angerratt", T.lankAngerratt],
              ["/integritetspolicy", T.lankPolicy],
              ["/cookies", T.lankCookies]
            ] as const
          ).map(([href, etikett]) => (
            <Link key={href} href={href} isExternalLink newTabLabel={text(T.nyFlik)} type="inherit">
              {text(etikett)}
            </Link>
          ))}
        </nav>
      </div>
    </KontoRam>
  );
}
