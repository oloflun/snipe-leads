"use client";

import { useCallback, useDeferredValue, useEffect, useMemo, useRef, useState } from "react";
import { useSearchParams } from "next/navigation";
import { Building2, CalendarClock, History, Phone, PhoneCall, PhoneOff, SearchX, Send, UserRound } from "lucide-react";
import { Avatar } from "@astryxdesign/core/Avatar";
import { Badge } from "@astryxdesign/core/Badge";
import { Banner } from "@astryxdesign/core/Banner";
import { Button } from "@astryxdesign/core/Button";
import type { ISODateString } from "@astryxdesign/core/Calendar";
import { DateInput } from "@astryxdesign/core/DateInput";
import { Dialog, DialogHeader } from "@astryxdesign/core/Dialog";
import { EmptyState } from "@astryxdesign/core/EmptyState";
import { Icon } from "@astryxdesign/core/Icon";
import { Layout, LayoutContent, LayoutFooter } from "@astryxdesign/core/Layout";
import { List, ListItem } from "@astryxdesign/core/List";
import { Pagination } from "@astryxdesign/core/Pagination";
import { RadioList, RadioListItem } from "@astryxdesign/core/RadioList";
import { Selector } from "@astryxdesign/core/Selector";
import { HStack } from "@astryxdesign/core/Stack";
import { Table, pixel, proportional, type TableColumn } from "@astryxdesign/core/Table";
import { Text } from "@astryxdesign/core/Text";
import { TextArea } from "@astryxdesign/core/TextArea";
import { TextInput } from "@astryxdesign/core/TextInput";
import { useToast } from "@astryxdesign/core/Toast";
import { SIDSTORLEK, useSida } from "@/components/leads/sidindelning";
import { LeadPanel } from "@/components/crm/app/iris/LeadPanel";
import { Kolumnrubrik, Lankpiller, Postchip, Tabellskelett, Vyval, grannfokus, tonFor, tonklass, useSkrivratt, useSmal, utanBolagsform } from "@/components/crm/app/kit";
import { Felruta, Sida } from "@/components/crm/app/Sida";
import { useNotiser } from "@/components/crm/app/Notiser";
import { useDashboard } from "@/components/dashboard/DashboardContext";
import { CrmFel } from "@/lib/crm/api";
import { LEADS_UPPDATERADE, PANELENS_KALLA, meddelaLeadsUppdaterade } from "@/lib/crm/iris/anrop";
import { SAMTALSUTFALL } from "@/lib/crm/iris/lead";
import {
  AVSLUTANDE,
  UTFALLEN,
  anmalSamtalsvy,
  anstalldaText,
  hamtaSamtalslista,
  meddelaRingIdag,
  registreraSamtal,
  type RingIdag,
  type Samtalslista,
  type Samtalsrad,
  type Utfall
} from "@/lib/crm/iris/samtal";
import { useLocale, type Localized } from "@/lib/i18n";

const LISTOR: Samtalslista[] = ["aterkoppling", "ring"];
const listaUr = (v: string | null | undefined): Samtalslista | null => (LISTOR.includes(v as Samtalslista) ? (v as Samtalslista) : null);

const LISTNAMN: Record<Samtalslista, Localized> = {
  aterkoppling: { sv: "Återkoppling", en: "Follow-up calls" },
  ring: { sv: "Ringlista", en: "Call list" }
};

/** Vad listan är, som i dagens Leads › Samtal (leadsreglerna 15 och 17). */
const INTRO: Record<Samtalslista, Localized> = {
  aterkoppling: {
    sv: "Kontaktade leads med telefonnummer, äldst kontakt först. De som ska ringas i dag står överst.",
    en: "Contacted leads with a phone number, oldest contact first. Today's calls are at the top."
  },
  ring: {
    sv: "Bolag utan mejladress men med telefon och namngiven VD. Numret är bolagets och antas gå till VD.",
    en: "Companies with no email address but a phone number and a named CEO. The number is the company's and is assumed to reach the CEO."
  }
};

/**
 * Vad utfallet leder till, i backendens ordning (app/leads/samtal.py, leadsregel 17).
 * Texten beskriver det backenden gör; gränssnittet gör ingenting av det själv.
 */
const FOLJD: Record<Utfall, Localized> = {
  ej_svar: { sv: "Bolaget kommer tillbaka i listan efter två arbetsdagar.", en: "The company comes back to the list after two working days." },
  aterkom: { sv: "Bolaget kommer tillbaka i listan den dag du väljer.", en: "The company comes back to the list on the day you choose." },
  ej_intresserad: { sv: "Leadet blir förlorat, väntande utskick ställs in och bolaget lämnar listan.", en: "The lead is marked lost, pending emails are cancelled and the company leaves the list." },
  kontakta_inte: { sv: "Leadet spärras och alla utskick stoppas. Bolaget lämnar listan.", en: "The lead is blocked and all emails stop. The company leaves the list." },
  mote: { sv: "Leadet går till Möte, väntande utskick ställs in och bolaget lämnar listan.", en: "The lead moves to Meeting, pending emails are cancelled and the company leaves the list." }
};

/** Kontakta inte med en kontaktmejl: backenden lägger den i spärrlistan (samtal.registrera), annars finns ingen att spärra. */
const KONTAKTA_INTE_MED_MEJL: Localized = {
  sv: "Leadet spärras, kontaktmejlet läggs i spärrlistan och alla utskick stoppas. Bolaget lämnar listan.",
  en: "The lead is blocked, the contact email goes on the block list and all emails stop. The company leaves the list."
};

/** Vad utfallet leder till för just den raden. */
const foljd = (u: Utfall, rad: Samtalsrad | null): Localized => (u === "kontakta_inte" && rad?.contact_email ? KONTAKTA_INTE_MED_MEJL : FOLJD[u]);

/** Källan vyn sänder med när den sparat ett samtal: den har redan läst om. */
const VYNS_KALLA = "crm-samtal";

/** Dagens datum i Stockholm som `ÅÅÅÅ-MM-DD` (tidigaste dag för Återkom). */
const idagISO = () => new Date().toLocaleDateString("sv-SE", { timeZone: "Europe/Stockholm" }) as ISODateString;

/** Ett datum ur listan ("2026-10-08" eller en tidpunkt) som "8 okt." i Stockholm. */
function dag(iso: string | null, locale: "sv" | "en"): string | null {
  if (!iso) return null;
  // Backenden skriver tidpunkter som "2026-10-06 09:00:00.123456+00:00": Safari tolkar bara formen med T.
  const d = new Date(iso.length === 10 ? `${iso}T12:00:00` : iso.replace(" ", "T").replace(/(\.\d{3})\d+/, "$1"));
  if (Number.isNaN(d.getTime())) return null;
  return d.toLocaleDateString(locale === "en" ? "en-GB" : "sv-SE", { day: "numeric", month: "short", timeZone: "Europe/Stockholm" });
}

/**
 * Exempelrader för demon (LU-138): samma form som backendens svar, inga riktiga bolag
 * (domänen .test, numren 070-174 06 xx). Spara ändrar bara här.
 */
function demorader(lista: Samtalslista): Samtalsrad[] {
  const bas = {
    website: null,
    contact_email: null,
    status: "contacted",
    antal_samtal: 0,
    senaste_utfall: null,
    senaste_samtal: null,
    aterkom_datum: null,
    nasta: null,
    ring_idag: true
  } as const;
  return lista === "ring"
    ? [{ ...bas, prospect_id: "demo-r1", company_name: "Exempel Bygg AB", ort: "Kungsbacka", contact_name: "Eva Exempel", contact_role: "VD", contact_phone: "070-174 06 21", anstallda: 4, kontaktad: null, status: "new" }]
    : [
        { ...bas, prospect_id: "demo-a1", company_name: "Exempel Måleri AB", ort: "Kungsbacka", contact_name: "Per Exempel", contact_role: "Ägare", contact_phone: "070-174 06 22", anstallda: 2, kontaktad: "2026-09-28" },
        { ...bas, prospect_id: "demo-a2", company_name: "Exempel Rör AB", ort: "Halmstad", contact_name: null, contact_role: null, contact_phone: "070-174 06 23", anstallda: 12, kontaktad: "2026-10-02", antal_samtal: 1, senaste_utfall: "ej_svar", senaste_samtal: "2026-10-06T09:00:00+00:00", nasta: "2026-10-08" }
      ];
}

/** Sätter eller tar bort parametrar i adressen utan att ladda om. */
function skrivAdress(andra: Record<string, string | null>) {
  const q = new URLSearchParams(window.location.search);
  for (const [k, v] of Object.entries(andra)) {
    if (v) q.set(k, v);
    else q.delete(k);
  }
  const s = q.toString();
  window.history.replaceState(window.history.state, "", `${window.location.pathname}${s ? `?${s}` : ""}`);
}

/**
 * Iris › Samtal (steg 4.8, LU-130 till LU-138): två listor över samma arbete, att ringa
 * (leadsreglerna 15 och 17).
 *
 * - **Återkoppling**: kontaktade leads med telefon, äldst kontakt först.
 * - **Ringlista**: bolag med bara telefon och namngiven VD (registrets nummer).
 *
 * De som ska ringas i dag står först, antal anställda syns alltid, och Ringd öppnar en
 * liten dialog med utfallen (Ej svar, Återkom med datum, Ej intresserad, Kontakta inte,
 * Möte bokat). Backenden verkställer dem: avslutande utfall stoppar alla väntande
 * utskick, Kontakta inte spärrar adressen och Ej svar och Återkom tar fram bolaget igen
 * när det är dags. Ett samtal går inte att ändra eller ta bort i efterhand (dagens har
 * inget Ångra). Spärrade nummer tar backenden bort; vyn filtrerar ingenting själv.
 *
 * Bolaget öppnar leadets panel (`?lead=`), där samtalen står i historiken (LU-171).
 * Beteendet följer dagens `components/leads/Samtalslista.tsx`; formen är verktygslådans.
 */
export function SamtalVy({ bas = "/dashboard" }: Readonly<{ bas?: string }>) {
  const { text, locale } = useLocale();
  const visa = useToast();
  const smal = useSmal();
  const params = useSearchParams();
  const { vy: dashboardvy } = useDashboard();
  // Exempelrader bara i adminens demovy (den publika demon får sina svar av /demo). En testarbetsyta
  // (isDemo) är ett konto med egen ringlista, som dagens <Samtalslista demo={demo} /> i LeadsSida
  // (jfr LeadslistorView.tsx vid hamtaListor).
  const demo = dashboardvy === "demo";
  // Samtalet har inget testläge i backenden (SamtalRequest avvisar okända fält): stängt under kundbesök och i läsrollen.
  const skriv = useSkrivratt();
  const sprak = locale === "sv" ? "sv-SE" : "en-GB";
  const tal = useCallback((n: number) => n.toLocaleString(sprak), [sprak]);

  // ---- Adressen: listan (`?lista=ring`) och det öppna leadet (`?lead=`) ---------------------
  const adressensLista = listaUr(params?.get("lista"));
  const [lista, setListaState] = useState<Samtalslista>(adressensLista ?? "aterkoppling");
  useEffect(() => {
    if (adressensLista) setListaState(adressensLista);
  }, [adressensLista]);
  const setLista = (l: Samtalslista) => {
    setListaState(l);
    skrivAdress({ lista: l === "aterkoppling" ? null : l });
  };
  const adressensLead = params?.get("lead") ?? null;
  const [leadId, setLeadId] = useState<string | null>(adressensLead);
  useEffect(() => setLeadId(adressensLead), [adressensLead]);
  const oppnaLead = useCallback((pid: string | null) => {
    setLeadId(pid);
    skrivAdress({ lead: pid });
  }, []);

  // ---- Hämtning: båda listorna samtidigt, som i dagens -------------------------------------
  const [rader, setRader] = useState<Record<Samtalslista, Samtalsrad[] | null>>({ aterkoppling: null, ring: null });
  // Svarens `ring_idag` per lista: det vyvalet visar (" · N i dag") och sidofältets räknare summerar.
  const [ringIdag, setRingIdag] = useState<RingIdag | null>(null);
  const [fel, setFel] = useState<unknown>(null);
  const nr = useRef(0);
  const hamta = useCallback(async (): Promise<Record<Samtalslista, Samtalsrad[]> | null> => {
    if (demo) {
      const d = { aterkoppling: demorader("aterkoppling"), ring: demorader("ring") };
      setRader((r) => (r.aterkoppling && r.ring ? r : d));
      return null;
    }
    const mitt = ++nr.current;
    try {
      const [a, r] = await Promise.all(LISTOR.map((l) => hamtaSamtalslista(l)));
      const ny = { aterkoppling: a?.rader ?? [], ring: r?.rader ?? [] };
      if (mitt !== nr.current) return ny;
      const antal = { aterkoppling: a?.ring_idag ?? 0, ring: r?.ring_idag ?? 0 };
      setRader(ny);
      setRingIdag(antal);
      setFel(null);
      meddelaRingIdag(antal);
      return ny;
    } catch (e) {
      if (mitt === nr.current) setFel(e);
      return null;
    }
  }, [demo]);
  useEffect(() => {
    void hamta();
  }, [hamta]);
  // Medan vyn är monterad tar sidofältets räknare talen ur vyns svar och hämtar inte själv.
  useEffect(() => anmalSamtalsvy(), []);
  // Ändras leads någon annanstans (leadets panel, en körning, dagens Leads) hämtas listorna om.
  useEffect(() => {
    if (demo) return;
    const om = (e: Event) => {
      if ((e as CustomEvent).detail !== VYNS_KALLA) void hamta();
    };
    window.addEventListener(LEADS_UPPDATERADE, om);
    return () => window.removeEventListener(LEADS_UPPDATERADE, om);
  }, [demo, hamta]);
  // Ett mejlsvar tar bort leadet ur återkopplingen (leadsregel 17). Svaren syns som nya notiser:
  // stiger räknaren läses listorna om, så att den som ringer inte ringer ett bolag som redan svarat.
  const { antal: notiser } = useNotiser();
  const forraNotiser = useRef(notiser);
  useEffect(() => {
    const forr = forraNotiser.current;
    forraNotiser.current = notiser;
    if (!demo && notiser > forr) void hamta();
  }, [notiser, demo, hamta]);

  // ---- Sök och urval -----------------------------------------------------------------------
  const [sok, setSok] = useState("");
  const sokord = useDeferredValue(sok.trim().toLowerCase());
  const visade = rader[lista];
  const urval = useMemo(
    () =>
      (visade ?? []).filter(
        (r) => !sokord || [r.company_name, r.contact_name, r.ort, r.contact_phone].some((f) => f?.toLowerCase().includes(sokord))
      ),
    [visade, sokord]
  );
  const sidor = useSida(urval.length, `${lista}|${sokord}`);
  const sidansRader = useMemo(() => urval.slice(sidor.fran, sidor.till), [urval, sidor.fran, sidor.till]);
  const listref = useRef<HTMLDivElement>(null);
  const bytSida = (n: number) => {
    sidor.setSida(n - 1);
    const el = listref.current;
    if (el && el.getBoundingClientRect().top < 0) el.scrollIntoView({ block: "start" });
  };
  // Svarets tal; demon (och tiden före svaret) räknar raderna.
  const idag = (l: Samtalslista) => ringIdag?.[l] ?? rader[l]?.filter((r) => r.ring_idag).length ?? 0;

  // ---- Ringd: dialogen med utfallet (LU-134) -------------------------------------------------
  const [ringd, setRingd] = useState<Samtalsrad | null>(null);
  const [besked, setBesked] = useState<{ text: string; fel: boolean } | null>(null);
  const [statusbesked, setStatusbesked] = useState("");
  const okant = text({ sv: "Okänt bolag", en: "Unknown company" });

  /** Efter sparat: listorna läses om, och utfallet sägs med var bolaget står nu. */
  async function sparat(rad: Samtalsrad, utfall: Utfall) {
    const bolag = rad.company_name ?? okant;
    const namn = text(SAMTALSUTFALL[utfall]);
    // Grannfokus räknas fram före omläsningen: lämnar raden listan, eller flyttas den (Ej svar och
    // Återkom sorterar ned den), går fokus till raden som tar dess plats i stället för att följa med.
    const fran = document.querySelector(`[data-ringd="${CSS.escape(rad.prospect_id)}"]`);
    const fokus = grannfokus(fran, "[data-ringd] button");
    const plats = (rader[lista] ?? []).findIndex((r) => r.prospect_id === rad.prospect_id);
    setRingd(null);
    // `kvar`: raden står kvar (med nästa dag), `borta`: bolaget lämnade listan, `okant`: omläsningen föll.
    let lage: { slag: "kvar"; nasta: string | null; plats: number } | { slag: "borta" } | { slag: "okant" };
    if (demo) {
      // Demon har ingen backend: avslutande försvinner, resten väntar till nästa gång (samma regel som backenden).
      const borta = AVSLUTANDE.has(utfall);
      setRader((nu) => ({
        ...nu,
        [lista]: (nu[lista] ?? [])
          .filter((r) => r.prospect_id !== rad.prospect_id || !borta)
          .map((r) => (r.prospect_id === rad.prospect_id ? { ...r, senaste_utfall: utfall, senaste_samtal: new Date().toISOString(), antal_samtal: r.antal_samtal + 1, ring_idag: false } : r))
      }));
      lage = borta ? { slag: "borta" } : { slag: "kvar", nasta: null, plats };
    } else {
      const ny = await hamta();
      meddelaLeadsUppdaterade(VYNS_KALLA);
      if (!ny) lage = { slag: "okant" };
      else {
        const i = ny[lista].findIndex((r) => r.prospect_id === rad.prospect_id);
        const kvar = i >= 0 ? ny[lista][i] : [...ny.aterkoppling, ...ny.ring].find((r) => r.prospect_id === rad.prospect_id);
        lage = kvar ? { slag: "kvar", nasta: dag(kvar.nasta, locale), plats: i } : { slag: "borta" };
      }
    }
    const t =
      lage.slag === "borta"
        ? text({ sv: `Samtalet med ${bolag} är sparat: ${namn}. Bolaget har lämnat listan.`, en: `The call with ${bolag} is saved: ${namn}. The company has left the list.` })
        : lage.slag === "kvar" && lage.nasta
          ? text({ sv: `Samtalet med ${bolag} är sparat: ${namn}. Nästa samtal ${lage.nasta}.`, en: `The call with ${bolag} is saved: ${namn}. Next call ${lage.nasta}.` })
          : text({ sv: `Samtalet med ${bolag} är sparat: ${namn}.`, en: `The call with ${bolag} is saved: ${namn}.` });
    setBesked({ text: t, fel: false });
    setStatusbesked(t);
    visa({ body: t, uniqueID: "iris-samtal" });
    if (lage.slag === "borta" || (lage.slag === "kvar" && lage.plats !== plats)) fokus();
  }

  // ---- Kolumnerna ----------------------------------------------------------------------------
  const ringdKnapp = useCallback(
    (r: Samtalsrad, storlek: "sm" | "md" = "sm") => (
      // Ett eget omslag: i telefonens rad öppnar raden leadet, knappen bara dialogen.
      <span data-ringd={r.prospect_id} className="inline-flex" onClick={(e) => e.stopPropagation()}>
        <Button
          label={text({ sv: "Ringd", en: "Called" })}
          aria-label={text({ sv: `Ringd: ${r.company_name ?? okant}`, en: `Called: ${r.company_name ?? okant}` })}
          variant="secondary"
          size={storlek}
          icon={<Icon icon={PhoneCall} size="sm" />}
          isDisabled={!skriv.far}
          tooltip={skriv.skal ?? undefined}
          onClick={() => setRingd(r)}
        />
      </span>
    ),
    [skriv.far, skriv.skal, text, okant]
  );

  const kolumner = useMemo<TableColumn<Samtalsrad>[]>(() => {
    const k: TableColumn<Samtalsrad>[] = [
      {
        key: "bolag",
        header: <Kolumnrubrik ikon={Building2}>{text({ sv: "Bolag", en: "Company" })}</Kolumnrubrik>,
        width: proportional(1.1, { minWidth: 190 }),
        renderCell: (r) => {
          const namn = r.company_name ?? okant;
          return (
            <span className="flex min-w-0 flex-col items-start">
              {/* Demon har ingen leadpanel: bolaget står där, men öppnar ingenting. */}
              {demo ? <Postchip namn={namn} /> : <Postchip namn={namn} onClick={() => oppnaLead(r.prospect_id)} label={text({ sv: `Öppna leadet ${namn}`, en: `Open the lead ${namn}` })} />}
              {r.ort ? <span className="truncate pl-8 text-[0.8125rem] text-ink-muted">{r.ort}</span> : null}
            </span>
          );
        }
      },
      {
        key: "kontakt",
        header: <Kolumnrubrik ikon={UserRound}>{text({ sv: "Kontakt", en: "Contact" })}</Kolumnrubrik>,
        width: proportional(0.75, { minWidth: 140 }),
        renderCell: (r) =>
          r.contact_name ? (
            <span className="flex min-w-0 flex-col">
              <span className="truncate text-[0.875rem] text-ink">{r.contact_name}</span>
              {r.contact_role ? <span className="truncate text-[0.8125rem] text-ink-muted">{r.contact_role}</span> : null}
            </span>
          ) : (
            <span className="text-[0.875rem] text-ink-muted">-</span>
          )
      },
      {
        key: "telefon",
        header: <Kolumnrubrik ikon={Phone}>{text({ sv: "Telefon", en: "Phone" })}</Kolumnrubrik>,
        width: proportional(1.3, { minWidth: 240 }),
        renderCell: (r) => <Telefon rad={r} bolag={r.company_name ?? okant} />
      }
    ];
    if (lista === "aterkoppling") {
      k.push({
        key: "kontaktad",
        header: <Kolumnrubrik ikon={Send}>{text({ sv: "Kontaktad", en: "Contacted" })}</Kolumnrubrik>,
        width: pixel(120),
        renderCell: (r) => <span className="text-[0.875rem] tabular-nums text-ink2">{dag(r.kontaktad, locale) ?? "-"}</span>
      });
    }
    k.push(
      {
        key: "senaste",
        header: <Kolumnrubrik ikon={History}>{text({ sv: "Senaste samtal", en: "Last call" })}</Kolumnrubrik>,
        width: pixel(160),
        renderCell: (r) => <Senaste rad={r} />
      },
      {
        key: "nasta",
        header: <Kolumnrubrik ikon={CalendarClock}>{text({ sv: "Nästa", en: "Next" })}</Kolumnrubrik>,
        width: pixel(112),
        renderCell: (r) =>
          r.ring_idag ? <Badge variant="yellow" label={text({ sv: "I dag", en: "Today" })} /> : <span className="text-[0.875rem] tabular-nums text-ink2">{dag(r.nasta, locale) ?? "-"}</span>
      },
      {
        key: "ringd",
        header: <span className="sr-only">{text({ sv: "Handling", en: "Action" })}</span>,
        width: pixel(124),
        renderCell: (r) => ringdKnapp(r)
      }
    );
    return k;
  }, [text, locale, lista, okant, oppnaLead, ringdKnapp, demo]);

  // ---- Vyerna och foten ------------------------------------------------------------------------
  // Vyvalet bär listans antal och, när något ska ringas, " · N i dag" (LU-130, LU-136). De två
  // talen "i dag" är tillsammans sidofältets räknare på Samtal.
  const vyantal = (l: Samtalslista) => {
    if (!rader[l]) return undefined;
    const n = tal(rader[l]?.length ?? 0);
    const d = idag(l);
    return d > 0 ? text({ sv: `${n} · ${tal(d)} i dag`, en: `${n} · ${tal(d)} today` }) : n;
  };
  const fot = (
    <div className="crm-raknefot">
      <span>
        <span className="crm-raknefot-etikett">{text({ sv: "Visar", en: "Showing" })}</span>{" "}
        <span className="crm-raknefot-tal">{urval.length ? `${tal(sidor.fran + 1)}–${tal(sidor.till)}` : "0"}</span>{" "}
        <span className="crm-raknefot-etikett">{text({ sv: "av", en: "of" })}</span> <span className="crm-raknefot-tal">{tal(urval.length)}</span>
      </span>
      {sidor.antalSidor > 1 ? (
        <span className="ml-auto">
          <Pagination page={sidor.sida + 1} onChange={bytSida} totalItems={urval.length} pageSize={SIDSTORLEK} variant="compact" size="sm" label={text({ sv: "Sidor", en: "Pages" })} />
        </span>
      ) : null}
    </div>
  );

  const tomt = sokord ? (
    <EmptyState
      icon={<Icon icon={SearchX} size="lg" color="secondary" />}
      title={text({ sv: "Inget matchar sökningen", en: "Nothing matches the search" })}
      description={text({ sv: "Sökningen går på bolag, kontakt, ort och nummer.", en: "The search covers company, contact, town and number." })}
      actions={<Button label={text({ sv: "Rensa sökningen", en: "Clear the search" })} variant="secondary" onClick={() => setSok("")} />}
    />
  ) : lista === "aterkoppling" ? (
    <EmptyState
      icon={<Icon icon={PhoneCall} size="lg" color="secondary" />}
      title={text({ sv: "Inga kontaktade leads med telefonnummer just nu", en: "No contacted leads with a phone number right now" })}
      description={text({ sv: "När Iris mejlat ett lead som har telefon står det här, så att du kan ringa och följa upp.", en: "When Iris has emailed a lead with a phone number it stands here, so you can call and follow up." })}
      actions={<Button label={text({ sv: "Visa ringlistan", en: "Show the call list" })} variant="secondary" onClick={() => setLista("ring")} />}
    />
  ) : (
    <EmptyState
      icon={<Icon icon={PhoneOff} size="lg" color="secondary" />}
      title={text({ sv: "Ringlistan är tom", en: "The call list is empty" })}
      description={text({ sv: "Bolag utan mejladress men med telefon och namngiven VD hamnar här efter en körning.", en: "Companies with no email address but a phone number and a named CEO land here after a run." })}
      actions={<Button label={text({ sv: "Till körningarna", en: "To the runs" })} variant="secondary" href={`${bas}/leads/korningar`} />}
    />
  );

  return (
    <Sida
      objekt="samtal"
      rubrik={text({ sv: "Samtal", en: "Calls" })}
      vyrad={
        smal ? (
          <Selector
            label={text({ sv: "Lista", en: "List" })}
            isLabelHidden
            variant="secondary"
            size="md"
            value={lista}
            onChange={(v) => v && setLista(v as Samtalslista)}
            options={LISTOR.map((l) => ({ value: l, label: vyantal(l) ? `${text(LISTNAMN[l])}  ${vyantal(l)}` : text(LISTNAMN[l]) }))}
          />
        ) : (
          <>
            <Vyval value={lista} onChange={setLista} label={text({ sv: "Lista", en: "List" })} val={LISTOR.map((l) => ({ v: l, namn: text(LISTNAMN[l]), antal: vyantal(l) }))} />
          </>
        )
      }
      vyradHoger={
        <div className="w-full min-w-0 sm:w-[220px]">
          <TextInput
            type="search"
            label={text({ sv: "Sök i listan", en: "Search the list" })}
            isLabelHidden
            placeholder={text({ sv: "Bolag, kontakt eller ort", en: "Company, contact or town" })}
            startIcon="search"
            hasClear
            value={sok}
            onChange={setSok}
            width="100%"
            controlClassName="crm-sokfalt"
          />
        </div>
      }
    >
      <div className="crm-bolag" ref={listref}>
        {/* Utfallen sägs upp här, i en region som finns hela tiden. */}
        <div role="status" className="sr-only">
          {statusbesked}
        </div>
        {besked ? (
          <div className="px-4 pt-3 sm:px-6">
            <Banner
              status={besked.fel ? "error" : "success"}
              container="card"
              title={besked.text}
              endContent={<Button size="sm" variant="ghost" label={text({ sv: "Stäng", en: "Close" })} onClick={() => setBesked(null)} />}
            />
          </div>
        ) : null}
        <p className="px-4 pb-1 pt-3 text-[0.875rem] text-ink-muted sm:px-6">{text(INTRO[lista])}</p>

        {fel && !visade ? (
          <div className="p-4 sm:p-6">
            <Felruta fel={fel} igen={<Button size="sm" label={text({ sv: "Försök igen", en: "Try again" })} onClick={() => void hamta()} />} />
          </div>
        ) : !visade ? (
          <Tabellskelett rader={8} kolumner={smal ? 2 : 6} markering={false} label={text({ sv: "Hämtar samtalslistan", en: "Loading the call list" })} />
        ) : (
          <>
            {fel ? (
              <div className="px-4 pt-3 sm:px-6">
                <Felruta fel={fel} igen={<Button size="sm" label={text({ sv: "Försök igen", en: "Try again" })} onClick={() => void hamta()} />} />
              </div>
            ) : null}
            {smal ? (
              urval.length === 0 ? (
                <div className="py-10">{tomt}</div>
              ) : (
                <>
                  {/* Telefon: en rad per bolag med numret att ringa från och Ringd, anställda alltid synliga. */}
                  <div className="px-2">
                    <List hasDividers density="balanced" edge="padded">
                      {sidansRader.map((r) => {
                        const namn = r.company_name ?? okant;
                        return (
                          <ListItem
                            key={r.prospect_id}
                            label={<span className="font-semibold text-ink">{namn}</span>}
                            description={
                              <span className="flex flex-col gap-1.5 pt-0.5">
                                <span className="text-[0.8125rem] text-ink-muted">{[r.contact_name, r.contact_role, r.ort].filter(Boolean).join(" · ") || "-"}</span>
                                <Telefon rad={r} bolag={namn} hel />
                                <span className="text-[0.8125rem] text-ink-muted">
                                  <Senaste rad={r} rad1 />
                                </span>
                              </span>
                            }
                            startContent={
                              <span aria-hidden className="inline-flex">
                                <Avatar name={utanBolagsform(namn)} size={32} shape="rounded" tooltip={false} className={`crm-avatar ${tonklass(tonFor(utanBolagsform(namn)))}`} />
                              </span>
                            }
                            endContent={
                              <span className="flex flex-col items-end gap-2">
                                {r.ring_idag ? <Badge variant="yellow" label={text({ sv: "I dag", en: "Today" })} /> : <span className="text-[0.75rem] tabular-nums text-ink-muted">{dag(r.nasta, locale) ?? "-"}</span>}
                                {ringdKnapp(r)}
                              </span>
                            }
                            onClick={demo ? undefined : () => oppnaLead(r.prospect_id)}
                            isSelected={!demo && leadId === r.prospect_id}
                          />
                        );
                      })}
                    </List>
                  </div>
                  {fot}
                </>
              )
            ) : (
              <div className="crm-tabell crm-tabell-utan-val">
                <Table<Samtalsrad>
                  key={lista}
                  data={sidansRader}
                  columns={kolumner}
                  idKey="prospect_id"
                  density="balanced"
                  dividers="rows"
                  hasHover
                  textOverflow="truncate"
                  emptyState={<div className="py-12">{tomt}</div>}
                />
                {urval.length > 0 ? fot : null}
              </div>
            )}
          </>
        )}
      </div>

      <Utfallsdialog rad={ringd} lista={lista} demo={demo} skriv={skriv} stang={() => setRingd(null)} sparat={(r, u) => void sparat(r, u)} />
      {demo ? null : <LeadPanel id={leadId} listrad={null} bas={bas} stang={() => oppnaLead(null)} andrat={() => meddelaLeadsUppdaterade(PANELENS_KALLA)} />}
    </Sida>
  );
}

/**
 * Numret som piller att ringa från, och antal anställda under (leadsregel 15: numret kan gå till
 * någon annan). Pillret heter "Ring <bolag>" och bär förklaringen i namnet. `hel`: telefonens rad,
 * där förklaringen står utskriven och radbryts i stället för att kapas (LU-133).
 */
function Telefon({ rad, bolag, hel = false }: Readonly<{ rad: Samtalsrad; bolag: string; hel?: boolean }>) {
  const { text } = useLocale();
  const anstallda = anstalldaText(rad.anstallda, text);
  const vem = rad.contact_name ?? text({ sv: "VD", en: "the CEO" });
  const flera = rad.anstallda != null && rad.anstallda > 1;
  const forklaring = flera ? text({ sv: `Numret kan gå till någon annan än ${vem}.`, en: `The number may reach someone other than ${vem}.` }) : undefined;
  const namn = text({ sv: `Ring ${bolag}`, en: `Call ${bolag}` }) + (forklaring ? `, ${anstallda}. ${forklaring}` : "");
  // Numret ringer, det öppnar inte raden (telefonens lista öppnar leadet vid tryck på raden).
  return (
    <span className="flex min-w-0 flex-col items-start gap-0.5" onClick={(e) => e.stopPropagation()}>
      {rad.contact_phone ? <Lankpiller slag="telefon" varde={rad.contact_phone} etikett={namn} /> : <span className="text-[0.875rem] text-ink-muted">-</span>}
      {hel ? (
        <span className="text-[0.8125rem] text-ink-muted">
          {anstallda}
          {forklaring ? text({ sv: `, numret kan gå till någon annan än ${vem}`, en: `, the number may reach someone other than ${vem}` }) : null}
        </span>
      ) : (
        <span className="max-w-full truncate text-[0.8125rem] text-ink-muted" title={forklaring}>
          {anstallda}
          {flera ? text({ sv: ", kan nå någon annan", en: ", may reach someone else" }) : null}
          {forklaring ? <span className="sr-only">{` ${forklaring}`}</span> : null}
        </span>
      )}
    </span>
  );
}

/** Senaste samtalets utfall och dag, eller Inte ringd. `rad1`: på en rad (telefonens lista). */
function Senaste({ rad, rad1 = false }: Readonly<{ rad: Samtalsrad; rad1?: boolean }>) {
  const { text, locale } = useLocale();
  if (!rad.senaste_utfall) return <span className="text-[0.875rem] text-ink-muted">{text({ sv: "Inte ringd", en: "Not called" })}</span>;
  const namn = SAMTALSUTFALL[rad.senaste_utfall] ? text(SAMTALSUTFALL[rad.senaste_utfall]) : rad.senaste_utfall;
  const nar = dag(rad.senaste_samtal, locale);
  if (rad1) return <span>{nar ? `${namn} · ${nar}` : namn}</span>;
  return (
    <span className="flex min-w-0 flex-col">
      <span className="truncate text-[0.875rem] text-ink">{namn}</span>
      {nar ? <span className="text-[0.8125rem] tabular-nums text-ink-muted">{nar}</span> : null}
    </span>
  );
}

/**
 * Ringd (LU-134, LU-170): utfallet i en liten dialog, med vad det leder till, Ring
 * tillbaka för Återkom (tidigast i dag) och en anteckning (högst 4 000 tecken).
 * Felen står vid fältet; dialogen stängs inte medan den sparar.
 */
function Utfallsdialog({
  rad,
  lista,
  demo,
  skriv,
  stang,
  sparat
}: Readonly<{
  rad: Samtalsrad | null;
  /** Återkopplingens leads är kontaktade och har en tråd; ringlistans har ingen. */
  lista: Samtalslista;
  demo: boolean;
  skriv: { far: boolean; skal: string | null };
  stang: () => void;
  sparat: (rad: Samtalsrad, utfall: Utfall) => void;
}>) {
  const { text } = useLocale();
  const [utfall, setUtfall] = useState<Utfall>("ej_svar");
  const [aterkom, setAterkom] = useState("");
  const [anteckning, setAnteckning] = useState("");
  const [sparar, setSparar] = useState(false);
  const [datumfel, setDatumfel] = useState<string | null>(null);
  const [fel, setFel] = useState<string | null>(null);
  const id = rad?.prospect_id ?? null;
  useEffect(() => {
    // En ny rad börjar om med Ej svar, som dagens Ringd.
    setUtfall("ej_svar");
    setAterkom("");
    setAnteckning("");
    setDatumfel(null);
    setFel(null);
  }, [id]);

  const bolag = rad?.company_name ?? text({ sv: "bolaget", en: "the company" });
  const stangOmFri = () => {
    if (!sparar) stang();
  };

  async function spara(e: React.FormEvent) {
    e.preventDefault();
    if (!rad || sparar || !skriv.far) return;
    if (utfall === "aterkom" && !aterkom) {
      setDatumfel(text({ sv: "Välj ett datum för återkom.", en: "Pick a date to call back." }));
      return;
    }
    setSparar(true);
    setFel(null);
    try {
      if (!demo) {
        await registreraSamtal(rad.prospect_id, {
          utfall,
          aterkom_datum: utfall === "aterkom" ? aterkom : null,
          anteckning: anteckning.trim() || null
        });
      }
      sparat(rad, utfall);
    } catch (orsak) {
      const t = orsak instanceof CrmFel ? text(orsak.text) : text({ sv: "Samtalet gick inte att spara. Försök igen.", en: "The call could not be saved. Try again." });
      // Backendens 422 om datumet står vid fältet; allt annat under formuläret.
      if (utfall === "aterkom" && orsak instanceof CrmFel && orsak.status === 422) setDatumfel(t);
      else setFel(t);
    } finally {
      setSparar(false);
    }
  }

  return (
    <Dialog isOpen={rad != null} onOpenChange={(o) => !o && stangOmFri()} purpose="form" width={560}>
      <Layout
        header={<DialogHeader title={text({ sv: `Samtal med ${bolag}`, en: `Call with ${bolag}` })} subtitle={rad?.contact_phone ?? undefined} onOpenChange={(o) => !o && stangOmFri()} />}
        content={
          <LayoutContent>
            <form id="crm-samtal-utfall" noValidate onSubmit={(e) => void spara(e)} className="flex flex-col gap-5">
              <RadioList
                label={text({ sv: "Utfall", en: "Outcome" })}
                value={utfall}
                onChange={(v) => {
                  setUtfall(v as Utfall);
                  setDatumfel(null);
                  setFel(null);
                }}
                isDisabled={!skriv.far || sparar}
                disabledMessage={skriv.skal ?? undefined}
              >
                {UTFALLEN.map((u) => (
                  <RadioListItem key={u} value={u} label={text(SAMTALSUTFALL[u])} description={text(foljd(u, rad))} />
                ))}
              </RadioList>
              {utfall === "aterkom" ? (
                <div className="w-full sm:w-[220px]">
                  <DateInput
                    label={text({ sv: "Ring tillbaka", en: "Call back on" })}
                    value={aterkom ? (aterkom as ISODateString) : undefined}
                    onChange={(x) => {
                      setAterkom(x ?? "");
                      setDatumfel(null);
                    }}
                    min={idagISO()}
                    weekStartsOn="mon"
                    format="date"
                    isDisabled={!skriv.far || sparar}
                    width="100%"
                    status={datumfel ? { type: "error", message: datumfel } : undefined}
                  />
                </div>
              ) : null}
              <TextArea
                label={text({ sv: "Anteckning", en: "Note" })}
                isOptional
                value={anteckning}
                onChange={setAnteckning}
                rows={2}
                maxLength={4000}
                width="100%"
                isDisabled={!skriv.far || sparar}
              />
              <Text type="supporting" color="secondary">
                {lista === "aterkoppling"
                  ? text({ sv: "Ett sparat samtal står i leadets historik och i konversationen. Det går inte att ändra i efterhand.", en: "A saved call shows in the lead's history and in the conversation. It cannot be changed afterwards." })
                  : text({ sv: "Ett sparat samtal står i leadets historik. Det går inte att ändra i efterhand.", en: "A saved call shows in the lead's history. It cannot be changed afterwards." })}
              </Text>
              <div role="status">{fel ? <p className="text-[0.8125rem] text-danger">{fel}</p> : null}</div>
            </form>
          </LayoutContent>
        }
        footer={
          <LayoutFooter>
            <HStack justify="end" gap={2}>
              <Button label={text({ sv: "Avbryt", en: "Cancel" })} variant="ghost" isDisabled={sparar} onClick={stang} />
              <Button
                type="submit"
                form="crm-samtal-utfall"
                variant="primary"
                label={text({ sv: "Spara samtalet", en: "Save the call" })}
                isLoading={sparar}
                isDisabled={!skriv.far}
                tooltip={skriv.skal ?? undefined}
              />
            </HStack>
          </LayoutFooter>
        }
      />
    </Dialog>
  );
}
