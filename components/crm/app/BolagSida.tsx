"use client";

import { useCallback, useEffect, useState } from "react";
import NextLink from "next/link";
import { usePathname, useRouter, useSearchParams } from "next/navigation";
import { ArrowLeft, ArrowRight, CalendarCheck, CalendarDays, Handshake, History, Inbox, LayoutGrid, Mail, Paperclip, Pencil, Plug, Users, type LucideIcon } from "lucide-react";
import { Badge } from "@astryxdesign/core/Badge";
import { Button } from "@astryxdesign/core/Button";
import { Card } from "@astryxdesign/core/Card";
import { EmptyState } from "@astryxdesign/core/EmptyState";
import { Icon } from "@astryxdesign/core/Icon";
import { Skeleton } from "@astryxdesign/core/Skeleton";
import { Tab, TabList } from "@astryxdesign/core/TabList";
import { Text } from "@astryxdesign/core/Text";
import { BolagFormular, type Bolagsfalt } from "@/components/crm/app/BolagFormular";
import { Affarslista, BolagKallflik, BolagOversikt, BolagPersonlista, BolagSnabbval, grannvagar, useBolagsdelar } from "@/components/crm/app/BolagPanel";
import { Bilagor } from "@/components/crm/app/Bilagor";
import { Felruta, Sida } from "@/components/crm/app/Sida";
import { Tidslinje } from "@/components/crm/app/Tidslinje";
import { Meddelande, Tradhuvud, Tradlista, Tradpanel, Tradrad, Tradskelett, Tradtom, Tradvy, useEnspalt } from "@/components/crm/app/Tradvy";
import { Objektikon, Privatpersonetikett, Relationsetikett, Skrivknapp, useSkrivratt, useSmal } from "@/components/crm/app/kit";
import { crmAnrop, orgnrVisning, type Bolag } from "@/lib/crm/api";
import { irisAnrop } from "@/lib/crm/iris/anrop";
import type { Trad } from "@/lib/leads/konversationer";
import { MOTES_FORM, MOTES_LAGE, moteTid, type MotesForm, type MotesLage } from "@/lib/leads/mote";
import { useLocale, type Localized } from "@/lib/i18n";

/** Helsidans flikar: panelens fem, och Affärer, Möten och Mejl (planen 2026-12-04, del I steg 4). */
const FLIKAR = ["oversikt", "personer", "affarer", "moten", "mejl", "historik", "filer", "kalla"] as const;
type Flik = (typeof FLIKAR)[number];
const FLIKNAMN: Record<Flik, { namn: Localized; ikon: LucideIcon }> = {
  oversikt: { namn: { sv: "Översikt", en: "Overview" }, ikon: LayoutGrid },
  personer: { namn: { sv: "Personer", en: "People" }, ikon: Users },
  affarer: { namn: { sv: "Affärer", en: "Deals" }, ikon: Handshake },
  moten: { namn: { sv: "Möten", en: "Meetings" }, ikon: CalendarDays },
  mejl: { namn: { sv: "Mejl", en: "Email" }, ikon: Mail },
  historik: { namn: { sv: "Historik", en: "History" }, ikon: History },
  filer: { namn: { sv: "Filer", en: "Files" }, ikon: Paperclip },
  kalla: { namn: { sv: "Källa", en: "Source" }, ikon: Plug }
};

/** `GET /v1/companies/{id}/threads` (crm_v1_tidslinje.py). */
type Bolagstrad = { kind: "conversation" | "ticket"; id: string; lead_id: string | null; subject: string | null; last_at: string; state: string | null; messages: number | null; channel: string | null };
/** `GET /v1/companies/{id}/meetings`. `status` är API:ts namn på mötets läge. */
type Bolagsmote = {
  id: string;
  status: string;
  starts_at: string | null;
  ends_at: string | null;
  timezone: string | null;
  format: MotesForm | null;
  participant_name: string | null;
  conversation_id: string | null;
  lead_id: string;
  deal_id: string | null;
};

/** API:ts lägen tillbaka till mötets egna (migration 179), för etiketterna i lib/leads/mote.ts. */
const LAGE_IN: Record<string, MotesLage> = {
  negotiating: "forhandlas",
  confirmed: "bekraftad",
  invited: "inbjuden",
  accepted: "accepterad",
  rescheduling: "ombokas",
  cancelled: "avbokad",
  held: "genomford",
  no_show: "uteblev",
  no_time: "utan_tid"
};

function useHamta<T>(vag: string | null): { data: T | null; fel: unknown; igen: () => void } {
  const [lage, setLage] = useState<{ vag: string | null; data: T | null; fel: unknown }>({ vag: null, data: null, fel: null });
  const [omgang, setOmgang] = useState(0);
  useEffect(() => {
    if (!vag) return;
    let aktuell = true;
    crmAnrop<T>(vag)
      .then((data) => aktuell && setLage({ vag, data, fel: null }))
      .catch((fel) => aktuell && setLage({ vag, data: null, fel }));
    return () => {
      aktuell = false;
    };
  }, [vag, omgang]);
  const igen = useCallback(() => setOmgang((n) => n + 1), []);
  return lage.vag === vag ? { data: lage.data, fel: lage.fel, igen } : { data: null, fel: null, igen };
}

/**
 * Bolaget som helsida (planen 2026-12-04, del I steg 4, antagande 12): `<bas>/bolag/<id>`, med
 * flikarna Översikt, Personer, Affärer, Möten, Mejl, Historik, Filer och Källa. Flikarnas innehåll
 * är panelens egna delar (BolagPanel.tsx); Affärer, Möten och Mejl är nya. Mejl är läsande: tråden
 * visas med trådkomponenten, och svaret skrivs i Konversationer eller Ärenden, dit en länk leder.
 * Fliken står i adressen (`?flik=`), och den öppna tråden (`?trad=`), så att de står kvar efter en
 * omladdning. Grindas på tillägget som de andra sidorna under Kunder (KraverTillagg i sidan).
 */
export function BolagSida({ id, bas: basProp }: Readonly<{ id: string; bas?: string }>) {
  const { text } = useLocale();
  const smal = useSmal();
  const skriv = useSkrivratt();
  const params = useSearchParams();
  const router = useRouter();
  const vag = usePathname() ?? `/dashboard/bolag/${id}`;
  const vagar = grannvagar(vag);
  const bas = basProp ?? vagar.bas;
  const flikParam = params?.get("flik");
  const flik: Flik = (FLIKAR as readonly string[]).includes(flikParam ?? "") ? (flikParam as Flik) : "oversikt";

  const svar = useHamta<Bolag>(`/v1/companies/${encodeURIComponent(id)}`);
  const [andrat, setAndrat] = useState<Bolag | null>(null);
  const bolag = andrat && andrat.id === id ? andrat : svar.data;
  const delar = useBolagsdelar(bolag);
  const [formular, setFormular] = useState<{ fokus: Bolagsfalt | null } | null>(null);

  const satt = (andring: Record<string, string | null>) => {
    const q = new URLSearchParams(params?.toString() ?? "");
    for (const [k, v] of Object.entries(andring)) {
      if (v) q.set(k, v);
      else q.delete(k);
    }
    const fraga = q.toString();
    router.replace(fraga ? `${vag}?${fraga}` : vag, { scroll: false });
  };

  const namn = bolag?.name ?? text({ sv: "Namnlöst bolag", en: "Unnamed company" });
  const redigera = (falt?: Bolagsfalt) => setFormular({ fokus: falt ?? null });

  if (svar.fel && !bolag) {
    return (
      <Sida objekt="bolag" rubrik={text({ sv: "Bolag", en: "Company" })} utfyllnad="sida">
        <div className="pt-4">
          <Felruta fel={svar.fel} igen={<Button size="sm" label={text({ sv: "Försök igen", en: "Try again" })} onClick={svar.igen} />} />
        </div>
      </Sida>
    );
  }

  return (
    <Sida
      objekt="bolag"
      rubrik={bolag ? namn : text({ sv: "Bolag", en: "Company" })}
      utfyllnad="sida"
      atgarder={
        <>
          <Button
            variant="ghost"
            size="sm"
            label={text({ sv: "Alla bolag", en: "All companies" })}
            icon={<Icon icon={ArrowLeft} size="sm" />}
            isIconOnly={smal}
            tooltip={smal ? text({ sv: "Alla bolag", en: "All companies" }) : undefined}
            href={vagar.bolag}
          />
          <Button
            variant="secondary"
            size="sm"
            label={text({ sv: "Redigera", en: "Edit" })}
            icon={<Icon icon={Pencil} size="sm" />}
            isIconOnly={smal}
            isDisabled={!bolag || !skriv.far}
            tooltip={skriv.skal ?? (smal ? text({ sv: "Redigera", en: "Edit" }) : undefined)}
            onClick={() => redigera()}
          />
        </>
      }
    >
      {/* Flikraden tar bladets bredd och rullar bara när flikarna inte får plats (telefon): TabList sköter
          det själv när den har bredden. I vyraden fick den bara sitt innehålls bredd och rullade redan på 1440. */}
      <div className="crm-panelflikar w-full pt-1">
        <TabList value={flik} onChange={(v) => satt({ flik: v === "oversikt" ? null : String(v), trad: null })} hasDivider role="tablist">
          {FLIKAR.map((f) => (
            <Tab
              key={f}
              value={f}
              panelId="crm-bolagsflik"
              label={text(FLIKNAMN[f].namn)}
              icon={smal ? undefined : <Icon icon={FLIKNAMN[f].ikon} size="sm" />}
              endContent={
                f === "personer" && delar.personer ? (
                  <span className="crm-flikantal tabular-nums">{delar.personer.length}</span>
                ) : f === "filer" && delar.antalFiler ? (
                  <span className="crm-flikantal tabular-nums">{delar.antalFiler}</span>
                ) : undefined
              }
            />
          ))}
        </TabList>
      </div>
      <div className="flex flex-col gap-4 pt-4">
        {bolag ? (
          <div className="flex flex-wrap items-center justify-between gap-3">
            <span className="inline-flex flex-wrap items-center gap-2">
              {bolag.org_number ? <span className="text-[0.875rem] tabular-nums text-ink-muted">{orgnrVisning(bolag.org_number)}</span> : null}
              <Relationsetikett relation={bolag.relation} />
              {bolag.private_person ? <Privatpersonetikett /> : null}
              {delar.kontaktaInte ? <Badge variant="error" label={text({ sv: "Kontakta inte", en: "Do not contact" })} /> : null}
            </span>
            <BolagSnabbval bolag={bolag} delar={delar} />
          </div>
        ) : null}
        <div id="crm-bolagsflik" role="tabpanel">
          {!bolag ? (
            <Card padding={5} className="crm-kort">
              <div className="flex flex-col gap-4" role="status" aria-busy="true" aria-label={text({ sv: "Hämtar bolaget", en: "Loading the company" })}>
                {Array.from({ length: 7 }, (_, i) => (
                  <Skeleton key={i} width={`${40 + ((i * 13) % 40)}%`} height={10} radius="rounded" index={i} />
                ))}
              </div>
            </Card>
          ) : flik === "mejl" ? (
            <Mejlflik bolag={bolag} bas={bas} vald={params?.get("trad") ?? null} valj={(t) => satt({ trad: t })} />
          ) : (
            <Card padding={5} className="crm-kort">
              {flik === "oversikt" ? <BolagOversikt bolag={bolag} delar={delar} redigera={redigera} vagar={vagar} /> : null}
              {flik === "personer" ? <BolagPersonlista personer={delar.personer} personerVag={vagar.personer} /> : null}
              {flik === "affarer" ? <Affarsflik bolag={bolag} delar={delar} affarerVag={vagar.affarer} /> : null}
              {flik === "moten" ? <Motesflik bolag={bolag} bas={bas} affarerVag={vagar.affarer} /> : null}
              {flik === "historik" ? (
                <Tidslinje
                  objekt="companies"
                  id={bolag.id}
                  andrad={bolag.updated_at}
                  harLead={(delar.iris?.leads.length ?? 0) > 0}
                  bolagAndrat={(b) => {
                    setAndrat(b);
                    delar.lasOmIris();
                  }}
                />
              ) : null}
              {flik === "filer" ? <Bilagor objekt="companies" id={bolag.id} andrat={delar.setAntalFiler} /> : null}
              {flik === "kalla" ? <BolagKallflik bolag={bolag} sparrVag={vagar.sparrar} uppdaterat={setAndrat} /> : null}
            </Card>
          )}
        </div>
      </div>

      <BolagFormular
        oppen={formular != null && bolag != null}
        bolag={bolag}
        fokus={formular?.fokus}
        stang={() => setFormular(null)}
        oppnaPost={(annat) => {
          setFormular(null);
          router.push(`${vagar.bolag}/${encodeURIComponent(annat)}`);
        }}
        sparat={(b) => {
          setFormular(null);
          setAndrat(b);
        }}
      />
    </Sida>
  );
}

/** Affärer: bolagets affärer, öppna först, med steg och belopp, och Ny affär. Var och en öppnas på tavlan. */
function Affarsflik({ bolag, delar, affarerVag }: Readonly<{ bolag: Bolag; delar: ReturnType<typeof useBolagsdelar>; affarerVag: string }>) {
  const { text } = useLocale();
  const skriv = useSkrivratt();
  const nyAffar = text({ sv: "Ny affär", en: "New deal" });
  if (delar.affarer == null) return <Skeleton width="60%" height={10} radius="rounded" />;
  return (
    <div className="flex flex-col gap-4">
      {delar.affarer.length === 0 ? (
        <EmptyState
          isCompact
          icon={<Icon icon={Handshake} size="lg" color="secondary" />}
          title={text({ sv: "Inga affärer med bolaget än", en: "No deals with the company yet" })}
          description={text({
            sv: "En affär skapas här eller på tavlan, och av sig själv när ett möte med bolagets lead bekräftas.",
            en: "A deal is created here or on the board, and by itself when a meeting with the company's lead is confirmed."
          })}
        />
      ) : (
        <div className="flex flex-col items-start gap-3">
          <Affarslista affarer={delar.affarer} steg={delar.steg} affarerVag={affarerVag} />
        </div>
      )}
      {bolag.private_person ? null : skriv.far ? (
        <div>
          <Button variant="secondary" size="sm" label={nyAffar} href={`${affarerVag}?nybolag=${encodeURIComponent(bolag.id)}`} />
        </div>
      ) : (
        <Skrivknapp skriv={skriv} className="crm-lagg-till self-start" onClick={() => undefined}>
          {nyAffar}
        </Skrivknapp>
      )}
    </div>
  );
}

/** Möten: bolagets möten, de kommande först. Ett möte med en konversation öppnar den. */
function Motesflik({ bolag, bas, affarerVag }: Readonly<{ bolag: Bolag; bas: string; affarerVag: string }>) {
  const { text, locale } = useLocale();
  const svar = useHamta<{ data: Bolagsmote[] }>(`/v1/companies/${encodeURIComponent(bolag.id)}/meetings`);
  if (svar.fel && !svar.data) return <Felruta fel={svar.fel} igen={<Button size="sm" label={text({ sv: "Försök igen", en: "Try again" })} onClick={svar.igen} />} />;
  if (!svar.data) return <Skeleton width="60%" height={10} radius="rounded" />;
  if (svar.data.data.length === 0) {
    return (
      <EmptyState
        isCompact
        icon={<Icon icon={CalendarDays} size="lg" color="secondary" />}
        title={text({ sv: "Inga möten med bolaget", en: "No meetings with the company" })}
        description={text({
          sv: "Ett möte står här när ett av bolagets leads tackat ja till en tid, eller när någon angett Möte bokat.",
          en: "A meeting shows up here when one of the company's leads has accepted a time, or when someone has set Meeting booked."
        })}
      />
    );
  }
  return (
    <ul className="-mx-2 flex flex-col">
      {svar.data.data.map((m) => {
        const lage = LAGE_IN[m.status];
        const tid = moteTid({ start: m.starts_at, slut: m.ends_at, tidszon: m.timezone ?? "Europe/Stockholm" }, locale);
        const delar = [lage ? text(MOTES_LAGE[lage]) : m.status, m.format && m.format !== "oklar" ? text(MOTES_FORM[m.format]) : null, m.participant_name].filter(Boolean);
        const innehall = (
          <>
            <Objektikon ikon={CalendarCheck} ton="ockra" storlek={24} />
            <span className="flex min-w-0 flex-1 flex-col">
              <span className="truncate text-[0.875rem] font-semibold text-ink">{tid ?? text({ sv: "Tid saknas", en: "No time set" })}</span>
              <span className="line-clamp-2 text-[0.8125rem] text-ink-muted">{delar.join(" · ")}</span>
            </span>
            {m.deal_id ? (
              <NextLink href={`${affarerVag}?affar=${encodeURIComponent(m.deal_id)}`} className="crm-tidslinje-lank shrink-0 text-[0.8125rem] text-ink2">
                {text({ sv: "Affären", en: "The deal" })}
              </NextLink>
            ) : null}
          </>
        );
        return (
          <li key={m.id} className="flex items-center gap-2">
            {m.conversation_id ? (
              <NextLink href={`${bas}/leads/konversationer?trad=${encodeURIComponent(m.conversation_id)}`} className="crm-synkrad flex min-h-11 min-w-0 flex-1 items-center gap-3 rounded-[10px] px-2 py-2 no-underline">
                {innehall}
              </NextLink>
            ) : (
              <div className="flex min-h-11 min-w-0 flex-1 items-center gap-3 px-2 py-2">{innehall}</div>
            )}
          </li>
        );
      })}
    </ul>
  );
}

/**
 * Mejl: bolagets trådar till vänster och den valda tråden till höger, läsande. En konversation med
 * Iris visas med trådkomponenten; svaret skrivs i Konversationer. Ett supportärende öppnas i Ärenden.
 */
function Mejlflik({ bolag, bas, vald, valj }: Readonly<{ bolag: Bolag; bas: string; vald: string | null; valj: (id: string | null) => void }>) {
  const { text } = useLocale();
  const enspalt = useEnspalt();
  const svar = useHamta<{ data: Bolagstrad[] }>(`/v1/companies/${encodeURIComponent(bolag.id)}/threads`);
  const tradar = svar.data?.data ?? [];
  const oppen = tradar.find((t) => t.id === vald) ?? null;

  if (svar.fel && !svar.data) return <Felruta fel={svar.fel} igen={<Button size="sm" label={text({ sv: "Försök igen", en: "Try again" })} onClick={svar.igen} />} />;
  if (svar.data && tradar.length === 0) {
    return (
      <Card padding={5} className="crm-kort">
        <EmptyState
          isCompact
          icon={<Icon icon={Inbox} size="lg" color="secondary" />}
          title={text({ sv: "Inga mejl med bolaget", en: "No email with the company" })}
          description={text({
            sv: "Konversationer med bolagets leads hos Iris och supportärenden från bolagets personer står här.",
            en: "Conversations with the company's leads at Iris and support cases from the company's people show up here."
          })}
        />
      </Card>
    );
  }
  return (
    <Card padding={0} className="crm-kort overflow-hidden">
      <div className="flex h-[min(42rem,calc(100dvh-14rem))] min-h-[24rem]">
        <Tradvy
          oppen={oppen != null}
          lista={
            !svar.data ? (
              <Tradskelett rader={3} label={text({ sv: "Hämtar trådarna", en: "Loading the threads" })} />
            ) : (
              <Tradlista etikett={text({ sv: "Bolagets trådar", en: "The company's threads" })}>
                <ul className="flex flex-col gap-1">
                  {tradar.map((t) => (
                    <Tradrad
                      key={`${t.kind}:${t.id}`}
                      id={`bolagstrad-${t.id}`}
                      namn={t.subject ?? (t.kind === "conversation" ? text({ sv: "Konversation med Iris", en: "Conversation with Iris" }) : text({ sv: "Supportärende", en: "Support case" }))}
                      tid={t.last_at}
                      utdrag={t.kind === "conversation" ? text({ sv: "Iris", en: "Iris" }) : text({ sv: "Support", en: "Support" })}
                      vald={t.id === vald}
                      onValj={() => valj(t.id)}
                    />
                  ))}
                </ul>
              </Tradlista>
            )
          }
          trad={
            oppen ? (
              oppen.kind === "conversation" ? (
                <Konversationslasare trad={oppen} bas={bas} tillbaka={enspalt ? () => valj(null) : null} />
              ) : (
                <Tradtom>
                  <div className="flex max-w-[28rem] flex-col items-center gap-3 text-center">
                    <Text>{text({ sv: "Supportärendet läses och besvaras i Ärenden.", en: "The support case is read and answered in Cases." })}</Text>
                    <Button variant="secondary" size="sm" label={text({ sv: "Öppna i Ärenden", en: "Open in Cases" })} endContent={<Icon icon={ArrowRight} size="sm" />} href={`${bas}/support/arenden?arende=${encodeURIComponent(oppen.id)}`} />
                    {enspalt ? <Button variant="ghost" size="sm" label={text({ sv: "Tillbaka till trådarna", en: "Back to the threads" })} icon={<Icon icon={ArrowLeft} size="sm" />} onClick={() => valj(null)} /> : null}
                  </div>
                </Tradtom>
              )
            ) : (
              <Tradtom>
                <Text color="secondary">{text({ sv: "Välj en tråd för att läsa den.", en: "Choose a thread to read it." })}</Text>
              </Tradtom>
            )
          }
        />
      </div>
    </Card>
  );
}

/** En konversation med Iris, läsande: det som kommit in och gått ut, i tidsordning. Utkast står inte här. */
function Konversationslasare({ trad, bas, tillbaka }: Readonly<{ trad: Bolagstrad; bas: string; tillbaka: (() => void) | null }>) {
  const { text } = useLocale();
  const [lage, setLage] = useState<{ id: string; data: Trad | null; fel: unknown }>({ id: "", data: null, fel: null });
  useEffect(() => {
    let aktuell = true;
    irisAnrop<Trad>(`/leads/konversationer/${encodeURIComponent(trad.id)}`)
      .then((data) => aktuell && setLage({ id: trad.id, data, fel: null }))
      .catch((fel) => aktuell && setLage({ id: trad.id, data: null, fel }));
    return () => {
      aktuell = false;
    };
  }, [trad.id]);
  const data = lage.id === trad.id ? lage.data : null;
  const fel = lage.id === trad.id ? lage.fel : null;
  const rubrikId = `bolagstrad-rubrik-${trad.id}`;
  const svaraHar = `${bas}/leads/konversationer?trad=${encodeURIComponent(trad.id)}`;
  const meddelanden = (data?.meddelanden ?? []).filter((m) => m.typ === "svar" || m.typ === "skickat");
  return (
    <Tradpanel
      rubrikId={rubrikId}
      huvud={
        <Tradhuvud
          rubrikId={rubrikId}
          namn={trad.subject ?? text({ sv: "Konversation med Iris", en: "Conversation with Iris" })}
          under={data?.trad.contact_name ? <span className="text-[0.8125rem] text-ink-muted">{data.trad.contact_name}</span> : undefined}
          tillbaka={tillbaka ? { etikett: text({ sv: "Tillbaka till trådarna", en: "Back to the threads" }), gor: tillbaka } : null}
        />
      }
      fot={
        <div className="flex flex-wrap items-center justify-between gap-2">
          <Text type="supporting" color="secondary">
            {text({ sv: "Svaret skrivs i Konversationer.", en: "The reply is written in Conversations." })}
          </Text>
          <Button variant="primary" size="sm" label={text({ sv: "Svara i Konversationer", en: "Reply in Conversations" })} endContent={<Icon icon={ArrowRight} size="sm" />} href={svaraHar} />
        </div>
      }
    >
      {fel ? (
        <Felruta fel={fel} />
      ) : !data ? (
        <Tradskelett rader={2} label={text({ sv: "Hämtar tråden", en: "Loading the thread" })} />
      ) : meddelanden.length === 0 ? (
        <Text color="secondary">{text({ sv: "Inga mejl har gått ut eller kommit in i tråden än.", en: "No email has gone out or come in in the thread yet." })}</Text>
      ) : (
        meddelanden.map((m) => (
          <Meddelande
            key={m.id}
            slag={m.typ === "svar" ? "in" : "ut"}
            avsandare={m.typ === "svar" ? (m.avsandare_namn ?? data.trad.contact_name ?? data.trad.company_name ?? text({ sv: "Bolaget", en: "The company" })) : text({ sv: "Ni", en: "You" })}
            tid={m.tid}
            under={m.subject ? <span>{m.subject}</span> : undefined}
          >
            <p className="whitespace-pre-wrap break-words text-[0.875rem] leading-relaxed text-ink">{m.body}</p>
          </Meddelande>
        ))
      )}
    </Tradpanel>
  );
}
