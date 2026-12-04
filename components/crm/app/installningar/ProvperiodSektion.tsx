"use client";

import { useRef, useState, useTransition } from "react";
import { Banner } from "@astryxdesign/core/Banner";
import { Button } from "@astryxdesign/core/Button";
import { Spinner } from "@astryxdesign/core/Spinner";
import { TextInput } from "@astryxdesign/core/TextInput";
import { Panelkort, useSkrivratt } from "@/components/crm/app/kit";
import { Beskedsregion, fokuseraForsta, medAtgardsfel } from "@/components/crm/app/konto/delar";
import { Sektion } from "@/components/crm/app/installningar/Installningsskal";
import { useTestlage } from "@/components/crm/app/testlage/kalla";
import { useDashboard } from "@/components/dashboard/DashboardContext";
import { ATGARDSFEL } from "@/lib/crm/inloggning";
import { BOLAGSFALT, EXEMPEL_ORGNR, EXEMPEL_POSTNUMMER, bolagsfel, formateraPostnummer, orgnrFaltfel, type Bolagsfalt, type Text as Tvasprakig } from "@/lib/crm/onboarding";
import { provperiodDatum, provperiodsvy } from "@/lib/crm/provperiod";
import { startaProvperiod } from "@/lib/actions/testlage";
import { useLocale, type Localized } from "@/lib/i18n";
import { formateraOrgnr } from "@/lib/orgnr";

/** Exakt serveråtgärdens signatur (lib/actions/testlage.ts). Förhandsvisningen ger en påhittad. */
export type Provperiodatgard = typeof startaProvperiod;

type Bolagsuppgifter = Record<Bolagsfalt, string>;

const TOMT: Bolagsuppgifter = { orgnr: "", faktGata: "", faktPostnr: "", faktOrt: "" };

/**
 * Starta provperioden (steg 7 C, docs/crm/bestallningar/steg-7-testlage-ytor.md punkt 6):
 * testkunden lämnar testläget och får två månader med alla funktioner. Banderollen i
 * testläget och varje låst yta leder hit (`PROVPERIOD_NYCKEL`).
 *
 * - Läget kommer ur skalets enda läsning (`useTestlage`), aldrig ur en egen.
 * - Formuläret har onboardingens fält, regler och ord (lib/crm/onboarding.ts: BOLAGSFALT,
 *   bolagsfel) och anropar `startaProvperiod` (docs/crm/TESTLAGE.md § 2.2), som prövar
 *   allt igen. Bara ägaren (`agare`) ser formuläret; övriga ser vad som gäller.
 * - Förloppet står vid knappen medan åtgärden går. Efteråt står kvittot på sidan, och
 *   skalet läser om läget (`lasOm`) så att banderollen och låsen släpper. Kvittot står
 *   kvar efter en omladdning: läget säger då `lyft: "provperiod"`.
 * - Ett fel står vid fältet (vår kontroll) eller i beskedsregionen (serverns svar), och
 *   det ifyllda ligger kvar: åtgärden går att göra om.
 */
export function ProvperiodSektion({ starta = startaProvperiod }: Readonly<{ starta?: Provperiodatgard }>) {
  const { text, locale } = useLocale();
  const { testlage, laddat, agare, lasOm } = useTestlage();
  const skriv = useSkrivratt();
  // Arbetsytans egen märkning: står `is_demo` kvar fast läget är lyft föll provperiodens sista steg (fynd 2).
  const { isDemo } = useDashboard();
  const [falt, setFalt] = useState<Bolagsuppgifter>(TOMT);
  const [faltfel, setFaltfel] = useState<Partial<Record<Bolagsfalt, Tvasprakig>>>({});
  const [serverfel, setServerfel] = useState<Tvasprakig | null>(null);
  // Slutdatumet ur ett lyckat svar i den här visningen (null när backenden inte gav något).
  const [startad, setStartad] = useState<{ slut: string | null } | null>(null);
  const [pagar, startaOvergang] = useTransition();
  const yta = useRef<HTMLDivElement>(null);

  const vy = provperiodsvy({ laddat, testlage, startadNu: startad != null });
  const slut = startad?.slut ?? testlage?.provperiod_slut ?? null;

  function satt(k: Bolagsfalt, v: string) {
    setFalt((f) => ({ ...f, [k]: v }));
    setServerfel(null);
    setFaltfel(({ [k]: _bort, ...kvar }) => kvar);
  }

  function skickaIn() {
    const fel = bolagsfel(falt);
    setFaltfel(fel);
    setServerfel(null);
    const nycklar = Object.keys(fel);
    if (nycklar.length) {
      fokuseraForsta(yta.current, nycklar);
      return;
    }
    startaOvergang(() =>
      medAtgardsfel(async () => {
        const svar = await starta({ orgnr: falt.orgnr, faktureringsadress: { gata: falt.faktGata, postnummer: falt.faktPostnr, ort: falt.faktOrt } });
        if (svar.success) {
          setStartad({ slut: svar.provperiodSlut ?? svar.testlage?.provperiod_slut ?? null });
          lasOm();
        } else {
          setServerfel({ sv: svar.error, en: svar.errorEn });
        }
      }, () => setServerfel(ATGARDSFEL))
    );
  }

  /** Kör om provperiodens sista steg. Utan uppgifter: åtgärden använder backendens sparade datum. */
  function slutfor() {
    setServerfel(null);
    startaOvergang(() =>
      medAtgardsfel(async () => {
        const svar = await starta({ orgnr: "", faktureringsadress: { gata: "", postnummer: "", ort: "" } });
        if (svar.success) {
          setStartad({ slut: svar.provperiodSlut ?? svar.testlage?.provperiod_slut ?? null });
          lasOm();
        } else {
          setServerfel({ sv: svar.error, en: svar.errorEn });
        }
      }, () => setServerfel(ATGARDSFEL))
    );
  }

  const stycke = (t: Localized) => <p className="max-w-[62ch] text-[0.875rem] leading-relaxed text-ink2">{text(t)}</p>;

  const faltet = (k: Bolagsfalt, mer: Partial<React.ComponentProps<typeof TextInput>> & { hel?: boolean; onLamna?: () => void } = {}) => {
    const { hel, onLamna, ...rest } = mer;
    const def = BOLAGSFALT[k] as { etikett: Localized; beskrivning?: Localized; exempel?: Localized };
    return (
      <div data-falt={k} className={hel ? "sm:col-span-2" : undefined} onBlur={onLamna}>
        <TextInput
          label={text(def.etikett)}
          description={def.beskrivning ? text(def.beskrivning) : undefined}
          placeholder={def.exempel ? text(def.exempel) : undefined}
          value={falt[k]}
          onChange={(v) => satt(k, v)}
          status={faltfel[k] ? { type: "error", message: text(faltfel[k]!) } : undefined}
          isDisabled={pagar}
          width="100%"
          {...rest}
        />
      </div>
    );
  };

  return (
    <Sektion>
      <div ref={yta} className="flex max-w-[760px] flex-col gap-4 pt-2">
        {vy === "laddar" ? (
          <p className="flex items-center gap-2 text-[0.875rem] text-ink-muted" role="status">
            <Spinner size="sm" aria-label={text({ sv: "Läser arbetsytans läge", en: "Reading the workspace mode" })} />
            {text({ sv: "Läser arbetsytans läge", en: "Reading the workspace mode" })}
          </p>
        ) : null}

        {vy === "kvitto" ? (
          <Panelkort titel={text({ sv: "Provperioden är startad", en: "The trial has started" })}>
            <div className="flex flex-col gap-3">
              {isDemo && !startad ? (
                // Lyftet gick igenom men arbetsytan är fortfarande märkt som demo (lägre tak, ingen provperiod i arbetsytan).
                <Banner
                  status="warning"
                  container="card"
                  title={text({ sv: "Provperioden är startad, men ett sista steg gick inte igenom.", en: "The trial has started, but a last step did not go through." })}
                  description={
                    agare
                      ? text({ sv: "Tryck Slutför så görs det om. Inget du fyllt i behöver fyllas i igen.", en: "Press Finish and it is done again. Nothing you filled in needs to be filled in again." })
                      : text({ sv: "Arbetsytans ägare kan slutföra det här på den här sidan.", en: "The owner of the workspace can finish this on this page." })
                  }
                  endContent={agare && skriv.far ? <Button size="sm" variant="secondary" label={text({ sv: "Slutför", en: "Finish" })} onClick={slutfor} isLoading={pagar} /> : undefined}
                />
              ) : null}
              {slut
                ? stycke({
                    sv: `Provperioden gäller till och med ${provperiodDatum(slut, "sv")}. Mejl och eget CRM går att koppla, och utskicken går ut på riktigt.`,
                    en: `The trial runs until ${provperiodDatum(slut, "en")}. Email and your own CRM can be connected, and emails are sent for real.`
                  })
                : stycke({
                    sv: "Provperioden gäller i två kalendermånader. Mejl och eget CRM går att koppla, och utskicken går ut på riktigt.",
                    en: "The trial runs for two calendar months. Email and your own CRM can be connected, and emails are sent for real."
                  })}
              {stycke({
                sv: "Allt ni gjort i testläget finns kvar: profil, kunskapsbas, körningar, leads och utkast.",
                en: "Everything you did in test mode is kept: profile, knowledge base, runs, leads and drafts."
              })}
              {stycke({
                sv: "Utkast från testläget skickas inte av sig själva. Läs dem och välj Godkänn och skicka för dem som ska gå ut.",
                en: "Drafts from test mode are not sent on their own. Read them and choose Approve and send for the ones that should go out."
              })}
            </div>
          </Panelkort>
        ) : null}

        {vy === "undantag"
          ? stycke({
              sv: "Snajp har undantagit arbetsytan från testläget. Allt fungerar som för en kund, och här finns inget att starta.",
              en: "Snajp has exempted the workspace from test mode. Everything works as for a customer, and there is nothing to start here."
            })
          : null}

        {vy === "inte_testkund" ? stycke({ sv: "Arbetsytan är inte i testläge. Här finns inget att starta.", en: "The workspace is not in test mode. There is nothing to start here." }) : null}

        {vy === "formular" ? (
          <Panelkort titel={text({ sv: "Två månader med alla funktioner", en: "Two months with every feature" })}>
            <div className="flex flex-col gap-5">
              {stycke({
                sv: "Under provperioden får ni alla funktioner utan kostnad, med mejl, egna kopplingar och riktiga utskick från er adress. Allt ni gjort i testläget finns kvar. Vi hör av oss i god tid innan perioden tar slut och avtalar pris med er: inget dras och ingen faktura skickas förrän ni har godkänt ett pris.",
                en: "During the trial you get all features at no cost, with email, your own connections and real send-outs from your address. Everything you did in test mode is kept. We get in touch well before the period ends and agree a price with you: nothing is charged and no invoice is sent until you have approved a price."
              })}
              {!agare ? (
                stycke({
                  sv: "Bara arbetsytans ägare kan starta provperioden. Be ägaren öppna den här sidan.",
                  en: "Only the owner of the workspace can start the trial. Ask the owner to open this page."
                })
              ) : !skriv.far ? (
                <p className="max-w-[62ch] text-[0.875rem] leading-relaxed text-ink2">{skriv.skal}</p>
              ) : (
                <>
                  <div className="grid grid-cols-1 gap-x-4 gap-y-5 sm:grid-cols-2">
                    {faltet("orgnr", {
                      placeholder: EXEMPEL_ORGNR,
                      inputMode: "numeric",
                      autoComplete: "off",
                      onLamna: () => {
                        const f = orgnrFaltfel(falt.orgnr);
                        setFaltfel(({ orgnr: _bort, ...kvar }) => (f ? { ...kvar, orgnr: f } : kvar));
                        if (falt.orgnr.trim() && !f) satt("orgnr", formateraOrgnr(falt.orgnr));
                      }
                    })}
                    {faltet("faktGata", { autoComplete: "street-address" })}
                    {faltet("faktPostnr", {
                      placeholder: EXEMPEL_POSTNUMMER,
                      inputMode: "numeric",
                      autoComplete: "postal-code",
                      onLamna: () => satt("faktPostnr", formateraPostnummer(falt.faktPostnr))
                    })}
                    {faltet("faktOrt", { autoComplete: "address-level2" })}
                  </div>
                  {pagar ? (
                    <Banner
                      status="info"
                      container="card"
                      icon={<Spinner size="sm" aria-label={text({ sv: "Startar provperioden", en: "Starting the trial" })} />}
                      title={text({ sv: "Startar provperioden", en: "Starting the trial" })}
                      description={text({ sv: "Det tar några sekunder. Stäng inte sidan.", en: "It takes a few seconds. Keep this page open." })}
                    />
                  ) : null}
                  <div>
                    <Button variant="primary" label={text({ sv: "Starta provperioden", en: "Start the trial" })} onClick={skickaIn} isLoading={pagar} />
                  </div>
                </>
              )}
            </div>
          </Panelkort>
        ) : null}

        <Beskedsregion fel={serverfel ? text(serverfel) : null} />
      </div>
    </Sektion>
  );
}
