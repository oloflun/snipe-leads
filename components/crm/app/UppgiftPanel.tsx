"use client";

import { useEffect, useState } from "react";
import {
  ArrowRight,
  Banknote,
  Briefcase,
  Building2,
  CalendarCheck,
  CalendarClock,
  CalendarX2,
  CheckCheck,
  Clock,
  Hash,
  Handshake,
  Mail,
  Pencil,
  Percent,
  Phone,
  RotateCcw,
  Tag,
  Trash2,
  UserRound,
  type LucideIcon
} from "lucide-react";
import { Badge } from "@astryxdesign/core/Badge";
import { Button } from "@astryxdesign/core/Button";
import { Drawer, DrawerHeader } from "@astryxdesign/core/Drawer";
import { Icon } from "@astryxdesign/core/Icon";
import { IconButton } from "@astryxdesign/core/IconButton";
import { Layout, LayoutContent, LayoutFooter } from "@astryxdesign/core/Layout";
import { MetadataList, MetadataListItem } from "@astryxdesign/core/MetadataList";
import { Skeleton } from "@astryxdesign/core/Skeleton";
import { HStack } from "@astryxdesign/core/Stack";
import { Timestamp } from "@astryxdesign/core/Timestamp";
import { Lankpiller, Objektikon, Personchip, Postchip, Prick, Relationsetikett, useSkrivratt, useSmal } from "@/components/crm/app/kit";
import { crmAnrop, dagtext, idagLokalt, orgnrVisning, type Bolag, type Person } from "@/lib/crm/api";
import { belopp, type Affar, type Affarssteg } from "@/lib/crm/affar";
import { lokalDag, type Uppgift } from "@/lib/crm/uppgift";
import { useLocale, type Localized } from "@/lib/i18n";

const ETIKETT_BRED = { position: "start" as const, width: 150 };
const ETIKETT_SMAL = { position: "start" as const, width: 128 };

type Kopplat = { bolag: Bolag | null; person: Person | null; affar: Affar | null; steg: Affarssteg | null };

/** De poster uppgiften hör till, hämtade när panelen öppnas. Ett uppslag som faller lämnar bara sin sektion tom. */
function useKopplat(uppgift: Uppgift | null): { kopplat: Kopplat | null; laddar: boolean } {
  const [kopplat, setKopplat] = useState<Kopplat | null>(null);
  const [laddar, setLaddar] = useState(false);
  const id = uppgift?.id ?? null;
  useEffect(() => {
    if (!uppgift) {
      setKopplat(null);
      return;
    }
    let levande = true;
    setLaddar(true);
    const hamta = <T,>(vag: string | null) => (vag ? crmAnrop<T>(vag).catch(() => null) : Promise.resolve(null));
    void Promise.all([
      hamta<Bolag>(uppgift.company_id ? `/v1/companies/${encodeURIComponent(uppgift.company_id)}` : null),
      hamta<Person>(uppgift.person_id ? `/v1/people/${encodeURIComponent(uppgift.person_id)}` : null),
      hamta<Affar>(uppgift.deal_id ? `/v1/deals/${encodeURIComponent(uppgift.deal_id)}` : null)
    ]).then(async ([bolag, person, affar]) => {
      // Affären bär bara stegets id: stegen hämtas bara när det finns en affär.
      const stegen = affar?.stage_id ? await hamta<{ data: Affarssteg[] }>("/v1/deal-stages") : null;
      // Hör uppgiften bara till en affär hämtas affärens bolag, så att panelen ändå visar kunden.
      const bolagViaAffar = !bolag && affar?.company_id ? await hamta<Bolag>(`/v1/companies/${encodeURIComponent(affar.company_id)}`) : null;
      if (!levande) return;
      setKopplat({ bolag: bolag ?? bolagViaAffar, person, affar, steg: stegen?.data.find((s) => s.id === affar?.stage_id) ?? null });
      setLaddar(false);
    });
    return () => {
      levande = false;
    };
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [id]);
  return { kopplat, laddar };
}

/**
 * Uppgiftens panel (Antons punkt 8, 2026-11-28): uppgiften och det den hör till,
 * affären och kunden, i samma vy. Samma form som bolagets panel (DESIGN-CRM.md §
 * Postens panel): en Drawer från höger, 520 px, med fält i grupper och en fot.
 * Listan ligger kvar bakom; posterna går att öppna härifrån.
 */
export function UppgiftPanel({
  uppgift,
  bas,
  stang,
  andra,
  bocka,
  taBort
}: Readonly<{
  uppgift: Uppgift | null;
  bas: string;
  stang: () => void;
  andra: (u: Uppgift) => void;
  bocka: (u: Uppgift, klar: boolean) => void;
  taBort: (u: Uppgift) => void;
}>) {
  const { text, locale } = useLocale();
  const smal = useSmal();
  const skriv = useSkrivratt();
  const ETIKETT = smal ? ETIKETT_SMAL : ETIKETT_BRED;
  const { kopplat, laddar } = useKopplat(uppgift);
  const idag = idagLokalt();
  const klar = uppgift?.status === "done";
  const titel = uppgift?.title ?? text({ sv: "Utan titel", en: "Untitled" });

  const ikon = (i: LucideIcon) => <Icon icon={i} size="sm" color="inherit" />;
  const rad = (etikett: Localized, i: LucideIcon, innehall: React.ReactNode) => (
    <MetadataListItem label={text(etikett)} icon={ikon(i)}>
      {innehall ?? <span className="text-ink-muted">{text({ sv: "Saknas", en: "Missing" })}</span>}
    </MetadataListItem>
  );
  const oppna = (etikett: Localized, href: string) => (
    <div className="pt-1">
      <Button size="sm" variant="ghost" label={text(etikett)} endContent={<Icon icon={ArrowRight} size="sm" />} href={href} />
    </div>
  );

  const dag = uppgift?.due_at ? lokalDag(uppgift.due_at) : null;
  const sen = !klar && dag != null && dag < idag;
  const forfaller = dag ? (
    <span className={`inline-flex items-center gap-1.5 tabular-nums ${sen ? "text-danger" : dag === idag ? "font-semibold text-ink" : "text-ink2"}`}>
      <Icon icon={sen ? CalendarX2 : CalendarClock} size="xsm" color="inherit" />
      {dag === idag ? text({ sv: "I dag", en: "Today" }) : dagtext(dag, locale, true)}
      {sen ? <span className="sr-only">{text({ sv: ", har passerat", en: ", has passed" })}</span> : null}
    </span>
  ) : null;

  const b = kopplat?.bolag ?? null;
  const p = kopplat?.person ?? null;
  const a = kopplat?.affar ?? null;
  const personnamn = p ? [p.first_name, p.last_name].filter(Boolean).join(" ") || text({ sv: "Namnlös person", en: "Unnamed person" }) : null;
  const stegton = kopplat?.steg?.type === "won" ? "mossa" : kopplat?.steg?.type === "lost" ? "mineral" : "bla";
  const harKoppling = uppgift && (uppgift.company_id || uppgift.person_id || uppgift.deal_id);

  return (
    <Drawer
      isOpen={uppgift != null}
      onOpenChange={(o) => !o && stang()}
      label={uppgift ? titel : text({ sv: "Uppgiften", en: "The task" })}
      width={520}
      hasScrim={false}
    >
      <Layout
        header={
          <DrawerHeader
            hasDivider={false}
            startContent={<Objektikon objekt="uppgifter" storlek={32} />}
            title={<span className={`crm-postnamn ${klar ? "text-ink-muted line-through" : ""}`}>{titel}</span>}
            subtitle={
              uppgift ? (
                <span className="mt-1 inline-flex flex-wrap items-center gap-2">
                  {klar ? (
                    <Badge variant="green" label={text({ sv: "Klar", en: "Done" })} icon={<Prick ton="mossa" />} />
                  ) : uppgift.status === "in_progress" ? (
                    <Badge variant="blue" label={text({ sv: "Påbörjad", en: "In progress" })} icon={<Prick ton="bla" />} />
                  ) : (
                    <Badge variant="neutral" label={text({ sv: "Att göra", en: "To do" })} />
                  )}
                  {forfaller}
                </span>
              ) : undefined
            }
            endContent={
              uppgift ? (
                <IconButton
                  label={text({ sv: "Ändra uppgiften", en: "Edit the task" })}
                  icon={<Icon icon={Pencil} size="sm" />}
                  variant="ghost"
                  isDisabled={!skriv.far}
                  tooltip={skriv.skal ?? undefined}
                  onClick={() => andra(uppgift)}
                />
              ) : undefined
            }
            onOpenChange={(o) => !o && stang()}
          />
        }
        content={
          <LayoutContent padding={0}>
            <div data-autofocus tabIndex={-1} className="crm-autofokus">
              {uppgift ? (
                <div className="crm-panelinnehall border-t border-ink/[0.08] px-5 pb-6 pt-5">
                  <div className="flex flex-col gap-6">
                    <MetadataList title={text({ sv: "Uppgift", en: "Task" })} label={ETIKETT}>
                      {uppgift.description ? (
                        <MetadataListItem label={text({ sv: "Beskrivning", en: "Description" })} icon={ikon(Tag)}>
                          <span className="whitespace-pre-wrap break-words text-ink">{uppgift.description}</span>
                        </MetadataListItem>
                      ) : null}
                      {rad({ sv: "Ansvarig", en: "Owner" }, UserRound, uppgift.owner ? <Personchip namn={uppgift.owner} vikt="lugn" /> : null)}
                      {rad({ sv: "Förfaller", en: "Due" }, CalendarClock, forfaller ?? <span className="text-ink-muted">{text({ sv: "Ingen dag", en: "No date" })}</span>)}
                      {klar && uppgift.completed_at ? rad({ sv: "Klar", en: "Done" }, CalendarCheck, <Timestamp value={uppgift.completed_at} format="relative" />) : null}
                      {uppgift.created_at ? rad({ sv: "Skapad", en: "Created" }, Clock, <Timestamp value={uppgift.created_at} format="relative" />) : null}
                    </MetadataList>

                    {!harKoppling ? (
                      <p className="text-[0.875rem] text-ink-muted">
                        {text({ sv: "Uppgiften hör inte till något bolag, någon person eller affär.", en: "The task does not belong to a company, person or deal." })}
                      </p>
                    ) : laddar && !kopplat ? (
                      <div className="flex flex-col gap-4" role="status" aria-busy="true" aria-label={text({ sv: "Hämtar det uppgiften hör till", en: "Loading what the task belongs to" })}>
                        {Array.from({ length: 5 }, (_, i) => (
                          <div key={i} className="flex items-center gap-4">
                            <Skeleton width={110} height={10} radius="rounded" index={i} />
                            <Skeleton width={`${30 + ((i * 13) % 40)}%`} height={10} radius="rounded" index={i} />
                          </div>
                        ))}
                      </div>
                    ) : (
                      <>
                        {a ? (
                          <div className="flex flex-col gap-1">
                            <MetadataList title={text({ sv: "Affär", en: "Deal" })} label={ETIKETT}>
                              {rad({ sv: "Affär", en: "Deal" }, Handshake, <span className="font-semibold text-ink">{a.name ?? text({ sv: "Namnlös affär", en: "Unnamed deal" })}</span>)}
                              {rad(
                                { sv: "Steg", en: "Stage" },
                                Briefcase,
                                kopplat?.steg ? (
                                  <span className="inline-flex items-center gap-2">
                                    <Prick ton={stegton} />
                                    {kopplat.steg.name}
                                  </span>
                                ) : null
                              )}
                              {rad({ sv: "Belopp", en: "Amount" }, Banknote, belopp(a.amount, a.currency, locale))}
                              {rad({ sv: "Sannolikhet", en: "Probability" }, Percent, a.probability != null ? text({ sv: `${a.probability} %`, en: `${a.probability}%` }) : null)}
                              {rad({ sv: "Väntat avslut", en: "Expected close" }, CalendarClock, a.expected_close_date ? dagtext(a.expected_close_date, locale, true) : null)}
                            </MetadataList>
                            {oppna({ sv: "Öppna affären", en: "Open the deal" }, `${bas}/affarer?affar=${encodeURIComponent(a.id)}`)}
                          </div>
                        ) : null}

                        {b ? (
                          <div className="flex flex-col gap-1">
                            <MetadataList title={text({ sv: "Kund", en: "Customer" })} label={ETIKETT}>
                              {rad({ sv: "Bolag", en: "Company" }, Building2, <Postchip namn={b.name ?? text({ sv: "Namnlöst bolag", en: "Unnamed company" })} href={`${bas}/bolag?bolag=${encodeURIComponent(b.id)}`} />)}
                              {rad({ sv: "Org.nr", en: "Org. no." }, Hash, b.org_number ? <span className="tabular-nums">{orgnrVisning(b.org_number)}</span> : null)}
                              {rad({ sv: "Relation", en: "Relation" }, Tag, <Relationsetikett relation={b.relation} />)}
                              {rad({ sv: "Telefon", en: "Phone" }, Phone, b.phone ? <Lankpiller slag="telefon" varde={b.phone} passiv={!!b.do_not_contact} /> : null)}
                              {rad({ sv: "E-post", en: "Email" }, Mail, b.email ? <Lankpiller slag="epost" varde={b.email} passiv={!!b.do_not_contact} /> : null)}
                            </MetadataList>
                            {oppna({ sv: "Öppna bolaget", en: "Open the company" }, `${bas}/bolag?bolag=${encodeURIComponent(b.id)}`)}
                          </div>
                        ) : null}

                        {p ? (
                          <div className="flex flex-col gap-1">
                            <MetadataList title={text({ sv: "Person", en: "Person" })} label={ETIKETT}>
                              {rad({ sv: "Namn", en: "Name" }, UserRound, <Personchip namn={personnamn ?? ""} href={`${bas}/personer?person=${encodeURIComponent(p.id)}`} />)}
                              {rad({ sv: "Titel", en: "Title" }, Briefcase, p.title)}
                              {rad({ sv: "E-post", en: "Email" }, Mail, p.email ? <Lankpiller slag="epost" varde={p.email} passiv={!!p.do_not_contact} /> : null)}
                            </MetadataList>
                            {oppna({ sv: "Öppna personen", en: "Open the person" }, `${bas}/personer?person=${encodeURIComponent(p.id)}`)}
                          </div>
                        ) : null}

                        {!a && !b && !p ? (
                          <p className="text-[0.875rem] text-ink-muted">
                            {text({ sv: "Posterna uppgiften hör till gick inte att hämta.", en: "The records the task belongs to could not be loaded." })}
                          </p>
                        ) : null}
                      </>
                    )}
                  </div>
                </div>
              ) : null}
            </div>
          </LayoutContent>
        }
        footer={
          uppgift ? (
            <LayoutFooter>
              <HStack gap={2} justify="end" vAlign="center">
                <Button
                  label={text({ sv: "Ta bort", en: "Delete" })}
                  variant="ghost"
                  icon={<Icon icon={Trash2} size="sm" />}
                  isDisabled={!skriv.far}
                  tooltip={skriv.skal ?? undefined}
                  onClick={() => taBort(uppgift)}
                />
                <Button
                  label={klar ? text({ sv: "Öppna igen", en: "Reopen" }) : text({ sv: "Markera som klar", en: "Mark as done" })}
                  variant="primary"
                  icon={<Icon icon={klar ? RotateCcw : CheckCheck} size="sm" />}
                  isDisabled={!skriv.far}
                  tooltip={skriv.skal ?? undefined}
                  onClick={() => bocka(uppgift, !klar)}
                />
              </HStack>
            </LayoutFooter>
          ) : undefined
        }
      />
    </Drawer>
  );
}
