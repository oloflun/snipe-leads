"use client";

import { FilePen, Inbox, Play, Radar } from "lucide-react";
import { Button } from "@astryxdesign/core/Button";
import { EmptyState } from "@astryxdesign/core/EmptyState";
import { Grid } from "@astryxdesign/core/Grid";
import { Icon } from "@astryxdesign/core/Icon";
import { ProgressBar } from "@astryxdesign/core/ProgressBar";
import { Skeleton } from "@astryxdesign/core/Skeleton";
import { Ringdiagram, Veckograf, type Ringdel } from "@/components/crm/app/diagram";
import { Nyckeltalskort, Panelkort, useSkrivratt } from "@/components/crm/app/kit";
import { Kortfel, Kortlank, Kortrad, Radskelett, useSvar, useTal } from "@/components/crm/app/oversiktdelar";
import { Sida } from "@/components/crm/app/Sida";
import { irisAnrop } from "@/lib/crm/iris/anrop";
import { lage as korningslage, LAGE, korningsTyp, pagar, utfallText, type KorningsRad } from "@/lib/crm/iris/korning";
import { FORE_UTSKICK, STATUS_ETIKETT } from "@/lib/crm/iris/lead";
import type { Kopost, Kosvar } from "@/lib/crm/iris/utkast";
import { useLocale, type Localized } from "@/lib/i18n";

type Konversation = {
  thread_id: string;
  prospect_id: string;
  company_name: string | null;
  contact_name: string | null;
  steg: string;
  senaste_svar: { utdrag: string; tid: string | null } | null;
  utkast: { subject: string | null } | null;
  aterkom_forfallet?: boolean;
  att_gora: boolean;
  senast: string | null;
};
type Konversationer = { konversationer: Konversation[]; sammanfattning: { nya_svar: number; utkast_vantar: number; moten: number; aterkom_idag: number } };
type Fordelning = { antal: number; status: Record<string, number>; kontaktvag: Record<string, number> };
type Skickat = { dagar: number; skickat: number; svarat: number };
type Vecka = { week: string; new_leads?: number; replies?: number };

/** Ringens färger per status, i listans statustoner (lead.ts: STATUSTON) och ur paletten. */
const STATUSRING: { nyckel: string; farg: string; ton: Ringdel["ton"] }[] = [
  { nyckel: "new", farg: "oklch(var(--chart-ramp-2))", ton: "bla" },
  { nyckel: "researching", farg: "oklch(var(--ink) / 0.3)", ton: null },
  { nyckel: "ready", farg: "oklch(var(--chart-blue))", ton: "bla" },
  { nyckel: "contacted", farg: "oklch(var(--ochre))", ton: "ockra" },
  { nyckel: "replied", farg: "oklch(var(--chart-ramp-5))", ton: "bla" },
  { nyckel: "meeting", farg: "oklch(var(--seal))", ton: "sigill" },
  { nyckel: "won", farg: "oklch(var(--moss))", ton: "mossa" },
  { nyckel: "lost", farg: "oklch(var(--mineral))", ton: "mineral" }
];

/**
 * Leads-översikten (steg 4.11, tidigarelagt på Antons beställning 2026-11-28):
 * det viktigaste ur Iris på en sida. Talen säger samma sak som listorna och
 * länkar dit (LR-021): Att bearbeta till Leads, utkasten till Utkast, svaren
 * och mötena till leadens panel. Beteendet följer dagens Leads › Översikt
 * (components/leads/LeadsOversikt.tsx), formen DESIGN-CRM.md § Översikterna.
 *
 * Webbplatsbedömningen syns aldrig här: inget av svaren bär den.
 */
export function IrisOversiktVy({ bas = "/crm" }: Readonly<{ bas?: string }>) {
  const { text } = useLocale();
  const tal = useTal();
  // Körningar och utkast går under ett kundbesök som test (useSkrivratt "test"); läsrollen kör inget.
  const skriv = useSkrivratt("test");
  // Kör Iris öppnar samma dialog som i Körningar (`?ny=1`), där förloppet sedan följs.
  const korIris = (
    <Button
      variant="primary"
      label={text({ sv: "Kör Iris", en: "Run Iris" })}
      icon={<Icon icon={Play} size="sm" />}
      href={skriv.far ? `${bas}/iris/korningar?ny=1` : undefined}
      isDisabled={!skriv.far}
      tooltip={skriv.skal ?? undefined}
    />
  );

  const fordelning = useSvar<Fordelning>(() => irisAnrop<Fordelning>("/leads/prospects/fordelning"));
  const ko = useSvar<Kopost[]>(async () => (await irisAnrop<Kosvar>("/leads/queue")).items ?? []);
  const skickat = useSvar<Skickat>(() => irisAnrop<Skickat>("/leads/skickat/antal?dagar=28"));
  const konversationer = useSvar<Konversationer>(() => irisAnrop<Konversationer>("/leads/konversationer"));
  const veckor = useSvar<Vecka[]>(async () => (await irisAnrop<{ weeks: Vecka[] }>("/analytics/weekly?weeks=12")).weeks);
  const korningar = useSvar<KorningsRad[]>(async () => (await irisAnrop<{ korningar?: KorningsRad[] }>("/leads/korningar?limit=3")).korningar ?? []);

  const attBearbeta = fordelning.data ? FORE_UTSKICK.reduce((s, k) => s + (fordelning.data?.status[k] ?? 0), 0) : null;
  const utkast = ko.data ? ko.data.length : null;
  const vantande = (konversationer.data?.konversationer ?? []).filter((k) => k.att_gora).slice(0, 5);
  // Ett svar som väntar öppnas i sin tråd (steg 4.6), där utkastet till svar står sist.
  const tradHref = (id: string) => `${bas}/iris/konversationer?trad=${encodeURIComponent(id)}`;

  return (
    <Sida
      objekt="oversikt"
      rubrik={text({ sv: "Leads-översikt", en: "Leads overview" })}
      atgarder={korIris}
      utfyllnad="sida"
    >
      <div className="flex flex-col gap-4 pt-2">
        <Grid columns={{ minWidth: 420, max: 2, repeat: "fit" }} gap={4}>
          <Grid columns={{ minWidth: 150, max: 2, repeat: "fit" }} gap={4}>
            <Nyckeltalskort
              etikett={text({ sv: "Att bearbeta", en: "To work on" })}
              varde={attBearbeta}
              rad={fordelning.data ? text({ sv: `av ${tal(fordelning.data.antal)} leads i listan`, en: `of ${tal(fordelning.data.antal)} leads in the list` }) : undefined}
              href={`${bas}/iris/leads`}
              label={text({ sv: `Att bearbeta: ${attBearbeta ?? 0}. Öppna Leads.`, en: `To work on: ${attBearbeta ?? 0}. Open Leads.` })}
            />
            {/* Sidans enda framhävda ruta: det som väntar på kundens ja. */}
            <Nyckeltalskort
              framhavd={(utkast ?? 0) > 0}
              etikett={text({ sv: "Utkast att granska", en: "Drafts to review" })}
              varde={utkast}
              rad={(utkast ?? 0) > 0 ? text({ sv: "väntar på ditt ja", en: "waiting for your yes" }) : text({ sv: "inget väntar", en: "nothing is waiting" })}
              href={`${bas}/iris/utkast`}
              label={text({ sv: `Utkast att granska: ${utkast ?? 0}. Öppna Utkast.`, en: `Drafts to review: ${utkast ?? 0}. Open Drafts.` })}
            />
          </Grid>
          <Grid columns={{ minWidth: 150, max: 2, repeat: "fit" }} gap={4}>
            <Nyckeltalskort
              etikett={text({ sv: "Svar, 4 veckor", en: "Replies, 4 weeks" })}
              varde={skickat.data ? skickat.data.svarat : null}
              rad={skickat.data ? text({ sv: `på ${tal(skickat.data.skickat)} skickade mejl`, en: `to ${tal(skickat.data.skickat)} emails sent` }) : undefined}
              href={`${bas}/iris/utkast?vy=skickat`}
              label={text({ sv: `Svar senaste fyra veckorna: ${skickat.data?.svarat ?? 0}. Öppna Skickat.`, en: `Replies in the last four weeks: ${skickat.data?.svarat ?? 0}. Open Sent.` })}
            />
            <Nyckeltalskort
              etikett={text({ sv: "Möten bokade", en: "Meetings booked" })}
              varde={konversationer.data ? konversationer.data.sammanfattning.moten : null}
              rad={
                konversationer.data
                  ? konversationer.data.sammanfattning.aterkom_idag > 0
                    ? text({ sv: `${tal(konversationer.data.sammanfattning.aterkom_idag)} att återkomma till i dag`, en: `${tal(konversationer.data.sammanfattning.aterkom_idag)} to get back to today` })
                    : text({ sv: "inget att återkomma till i dag", en: "nothing to get back to today" })
                  : undefined
              }
              href={`${bas}/iris/leads`}
              label={text({ sv: `Möten bokade: ${konversationer.data?.sammanfattning.moten ?? 0}. Öppna Leads.`, en: `Meetings booked: ${konversationer.data?.sammanfattning.moten ?? 0}. Open Leads.` })}
            />
          </Grid>
        </Grid>

        <div className="grid grid-cols-1 gap-4 lg:grid-cols-2">
          <Panelkort
            id="iris-konversationer"
            titel={text({ sv: "Svar som väntar på dig", en: "Replies waiting for you" })}
            hoger={<Kortlank label={text({ sv: "Alla konversationer", en: "All conversations" })} href={`${bas}/iris/konversationer`} />}
          >
            {konversationer.fel && !konversationer.data ? (
              <Kortfel igen={konversationer.igen} />
            ) : !konversationer.data ? (
              <Radskelett />
            ) : vantande.length === 0 ? (
              // Två lägen, som dagens Leads (LU-024): konversationer finns men inget väntar, eller inget svar alls än.
              <EmptyState
                isCompact
                icon={<Icon icon={Inbox} size="lg" color="secondary" />}
                title={
                  konversationer.data.konversationer.length
                    ? text({ sv: "Inget väntar på dig just nu.", en: "Nothing is waiting for you right now." })
                    : text({ sv: "Inga svar från leads än.", en: "No replies from leads yet." })
                }
                description={
                  konversationer.data.konversationer.length
                    ? undefined
                    : text({ sv: "När ett lead svarar står det här, med Iris förslag på svar.", en: "When a lead replies it shows here, with Iris's suggested answer." })
                }
              />
            ) : (
              <ul className="-mx-2 flex flex-col">
                {vantande.map((k) => (
                  <Kortrad
                    key={k.thread_id}
                    href={tradHref(k.thread_id)}
                    rubrik={k.company_name ?? text({ sv: "Okänt bolag", en: "Unknown company" })}
                    // Orsaken står i text, inte bara i prickens färg (LU-024).
                    under={
                      <>
                        <span className="font-medium text-ink2">
                          {k.utkast
                            ? text({ sv: "Utkast väntar", en: "Draft waiting" })
                            : k.aterkom_forfallet
                              ? text({ sv: "Återkom i dag", en: "Follow up today" })
                              : text({ sv: "Nytt svar", en: "New reply" })}
                        </span>
                        {k.senaste_svar?.utdrag ? ` · ${k.senaste_svar.utdrag}` : null}
                      </>
                    }
                    ton={k.utkast ? "ockra" : "bla"}
                    tid={k.senast}
                  />
                ))}
              </ul>
            )}
          </Panelkort>

          <Panelkort
            id="iris-utkasten"
            titel={text({ sv: "Senaste utkasten", en: "Latest drafts" })}
            hoger={<Kortlank label={text({ sv: "Alla utkast", en: "All drafts" })} href={`${bas}/iris/utkast`} />}
          >
            {ko.fel && !ko.data ? (
              <Kortfel igen={ko.igen} />
            ) : !ko.data ? (
              <Radskelett />
            ) : ko.data.length === 0 ? (
              <EmptyState
                isCompact
                icon={<Icon icon={FilePen} size="lg" color="secondary" />}
                title={text({ sv: "Inga utkast väntar", en: "No drafts are waiting" })}
                description={text({ sv: "Iris skriver ett utkast till varje lead som är redo.", en: "Iris writes a draft for every lead that is ready." })}
              />
            ) : (
              <ul className="-mx-2 flex flex-col">
                {[...ko.data]
                  .sort((a, b) => (b.created_at ?? "").localeCompare(a.created_at ?? ""))
                  .slice(0, 5)
                  .map((u) => (
                    <Kortrad
                      key={u.id}
                      href={`${bas}/iris/utkast?utkast=${encodeURIComponent(u.id)}`}
                      rubrik={u.subject ?? text({ sv: "Utan ämnesrad", en: "No subject line" })}
                      under={[u.company_name, u.prospect_email].filter(Boolean).join(" · ") || undefined}
                      tid={u.created_at}
                    />
                  ))}
              </ul>
            )}
          </Panelkort>

          <div className="min-w-0 lg:col-span-2">
            <Panelkort id="iris-veckor" titel={text({ sv: "Nya leads och svar per vecka", en: "New leads and replies per week" })}>
              {veckor.fel && !veckor.data ? (
                <Kortfel igen={veckor.igen} />
              ) : veckor.data ? (
                <Veckograf
                  veckor={veckor.data}
                  etikett={{ sv: "Nya leads och svar per vecka", en: "New leads and replies per week" }}
                  serier={[
                    { nyckel: "new_leads", namn: { sv: "Nya leads", en: "New leads" }, farg: "oklch(var(--ochre))", ton: "ockra" },
                    { nyckel: "replies", namn: { sv: "Svar", en: "Replies" }, farg: "oklch(var(--chart-blue))", ton: "bla" }
                  ]}
                />
              ) : (
                <Skeleton width="100%" height={240} radius={3} />
              )}
            </Panelkort>
          </div>

          <Panelkort
            id="iris-status"
            titel={text({ sv: "Leadsen i listan", en: "The leads in the list" })}
            hoger={<Kortlank label={text({ sv: "Öppna Leads", en: "Open Leads" })} href={`${bas}/iris/leads`} />}
          >
            {fordelning.fel && !fordelning.data ? (
              <Kortfel igen={fordelning.igen} />
            ) : fordelning.data ? (
              <Ringdiagram
                delar={STATUSRING.map((s) => ({
                  nyckel: s.nyckel,
                  namn: (STATUS_ETIKETT[s.nyckel] ?? { sv: s.nyckel, en: s.nyckel }) as Localized,
                  antal: fordelning.data?.status[s.nyckel] ?? 0,
                  farg: s.farg,
                  ton: s.ton
                }))}
                enhet={{ sv: "leads", en: "leads" }}
                etikett={{ sv: "Leads per status", en: "Leads by status" }}
                storlek={180}
              />
            ) : (
              <Skeleton width="100%" height={200} radius={3} />
            )}
          </Panelkort>

          <Panelkort
            id="iris-korningar"
            titel={text({ sv: "Senaste körningarna", en: "Latest runs" })}
            hoger={<Kortlank label={text({ sv: "Alla körningar", en: "All runs" })} href={`${bas}/iris/korningar`} />}
          >
            {korningar.fel && !korningar.data ? (
              <Kortfel igen={korningar.igen} />
            ) : !korningar.data ? (
              <Radskelett antal={3} />
            ) : korningar.data.length === 0 ? (
              <EmptyState
                isCompact
                icon={<Icon icon={Radar} size="lg" color="secondary" />}
                title={text({ sv: "Ingen körning än", en: "No run yet" })}
                description={text({ sv: "Kör Iris så letar hon fram nya leads.", en: "Run Iris and she finds new leads." })}
                actions={korIris}
              />
            ) : (
              <ul className="-mx-2 flex flex-col">
                {korningar.data.map((k) => {
                  const kl = korningslage(k);
                  const m = k.korning;
                  return (
                    <li key={k.job_id} className="flex flex-col">
                      <ul className="flex flex-col">
                        <Kortrad
                          href={`${bas}/iris/korningar/${encodeURIComponent(k.job_id)}`}
                          rubrik={`${text(korningsTyp(k))}${k.is_test ? text({ sv: ", test", en: ", test" }) : ""}`}
                          under={`${text(LAGE[kl].namn)}. ${utfallText(k, text)}`}
                          ton={LAGE[kl].prick}
                          pulserar={kl === "pagar"}
                          tid={k.completed_at ?? k.created_at}
                        />
                      </ul>
                      {pagar(k) && m ? (
                        <span className="px-2 pb-2 pl-7">
                          <ProgressBar
                            label={text({ sv: "Körningens förlopp", en: "Run progress" })}
                            isLabelHidden
                            value={m.levererade}
                            max={Math.max(m.mal, 1)}
                          />
                        </span>
                      ) : null}
                    </li>
                  );
                })}
              </ul>
            )}
          </Panelkort>
        </div>
      </div>
    </Sida>
  );
}
