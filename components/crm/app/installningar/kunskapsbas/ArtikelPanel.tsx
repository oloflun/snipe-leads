"use client";

import { BookOpen, Boxes, CalendarClock, CalendarX2, Clock, ExternalLink, Globe, Layers, Tag, Trash2, type LucideIcon } from "lucide-react";
import { Badge } from "@astryxdesign/core/Badge";
import { Button } from "@astryxdesign/core/Button";
import { Drawer, DrawerHeader } from "@astryxdesign/core/Drawer";
import { Icon } from "@astryxdesign/core/Icon";
import { Layout, LayoutContent, LayoutFooter } from "@astryxdesign/core/Layout";
import { MetadataList, MetadataListItem } from "@astryxdesign/core/MetadataList";
import { HStack } from "@astryxdesign/core/Stack";
import { Timestamp } from "@astryxdesign/core/Timestamp";
import { Objektikon, useSmal, type Skrivratt } from "@/components/crm/app/kit";
import { KATEGORI, vard } from "@/components/settings/WebbplatsForslag";
import { dagtext, idagLokalt } from "@/lib/crm/api";
import { Belagglista } from "@/components/crm/app/installningar/kunskapsbas/Belagg";
import { arOgranskad, type Artikel } from "@/lib/crm/foretaget";
import { slagnamn } from "@/lib/crm/saljfakta";
import { useLocale, type Localized } from "@/lib/i18n";

const ETIKETT_BRED = { position: "start" as const, width: 150 };
const ETIKETT_SMAL = { position: "start" as const, width: 128 };

/** Har artikeln slutat gälla: efter dagen lämnar sökningen inte ut den till agenten (SU-125). */
export const harGattUt = (a: Pick<Artikel, "giltig_till">) => a.giltig_till != null && a.giltig_till.slice(0, 10) < idagLokalt();

/**
 * En artikel i kunskapsbasen (steg 5.2, `?artikel=<id>`): samma form som
 * uppgiftens panel, en Drawer från höger på 520 px. Huvudet bär rubriken med
 * kategorin och märkena (Exempel, Har slutat gälla), gruppen Artikel bär
 * kategori, källa, slutdag och när den lades till, och texten står i sin helhet
 * som agenten läser den. Foten har Ta bort, som går genom en bekräftelse.
 *
 * Ingen Ändra: backenden har ingen väg att ändra en artikel (bara lägga till och
 * ta bort), så en ändring är en ny artikel och den gamla borttagen.
 *
 * Säljfakta (P7) bär också slag, produkt och belägg: varje faktum med sitt
 * citat ur sidan. En artikel med märket "från webbplatsen" (`ursprung:
 * webbplats`) lades till direkt ur onboardingens hämtning utan att kunden
 * granskat den; panelen säger det och Ta bort står i foten (p7.md, kravet för
 * att `KB_SALJ_DIREKT_TILLAGG` får stå på).
 */
export function ArtikelPanel({
  artikel,
  stang,
  taBort,
  skriv
}: Readonly<{ artikel: Artikel | null; stang: () => void; taBort: (a: Artikel) => void; skriv: Skrivratt }>) {
  const { text, locale } = useLocale();
  const smal = useSmal();
  const ETIKETT = smal ? ETIKETT_SMAL : ETIKETT_BRED;
  const kategori = artikel?.category ? KATEGORI[artikel.category] : undefined;
  const utgangen = artikel ? harGattUt(artikel) : false;
  const ogranskad = artikel ? arOgranskad(artikel) : false;
  const slag = slagnamn(artikel?.slag);
  const belagg = artikel?.belagg ?? [];
  const tecken = (artikel?.content.length ?? 0).toLocaleString(locale === "sv" ? "sv-SE" : "en-GB");
  const ikon = (i: LucideIcon) => <Icon icon={i} size="sm" color="inherit" />;
  const rad = (etikett: Localized, i: LucideIcon, innehall: React.ReactNode) => (
    <MetadataListItem label={text(etikett)} icon={ikon(i)}>
      {innehall ?? <span className="text-ink-muted">{text({ sv: "Saknas", en: "Missing" })}</span>}
    </MetadataListItem>
  );

  return (
    <Drawer isOpen={artikel != null} onOpenChange={(o) => !o && stang()} label={artikel?.title ?? text({ sv: "Artikeln", en: "The article" })} width={520} hasScrim={false}>
      <Layout
        header={
          <DrawerHeader
            hasDivider={false}
            startContent={<Objektikon ikon={BookOpen} ton="mossa" storlek={32} />}
            title={<span className="crm-postnamn">{artikel?.title}</span>}
            subtitle={
              artikel ? (
                <span className="mt-1 inline-flex flex-wrap items-center gap-2">
                  {kategori ? <Badge variant="neutral" label={text(kategori)} /> : null}
                  {artikel.is_placeholder ? <Badge variant="yellow" label={text({ sv: "Exempel", en: "Example" })} /> : null}
                  {ogranskad ? <Badge variant="blue" label={text({ sv: "Från webbplatsen", en: "From the website" })} /> : null}
                  {utgangen ? <Badge variant="red" label={text({ sv: "Har slutat gälla", en: "No longer valid" })} /> : null}
                </span>
              ) : undefined
            }
            onOpenChange={(o) => !o && stang()}
          />
        }
        content={
          <LayoutContent padding={0}>
            <div data-autofocus tabIndex={-1} className="crm-autofokus">
              {artikel ? (
                <div className="crm-panelinnehall border-t border-ink/[0.08] px-5 pb-6 pt-5">
                  <div className="flex flex-col gap-6">
                    <MetadataList title={text({ sv: "Artikel", en: "Article" })} label={ETIKETT}>
                      {rad({ sv: "Kategori", en: "Category" }, Tag, kategori ? text(kategori) : (artikel.category ?? null))}
                      {slag ? rad({ sv: "Slag", en: "Kind" }, Layers, text(slag)) : null}
                      {slag ? rad({ sv: "Gäller", en: "Applies to" }, Boxes, artikel.produkt ?? text({ sv: "Hela företaget", en: "The whole company" })) : null}
                      {rad(
                        { sv: "Källa", en: "Source" },
                        Globe,
                        artikel.source_url ? (
                          <a
                            href={artikel.source_url}
                            target="_blank"
                            rel="noopener noreferrer"
                            className="inline-flex max-w-full items-center gap-1 underline decoration-dotted underline-offset-4 hover:decoration-solid"
                          >
                            <span className="truncate">{vard(artikel.source_url)}</span>
                            <Icon icon={ExternalLink} size="xsm" color="inherit" />
                            <span className="sr-only">{text({ sv: "(öppnas i en ny flik)", en: "(opens in a new tab)" })}</span>
                          </a>
                        ) : (
                          <span className="text-ink2">{text({ sv: "Uppladdad eller skriven här", en: "Uploaded or written here" })}</span>
                        )
                      )}
                      {rad(
                        { sv: "Gäller till", en: "Valid until" },
                        utgangen ? CalendarX2 : CalendarClock,
                        artikel.giltig_till ? (
                          <span className="flex flex-col">
                            <span className={`tabular-nums ${utgangen ? "text-danger" : "text-ink2"}`}>{dagtext(artikel.giltig_till.slice(0, 10), locale, true)}</span>
                            {utgangen ? (
                              <span className="text-[0.8125rem] text-ink-muted">{text({ sv: "Agenterna svarar inte längre ur den.", en: "The agents no longer answer from it." })}</span>
                            ) : null}
                          </span>
                        ) : (
                          <span className="text-ink2">{text({ sv: "Tills vidare", en: "Until further notice" })}</span>
                        )
                      )}
                      {artikel.created_at ? rad({ sv: "Tillagd", en: "Added" }, Clock, <Timestamp value={artikel.created_at} format="relative" />) : null}
                    </MetadataList>
                    {ogranskad ? (
                      <p className="text-[0.875rem] leading-6 text-ink2">
                        {text({
                          sv: "Lades till direkt ur er webbplats när ni kom igång, utan att någon granskat den. Iris får den märkt som ogranskad, och supportagenten söker inte i den. Stämmer något inte: ta bort artikeln. Godkänner ni senare en ändring av den räknas den som granskad.",
                          en: "Added directly from your website when you got started, without anyone reviewing it. Iris gets it marked as unreviewed, and the support agent does not search it. If something is wrong: delete the article. If you later approve a change to it, it counts as reviewed."
                        })}
                      </p>
                    ) : artikel.ursprung === "forslag" ? (
                      <p className="text-[0.875rem] leading-6 text-ink-muted">
                        {text({ sv: "Ett förslag ur er webbplats som ni lagt till.", en: "A suggestion from your website that you added." })}
                      </p>
                    ) : null}
                    {belagg.length > 0 ? (
                      <section aria-labelledby="kb-artikel-belagg" className="flex flex-col gap-2">
                        <h3 id="kb-artikel-belagg" className="font-sans text-[0.875rem] font-semibold tracking-normal text-ink">
                          {belagg.length === 1 ? text({ sv: "Faktan och citatet ur sidan", en: "The fact and the quote from the page" }) : text({ sv: `${belagg.length} fakta och citaten ur sidorna`, en: `${belagg.length} facts and the quotes from the pages` })}
                        </h3>
                        <Belagglista belagg={belagg} />
                      </section>
                    ) : null}
                    {artikel.is_placeholder ? (
                      <p className="text-[0.875rem] leading-6 text-ink-muted">
                        {text({
                          sv: "Exempelartiklarna finns bara i en testarbetsyta och försvinner när ni lägger till egna.",
                          en: "The example articles exist only in a test workspace and disappear when you add your own."
                        })}
                      </p>
                    ) : null}
                    <section aria-labelledby="kb-artikel-text" className="flex flex-col gap-2">
                      <h3 id="kb-artikel-text" className="font-sans text-[0.875rem] font-semibold tracking-normal text-ink">
                        {text({ sv: "Texten agenterna svarar ur", en: "The text the agents answer from" })}
                      </h3>
                      <p className="crm-kallkort whitespace-pre-wrap break-words rounded-[12px] px-3.5 py-3 text-[0.875rem] leading-6 text-ink">{artikel.content}</p>
                      <p className="text-[0.8125rem] tabular-nums text-ink-muted">
                        {text({ sv: `${tecken} tecken`, en: `${tecken} characters` })}
                      </p>
                    </section>
                  </div>
                </div>
              ) : null}
            </div>
          </LayoutContent>
        }
        footer={
          artikel ? (
            <LayoutFooter>
              <HStack gap={2} justify="end" vAlign="center">
                <Button
                  label={text({ sv: "Ta bort artikeln", en: "Delete the article" })}
                  variant="ghost"
                  icon={<Icon icon={Trash2} size="sm" />}
                  isDisabled={!skriv.far}
                  tooltip={skriv.skal ?? undefined}
                  onClick={() => taBort(artikel)}
                />
              </HStack>
            </LayoutFooter>
          ) : undefined
        }
      />
    </Drawer>
  );
}
