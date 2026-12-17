"use client";

/**
 * En felrapport eller demoförfrågan på Admin-översikten, öppnad i en panel från höger
 * (`?felrapport=<id>`, samma adress som mejlet om en ny rapport pekar på). Formen är
 * uppgiftens och bolagets panel (DESIGN-CRM.md § Postens panel): Drawer 520 px, fält i
 * grupper, och beslutet i panelens fot.
 *
 * Beteendet är dagens utfällda rad (components/admin/Felrapporter.tsx): kundens tre
 * fält, rapportör, arbetsyta, vy och roll, bilden på begäran, testversionen, händelserna
 * med vem som ser dem, och lägesbytet med samma krav (meddelande för Fråga kunden och
 * Stäng, https-adress för Redo att testa). Läget ligger i backenden, så utfallet står
 * kvar efter en omladdning: läget i huvudet och en ny händelse i listan.
 *
 * Kundens text visas här utan kundbesök, som i dagens: rapporten är skickad till Snajp
 * av kunden själv (Hjälprutan), och plattformsadmin läser den för att rätta felet.
 *
 * Granskarens rapport (planen 2026-12-13, uppgift 2.6) står under Rapporten, efter kundens
 * tre fält, som Granskaren såg: kundens ord och det granskaren själv såg hålls isär men står
 * tillsammans. Granskarens två bilder står bredvid kundens bild och hämtas som den, en i taget
 * på adminens begäran. Med brytaren GRANSKARE_PA av har inget ärende en granskning, och panelen
 * ser ut som förut.
 */

import { useEffect, useState } from "react";
import { ArrowRight, Clock, ExternalLink, Eye, FileText, Flag, Hash, Image as Bildikon, LayoutPanelLeft, Link2, ListChecks, Route, Scale, UserRound, Users } from "lucide-react";
import { Badge } from "@astryxdesign/core/Badge";
import { Banner } from "@astryxdesign/core/Banner";
import { Button } from "@astryxdesign/core/Button";
import { Drawer, DrawerHeader } from "@astryxdesign/core/Drawer";
import { Icon } from "@astryxdesign/core/Icon";
import { Layout, LayoutContent, LayoutFooter } from "@astryxdesign/core/Layout";
import { MetadataList, MetadataListItem } from "@astryxdesign/core/MetadataList";
import { Selector } from "@astryxdesign/core/Selector";
import { HStack } from "@astryxdesign/core/Stack";
import { TextArea } from "@astryxdesign/core/TextArea";
import { TextInput } from "@astryxdesign/core/TextInput";
import { Timestamp } from "@astryxdesign/core/Timestamp";
import { Prick, useSmal } from "@/components/crm/app/kit";
import { ADMIN, a } from "@/lib/admin/sprak";
import {
  aktorNyckel,
  atgard,
  atgarderFor,
  kaKanStoppas,
  kaKunskapen,
  kaVantarPaDig,
  statuskropp,
  validera,
  KA_SLUTLAGEN,
  type AdminArende,
  type AtgardId,
  type KaVarv,
  type Valideringsfel
} from "@/lib/admin/plattformsarenden";
import { lageston } from "@/lib/crm/adminfelrapporter";
import { bytAgentpaus, bytLage, hamtaBild, hamtaGranskningsbild, lasAgentlaget, stoppaAgenten } from "@/lib/crm/adminfelrapportanrop";
import { arGranskning, bildvyer, granskningslage, type Granskning, type Granskningsbildvy } from "@/lib/crm/granskning";
import { agentstatus, backendensRad, manadensKostnad, pausatgard, varvetsKostnad, type Agentlage } from "@/lib/crm/kodandeagent";
import { OV_LAGEN, OV_MAIN_VILLKOR, arOverlamning, klickvag, kontrollenIMain, type Overlamning } from "@/lib/crm/overlamning";
import { CrmFel } from "@/lib/crm/api";
import { handelsetext } from "@/lib/crm/dirigentenshandelse";
import { useLocale, type Locale, type Localized } from "@/lib/i18n";

const ETIKETT_BRED = { position: "start" as const, width: 150 };
const ETIKETT_SMAL = { position: "start" as const, width: 128 };
/** Överlämningskortet på smal skärm: raderna bär löpande text, så etiketten står över värdet. */
const ETIKETT_OVAN = { position: "top" as const };

/** Ett internt värde (läge, vy, roll, händelsetyp, aktör) med adminytans ord. Ett okänt värde visas som det kom. */
function dataetikett(prefix: "frStatus_" | "frVy_" | "frRoll_" | "frTyp_" | "frAktor_", varde: string, locale: Locale): string {
  const nyckel = `${prefix}${varde}`;
  return nyckel in ADMIN ? a(nyckel, locale) : varde;
}

export const lagesnamn = (status: string, locale: Locale) => dataetikett("frStatus_", status, locale);

/** Lägets etikett: varningsfärg när Snajp har nästa drag, blå hos kunden, grön ute, neutral stängd. */
export function Lagesetikett({ status }: Readonly<{ status: AdminArende["status"] }>) {
  const { locale } = useLocale();
  const ton = lageston(status);
  const variant = ton === "ockra" ? "yellow" : ton === "bla" ? "blue" : ton === "mossa" ? "green" : "neutral";
  return <Badge variant={variant} label={lagesnamn(status, locale)} icon={<Prick ton={ton} />} />;
}

const VALIDERINGSTEXT: Record<Valideringsfel, Localized> = {
  meddelandeKravs: ADMIN.frMeddelandeKravs,
  adressKravs: ADMIN.frAdressKravs,
  adressOgiltig: ADMIN.frAdressOgiltig
};

export function FelrapportPanel({
  oppen,
  arende,
  laddar,
  stang,
  uppdatera
}: Readonly<{
  /** Adressen bär `?felrapport=`: panelen är öppen också medan listan hämtas eller när rapporten inte finns. */
  oppen: boolean;
  arende: AdminArende | null;
  laddar: boolean;
  stang: () => void;
  uppdatera: (nytt: AdminArende) => void;
}>) {
  const { text, locale } = useLocale();
  const smal = useSmal();
  const ETIKETT = smal ? ETIKETT_SMAL : ETIKETT_BRED;
  const demo = arende?.demoforfragan === true;
  // Ett stoppat utskick (P4) är systemets anmälan: ingen kund läser ett meddelande på det och ingen rättning ska göras i kod.
  const stoppat = arende?.stoppat_utskick === true;
  const utanKund = demo || stoppat;
  // Överlämningskortet (uppgift 2.9): bara när backenden skickar det, alltså när ärendet lämnats
  // till en människa och GRANSKARE_PA är på. Utan det ser panelen ut som förut.
  const ov = !utanKund && arOverlamning(arende?.overlamning) ? arende!.overlamning! : null;
  // Granskarens rapport (uppgift 2.6): under Rapporten när den finns eller inte gick att läsa.
  // Då visar överlämningskortet den inte en gång till.
  const gl = !utanKund && arende ? granskningslage(arende) : null;
  const granskning = gl && arGranskning(arende?.granskning) ? arende!.granskning! : null;
  const ikon = (i: typeof Clock) => <Icon icon={i} size="sm" color="inherit" />;
  const tid = (v: string) => <Timestamp value={v} format="relative" />;

  // Lägesbytet: fälten står i innehållet, knappen och utfallet i foten (besluten syns utan att man rullar).
  const [vald, setVald] = useState<AtgardId | null>(null);
  const [meddelande, setMeddelande] = useState("");
  const [adress, setAdress] = useState("");
  const [sparar, setSparar] = useState(false);
  const [faltfel, setFaltfel] = useState<Valideringsfel | null>(null);
  const [fel, setFel] = useState<Localized | null>(null);
  const [utfall, setUtfall] = useState<string | null>(null);
  const id = arende?.id ?? null;
  useEffect(() => {
    setVald(null);
    setMeddelande("");
    setAdress(arende?.testversion_url ?? "");
    setFaltfel(null);
    setFel(null);
    setUtfall(null);
    // Bara när en annan rapport öppnas, inte när svaret på bytet ersätter den här.
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [id]);

  const valdAtgard = vald ? atgard(vald) : null;
  const atgarder = arende ? atgarderFor(arende.status, utanKund) : [];
  // En demoförfrågan har ingen kund som läser ett meddelande: atgarderFor kräver inget, och fältet heter Anteckning.
  const meddelandeEtikett = utanKund
    ? text({ sv: "Anteckning, bara Snajp ser den", en: "Note, only Snajp sees it" })
    : a(valdAtgard?.kraverMeddelande ? "frMeddelande" : "frMeddelandeValfritt", locale);

  async function skicka() {
    if (!arende || !valdAtgard || sparar) return;
    const ogiltigt = validera(valdAtgard, meddelande, adress);
    setFaltfel(ogiltigt);
    if (ogiltigt) return;
    setSparar(true);
    setFel(null);
    setUtfall(null);
    try {
      const nytt = await bytLage(arende.id, statuskropp(valdAtgard, meddelande, adress));
      uppdatera(nytt);
      setUtfall(text({ sv: `Läget är nu ${lagesnamn(nytt.status, "sv").toLocaleLowerCase("sv")}.`, en: `The status is now ${lagesnamn(nytt.status, "en").toLocaleLowerCase("en")}.` }));
      setVald(null);
      setMeddelande("");
    } catch (e) {
      setFel(e instanceof CrmFel ? e.text : ADMIN.frKundeInteSpara);
    } finally {
      setSparar(false);
    }
  }

  const titel = arende ? arende.nummer : demo ? text({ sv: "Demoförfrågan", en: "Demo request" }) : a("frRubrik", locale);

  return (
    <Drawer isOpen={oppen} onOpenChange={(o) => !o && !sparar && stang()} label={arende ? arende.nummer : text({ sv: "Felrapporten", en: "The bug report" })} width={520} hasScrim={false}>
      <Layout
        header={
          <DrawerHeader
            hasDivider={false}
            title={<span className="crm-postnamn tabular-nums">{titel}</span>}
            subtitle={
              arende ? (
                <span className="mt-1 inline-flex flex-wrap items-center gap-2">
                  <Lagesetikett status={arende.status} />
                  {demo ? <Badge variant="neutral" label={text({ sv: "Demoförfrågan", en: "Demo request" })} /> : null}
                  {stoppat ? <Badge variant="neutral" label={text({ sv: "Stoppat utskick", en: "Stopped email" })} /> : null}
                  {arende.besok_av_admin ? <Badge variant="red" label={a("frBesokAvAdmin", locale)} /> : null}
                </span>
              ) : undefined
            }
            onOpenChange={(o) => !o && !sparar && stang()}
          />
        }
        content={
          <LayoutContent padding={0}>
            <div data-autofocus tabIndex={-1} className="crm-autofokus">
              <div className="crm-panelinnehall border-t border-ink/[0.08] px-5 pb-6 pt-5">
                {!arende ? (
                  <p className="text-[0.875rem] text-ink-muted" role="status">
                    {laddar
                      ? a("frHamtar", locale)
                      : text({ sv: "Rapporten finns inte i listan. Den kan ha tagits bort, eller så gick listan inte att hämta.", en: "The report is not in the list. It may have been removed, or the list could not be loaded." })}
                  </p>
                ) : (
                  <div className="flex flex-col gap-6">
                    {/* Frågan står ensam och först när ärendet kräver ett ja (uppgift 2.9). */}
                    {ov?.fraga ? (
                      <section aria-labelledby={`fr-fraga-${arende.id}`} className="flex flex-col gap-1.5">
                        <h3 id={`fr-fraga-${arende.id}`} className="flex items-center gap-2 text-[0.875rem] font-semibold text-ink">
                          <Prick ton="ockra" />
                          {a("frOvFragaRubrik", locale)}
                        </h3>
                        <p className="text-[0.9375rem] leading-snug text-ink">{kaText("frOvFraga_", ov.fraga, locale)}</p>
                      </section>
                    ) : null}

                    <MetadataList title={demo ? text({ sv: "Förfrågan", en: "Request" }) : text({ sv: "Rapporten", en: "The report" })} label={ETIKETT}>
                      {/* Rutan kräver bara ett ifyllt fält, så en rad visas bara när kunden skrev något där. */}
                      {arende.gjorde ? (
                        <MetadataListItem label={a("frGjorde", locale)} icon={ikon(FileText)}>
                          <span className="whitespace-pre-wrap break-words text-ink">{arende.gjorde}</span>
                        </MetadataListItem>
                      ) : null}
                      {arende.hande ? (
                        <MetadataListItem label={a("frHande", locale)} icon={ikon(FileText)}>
                          <span className="whitespace-pre-wrap break-words text-ink">{arende.hande}</span>
                        </MetadataListItem>
                      ) : null}
                      {arende.vantade ? (
                        <MetadataListItem label={a("frVantade", locale)} icon={ikon(FileText)}>
                          <span className="whitespace-pre-wrap break-words text-ink">{arende.vantade}</span>
                        </MetadataListItem>
                      ) : null}
                      {gl ? (
                        <MetadataListItem label={a("frOvRapport", locale)} icon={ikon(Eye)}>
                          <Granskarensrapport r={granskning} olast={gl === "olast"} />
                        </MetadataListItem>
                      ) : null}
                    </MetadataList>

                    <Bilder key={arende.id} arende={arende} granskning={granskning} />

                    {ov ? <Overlamningen arende={arende} ov={ov} etikett={smal ? ETIKETT_OVAN : ETIKETT} rapportOvan={gl !== null} /> : null}

                    <MetadataList title={text({ sv: "Var och av vem", en: "Where and by whom" })} label={ETIKETT}>
                      <MetadataListItem label={a("frRapportor", locale)} icon={ikon(UserRound)}>
                        <span className="break-words text-ink">{arende.rapportor_namn ?? arende.rapportor_user_id}</span>
                      </MetadataListItem>
                      <MetadataListItem label={a("frArbetsyta", locale)} icon={ikon(Users)}>
                        <span className="break-all text-ink">{arende.kund_tenant_slug}</span>
                      </MetadataListItem>
                      <MetadataListItem label={a("frSida", locale)} icon={ikon(Link2)}>
                        <span className="break-all font-mono text-[0.8125rem] text-ink">{arende.sida}</span>
                      </MetadataListItem>
                      <MetadataListItem label={a("frVy", locale)} icon={ikon(LayoutPanelLeft)}>
                        {dataetikett("frVy_", arende.vy, locale)}
                      </MetadataListItem>
                      <MetadataListItem label={a("frRoll", locale)} icon={ikon(UserRound)}>
                        {dataetikett("frRoll_", arende.roll, locale)}
                      </MetadataListItem>
                      <MetadataListItem label={text({ sv: "Skickad", en: "Submitted" })} icon={ikon(Clock)}>
                        {tid(arende.created_at)}
                      </MetadataListItem>
                      {arende.updated_at && arende.updated_at !== arende.created_at ? (
                        <MetadataListItem label={text({ sv: "Ändrad", en: "Changed" })} icon={ikon(Clock)}>
                          {tid(arende.updated_at)}
                        </MetadataListItem>
                      ) : null}
                      <MetadataListItem label={text({ sv: "Nummer", en: "Number" })} icon={ikon(Hash)}>
                        <span className="tabular-nums">{arende.nummer}</span>
                      </MetadataListItem>
                    </MetadataList>

                    {arende.testversion_url ? (
                      <div>
                        <Button size="sm" variant="secondary" label={a("frTestversion", locale)} endContent={<Icon icon={ExternalLink} size="sm" />} href={arende.testversion_url} target="_blank" />
                      </div>
                    ) : null}

                    {utanKund ? null : <KodandeAgenten key={arende.id} arende={arende} uppdatera={uppdatera} overlamningensVarv={ov?.varv ?? null} />}

                    <Handelser arende={arende} />

                    {/* Lägesbytet. Fälten här, knappen i foten. */}
                    <section aria-labelledby={`fr-byt-${arende.id}`} className="flex flex-col gap-3 border-t border-ink/[0.08] pt-4">
                      <h3 id={`fr-byt-${arende.id}`} className="text-[0.875rem] font-semibold text-ink">
                        {a("frBytLage", locale)}
                      </h3>
                      <Selector
                        label={a("frValjLage", locale)}
                        value={vald ?? undefined}
                        onChange={(v) => {
                          setVald((v as AtgardId | null) ?? null);
                          setFaltfel(null);
                          setFel(null);
                          setUtfall(null);
                        }}
                        options={atgarder.map((x) => ({ value: x.id, label: a(`frAtgard_${x.id}`, locale) }))}
                        placeholder={text({ sv: "Välj ett läge", en: "Choose a status" })}
                        isDisabled={sparar}
                      />
                      {valdAtgard?.kraverAdress ? (
                        <TextInput
                          label={a("frTestadress", locale)}
                          value={adress}
                          onChange={(v) => {
                            setAdress(v);
                            if (faltfel === "adressKravs" || faltfel === "adressOgiltig") setFaltfel(null);
                          }}
                          placeholder="https://"
                          inputMode="url"
                          width="100%"
                          isRequired
                          isDisabled={sparar}
                          status={faltfel === "adressKravs" || faltfel === "adressOgiltig" ? { type: "error", message: text(VALIDERINGSTEXT[faltfel]) } : undefined}
                        />
                      ) : null}
                      {valdAtgard ? (
                        <TextArea
                          label={meddelandeEtikett}
                          value={meddelande}
                          onChange={(v) => {
                            setMeddelande(v);
                            if (faltfel === "meddelandeKravs") setFaltfel(null);
                          }}
                          rows={3}
                          width="100%"
                          isRequired={valdAtgard.kraverMeddelande}
                          isDisabled={sparar}
                          status={faltfel === "meddelandeKravs" ? { type: "error", message: text(VALIDERINGSTEXT.meddelandeKravs) } : undefined}
                        />
                      ) : (
                        <p className="text-[0.8125rem] text-ink-muted">
                          {demo
                            ? text({ sv: "Ingen kund får något: besökaren kontaktas på adressen i förfrågan, från Snajps inkorg.", en: "No customer is told anything: the visitor is contacted at the address in the request, from Snajp's inbox." })
                            : stoppat
                              ? text({ sv: "Kunden ser inte ärendet. Hör av dig till kunden om kravet, så stänger du ärendet här.", en: "The customer does not see this ticket. Contact the customer about the requirement, then close the ticket here." })
                              : text({ sv: "Läget och ditt meddelande visas för kunden i Hjälprutan.", en: "The status and your message are shown to the customer in the Help box." })}
                        </p>
                      )}
                    </section>
                  </div>
                )}
              </div>
            </div>
          </LayoutContent>
        }
        footer={
          arende ? (
            <LayoutFooter>
              <div className="flex w-full flex-col gap-3">
                {fel ? <Banner status="error" container="card" title={a("frKundeInteSpara", locale)} description={text(fel)} /> : null}
                <HStack gap={2} justify="end" vAlign="center">
                  {/* Utfallet står i en region som finns hela tiden, så att skärmläsaren hör bytet. */}
                  <span role="status" className="min-w-0 flex-1 text-[0.8125rem] text-ink-muted">
                    {sparar ? a("frSparar", locale) : (utfall ?? "")}
                  </span>
                  <Button
                    variant="primary"
                    label={valdAtgard ? `${a("frBytLage", locale)}: ${a(`frAtgard_${valdAtgard.id}`, locale)}` : a("frBytLage", locale)}
                    isDisabled={!valdAtgard}
                    tooltip={valdAtgard ? undefined : text({ sv: "Välj ett nytt läge först.", en: "Choose a new status first." })}
                    isLoading={sparar}
                    onClick={() => void skicka()}
                  />
                </HStack>
              </div>
            </LayoutFooter>
          ) : undefined
        }
      />
    </Drawer>
  );
}

type Bildlage = { lage: "dold" } | { lage: "hamtar" } | { lage: "fel"; meddelande: Localized } | { lage: "klar"; url: string };

/**
 * Ärendets bilder: kundens egen och granskarens två (uppgift 2.6). Var och en på begäran och en
 * gång per öppning, som kundens i dag. Listan bär bara att de finns. Har ärendet bara kundens
 * bild ser avsnittet ut som förut.
 */
function Bilder({ arende, granskning }: Readonly<{ arende: AdminArende; granskning: Granskning | null }>) {
  const { locale } = useLocale();
  const vyer = granskning ? bildvyer(granskning) : [];
  const gallrade = granskning?.bilder_gallrade === true && vyer.length === 0;
  const granskarens = vyer.length > 0 || gallrade;
  if (!arende.har_bild && !granskarens) return null;
  const id = `fr-bild-${arende.id}`;
  return (
    <section aria-labelledby={id} className="flex flex-col gap-2">
      <h3 id={id} className="flex items-center gap-2 text-[0.875rem] font-semibold text-ink">
        <Icon icon={Bildikon} size="sm" color="secondary" />
        {a(granskarens ? "frBilder" : "frBild", locale)}
      </h3>
      {granskarens ? (
        <ul className="flex flex-col divide-y divide-ink/[0.08] border-y border-ink/[0.08]">
          {arende.har_bild ? (
            <li className="py-2.5">
              <Bild etikett={a("frBildKunden", locale)} alt={a("frBildAlt", locale)} hamta={() => hamtaBild(arende.id)} />
            </li>
          ) : null}
          {granskning
            ? vyer.map((vy: Granskningsbildvy) => (
                <li key={vy} className="py-2.5">
                  <Bild
                    etikett={a(`frBildGranskare_${vy}`, locale)}
                    alt={a(`frBildGranskareAlt_${vy}`, locale)}
                    hamta={() => hamtaGranskningsbild(arende.id, granskning.id, vy)}
                  />
                </li>
              ))
            : null}
          {gallrade ? <li className="py-2.5 text-[0.8125rem] text-ink-muted">{a("frBildGallrad", locale)}</li> : null}
        </ul>
      ) : (
        <Bild alt={a("frBildAlt", locale)} hamta={() => hamtaBild(arende.id)} />
      )}
    </section>
  );
}

/** En bild på begäran: knappen, bilden när den kommit, eller felet med ett nytt försök. */
function Bild({ etikett, alt, hamta: las }: Readonly<{ etikett?: string; alt: string; hamta: () => Promise<string> }>) {
  const { text, locale } = useLocale();
  const [bild, setBild] = useState<Bildlage>({ lage: "dold" });
  async function hamta() {
    setBild({ lage: "hamtar" });
    try {
      setBild({ lage: "klar", url: await las() });
    } catch (e) {
      setBild({ lage: "fel", meddelande: e instanceof CrmFel && e.status === 415 ? ADMIN.frBildFormat : ADMIN.frBildKundeInteHamta });
    }
  }
  const knapp =
    bild.lage === "fel" ? (
      <Button size="sm" variant="secondary" label={a("frForsokIgen", locale)} onClick={() => void hamta()} />
    ) : bild.lage !== "klar" ? (
      <Button size="sm" variant="secondary" label={a("frVisaBild", locale)} isLoading={bild.lage === "hamtar"} onClick={() => void hamta()} />
    ) : null;
  return (
    <div className="flex min-w-0 flex-col gap-2">
      {etikett ? (
        <div className="flex flex-wrap items-center justify-between gap-x-3 gap-y-1.5">
          <span className="text-[0.875rem] text-ink">{etikett}</span>
          {knapp}
        </div>
      ) : null}
      {bild.lage === "klar" ? (
        // <img> och inte next/image: en data-URL ur backenden, inget att optimera.
        // eslint-disable-next-line @next/next/no-img-element
        <img src={bild.url} alt={alt} className="max-h-80 max-w-full self-start rounded-[10px] border border-ink/12" />
      ) : bild.lage === "fel" ? (
        <div className="flex flex-wrap items-center gap-3" role="alert">
          <p className="text-[0.875rem] text-danger">{text(bild.meddelande)}</p>
          {etikett ? null : knapp}
        </div>
      ) : etikett ? null : (
        <div>{knapp}</div>
      )}
    </div>
  );
}

/**
 * Granskarens rapport i ord: det granskaren själv såg, slag, kategori och visshet, om det stämmer
 * med kundens ord, ett besked utan nästa steg, vad felet rör och när sidan granskades. Aldrig
 * kundens ord. En granskning som lämnade över säger varför; en som saknas eller inte gick att
 * läsa säger det.
 */
function Granskarensrapport({ r, olast }: Readonly<{ r: Granskning | Overlamning["rapport"]; olast: boolean }>) {
  const { text, locale } = useLocale();
  const dampad = "text-[0.8125rem] text-ink-muted";
  if (!r) return <span className={dampad}>{a(olast ? "frOvGranskningOlast" : "frOvIngenGranskning", locale)}</span>;
  if (r.utfall === "overlamning") {
    return (
      <span className="flex min-w-0 flex-col gap-1">
        <span className="break-words text-ink">
          {a("frOvGranskningLamnade", locale)}
          {r.skal ? `: ${kaText("frOvGrSkal_", r.skal, locale)}` : ""}.
        </span>
        {r.created_at ? (
          <span className={dampad}>
            <Timestamp value={r.created_at} format="relative" />
          </span>
        ) : null}
      </span>
    );
  }
  const fel = [
    r.konsolfel ? text({ sv: `${r.konsolfel} fel i konsolen`, en: `${r.konsolfel} console ${r.konsolfel === 1 ? "error" : "errors"}` }) : null,
    r.sidfel ? text({ sv: `${r.sidfel} sidfel`, en: `${r.sidfel} page ${r.sidfel === 1 ? "error" : "errors"}` }) : null
  ].filter(Boolean);
  // "Fel som rör gränssnittet." Slaget och kategorin som en mening, inte som tre lösa ord.
  const slag = r.slag ? kaText("frOvSlag_", r.slag, locale) : null;
  const kategori = r.kategori && r.kategori !== "oklart" ? kaText("frOvKat_", r.kategori, locale) : null;
  const slagOchKategori = slag
    ? kategori
      ? text({ sv: `${slag} som rör ${kategori}.`, en: `${slag} concerning ${kategori}.` })
      : text({ sv: `${slag}, oklart vad det rör.`, en: `${slag}, unclear what it concerns.` })
    : null;
  return (
    <span className="flex min-w-0 flex-col gap-1">
      {r.granskaren_sag ? <span className="whitespace-pre-wrap break-words text-ink">{r.granskaren_sag}</span> : null}
      {slagOchKategori || r.visshet ? (
        <span className={dampad}>{[slagOchKategori, r.visshet ? kaText("frOvVisshet_", r.visshet, locale) : null].filter(Boolean).join(" ")}</span>
      ) : null}
      {r.stammer_med_kunden ? <span className={dampad}>{kaText("frOvStammer_", r.stammer_med_kunden, locale)}</span> : null}
      {r.besked_utan_nasta_steg ? <span className={dampad}>{a("frOvBesked", locale)}</span> : null}
      {r.ror.length ? (
        <span className={dampad}>
          {text({ sv: "Rör", en: "Concerns" })}: {r.ror.map((x) => kaText("frOvKat_", x, locale)).join(", ")}
        </span>
      ) : null}
      {fel.length || r.created_at ? (
        <span className={dampad}>
          {fel.join(" · ")}
          {fel.length && r.created_at ? " · " : ""}
          {r.created_at ? <Timestamp value={r.created_at} format="relative" /> : null}
        </span>
      ) : null}
    </span>
  );
}

/** Ett varvläge, en eskaleringskod eller en av överlämningskortets koder med adminytans ord. En okänd kod visas som den kom. */
function kaText(prefix: "frKaLage_" | "frKaEsk_" | "frKaKunskapLage_" | "frKaSkugga_" | `frOv${string}_`, varde: string, locale: Locale): string {
  const nyckel = `${prefix}${varde}`;
  return nyckel in ADMIN ? a(nyckel, locale) : varde;
}

const GRANSKARENS_BESLUT: Record<string, Localized> = { ja: { sv: "ja", en: "yes" }, nej: { sv: "nej", en: "no" } };

/**
 * Kodgranskarens utslag på varvets rad: beslutet, och vid nej skälen i adminytans ord, så att det
 * syns varför utan att ärendet lämnats över (till exempel `sparr_utan_ifyllnad`, uppgift 5.6).
 */
function granskarensUtslag(g: NonNullable<KaVarv["granskare"]>, locale: Locale): string {
  const beslut = GRANSKARENS_BESLUT[g.beslut]?.[locale] ?? g.beslut;
  const skal = g.beslut === "nej" && g.skal?.length ? ` (${g.skal.map((s) => kaText("frOvKodNej_", s, locale)).join(", ")})` : "";
  return `${a("frKaGranskare", locale)}: ${beslut}${skal}`;
}

/**
 * Skuggläget (uppgift 6.1): vad som skulle ha publicerats, ur varvets koder och tal. Null för ett varv
 * som inte är skuggat, och för ett skuggat varv som eskalerades: där står skälet på sin egen rad.
 */
function skuggansRad(v: KaVarv, locale: Locale): string | null {
  const u = v.skugga ? v.skuggans_utfall : null;
  const utfall = typeof u?.utfall === "string" ? u.utfall : null;
  if (!u || !utfall || !SKUGGANS_UTFALL.includes(utfall)) return null;
  const tal = (namn: string) => (typeof u[namn] === "number" ? (u[namn] as number) : null);
  const filer = tal("filer");
  const form =
    filer !== null
      ? ` · ${a("frKaSkuggansForm", locale)
          .replace("{filer}", String(filer))
          .replace("{tillagda}", String(tal("tillagda") ?? 0))
          .replace("{borttagna}", String(tal("borttagna") ?? 0))}`
      : "";
  return `${kaText("frKaSkugga_", utfall, locale)}${form}`;
}

/** Skuggans utfall som har en egen text (snajp-support/app/ka/dirigent.py). */
const SKUGGANS_UTFALL = ["hade_publicerats", "publiceringen_hade_fallit", "andringen_kunde_inte_lasas", "kontrollfraga"];

function kaTon(lage: KaVarv["lage"]): Parameters<typeof Prick>[0]["ton"] {
  // Väntar på dig (uppgift 5.3) står i samma ton som det som lämnats över: en människa har nästa drag.
  // Väntar på din merge i main (uppgift 8.2b) likaså: mergen mot main är ditt tryck.
  if (lage === "eskalerad" || lage === "stoppad" || lage === "aterstalld" || lage === "vantar_manniska" || lage === "vantar_main")
    return "ockra";
  if (lage === "lost") return "mossa";
  if (lage === "hos_kunden") return "bla";
  return KA_SLUTLAGEN.includes(lage) ? "mineral" : "bla";
}

/**
 * Den kodande agentens spår för ärendet (planen 2026-12-04 del L4): ett varv per rad med
 * läget, grindens och granskarens utslag, bilderna, kostnaden och förhandsvisningen, och
 * knapparna som stoppar agenten för ärendet och pausar den för alla (planen 2026-12-13,
 * uppgift 1.9). Pausen och månadens kostnad läses ur backenden, så de står kvar efter en
 * omladdning. Inga kunders ord: underlaget visas inte, bara att det finns.
 */
function KodandeAgenten({
  arende,
  uppdatera,
  overlamningensVarv
}: Readonly<{ arende: AdminArende; uppdatera: (nytt: AdminArende) => void; /** Varvet överlämningskortet visar: dess skäl står där, inte två gånger. */ overlamningensVarv: number | null }>) {
  const { locale } = useLocale();
  const [stoppar, setStoppar] = useState(false);
  const [fel, setFel] = useState(false);
  const [agent, setAgent] = useState<Agentlage | null>(null);
  const [agentfel, setAgentfel] = useState<"las" | "paus" | null>(null);
  const [pausar, setPausar] = useState(false);
  const varv = [...(arende.ka_varv ?? [])].sort((x, y) => x.varv - y.varv);
  /** Raden "väntar på dig" (uppgift 5.3): på det varv vars ändringsbegäran en människa ska slå ihop. */
  const vantar = kaVantarPaDig(arende.ka_varv);
  const kund = arende.kalla === "kund";
  useEffect(() => {
    if (!kund) return;
    let aktiv = true;
    lasAgentlaget()
      .then((l) => aktiv && setAgent(l))
      .catch(() => aktiv && setAgentfel("las"));
    return () => {
      aktiv = false;
    };
  }, [kund]);
  const atgard = agent ? pausatgard(agent) : null;
  async function bytPaus() {
    if (!atgard || pausar) return;
    setPausar(true);
    setAgentfel(null);
    try {
      setAgent(await bytAgentpaus(atgard.pausad));
    } catch {
      setAgentfel("paus");
    } finally {
      setPausar(false);
    }
  }
  const pausEtikett = atgard?.slag === "ateruppta" ? (pausar ? "frKaAtertar" : "frKaAteruppta") : pausar ? "frKaPausar" : "frKaPausa";
  const status = agent ? agentstatus(agent) : null;
  async function stoppa() {
    setStoppar(true);
    setFel(false);
    try {
      uppdatera(await stoppaAgenten(arende.id));
    } catch {
      setFel(true);
    } finally {
      setStoppar(false);
    }
  }
  return (
    <section aria-labelledby={`fr-ka-${arende.id}`} className="flex flex-col gap-2">
      <h3 id={`fr-ka-${arende.id}`} className="text-[0.875rem] font-semibold text-ink">
        {a("frKa", locale)}
      </h3>
      {arende.kalla !== "kund" ? (
        <p className="text-[0.8125rem] text-ink-muted">{a("frKaSystem", locale)}</p>
      ) : varv.length === 0 ? (
        <p className="text-[0.8125rem] text-ink-muted">{a(agent?.pa ? "frKaIngenPa" : "frKaIngen", locale)}</p>
      ) : (
        <ol className="flex flex-col divide-y divide-ink/[0.08] border-y border-ink/[0.08]">
          {varv.map((v) => {
            /** Kunskapsfilen (uppgift 5.5): hjälpartiklarnas egen ändringsbegäran på varvets rad. */
            const kunskap = kaKunskapen(v);
            return (
            <li key={v.varv} className="flex min-w-0 flex-col gap-1 py-2.5">
              <span className="flex min-w-0 flex-wrap items-center gap-2">
                <Prick ton={kaTon(v.lage)} />
                <span className="text-[0.875rem] font-semibold text-ink">
                  {a("frKaVarv", locale)} {v.varv}
                  {v.slag === "aterstallning" ? ` · ${a("frKaAterstallning", locale)}` : ""}
                </span>
                <Badge variant={kaTon(v.lage) === "ockra" ? "yellow" : kaTon(v.lage) === "mossa" ? "green" : "neutral"} label={kaText("frKaLage_", v.lage, locale)} />
                {/* Skuggläget har en egen etikett bara när läget inte redan säger det (till exempel ett skuggat varv som eskalerades). */}
                {v.skugga && v.lage !== "skuggad" ? <Badge variant="neutral" label={a("frKaSkugga", locale)} /> : null}
              </span>
              {skuggansRad(v, locale) ? <span className="break-words text-[0.8125rem] text-ink">{skuggansRad(v, locale)}</span> : null}
              <span className="break-words text-[0.8125rem] text-ink2">
                {[
                  v.andringsbegaran ? `${a("frKaAndring", locale)} #${v.andringsbegaran}` : null,
                  kunskap
                    ? `${a("frKaKunskap", locale)}${kunskap.andringsbegaran ? ` #${kunskap.andringsbegaran}` : ""}: ${kaText("frKaKunskapLage_", kunskap.lage, locale)}`
                    : null,
                  v.grind ? a(v.grind.godkand ? "frKaGrindOk" : "frKaGrindNej", locale) : null,
                  v.granskare ? granskarensUtslag(v.granskare, locale) : null,
                  v.granskarvarv ? `${a("frKaGranskarvarv", locale)} ${v.granskarvarv}` : null,
                  v.bilder ? `${a("frKaBilder", locale)}: ${v.bilder}` : null,
                  v.forsok ? `${a("frKaForsok", locale)}: ${v.forsok}` : null,
                  varvetsKostnad(v, locale) ? `${a("frKaKostnad", locale)}: ${varvetsKostnad(v, locale)}` : null
                ]
                  .filter(Boolean)
                  .join(" · ")}
              </span>
              {v.grind && !v.grind.godkand && v.grind.brister.length > 0 ? (
                <span className="break-all font-mono text-[0.75rem] text-ink-muted">
                  {v.grind.brister
                    .slice(0, 5)
                    .map((b) => `${b.regel}: ${b.var}`)
                    .join(" · ")}
                </span>
              ) : null}
              {v.eskalering && v.varv !== overlamningensVarv ? (
                <span className="text-[0.8125rem] text-ink">
                  {a("frKaEskalering", locale)}: {kaText("frKaEsk_", v.eskalering, locale)}
                </span>
              ) : null}
              {vantar && vantar.varv === v.varv ? (
                <span className="flex min-w-0 flex-col items-start gap-1.5">
                  <span className="break-words text-[0.8125rem] text-ink">{a("frKaVantar", locale)}</span>
                  {vantar.url ? (
                    <Button
                      size="sm"
                      variant="secondary"
                      label={`${a("frKaVantarLank", locale)}${vantar.andringsbegaran ? ` #${vantar.andringsbegaran}` : ""}`}
                      endContent={<Icon icon={ExternalLink} size="sm" />}
                      href={vantar.url}
                      target="_blank"
                    />
                  ) : null}
                </span>
              ) : null}
              {kunskap?.vantar ? (
                <span className="flex min-w-0 flex-col items-start gap-1.5">
                  <span className="break-words text-[0.8125rem] text-ink">{a("frKaKunskapVantar", locale)}</span>
                  {kunskap.url ? (
                    <Button
                      size="sm"
                      variant="secondary"
                      label={`${a("frKaKunskapLank", locale)}${kunskap.andringsbegaran ? ` #${kunskap.andringsbegaran}` : ""}`}
                      endContent={<Icon icon={ExternalLink} size="sm" />}
                      href={kunskap.url}
                      target="_blank"
                    />
                  ) : null}
                </span>
              ) : null}
              {v.forhandsvisning_url ? (
                <span>
                  <Button size="sm" variant="ghost" label={a("frKaForhandsvisning", locale)} endContent={<Icon icon={ExternalLink} size="sm" />} href={v.forhandsvisning_url} target="_blank" />
                </span>
              ) : null}
              <span className="text-[0.75rem] text-ink-muted">
                <Timestamp value={v.updated_at} format="relative" />
              </span>
            </li>
            );
          })}
        </ol>
      )}
      {kaKanStoppas(arende) ? (
        <div className="flex flex-col gap-1.5 pt-1">
          <span>
            <Button size="sm" variant="secondary" label={a(stoppar ? "frKaStoppar" : "frKaStoppa", locale)} isLoading={stoppar} onClick={() => void stoppa()} />
          </span>
          <p className="text-[0.75rem] text-ink-muted">{a("frKaStoppaForklaring", locale)}</p>
          {fel ? (
            <p role="alert" className="text-[0.8125rem] text-ink">
              {a("frKaStoppFel", locale)}
            </p>
          ) : null}
        </div>
      ) : null}
      {/* Agenten för alla ärenden: läget, knappen som pausar eller återupptar, och månadens
          kostnad. Skild från stoppet ovan med en linje, eftersom stoppet bara gäller ärendet. */}
      {kund && agent && status ? (
        <div className={`flex flex-col gap-1.5 ${kaKanStoppas(arende) ? "mt-1 border-t border-ink/[0.08] pt-3" : "pt-1"}`}>
          <div className="flex flex-wrap items-start justify-between gap-x-4 gap-y-2">
            <span role="status" className="flex min-w-0 flex-1 basis-56 items-start gap-2 text-[0.8125rem] text-ink">
              <span className="flex h-[1.25rem] shrink-0 items-center">
                <Prick ton={status === "igang" ? "mossa" : status === "av" ? "mineral" : "ockra"} />
              </span>
              <span className="min-w-0">
                {a(`frKaStatus_${status}`, locale)}
                {status === "pausad" && agent.pausad_at ? (
                  <span className="text-ink-muted">
                    {" "}
                    <Timestamp value={agent.pausad_at} format="relative" />
                  </span>
                ) : null}
              </span>
            </span>
            {atgard ? <Button size="sm" variant="secondary" label={a(pausEtikett, locale)} isLoading={pausar} onClick={() => void bytPaus()} /> : null}
          </div>
          <p className="flex flex-col text-[0.75rem] text-ink-muted tabular-nums">
            {atgard ? <span>{a("frKaPausForklaring", locale)}</span> : null}
            <span>
              {a("frKaManad", locale)}: {manadensKostnad(agent, locale)}
            </span>
            {/* Räknaren (uppgift 5.4): bara när backendspåret är på, i samma månad som kostnaden. */}
            {agent.backend ? (
              <span>
                {a("frKaBackend", locale)}:{" "}
                {agent.backend.ihopslagna === 0 ? a("frKaBackendInga", locale) : backendensRad(agent.backend, a("frKaBackendVarde", locale))}
              </span>
            ) : null}
            {/* Kunskapsfilens räknare (uppgift 5.5) bredvid backendens, med samma mall: bara när kunskapsfilen är på. */}
            {agent.kunskap ? (
              <span>
                {a("frKaKunskapRaknare", locale)}:{" "}
                {agent.kunskap.ihopslagna === 0 ? a("frKaBackendInga", locale) : backendensRad(agent.kunskap, a("frKaBackendVarde", locale))}
              </span>
            ) : null}
          </p>
        </div>
      ) : null}
      {agentfel ? (
        <p role="alert" className="text-[0.8125rem] text-ink">
          {a(agentfel === "las" ? "frKaLageFel" : "frKaPausFel", locale)}
        </p>
      ) : null}
    </section>
  );
}

/**
 * Överlämningskortet (planen 2026-12-13, uppgift 2.9): det en människa får när ärendet lämnats
 * över. Skälet, granskarens bild, agentens bedömning, vad som provats, hur långt det nått, en
 * ärlig bedömning av kravet när ärendet gäller en spärr, och nästa steg med hela klickvägen ur
 * navigationens register (lib/crm/overlamning.ts). Frågan står inte här: den står ensam överst
 * i panelen. Kundens ord står inte heller här: de står i Rapporten ovanför.
 */
function Overlamningen({
  arende,
  ov,
  etikett,
  rapportOvan
}: Readonly<{ arende: AdminArende; ov: Overlamning; etikett: typeof ETIKETT_BRED | typeof ETIKETT_OVAN; /** Rapporten står under Rapporten (uppgift 2.6): den står inte två gånger. */ rapportOvan: boolean }>) {
  const { text, locale } = useLocale();
  const ikon = (i: typeof Clock) => <Icon icon={i} size="sm" color="inherit" />;
  const dampad = "text-[0.8125rem] text-ink-muted";
  const r = ov.rapport;
  const b = ov.bedomning;
  const p = ov.provat;
  const vag = klickvag(ov.steg, { nummer: arende.nummer, slug: arende.kund_tenant_slug, systemarende: ov.systemarende });
  const olasta = Array.isArray(b?.lage?.kunde_inte_lasas) ? (b!.lage.kunde_inte_lasas as unknown[]).filter((x): x is string => typeof x === "string") : [];
  // Varvet ensamt är inget prov: sorteringen kan lämna över i varv 1 innan agenten börjat.
  const gjort = [
    p.kodningar ? text({ sv: `${p.kodningar} ${p.kodningar === 1 ? "körning" : "körningar"} av agenten`, en: `${p.kodningar} ${p.kodningar === 1 ? "run" : "runs"} by the agent` }) : null,
    p.grind ? a(p.grind === "godkand" ? "frKaGrindOk" : "frKaGrindNej", locale) : null,
    p.granskare
      ? text({ sv: `kodgranskaren sa ${p.granskare}`, en: `the code reviewer said ${p.granskare === "ja" ? "yes" : "no"}` }) +
        (p.granskarens_skal.length ? ` (${p.granskarens_skal.map((s) => kaText("frOvKodNej_", s, locale)).join(", ")})` : "")
      : null,
    p.bilder ? `${a("frKaBilder", locale).toLocaleLowerCase(locale)}: ${p.bilder}` : null,
    p.hos_kunden ? text({ sv: `hos kunden ${p.hos_kunden} ${p.hos_kunden === 1 ? "gång" : "gånger"}`, en: `with the customer ${p.hos_kunden} ${p.hos_kunden === 1 ? "time" : "times"}` }) : null
  ].filter((x): x is string => Boolean(x));
  const provat = gjort.length && p.varv ? [text({ sv: `${p.varv} varv`, en: `${p.varv} ${p.varv === 1 ? "round" : "rounds"}` }), ...gjort] : gjort;
  const bedomt = b ? b.spar.length > 0 || b.arende_till_snajp || b.delas_av >= 2 || olasta.length > 0 : false;
  return (
    <MetadataList title={a("frOv", locale)} label={etikett}>
      <MetadataListItem label={a("frOvSkal", locale)} icon={ikon(Flag)}>
        <span className="break-words text-ink">{ov.skal ? kaText("frKaEsk_", ov.skal, locale) : "–"}</span>
      </MetadataListItem>

      {rapportOvan ? null : (
        <MetadataListItem label={a("frOvRapport", locale)} icon={ikon(Eye)}>
          <Granskarensrapport r={r} olast={ov.rapport_kunde_inte_lasas} />
        </MetadataListItem>
      )}

      <MetadataListItem label={a("frOvBedomning", locale)} icon={ikon(Scale)}>
        {!b ? (
          <span className={dampad}>{a("frOvIngenBedomning", locale)}</span>
        ) : !bedomt ? (
          <span className={dampad}>{a("frOvIngetSpar", locale)}</span>
        ) : (
          <span className="flex min-w-0 flex-col gap-1.5">
            {b.spar.length ? (
              <span className="flex flex-wrap gap-1.5">
                {b.spar.map((s) => (
                  <Badge key={s} variant="neutral" label={kaText("frOvSpar_", s, locale)} />
                ))}
              </span>
            ) : null}
            {b.arende_till_snajp ? <span className="text-[0.8125rem] text-ink">{a("frOvTillSnajp", locale)}</span> : null}
            {b.delas_av >= 2 ? (
              <span className="text-[0.8125rem] text-ink tabular-nums">{text({ sv: `Samma läge hos ${b.delas_av} kunder.`, en: `The same state for ${b.delas_av} customers.` })}</span>
            ) : null}
            {olasta.length ? (
              <span className={dampad}>
                {a("frOvOlast", locale)}: {olasta.map((x) => kaText("frOvOlast_", x, locale)).join(", ")}.
              </span>
            ) : null}
          </span>
        )}
      </MetadataListItem>

      <MetadataListItem label={a("frOvProvat", locale)} icon={ikon(ListChecks)}>
        <span className={provat.length ? "break-words text-ink" : dampad}>{provat.length ? provat.join(" · ") : a(b ? "frOvIngetProvat" : "frOvIngetStartat", locale)}</span>
      </MetadataListItem>

      <MetadataListItem label={a("frOvLagen", locale)} icon={ikon(Route)}>
        <span className="flex min-w-0 flex-col gap-1">
          {OV_LAGEN.map((l) => (
            <span key={l} className="flex items-center gap-2 text-[0.875rem] text-ink">
              <Prick ton={ov.lagen[l] ? "mossa" : "mineral"} />
              <span className="min-w-0">
                {a(`frOvLage_${l}`, locale)}: <span className={ov.lagen[l] ? "text-ink" : "text-ink-muted"}>{a(ov.lagen[l] ? "frOvJa" : "frOvInteAn", locale)}</span>
              </span>
            </span>
          ))}
        </span>
      </MetadataListItem>

      {kontrollenIMain(ov) ? (
        <MetadataListItem label={a("frOvMain", locale)} icon={ikon(ListChecks)}>
          <span className="flex min-w-0 flex-col gap-1">
            {OV_MAIN_VILLKOR.map((v) => {
              const km = kontrollenIMain(ov)!;
              const delas = v === "andra_kunder" && !km[v] && km.delas_av > 1 ? ` (${a("frOvMainDelas", locale).replace("{n}", String(km.delas_av))})` : "";
              return (
                <span key={v} className="flex items-center gap-2 text-[0.875rem] text-ink">
                  <Prick ton={km[v] ? "mossa" : "ockra"} />
                  <span className="min-w-0">
                    {a(`frOvMain_${v}`, locale)}:{" "}
                    <span className={km[v] ? "text-ink" : "text-ink-muted"}>{a(km[v] ? "frOvMainHoll" : "frOvMainHollInte", locale)}</span>
                    {delas}
                  </span>
                </span>
              );
            })}
          </span>
        </MetadataListItem>
      ) : null}

      {ov.regler.length ? (
        <MetadataListItem label={a("frOvRegel", locale)} icon={ikon(Scale)}>
          <span className="flex min-w-0 flex-col gap-2.5">
            {ov.regler.map((regel) => (
              <span key={regel.krav} className="flex min-w-0 flex-col gap-1">
                <span className="flex flex-wrap items-center gap-2">
                  <span className="text-[0.875rem] font-semibold text-ink">{kaText("frOvKrav_", regel.krav, locale)}</span>
                  <Badge variant={regel.grund === "snajps_val" ? "neutral" : "blue"} label={kaText("frOvGrund_", regel.grund, locale)} />
                </span>
                <span className="break-words text-[0.8125rem] leading-[1.5] text-ink2">{kaText("frOvRegelText_", regel.krav, locale)}</span>
              </span>
            ))}
          </span>
        </MetadataListItem>
      ) : null}

      <MetadataListItem label={a("frOvNasta", locale)} icon={ikon(ArrowRight)}>
        <span className="flex min-w-0 flex-col gap-1.5">
          <span className="break-words text-ink">{kaText("frOvSteg_", ov.steg, locale)}</span>
          <ol aria-label={a("frOvKlickvag", locale)} className="flex flex-wrap items-center gap-x-1.5 gap-y-1 text-[0.8125rem]">
            {vag.map((del, i) => (
              <li key={`${i}-${del.sv}`} className="flex items-center gap-1.5">
                {i > 0 ? (
                  <span aria-hidden className="text-ink-muted">
                    ›
                  </span>
                ) : null}
                <span className="font-semibold text-ink">{text(del)}</span>
              </li>
            ))}
          </ol>
        </span>
      </MetadataListItem>
    </MetadataList>
  );
}

/** Händelserna i tidsordning, med vem som ser dem: kunden, eller bara Snajp. */
function Handelser({ arende }: Readonly<{ arende: AdminArende }>) {
  const { locale } = useLocale();
  if (arende.handelser.length === 0) return null;
  const handelser = [...arende.handelser].sort((x, y) => x.tid.localeCompare(y.tid));
  return (
    <section aria-labelledby={`fr-handelser-${arende.id}`} className="flex flex-col gap-2">
      <h3 id={`fr-handelser-${arende.id}`} className="text-[0.875rem] font-semibold text-ink">
        {a("frHandelser", locale)}
      </h3>
      <ol className="flex flex-col divide-y divide-ink/[0.08] border-y border-ink/[0.08]">
        {handelser.map((h, i) => (
          <li key={`${h.tid}-${i}`} className="flex min-w-0 items-start justify-between gap-3 py-2.5">
            <span className="flex min-w-0 flex-col gap-0.5">
              <span className="text-[0.875rem] text-ink">{h.status ? lagesnamn(h.status, locale) : dataetikett("frTyp_", h.typ, locale)}</span>
              {h.meddelande ? <span className="whitespace-pre-wrap break-words text-[0.8125rem] text-ink2">{handelsetext(h.meddelande, locale)}</span> : null}
              <span className="text-[0.75rem] text-ink-muted">
                <Timestamp value={h.tid} format="relative" />
                {h.aktor ? ` · ${dataetikett("frAktor_", aktorNyckel(h.aktor), locale)}` : ""}
              </span>
            </span>
            <span className="shrink-0">
              <Badge variant={h.synlig_for_kund ? "green" : "neutral"} label={a(h.synlig_for_kund ? "frKundenSer" : "frBaraSnajp", locale)} />
            </span>
          </li>
        ))}
      </ol>
    </section>
  );
}
