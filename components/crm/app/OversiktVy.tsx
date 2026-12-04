"use client";

import { useEffect, useMemo, useState } from "react";
import NextLink from "next/link";
import { usePathname } from "next/navigation";
import { ArrowRight, Building2, CalendarCheck, CalendarClock, CalendarX2, ListChecks, ListTodo, Plus, RefreshCw } from "lucide-react";
import { Button } from "@astryxdesign/core/Button";
import { EmptyState } from "@astryxdesign/core/EmptyState";
import { Grid } from "@astryxdesign/core/Grid";
import { Icon } from "@astryxdesign/core/Icon";
import { ProgressBar } from "@astryxdesign/core/ProgressBar";
import { Skeleton } from "@astryxdesign/core/Skeleton";
import { Text } from "@astryxdesign/core/Text";
import { Timestamp } from "@astryxdesign/core/Timestamp";
import { Tooltip } from "@astryxdesign/core/Tooltip";
import { kostnadUsd } from "@/components/admin/AgentAnvandning";
import { Ringdiagram, Veckograf, type Ringdel } from "@/components/crm/app/diagram";
import { KomIgangKort } from "@/components/crm/app/KomIgangKort";
import { rad as tidslinjerad } from "@/components/crm/app/Tidslinje";
import { Nyckeltalskort, Nyckeltalsskelett, Objektikon, Panelkort, Postchip, Prick, Relationsetikett, useSkrivratt, useSmal, type Ton } from "@/components/crm/app/kit";
import { Kortfel, Kortlank, Kortrad, Radskelett, useSvar, useTal } from "@/components/crm/app/oversiktdelar";
import { Felruta, Sida } from "@/components/crm/app/Sida";
import { PagarWidget } from "@/components/crm/app/pagar/PagarWidget";
import type { Pagarslag } from "@/lib/crm/pagar";
import { avslutar, klara, pagar, useAktuell, useSynklage } from "@/components/crm/app/synklage";
import { TillaggSaknas, useCrmlage } from "@/components/crm/app/Tillagg";
import { useDashboard } from "@/components/dashboard/DashboardContext";
import { CrmFel, SYSTEMNAMN, crmAnrop, dagtext, idagLokalt, type Anslutning, type Bolag, type Korning, type Oversikt, type Person, type Sida as Svarssida } from "@/lib/crm/api";
import type { Affar } from "@/lib/crm/affar";
// Samma räkning som Synk-vyns kolumn Att rätta (felkoder.ts: attRatta).
import { KORNINGSFEL, attRatta, kodtext } from "@/lib/crm/felkoder";
import { arPublikDemo } from "@/lib/crm/forhandsvisning";
import { koerFor } from "@/lib/crm/attgora";
import { irisAnrop } from "@/lib/crm/iris/anrop";
import { lage as korningslage, LAGE, utfallText, type KorningsRad } from "@/lib/crm/iris/korning";
import { svarsfrekvens, veckansUtfall, visaKomIgang, type Usagedag } from "@/lib/crm/komigang";
import { driftnyckeltal, type Supportoversikt } from "@/lib/crm/supportoversikt";
import { lokalDag, type Uppgift } from "@/lib/crm/uppgift";
import { useLocale, type Localized } from "@/lib/i18n";
import { MOTES_FORM, moteTid, motenRad, vantandeMoten, type Motesrad } from "@/lib/leads/mote";

/**
 * Ringens sektorer: översiktens svenska nycklar, i kontraktets relationsfärger.
 * Partner och leverantör är båda blå i tabellen; i ringen ligger de bredvid
 * varandra och skiljs därför med två steg av samma blå.
 */
const RING: { nyckel: string; namn: Localized; farg: string; ton: Ton | null }[] = [
  { nyckel: "kund", namn: { sv: "Kund", en: "Customer" }, farg: "oklch(var(--moss))", ton: "mossa" },
  { nyckel: "prospekt", namn: { sv: "Prospekt", en: "Prospect" }, farg: "oklch(var(--ochre))", ton: "ockra" },
  { nyckel: "tidigare_kund", namn: { sv: "Tidigare kund", en: "Former customer" }, farg: "oklch(var(--mineral))", ton: "mineral" },
  { nyckel: "partner", namn: { sv: "Partner", en: "Partner" }, farg: "oklch(var(--chart-blue))", ton: "bla" },
  { nyckel: "leverantor", namn: { sv: "Leverantör", en: "Supplier" }, farg: "oklch(var(--chart-ramp-3))", ton: "bla" },
  { nyckel: "ovrigt", namn: { sv: "Övrigt", en: "Other" }, farg: "oklch(var(--ink) / 0.3)", ton: null }
];

/** Så många bolag räknas orterna ur. Är registret större står det i kortets fot. */
const ORTSURVAL = 500;

/** Så långt fram Väntar på dig ser: en vecka, och allt som redan passerat. */
const FRAMAT_DAGAR = 7;

/** Widgetens slag per kort (pagar/PagarWidget.tsx): samtalen i Väntar på dig, körningarna i Leads. */
const SAMTALSLAG: Pagarslag[] = ["samtal"];
const KORNINGSLAG: Pagarslag[] = ["korning"];

type Crmdata = { oversikt: Oversikt; anslutningar: Record<string, Anslutning> };
type Irisuppgift = { id: string; prospect_id: string; titel: string; forfaller: string | null; klar: boolean };
type Konversationer = {
  sammanfattning: { nya_svar: number; utkast_vantar: number; moten: number; moten_utan_tid?: number; aterkom_idag: number };
  /** Trådarna med sina möten (del E): de närmaste mötena och Ange tid i Väntar på dig (del H steg 4). */
  konversationer?: Motesrad[];
};
/** En vecka ur `GET /analytics/weekly` (analytics.py, storage.weekly_analytics). `coverage` säger vilka tal som mäts. */
type Vecka = { week: string; start?: string; new_leads?: number; replies?: number; sent?: number };
/** Som facit (components/dashboard/Analys.tsx): ett tal mäts bara när `coverage` säger `true`; en saknad nyckel är omätt. */
type Tackning = Partial<Record<"sent" | "replies", boolean>>;
/** `GET /support/oversikt` (support_oversikt.bygg_oversikt). `drift` visas bara för plattformsadmin i vyn admin (AD-138). */
type Supportsvar = Supportoversikt;
/** `GET /usage?days=60` (usage.py): bara för att avgöra om kundtjänsten kört (Kom igång). */
type Usage = { dagar: Usagedag[] | null; ejAktiverad: boolean };

type Register = { urval: Bolag[]; helt: boolean; senast: Bolag[] };

/**
 * En rad i Väntar på dig: en uppgift ur CRM:et eller hos Iris, ett bokat möte de närmaste dagarna, eller
 * ett möte i Möte bokat som saknar tid (`angetid`, del E steg 15). Mötena står också för den som har
 * tillägget, där talet Möten bokade inte står i raden (del H steg 4).
 */
type Vantar = {
  nyckel: string;
  titel: string;
  dag: string | null;
  under: string | null;
  href: string;
  slag: "crm" | "iris" | "mote" | "angetid";
  /** Sorteringen: dagen, och för Ange tid i dag (det väntar redan). */
  ordning: string;
};

/**
 * Senast ändrade bolag. API:t listar ändringsordning äldst först, så de nyaste
 * ligger sist. Ryms hela registret i urvalet räcker det; annars hämtas bara det
 * som ändrats den senaste veckan (sedan månaden, sedan allt), sida för sida.
 */
async function senastAndrade(urval: Bolag[], helt: boolean): Promise<Bolag[]> {
  const nyast = (lista: Bolag[]) =>
    [...lista].sort((a, b) => (b.updated_at ?? "").localeCompare(a.updated_at ?? "")).slice(0, 5);
  if (helt) return nyast(urval);
  for (const dagar of [7, 31, null]) {
    const funna: Bolag[] = [];
    let markor: string | null = null;
    for (let sida = 0; sida < 6; sida++) {
      const q = new URLSearchParams({ limit: "500", sort: "updated" });
      if (dagar) q.set("updated_since", new Date(Date.now() - dagar * 864e5).toISOString());
      if (markor) q.set("cursor", markor);
      const svar: Svarssida<Bolag> = await crmAnrop<Svarssida<Bolag>>(`/v1/companies?${q}`);
      funna.push(...svar.data);
      markor = svar.next_cursor;
      if (!markor) break;
    }
    if (funna.length >= 5 || dagar == null) return nyast(funna);
  }
  return [];
}

/**
 * Den totala översikten (Antons punkt 8, 2026-11-28): det viktigaste ur varje
 * del arbetsytan har, på en sida. En rad nyckeltal, där varje tal länkar dit
 * det kommer ifrån; vad som väntar på den som tittar; ett kort per del (Leads,
 * Support) med en länk till delens egen översikt; och kundstockens fyra
 * paneler som de stod förut (ringen, synkarna, orterna, senast ändrade).
 *
 * Leads och Support syns bara med produkten. Varje källa hämtas för sig: en som
 * faller tömmer bara sitt eget kort.
 *
 * Utan tillägget Snajp CRM (en Leads-kund, eller en provperiod som gått ut) bär
 * sidan bara Leads och Support: inget hämtas ur CRM:et, raden fylls med delarnas
 * egna tal, Väntar på dig visar uppgifterna hos Iris, och kundstockens paneler
 * och Nytt bolag finns inte (kritiska vägen K1, 2026-11-29).
 *
 * Steg 5.12 byggde in, utan att flytta något: Kom igång (KomIgangKort.tsx) som ett
 * kort i hela bredden ovanför korten, bara medan arbetsytan saknar aktivitet
 * (lib/crm/komigang.ts); veckans utfall (OV-101) i foten på korten Leads och Support,
 * bara de tal diagrammen inte redan visar (Skickade och Svarsfrekvens, Eskalerade),
 * vart och ett en länk till raderna bakom det; och Driften (AD-138) i Supports fot,
 * bara för plattformsadmin i vyn admin.
 */
export function OversiktVy({ bas = "/dashboard" }: Readonly<{ bas?: string }>) {
  const { text, locale } = useLocale();
  // Läsrollen och kundbesöket skapar inget: knapparna står kvar avstängda med skälet (SK-039), som i Kommandopaletten.
  const skriv = useSkrivratt();
  const smal = useSmal();
  const tal = useTal();
  const { products, isPlatformAdmin, vy } = useDashboard();
  const harLeads = products.includes("leads");
  const harSupport = products.includes("support");
  // Kom igång visas aldrig i demon (OV-043): adminens demovy och den publika demon (/demo). En testarbetsyta
  // (isDemo) är ett konto som börjar tomt och får Kom igång, som i dagens Aktivitet (`nyArbetsyta` utan
  // isDemo; WorkspaceSection ger StartView ingen demo). Jfr LeadslistorView.tsx vid hamtaListor.
  const vag = usePathname();
  const demo = vy === "demo" || arPublikDemo(vag ?? "");
  // Driften (AD-138) bara för plattformsadmin i vyn admin, som supportöversikten.
  const visaDrift = isPlatformAdmin && vy === "admin";
  // Tillägget Snajp CRM: utan det hämtas och visas ingenting ur CRM:et. Innan backenden svarat är
  // beskedet okänt för en arbetsyta utan tillägget i `addons` (provperioden räknas bara där): då
  // väljs ingen form än, raden och Väntar på dig står som skelett, och CRM:et hämtas först på ett ja.
  const crmlage = useCrmlage();
  const harCrm = crmlage === "ja";
  const okant = crmlage === "okant";
  const idag = idagLokalt();

  const crm = useSvar<Crmdata>(
    harCrm
      ? async () => {
          const [oversikt, anslutningar] = await Promise.all([crmAnrop<Oversikt>("/oversikt"), crmAnrop<{ data: Anslutning[] }>("/v1/connections")]);
          return { oversikt, anslutningar: Object.fromEntries(anslutningar.data.map((a) => [a.id, a])) };
        }
      : null
  );
  const register = useSvar<Register>(
    harCrm
      ? async () => {
          const urval = await crmAnrop<Svarssida<Bolag>>(`/v1/companies?limit=${ORTSURVAL}&sort=name`);
          const helt = urval.next_cursor == null;
          return { urval: urval.data, helt, senast: await senastAndrade(urval.data, helt) };
        }
      : null
  );
  const uppgifter = useSvar<Uppgift[]>(
    harCrm
      ? async () => {
          const q = (status: string) => new URLSearchParams({ limit: "100", status, sort: "due" });
          const [att, pagaende] = await Promise.all([
            crmAnrop<Svarssida<Uppgift>>(`/v1/tasks?${q("todo")}`),
            crmAnrop<Svarssida<Uppgift>>(`/v1/tasks?${q("in_progress")}`).catch(() => ({ data: [] as Uppgift[], next_cursor: null }))
          ]);
          return [...att.data, ...pagaende.data];
        }
      : null
  );
  const irisuppgifter = useSvar<Irisuppgift[]>(harLeads ? async () => (await irisAnrop<{ uppgifter: Irisuppgift[] }>("/leads/uppgifter?oppna=1")).uppgifter : null);
  const konversationer = useSvar<Konversationer>(harLeads ? () => irisAnrop<Konversationer>("/leads/konversationer") : null);
  const ko = useSvar<number>(harLeads ? async () => ((await irisAnrop<{ items?: unknown[] }>("/leads/queue")).items ?? []).length : null);
  // Veckorna bär också veckans utfall (OV-101: skick och svar), och `coverage` säger vad som mäts.
  const veckosvar = useSvar<{ weeks: Vecka[]; coverage?: Tackning | null }>(harLeads ? () => irisAnrop<{ weeks: Vecka[]; coverage?: Tackning | null }>("/analytics/weekly?weeks=8") : null);
  const veckor = { ...veckosvar, data: veckosvar.data?.weeks ?? null };
  const senasteKorning = useSvar<KorningsRad | null>(harLeads ? async () => (await irisAnrop<{ korningar?: KorningsRad[] }>("/leads/korningar?limit=1")).korningar?.[0] ?? null : null);
  const support = useSvar<Supportsvar>(harSupport ? () => irisAnrop<Supportsvar>("/support/oversikt") : null);

  // Kom igång (OV-044): en arbetsyta utan aktivitet. Iris körningar räcker med den senaste (finns det någon alls);
  // kundtjänstens körningar (testkörningar inräknade) hämtas bara när Iris inte redan avgjort saken.
  const irisLaddad = !harLeads || !senasteKorning.laddar;
  const irisFel = harLeads && senasteKorning.fel != null && senasteKorning.data == null;
  const irisTom = !harLeads || (irisLaddad && !irisFel && senasteKorning.data == null);
  const usage = useSvar<Usage>(
    harSupport && !demo && irisTom
      ? async () => {
          try {
            const svar = await irisAnrop<{ dagar?: Usagedag[]; offline?: boolean }>("/usage?days=60");
            // Ett svar som bär `offline` räknas som saknad data (OV-048).
            if (svar?.offline) throw new Error("offline");
            return { dagar: svar?.dagar ?? [], ejAktiverad: false };
          } catch (e) {
            // 409 ej aktiverad: kundtjänsten har inte kört, och det är inget fel (OV-048).
            if (e instanceof CrmFel && e.status === 409 && e.kod === "ej_aktiverad") return { dagar: null, ejAktiverad: true };
            throw e;
          }
        }
      : null
  );
  const komIgang = visaKomIgang({
    demo,
    leads: harLeads,
    support: harSupport,
    iris: { laddad: irisLaddad, fel: irisFel, korningar: senasteKorning.data ? 1 : 0 },
    usage: { laddad: usage.data != null || usage.fel != null, fel: usage.fel != null && usage.data == null, ejAktiverad: usage.data?.ejAktiverad ?? false, dagar: usage.data?.dagar ?? null },
    nu: Date.now()
  });

  // OV-032: en Iris-körning som blivit klar läser om Leads-delens källor (och avgör Kom igång på nytt).
  // Händelsen sänds av CRM:ets KorningarVy och av dagens körformulär (LeadsRunForm, LeadsSnabbsok);
  // samma händelse som dagens Aktivitet.tsx lyssnar på. Ingen egen omhämtning utöver den.
  const lasOmLeads = [senasteKorning.igen, veckosvar.igen, konversationer.igen, ko.igen, irisuppgifter.igen] as const;
  useEffect(() => {
    if (!harLeads) return;
    const uppdatera = () => lasOmLeads.forEach((igen) => igen());
    window.addEventListener("snipra:leads-korning-klar", uppdatera);
    return () => window.removeEventListener("snipra:leads-korning-klar", uppdatera);
    // `igen` är stabila (useSvar); listan byggs om varje rendering men byter aldrig innehåll.
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [harLeads]);

  // Synkens körningar delas med skalet (synkkortet i sidofältet) och Synk.
  const { publicera } = useSynklage();
  useEffect(() => {
    if (crm.data) publicera(crm.data.oversikt.korningar);
  }, [crm.data, publicera]);
  const korningar = useAktuell(crm.data?.oversikt.korningar ?? null);

  // Tar provperioden slut mitt i besöket står svaren kvar i minnet: de räknas inte utan tillägget.
  const o = harCrm ? crm.data?.oversikt : undefined;
  const alla = o?.bolag.alla ?? 0;
  const kunder = o?.bolag.kund ?? 0;

  // Att rätta: poster som inte kom in i den senaste avslutade körningen per anslutning.
  const { rattas, rattaKorning } = useMemo(() => {
    if (!korningar) return { rattas: null, rattaKorning: null };
    const sedda = new Set<string>();
    let summa = 0;
    let forsta: Korning | null = null;
    for (const k of korningar) {
      if (k.status !== "completed") continue;
      const nyckel = k.connection_id ?? "";
      if (sedda.has(nyckel)) continue;
      sedda.add(nyckel);
      summa += attRatta(k);
      if (!forsta && attRatta(k) > 0) forsta = k;
    }
    return { rattas: summa, rattaKorning: forsta };
  }, [korningar]);

  // Uppgifterna: i dag och försenade räknas, och Väntar på dig visar den närmaste veckan.
  const gransen = lokalDag(new Date(Date.now() + FRAMAT_DAGAR * 864e5).toISOString());
  const crmUppgifter = useMemo(() => (harCrm ? (uppgifter.data ?? []) : []), [harCrm, uppgifter.data]);
  const forsenade = crmUppgifter.filter((u) => u.due_at && lokalDag(u.due_at) < idag).length + (irisuppgifter.data ?? []).filter((u) => u.forfaller && u.forfaller < idag).length;
  const iDag = crmUppgifter.filter((u) => u.due_at && lokalDag(u.due_at) === idag).length + (irisuppgifter.data ?? []).filter((u) => u.forfaller === idag).length;

  // Mötena ur konversationerna (del H steg 4): de närmaste bokade, och de i Möte bokat som saknar tid.
  // Högst tre möten och två Ange tid, så att uppgifterna inte trängs undan.
  const motesrader = konversationer.data?.konversationer;
  const vantar = useMemo<Vantar[]>(() => {
    const trad = (r: Motesrad) => `${bas}/leads/konversationer?trad=${encodeURIComponent(r.thread_id)}`;
    const { moten, utanTid } = harLeads && motesrader ? vantandeMoten(motesrader, Date.now(), FRAMAT_DAGAR) : { moten: [], utanTid: [] };
    const uppgiftsrader: Vantar[] = [
      ...crmUppgifter
        .filter((u) => u.due_at && lokalDag(u.due_at) <= gransen)
        .map((u) => ({
          nyckel: `c:${u.id}`,
          titel: u.title ?? text({ sv: "Utan titel", en: "Untitled" }),
          dag: u.due_at ? lokalDag(u.due_at) : null,
          under: null,
          href: `${bas}/uppgifter?uppgift=${encodeURIComponent(u.id)}`,
          slag: "crm" as const,
          ordning: u.due_at ? lokalDag(u.due_at) : "9999"
        })),
      ...(irisuppgifter.data ?? [])
        .filter((u) => u.forfaller && u.forfaller <= gransen)
        .map((u) => ({
          nyckel: `i:${u.id}`,
          titel: u.titel,
          dag: u.forfaller,
          under: null,
          href: `${bas}/leads/alla?lead=${encodeURIComponent(u.prospect_id)}`,
          slag: "iris" as const,
          ordning: u.forfaller ?? "9999"
        }))
    ].sort((a, b) => a.ordning.localeCompare(b.ordning));
    const motesrad: Vantar[] = [
      ...moten.map((r) => {
        const m = r.mote!;
        const dag = lokalDag(m.start!);
        const form = m.form !== "oklar" ? text(MOTES_FORM[m.form]) : null;
        return {
          nyckel: `m:${m.id}`,
          titel: r.company_name ?? text({ sv: "Okänt bolag", en: "Unknown company" }),
          dag,
          under: [moteTid(m, locale), form, r.contact_name].filter(Boolean).join(" · "),
          href: trad(r),
          slag: "mote" as const,
          ordning: `${dag}${m.start}`
        };
      }),
      ...utanTid.map((r) => ({
        nyckel: `t:${r.thread_id}`,
        titel: r.company_name ?? text({ sv: "Okänt bolag", en: "Unknown company" }),
        dag: null,
        under: text({ sv: "Mötet är bokat men saknar tid", en: "The meeting is booked but has no time" }),
        href: trad(r),
        slag: "angetid" as const,
        ordning: idag
      }))
    ];
    return [...motesrad, ...uppgiftsrader.slice(0, Math.max(0, 6 - motesrad.length))].sort((a, b) => a.ordning.localeCompare(b.ordning));
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [crmUppgifter, irisuppgifter.data, motesrader, harLeads, gransen, idag, bas, text, locale]);
  const vantarNamn = useVantarNamn(vantar, crmUppgifter, irisuppgifter.data ?? []);

  const anslutningsnamn = (k: Korning) => {
    const a = k.connection_id ? crm.data?.anslutningar[k.connection_id] : undefined;
    return a ? (SYSTEMNAMN[a.system] ?? a.name) : text({ sv: "Okänd anslutning", en: "Unknown connection" });
  };

  if (harCrm && crm.fel && !crm.data && !harLeads && !harSupport) {
    return (
      <Sida objekt="oversikt" rubrik={text({ sv: "Översikt", en: "Overview" })} utfyllnad="sida">
        <Felruta fel={crm.fel} igen={<Button size="sm" label={text({ sv: "Försök igen", en: "Try again" })} onClick={crm.igen} />} />
      </Sida>
    );
  }

  // Varken tillägget, Leads eller Support: översikten har inget att bära. Helsidan säger vad som
  // saknas och vägen vidare, i stället för en tom sida under rubriken. Bara på ett säkert nej.
  if (crmlage === "nej" && !harLeads && !harSupport) return <TillaggSaknas bas={bas} tillOversikten={false} />;

  // ---- Nyckeltalen: ett per del, och den mest brådskande rutan framhävd --------
  const sammanfattning = konversationer.data?.sammanfattning ?? null;
  const nyaSvar = sammanfattning?.nya_svar ?? null;
  const framhavd = forsenade > 0 ? "uppgifter" : (nyaSvar ?? 0) > 0 ? "leads" : harCrm && (rattas ?? 0) > 0 ? "ratta" : null;
  // Uppgifterna är CRM:ets och Iris; utan tillägget bara Iris, och utan Leads finns inga.
  const uppgifterKlara = harCrm ? uppgifter.data != null : irisuppgifter.data != null;
  const kort: React.ReactNode[] = [];
  if (harCrm) {
    kort.push(
      <Nyckeltalskort
        key="kunder"
        etikett={text({ sv: "Kunder", en: "Customers" })}
        varde={o ? kunder : null}
        rad={alla > 0 ? text({ sv: `av ${tal(alla)} bolag i registret`, en: `of ${tal(alla)} companies in the register` }) : text({ sv: "inga bolag än", en: "no companies yet" })}
        href={`${bas}/bolag`}
        label={text({ sv: `Kunder: ${kunder}. Öppna Bolag.`, en: `Customers: ${kunder}. Open Companies.` })}
      />
    );
  }
  if (harLeads) {
    kort.push(
      <Nyckeltalskort
        key="leads"
        framhavd={framhavd === "leads"}
        etikett={text({ sv: "Svar från leads", en: "Replies from leads" })}
        varde={nyaSvar}
        rad={
          harCrm
            ? ko.data != null
              ? text({ sv: `${tal(ko.data)} utkast att granska`, en: `${tal(ko.data)} drafts to review` })
              : undefined
            : // Utan tillägget har utkasten en egen ruta; raden bär då dagens återkopplingar.
              sammanfattning
              ? sammanfattning.aterkom_idag > 0
                ? text({ sv: `${tal(sammanfattning.aterkom_idag)} att återkomma till i dag`, en: `${tal(sammanfattning.aterkom_idag)} to get back to today` })
                : text({ sv: "inget att återkomma till i dag", en: "nothing to get back to today" })
              : undefined
        }
        href={`${bas}/leads`}
        label={text({ sv: `Nya svar från leads: ${nyaSvar ?? 0}. Öppna Leads-översikten.`, en: `New replies from leads: ${nyaSvar ?? 0}. Open the Leads overview.` })}
      />
    );
  }
  if (harSupport) {
    const s = support.data;
    kort.push(
      <Nyckeltalskort
        key="support"
        etikett={text({ sv: "Ärenden som väntar", en: "Cases waiting" })}
        varde={s ? s.vantande.antal : null}
        rad={s ? text({ sv: `${tal(s.nu.inkomna)} inkomna senaste ${s.period_dygn} dygnen`, en: `${tal(s.nu.inkomna)} received in the last ${s.period_dygn} days` }) : undefined}
        href={`${bas}/support`}
        label={text({ sv: `Ärenden som väntar: ${s?.vantande.antal ?? 0}. Öppna Support-översikten.`, en: `Cases waiting: ${s?.vantande.antal ?? 0}. Open the Support overview.` })}
      />
    );
  }
  if (harCrm || harLeads) {
    kort.push(
      <Nyckeltalskort
        key="uppgifter"
        framhavd={framhavd === "uppgifter"}
        etikett={text({ sv: "Uppgifter i dag", en: "Tasks today" })}
        varde={uppgifterKlara ? iDag + forsenade : null}
        rad={forsenade > 0 ? text({ sv: `varav ${tal(forsenade)} försenade`, en: `of which ${tal(forsenade)} overdue` }) : text({ sv: "inget är försenat", en: "nothing is overdue" })}
        // Utan tillägget finns bara uppgifterna hos Iris, och de står på sina leads.
        href={harCrm ? `${bas}/uppgifter` : `${bas}/leads/alla`}
        label={
          harCrm
            ? text({ sv: `Uppgifter i dag: ${iDag + forsenade}. Öppna Uppgifter.`, en: `Tasks today: ${iDag + forsenade}. Open Tasks.` })
            : text({ sv: `Uppgifter i dag: ${iDag + forsenade}. Öppna Leads.`, en: `Tasks today: ${iDag + forsenade}. Open Leads.` })
        }
      />
    );
  }
  // Utan tillägget fyller delarnas egna tal raden: Leads utkast och möten före uppgifterna, sedan Supportens.
  if (!harCrm) {
    const fyll: React.ReactNode[] = [];
    if (harLeads) {
      fyll.push(
        <Nyckeltalskort
          key="utkast"
          etikett={text({ sv: "Utkast att granska", en: "Drafts to review" })}
          varde={ko.data}
          rad={(ko.data ?? 0) > 0 ? text({ sv: "väntar på ditt ja", en: "waiting for your yes" }) : text({ sv: "inget väntar", en: "nothing is waiting" })}
          href={`${bas}/leads/utkast`}
          label={text({ sv: `Utkast att granska: ${ko.data ?? 0}. Öppna Utkast.`, en: `Drafts to review: ${ko.data ?? 0}. Open Drafts.` })}
        />,
        <Nyckeltalskort
          key="moten"
          etikett={text({ sv: "Möten bokade", en: "Meetings booked" })}
          varde={sammanfattning ? sammanfattning.moten : null}
          rad={text(motenRad(sammanfattning?.moten_utan_tid, { sv: "ur konversationerna", en: "from the conversations" }, tal))}
          href={`${bas}/leads/konversationer?vy=alla&steg=mote`}
          label={text({ sv: `Möten bokade: ${sammanfattning?.moten ?? 0}. Öppna konversationerna med möte.`, en: `Meetings booked: ${sammanfattning?.moten ?? 0}. Open the conversations with a meeting.` })}
        />
      );
    }
    if (harSupport) {
      const s = support.data;
      const besvarade = s ? s.nu.auto + s.nu.godkant : 0;
      const andel = s && s.nu.inkomna > 0 ? Math.round((besvarade / s.nu.inkomna) * 100) : null;
      fyll.push(
        <Nyckeltalskort
          key="besvarade"
          etikett={text({ sv: "Besvarade av agenten", en: "Answered by the agent" })}
          varde={andel != null ? text({ sv: `${andel} %`, en: `${andel}%` }) : s ? "–" : null}
          rad={s ? text({ sv: `${tal(besvarade)} av ${tal(s.nu.inkomna)} ärenden`, en: `${tal(besvarade)} of ${tal(s.nu.inkomna)} cases` }) : undefined}
          href={`${bas}/support`}
          label={text({ sv: "Besvarade av agenten. Öppna Support-översikten.", en: "Answered by the agent. Open the Support overview." })}
        />
      );
    }
    // Uppgifterna står sist i raden, som med tillägget.
    kort.splice(harLeads ? kort.length - 1 : kort.length, 0, ...fyll.slice(0, Math.max(0, 4 - kort.length)));
  }
  // Fyra i raden: utan en produkt fyller synkens Att rätta och sedan personerna platsen.
  if (harCrm && kort.length < 4) {
    kort.splice(
      kort.length - 1,
      0,
      <Nyckeltalskort
        key="ratta"
        framhavd={framhavd === "ratta"}
        etikett={text({ sv: "Att rätta", en: "To fix" })}
        varde={rattas}
        rad={rattas === 0 ? text({ sv: "allt kom in i senaste synken", en: "everything came in on the last sync" }) : text({ sv: "poster som inte kom in i synken", en: "records the sync could not import" })}
        href={rattaKorning ? `${bas}/synk?korning=${encodeURIComponent(rattaKorning.id)}` : `${bas}/synk`}
        label={text({ sv: `Att rätta: ${rattas ?? 0}. Öppna Synk.`, en: `To fix: ${rattas ?? 0}. Open Sync.` })}
      />
    );
  }
  if (harCrm && kort.length < 4) {
    kort.splice(
      1,
      0,
      <Nyckeltalskort
        key="personer"
        etikett={text({ sv: "Personer", en: "People" })}
        varde={o ? o.personer : null}
        rad={text({ sv: "kontaktpersoner hos bolagen", en: "contacts at the companies" })}
        href={`${bas}/personer`}
        label={text({ sv: `Personer: ${o?.personer ?? 0}. Öppna Personer.`, en: `People: ${o?.personer ?? 0}. Open People.` })}
      />
    );
  }

  // ---- Korten: Väntar på dig, och ett per del --------------------------------
  const paneler: React.ReactNode[] = [];
  // Utan tillägget bär kortet bara uppgifterna hos Iris. Sidan Uppgifter finns inte då, så länken leder till leadsen, där de står.
  // Medan beskedet är okänt står kortet som skelett, och länken väljs först när beskedet kommit (platsen
  // hålls, så att rubriken inte flyttar sig). Utan Leads finns kortet bara med tillägget: då ritas det
  // först på ett ja, så att en arbetsyta som bara har Support får sin stadiga form från början.
  const harVantar = harCrm || harLeads;
  if (harVantar) paneler.push(
    <Panelkort
      key="vantar"
      id="crm-vantar"
      titel={text({ sv: "Väntar på dig", en: "Waiting for you" })}
      hoger={
        <span className="flex shrink-0 items-center gap-1">
          {/* Steg 5.10: vägen till kön Att göra, till vänster om kortets egen länk, som står kvar där den stod.
              Bara när arbetsytan har en agent med en kö: utan Leads, Support och Kvitton är kön tom per definition. */}
          {koerFor(products).length > 0 ? (
            <Button
              variant="ghost"
              size="sm"
              label={text({ sv: "Att göra", en: "To do" })}
              icon={<Icon icon={ListChecks} size="sm" />}
              isIconOnly={smal}
              tooltip={text({ sv: "Allt som väntar på ett beslut från dig", en: "Everything waiting for a decision from you" })}
              href={`${bas}/att-gora`}
            />
          ) : null}
          {okant ? (
            <span className="invisible" aria-hidden>
              <Kortlank label={text({ sv: "Alla uppgifter", en: "All tasks" })} href={`${bas}/oversikt`} />
            </span>
          ) : harCrm ? (
            <Kortlank label={text({ sv: "Alla uppgifter", en: "All tasks" })} href={`${bas}/uppgifter`} />
          ) : (
            <Kortlank label={text({ sv: "Alla leads", en: "All leads" })} href={`${bas}/leads/alla`} />
          )}
        </span>
      }
    >
      {/* Ett samtal där kunden väntar på en människa står överst (Antons beställning 2026-12-03): det väntar
          på dig mer än något annat här. Widgeten ritas bara medan ett samtal väntar eller nyss slutat vänta. */}
      <div className="flex flex-col gap-4">
      <PagarWidget slag={SAMTALSLAG} />
      {okant ? (
        <Radskelett />
      ) : harCrm && uppgifter.fel && !uppgifter.data ? (
        <Kortfel igen={uppgifter.igen} />
      ) : !harCrm && irisuppgifter.fel && !irisuppgifter.data ? (
        <Kortfel igen={irisuppgifter.igen} />
      ) : (harCrm && !uppgifter.data) || (harLeads && irisuppgifter.laddar && !irisuppgifter.data) ? (
        <Radskelett />
      ) : vantar.length === 0 ? (
        <EmptyState
          isCompact
          icon={<Icon icon={ListTodo} size="lg" color="secondary" />}
          title={text({ sv: "Inget förfaller den närmaste veckan", en: "Nothing is due in the coming week" })}
          description={text({ sv: "Uppgifter med en dag hamnar här när dagen närmar sig.", en: "Tasks with a date show up here as the date draws near." })}
        />
      ) : (
        <ul className="-mx-2 flex flex-col">
          {vantar.map((v) => (
            <Kortrad
              key={v.nyckel}
              href={v.href}
              rubrik={v.titel}
              under={
                v.slag === "mote" || v.slag === "angetid"
                  ? (v.under ?? undefined)
                  : (vantarNamn[v.nyckel] ?? (v.slag === "iris" ? text({ sv: "Lead hos Iris", en: "Lead at Iris" }) : undefined))
              }
              start={
                v.slag === "mote" || v.slag === "angetid" ? (
                  <Objektikon ikon={v.slag === "mote" ? CalendarCheck : CalendarClock} ton="ockra" storlek={24} />
                ) : (
                  <Objektikon objekt={v.slag === "iris" ? "leads" : "uppgifter"} storlek={24} />
                )
              }
              slut={
                v.slag === "angetid" ? (
                  <span className="inline-flex shrink-0 items-center whitespace-nowrap text-[0.8125rem] font-semibold text-ink2">{text({ sv: "Ange tid", en: "Set a time" })}</span>
                ) : (
                  <Dag dag={v.dag} idag={idag} sprak={locale} />
                )
              }
            />
          ))}
        </ul>
      )}
      </div>
    </Panelkort>
  );

  if (harLeads) {
    const k = senasteKorning.data;
    const kl = k ? korningslage(k) : null;
    // Veckans utfall (OV-101): bara det diagrammet inte visar. Svaren är diagrammets egen serie och står
    // inte här; skick och svarsfrekvens för veckan som går, mot veckan före, och varje tal länkar till raderna.
    const lv = veckor.data ? veckansUtfall(veckor.data) : null;
    const tackning: Tackning = veckosvar.data?.coverage ?? {};
    const matt = (nyckel: "sent" | "replies") => tackning[nyckel] === true;
    const procent = (f: number | null) => (f == null ? "–" : text({ sv: `${f} %`, en: `${f}%` }));
    const leadsFot = lv ? (
      <Veckotal
        nu={lv.nu}
        forra={lv.forra}
        tal={[
          {
            id: "sent",
            namn: { sv: "Skickade", en: "Sent" },
            varde: matt("sent") ? tal(lv.nu.sent ?? 0) : null,
            forra: lv.forra && matt("sent") ? tal(lv.forra.sent ?? 0) : null,
            href: `${bas}/leads/utkast?vy=skickat`,
            oppna: text({ sv: "Öppna de skickade mejlen.", en: "Open the sent emails." })
          },
          {
            id: "frekvens",
            namn: { sv: "Svarsfrekvens", en: "Reply rate" },
            varde: matt("sent") && matt("replies") ? procent(svarsfrekvens(lv.nu.replies ?? 0, lv.nu.sent ?? 0)) : null,
            forra: lv.forra && matt("sent") && matt("replies") ? procent(svarsfrekvens(lv.forra.replies ?? 0, lv.forra.sent ?? 0)) : null,
            href: `${bas}/leads`,
            oppna: text({ sv: "Öppna Leads-översikten.", en: "Open the Leads overview." })
          }
        ]}
      />
    ) : undefined;
    paneler.push(
      <Panelkort key="leads" id="crm-leads" titel={text({ sv: "Leads", en: "Leads" })} hoger={<Kortlank label={text({ sv: "Leads-översikt", en: "Leads overview" })} href={`${bas}/leads`} />} fot={leadsFot}>
        <div className="flex flex-col gap-4">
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
              hojd={180}
            />
          ) : (
            <Skeleton width="100%" height={200} radius={3} />
          )}
          {/* Senaste körningen som widget (Antons beställning 2026-12-03): levande med förloppet medan Iris
              arbetar, utfallet en stund när hon blivit klar, och annars det senaste lugnt. Samma läge som rutan
              i sidofältet (pagar/PagarKalla.tsx). Raden som stod här är reserven innan läget hämtats. */}
          <div className="crm-pagar-ram border-t border-ink/[0.07] pt-3">
            <PagarWidget
              slag={KORNINGSLAG}
              senast
              alla={{ label: text({ sv: "Alla körningar", en: "All runs" }), href: `${bas}/leads/korningar` }}
              reserv={
                k && kl ? (
                  <ul className="-mx-2 flex flex-col">
                    <Kortrad
                      href={`${bas}/leads/korningar/${encodeURIComponent(k.job_id)}`}
                      rubrik={text({ sv: "Senaste körningen", en: "Latest run" })}
                      under={utfallText(k, text)}
                      ton={LAGE[kl].prick}
                      pulserar={kl === "pagar"}
                      tid={k.completed_at ?? k.created_at}
                    />
                  </ul>
                ) : null
              }
            />
          </div>
        </div>
      </Panelkort>
    );
  }

  if (harSupport) {
    const s = support.data;
    const besvaradeNu = s ? s.nu.auto + s.nu.godkant : 0;
    const andelNu = s && s.nu.inkomna > 0 ? Math.round((besvaradeNu / s.nu.inkomna) * 100) : null;
    const andelForra = s && s.forra.inkomna > 0 ? Math.round(((s.forra.auto + s.forra.godkant) / s.forra.inkomna) * 100) : null;
    const andelText =
      andelNu != null
        ? andelForra != null
          ? text({
              sv: `Agenten besvarade ${andelNu} % av ärendena de senaste ${s?.period_dygn} dygnen, mot ${andelForra} % perioden innan.`,
              en: `The agent answered ${andelNu}% of the cases in the last ${s?.period_dygn} days, against ${andelForra}% the period before.`
            })
          : text({ sv: `Agenten besvarade ${andelNu} % av ärendena de senaste ${s?.period_dygn} dygnen.`, en: `The agent answered ${andelNu}% of the cases in the last ${s?.period_dygn} days.` })
        : undefined;
    // Veckans utfall (OV-101): bara det diagrammet inte visar. Inkomna och besvarade är diagrammets egen sista
    // stapel; de eskalerade ärendena veckan som går, mot veckan före, med en länk till dem.
    // Källan är `/support/oversikt` (samma veckor som kortets diagram och SupportOversiktVy), inte
    // `weekly_analytics` som OV-101 beskriver: valt så att foten räknar som diagrammet ovanför den.
    const sveckan = s ? veckansUtfall(s.veckor) : null;
    // Driften (AD-138): bara när svaret bär den, och bara för plattformsadmin i vyn admin.
    const drift = visaDrift && s?.drift ? s.drift : null;
    const usd = drift ? kostnadUsd(drift.tokens_in, drift.tokens_out) : 0;
    const dn = drift && s ? driftnyckeltal(drift, s.nu.inkomna, usd) : null;
    const dygn = s?.period_dygn ?? 28;
    // Alla tal i meningen med språkets decimaltecken (AD-138: USD, och kostnaden per ärende).
    const decimal = (n: number | null | undefined, siffror: number) =>
      n == null ? "–" : n.toLocaleString(locale === "sv" ? "sv-SE" : "en-GB", { minimumFractionDigits: siffror, maximumFractionDigits: siffror });
    const driftPerArende = decimal(dn?.perArende, 1);
    const driftKostnad = `$${decimal(usd, 2)}`;
    const driftKostnadPerArende = dn?.usdPerArende != null ? `$${decimal(dn.usdPerArende, 3)}` : "–";
    const driftCache = dn?.cacheAndel != null ? `${Math.round(dn.cacheAndel * 100)}${locale === "sv" ? " %" : "%"}` : "–";
    const driftModell = drift?.modell ?? "–";
    // Meningen om andelen står som förut: först i foten, som egen rad i samma form (Panelkortets text i foten).
    // Det nya (veckans eskalerade, Driften) står för sig under den.
    const supportFot =
      sveckan || drift ? (
        <div className="flex flex-col gap-4">
          {andelText ? (
            <Text type="supporting" color="secondary">
              {andelText}
            </Text>
          ) : null}
          {sveckan ? (
            <Veckotal
              nu={sveckan.nu}
              forra={sveckan.forra}
              tal={[
                {
                  id: "eskalerade",
                  namn: { sv: "Eskalerade", en: "Escalated" },
                  varde: tal(sveckan.nu.eskalerade),
                  forra: sveckan.forra ? tal(sveckan.forra.eskalerade) : null,
                  href: `${bas}/support/arenden?status=escalated`,
                  oppna: text({ sv: "Öppna de eskalerade ärendena.", en: "Open the escalated cases." })
                }
              ]}
            />
          ) : null}
          {drift && dn ? (
            <div className="rounded-[10px] border border-dashed border-ink/[0.18] px-3 py-2.5">
              <Text type="supporting" color="secondary">
                {text({
                  sv: `Driften, syns bara för Snajp-admin: ${tal(drift.korningar)} körningar (${driftPerArende} per ärende), ${driftKostnad} (${driftKostnadPerArende} per ärende), ${driftCache} ur cachen, modell ${driftModell}. Senaste ${dygn} dygnen.`,
                  en: `Operations, visible to Snajp admins only: ${tal(drift.korningar)} runs (${driftPerArende} per case), ${driftKostnad} (${driftKostnadPerArende} per case), ${driftCache} from cache, model ${driftModell}. Last ${dygn} days.`
                })}
              </Text>
            </div>
          ) : null}
        </div>
      ) : (
        andelText
      );
    paneler.push(
      <Panelkort
        key="support"
        id="crm-support"
        titel={text({ sv: "Support", en: "Support" })}
        hoger={<Kortlank label={text({ sv: "Support-översikt", en: "Support overview" })} href={`${bas}/support`} />}
        fot={supportFot}
      >
        {/* Utan Leads och tillägget finns inget Väntar på dig: då står samtalet som väntar här, överst i Support. */}
        <div className="flex flex-col gap-4">
        {harVantar ? null : <PagarWidget slag={SAMTALSLAG} />}
        {support.fel && !s ? (
          <Kortfel igen={support.igen} />
        ) : s ? (
          <Veckograf
            veckor={s.veckor.slice(-8)}
            etikett={{ sv: "Inkomna och besvarade ärenden per vecka", en: "Received and answered cases per week" }}
            serier={[
              { nyckel: "inkomna", namn: { sv: "Inkomna", en: "Received" }, farg: "oklch(var(--chart-blue))", ton: "bla" },
              { nyckel: "besvarade", namn: { sv: "Besvarade", en: "Answered" }, farg: "oklch(var(--moss))", ton: "mossa" }
            ]}
            hojd={180}
          />
        ) : (
          <Skeleton width="100%" height={200} radius={3} />
        )}
        </div>
      </Panelkort>
    );
  }

  const udda = paneler.length % 2 === 1;
  // Okänt besked: skelett på radens plats, så att inga tal ritas som sedan byts. Lika många som den
  // stadiga formen har: två för en arbetsyta som bara har Support (utan tillägget är det dess rad),
  // annars fyra. Bara en Support-arbetsyta i provperiod får då ett byte, från två till fyra.
  const skelett = !harLeads && harSupport ? 2 : 4;
  const rad = okant ? Array.from({ length: skelett }, (_, i) => <Nyckeltalsskelett key={`s${i}`} index={i} />) : kort;

  return (
    <Sida
      objekt="oversikt"
      rubrik={text({ sv: "Översikt", en: "Overview" })}
      atgarder={
        harCrm ? (
          <Button variant="primary" label={text({ sv: "Nytt bolag", en: "New company" })} icon={<Icon icon={Plus} size="sm" />} href={skriv.far ? `${bas}/bolag?ny=1` : undefined} isDisabled={!skriv.far} tooltip={skriv.skal ?? undefined} />
        ) : undefined
      }
      utfyllnad="sida"
    >
      <div className="flex flex-col gap-4 pt-2">
        {/* Fyra nyckeltal: 4 i bredd, 2 + 2 på mellanbredd, 1 på mobil, aldrig 3 + 1. */}
        {rad.length > 2 ? (
          <Grid columns={{ minWidth: 420, max: 2, repeat: "fit" }} gap={4}>
            <Grid columns={{ minWidth: 150, max: 2, repeat: "fit" }} gap={4}>
              {rad.slice(0, 2)}
            </Grid>
            <Grid columns={{ minWidth: 150, max: 2, repeat: "fit" }} gap={4}>
              {rad.slice(2, 4)}
            </Grid>
          </Grid>
        ) : rad.length > 0 ? (
          // Bara Support utan tillägget: två tal, som delar hela bredden.
          <Grid columns={{ minWidth: 150, max: 2, repeat: "fit" }} gap={4}>
            {rad}
          </Grid>
        ) : null}

        {/* Kom igång (OV-044, SU-190): ett kort i hela bredden, först i kortens rutnät, bara medan arbetsytan
            saknar aktivitet. Det försvinner av sig självt vid första körningen; inget annat flyttar sig för en kund som kört. */}
        {komIgang ? <KomIgangKort bas={bas} leads={harLeads} support={harSupport} /> : null}

        {/* Två kort i bredd. Är de udda till antalet tar Väntar på dig hela bredden. */}
        <div className="grid grid-cols-1 gap-4 lg:grid-cols-2">
          {paneler.map((p, i) => (
            <div key={i} className={udda && i === 0 ? "min-w-0 lg:col-span-2" : "min-w-0"}>
              {p}
            </div>
          ))}
        </div>

        {/* Kundstocken, som den stod före 2026-11-28: ringen och synkarna, orterna och de senast ändrade. Bara med tillägget. */}
        {harCrm ? (
        <>
        <Grid columns={{ minWidth: 360, max: 2, repeat: "fit" }} gap={4}>
          <Panelkort id="crm-ring" titel={text({ sv: "Bolag per relation", en: "Companies by relation" })}>
            {crm.fel && !o ? (
              <Kortfel igen={crm.igen} />
            ) : !o ? (
              <Skeleton width="100%" height={260} radius={3} />
            ) : alla === 0 ? (
              <EmptyState
                isCompact
                icon={<Icon icon={Building2} size="lg" color="secondary" />}
                title={text({ sv: "Inga bolag än", en: "No companies yet" })}
                description={text({ sv: "Ringen fylls när det första bolaget finns.", en: "The ring fills in once the first company exists." })}
              />
            ) : (
              <Ringdiagram
                delar={RING.map<Ringdel>((r) => ({ ...r, antal: o.bolag[r.nyckel] ?? 0 }))}
                enhet={{ sv: "bolag", en: "companies" }}
                enhetEtt={{ sv: "bolag", en: "company" }}
                etikett={{ sv: "Bolag per relation", en: "Companies by relation" }}
                totalt={alla}
              />
            )}
          </Panelkort>

          <Panelkort
            id="crm-synkar"
            titel={text({ sv: "Senaste synkarna", en: "Latest syncs" })}
            hoger={
              <Button
                variant="ghost"
                size="sm"
                label={text({ sv: "Öppna Synk", en: "Open Sync" })}
                endContent={<Icon icon={ArrowRight} size="sm" />}
                href={`${bas}/synk`}
              />
            }
          >
            {crm.fel && !o ? (
              <Kortfel igen={crm.igen} />
            ) : !o || !korningar ? (
              <Radskelett />
            ) : korningar.length === 0 ? (
              <EmptyState
                isCompact
                icon={<Icon icon={RefreshCw} size="lg" color="secondary" />}
                title={text({ sv: "Ingen synk har körts än", en: "No sync has run yet" })}
                description={text({ sv: "Koppla ert CRM eller ekonomisystem så kommer kundstocken in här.", en: "Connect your CRM or accounting system and the customer base comes in here." })}
                actions={<Button label={text({ sv: "Ny anslutning", en: "New connection" })} href={skriv.far ? `${bas}/synk?ny=1` : undefined} isDisabled={!skriv.far} tooltip={skriv.skal ?? undefined} />}
              />
            ) : (
              <ul className="-mx-2 flex flex-col">
                {korningar.slice(0, 5).map((k) => (
                  <Synkrad key={k.id} k={k} namn={anslutningsnamn(k)} href={`${bas}/synk?korning=${encodeURIComponent(k.id)}`} />
                ))}
              </ul>
            )}
          </Panelkort>
        </Grid>

        <Grid columns={{ minWidth: 360, max: 2, repeat: "fit" }} gap={4}>
          <Panelkort
            id="crm-orter"
            titel={text({ sv: "Största orterna", en: "Largest cities" })}
            fot={
              register.data && !register.data.helt
                ? text({
                    sv: `Räknat på de första ${tal(register.data.urval.length)} bolagen i bokstavsordning av ${tal(alla)}.`,
                    en: `Counted from the first ${tal(register.data.urval.length)} companies alphabetically, of ${tal(alla)}.`
                  })
                : undefined
            }
          >
            {register.fel && !register.data ? <Kortfel igen={register.igen} /> : register.data ? <Orter bolag={register.data.urval} /> : <Radskelett />}
          </Panelkort>

          {/* Senast hos kunderna (del I steg 5): panelen Senast ändrade, utökad med det som hänt hos bolagen,
              ur samma tidslinje som bolagets historik och med samma ord. En äldre backend utan fältet ger
              listan över senast ändrade bolag som förut. */}
          <Panelkort
            id="crm-senast"
            titel={text({ sv: "Senast hos kunderna", en: "Latest with customers" })}
            hoger={
              <Button
                variant="ghost"
                size="sm"
                label={text({ sv: "Alla bolag", en: "All companies" })}
                endContent={<Icon icon={ArrowRight} size="sm" />}
                href={`${bas}/bolag`}
              />
            }
          >
            {o?.senast_hos_kunderna && o.senast_hos_kunderna.length > 0 ? (
              <ul className="-mx-2 flex flex-col">
                {o.senast_hos_kunderna.map(({ company: b, entry }) => {
                  const r = tidslinjerad(entry, text, locale);
                  return (
                    <li key={`${b.id}:${entry.key}`} className="flex min-h-11 items-center gap-3 rounded-[10px] px-2 py-1">
                      <Objektikon ikon={r.ikon} ton={r.ton} storlek={24} />
                      <span className="flex min-w-0 flex-1 flex-col">
                        <Postchip namn={b.name ?? text({ sv: "Namnlöst bolag", en: "Unnamed company" })} href={`${bas}/bolag?bolag=${encodeURIComponent(b.id)}`} />
                        <span className="truncate text-[0.8125rem] text-ink-muted">{r.vad}</span>
                      </span>
                      {b.relation ? (
                        <span className="hidden sm:inline-flex">
                          <Relationsetikett relation={b.relation} />
                        </span>
                      ) : null}
                      <span className="shrink-0 whitespace-nowrap text-right sm:w-[9.5rem]">
                        <Timestamp value={entry.at} format="relative" />
                      </span>
                    </li>
                  );
                })}
              </ul>
            ) : register.fel && !register.data ? (
              <Kortfel igen={register.igen} />
            ) : !register.data ? (
              <Radskelett />
            ) : register.data.senast.length === 0 ? (
              <EmptyState
                isCompact
                icon={<Icon icon={Building2} size="lg" color="secondary" />}
                title={text({ sv: "Inga bolag än", en: "No companies yet" })}
                description={text({ sv: "Lägg till ett bolag eller koppla en synk.", en: "Add a company or connect a sync." })}
              />
            ) : (
              <ul className="-mx-2 flex flex-col">
                {register.data.senast.map((b) => (
                  <li key={b.id} className="flex h-11 items-center gap-3 rounded-[10px] px-2">
                    <span className="min-w-0 flex-1">
                      <Postchip
                        namn={b.name ?? text({ sv: "Namnlöst bolag", en: "Unnamed company" })}
                        href={`${bas}/bolag?bolag=${encodeURIComponent(b.id)}`}
                      />
                    </span>
                    <span className="hidden sm:inline-flex">
                      <Relationsetikett relation={b.relation} />
                    </span>
                    {b.updated_at ? (
                      <span className="shrink-0 whitespace-nowrap text-right sm:w-[9.5rem]">
                        <Timestamp value={b.updated_at} format="relative" />
                      </span>
                    ) : null}
                  </li>
                ))}
              </ul>
            )}
          </Panelkort>
        </Grid>
        </>
        ) : null}
      </div>
    </Sida>
  );
}

/** Ett tal i veckans utfall: värdet för veckan som går, samma tal veckan före, och vyn med raderna bakom det. */
type Veckotalpost = { id: string; namn: Localized; varde: string | null; forra: string | null; href: string; oppna: string };

/** Veckans nummer ur backendens etikett ("v49", "W49"). */
const veckonummer = (v: { week: string }) => v.week.replace(/^[vVwW]/, "");

/** Pågår veckan? Serien slutar med veckan som går, men exempeldata kan vara äldre. */
function veckanPagar(v: { start?: string }): boolean {
  const start = v.start ? Date.parse(v.start) : NaN;
  return Number.isFinite(start) && Date.now() - start < 7 * 864e5;
}

/**
 * Veckans utfall i ett kort (OV-101): de tal diagrammet ovanför inte visar, vart och
 * ett en länk till vyn med raderna bakom det. Talet står med veckan det gäller, och
 * jämförelsen på raden under: medan veckan pågår står "hittills" vid talet och
 * jämförelsen gäller HELA veckan före, så att en måndag morgon inte ser ut som ett ras.
 * Ett tal utan källa (`coverage`) är ett streck med "Mäts inte ännu" utskrivet.
 */
function Veckotal({ nu, forra, tal }: Readonly<{ nu: { week: string; start?: string }; forra: { week: string } | null; tal: Veckotalpost[] }>) {
  const { text } = useLocale();
  const nr = veckonummer(nu);
  const nrForra = forra ? veckonummer(forra) : "";
  const pagar = veckanPagar(nu);
  const hittills = text({ sv: "hittills", en: "so far" });
  // "hittills" står bara vid ett tal: inte vid ett streck (ingen kvot utan skick) eller ett omätt tal.
  const medHittills = (v: string | null) => v != null && v !== "–" && pagar;
  const matsInte = text({ sv: "Mäts inte ännu", en: "Not measured yet" });
  return (
    <ul className="grid grid-cols-2 gap-3 border-t border-ink/[0.08] pt-3 sm:gap-4">
      {tal.map((x) => {
        const talnamn = text(x.namn);
        const namn = text({ sv: `${talnamn} vecka ${nr}`, en: `${talnamn} week ${nr}` });
        const jamforelse =
          x.varde == null
            ? matsInte
            : x.forra == null
              ? null
              : pagar
                ? text({ sv: `Hela vecka ${nrForra}: ${x.forra}`, en: `All of week ${nrForra}: ${x.forra}` })
                : text({ sv: `Vecka ${nrForra}: ${x.forra}`, en: `Week ${nrForra}: ${x.forra}` });
        const etikett = [`${namn}: ${x.varde ?? "–"}${medHittills(x.varde) ? ` ${hittills}` : ""}.`, jamforelse ? `${jamforelse}.` : "", x.oppna].filter(Boolean).join(" ");
        return (
          <li key={x.id} className="min-w-0">
            <NextLink href={x.href} aria-label={etikett} className="crm-synkrad -mx-2 flex min-h-11 flex-col justify-center rounded-[10px] px-2 py-1.5 no-underline">
              <span className="truncate text-[0.8125rem] text-ink-muted">{namn}</span>
              <span className="mt-0.5 flex items-baseline gap-1.5">
                <span className="crm-tal text-[1.25rem] font-semibold tabular-nums text-ink">{x.varde ?? "–"}</span>
                {medHittills(x.varde) ? <span className="text-[0.8125rem] text-ink-muted">{hittills}</span> : null}
              </span>
              {jamforelse ? <span className="truncate text-[0.8125rem] tabular-nums text-ink-muted">{jamforelse}</span> : null}
            </NextLink>
          </li>
        );
      })}
    </ul>
  );
}

/** Förfallodagen i Väntar på dig: passerad i varningsfärg med egen ikon, dagens dag halvfet. */
function Dag({ dag, idag, sprak }: Readonly<{ dag: string | null; idag: string; sprak: "sv" | "en" }>) {
  const { text } = useLocale();
  if (!dag) return null;
  const sen = dag < idag;
  return (
    <span className={`inline-flex shrink-0 items-center gap-1.5 whitespace-nowrap text-[0.8125rem] tabular-nums ${sen ? "text-danger" : dag === idag ? "font-semibold text-ink" : "text-ink2"}`}>
      <Icon icon={sen ? CalendarX2 : CalendarClock} size="xsm" color="inherit" />
      {dag === idag ? text({ sv: "I dag", en: "Today" }) : dagtext(dag, sprak, true)}
      {sen ? <span className="sr-only">{text({ sv: ", har passerat", en: ", has passed" })}</span> : null}
    </span>
  );
}

/**
 * Namnen under raderna i Väntar på dig: bolaget, personen eller affären för en
 * CRM-uppgift, bolaget för en uppgift hos Iris. Bara de högst sex rader som visas.
 */
function useVantarNamn(rader: Vantar[], crm: Uppgift[], iris: Irisuppgift[]): Record<string, string> {
  const [namn, setNamn] = useState<Record<string, string>>({});
  const nycklar = rader.map((r) => r.nyckel).join(",");
  useEffect(() => {
    let levande = true;
    for (const r of rader) {
      if (namn[r.nyckel]) continue;
      const id = r.nyckel.slice(2);
      let uppslag: Promise<string | null>;
      if (r.slag === "iris") {
        const u = iris.find((x) => x.id === id);
        if (!u) continue;
        uppslag = irisAnrop<{ prospect?: { company_name?: string | null } }>(`/leads/prospects/${encodeURIComponent(u.prospect_id)}`).then((s) => s.prospect?.company_name ?? null);
      } else {
        const u = crm.find((x) => x.id === id);
        if (!u) continue;
        uppslag = u.company_id
          ? crmAnrop<Bolag>(`/v1/companies/${encodeURIComponent(u.company_id)}`).then((b) => b.name)
          : u.deal_id
            ? crmAnrop<Affar>(`/v1/deals/${encodeURIComponent(u.deal_id)}`).then((a) => a.name)
            : u.person_id
              ? crmAnrop<Person>(`/v1/people/${encodeURIComponent(u.person_id)}`).then((p) => [p.first_name, p.last_name].filter(Boolean).join(" ") || null)
              : Promise.resolve(null);
      }
      uppslag.then((n) => levande && n && setNamn((f) => ({ ...f, [r.nyckel]: n }))).catch(() => undefined);
    }
    return () => {
      levande = false;
    };
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [nycklar]);
  return namn;
}

/** En körning: statusprick, anslutning, utfall i klartext, relativ tid. Pågående har förloppsstapel. */
function Synkrad({ k, namn, href }: Readonly<{ k: Korning; namn: string; href: string }>) {
  const { text } = useLocale();
  const tal = (n: number) => n.toLocaleString("sv-SE");
  const ratta = attRatta(k);
  const utfall =
    k.status === "failed"
      ? text(k.error ? kodtext(KORNINGSFEL, k.error) : { sv: "Körningen misslyckades.", en: "The run failed." })
      : k.status === "queued"
        ? text({ sv: "Väntar på att starta", en: "Waiting to start" })
        : avslutar(k)
          ? text({ sv: `Avslutar, ${tal(k.counts.total)} poster behandlade`, en: `Finishing, ${tal(k.counts.total)} records processed` })
          : k.status === "processing"
          ? text({ sv: `${tal(klara(k))} av ${tal(k.counts.total)} poster`, en: `${tal(klara(k))} of ${tal(k.counts.total)} records` })
          : ratta > 0
            ? text({
                sv: `${k.counts.created} nya, ${k.counts.updated} ändrade, ${ratta} att rätta`,
                en: `${k.counts.created} new, ${k.counts.updated} changed, ${ratta} to fix`
              })
            : text({
                sv: `${k.counts.created} nya, ${k.counts.updated} ändrade, inget att rätta`,
                en: `${k.counts.created} new, ${k.counts.updated} changed, nothing to fix`
              });
  const ton = k.status === "failed" ? ("fara" as const) : pagar(k) || ratta > 0 ? ("ockra" as const) : ("mossa" as const);
  const status =
    k.status === "failed"
      ? text({ sv: "Misslyckades", en: "Failed" })
      : pagar(k)
        ? text({ sv: "Pågår", en: "Running" })
        : text({ sv: "Klar", en: "Completed" });
  const tid = k.completed_at ?? k.created_at;
  return (
    <li>
      <NextLink href={href} className="crm-synkrad flex min-h-11 flex-col justify-center gap-1.5 rounded-[10px] px-2 py-2 no-underline">
      {/* På mobil står utfallet på en egen rad under namnet och tiden. Utfallet
          bryter i stället för att kapas: ett felmeddelande ska gå att läsa färdigt. */}
      <span className="grid grid-cols-[0.5rem_minmax(0,1fr)_auto] items-center gap-x-3 gap-y-0.5 sm:grid-cols-[0.5rem_6rem_minmax(0,1fr)_auto]">
        <Prick ton={ton} pulserar={pagar(k)} />
        <span className="truncate text-[0.875rem] font-semibold text-ink">{namn}</span>
        <span
          className="col-span-2 col-start-2 row-start-2 line-clamp-2 text-[0.875rem] text-ink-muted sm:col-span-1 sm:col-start-auto sm:row-start-auto"
          title={utfall}
        >
          <span className="sr-only">{`${status}. `}</span>
          {utfall}
          {/* Har körningen gått vidare till supporten står det på samma rad, inget mer. */}
          {k.support ? (
            <span>
              {k.support.ticket
                ? text({ sv: `, hos supporten (ärende ${k.support.ticket})`, en: `, with support (case ${k.support.ticket})` })
                : text({ sv: ", hos supporten", en: ", with support" })}
            </span>
          ) : null}
        </span>
        {tid ? (
          <span className="col-start-3 row-start-1 whitespace-nowrap text-right sm:col-start-auto sm:row-start-auto">
            <Timestamp value={tid} format="relative" isLive={pagar(k)} />
          </span>
        ) : null}
      </span>
      {k.status === "processing" ? (
        <span className="pl-5">
          <ProgressBar
            label={text({ sv: `Förloppet för ${namn}`, en: `Progress for ${namn}` })}
            isLabelHidden
            value={klara(k)}
            max={Math.max(k.counts.total, 1)}
            isIndeterminate={k.counts.total === 0 || avslutar(k)}
          />
        </span>
      ) : null}
      </NextLink>
    </li>
  );
}

/** De sex vanligaste orterna som liggande, helt rundade staplar i Bolags blå. */
function Orter({ bolag }: Readonly<{ bolag: Bolag[] }>) {
  const { text, locale } = useLocale();
  const tal = (n: number) => n.toLocaleString(locale === "sv" ? "sv-SE" : "en-GB");
  const orter = useMemo(() => {
    const rakning = new Map<string, number>();
    for (const b of bolag) {
      const ort = b.address.city?.trim();
      if (ort) rakning.set(ort, (rakning.get(ort) ?? 0) + 1);
    }
    return [...rakning.entries()].sort((a, b) => b[1] - a[1] || a[0].localeCompare(b[0], "sv")).slice(0, 6);
  }, [bolag]);

  if (orter.length === 0) {
    return (
      <Text color="secondary">
        {text({ sv: "Inget bolag har en ort ifylld än.", en: "No company has a city filled in yet." })}
      </Text>
    );
  }
  const storst = orter[0][1];
  const medOrt = bolag.filter((b) => b.address.city?.trim()).length;
  return (
    <ul className="flex flex-col gap-3.5">
      {orter.map(([ort, antal]) => (
        <li key={ort}>
          <Tooltip
            content={text({
              sv: `${ort}: ${tal(antal)} bolag, ${Math.round((antal / medOrt) * 100)} % av dem med ort`,
              en: `${ort}: ${tal(antal)} companies, ${Math.round((antal / medOrt) * 100)}% of those with a city`
            })}
            hasHoverIndication={false}
          >
            <span
              className="grid grid-cols-[6.5rem_1fr_2.5rem] items-center gap-3 rounded-[6px] focus-visible:outline focus-visible:outline-2 focus-visible:outline-offset-4 focus-visible:outline-[var(--focus-outline-color)]"
              tabIndex={0}
            >
              <span className="truncate text-[0.875rem] text-ink2">{ort}</span>
              <span className="h-3 overflow-hidden rounded-full bg-ink/[0.06]">
                <span
                  className="block h-full rounded-full"
                  style={{ width: `${Math.max(4, (antal / storst) * 100)}%`, backgroundColor: "oklch(var(--chart-blue))" }}
                />
              </span>
              <span className="text-right text-[0.875rem] font-semibold tabular-nums text-ink">{tal(antal)}</span>
            </span>
          </Tooltip>
        </li>
      ))}
    </ul>
  );
}
