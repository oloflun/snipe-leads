"use client";

import { useEffect, useState } from "react";
import {
  ArrowLeftRight,
  AtSign,
  Banknote,
  CalendarClock,
  CalendarDays,
  Check,
  CircleDot,
  FileText,
  Hash,
  Inbox,
  LifeBuoy,
  Percent,
  Receipt,
  Tag,
  UserRound,
  Wallet,
  type LucideIcon
} from "lucide-react";
import { Button } from "@astryxdesign/core/Button";
import { Drawer, DrawerHeader } from "@astryxdesign/core/Drawer";
import { Icon } from "@astryxdesign/core/Icon";
import { Layout, LayoutContent, LayoutFooter } from "@astryxdesign/core/Layout";
import { MetadataList, MetadataListItem } from "@astryxdesign/core/MetadataList";
import { HStack } from "@astryxdesign/core/Stack";
import { Objektikon, useSkrivratt, useSmal } from "@/components/crm/app/kit";
import { Flaggrad, Kvittostatus, useFelanmalan } from "@/components/crm/app/kvitton/delar";
import { Godkannande, godkannDirekt } from "@/components/crm/app/kvitton/Godkannande";
import { CrmFel } from "@/lib/crm/api";
import { kvittoAnrop } from "@/lib/crm/kvittoanrop";
import { I_GRANSKNING, arIntakt, datumKort, kallaText, kategoriAv, kronor, namnAv, radbelopp, saknadeFalt, satsEtikett, vantar, type Kvitto } from "@/lib/crm/kvitton";
import { useLocale, type Localized } from "@/lib/i18n";

const ETIKETT_BRED = { position: "start" as const, width: 150 };
const ETIKETT_SMAL = { position: "start" as const, width: 128 };

type Utfall = { ton: "bra" | "fel"; text: Localized };

/**
 * Underlagets panel (steg 5.13), i bolagets form (DESIGN-CRM.md § Postens panel): en Drawer
 * från höger, 520 px, med fälten i grupper och besluten i foten. Styrs av adressen
 * (`?kvitto=<id>`) i den vy den öppnas från.
 *
 * - Varför underlaget väntar: anmärkningen, flaggorna och förfallodagen (KV-31, KV-34, KV-54).
 * - Underlaget och källan: allt listan bär om det (KV-74).
 * - Godkänn (KV-35, KV-78): direkt när inget saknas, annars dialogen med bara de fält som
 *   saknas. Är en kundfaktura / Är ett kvitto (KV-36, KV-79) bara i granskningskön.
 * - Felanmälan med underlaget i mejlet (KV-13).
 *
 * Skrivningarna går till kundens riktiga underlag: läsrollen och kundbesöket stängs av med
 * skälet (`useSkrivratt`), eftersom kvittoproxyn varken stoppar läsrollen eller märker test.
 */
export function KvittoPanel({ kvitto, stang, andrat }: Readonly<{ kvitto: Kvitto | null; stang: () => void; andrat: () => Promise<void> | void }>) {
  const { text, locale } = useLocale();
  const smal = useSmal();
  const skriv = useSkrivratt();
  const felanmalan = useFelanmalan();
  const ETIKETT = smal ? ETIKETT_SMAL : ETIKETT_BRED;
  const [arbetar, setArbetar] = useState<"godkann" | "riktning" | null>(null);
  const [utfall, setUtfall] = useState<Utfall | null>(null);
  const [dialog, setDialog] = useState<Kvitto | null>(null);

  useEffect(() => {
    setUtfall(null);
    setArbetar(null);
  }, [kvitto?.id]);

  const ikon = (i: LucideIcon) => <Icon icon={i} size="sm" color="inherit" />;
  const rad = (etikett: Localized, i: LucideIcon, innehall: React.ReactNode) => (
    <MetadataListItem label={text(etikett)} icon={ikon(i)}>
      {innehall ?? <span className="text-ink-muted">{text({ sv: "Saknas", en: "Missing" })}</span>}
    </MetadataListItem>
  );

  async function godkann() {
    if (!kvitto || arbetar) return;
    if (saknadeFalt(kvitto).length) {
      setDialog(kvitto);
      return;
    }
    setArbetar("godkann");
    setUtfall(null);
    const fel = await godkannDirekt(kvitto);
    setArbetar(null);
    if (fel) return setUtfall({ ton: "fel", text: fel.fel });
    setUtfall({ ton: "bra", text: { sv: "Underlaget är godkänt.", en: "The document is approved." } });
    await andrat();
  }

  async function bytRiktning() {
    if (!kvitto || arbetar) return;
    setArbetar("riktning");
    setUtfall(null);
    try {
      await kvittoAnrop(`/${encodeURIComponent(kvitto.id)}/riktning`, { method: "POST", body: JSON.stringify({ riktning: arIntakt(kvitto) ? "kostnad" : "intakt" }) });
      setUtfall({
        ton: "bra",
        text: arIntakt(kvitto) ? { sv: "Underlaget räknas nu som ett kvitto.", en: "The document now counts as a receipt." } : { sv: "Underlaget räknas nu som en kundfaktura.", en: "The document now counts as a customer invoice." }
      });
      await andrat();
    } catch (e) {
      setUtfall({ ton: "fel", text: e instanceof CrmFel ? e.text : { sv: "Det gick inte att byta. Försök igen.", en: "Could not change it. Try again." } });
    } finally {
      setArbetar(null);
    }
  }

  const titel = kvitto ? text(namnAv(kvitto)) : text({ sv: "Underlaget", en: "The document" });
  const intakt = kvitto ? arIntakt(kvitto) : false;
  const iKon = kvitto ? vantar(kvitto) : false;
  const kanBytas = kvitto?.status === I_GRANSKNING;
  const betalstatus =
    kvitto?.betalstatus === "betald" ? text({ sv: "Betald", en: "Paid" }) : kvitto?.betalstatus === "obetald" ? text({ sv: "Obetald", en: "Unpaid" }) : null;

  return (
    <>
      <Drawer isOpen={kvitto != null} onOpenChange={(o) => !o && stang()} label={titel} width={520} hasScrim={false}>
        <Layout
          header={
            <DrawerHeader
              hasDivider={false}
              startContent={<Objektikon objekt="kvitton" storlek={32} />}
              title={<span className="crm-postnamn">{titel}</span>}
              subtitle={
                kvitto ? (
                  <span className="mt-1 inline-flex flex-wrap items-center gap-2">
                    <Kvittostatus kvitto={kvitto} />
                    <span className={`text-[0.875rem] font-semibold tabular-nums ${intakt ? "text-moss" : "text-ink"}`}>{radbelopp(kvitto, locale)}</span>
                  </span>
                ) : undefined
              }
              onOpenChange={(o) => !o && stang()}
            />
          }
          content={
            <LayoutContent padding={0}>
              <div data-autofocus tabIndex={-1} className="crm-autofokus">
                {kvitto ? (
                  <div className="crm-panelinnehall border-t border-ink/[0.08] px-5 pb-6 pt-5">
                    <div className="flex flex-col gap-6">
                      {iKon && (kvitto.anmarkning || (kvitto.flaggor ?? []).length || kvitto.forfallodatum) ? (
                        <section className="crm-kallkort flex flex-col gap-2.5 rounded-[16px] p-4" aria-label={text({ sv: "Varför underlaget väntar", en: "Why the document is waiting" })}>
                          <p className="text-[0.875rem] font-semibold text-ink">{text({ sv: "Varför det väntar på dig", en: "Why it is waiting for you" })}</p>
                          {kvitto.anmarkning ? <p className="text-[0.875rem] leading-6 text-ink2">{kvitto.anmarkning}</p> : null}
                          <Flaggrad flaggor={kvitto.flaggor} />
                          {kvitto.forfallodatum ? (
                            <p className="text-[0.8125rem] text-ink-muted">
                              {text({ sv: "Förfaller", en: "Due" })} {datumKort(kvitto.forfallodatum, locale)}
                            </p>
                          ) : null}
                        </section>
                      ) : null}

                      <MetadataList title={text({ sv: "Underlag", en: "Document" })} label={ETIKETT}>
                        {rad({ sv: "Typ", en: "Type" }, Receipt, intakt ? text({ sv: "Kundfaktura, intäkt", en: "Customer invoice, income" }) : text({ sv: "Kvitto, utlägg", en: "Receipt, expense" }))}
                        {rad({ sv: "Datum", en: "Date" }, CalendarDays, kvitto.datum ? <span className="tabular-nums">{kvitto.datum}</span> : null)}
                        {rad(intakt ? { sv: "Kund", en: "Customer" } : { sv: "Leverantör", en: "Supplier" }, UserRound, kvitto.motpart)}
                        {rad({ sv: "Belopp", en: "Amount" }, Banknote, kvitto.brutto != null ? <span className="tabular-nums">{kronor(kvitto.brutto, locale)}</span> : null)}
                        {kvitto.belopp_original ? rad({ sv: "Originalbelopp", en: "Original amount" }, Banknote, <span className="tabular-nums">{kvitto.belopp_original}</span>) : null}
                        {rad({ sv: "Moms", en: "VAT" }, Percent, kvitto.momssats != null ? satsEtikett(kvitto.momssats) : null)}
                        {intakt ? null : rad({ sv: "Kategori", en: "Category" }, Tag, kvitto.kategori ? text(kategoriAv(kvitto)) : null)}
                        {rad({ sv: "Betalning", en: "Payment" }, Wallet, betalstatus)}
                        {kvitto.forfallodatum ? rad({ sv: "Förfaller", en: "Due" }, CalendarClock, <span className="tabular-nums">{kvitto.forfallodatum}</span>) : null}
                        {kvitto.dokumentnummer ? rad({ sv: "Dokumentnummer", en: "Document number" }, Hash, <span className="tabular-nums">{kvitto.dokumentnummer}</span>) : null}
                        {!iKon ? rad({ sv: "Status", en: "Status" }, CircleDot, kvitto.anmarkning || text({ sv: "Klar, med verifikatförslag", en: "Done, with a voucher suggestion" })) : null}
                      </MetadataList>

                      <MetadataList title={text({ sv: "Källa", en: "Source" })} label={ETIKETT}>
                        {rad({ sv: "Kom in som", en: "Came in as" }, Inbox, text(kallaText(kvitto.kalla)))}
                        {kvitto.mejl_avsandare ? rad({ sv: "Avsändare", en: "Sender" }, AtSign, <span className="break-all">{kvitto.mejl_avsandare}</span>) : null}
                        {kvitto.mejl_amne ? rad({ sv: "Ämne", en: "Subject" }, FileText, kvitto.mejl_amne) : null}
                        {kvitto.filnamn && kvitto.kalla !== "mejl" ? rad({ sv: "Fil", en: "File" }, FileText, <span className="break-all">{kvitto.filnamn}</span>) : null}
                      </MetadataList>

                      {kvitto.intern_notering ? (
                        <p className="text-[0.8125rem] leading-6 text-ink-muted">
                          <span className="font-semibold text-ink2">{text({ sv: "Kvittohanterarens anteckning: ", en: "The receipt agent's note: " })}</span>
                          {kvitto.intern_notering}
                        </p>
                      ) : null}

                      <p className="flex flex-wrap items-center gap-x-2 gap-y-1 text-[0.8125rem] text-ink-muted">
                        <Icon icon={LifeBuoy} size="xsm" color="inherit" />
                        {text({ sv: "Fel i avläsningen?", en: "Wrong reading?" })}
                        <a href={felanmalan(kvitto)} className="font-semibold text-ink underline underline-offset-4 hover:text-ink2">
                          {text({ sv: "Anmäl det", en: "Report it" })}
                        </a>
                      </p>
                    </div>
                  </div>
                ) : null}
              </div>
            </LayoutContent>
          }
          footer={
            kvitto ? (
              <LayoutFooter>
                <div className="flex flex-col gap-2">
                  <p role="status" className={`min-h-0 text-[0.8125rem] leading-5 ${utfall?.ton === "fel" ? "text-danger" : "text-ink-muted"}`}>
                    {utfall ? text(utfall.text) : ""}
                  </p>
                  {iKon ? (
                    <HStack gap={2} justify="end" vAlign="center" wrap="wrap">
                      {kanBytas ? (
                        <Button
                          variant="ghost"
                          label={intakt ? text({ sv: "Är ett kvitto", en: "Is a receipt" }) : text({ sv: "Är en kundfaktura", en: "Is a customer invoice" })}
                          icon={<Icon icon={ArrowLeftRight} size="sm" />}
                          isLoading={arbetar === "riktning"}
                          isDisabled={!skriv.far || arbetar === "godkann"}
                          tooltip={skriv.skal ?? undefined}
                          onClick={() => void bytRiktning()}
                        />
                      ) : null}
                      <Button
                        variant="primary"
                        label={saknadeFalt(kvitto).length ? text({ sv: "Fyll i och godkänn", en: "Fill in and approve" }) : text({ sv: "Godkänn", en: "Approve" })}
                        icon={<Icon icon={Check} size="sm" />}
                        isLoading={arbetar === "godkann"}
                        isDisabled={!skriv.far || arbetar === "riktning"}
                        tooltip={skriv.skal ?? undefined}
                        onClick={() => void godkann()}
                      />
                    </HStack>
                  ) : null}
                </div>
              </LayoutFooter>
            ) : undefined
          }
        />
      </Drawer>
      <Godkannande
        kvitto={dialog}
        stang={() => setDialog(null)}
        klart={() => {
          setDialog(null);
          setUtfall({ ton: "bra", text: { sv: "Underlaget är godkänt.", en: "The document is approved." } });
          void andrat();
        }}
      />
    </>
  );
}
