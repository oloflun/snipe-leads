"use client";

import { useEffect } from "react";
import { FilePen, Inbox, List as ListIcon, Play, Radar, Upload } from "lucide-react";
import { Button } from "@astryxdesign/core/Button";
import { EmptyState } from "@astryxdesign/core/EmptyState";
import { Grid } from "@astryxdesign/core/Grid";
import { Icon } from "@astryxdesign/core/Icon";
import { ProgressBar } from "@astryxdesign/core/ProgressBar";
import { Skeleton } from "@astryxdesign/core/Skeleton";
import { Text } from "@astryxdesign/core/Text";
import { Ringdiagram, Veckograf, type Ringdel } from "@/components/crm/app/diagram";
import { Nyckeltalskort, Objektikon, Panelkort, useSkrivratt } from "@/components/crm/app/kit";
import { useDashboard } from "@/components/dashboard/DashboardContext";
import { isoVecka } from "@/lib/crm/isovecka";
import { Kortfel, Kortlank, Kortrad, Radskelett, useSvar, useTal } from "@/components/crm/app/oversiktdelar";
import { Sida } from "@/components/crm/app/Sida";
import { usePagar } from "@/components/crm/app/pagar/PagarKalla";
import { PagarWidget } from "@/components/crm/app/pagar/PagarWidget";
import type { Pagarslag } from "@/lib/crm/pagar";
import { irisAnrop } from "@/lib/crm/iris/anrop";
import { lage as korningslage, LAGE, korningsTyp, pagar, pagarNu, utfallText, type KorningsRad, type Lage, type Vantelage } from "@/lib/crm/iris/korning";
import { arEgenLista, hamtaListor } from "@/lib/crm/iris/listor";
import { STATUS_ETIKETT, attBearbetaAv, type Fordelning } from "@/lib/crm/iris/lead";
import type { Kopost, Kosvar } from "@/lib/crm/iris/utkast";
import { useLocale, type Localized } from "@/lib/i18n";
import { motenRad } from "@/lib/leads/mote";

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
type Konversationer = {
  konversationer: Konversation[];
  sammanfattning: { nya_svar: number; utkast_vantar: number; moten: number; moten_utan_tid?: number; aterkom_idag: number };
};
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
 * Hur körningarna slutade (OV-034): indelningen är körningens läge (korning.ts: lage)
 * med LAGE-namnen, så att en körning heter samma sak i ringen som i Senaste
 * körningarna. Färgerna ur paletten, med ringens ton för tipsets prick.
 */
const LAGESRING: { nyckel: Lage; farg: string; ton: Ringdel["ton"] }[] = [
  { nyckel: "klar", farg: "oklch(var(--moss))", ton: "mossa" },
  { nyckel: "under", farg: "oklch(var(--chart-ochre))", ton: "ockra" },
  { nyckel: "stannade", farg: "oklch(var(--danger))", ton: "fara" },
  { nyckel: "fel", farg: "oklch(var(--ink))", ton: null },
  { nyckel: "pagar", farg: "oklch(var(--chart-blue))", ton: "bla" },
  { nyckel: "vilar", farg: "oklch(var(--chart-ramp-3))", ton: "bla" },
  { nyckel: "koad", farg: "oklch(var(--ink-subtle))", ton: "mineral" },
  { nyckel: "pausad", farg: "oklch(var(--mineral))", ton: "mineral" },
  { nyckel: "avbryts", farg: "oklch(var(--ink) / 0.3)", ton: null }
];
/** Typ av körning (OV-035): de fyra största i var sin ton, resten delar den sista. */
const TYPFARG: { farg: string; ton: Ringdel["ton"] }[] = [
  { farg: "oklch(var(--chart-ramp-6))", ton: "bla" },
  { farg: "oklch(var(--chart-ramp-4))", ton: "bla" },
  { farg: "oklch(var(--chart-ramp-2))", ton: "bla" },
  { farg: "oklch(var(--ink-subtle))", ton: "mineral" }
];
/** Kontaktvägen bland leadsen i listan (OV-036, LeadsDiagram), samma nycklar som serverns fördelning. */
const KONTAKTRING: { nyckel: "bada" | "telefon" | "mejl" | "saknas"; namn: Localized; farg: string; ton: Ringdel["ton"] }[] = [
  { nyckel: "bada", namn: { sv: "Tel och mejl", en: "Phone and email" }, farg: "oklch(var(--moss))", ton: "mossa" },
  { nyckel: "telefon", namn: { sv: "Tel", en: "Phone" }, farg: "oklch(var(--chart-blue))", ton: "bla" },
  { nyckel: "mejl", namn: { sv: "Mejl", en: "Email" }, farg: "oklch(var(--chart-ochre))", ton: "ockra" },
  { nyckel: "saknas", namn: { sv: "Saknas", en: "Missing" }, farg: "oklch(var(--danger))", ton: "fara" }
];
const DYGN = 864e5;
const PERIOD = 28 * DYGN;
/** Körningarna hämtas en gång, så många som ändpunkten lämnar (leads.py: lista_korningar, högst 100). */
const KORNINGAR_MAX = 100;
/** Pågår nu-widgetens slag (pagar/PagarWidget.tsx): bara körningarna. */
const KORNINGSLAG: Pagarslag[] = ["korning"];
const VECKOR = 12;

/** Körningarna de senaste 28 dygnen, räknade som dagens Aktivitet (irisTal): läge och typ. */
function korningstal(rader: KorningsRad[]) {
  const fran = Date.now() - PERIOD;
  const iNu = rader.filter((r) => r.created_at && new Date(r.created_at).getTime() >= fran);
  const utfall: Partial<Record<Lage, number>> = {};
  const typer = new Map<string, { namn: Localized; antal: number }>();
  for (const r of iNu) {
    const id = korningslage(r);
    utfall[id] = (utfall[id] ?? 0) + 1;
    const typ = korningsTyp(r);
    const post = typer.get(typ.sv) ?? { namn: typ, antal: 0 };
    post.antal += 1;
    typer.set(typ.sv, post);
  }
  return {
    antal: iNu.length,
    utfall: LAGESRING.map((u) => ({ ...u, namn: LAGE[u.nyckel].namn, antal: utfall[u.nyckel] ?? 0 })),
    typer: [...typer.values()]
      .sort((a, b) => b.antal - a.antal)
      .map((t, i) => ({ nyckel: t.namn.sv, namn: t.namn, antal: t.antal, ...TYPFARG[Math.min(i, TYPFARG.length - 1)] }))
  };
}

/** Måndagarna för de `antal` senaste veckorna, äldst först, som lokal midnatt (som Aktivitet.tsx). */
function mandagar(antal: number): Date[] {
  const idag = new Date();
  const mandag = new Date(idag.getFullYear(), idag.getMonth(), idag.getDate() - ((idag.getDay() + 6) % 7));
  return Array.from({ length: antal }, (_, i) => new Date(mandag.getFullYear(), mandag.getMonth(), mandag.getDate() - (antal - 1 - i) * 7));
}

/**
 * Beställt och levererat per vecka (OV-033), räknat som dagens Aktivitet
 * (irisTal): körningarnas `mal` och `levererade` per vecka de tolv senaste
 * veckorna, och de tre talen för de senaste 28 dygnen. `franVecka` är veckan
 * räkningen börjar i när hämtningens tak (100 körningar) inte räcker ända bak.
 */
function bestalltTal(rader: KorningsRad[]) {
  const start = mandagar(VECKOR);
  const veckor = start.map((m) => ({ week: `v${isoVecka(new Date(Date.UTC(m.getFullYear(), m.getMonth(), m.getDate())))}`, bestallt: 0, levererade: 0 }));
  for (const r of rader) {
    if (!r.created_at || !r.korning) continue;
    const t = new Date(r.created_at).getTime();
    let i = -1;
    for (let j = start.length - 1; j >= 0; j--) {
      if (t >= start[j].getTime()) {
        i = t < start[j].getTime() + 7 * DYGN ? j : -1;
        break;
      }
    }
    if (i < 0) continue;
    veckor[i].bestallt += r.korning.mal ?? 0;
    veckor[i].levererade += r.korning.levererade ?? 0;
  }
  const fran = Date.now() - PERIOD;
  const iNu = rader.filter((r) => r.created_at && new Date(r.created_at).getTime() >= fran);
  const nu = {
    korningar: iNu.length,
    levererade: iNu.reduce((s, r) => s + (r.korning?.levererade ?? 0), 0),
    bestallt: iNu.reduce((s, r) => s + (r.korning?.mal ?? 0), 0),
    undersokta: iNu.reduce((s, r) => s + (r.korning?.undersokta ?? 0), 0)
  };
  // Taket nått och den äldsta hämtade körningen yngre än första veckan: veckorna före den saknas.
  const aldsta = rader.length >= KORNINGAR_MAX ? rader[rader.length - 1]?.created_at : null;
  const aldstaTid = aldsta ? new Date(aldsta).getTime() : null;
  const franVecka = aldstaTid != null && aldstaTid > start[0].getTime() ? `v${isoVecka(new Date(aldstaTid))}` : null;
  return { veckor, nu, harNagot: veckor.some((v) => v.bestallt > 0), franVecka };
}

/**
 * Leads-översikten (steg 4.11, tidigarelagt på Antons beställning 2026-11-28):
 * det viktigaste ur Iris på en sida. Talen säger samma sak som listorna och
 * länkar dit (LR-021): Att bearbeta till Leads, utkasten till Utkast, svaren
 * och mötena till leadens panel. Beteendet följer dagens Leads › Översikt
 * (components/leads/LeadsOversikt.tsx), formen DESIGN-CRM.md § Översikterna.
 *
 * Steg 4.10 lade till kort under de godkända: beställt och levererat per
 * vecka med leveransgraden och två tal till i foten (OV-033), hur körningarna
 * slutade och vilken typ de var (OV-034, OV-035, de senaste 28 dygnen),
 * och listorna (LR-026). Demolänkens kort (LU-174) står bara i Admin-översikten
 * (admin/Demolank.tsx, Antons beslut 2026-11-29). Kontaktvägen (OV-036) står som en
 * andra ring i det befintliga kortet med leadsens status, som i dagens
 * LeadsDiagram, utan ett andra mittal: totalen är densamma.
 *
 * Steg 5.13 lade Pågår nu (OV-027, dagens Aktivitet) som tal i foten på Senaste
 * körningarna, ur samma hämtning: bara läget Pågår, som ringens Pågår, och de
 * väntande (letar vidare, köad, pausad) för sig i raden under (granskningen
 * 2026-12-02). Iris körningar de senaste 28 dygnen (OV-024) står redan som
 * ringens total i Körningarna, 28 dygn.
 *
 * Webbplatsbedömningen syns aldrig här: inget av svaren bär den.
 */
export function IrisOversiktVy({ bas = "/dashboard" }: Readonly<{ bas?: string }>) {
  const { text, locale } = useLocale();
  const tal = useTal();
  // Körningar och utkast går under ett kundbesök som test (useSkrivratt "test"); läsrollen kör inget.
  const skriv = useSkrivratt("test");
  // Kör Iris öppnar samma dialog som i Körningar (`?ny=1`), där förloppet sedan följs.
  const korIris = (
    <Button
      variant="primary"
      label={text({ sv: "Kör Iris", en: "Run Iris" })}
      icon={<Icon icon={Play} size="sm" />}
      href={skriv.far ? `${bas}/leads/korningar?ny=1` : undefined}
      isDisabled={!skriv.far}
      tooltip={skriv.skal ?? undefined}
    />
  );

  const fordelning = useSvar<Fordelning>(() => irisAnrop<Fordelning>("/leads/prospects/fordelning"));
  const ko = useSvar<Kopost[]>(async () => (await irisAnrop<Kosvar>("/leads/queue")).items ?? []);
  const skickat = useSvar<Skickat>(() => irisAnrop<Skickat>("/leads/skickat/antal?dagar=28"));
  const konversationer = useSvar<Konversationer>(() => irisAnrop<Konversationer>("/leads/konversationer"));
  const veckor = useSvar<Vecka[]>(async () => (await irisAnrop<{ weeks: Vecka[] }>("/analytics/weekly?weeks=12")).weeks);
  // Körningarna hämtas en gång (som dagens Aktivitet, högst 100): de tre senaste, ringarna och veckorna ur samma svar.
  const allaKorningar = useSvar<KorningsRad[]>(async () => (await irisAnrop<{ korningar?: KorningsRad[] }>(`/leads/korningar?limit=${KORNINGAR_MAX}`)).korningar ?? []);
  const korningar = allaKorningar;
  // Körningarna widgeten högst upp visar medan de går (pagar/PagarWidget.tsx): de står inte en gång till i
  // Senaste körningarna, som då bara visar de avslutade (orkestratorns granskning 2026-12-03).
  const pagarPoster = usePagar().poster;
  const iWidgeten = new Set(pagarPoster.filter((p) => p.slag === "korning" && p.lage === "pagar").map((p) => p.id.slice("korning:".length)));
  const widgetenGar = iWidgeten.size > 0;
  const senasteKorningar = allaKorningar.data ? allaKorningar.data.filter((r) => !iWidgeten.has(r.job_id)).slice(0, 3) : null;
  // Pågår nu: bara läget Pågår, som ringen; de väntande (letar vidare, köad, pausad) för sig.
  const pagande = allaKorningar.data ? pagarNu(allaKorningar.data) : null;
  /** En väntande körning i Pågår nu-raden, med ental och flertal. */
  const vanteord = (l: Vantelage, n: number): string => {
    const t = tal(n);
    if (l === "vilar") return text({ sv: `${t} letar vidare`, en: `${t} still looking` });
    if (l === "koad") return n === 1 ? text({ sv: `${t} köad`, en: `${t} queued` }) : text({ sv: `${t} köade`, en: `${t} queued` });
    if (l === "pausad") return n === 1 ? text({ sv: `${t} pausad`, en: `${t} paused` }) : text({ sv: `${t} pausade`, en: `${t} paused` });
    return text({ sv: `${t} avbryts`, en: `${t} cancelling` });
  };
  const listor = useSvar(hamtaListor);
  // En körning som blir klar (rutan Pågår eller Körningar säger det) läses in igen, så att Pågår nu, ringarna
  // och Senaste körningarna står i samma läge som widgeten i foten.
  const lasOmKorningar = allaKorningar.igen;
  useEffect(() => {
    const lyssnare = () => lasOmKorningar();
    window.addEventListener("snipra:leads-korning-klar", lyssnare);
    return () => window.removeEventListener("snipra:leads-korning-klar", lyssnare);
  }, [lasOmKorningar]);
  const ktal = allaKorningar.data ? korningstal(allaKorningar.data) : null;
  const btal = allaKorningar.data ? bestalltTal(allaKorningar.data) : null;
  const decimal = (n: number) => n.toLocaleString(locale === "sv" ? "sv-SE" : "en-GB", { minimumFractionDigits: 1, maximumFractionDigits: 1 });
  // Importen har inget testläge (steg 4.9): bara när den som tittar får skriva, och bara med tillägget
  // Leadslistor (som paletten). Utan tillägget leder knappen till listvyn, som visar tillvalet (LR-026).
  const importRatt = useSkrivratt();
  const { addons, isDemo, vy: dashboardvy } = useDashboard();
  const harListtillagg = addons.includes("leadlists") || isDemo || dashboardvy === "demo";

  // Räknat som listan visar: provkörda leads bor i vyn Testyta och hör inte hit (lib/crm/iris/lead.ts).
  const raknat = fordelning.data ? attBearbetaAv(fordelning.data) : null;
  const attBearbeta = raknat?.attBearbeta ?? null;
  const utkast = ko.data ? ko.data.length : null;
  const vantande = (konversationer.data?.konversationer ?? []).filter((k) => k.att_gora).slice(0, 5);
  // Ett svar som väntar öppnas i sin tråd (steg 4.6), där utkastet till svar står sist.
  const tradHref = (id: string) => `${bas}/leads/konversationer?trad=${encodeURIComponent(id)}`;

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
              rad={raknat ? text({ sv: `av ${tal(raknat.iListan)} leads i listan`, en: `of ${tal(raknat.iListan)} leads in the list` }) : undefined}
              href={`${bas}/leads/alla`}
              label={text({ sv: `Att bearbeta: ${attBearbeta ?? 0}. Öppna Leads.`, en: `To work on: ${attBearbeta ?? 0}. Open Leads.` })}
            />
            {/* Sidans enda framhävda ruta: det som väntar på kundens ja. */}
            <Nyckeltalskort
              framhavd={(utkast ?? 0) > 0}
              etikett={text({ sv: "Utkast att granska", en: "Drafts to review" })}
              varde={utkast}
              rad={(utkast ?? 0) > 0 ? text({ sv: "väntar på ditt ja", en: "waiting for your yes" }) : text({ sv: "inget väntar", en: "nothing is waiting" })}
              href={`${bas}/leads/utkast`}
              label={text({ sv: `Utkast att granska: ${utkast ?? 0}. Öppna Utkast.`, en: `Drafts to review: ${utkast ?? 0}. Open Drafts.` })}
            />
          </Grid>
          <Grid columns={{ minWidth: 150, max: 2, repeat: "fit" }} gap={4}>
            <Nyckeltalskort
              etikett={text({ sv: "Svar, 4 veckor", en: "Replies, 4 weeks" })}
              varde={skickat.data ? skickat.data.svarat : null}
              rad={skickat.data ? text({ sv: `på ${tal(skickat.data.skickat)} skickade mejl`, en: `to ${tal(skickat.data.skickat)} emails sent` }) : undefined}
              href={`${bas}/leads/konversationer?vy=alla`}
              label={text({ sv: `Svar senaste fyra veckorna: ${skickat.data?.svarat ?? 0}. Öppna Konversationer.`, en: `Replies in the last four weeks: ${skickat.data?.svarat ?? 0}. Open Conversations.` })}
            />
            <Nyckeltalskort
              etikett={text({ sv: "Möten bokade", en: "Meetings booked" })}
              varde={konversationer.data ? konversationer.data.sammanfattning.moten : null}
              rad={
                konversationer.data
                  ? text(
                      motenRad(
                        konversationer.data.sammanfattning.moten_utan_tid,
                        konversationer.data.sammanfattning.aterkom_idag > 0
                          ? { sv: `${tal(konversationer.data.sammanfattning.aterkom_idag)} att återkomma till i dag`, en: `${tal(konversationer.data.sammanfattning.aterkom_idag)} to get back to today` }
                          : { sv: "inget att återkomma till i dag", en: "nothing to get back to today" },
                        tal
                      )
                    )
                  : undefined
              }
              href={`${bas}/leads/konversationer?vy=alla&steg=mote`}
              label={text({ sv: `Möten bokade: ${konversationer.data?.sammanfattning.moten ?? 0}. Öppna konversationerna med möte.`, en: `Meetings booked: ${konversationer.data?.sammanfattning.moten ?? 0}. Open the conversations with a meeting.` })}
            />
          </Grid>
        </Grid>

        {/* Pågår nu (Antons beställning 2026-12-03, "tydligare och mer interaktivt i översikten"): körningen som
            går, eller som nyss blev klar, som widget direkt under nyckeltalen, i samma form som i Leads-kortet på
            Översikten. Syns bara då; annars står sidan som förut. Talet Pågår nu står kvar i Senaste körningarna. */}
        <div className="crm-pagar-ram">
          <PagarWidget slag={KORNINGSLAG} alla={{ label: text({ sv: "Alla körningar", en: "All runs" }), href: `${bas}/leads/korningar` }} />
        </div>

        <div className="grid grid-cols-1 gap-4 lg:grid-cols-2">
          <Panelkort
            id="iris-konversationer"
            titel={text({ sv: "Svar som väntar på dig", en: "Replies waiting for you" })}
            hoger={<Kortlank label={text({ sv: "Alla konversationer", en: "All conversations" })} href={`${bas}/leads/konversationer`} />}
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
            hoger={<Kortlank label={text({ sv: "Alla utkast", en: "All drafts" })} href={`${bas}/leads/utkast`} />}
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
                      href={`${bas}/leads/utkast?utkast=${encodeURIComponent(u.id)}`}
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
            hoger={<Kortlank label={text({ sv: "Öppna Leads", en: "Open Leads" })} href={`${bas}/leads/alla`} />}
          >
            {fordelning.fel && !fordelning.data ? (
              <Kortfel igen={fordelning.igen} />
            ) : fordelning.data ? (
              <div className="flex flex-col gap-5">
                <Ringdiagram
                  delar={STATUSRING.map((s) => ({
                    nyckel: s.nyckel,
                    namn: (STATUS_ETIKETT[s.nyckel] ?? { sv: s.nyckel, en: s.nyckel }) as Localized,
                    antal: fordelning.data?.status[s.nyckel] ?? 0,
                    farg: s.farg,
                    ton: s.ton
                  }))}
                  enhet={{ sv: "leads", en: "leads" }}
                  enhetEtt={{ sv: "lead", en: "lead" }}
                  etikett={{ sv: "Leads per status", en: "Leads by status" }}
                  storlek={180}
                />
                {/* Kontaktvägen (OV-036) räknar samma leads: ringen står utan eget mittal. */}
                <div className="flex flex-col gap-2 border-t border-ink/[0.08] pt-4">
                  <h3 className="font-sans text-[0.8125rem] font-semibold tracking-normal text-ink-muted">{text({ sv: "Kontaktväg", en: "Contact path" })}</h3>
                  <Ringdiagram
                    delar={KONTAKTRING.map((k) => ({ ...k, antal: fordelning.data?.kontaktvag[k.nyckel] ?? 0 }))}
                    enhet={{ sv: "leads", en: "leads" }}
                    enhetEtt={{ sv: "lead", en: "lead" }}
                    etikett={{ sv: "Leads per kontaktväg", en: "Leads by contact path" }}
                    storlek={180}
                    utanMitt
                  />
                </div>
              </div>
            ) : (
              <Skeleton width="100%" height={200} radius={3} />
            )}
          </Panelkort>

          <Panelkort
            id="iris-korningar"
            titel={text({ sv: "Senaste körningarna", en: "Latest runs" })}
            hoger={<Kortlank label={text({ sv: "Alla körningar", en: "All runs" })} href={`${bas}/leads/korningar`} />}
            fot={
              // OV-027 (steg 5.13): Pågår nu som tal, bara läget Pågår (samma som ringens Pågår); de väntande i raden under.
              pagande != null ? (
                <div className="flex flex-col gap-1 border-t border-ink/[0.08] pt-4">
                  <dl className="flex items-baseline justify-between gap-3">
                    <dt className="text-[0.8125rem] text-ink-muted">{text({ sv: "Pågår nu", en: "Running now" })}</dt>
                    <dd className="crm-tal text-[1.25rem] font-semibold tabular-nums text-ink">{tal(pagande.pagar)}</dd>
                  </dl>
                  {pagande.vantar.length === 0 && pagande.pagar > 0 && widgetenGar ? null : (
                  <Text type="supporting" color="secondary">
                    {pagande.vantar.length > 0
                      ? `${[text({ sv: `${tal(pagande.pagar)} pågår`, en: `${tal(pagande.pagar)} running` }), ...pagande.vantar.map((v) => vanteord(v.lage, v.antal))].join(", ")}.${text({ sv: " Följ förloppet i Körningar.", en: " Follow the progress in Runs." })}`
                      : pagande.pagar > 0
                        ? text({ sv: "Iris arbetar. Följ förloppet i Körningar.", en: "Iris is working. Follow the progress in Runs." })
                        : text({ sv: "Ingen körning är igång.", en: "No run is going." })}
                  </Text>
                  )}
                </div>
              ) : undefined
            }
          >
            {korningar.fel && !korningar.data ? (
              <Kortfel igen={korningar.igen} />
            ) : !senasteKorningar ? (
              <Radskelett antal={3} />
            ) : senasteKorningar.length === 0 && widgetenGar ? (
              // Den enda körningen går och står i widgeten överst: här står bara de avslutade.
              <Text type="supporting" color="secondary">
                {text({ sv: "Ingen körning har avslutats än. Den som går står överst på sidan.", en: "No run has finished yet. The one running is at the top of the page." })}
              </Text>
            ) : senasteKorningar.length === 0 ? (
              <EmptyState
                isCompact
                icon={<Icon icon={Radar} size="lg" color="secondary" />}
                title={text({ sv: "Ingen körning än", en: "No run yet" })}
                description={text({ sv: "Kör Iris så letar hon fram nya leads.", en: "Run Iris and she finds new leads." })}
                actions={korIris}
              />
            ) : (
              <ul className="-mx-2 flex flex-col">
                {senasteKorningar.map((k) => {
                  const kl = korningslage(k);
                  const m = k.korning;
                  return (
                    <li key={k.job_id} className="flex flex-col">
                      <ul className="flex flex-col">
                        <Kortrad
                          href={`${bas}/leads/korningar/${encodeURIComponent(k.job_id)}`}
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

          <Panelkort
            id="iris-bestallt"
            titel={text({ sv: "Beställt och levererat per vecka", en: "Ordered and delivered per week" })}
            hoger={<Kortlank label={text({ sv: "Alla körningar", en: "All runs" })} href={`${bas}/leads/korningar`} />}
            fot={
              btal ? (
                <div className="flex flex-col gap-3 border-t border-ink/[0.08] pt-4">
                  <dl className="grid grid-cols-1 gap-3 sm:grid-cols-3 sm:gap-4">
                    {[
                      {
                        id: "grad",
                        namn: text({ sv: "Leveransgrad", en: "Delivery rate" }),
                        varde: btal.nu.bestallt
                          ? text({ sv: `${Math.round((btal.nu.levererade / btal.nu.bestallt) * 100)} %`, en: `${Math.round((btal.nu.levererade / btal.nu.bestallt) * 100)}%` })
                          : "-"
                      },
                      { id: "perKorning", namn: text({ sv: "Leads per körning", en: "Leads per run" }), varde: btal.nu.korningar ? decimal(btal.nu.levererade / btal.nu.korningar) : "-" },
                      { id: "undersokta", namn: text({ sv: "Undersökta per lead", en: "Researched per lead" }), varde: btal.nu.levererade ? decimal(btal.nu.undersokta / btal.nu.levererade) : "-" }
                    ].map((x) => (
                      <div key={x.id} className="flex items-baseline justify-between gap-3 sm:block">
                        <dt className="text-[0.8125rem] text-ink-muted">{x.namn}</dt>
                        <dd className="crm-tal text-[1.25rem] font-semibold tabular-nums text-ink sm:mt-1">{x.varde}</dd>
                      </div>
                    ))}
                  </dl>
                  <Text type="supporting" color="secondary">
                    {btal.franVecka
                      ? text({
                          sv: `Talen gäller de senaste 28 dygnen. Veckorna räknas ur de ${KORNINGAR_MAX} senaste körningarna, från ${btal.franVecka}.`,
                          en: `The figures cover the last 28 days. The weeks are counted from the latest ${KORNINGAR_MAX} runs, from ${btal.franVecka}.`
                        })
                      : text({ sv: "Talen gäller de senaste 28 dygnen.", en: "The figures cover the last 28 days." })}
                  </Text>
                </div>
              ) : undefined
            }
          >
            {allaKorningar.fel && !allaKorningar.data ? (
              <Kortfel igen={allaKorningar.igen} />
            ) : !btal ? (
              <Skeleton width="100%" height={240} radius={3} />
            ) : btal.harNagot ? (
              <Veckograf
                veckor={btal.veckor}
                etikett={{ sv: "Beställt och levererat per vecka", en: "Ordered and delivered per week" }}
                serier={[
                  { nyckel: "bestallt", namn: { sv: "Beställda", en: "Ordered" }, farg: "oklch(var(--chart-ochre))", ton: "ockra" },
                  { nyckel: "levererade", namn: { sv: "Levererade", en: "Delivered" }, farg: "oklch(var(--chart-blue))", ton: "bla" }
                ]}
                hojd={200}
              />
            ) : (
              <EmptyState
                isCompact
                icon={<Icon icon={Radar} size="lg" color="secondary" />}
                title={text({ sv: "Inga Iris-körningar de senaste tolv veckorna.", en: "No Iris runs in the last twelve weeks." })}
                actions={korIris}
              />
            )}
          </Panelkort>

          <Panelkort
            id="iris-korningsutfall"
            titel={text({ sv: "Körningarna, 28 dygn", en: "The runs, 28 days" })}
            hoger={<Kortlank label={text({ sv: "Alla körningar", en: "All runs" })} href={`${bas}/leads/korningar`} />}
          >
            {allaKorningar.fel && !allaKorningar.data ? (
              <Kortfel igen={allaKorningar.igen} />
            ) : !ktal ? (
              <Skeleton width="100%" height={200} radius={3} />
            ) : ktal.antal === 0 ? (
              <EmptyState
                isCompact
                icon={<Icon icon={Radar} size="lg" color="secondary" />}
                title={text({ sv: "Inget att visa än.", en: "Nothing to show yet." })}
                description={text({ sv: "Ingen körning de senaste 28 dygnen.", en: "No run in the last 28 days." })}
              />
            ) : (
              <div className="flex flex-col gap-5">
                <div className="flex flex-col gap-2">
                  <h3 className="font-sans text-[0.8125rem] font-semibold tracking-normal text-ink-muted">{text({ sv: "Hur körningarna slutade", en: "How the runs ended" })}</h3>
                  <Ringdiagram delar={ktal.utfall} enhet={{ sv: "körningar", en: "runs" }} enhetEtt={{ sv: "körning", en: "run" }} etikett={{ sv: "Hur körningarna slutade", en: "How the runs ended" }} storlek={140} />
                </div>
                <div className="flex flex-col gap-2 border-t border-ink/[0.08] pt-4">
                  <h3 className="font-sans text-[0.8125rem] font-semibold tracking-normal text-ink-muted">{text({ sv: "Typ av körning", en: "Type of run" })}</h3>
                  <Ringdiagram delar={ktal.typer} enhet={{ sv: "körningar", en: "runs" }} enhetEtt={{ sv: "körning", en: "run" }} etikett={{ sv: "Typ av körning", en: "Type of run" }} storlek={140} utanMitt />
                </div>
              </div>
            )}
          </Panelkort>

          <div className="min-w-0 lg:col-span-2">
            <Panelkort id="iris-listor" titel={text({ sv: "Listor", en: "Lists" })} hoger={<Kortlank label={text({ sv: "Alla listor", en: "All lists" })} href={`${bas}/leads/listor`} />}>
              {listor.fel && !listor.data ? (
                <Kortfel igen={listor.igen} />
              ) : !listor.data ? (
                <Radskelett antal={3} />
              ) : (
                (() => {
                  const egna = listor.data.filter(arEgenLista).sort((a, b) => (b.created_at ?? "").localeCompare(a.created_at ?? "")).slice(0, 3);
                  const kunder = listor.data.filter((l) => l.kalla === "crm").reduce((s, l) => s + (l.item_count ?? 0), 0);
                  // Med tillägget öppnar knappen importen i listvyn; utan det leder den till listvyn, där tillvalet står.
                  const importera = harListtillagg ? (
                    <Button
                      size="sm"
                      variant="secondary"
                      label={text({ sv: "Importera lista", en: "Import a list" })}
                      icon={<Icon icon={Upload} size="sm" />}
                      href={importRatt.far ? `${bas}/leads/listor?importera=1` : undefined}
                      isDisabled={!importRatt.far}
                      tooltip={importRatt.skal ?? undefined}
                    />
                  ) : (
                    <Button size="sm" variant="secondary" label={text({ sv: "Importera lista", en: "Import a list" })} icon={<Icon icon={Upload} size="sm" />} href={`${bas}/leads/listor`} />
                  );
                  return (
                    <div className="flex flex-col gap-3">
                      {egna.length === 0 ? (
                        <EmptyState
                          isCompact
                          icon={<Icon icon={ListIcon} size="lg" color="secondary" />}
                          title={text({ sv: "Inga listor ännu", en: "No lists yet" })}
                          description={text({ sv: "Importera en egen lista, till exempel gamla prospekt eller förlorade affärer.", en: "Import a list of your own, for example old prospects or lost deals." })}
                          actions={importera}
                        />
                      ) : (
                        <ul className="-mx-2 flex flex-col">
                          {egna.map((l) => (
                            <Kortrad
                              key={l.id}
                              href={l.status === "klar" ? `${bas}/leads/listor/${encodeURIComponent(l.id)}` : `${bas}/leads/listor`}
                              rubrik={l.titel}
                              under={typeof l.item_count === "number" ? (l.item_count === 1 ? text({ sv: "1 bolag", en: "1 company" }) : text({ sv: `${tal(l.item_count)} bolag`, en: `${tal(l.item_count)} companies` })) : undefined}
                              start={<Objektikon objekt="listor" storlek={20} />}
                              tid={l.completed_at ?? l.created_at}
                            />
                          ))}
                        </ul>
                      )}
                      <div className="flex flex-wrap items-center justify-between gap-2 border-t border-ink/[0.08] pt-3">
                        <Kortlank
                          label={
                            kunder > 0
                              ? kunder === 1
                                ? text({ sv: "1 befintlig kund utesluts", en: "1 existing customer is excluded" })
                                : text({ sv: `${tal(kunder)} befintliga kunder utesluts`, en: `${tal(kunder)} existing customers are excluded` })
                              : text({ sv: "Ladda upp befintliga kunder", en: "Upload existing customers" })
                          }
                          href={`${bas}/leads/listor?vy=kunder`}
                        />
                        {egna.length ? importera : null}
                      </div>
                    </div>
                  );
                })()
              )}
            </Panelkort>
          </div>
        </div>
      </div>
    </Sida>
  );
}
