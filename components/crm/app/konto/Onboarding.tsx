"use client";

import { useRef, useState, useTransition } from "react";
import { unstable_rethrow, useSearchParams } from "next/navigation";
import { Check, LogOut } from "lucide-react";
import { Badge } from "@astryxdesign/core/Badge";
import { Banner } from "@astryxdesign/core/Banner";
import { Button } from "@astryxdesign/core/Button";
import { Card } from "@astryxdesign/core/Card";
import { CheckboxInput } from "@astryxdesign/core/CheckboxInput";
import { Icon } from "@astryxdesign/core/Icon";
import { Link } from "@astryxdesign/core/Link";
import { RadioList, RadioListItem } from "@astryxdesign/core/RadioList";
import { Spinner } from "@astryxdesign/core/Spinner";
import { Text } from "@astryxdesign/core/Text";
import { TextArea } from "@astryxdesign/core/TextArea";
import { TextInput } from "@astryxdesign/core/TextInput";
import { Stegrubrik } from "@/components/crm/app/Importguide";
import { Stegguide } from "@/components/crm/app/Stegguide";
import { Beskedsregion, Kontorubrik, fokuseraForsta, medAtgardsfel } from "@/components/crm/app/konto/delar";
import { Kontoram } from "@/components/crm/app/konto/Kontoram";
import { BRANSCHER, type Bransch } from "@/lib/bransch";
import { ATGARDSFEL } from "@/lib/crm/inloggning";
import {
  BOLAGSFALT,
  EXEMPEL_ORGNR,
  EXEMPEL_POSTNUMMER,
  ONBOARDINGSTEG,
  STEG,
  VILLKORSSATS,
  arWebbadress,
  formateraPostnummer,
  medProtokoll,
  onboardingfel,
  orgnrFaltfel,
  tillInskickning,
  tomtUtkast,
  valideraSteg,
  type Faltnamn,
  type Paketval,
  type Text as Tvasprakig,
  type Utkast
} from "@/lib/crm/onboarding";
import { VAG_PARAM, lasVag } from "@/lib/crm/registrering";
import { useLocale, type Localized } from "@/lib/i18n";
import { formateraOrgnr } from "@/lib/orgnr";
import { PAKET } from "@/lib/pricing";
import type { signOut } from "@/lib/actions/auth";
import type { saveBusinessContext } from "@/lib/actions/onboarding";
import type { Tema } from "@/lib/tema";

/**
 * INTE INKOPPLAD (2026-12-03). Ingen riktig sida använder den här komponenten; den
 * visas bara i förhandsvisningen (app/forhandsvisning/crm-konto/onboarding). Anton
 * sade nej till onboardingen i ny form, med orden: "Behåll det befintliga, rena
 * onboardingflödets utseende och lägg ändringarna om testkontot där istället för att
 * göra om det helt". `/onboarding` visar därför dagens guide
 * (components/auth/OnboardingWizard.tsx), där valet mellan provperioden och
 * testläget nu ligger.
 *
 * Onboardingen i CRM:ets form (steg 5.17, SK-046, SK-110 till SK-127, SK-184,
 * SU-191, SU-192). Facit för beteendet: components/auth/OnboardingWizard.tsx och
 * app/onboarding/page.tsx; formen är ny (Kontoram och `Stegguide` som sida) och
 * dagens sida rörs inte.
 *
 * Dagens sex steg: Företaget, Bransch, Kontaktperson, Målgrupp, Röst och ton,
 * Paket. Framsteget går att klicka tillbaka i, aldrig framåt, och inte medan
 * arbetsytan läggs upp. Alla fel i ett steg visas på en gång vid sina fält och det
 * första får fokus. Inget skickas förrän sista knappen, och inget sparas lokalt.
 *
 * Paketsteget visar inga belopp (Antons beslut 2026-11-29: priset sätts per kund
 * och står i avtalet; faktureringen är manuell) och säger det dagens säger om
 * provperioden: två månader gratis, utan betalningsuppgifter (handoffen 2026-11-30
 * § 2.4). Villkoren kryssas av användaren själv; rutan är aldrig förkryssad.
 *
 * ## Åtgärderna är props, med dagens signaturer
 *
 * `skickaIn` = `saveBusinessContext` (lib/actions/onboarding.ts), som i ett anrop
 * sparar affärskontexten, sätter paketet, kopplar arbetsytan till sin backend
 * (SU-192), startar webbplatsskanningen (SU-191) och skickar vidare
 * (`redirect` till `/dashboard`). `loggaUt` = `signOut`, och
 * `oppna(url)` öppnar adressen den svarar med (i appen `oppnaEfterIdentitetsbyte`).
 * Komponenten importerar ingen serveråtgärd. Kastar `skickaIn` (nätet, en felsida)
 * står `ATGARDSFEL` vid knappen och allt ifyllt står kvar; serverns omdirigering
 * efter en lyckad sparning kastas vidare till routern (`medAtgardsfel`).
 *
 * `forhandsvisning` sätts BARA av förhandsvisningen: ramen märks som förhandsvisning.
 *
 * Första steget har valet Starta provperioden eller Testa först (steg 7 C), som
 * ersatte kryssrutan Testarbetsyta och styr samma fält (`testkund`). Valet kan
 * förifyllas med `?vag=testa` eller `?vag=provperiod` (lib/crm/registrering.ts).
 */

/** Exakt dagens signaturer (`saveBusinessContext`, `signOut`). */
export type Skickaatgard = typeof saveBusinessContext;
export type Utloggning = typeof signOut;

const BRANSCH_ETIKETT: Record<Bransch, Localized> = {
  "Bygg & hantverk": { sv: "Bygg & hantverk", en: "Construction & trades" },
  "Industri & tillverkning": { sv: "Industri & tillverkning", en: "Industry & manufacturing" },
  "IT & mjukvara": { sv: "IT & mjukvara", en: "IT & software" },
  "E-handel & detaljhandel": { sv: "E-handel & detaljhandel", en: "E-commerce & retail" },
  Utbildning: { sv: "Utbildning", en: "Education" },
  "Vård & omsorg": { sv: "Vård & omsorg", en: "Health & social care" },
  "Hotell & restaurang": { sv: "Hotell & restaurang", en: "Hotels & restaurants" },
  "Transport & logistik": { sv: "Transport & logistik", en: "Transport & logistics" },
  Fastighet: { sv: "Fastighet", en: "Real estate" },
  "Ekonomi & juridik": { sv: "Ekonomi & juridik", en: "Finance & legal" },
  "Marknadsföring & media": { sv: "Marknadsföring & media", en: "Marketing & media" },
  Konsulttjänster: { sv: "Konsulttjänster", en: "Consulting" },
  "Offentlig sektor & föreningar": { sv: "Offentlig sektor & föreningar", en: "Public sector & associations" },
  Annat: { sv: "Annat", en: "Other" }
};

const INTRO: Record<(typeof STEG)[number], Localized> = {
  foretag: {
    sv: "Agenterna läser er webbplats och lär sig resten själva: hur ni beskriver er, vad ni säljer och vilka ord er bransch använder.",
    en: "The agents read your website and learn the rest on their own: how you describe yourselves, what you sell and which words your industry uses."
  },
  bransch: {
    sv: "Branschen ger agenterna rätt ordförråd från första dagen. En offert i bygg låter inte som en i vården.",
    en: "The industry gives the agents the right vocabulary from day one. A quote in construction does not sound like one in healthcare."
  },
  kontakt: {
    sv: "Er kontakt hos oss är en människa, inte en kö. Vi hör av oss när agenterna behöver ett beslut, och innan er gratisperiod tar slut.",
    en: "Your contact with us is a person, not a queue. We get in touch when the agents need a decision, and before your free period ends."
  },
  malgrupp: {
    sv: "Iris, leadsagenten, letar bolag inom de här ramarna. Allt är valfritt och går att ändra när som helst. Tomt betyder att Iris inte filtrerar på det. Utan leadsagenten i paketet används det inte.",
    en: "Iris, the leads agent, looks for companies within these limits. Everything is optional and can be changed at any time. Empty means Iris does not filter on it. Without the leads agent in your plan, none of this is used."
  },
  rost: {
    sv: "Båda agenterna skriver efter de här reglerna, i utskick och i svar. Texten är ett utkast: skriv om den så att den låter som ni.",
    en: "Both agents write by these rules, in emails and in replies. The text is a draft: rewrite it until it sounds like you."
  },
  paket: {
    sv: "Alla paket börjar med två månader gratis, utan betalningsuppgifter nu. Byta paket går när som helst under Inställningar › Plan.",
    en: "Every plan starts with two months free, and no payment details now. You can change plan at any time under Settings › Plan."
  }
};

/**
 * Valet i första steget (steg 7 C, Antons beställning 2026-12-03): två jämbördiga vägar
 * som styr fältet `testkund`. Provperioden är förvald.
 */
const VAGVAL: { varde: "provperiod" | "testa"; namn: Localized; rad: Localized }[] = [
  {
    varde: "provperiod",
    namn: { sv: "Starta provperioden", en: "Start the trial" },
    rad: {
      sv: "Alla funktioner i två månader utan kostnad, med mejl, egna kopplingar och riktiga utskick från er adress. Kräver organisationsnummer och faktureringsadress.",
      en: "All features for two months at no cost, with email, your own connections and real send-outs from your address. Requires an organisation number and a billing address."
    }
  },
  {
    varde: "testa",
    namn: { sv: "Testa först", en: "Try first" },
    rad: {
      sv: "Pröva agenten med 10 körningar/supportärenden per dygn, utan utskick eller kopplingar. Provperioden går att starta senare utan att något går förlorat.",
      en: "Try the agent with 10 runs/support cases per day, without send-outs or connections. You can start the trial later without losing anything."
    }
  }
];

/** Villkorsraden under bladet på varje steg (SK-119), i ny flik så att det ifyllda står kvar. */
const VILLKORSLANKAR: { href: string; text: Localized }[] = [
  { href: "/villkor", text: { sv: "Användarvillkor", en: "Terms of service" } },
  { href: "/angerratt", text: { sv: "Distansavtal & ångerrätt", en: "Distance contracts & withdrawal" } },
  { href: "/integritetspolicy", text: { sv: "Integritetspolicy", en: "Privacy policy" } },
  { href: "/cookies", text: { sv: "Cookies", en: "Cookies" } }
];

export function Onboarding({
  tema,
  epost,
  namn,
  standardMalgrupp,
  standardRost,
  skickaIn,
  loggaUt,
  oppna,
  demo = "/demo",
  forhandsvisning = false
}: Readonly<{
  tema: Tema;
  /** Kontots adress och namn (sessionen), förifyller kontaktpersonen (SK-046). */
  epost?: string | null;
  namn?: string | null;
  /** Förifyllningen ur lib/snajp/standard.ts (server-only, därför en prop), som i dag. */
  standardMalgrupp: { roller: string[]; anstallda: [number, number] };
  standardRost: string;
  skickaIn: Skickaatgard;
  loggaUt: Utloggning;
  oppna: (url: string) => void;
  /** Länken Utforska agenterna i demon (ny flik). */
  demo?: string;
  /** Bara förhandsvisningen: märkningen överst. */
  forhandsvisning?: boolean;
}>) {
  const { text } = useLocale();
  // Valet ur registreringen (`?vag=testa`, lib/crm/registrering.ts). Utan val är provperioden förvald.
  const vag = lasVag(useSearchParams()?.get(VAG_PARAM));
  const [steg, setSteg] = useState(0);
  const [u, setU] = useState<Utkast>(() => tomtUtkast({ namn: namn ?? null, epost: epost ?? null, roller: standardMalgrupp.roller, anstallda: standardMalgrupp.anstallda, rost: standardRost, vag }));
  const [faltfel, setFaltfel] = useState<Partial<Record<Faltnamn, Tvasprakig>>>({});
  const [allmant, setAllmant] = useState<Tvasprakig | null>(null);
  const [serverfel, setServerfel] = useState<Tvasprakig | null>(null);
  const [pagar, starta] = useTransition();
  const [loggarUt, setLoggarUt] = useState(false);
  const yta = useRef<HTMLDivElement>(null);

  /** Sätter ett värde och släcker fältets fel i samma tag. */
  function satt<K extends keyof Utkast>(k: K, v: Utkast[K]) {
    setU((x) => ({ ...x, [k]: v }));
    setServerfel(null);
    if (k === "bransch") setAllmant(null);
    setFaltfel((f) => {
      if (!(k in f)) return f;
      const { [k as Faltnamn]: _bort, ...kvar } = f;
      return kvar;
    });
  }

  function satFaltfel(k: Faltnamn, fel: Tvasprakig | null) {
    setFaltfel((nu) => {
      const { [k]: _bort, ...kvar } = nu;
      return fel ? { ...kvar, [k]: fel } : kvar;
    });
  }

  function validera(index: number): boolean {
    const { falt, allmant: a } = valideraSteg(index, u);
    setFaltfel(falt);
    setAllmant(a);
    const nycklar = Object.keys(falt);
    if (nycklar.length) fokuseraForsta(yta.current, nycklar);
    else if (a) fokuseraForsta(yta.current, ["bransch"]);
    return !nycklar.length && !a;
  }

  function oppnaArbetsytan() {
    // Sista steget prövas som de andra: kryssrutan är inte dekor, och servern gör om kontrollen.
    if (!validera(STEG.length - 1)) return;
    setServerfel(null);
    starta(() =>
      medAtgardsfel(async () => {
        const svar = await skickaIn(tillInskickning(u));
        // Lyckas det skickar servern vidare; svarar den ändå lyckat står väntan kvar tills sidan byts.
        if (!svar.success) setServerfel(onboardingfel(svar));
      }, () => setServerfel(ATGARDSFEL))
    );
  }

  async function utloggning() {
    setLoggarUt(true);
    try {
      const { url } = await loggaUt();
      oppna(url);
    } catch (fel) {
      // En omdirigering ur serveråtgärden är ingen misslyckad utloggning.
      unstable_rethrow(fel);
      setLoggarUt(false);
      setServerfel(ATGARDSFEL);
    }
  }

  const fel = (k: Faltnamn) => (faltfel[k] ? { type: "error" as const, message: text(faltfel[k]!) } : undefined);
  const valtPaket = PAKET.find((p) => p.id === u.paket);
  const aktivt = ONBOARDINGSTEG[steg];

  const falt = (k: keyof Utkast, etikett: Localized, mer: Partial<React.ComponentProps<typeof TextInput>> & { hel?: boolean; onLamna?: () => void } = {}) => {
    const { hel, onLamna, ...rest } = mer;
    return (
      <div data-falt={k} className={hel ? "sm:col-span-2" : undefined} onBlur={onLamna}>
        <TextInput
          label={text(etikett)}
          value={String(u[k] ?? "")}
          onChange={(v) => satt(k, v as never)}
          status={fel(k as Faltnamn)}
          isDisabled={pagar}
          width="100%"
          size="lg"
          {...rest}
        />
      </div>
    );
  };
  const textyta = (k: keyof Utkast, etikett: Localized, rader: number, mer: Partial<React.ComponentProps<typeof TextArea>> = {}) => (
    <div data-falt={k} className="sm:col-span-2">
      <TextArea label={text(etikett)} value={String(u[k] ?? "")} onChange={(v) => satt(k, v as never)} rows={rader} isDisabled={pagar} width="100%" size="lg" {...mer} />
    </div>
  );
  const rutnat = (barn: React.ReactNode) => <div className="grid grid-cols-1 gap-x-4 gap-y-5 sm:grid-cols-2">{barn}</div>;

  return (
    <Kontoram
      tema={tema}
      bredd={880}
      forhandsvisning={forhandsvisning}
      topp={
        <Button
          variant="ghost"
          size="md"
          icon={<Icon icon={LogOut} size="sm" />}
          label={text({ sv: "Logga ut", en: "Sign out" })}
          onClick={() => void utloggning()}
          isLoading={loggarUt}
          isDisabled={pagar}
        />
      }
      fot={
        <nav aria-label={text({ sv: "Villkor och juridisk information", en: "Terms and legal information" })} className="flex flex-wrap gap-x-5 gap-y-2">
          {VILLKORSLANKAR.map((l) => (
            <a key={l.href} href={l.href} target="_blank" rel="noopener">
              {text(l.text)}
            </a>
          ))}
        </nav>
      }
    >
      <div ref={yta} className="flex flex-col gap-6">
        <Kontorubrik rubrik={text({ sv: "Lägg upp er arbetsyta", en: "Set up your workspace" })} />
        <Stegguide
          som="sida"
          titel={text({ sv: "Lägg upp er arbetsyta", en: "Set up your workspace" })}
          steg={ONBOARDINGSTEG.map((s) => text(s.namn))}
          aktivt={steg}
          onSteg={(i) => {
            // Framåt bara genom Fortsätt (som prövar steget); tillbaka släcker felen.
            if (i < steg) {
              setFaltfel({});
              setAllmant(null);
            }
            setServerfel(null);
            setSteg(i);
          }}
          validera={validera}
          kanAvbryta={false}
          upptagen={pagar}
          stang={() => undefined}
          handling={
            aktivt.steg === "paket"
              ? {
                  label: valtPaket
                    ? text({ sv: `Öppna arbetsytan med ${valtPaket.namn}`, en: `Open workspace with ${valtPaket.namn}` })
                    : text({ sv: "Öppna arbetsytan", en: "Open the workspace" }),
                  onClick: oppnaArbetsytan,
                  isLoading: pagar
                }
              : undefined
          }
        >
          <Stegrubrik rubrik={text(aktivt.rubrik)} rad={text(INTRO[aktivt.steg])} />

          {aktivt.steg === "foretag"
            ? rutnat(
                <>
                  {falt("foretag", { sv: "Företagets namn", en: "Company name" }, {
                    hel: true,
                    description: text({ sv: "Så heter er arbetsyta, och så står ni som avsändare i sidfoten på utskicken.", en: "This names your workspace, and it is how you appear as sender in the footer of the emails." }),
                    placeholder: text({ sv: "Exempelbolaget AB", en: "Example Company AB" }),
                    autoComplete: "organization"
                  })}
                  {/* Text och inte type="url": webbläsarens kontroll nekar "exempel.se", som servern godtar. */}
                  {falt("webbplats", { sv: "Webbplats", en: "Website" }, {
                    hel: true,
                    description: text({ sv: "Den här läser agenterna. Utan den vet de bara ert namn.", en: "This is what the agents read. Without it they only know your name." }),
                    placeholder: text({ sv: "exempel.se", en: "example.se" }),
                    inputMode: "url",
                    autoComplete: "url",
                    autoCapitalize: "none",
                    onLamna: () => {
                      if (!u.webbplats.trim()) return;
                      if (arWebbadress(u.webbplats)) satt("webbplats", medProtokoll(u.webbplats));
                      else satFaltfel("webbplats", { sv: "Adressen går inte att läsa. Skriv den som exempel.se.", en: "The address cannot be read. Write it as example.se." });
                    }
                  })}
                  <div data-falt="produkt" className="sm:col-span-2">
                    <TextArea
                      label={text({ sv: "Vad ni säljer", en: "What you sell" })}
                      description={text({ sv: "En rad räcker. Agenterna fyller på från sajten.", en: "One line is enough. The agents fill in the rest from the site." })}
                      placeholder={text({ sv: "Utbildning i hjärt-lungräddning och första hjälpen för arbetsplatser", en: "CPR and first aid training for workplaces" })}
                      value={u.produkt}
                      onChange={(v) => satt("produkt", v)}
                      status={fel("produkt")}
                      rows={2}
                      isDisabled={pagar}
                      width="100%"
                      size="lg"
                    />
                  </div>
                  {/*
                   * Valet mellan provperioden och testläget (steg 7 C), i formulärets egen form:
                   * två jämbördiga alternativ som styr `testkund`, som kryssrutan gjorde (SK-112).
                   */}
                  <div data-falt="testkund" className="crm-konto-val sm:col-span-2">
                    <RadioList
                      label={text({ sv: "Hur vill ni börja?", en: "How do you want to start?" })}
                      value={u.testkund ? "testa" : "provperiod"}
                      onChange={(v) => {
                        const testa = v === "testa";
                        satt("testkund", testa);
                        if (testa) for (const k of ["orgnr", "faktGata", "faktPostnr", "faktOrt"] as const) satFaltfel(k, null);
                      }}
                      isDisabled={pagar}
                    >
                      {VAGVAL.map((v) => (
                        <RadioListItem
                          key={v.varde}
                          value={v.varde}
                          align="first-line"
                          label={<span className="font-semibold">{text(v.namn)}</span>}
                          aria-label={text(v.namn)}
                          description={text(v.rad)}
                        />
                      ))}
                    </RadioList>
                  </div>
                  {/* Bolagsuppgifterna hör till provperioden: Testa först kräver inga (inget bolag, ingen faktura). */}
                  {u.testkund ? null : (
                    <>
                      {falt("orgnr", BOLAGSFALT.orgnr.etikett, {
                        description: text(BOLAGSFALT.orgnr.beskrivning),
                        placeholder: EXEMPEL_ORGNR,
                        inputMode: "numeric",
                        autoComplete: "off",
                        onLamna: () => {
                          const f = orgnrFaltfel(u.orgnr);
                          satFaltfel("orgnr", f);
                          if (u.orgnr.trim() && !f) satt("orgnr", formateraOrgnr(u.orgnr));
                        }
                      })}
                      {falt("faktGata", BOLAGSFALT.faktGata.etikett, {
                        description: text(BOLAGSFALT.faktGata.beskrivning),
                        placeholder: text(BOLAGSFALT.faktGata.exempel),
                        autoComplete: "street-address"
                      })}
                      {falt("faktPostnr", BOLAGSFALT.faktPostnr.etikett, {
                        placeholder: EXEMPEL_POSTNUMMER,
                        inputMode: "numeric",
                        autoComplete: "postal-code",
                        onLamna: () => satt("faktPostnr", formateraPostnummer(u.faktPostnr))
                      })}
                      {falt("faktOrt", BOLAGSFALT.faktOrt.etikett, { placeholder: text(BOLAGSFALT.faktOrt.exempel), autoComplete: "address-level2" })}
                    </>
                  )}
                </>
              )
            : null}

          {aktivt.steg === "bransch" ? (
            <div data-falt="bransch" className="crm-konto-val">
              <RadioList
                label={text({ sv: "Bransch", en: "Industry" })}
                isLabelHidden
                value={u.bransch ?? ""}
                onChange={(v) => satt("bransch", v)}
                status={allmant ? { type: "error", message: text(allmant) } : undefined}
                isDisabled={pagar}
              >
                {BRANSCHER.map((b) => (
                  <RadioListItem key={b} value={b} label={text(BRANSCH_ETIKETT[b])} />
                ))}
              </RadioList>
            </div>
          ) : null}

          {aktivt.steg === "kontakt"
            ? rutnat(
                <>
                  {falt("kontaktNamn", { sv: "Namn", en: "Name" }, {
                    description: text({ sv: "Den hos er som äger frågan om agenterna.", en: "The person at your company who owns the agents." }),
                    placeholder: "Kim Exempel",
                    autoComplete: "name"
                  })}
                  {falt("kontaktRoll", { sv: "Roll", en: "Role" }, {
                    isOptional: true,
                    description: text({ sv: "Till exempel VD, marknadschef eller kontorsansvarig.", en: "For example CEO, marketing manager or office manager." }),
                    placeholder: text({ sv: "VD", en: "CEO" }),
                    autoComplete: "organization-title"
                  })}
                  {falt("kontaktMejl", { sv: "E-post", en: "Email" }, {
                    type: "email",
                    description: text({ sv: "Hit går besked som rör kontot. Aldrig reklam.", en: "Account notices go here. Never advertising." }),
                    placeholder: text({ sv: "kim@exempel.se", en: "kim@example.com" }),
                    autoComplete: "email",
                    inputMode: "email",
                    autoCapitalize: "none"
                  })}
                  {falt("kontaktTelefon", { sv: "Telefon", en: "Phone" }, {
                    type: "tel",
                    isOptional: true,
                    description: text({ sv: "Om något brådskar ringer vi hellre än mejlar.", en: "If something is urgent we would rather call than email." }),
                    placeholder: "070-174 06 00",
                    autoComplete: "tel"
                  })}
                </>
              )
            : null}

          {aktivt.steg === "malgrupp"
            ? rutnat(
                <>
                  {falt("branscher", { sv: "Branscher att söka i", en: "Industries to search" }, {
                    description: text({ sv: "Skilj med komma. Tomt betyder alla branscher.", en: "Separate with commas. Empty means all industries." }),
                    placeholder: text({ sv: "Bygg, Fastighetsförvaltning", en: "Construction, Property management" })
                  })}
                  {falt("orter", { sv: "Orter och områden", en: "Towns and areas" }, {
                    description: text({ sv: "Skilj med komma. Tomt betyder hela Sverige.", en: "Separate with commas. Empty means all of Sweden." }),
                    placeholder: text({ sv: "Göteborg, Mölndal", en: "Göteborg, Mölndal" })
                  })}
                  {/* Minst och högst i bredd även på telefon, som i dag (SK-184). */}
                  <div className="grid grid-cols-2 gap-x-3 sm:col-span-2 sm:gap-x-4">
                    {falt("anstMin", { sv: "Anställda, minst", en: "Employees, at least" }, {
                        description: text({ sv: "Tomt: ingen nedre gräns.", en: "Empty: no lower limit." }),
                      placeholder: String(standardMalgrupp.anstallda[0]),
                      inputMode: "numeric",
                      autoComplete: "off"
                    })}
                    {falt("anstMax", { sv: "Anställda, högst", en: "Employees, at most" }, {
                        description: text({ sv: "Tomt: ingen övre gräns.", en: "Empty: no upper limit." }),
                      placeholder: String(standardMalgrupp.anstallda[1]),
                      inputMode: "numeric",
                      autoComplete: "off"
                    })}
                  </div>
                  {falt("roller", { sv: "Roller att nå", en: "Roles to reach" }, {
                    description: text({ sv: "Vem mejlet ska till. Skilj med komma.", en: "Who the email should go to. Separate with commas." }),
                    placeholder: text({ sv: "VD, Inköpschef", en: "CEO, Head of purchasing" })
                  })}
                  {falt("undvik", { sv: "Undvik", en: "Avoid" }, {
                    description: text({ sv: "Branscher eller bolag Iris ska hoppa över. Skilj med komma.", en: "Industries or companies Iris should skip. Separate with commas." }),
                    placeholder: text({ sv: "Offentlig sektor, Konkurrent AB", en: "Public sector, Competitor AB" })
                  })}
                  {textyta("fokus", { sv: "Särskilt fokus", en: "Particular focus" }, 3, {
                    description: text({ sv: "En nisch, ett segment ni vill åt, eller något Iris ska veta om vilka som brukar köpa.", en: "A niche, a segment you want to reach, or something Iris should know about who tends to buy." }),
                    placeholder: text({ sv: "Vi vill helst nå bolag som redan köpt hjärtstartare men saknar utbildning", en: "We would rather reach companies that already bought a defibrillator but lack training" })
                  })}
                  {textyta("erbjudanden", { sv: "Erbjudandet i utskicken", en: "The offer in the emails" }, 4, {
                    description: text({
                      sv: "Det Iris ska erbjuda bolagen: vad de får, vad det kostar och hur de går vidare. Har ni flera, skriv ett per stycke med en tom rad emellan, så testar Iris dem mot varandra. Ni ändrar det under Leads › Erbjudanden.",
                      en: "What Iris should offer the companies: what they get, what it costs and how they take the next step. If you have several, write one per paragraph with a blank line in between, and Iris tests them against each other. You change it under Leads › Offers."
                    })
                  })}
                </>
              )
            : null}

          {aktivt.steg === "rost"
            ? textyta("rost", { sv: "Röst och tonläge", en: "Voice and tone" }, 8, {
                description: text({ sv: "Går att ändra senare under Inställningar. Töms fältet gäller utkastet.", en: "You can change it later under Settings. If you clear the field, the draft applies." }),
                maxLength: 4000,
                placeholder: standardRost.split("\n")[0] ?? ""
              })
            : null}

          {aktivt.steg === "paket" ? (
            <div className="flex flex-col gap-5">
              <RadioList label={text({ sv: "Paket", en: "Plan" })} isLabelHidden value={u.paket} onChange={(v) => satt("paket", v as Paketval)} isDisabled={pagar}>
                {PAKET.map((p) => (
                  <RadioListItem
                    key={p.id}
                    value={p.id}
                    align="first-line"
                    label={
                      <span className="flex flex-wrap items-center gap-2">
                        <span className="font-semibold">{p.namn}</span>
                        {p.populärast ? <Badge variant="warning" label={text({ sv: "Populärast", en: "Most popular" })} /> : null}
                      </span>
                    }
                    aria-label={p.namn}
                    description={
                      <span className="flex flex-col gap-2">
                        <span>{text(p.beskrivning)}</span>
                        {/* Inget belopp: priset sätts per kund och står i avtalet (Antons beslut 2026-11-29). */}
                        {u.paket === p.id ? (
                          <span className="flex flex-wrap gap-x-4 gap-y-1">
                            {p.ingar.map((rad) => (
                              <span key={rad.sv} className="flex items-center gap-1.5 text-ink-muted">
                                <Icon icon={Check} size="sm" color="secondary" />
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

              <Text type="body" color="secondary">
                {text({ sv: "Osäkra?", en: "Not sure?" })}{" "}
                <Link href={demo} isExternalLink newTabLabel={text({ sv: "(öppnas i en ny flik)", en: "(opens in a new tab)" })}>
                  {text({ sv: "Utforska agenterna i demon", en: "Explore the agents in the demo" })}
                </Link>
                .{" "}
                {text({ sv: "Den öppnas i en ny flik, det här flödet står kvar.", en: "It opens in a new tab, and this flow stays put." })}
              </Text>

              {/* Provperioden och villkoren. Rutan kryssas av användaren själv: ett förkryssat samtycke är inget samtycke. */}
              <Card padding={4} variant="yellow" className="crm-kort-framhavd">
                <div data-falt="villkor" className="flex flex-col gap-3">
                  {/* Testa först startar ingen gratisperiod: den börjar när kunden startar provperioden (steg 7 C). */}
                  <Text type="large" weight="semibold">
                    {u.testkund
                      ? text({ sv: "Testa först, starta provperioden när ni vill", en: "Try first, start the trial when you like" })
                      : text({ sv: "Testa gratis i två månader", en: "Try free for two months" })}
                  </Text>
                  <Text type="body" color="secondary">
                    {u.testkund
                      ? text({
                          sv: "I testläget skickas inget och inget kopplas. När ni startar provperioden under Inställningar löper den i två kalendermånader, utan bindningstid och utan kort.",
                          en: "In test mode nothing is sent and nothing is connected. When you start the trial under Settings it runs for two calendar months, with no minimum term and no card."
                        })
                      : text({
                          sv: "Gratisperioden börjar direkt och löper i två kalendermånader. Ingen bindningstid, inget kort. Vi hör av oss i god tid innan perioden tar slut och avtalar pris med er. Inget dras och ingen faktura skickas förrän ni har godkänt ett pris, och att sluta kostar ingenting.",
                          en: "The free period starts right away and runs for two calendar months. No minimum term and no card. We get in touch well before the period ends and agree a price with you. Nothing is charged and no invoice is sent until you have approved a price, and stopping costs nothing."
                        })}
                  </Text>
                  {/*
                   * Etiketten är hela satsen, ordagrant den servern skriver in i beviskedjan
                   * (lib/crm/onboarding.ts: VILLKORSSATS). Astryx etikett är text, så länkarna
                   * står direkt under och bär satsens egna ord. konto.css låter etiketten brytas.
                   */}
                  <div className="crm-konto-villkor">
                    <CheckboxInput
                      label={text(VILLKORSSATS.hel)}
                      value={u.villkor}
                      onChange={(v) => {
                        satt("villkor", v);
                        if (v) satFaltfel("villkor", null);
                      }}
                      status={faltfel.villkor ? { type: "error", message: text(faltfel.villkor) } : undefined}
                      isDisabled={pagar}
                    />
                  </div>
                  <span className="crm-konto-villkorslankar flex flex-col gap-1 pl-9">
                    {VILLKORSSATS.lankar.map((l) => (
                      <span key={l.href}>
                        <Link href={l.href} isExternalLink newTabLabel={text({ sv: "(öppnas i en ny flik)", en: "(opens in a new tab)" })}>
                          {text({ sv: `Läs ${l.text.sv}`, en: `Read the ${l.text.en}` })}
                        </Link>
                      </span>
                    ))}
                  </span>
                </div>
              </Card>

              <Card padding={4} className="crm-kort">
                <CheckboxInput
                  label={text({ sv: "Ja, mejla mig", en: "Yes, email me" })}
                  description={text({
                    sv: "När ett nytt lead landar eller när kundtjänstagenten lämnar över ett ärende till en människa. Inget annat.",
                    en: "When a new lead arrives or when the support agent hands a case over to a human. Nothing else."
                  })}
                  value={u.notiser}
                  onChange={(v) => satt("notiser", v)}
                  isDisabled={pagar}
                />
              </Card>

              {/* Uppläggningen tar tio till femton sekunder (uppmätt i dag): beskedet säger vad som händer och att fliken ska stå kvar. */}
              {pagar ? (
                <Banner
                  status="info"
                  container="card"
                  icon={<Spinner size="sm" aria-label={text({ sv: "Lägger upp", en: "Setting up" })} />}
                  title={text({ sv: "Lägger upp er arbetsyta", en: "Setting up your workspace" })}
                  description={text({
                    sv: "Vi sparar uppgifterna och ställer in agenterna. Det brukar gå på under en halv minut. Stäng inte fliken.",
                    en: "We are saving your details and setting up the agents. It usually takes less than half a minute. Keep this tab open."
                  })}
                />
              ) : null}

              <Text type="supporting" color="secondary">
                {text({
                  sv: "Inget skickas till någon mottagare av det här. Agenterna läser er sajt och förbereder underlag. Utskick kräver att ni själva slår på det, och de tre första granskas alltid av en människa.",
                  en: "Nothing is sent to anyone by this. The agents read your site and prepare material. Sending requires you to switch it on yourselves, and the first three are always reviewed by a human."
                })}
              </Text>
            </div>
          ) : null}

          <Beskedsregion fel={serverfel ? text(serverfel) : null} />
        </Stegguide>
      </div>
    </Kontoram>
  );
}
