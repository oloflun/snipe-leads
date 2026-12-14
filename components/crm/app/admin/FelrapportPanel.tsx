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
 */

import { useEffect, useState } from "react";
import { Clock, ExternalLink, FileText, Hash, Image as Bildikon, LayoutPanelLeft, Link2, UserRound, Users } from "lucide-react";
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
  statuskropp,
  validera,
  KA_SLUTLAGEN,
  type AdminArende,
  type AtgardId,
  type KaVarv,
  type Valideringsfel
} from "@/lib/admin/plattformsarenden";
import { lageston } from "@/lib/crm/adminfelrapporter";
import { bytAgentpaus, bytLage, hamtaBild, lasAgentlaget, stoppaAgenten } from "@/lib/crm/adminfelrapportanrop";
import { agentstatus, manadensKostnad, pausatgard, varvetsKostnad, type Agentlage } from "@/lib/crm/kodandeagent";
import { CrmFel } from "@/lib/crm/api";
import { useLocale, type Locale, type Localized } from "@/lib/i18n";

const ETIKETT_BRED = { position: "start" as const, width: 150 };
const ETIKETT_SMAL = { position: "start" as const, width: 128 };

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
                    <MetadataList title={demo ? text({ sv: "Förfrågan", en: "Request" }) : text({ sv: "Rapporten", en: "The report" })} label={ETIKETT}>
                      <MetadataListItem label={a("frGjorde", locale)} icon={ikon(FileText)}>
                        <span className="whitespace-pre-wrap break-words text-ink">{arende.gjorde}</span>
                      </MetadataListItem>
                      <MetadataListItem label={a("frHande", locale)} icon={ikon(FileText)}>
                        <span className="whitespace-pre-wrap break-words text-ink">{arende.hande}</span>
                      </MetadataListItem>
                      {arende.vantade ? (
                        <MetadataListItem label={a("frVantade", locale)} icon={ikon(FileText)}>
                          <span className="whitespace-pre-wrap break-words text-ink">{arende.vantade}</span>
                        </MetadataListItem>
                      ) : null}
                    </MetadataList>

                    {arende.har_bild ? <Bild key={arende.id} arendeId={arende.id} /> : null}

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

                    {utanKund ? null : <KodandeAgenten key={arende.id} arende={arende} uppdatera={uppdatera} />}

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

/** Kundens bild, på begäran och en gång per öppning, som i dagens. Listan bär bara att den finns. */
function Bild({ arendeId }: Readonly<{ arendeId: string }>) {
  const { text, locale } = useLocale();
  const [bild, setBild] = useState<Bildlage>({ lage: "dold" });
  async function hamta() {
    setBild({ lage: "hamtar" });
    try {
      setBild({ lage: "klar", url: await hamtaBild(arendeId) });
    } catch (e) {
      setBild({ lage: "fel", meddelande: e instanceof CrmFel && e.status === 415 ? ADMIN.frBildFormat : ADMIN.frBildKundeInteHamta });
    }
  }
  return (
    <section aria-labelledby={`fr-bild-${arendeId}`} className="flex flex-col gap-2">
      <h3 id={`fr-bild-${arendeId}`} className="flex items-center gap-2 text-[0.875rem] font-semibold text-ink">
        <Icon icon={Bildikon} size="sm" color="secondary" />
        {a("frBild", locale)}
      </h3>
      {bild.lage === "klar" ? (
        // <img> och inte next/image: en data-URL ur backenden, inget att optimera.
        // eslint-disable-next-line @next/next/no-img-element
        <img src={bild.url} alt={a("frBildAlt", locale)} className="max-h-80 max-w-full rounded-[10px] border border-ink/12" />
      ) : bild.lage === "fel" ? (
        <div className="flex flex-wrap items-center gap-3" role="alert">
          <p className="text-[0.875rem] text-danger">{text(bild.meddelande)}</p>
          <Button size="sm" variant="secondary" label={a("frForsokIgen", locale)} onClick={() => void hamta()} />
        </div>
      ) : (
        <div>
          <Button size="sm" variant="secondary" label={a("frVisaBild", locale)} isLoading={bild.lage === "hamtar"} onClick={() => void hamta()} />
        </div>
      )}
    </section>
  );
}

/** Ett varvläge eller en eskaleringskod med adminytans ord. En okänd kod visas som den kom. */
function kaText(prefix: "frKaLage_" | "frKaEsk_", varde: string, locale: Locale): string {
  const nyckel = `${prefix}${varde}`;
  return nyckel in ADMIN ? a(nyckel, locale) : varde;
}

function kaTon(lage: KaVarv["lage"]): Parameters<typeof Prick>[0]["ton"] {
  if (lage === "eskalerad" || lage === "stoppad" || lage === "aterstalld") return "ockra";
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
function KodandeAgenten({ arende, uppdatera }: Readonly<{ arende: AdminArende; uppdatera: (nytt: AdminArende) => void }>) {
  const { locale } = useLocale();
  const [stoppar, setStoppar] = useState(false);
  const [fel, setFel] = useState(false);
  const [agent, setAgent] = useState<Agentlage | null>(null);
  const [agentfel, setAgentfel] = useState<"las" | "paus" | null>(null);
  const [pausar, setPausar] = useState(false);
  const varv = [...(arende.ka_varv ?? [])].sort((x, y) => x.varv - y.varv);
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
          {varv.map((v) => (
            <li key={v.varv} className="flex min-w-0 flex-col gap-1 py-2.5">
              <span className="flex min-w-0 flex-wrap items-center gap-2">
                <Prick ton={kaTon(v.lage)} />
                <span className="text-[0.875rem] font-semibold text-ink">
                  {a("frKaVarv", locale)} {v.varv}
                  {v.slag === "aterstallning" ? ` · ${a("frKaAterstallning", locale)}` : ""}
                </span>
                <Badge variant={kaTon(v.lage) === "ockra" ? "yellow" : kaTon(v.lage) === "mossa" ? "green" : "neutral"} label={kaText("frKaLage_", v.lage, locale)} />
              </span>
              <span className="break-words text-[0.8125rem] text-ink2">
                {[
                  v.andringsbegaran ? `${a("frKaAndring", locale)} #${v.andringsbegaran}` : null,
                  v.grind ? a(v.grind.godkand ? "frKaGrindOk" : "frKaGrindNej", locale) : null,
                  v.granskare ? `${a("frKaGranskare", locale)}: ${v.granskare.beslut}` : null,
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
              {v.eskalering ? (
                <span className="text-[0.8125rem] text-ink">
                  {a("frKaEskalering", locale)}: {kaText("frKaEsk_", v.eskalering, locale)}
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
          ))}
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
              {h.meddelande ? <span className="whitespace-pre-wrap break-words text-[0.8125rem] text-ink2">{h.meddelande}</span> : null}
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
