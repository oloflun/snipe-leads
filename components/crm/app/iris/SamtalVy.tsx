"use client";

import { useCallback, useDeferredValue, useEffect, useMemo, useRef, useState } from "react";
import { usePathname, useSearchParams } from "next/navigation";
import { Building2, History, Phone, PhoneCall, PhoneOff, Route, SearchX, Send, UserRound, UserRoundPlus } from "lucide-react";
import { Avatar } from "@astryxdesign/core/Avatar";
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
import { Helmejl, Sparrad } from "@/components/crm/app/iris/Kontaktspar";
import { Kolumnrubrik, Lankpiller, MedSkal, Postchip, Tabellskelett, Vyval, grannfokus, tonFor, tonklass, useRollratt, useSkrivratt, useSmal, utanBolagsform } from "@/components/crm/app/kit";
import { Felruta, Sida } from "@/components/crm/app/Sida";
import { Flikrad } from "@/components/crm/app/Flikrad";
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
  gorTillLead,
  hamtaSamtalslista,
  lasLeadjobb,
  meddelaRingIdag,
  registreraSamtal,
  type RingIdag,
  type Samtalslista,
  type Samtalsrad,
  type Utfall
} from "@/lib/crm/iris/samtal";
import { LEADLAGE, REDAN_LEAD, gorFeltext, hinderText, leadlage, leadton } from "@/lib/crm/iris/kontaktspar";
import { foljsFortfarande, lasLeadminnen, leadminnesAgare, skrivLeadminne, startaLeadfoljning, type Leadminne } from "@/lib/crm/iris/leadfoljning";
import { arPahittadYta } from "@/lib/crm/forhandsvisning";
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
    sv: "Bolag med telefon och namngiven VD. Numret är bolagets och antas gå till VD. Hittar kontrollen efter körningen en mejladress står den på raden, och bolaget kan bli lead.",
    en: "Companies with a phone number and a named CEO. The number is the company's and is assumed to reach the CEO. If the check after the run finds an email address it shows on the row, and the company can become a lead."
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
    ? [
        {
          ...bas,
          prospect_id: "demo-r1",
          company_name: "Exempel Bygg AB",
          ort: "Kungsbacka",
          website: "https://exempelbygg.test",
          contact_name: "Eva Exempel",
          contact_role: "VD",
          contact_phone: "070-174 06 21",
          contact_email: "info@exempelbygg.test",
          anstallda: 4,
          kontaktad: null,
          status: "new",
          kontaktspar: { v: 1, nar: "efter_korning", utfall: "mejl", webbplats: "https://exempelbygg.test", kontakt: { contact_email: "info@exempelbygg.test", kalla: "webbplats" }, steg: [{ steg: "sajt", provat: [{ url: "https://exempelbygg.test/kontakt", via: "direkt" }], traff: "info@exempelbygg.test" }], stangt: [], omprova: false },
          kan_bli_lead: true,
          lead_hinder: null
        }
      ]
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
  const { vy: dashboardvy, identitet } = useDashboard();
  const pathname = usePathname();
  // Exempelrader bara i adminens demovy (den publika demon får sina svar av /demo). En testarbetsyta
  // (isDemo) är ett konto med egen ringlista, som dagens <Samtalslista demo={demo} /> i LeadsSida
  // (jfr LeadslistorView.tsx vid hamtaListor).
  const demo = dashboardvy === "demo";
  // Samtalet har inget testläge i backenden (SamtalRequest avvisar okända fält): stängt under kundbesök och i läsrollen.
  const skriv = useSkrivratt();
  // Gör till lead startar utkastkedjan och kräver körrätt, som Kör Iris (backenden prövar
  // kora_iris sedan samlingsgranskningens S2). Skälet står synligt bredvid knappen.
  const korIris = useRollratt("kora_iris");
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

  // ---- Gör till lead (P8, regel 24): bara på kundens klick --------------------------------------
  // Bolaget lämnar ringlistan när det blivit lead, så förloppet står ovanför listan, en rad per
  // bolag, och minns sig i localStorage per kund och användare (granskningen S1): efter en
  // omladdning följs jobbet vidare härifrån. Förhandsvisningen och demon har sin egen nyckel.
  const agare = leadminnesAgare(identitet, arPahittadYta(pathname ?? ""));
  const [leadminnen, setLeadminnen] = useState<Record<string, Leadminne>>({});
  // Följningen läser minnet vid varje varv, inte det som stod när den startade.
  const minnenRef = useRef<Record<string, Leadminne>>({});
  const [gorar, setGorar] = useState<ReadonlySet<string>>(new Set());
  useEffect(() => {
    if (demo) return;
    const m = lasLeadminnen(agare);
    minnenRef.current = m;
    setLeadminnen(m);
  }, [demo, agare]);
  const minns = useCallback(
    (pid: string, m: Leadminne | null) => {
      if (!demo) skrivLeadminne(agare, pid, m);
      const kopia = { ...minnenRef.current };
      if (m) kopia[pid] = m;
      else delete kopia[pid];
      minnenRef.current = kopia;
      setLeadminnen(kopia);
    },
    [demo, agare]
  );
  // Jobben följs med fast intervall tills vart och ett är klart, fallit eller försvunnit, och ett
  // nätfel gör bara att nästa varv väntar längre (granskningen M1, lib/crm/iris/leadfoljning.ts).
  // Effekten startar om bara när mängden följda bolag ändras, aldrig av ett oförändrat läge.
  const foljPids = Object.entries(leadminnen)
    .filter(([, m]) => m.jobb && foljsFortfarande(m.status))
    .map(([pid]) => pid)
    .sort()
    .join(",");
  useEffect(() => {
    if (demo || !foljPids) return;
    return startaLeadfoljning({
      las: lasLeadjobb,
      aktuella: () => Object.entries(minnenRef.current).flatMap(([pid, m]) => (m.jobb ? [{ pid, jobb: m.jobb, status: m.status ?? null }] : [])),
      andrad: (pid, status) => {
        const m = minnenRef.current[pid];
        if (!m) return;
        minns(pid, { ...m, status });
        if (status === "completed" || status === "failed" || status === "borta") meddelaLeadsUppdaterade(VYNS_KALLA);
      }
    });
  }, [demo, foljPids, minns]);

  async function gorLead(rad: Samtalsrad) {
    const pid = rad.prospect_id;
    if (gorar.has(pid) || !korIris.far) return;
    const namn = rad.company_name ?? okant;
    setGorar((nu) => new Set(nu).add(pid));
    try {
      if (demo) {
        minns(pid, { jobb: null, namn, startad: new Date().toISOString(), status: "processing" });
        setRader((nu) => ({ ...nu, ring: (nu.ring ?? []).filter((r) => r.prospect_id !== pid) }));
        window.setTimeout(() => minns(pid, { jobb: null, namn, startad: new Date().toISOString(), status: "completed" }), 6000);
        return;
      }
      const svar = await gorTillLead(pid);
      const jobb = svar?.jobs?.[0]?.job_id ?? null;
      minns(pid, { jobb, namn, startad: new Date().toISOString(), status: svar?.andrad ? (jobb ? "queued" : "completed") : "redan" });
      const t = svar?.andrad
        ? text({ sv: `${namn} blir lead. Iris läser om bolaget och skriver ett utkast som väntar på granskning.`, en: `${namn} is becoming a lead. Iris reads about the company and writes a draft that waits for review.` })
        : text(REDAN_LEAD);
      setStatusbesked(t);
      await hamta();
      meddelaLeadsUppdaterade(VYNS_KALLA);
    } catch (orsak) {
      const fel = orsak instanceof CrmFel ? gorFeltext(orsak.status, orsak.kod, orsak.text) : gorFeltext(null, null, null);
      const t = text({ sv: `${namn} blev inte lead: ${fel.sv}`, en: `${namn} did not become a lead: ${fel.en}` });
      setBesked({ text: t, fel: true });
      setStatusbesked(t);
      // Backenden har bytt tillbaka ursprunget: raden läses om, så att den står som den är.
      await hamta();
    } finally {
      setGorar((nu) => {
        const kopia = new Set(nu);
        kopia.delete(pid);
        return kopia;
      });
    }
  }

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

  const gorKnapp = useCallback(
    (r: Samtalsrad) =>
      r.kan_bli_lead ? (
        <span className="inline-flex" onClick={(e) => e.stopPropagation()}>
          <MedSkal ratt={korIris}>
            <Button
              label={text({ sv: "Gör till lead", en: "Make it a lead" })}
              aria-label={text({ sv: `Gör till lead: ${r.company_name ?? okant}`, en: `Make it a lead: ${r.company_name ?? okant}` })}
              variant="secondary"
              size="sm"
              icon={<Icon icon={UserRoundPlus} size="sm" />}
              isLoading={gorar.has(r.prospect_id)}
              isDisabled={!korIris.far || gorar.has(r.prospect_id)}
              tooltip={korIris.skal ?? text({ sv: "Iris skriver ett utkast till adressen. Utkastet granskas innan något skickas.", en: "Iris writes a draft to the address. The draft is reviewed before anything is sent." })}
              onClick={() => void gorLead(r)}
            />
          </MedSkal>
        </span>
      ) : null,
    // gorLead läser tillståndet vid klicket; gorar och körrätten styr knappen.
    // eslint-disable-next-line react-hooks/exhaustive-deps
    [text, okant, gorar, korIris.far, korIris.skal]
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
        renderCell: (r) => (
          <span className="flex min-w-0 flex-col">
            {r.contact_name ? <span className="truncate text-[0.875rem] text-ink">{r.contact_name}</span> : <span className="text-[0.875rem] text-ink-muted">-</span>}
            {r.contact_role ? <span className="truncate text-[0.8125rem] text-ink-muted">{r.contact_role}</span> : null}
          </span>
        )
      },
      {
        key: "telefon",
        header: <Kolumnrubrik ikon={Phone}>{lista === "ring" ? text({ sv: "Telefon och mejl", en: "Phone and email" }) : text({ sv: "Telefon", en: "Phone" })}</Kolumnrubrik>,
        width: proportional(1.3, { minWidth: 240 }),
        renderCell: (r) => (
          <span className="flex min-w-0 flex-col items-start gap-1">
            <Telefon rad={r} bolag={r.company_name ?? okant} />
            {/* P8: adressen efterkontrollen hittade, hel, här där kontaktvägarna står. */}
            {lista === "ring" && r.contact_email ? <Helmejl adress={r.contact_email} bolag={r.company_name ?? okant} /> : null}
          </span>
        )
      }
    ];
    if (lista === "ring") {
      k.push({
        key: "kontroll",
        header: <Kolumnrubrik ikon={Route}>{text({ sv: "Kontrollen", en: "The check" })}</Kolumnrubrik>,
        width: proportional(1.2, { minWidth: 220 }),
        renderCell: (r) => <Kontrollcell rad={r} bolag={r.company_name ?? okant} gor={gorKnapp(r)} />
      });
    }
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
        key: "ringd",
        header: <span className="sr-only">{text({ sv: "Handling", en: "Action" })}</span>,
        width: pixel(124),
        renderCell: (r) => ringdKnapp(r)
      }
    );
    return k;
  }, [text, locale, lista, okant, oppnaLead, ringdKnapp, gorKnapp, demo]);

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
      objekt="konversationer"
      rubrik={text({ sv: "Konversationer", en: "Conversations" })}
      flikar={<Flikrad nyckel="leads/samtal" bas={bas} />}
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
        {lista === "ring" && Object.keys(leadminnen).length ? (
          <ul className="flex flex-col gap-2 px-4 pt-2 sm:px-6" aria-label={text({ sv: "Bolag som blir lead", en: "Companies becoming leads" })}>
            {Object.entries(leadminnen).map(([pid, m]) => {
              const redan = m.status === "redan";
              const lageNu = leadlage(m.status === "borta" ? null : m.status, m.status !== "borta");
              const klart = redan || lageNu === "klar" || lageNu === "fel" || lageNu === "okant";
              return (
                <li key={pid}>
                  <Banner
                    status={leadton(redan ? "redan" : lageNu)}
                    container="card"
                    title={`${m.namn}: ${text(redan ? REDAN_LEAD : LEADLAGE[lageNu])}`}
                    endContent={
                      <HStack gap={1}>
                        {demo ? null : <Button size="sm" variant="ghost" label={text({ sv: "Öppna leadet", en: "Open the lead" })} onClick={() => oppnaLead(pid)} />}
                        {klart ? <Button size="sm" variant="ghost" label={text({ sv: "Stäng", en: "Close" })} onClick={() => minns(pid, null)} /> : null}
                      </HStack>
                    }
                  />
                </li>
              );
            })}
          </ul>
        ) : null}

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
                  {/* Telefon: en rad per bolag med numret att ringa från och Ringd. */}
                  <div className="px-2">
                    <List hasDividers density="balanced" edge="padded">
                      {sidansRader.map((r) => {
                        const namn = r.company_name ?? okant;
                        return (
                          <ListItem
                            key={r.prospect_id}
                            label={
                              // Ringlistans rad bär egna knappar (spåret, adressen, Gör till lead): raden är då ingen knapp, och namnet öppnar leadet.
                              lista === "ring" && !demo ? (
                                <Postchip namn={namn} onClick={() => oppnaLead(r.prospect_id)} label={text({ sv: `Öppna leadet ${namn}`, en: `Open the lead ${namn}` })} />
                              ) : (
                                <span className="font-semibold text-ink">{namn}</span>
                              )
                            }
                            description={
                              <span className="flex flex-col gap-1.5 pt-0.5">
                                <span className="text-[0.8125rem] text-ink-muted">{[r.contact_name, r.contact_role, r.ort].filter(Boolean).join(" · ") || "-"}</span>
                                <Telefon rad={r} bolag={namn} />
                                {lista === "ring" && r.contact_email ? <Helmejl adress={r.contact_email} bolag={namn} /> : null}
                                <span className="text-[0.8125rem] text-ink-muted">
                                  <Senaste rad={r} rad1 />
                                </span>
                                {lista === "ring" ? <Kontrollcell rad={r} bolag={namn} gor={null} /> : null}
                                {/* Ringlistans rad är hög: knapparna står sist i raden, inte mitt på dess höjd. */}
                                {lista === "ring" ? (
                                  <span className="flex flex-wrap items-center gap-2 pt-1">
                                    {ringdKnapp(r)}
                                    {gorKnapp(r)}
                                  </span>
                                ) : null}
                              </span>
                            }
                            startContent={
                              // Ringlistan: postchippet i namnet bär redan bolagets initialer, och en ruta mitt på den höga raden pekar ingenstans.
                              lista === "ring" ? undefined : (
                                <span aria-hidden className="inline-flex">
                                  <Avatar name={utanBolagsform(namn)} size={32} shape="rounded" tooltip={false} className={`crm-avatar ${tonklass(tonFor(utanBolagsform(namn)))}`} />
                                </span>
                              )
                            }
                            endContent={lista === "ring" ? undefined : ringdKnapp(r)}
                            onClick={demo || lista === "ring" ? undefined : () => oppnaLead(r.prospect_id)}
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
 * Numret som piller att ringa från. Texten under numret (antal anställda, "kan nå någon annan")
 * togs bort 2026-12-04 på Sebbes beställning (docs/BESLUT.md); det är ett avsteg från leadsregel 15
 * i det synliga. Upplysningen står kvar i pillrets namn för skärmläsare ("Ring <bolag>, 4 anställda.
 * Numret kan gå till någon annan än …"), och antalet anställda står i leadets panel.
 */
function Telefon({ rad, bolag }: Readonly<{ rad: Samtalsrad; bolag: string }>) {
  const { text } = useLocale();
  const anstallda = anstalldaText(rad.anstallda, text);
  const vem = rad.contact_name ?? text({ sv: "VD", en: "the CEO" });
  const flera = rad.anstallda != null && rad.anstallda > 1;
  const forklaring = flera ? text({ sv: `Numret kan gå till någon annan än ${vem}.`, en: `The number may reach someone other than ${vem}.` }) : undefined;
  const namn = text({ sv: `Ring ${bolag}`, en: `Call ${bolag}` }) + (forklaring ? `, ${anstallda}. ${forklaring}` : "");
  // Numret ringer, det öppnar inte raden (telefonens lista öppnar leadet vid tryck på raden).
  return (
    <span className="flex min-w-0 items-center" onClick={(e) => e.stopPropagation()}>
      {rad.contact_phone ? <Lankpiller slag="telefon" varde={rad.contact_phone} etikett={namn} /> : <span className="text-[0.875rem] text-ink-muted">-</span>}
    </span>
  );
}

/**
 * Efterkontrollen på ringraden (P8): spåret, knappen Gör till lead när bolaget kan bli
 * lead, och annars varför inte. Ett bolag utan mejladress är ringlistans vanliga fall:
 * då sägs inget hinder.
 */
function Kontrollcell({ rad, bolag, gor }: Readonly<{ rad: Samtalsrad; bolag: string; gor: React.ReactNode }>) {
  const { text } = useLocale();
  const hinder = rad.kan_bli_lead ? null : hinderText(rad.lead_hinder);
  const visaHinder = hinder && (rad.contact_email || rad.lead_hinder !== "saknar_mejl");
  if (!rad.kontaktspar && !gor && !visaHinder) return <span className="text-[0.8125rem] text-ink-muted">{text({ sv: "Inte kontrollerad", en: "Not checked" })}</span>;
  return (
    <span className="flex min-w-0 flex-col items-start gap-1.5 py-2">
      <Sparrad spar={rad.kontaktspar} bolag={bolag} />
      {gor}
      {visaHinder && hinder ? <span className="whitespace-normal text-[0.8125rem] leading-5 text-ink-muted">{text(hinder)}</span> : null}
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
