"use client";

import { useCallback, useDeferredValue, useEffect, useMemo, useRef, useState } from "react";
import { useSearchParams } from "next/navigation";
import { AtSign, Building2, CalendarClock, CalendarCheck, FilePlus2, Hash, Inbox, MessageSquareReply, SearchX, Send, Type } from "lucide-react";
import { Avatar } from "@astryxdesign/core/Avatar";
import { Badge } from "@astryxdesign/core/Badge";
import { Banner } from "@astryxdesign/core/Banner";
import { Button } from "@astryxdesign/core/Button";
import { CheckboxInput } from "@astryxdesign/core/CheckboxInput";
import { EmptyState } from "@astryxdesign/core/EmptyState";
import { Icon } from "@astryxdesign/core/Icon";
import { List, ListItem } from "@astryxdesign/core/List";
import { Pagination } from "@astryxdesign/core/Pagination";
import { Selector } from "@astryxdesign/core/Selector";
import { Table, TableSelectionToolbar, pixel, proportional, useTableSelection, useTableSelectionState, type TableColumn } from "@astryxdesign/core/Table";
import { TextInput } from "@astryxdesign/core/TextInput";
import { Timestamp } from "@astryxdesign/core/Timestamp";
import { useToast } from "@astryxdesign/core/Toast";
import { SIDSTORLEK, useSida, useSidaFor } from "@/components/leads/sidindelning";
import { LeadPanel } from "@/components/crm/app/iris/LeadPanel";
import { UtkastPanel, type Utkastpost } from "@/components/crm/app/iris/UtkastPanel";
import { Kolumnrubrik, Postchip, Prick, Tabellskelett, Vyval, grannfokus, tonFor, tonklass, useSkrivratt, useSmal, utanBolagsform } from "@/components/crm/app/kit";
import { Felruta, Sida } from "@/components/crm/app/Sida";
import { Flikrad } from "@/components/crm/app/Flikrad";
import { TIDSZON } from "@/components/crm/app/Tradvy";
import { CrmFel } from "@/lib/crm/api";
import { LEADS_UPPDATERADE, PANELENS_KALLA, irisAnrop, meddelaLeadsUppdaterade } from "@/lib/crm/iris/anrop";
import { hoppadeText, type Utkastsvar } from "@/lib/crm/iris/lead";
import { forstaMening } from "@/lib/crm/iris/mejl";
import { SKAPA_TAK, hamtaUppfoljningar, nummertext, skapaUppfoljningar, uppfoljningsdag, type Uppfoljningar } from "@/lib/crm/iris/uppfoljning";
import { UTAN_AMNE, skalUr, type Besked, type Kopost, type Kosvar, type Sandutfall, type Signatur } from "@/lib/crm/iris/utkast";
import { offertForUtkast } from "@/lib/leads/offert";
import { useLocale, type Localized } from "@/lib/i18n";

type Vy = "vantar" | "nasta" | "skickade" | "inget_svar";
const VYER: Vy[] = ["vantar", "nasta", "skickade", "inget_svar"];
const vyUr = (v: string | null | undefined): Vy | null => (VYER.includes(v as Vy) ? (v as Vy) : null);

const VYNAMN: Record<Vy, Localized> = {
  vantar: { sv: "Väntar på ditt ja", en: "Waiting for your yes" },
  nasta: { sv: "Nästa uppföljning", en: "Next follow-up" },
  skickade: { sv: "Skickade", en: "Sent" },
  inget_svar: { sv: "Inget svar", en: "No reply" }
};

/**
 * En rad i listan, samma form i alla tre vyerna (facken bär olika fält).
 *
 * Backendens fack `vantar` bär varje lead med en osänd uppföljning, oavsett köpostens läge. Bara
 * `awaiting_review` väntar på ditt ja (`vantar`); en godkänd och köad (`koad`) skickas snart, och
 * en stoppad (`stoppad`) har fastnat i en sändspärr. De två senare står kvar i vyn med sitt läge.
 */
type Rad = {
  /** Väntar, köad och stoppad: köposten. Skrivs och nästa: leadet. Skickade: meddelandet. */
  id: string;
  prospektId: string;
  slag: "vantar" | "koad" | "stoppad" | "skrivs" | "nasta" | "skickad" | "tyst";
  bolag: string;
  mottagare: string | null;
  nummer: { nummer: number; av: number };
  amne: string | null;
  utdrag: string | null;
  /** Senaste mejlet (väntar, skrivs, nästa) eller när uppföljningen gick ut (skickade). */
  tid: string | null;
  nasta?: string;
  dags?: boolean;
  avstangd?: boolean;
  fel?: string;
  svarat?: boolean;
  qid?: string | null;
};

const feltext = (e: unknown): Localized => (e instanceof CrmFel ? e.text : { sv: "Okänt fel.", en: "Unknown error." });

/** Källan vyn sänder med när den ändrat något: den har redan läst om och lyssnar inte på sin egen signal. */
const VYNS_KALLA = "crm-uppfoljningar";
/** Medan Iris skriver hämtas listan om så här ofta (bara när fliken syns), som i dagens Uppföljningar. */
const SKRIVS_MS = 5000;
/** Radens kontroll som fokus går till: bolagets chip i tabellen, radens knapp eller länk på telefon. */
const RADENS_KONTROLL = ".crm-chip, li[data-uppf-rad] > button, li[data-uppf-rad] > a";

/** Sätter eller tar bort parametrar i adressen utan att ladda om (samma sätt som leadets panel). */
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
 * Iris › Uppföljningar (steg 4.7, LU-100 till LU-107): när uppföljningarna skrivs
 * och var de hamnar, per lead och i arbetsordning.
 *
 * - **Väntar på ditt ja** (LU-101): uppföljningar som väntar på granskning, och de
 *   Iris skriver just nu (jobbliggarens `skrivs`, så att förloppet står kvar efter en
 *   omladdning). Uppföljningen öppnas i utkastredigeraren från steg 4.3
 *   (`?utkast=<köpost>`), med Godkänn och skicka och Avvisa i panelens fot.
 * - **Nästa uppföljning** (LU-102, LU-103): dags nu, kommande med dag, avstängda och
 *   de som inte gick att skriva, med Skapa uppföljning för de markerade.
 * - **Skickade** (LU-104): uppföljningar de senaste 30 dagarna, med om bolaget svarat.
 * - **Inget svar** (2026-12-13): alla uppföljningar är skickade utan svar. Iris hör inte av
 *   sig mer; det är din tur, till exempel att ringa.
 *
 * Facken och när nästa är dags avgör backenden (`fordela`, samma policy som svepet).
 * Beteendet följer dagens `components/leads/Uppfoljningar.tsx`; formen är
 * verktygslådans och Twentys, som Utkast.
 */
export function UppfoljningarVy({ bas = "/dashboard" }: Readonly<{ bas?: string }>) {
  const { text, locale } = useLocale();
  const visa = useToast();
  const smal = useSmal();
  const params = useSearchParams();
  // Godkänn, Avvisa, Spara och Skapa uppföljning har inget testläge i backenden (skapa sätter is_test=False):
  // stängda under kundbesök och i läsrollen. Provmejlet i panelen följer redigerarens egen rätt.
  const skriv = useSkrivratt("skicka");
  const sprak = locale === "sv" ? "sv-SE" : "en-GB";
  const tal = useCallback((n: number) => n.toLocaleString(sprak), [sprak]);

  // ---- Adressen: vyn (`?vy=`) och den öppna posten (`?utkast=` eller `?lead=`) -------------
  const adressensVy = vyUr(params?.get("vy"));
  const [vy, setVyState] = useState<Vy>(adressensVy ?? "vantar");
  const valdVy = useRef(adressensVy != null);
  useEffect(() => {
    if (adressensVy) setVyState(adressensVy);
  }, [adressensVy]);
  const setVy = (v: Vy) => {
    valdVy.current = true;
    setVyState(v);
    skrivAdress({ vy: v === "vantar" ? null : v });
  };
  const adressensUtkast = params?.get("utkast") ?? null;
  const adressensLead = params?.get("lead") ?? null;
  const [utkastId, setUtkastId] = useState<string | null>(adressensUtkast);
  const [leadId, setLeadId] = useState<string | null>(adressensLead);
  const utkastIdRef = useRef(utkastId);
  utkastIdRef.current = utkastId;
  useEffect(() => setUtkastId(adressensUtkast), [adressensUtkast]);
  useEffect(() => setLeadId(adressensLead), [adressensLead]);
  const oppnaUtkast = useCallback((qid: string | null) => {
    setLeadId(null);
    setUtkastId(qid);
    skrivAdress({ utkast: qid, lead: null });
  }, []);
  const oppnaLead = useCallback((pid: string | null) => {
    setUtkastId(null);
    setLeadId(pid);
    skrivAdress({ lead: pid, utkast: null });
  }, []);

  // ---- Hämtning --------------------------------------------------------------------------
  const [lista, setLista] = useState<Uppfoljningar | null>(null);
  const [fel, setFel] = useState<unknown>(null);
  const [ko, setKo] = useState<Kopost[] | null>(null);
  const [signatur, setSignatur] = useState<Signatur | null>(null);
  const [offer, setOffer] = useState<string | null>(null);
  const nr = useRef(0);
  const koNr = useRef(0);
  const hamta = useCallback(async () => {
    const mitt = ++nr.current;
    try {
      const l = await hamtaUppfoljningar();
      if (mitt !== nr.current) return;
      setLista(l);
      setFel(null);
    } catch (e) {
      if (mitt === nr.current) setFel(e);
    }
  }, []);
  // Granskningskön: uppföljningen som väntar öppnas i redigeraren med köpostens text, signatur och fot.
  const hamtaKo = useCallback(async () => {
    const mitt = ++koNr.current;
    try {
      const s = await irisAnrop<Kosvar>("/leads/queue");
      if (mitt !== koNr.current) return;
      setKo(s?.items ?? []);
      if (s?.signatur) setSignatur(s.signatur);
    } catch {
      // Utan kön går uppföljningen inte att redigera här; raden öppnar då leadet.
      if (mitt === koNr.current) setKo((k) => k ?? []);
    }
  }, []);
  const hamtaAllt = useCallback(() => Promise.all([hamta(), hamtaKo()]).then(() => undefined), [hamta, hamtaKo]);
  useEffect(() => {
    void hamtaAllt();
    // Kundens erbjudande är bakgrunden AI:n skriver om utifrån. Saknas det körs AI:n utan.
    void offertForUtkast().then(setOffer, () => setOffer(null));
  }, [hamtaAllt]);
  // Ändras leads eller utkast någon annanstans (panelen, Utkast, dagens Leads) hämtas allt om.
  useEffect(() => {
    const om = (e: Event) => {
      if ((e as CustomEvent).detail !== VYNS_KALLA) void hamtaAllt();
    };
    window.addEventListener(LEADS_UPPDATERADE, om);
    return () => window.removeEventListener(LEADS_UPPDATERADE, om);
  }, [hamtaAllt]);

  // ---- Den öppna uppföljningen utanför kön ----------------------------------------------------
  // Granskningskön (GET /leads/queue) är kapad till de 200 nyaste och hämtas för sig. Finns den öppna
  // uppföljningen inte där hämtas just den ur leadets utkast (samma text, delad i brödtext och svans).
  const [enskild, setEnskild] = useState<{ ko: Kopost; signatur: Signatur | null } | null>(null);
  const enskildNr = useRef(0);
  const hamtaEnskild = useCallback(
    async (qid: string, pid: string) => {
      const mitt = ++enskildNr.current;
      try {
        const u = await irisAnrop<Utkastsvar>(`/leads/prospects/${encodeURIComponent(pid)}/utkast`);
        if (mitt !== enskildNr.current) return;
        const rad = lista?.vantar.find((r) => r.queue_item_id === qid);
        if (!u?.utkast || u.queue_item_id !== qid || u.utkast_status !== "vantar") {
          setEnskild(null);
          if (utkastIdRef.current === qid) {
            oppnaUtkast(null);
            visa({ type: "error", body: text({ sv: "Uppföljningen väntar inte längre på granskning.", en: "The follow-up is no longer awaiting review." }), uniqueID: "iris-uppfoljning" });
          }
          return;
        }
        setEnskild({
          ko: {
            id: qid,
            subject: u.utkast.subject,
            body: u.utkast.body,
            brodtext: u.utkast.brodtext,
            svans: u.utkast.svans,
            message_id: u.utkast.id ?? rad?.message_id ?? null,
            thread_id: u.thread_id ?? rad?.thread_id ?? null,
            prospect_id: pid,
            prospect_email: rad?.contact_email ?? null,
            company_name: rad?.company_name ?? null
          },
          signatur: u.signatur ?? null
        });
      } catch (e) {
        if (mitt !== enskildNr.current || utkastIdRef.current !== qid) return;
        oppnaUtkast(null);
        visa({ type: "error", body: text(feltext(e)), uniqueID: "iris-uppfoljning" });
      }
    },
    // eslint-disable-next-line react-hooks/exhaustive-deps -- listan läses vid anropet
    [lista, oppnaUtkast, text, visa]
  );
  const iKon = utkastId != null && ko?.some((k) => k.id === utkastId) === true;
  const valdPid = utkastId ? (lista?.vantar.find((r) => r.queue_item_id === utkastId)?.prospect_id ?? null) : null;
  useEffect(() => {
    if (!utkastId || iKon || !valdPid || enskild?.ko.id === utkastId) return;
    void hamtaEnskild(utkastId, valdPid);
    // eslint-disable-next-line react-hooks/exhaustive-deps -- en gång per vald post
  }, [utkastId, iKon, valdPid]);
  // En vald post som inte finns i uppföljningarna (avvisad i en annan flik, en gammal länk) stängs med ett besked.
  useEffect(() => {
    if (!utkastId || !lista || ko == null || iKon || valdPid) return;
    oppnaUtkast(null);
    visa({ type: "error", body: text({ sv: "Uppföljningen väntar inte längre på granskning.", en: "The follow-up is no longer awaiting review." }), uniqueID: "iris-uppfoljning" });
    // eslint-disable-next-line react-hooks/exhaustive-deps -- när listan eller kön svarat
  }, [utkastId, lista, ko, iKon, valdPid]);

  // Bara en köpost som väntar på granskning väntar på ditt ja.
  const vantarJa = useMemo(() => (lista?.vantar ?? []).filter((r) => r.ko_status === "awaiting_review"), [lista]);

  // Första gången: väntar inget på ditt ja men något är dags, visas Nästa uppföljning i stället för en tom lista.
  useEffect(() => {
    if (!lista || valdVy.current) return;
    valdVy.current = true;
    if (!vantarJa.length && !lista.skrivs.length && (lista.forfallna.length || lista.kommande.length || lista.fel.length)) setVyState("nasta");
  }, [lista, vantarJa]);

  // ---- Förloppet: medan Iris skriver hämtas listan om, tills uppföljningarna väntar på ditt ja ----
  // Kön hämtas bara när de väntande köposterna ändras, inte vid varje varv.
  const skrivs = lista?.skrivs.length ?? 0;
  useEffect(() => {
    if (!skrivs) return;
    const id = window.setInterval(() => {
      if (document.visibilityState === "visible") void hamta();
    }, SKRIVS_MS);
    return () => window.clearInterval(id);
  }, [skrivs, hamta]);
  const vantarNyckel = vantarJa.map((r) => r.queue_item_id ?? "").join(",");
  const forraVantar = useRef<string | null>(null);
  useEffect(() => {
    if (lista == null) return;
    const forr = forraVantar.current;
    forraVantar.current = vantarNyckel;
    if (forr != null && forr !== vantarNyckel) void hamtaKo();
  }, [vantarNyckel, lista, hamtaKo]);

  // ---- Raderna --------------------------------------------------------------------------
  const okant = text({ sv: "Okänt bolag", en: "Unknown company" });
  const vantarRader = useMemo<Rad[]>(() => {
    if (!lista) return [];
    const skrivsRader: Rad[] = lista.skrivs.map((r) => ({
      id: `skrivs-${r.prospect_id}`,
      prospektId: r.prospect_id,
      slag: "skrivs",
      bolag: r.company_name || r.contact_email || okant,
      mottagare: r.contact_email,
      nummer: r,
      amne: null,
      utdrag: null,
      tid: r.senast_skickat
    }));
    const lage = (k: string | null | undefined): Rad["slag"] => (k === "awaiting_review" ? "vantar" : k === "blocked" ? "stoppad" : "koad");
    const vantar: Rad[] = lista.vantar.map((r) => ({
      id: r.queue_item_id ?? `lead-${r.prospect_id}`,
      prospektId: r.prospect_id,
      slag: lage(r.ko_status),
      bolag: r.company_name || r.contact_email || okant,
      mottagare: r.contact_email,
      nummer: r,
      amne: r.subject ?? null,
      utdrag: forstaMening(r.body),
      tid: r.senast_skickat,
      qid: r.queue_item_id ?? null
    }));
    // Det som väntar på ditt ja först, de godkända och stoppade sist.
    return [...skrivsRader, ...vantar.filter((r) => r.slag === "vantar"), ...vantar.filter((r) => r.slag !== "vantar")];
  }, [lista, okant]);
  // Förfallna först, sedan de som inte gick att skriva och de kommande. Ett fel står på leadets rad, inte som en egen rad.
  const nastaRader = useMemo<Rad[]>(() => {
    if (!lista) return [];
    const fel = new Map(lista.fel.map((r) => [r.prospect_id, r.fel]));
    const sedda = new Set<string>();
    const ut: Rad[] = [];
    const lagg = (r: Uppfoljningar["forfallna"][number], dags: boolean) => {
      if (sedda.has(r.prospect_id)) return;
      sedda.add(r.prospect_id);
      ut.push({
        id: r.prospect_id,
        prospektId: r.prospect_id,
        slag: "nasta",
        bolag: r.company_name || r.contact_email || okant,
        mottagare: r.contact_email,
        nummer: r,
        amne: null,
        utdrag: null,
        tid: r.senast_skickat,
        nasta: r.nasta,
        dags,
        avstangd: r.avstangd,
        fel: r.fel ?? fel.get(r.prospect_id)
      });
    };
    for (const r of lista.forfallna) lagg(r, true);
    for (const r of lista.fel) lagg(r, false);
    for (const r of lista.kommande) lagg(r, false);
    return ut;
  }, [lista, okant]);
  const tystaRader = useMemo<Rad[]>(
    () =>
      (lista?.inget_svar ?? []).map((r) => ({
        id: r.prospect_id,
        prospektId: r.prospect_id,
        slag: "tyst",
        bolag: r.company_name || r.contact_email || okant,
        mottagare: r.contact_email,
        nummer: r,
        amne: null,
        utdrag: null,
        tid: r.senast_skickat
      })),
    [lista, okant]
  );
  const skickadeRader = useMemo<Rad[]>(
    () =>
      (lista?.skickade ?? []).map((r) => ({
        id: r.message_id,
        prospektId: r.prospect_id,
        slag: "skickad",
        bolag: r.company_name || r.contact_email || okant,
        mottagare: r.contact_email,
        nummer: r,
        amne: r.subject,
        utdrag: forstaMening(r.body),
        tid: r.skickat_at,
        svarat: r.svarat
      })),
    [lista, okant]
  );

  const [sok, setSok] = useState("");
  const sokord = useDeferredValue(sok.trim().toLowerCase());
  const urval = useMemo(() => {
    const rader = vy === "vantar" ? vantarRader : vy === "nasta" ? nastaRader : vy === "inget_svar" ? tystaRader : skickadeRader;
    if (!sokord) return rader;
    return rader.filter((r) => [r.bolag, r.mottagare, r.amne].some((f) => f?.toLowerCase().includes(sokord)));
  }, [vy, vantarRader, nastaRader, skickadeRader, tystaRader, sokord]);

  // ---- Markering (Nästa uppföljning: Skapa uppföljning, LU-103) -----------------------------
  const [valda, setValda] = useState<Set<string>>(new Set());
  const [valjer, setValjer] = useState(false);
  useEffect(() => {
    setValda(new Set());
    setValjer(false);
  }, [vy, sokord]);
  const markerbara = useMemo(() => (vy === "nasta" ? urval : []), [vy, urval]);
  const { selectionConfig, selectionState } = useTableSelectionState<Rad>({ data: markerbara, idKey: "id", selectedKeys: valda, setSelectedKeys: setValda });
  const markering = useTableSelection<Rad>({ ...selectionConfig, getRowLabel: (r) => r.bolag });

  // ---- Sidindelning --------------------------------------------------------------------------
  const sidor = useSida(urval.length, `${vy}|${sokord}`);
  const sidansRader = useMemo(() => urval.slice(sidor.fran, sidor.till), [urval, sidor.fran, sidor.till]);
  const urvalIds = useMemo(() => urval.map((r) => r.id), [urval]);
  useSidaFor(utkastId, urvalIds, sidor.setSida);
  const listref = useRef<HTMLDivElement>(null);
  const bytSida = (n: number) => {
    sidor.setSida(n - 1);
    const el = listref.current;
    if (el && el.getBoundingClientRect().top < 0) el.scrollIntoView({ block: "start" });
  };

  // ---- Besked och handlingar ---------------------------------------------------------------
  // `info`: ett besked som varken är ett fel eller en framgång (Skapa uppföljning där alla hoppades över).
  const [besked, setBesked] = useState<(Besked & { info?: boolean }) | null>(null);
  const [statusbesked, setStatusbesked] = useState("");
  const [skapar, setSkapar] = useState(false);
  const saga = (b: Besked & { info?: boolean }) => {
    setBesked(b);
    setStatusbesked(b.text);
  };
  const klart = () => {
    void hamtaAllt();
    meddelaLeadsUppdaterade(VYNS_KALLA);
  };

  // När Iris skrivit klart (skrivs gick från några till inga) sägs det där handlingen startades: hur
  // många som väntar på ditt ja, och hur många som inte gick att skriva. Alla som skrivits sedan
  // senaste beskedet räknas, även de som blev klara i ett tidigare varv.
  const skrivna = useRef<Set<string>>(new Set());
  useEffect(() => {
    if (!lista) return;
    for (const r of lista.skrivs) skrivna.current.add(r.prospect_id);
    if (lista.skrivs.length > 0 || skrivna.current.size === 0) return;
    const ids = skrivna.current;
    skrivna.current = new Set();
    const klara = lista.vantar.filter((r) => ids.has(r.prospect_id)).length;
    const foll = lista.fel.filter((r) => ids.has(r.prospect_id)).length;
    const huvud =
      klara === 0
        ? text({ sv: "Iris kunde inte skriva uppföljningarna.", en: "Iris could not write the follow-ups." })
        : klara === 1
          ? text({ sv: "Iris har skrivit klart. 1 uppföljning väntar på ditt ja.", en: "Iris has finished writing. 1 follow-up is waiting for your yes." })
          : text({ sv: `Iris har skrivit klart. ${klara} uppföljningar väntar på ditt ja.`, en: `Iris has finished writing. ${klara} follow-ups are waiting for your yes.` });
    const fallna =
      foll === 1
        ? text({ sv: "1 gick inte att skriva, skälet står under Nästa uppföljning.", en: "1 could not be written, the reason is under Next follow-up." })
        : foll > 1
          ? text({ sv: `${foll} gick inte att skriva, skälen står under Nästa uppföljning.`, en: `${foll} could not be written, the reasons are under Next follow-up.` })
          : "";
    saga({ text: fallna ? `${huvud} ${fallna}` : huvud, fel: klara === 0 && foll > 0 });
    // eslint-disable-next-line react-hooks/exhaustive-deps -- bara när listan byts
  }, [lista]);

  /** Skapa uppföljning för de markerade (LU-103): i omgångar om högst 200, alltid till granskning. */
  async function skapa(ids: string[]) {
    if (!ids.length || skapar) return;
    setSkapar(true);
    setBesked(null);
    try {
      let antal = 0;
      const hoppade: Record<string, number> = {};
      for (let i = 0; i < ids.length; i += SKAPA_TAK) {
        // eslint-disable-next-line no-await-in-loop
        const s = await skapaUppfoljningar(ids.slice(i, i + SKAPA_TAK));
        antal += s?.count ?? 0;
        for (const [skal, lista_] of Object.entries(s?.hoppade ?? {})) hoppade[skal] = (hoppade[skal] ?? 0) + lista_.length;
      }
      const over = hoppadeText(hoppade, text);
      if (antal === 0) {
        // Ingen skrevs: inget grönt besked om att Iris skriver, bara varför.
        saga({
          text: over
            ? `${text({ sv: "Ingen uppföljning skrevs.", en: "No follow-up was written." })} ${over}.`
            : text({ sv: "Ingen uppföljning skrevs.", en: "No follow-up was written." }),
          fel: false,
          info: true
        });
      } else {
        const huvud =
          antal === 1
            ? text({ sv: "Iris skriver 1 uppföljning. Den står under Väntar på ditt ja när den är klar.", en: "Iris is writing 1 follow-up. It shows under Waiting for your yes when done." })
            : text({ sv: `Iris skriver ${antal} uppföljningar. De står under Väntar på ditt ja när de är klara.`, en: `Iris is writing ${antal} follow-ups. They show under Waiting for your yes when done.` });
        saga({ text: over ? `${huvud} ${text({ sv: "Hoppade över:", en: "Skipped:" })} ${over}.` : huvud, fel: false });
      }
      setValda(new Set());
      setValjer(false);
      klart();
    } catch (e) {
      saga({ text: text(feltext(e)), fel: true });
    } finally {
      setSkapar(false);
    }
  }

  /**
   * Ett beslut i panelen: panelen stängs och utfallet sägs. En avvisad uppföljning lämnar listan och
   * fokus går till grannraden; en godkänd står kvar som Godkänd, skickas snart, och fokus går tillbaka
   * till samma rad.
   */
  function lamnaRad(qid: string, b: Besked, kvar = false) {
    const oppenNu = utkastIdRef.current === qid;
    const fran = document.querySelector(`[data-uppf-rad="${CSS.escape(qid)}"]`);
    const fokus = grannfokus(fran, RADENS_KONTROLL);
    if (oppenNu) oppnaUtkast(null);
    visa({ body: b.text, uniqueID: "iris-uppfoljning" });
    setStatusbesked(b.text);
    klart();
    if (!oppenNu) return;
    // Raden ritas om när listan läst om: fokus läggs på dess nya kontroll när listan svarat.
    if (kvar) fokusPa.current = qid;
    else fokus();
  }
  const fokusPa = useRef<string | null>(null);
  useEffect(() => {
    const qid = fokusPa.current;
    if (!qid || !lista) return;
    fokusPa.current = null;
    window.setTimeout(() => document.querySelector(`[data-uppf-rad="${CSS.escape(qid)}"]`)?.closest("tr, li")?.querySelector<HTMLElement>(RADENS_KONTROLL)?.focus(), 0);
  }, [lista]);
  async function godkann(k: Kopost): Promise<Besked | null> {
    const s = await irisAnrop<Sandutfall>(`/leads/queue/${encodeURIComponent(k.id)}/approve`, { method: "POST" });
    const mottagare = k.prospect_email ?? k.company_name ?? "";
    if (s.utfall === "sent") lamnaRad(k.id, { text: text({ sv: `Uppföljningen är skickad till ${mottagare}.`, en: `The follow-up is sent to ${mottagare}.` }), fel: false });
    else if (s.utfall === "requeued")
      lamnaRad(k.id, { text: text({ sv: `Godkänd. Uppföljningen till ${mottagare} skickas i tur och ordning från kön (vardagar från 08:00).`, en: `Approved. The follow-up to ${mottagare} goes out in turn from the queue (weekdays from 08:00).` }), fel: false }, true);
    else {
      // Stoppad av en sändspärr: uppföljningen står kvar, och skälet står i panelen.
      klart();
      const skal = skalUr(s, locale);
      return { text: skal ? text({ sv: `Inte skickad: ${skal}`, en: `Not sent: ${skal}` }) : text({ sv: "Inte skickad.", en: "Not sent." }), fel: true };
    }
    return null;
  }
  async function avvisa(k: Kopost): Promise<Besked | null> {
    await irisAnrop(`/leads/queue/${encodeURIComponent(k.id)}/reject`, { method: "POST" });
    lamnaRad(k.id, { text: text({ sv: "Uppföljningen avvisades.", en: "The follow-up was rejected." }), fel: false });
    return null;
  }
  async function spara(k: Kopost, amne: string, brodtext: string) {
    await irisAnrop(`/leads/queue/${encodeURIComponent(k.id)}`, { method: "PUT", body: JSON.stringify({ subject: amne, brodtext }) });
    // Hela vyn läser om: backenden rättar hälsning och signatur, panelen visar det som sparats och
    // raden får den nya ämnesraden. Hämtades posten för sig hämtas den om också.
    await Promise.all([hamtaAllt(), enskild?.ko.id === k.id ? hamtaEnskild(k.id, k.prospect_id ?? "") : Promise.resolve()]);
    meddelaLeadsUppdaterade(VYNS_KALLA);
  }

  /** Raden öppnar uppföljningen i redigeraren när den väntar på ditt ja, annars leadet. Den godkända är en länk till Utkast. */
  const oppna = useCallback(
    (r: Rad) => {
      if (r.slag === "vantar" && r.qid) oppnaUtkast(r.qid);
      else oppnaLead(r.prospektId);
    },
    [oppnaUtkast, oppnaLead]
  );

  // ---- Kolumnerna --------------------------------------------------------------------------
  const kolumner = useMemo<TableColumn<Rad>[]>(() => {
    const bolag: TableColumn<Rad> = {
      key: "bolag",
      header: <Kolumnrubrik ikon={Building2}>{text({ sv: "Bolag", en: "Company" })}</Kolumnrubrik>,
      width: proportional(1.15, { minWidth: 236 }),
      renderCell: (r) => (
        <span data-uppf-rad={r.id} className="flex min-w-0">
          {r.slag === "koad" ? (
            <Postchip namn={r.bolag} href={`${bas}/leads/utkast?vy=snart`} label={text({ sv: `${r.bolag}: godkänd, skickas snart. Öppna Utkast`, en: `${r.bolag}: approved, sending soon. Open Drafts` })} />
          ) : (
            <Postchip
              namn={r.bolag}
              onClick={() => oppna(r)}
              label={r.slag === "vantar" ? text({ sv: `Öppna uppföljningen till ${r.bolag}`, en: `Open the follow-up to ${r.bolag}` }) : text({ sv: `Öppna leadet ${r.bolag}`, en: `Open the lead ${r.bolag}` })}
            />
          )}
        </span>
      )
    };
    const mottagare: TableColumn<Rad> = {
      key: "mottagare",
      header: <Kolumnrubrik ikon={AtSign}>{text({ sv: "Mottagare", en: "Recipient" })}</Kolumnrubrik>,
      width: proportional(1, { minWidth: 232 }),
      renderCell: (r) => <span className="block truncate text-[0.875rem] text-ink2">{r.mottagare ?? text({ sv: "Okänd mottagare", en: "Unknown recipient" })}</span>
    };
    const nummer: TableColumn<Rad> = {
      key: "nummer",
      header: <Kolumnrubrik ikon={Hash}>{text({ sv: "Uppföljning", en: "Follow-up" })}</Kolumnrubrik>,
      width: pixel(156),
      renderCell: (r) => <span className="whitespace-nowrap text-[0.875rem] text-ink2">{nummertext(r.nummer, text)}</span>
    };
    const amne: TableColumn<Rad> = {
      key: "amne",
      header: <Kolumnrubrik ikon={Type}>{text({ sv: "Ämne", en: "Subject" })}</Kolumnrubrik>,
      width: proportional(1.4, { minWidth: 220 }),
      renderCell: (r) =>
        r.slag === "skrivs" ? (
          <span className="inline-flex items-center gap-2 text-[0.875rem] text-ink2">
            <Prick ton="ockra" pulserar />
            {text({ sv: "Iris skriver uppföljningen", en: "Iris is writing the follow-up" })}
          </span>
        ) : r.slag === "koad" || r.slag === "stoppad" ? (
          <span className="flex min-w-0 flex-col">
            <span className="truncate text-[0.875rem] text-ink" title={r.amne ?? undefined}>
              {r.amne || text(UTAN_AMNE)}
            </span>
            <Kolage rad={r} />
          </span>
        ) : (
          <span className="flex min-w-0 flex-col">
            <span className="truncate text-[0.875rem] text-ink" title={r.amne ?? undefined}>
              {r.amne || text(UTAN_AMNE)}
            </span>
            {r.utdrag ? (
              <span className="truncate text-[0.8125rem] text-ink-muted" title={r.utdrag}>
                {r.utdrag}
              </span>
            ) : null}
          </span>
        )
    };
    const tid = (rubrik: Localized, ikon = Send): TableColumn<Rad> => ({
      key: "tid",
      header: <Kolumnrubrik ikon={ikon}>{text(rubrik)}</Kolumnrubrik>,
      width: pixel(156),
      renderCell: (r) => (r.tid ? <Timestamp value={r.tid} format="relative" color="secondary" timezoneID={TIDSZON} /> : <span className="text-[0.875rem] text-ink-muted">-</span>)
    });
    if (vy === "vantar") return [bolag, nummer, amne, mottagare, tid({ sv: "Senaste mejlet", en: "Last email" })];
    if (vy === "nasta") {
      return [
        bolag,
        mottagare,
        nummer,
        tid({ sv: "Senaste mejlet", en: "Last email" }),
        {
          key: "nasta",
          header: <Kolumnrubrik ikon={CalendarClock}>{text({ sv: "Nästa", en: "Next" })}</Kolumnrubrik>,
          width: proportional(1.2, { minWidth: 240 }),
          renderCell: (r) => <Nastalage rad={r} />
        }
      ];
    }
    if (vy === "inget_svar") return [bolag, mottagare, nummer, tid({ sv: "Senaste mejlet", en: "Last email" })];
    return [
      bolag,
      nummer,
      amne,
      {
        key: "svar",
        header: <Kolumnrubrik ikon={MessageSquareReply}>{text({ sv: "Svar", en: "Reply" })}</Kolumnrubrik>,
        width: pixel(132),
        renderCell: (r) =>
          r.svarat ? <Badge variant="green" label={text({ sv: "Svarat", en: "Replied" })} /> : <span className="text-[0.875rem] text-ink-muted">{text({ sv: "Inget svar", en: "No reply" })}</span>
      },
      tid({ sv: "Skickad", en: "Sent" })
    ];
  }, [text, vy, oppna, bas]);

  // ---- Vyerna, nyckeltalen och foten -----------------------------------------------------------
  const vyantal = (v: Vy) => {
    if (!lista) return undefined;
    // Fliken räknar det som väntar på ditt ja: inte de Iris skriver, inte de godkända eller stoppade.
    return tal(v === "vantar" ? vantarJa.length : v === "nasta" ? nastaRader.length : v === "inget_svar" ? tystaRader.length : lista.skickade.length);
  };
  const dagsNu = lista?.forfallna.length ?? 0;
  const nyckeltal = (klass: string) =>
    lista ? (
      <span className={klass}>
        <span>
          <span className="crm-raknefot-etikett">{text({ sv: "Dags nu", en: "Due now" })}</span> <span className="crm-raknefot-tal">{tal(dagsNu)}</span>
        </span>
        {skrivs ? (
          <span className="inline-flex items-center gap-1.5">
            <Prick ton="ockra" pulserar />
            <span className="crm-raknefot-etikett">{text({ sv: "Skrivs nu", en: "Writing now" })}</span> <span className="crm-raknefot-tal">{tal(skrivs)}</span>
          </span>
        ) : null}
      </span>
    ) : null;

  const fot = (
    <div className="crm-raknefot">
      <span>
        <span className="crm-raknefot-etikett">{text({ sv: "Visar", en: "Showing" })}</span>{" "}
        <span className="crm-raknefot-tal">{urval.length ? `${tal(sidor.fran + 1)}–${tal(sidor.till)}` : "0"}</span>{" "}
        <span className="crm-raknefot-etikett">{text({ sv: "av", en: "of" })}</span> <span className="crm-raknefot-tal">{tal(urval.length)}</span>
      </span>
      {nyckeltal("inline-flex items-center gap-x-5 lg:hidden")}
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
      description={text({ sv: "Sökningen går på bolag, mottagare och ämne.", en: "The search covers company, recipient and subject." })}
      actions={<Button label={text({ sv: "Rensa sökningen", en: "Clear the search" })} variant="secondary" onClick={() => setSok("")} />}
    />
  ) : vy === "vantar" ? (
    <EmptyState
      icon={<Icon icon={Inbox} size="lg" color="secondary" />}
      title={text({ sv: "Ingen uppföljning väntar på granskning", en: "No follow-up is waiting for review" })}
      description={text({ sv: "När Iris skrivit en uppföljning står den här tills du godkänt eller avvisat den.", en: "When Iris has written a follow-up it stands here until you approve or reject it." })}
      actions={nastaRader.length ? <Button label={text({ sv: "Visa nästa uppföljning", en: "Show next follow-up" })} variant="secondary" onClick={() => setVy("nasta")} /> : undefined}
    />
  ) : vy === "nasta" ? (
    <EmptyState
      icon={<Icon icon={CalendarClock} size="lg" color="secondary" />}
      title={text({ sv: "Inga leads väntar på en uppföljning", en: "No leads are waiting for a follow-up" })}
      description={text({ sv: "När Iris mejl gått ut utan svar står bolagen här, med datumet för nästa.", en: "When Iris emails go unanswered, the companies show here with the date of the next one." })}
      actions={<Button label={text({ sv: "Till utkasten", en: "To the drafts" })} variant="secondary" href={`${bas}/leads/utkast`} />}
    />
  ) : vy === "inget_svar" ? (
    <EmptyState
      icon={<Icon icon={MessageSquareReply} size="lg" color="secondary" />}
      title={text({ sv: "Ingen har fått alla uppföljningar utan att svara", en: "Nobody has had every follow-up without replying" })}
      description={text({ sv: "När den sista uppföljningen gått ut utan svar står bolaget här. Iris hör inte av sig mer, så det är din tur att ringa eller släppa det.", en: "When the last follow-up goes unanswered, the company shows here. Iris does not get in touch again, so it is your turn to call or let it go." })}
    />
  ) : (
    <EmptyState
      icon={<Icon icon={CalendarCheck} size="lg" color="secondary" />}
      title={text({ sv: "Inga skickade uppföljningar", en: "No sent follow-ups" })}
      description={text({ sv: "Inga de senaste 30 dagarna. Uppföljningar som gått ut står här, med om bolaget svarat.", en: "None in the last 30 days. Follow-ups that went out stand here, with whether the company replied." })}
    />
  );

  // ---- Åtgärdsraden (Nästa uppföljning) --------------------------------------------------------
  const valdaRader = useMemo(() => markerbara.filter((r) => valda.has(r.id)), [markerbara, valda]);
  const atgardsrad =
    vy === "nasta" && (!smal || valjer) && (selectionState.hasSelection || skapar) ? (
      <div className="crm-atgardsrad-plats">
        <div className="crm-atgardsrad">
          <TableSelectionToolbar
            selection={selectionState}
            size="md"
            variant="transparent"
            label={text({ sv: "Åtgärder för markerade leads", en: "Actions for selected leads" })}
            renderSelectionLabel={(n) => <span className="tabular-nums">{n === 1 ? text({ sv: "1 markerat", en: "1 selected" }) : text({ sv: `${n} markerade`, en: `${n} selected` })}</span>}
            clearLabel={text({ sv: "Avmarkera", en: "Unselect" })}
            startContent={
              <Button
                label={valdaRader.length === 1 ? text({ sv: "Skapa uppföljning (1)", en: "Create follow-up (1)" }) : text({ sv: `Skapa uppföljning (${valdaRader.length})`, en: `Create follow-ups (${valdaRader.length})` })}
                variant="primary"
                size="md"
                icon={<Icon icon={FilePlus2} size="sm" />}
                isLoading={skapar}
                isDisabled={!skriv.far || skapar}
                tooltip={skriv.skal ?? undefined}
                onClick={() => void skapa(valdaRader.map((r) => r.prospektId))}
              />
            }
          />
        </div>
      </div>
    ) : null;

  // ---- Den öppna posten ------------------------------------------------------------------------
  const kopost = utkastId ? (ko?.find((k) => k.id === utkastId) ?? (enskild?.ko.id === utkastId ? enskild.ko : null)) : null;
  const utkastpost: Utkastpost | null = kopost ? { slag: "granska", ko: kopost } : null;
  // Vald men inte hämtad än: panelen visar en laddning med bolagets namn.
  const laddarPost = utkastId && !kopost ? (vantarJa.find((r) => r.queue_item_id === utkastId)?.company_name ?? "") : null;
  const laddar = lista === null && !fel;
  const ingen = () => undefined;

  return (
    <Sida
      objekt="konversationer"
      rubrik={text({ sv: "Konversationer", en: "Conversations" })}
      flikar={<Flikrad nyckel="leads/uppfoljningar" bas={bas} />}
      vyrad={
        smal ? (
          <Selector
            label={text({ sv: "Vy", en: "View" })}
            isLabelHidden
            variant="secondary"
            size="md"
            value={vy}
            onChange={(v) => v && setVy(v as Vy)}
            options={VYER.map((v) => ({ value: v, label: vyantal(v) ? `${text(VYNAMN[v])}  ${vyantal(v)}` : text(VYNAMN[v]) }))}
          />
        ) : (
          <>
            <Vyval value={vy} onChange={setVy} label={text({ sv: "Vy", en: "View" })} val={VYER.map((v) => ({ v, namn: text(VYNAMN[v]), antal: vyantal(v) }))} />
            {nyckeltal("ml-3 hidden items-center gap-x-5 text-[0.8125rem] lg:inline-flex")}
          </>
        )
      }
      vyradHoger={
        <div className="flex w-full flex-wrap items-center gap-2 sm:w-auto sm:flex-nowrap">
          <div className="min-w-0 flex-1 sm:w-[240px] sm:flex-none">
            <TextInput
              type="search"
              label={text({ sv: "Sök uppföljningar", en: "Search follow-ups" })}
              isLabelHidden
              placeholder={text({ sv: "Bolag, mottagare, ämne", en: "Company, recipient, subject" })}
              startIcon="search"
              hasClear
              value={sok}
              onChange={setSok}
              width="100%"
              controlClassName="crm-sokfalt"
            />
          </div>
          {smal && vy === "nasta" && markerbara.length > 0 ? (
            <Button
              variant={valjer ? "secondary" : "ghost"}
              size="md"
              label={valjer ? text({ sv: "Klar", en: "Done" }) : text({ sv: "Välj", en: "Select" })}
              onClick={() => {
                if (valjer) setValda(new Set());
                setValjer(!valjer);
              }}
            />
          ) : null}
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
              status={besked.fel ? "error" : besked.info ? "warning" : "success"}
              container="card"
              title={besked.text}
              endContent={<Button size="sm" variant="ghost" label={text({ sv: "Stäng", en: "Close" })} onClick={() => setBesked(null)} />}
            />
          </div>
        ) : null}
        {lista ? (
          <p className="px-4 pb-1 pt-3 text-[0.875rem] text-ink-muted sm:px-6">
            {lista.automatiskt
              ? text({
                  sv: "Iris skriver förfallna uppföljningar en gång i timmen. Varje uppföljning väntar på ditt ja innan den skickas, och ett svar stoppar resten.",
                  en: "Iris writes due follow-ups once an hour. Every follow-up waits for your yes before it is sent, and a reply stops the rest."
                })
              : text({
                  sv: "Uppföljningar skrivs när du väljer Skapa uppföljning. Varje uppföljning väntar på ditt ja innan den skickas, och ett svar stoppar resten.",
                  en: "Follow-ups are written when you choose Create follow-up. Every follow-up waits for your yes before it is sent, and a reply stops the rest."
                })}
          </p>
        ) : null}

        {fel && !lista ? (
          <div className="p-4 sm:p-6">
            <Felruta fel={fel} igen={<Button size="sm" label={text({ sv: "Försök igen", en: "Try again" })} onClick={() => void hamta()} />} />
          </div>
        ) : laddar ? (
          <Tabellskelett rader={8} kolumner={smal ? 2 : 5} markering={!smal && vy === "nasta"} label={text({ sv: "Hämtar uppföljningarna", en: "Loading the follow-ups" })} />
        ) : (
          <>
            {/* Ett fel när listan redan finns: listan står kvar, felet står över den. */}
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
                  <div className="px-2">
                    <List hasDividers density="balanced" edge="padded">
                      {sidansRader.map((r) => {
                        const markerbar = vy === "nasta";
                        const vald = valda.has(r.id);
                        const vaxla = (pa: boolean) =>
                          setValda((forr) => {
                            const ny = new Set(forr);
                            if (pa) ny.add(r.id);
                            else ny.delete(r.id);
                            return ny;
                          });
                        const beskrivning =
                          r.slag === "skrivs" ? (
                            text({ sv: "Iris skriver uppföljningen", en: "Iris is writing the follow-up" })
                          ) : r.slag === "nasta" || r.slag === "tyst" ? (
                            nummertext(r.nummer, text)
                          ) : r.slag === "koad" || r.slag === "stoppad" ? (
                            <span className="flex min-w-0 flex-col gap-0.5">
                              <span className="truncate">{[nummertext(r.nummer, text), r.amne || text(UTAN_AMNE)].join(" · ")}</span>
                              <Kolage rad={r} />
                            </span>
                          ) : (
                            [nummertext(r.nummer, text), r.amne || text(UTAN_AMNE)].join(" · ")
                          );
                        return (
                          <ListItem
                            key={r.id}
                            data-uppf-rad={r.id}
                            label={<span className="font-semibold text-ink">{r.bolag}</span>}
                            description={beskrivning}
                            startContent={
                              valjer && markerbar ? (
                                <span className="-my-1 inline-flex size-11 items-center justify-center" onClick={(e) => e.stopPropagation()}>
                                  <CheckboxInput label={text({ sv: `Markera ${r.bolag}`, en: `Select ${r.bolag}` })} isLabelHidden value={vald} onChange={vaxla} />
                                </span>
                              ) : (
                                <span aria-hidden className="inline-flex">
                                  <Avatar name={utanBolagsform(r.bolag)} size={32} shape="rounded" tooltip={false} className={`crm-avatar ${tonklass(tonFor(utanBolagsform(r.bolag)))}`} />
                                </span>
                              )
                            }
                            endContent={
                              r.slag === "nasta" ? (
                                <span className="max-w-[9rem] text-right text-[0.75rem]">
                                  <Nastalage rad={r} kort />
                                </span>
                              ) : r.slag === "skickad" && r.svarat ? (
                                <Badge variant="green" label={text({ sv: "Svarat", en: "Replied" })} />
                              ) : r.slag === "skrivs" ? (
                                <Prick ton="ockra" pulserar />
                              ) : r.tid ? (
                                <Timestamp value={r.tid} format="relative" color="secondary" timezoneID={TIDSZON} />
                              ) : undefined
                            }
                            href={r.slag === "koad" && !(valjer && markerbar) ? `${bas}/leads/utkast?vy=snart` : undefined}
                            onClick={r.slag === "koad" && !(valjer && markerbar) ? undefined : () => (valjer && markerbar ? vaxla(!vald) : oppna(r))}
                            isSelected={valjer ? false : (r.qid != null && utkastId === r.qid) || leadId === r.prospektId}
                          />
                        );
                      })}
                    </List>
                  </div>
                  {fot}
                </>
              )
            ) : (
              <div className={vy === "nasta" ? "crm-tabell" : "crm-tabell crm-tabell-utan-val"}>
                <Table<Rad>
                  key={vy}
                  data={sidansRader}
                  columns={kolumner}
                  idKey="id"
                  density="balanced"
                  dividers="rows"
                  hasHover
                  textOverflow="truncate"
                  plugins={vy === "nasta" ? { selection: markering } : undefined}
                  emptyState={<div className="py-12">{tomt}</div>}
                />
                {urval.length > 0 ? fot : null}
              </div>
            )}
          </>
        )}

        {atgardsrad}
      </div>

      <UtkastPanel
        post={utkastpost}
        signatur={signatur ?? enskild?.signatur ?? null}
        offer={offer}
        bas={bas}
        skriv={skriv}
        laddar={laddarPost}
        stang={() => oppnaUtkast(null)}
        spara={spara}
        godkann={godkann}
        avvisa={avvisa}
        skickaNu={ingen}
        andraTid={ingen}
        tillbaka={ingen}
        uppfoljning={ingen}
      />
      <LeadPanel id={leadId} listrad={null} bas={bas} stang={() => oppnaLead(null)} andrat={() => meddelaLeadsUppdaterade(PANELENS_KALLA)} />
    </Sida>
  );
}

/**
 * En uppföljning som inte väntar på ditt ja men ännu inte gått ut: godkänd och köad (skickas i
 * sändfönstret, syns under Utkast › Skickas snart) eller stoppad av en sändspärr (skälet står i
 * leadets utkast; uppföljningssvaret bär det inte).
 */
function Kolage({ rad }: Readonly<{ rad: Rad }>) {
  const { text } = useLocale();
  return rad.slag === "koad" ? (
    <span className="inline-flex items-center gap-1.5 text-[0.8125rem] text-ink2">
      <Prick ton="mossa" />
      {text({ sv: "Godkänd, skickas snart", en: "Approved, sending soon" })}
    </span>
  ) : (
    <span className="inline-flex items-center gap-1.5 text-[0.8125rem] text-danger">
      <Prick ton="fara" />
      {text({ sv: "Stoppad av en sändspärr, skälet står i leadets utkast", en: "Stopped by a send guard, the reason is in the lead's draft" })}
    </span>
  );
}

/**
 * När nästa uppföljning är dags (LU-102): "Dags nu" i varningsfärg, "Dags tors 27 nov.",
 * eller att kunden stängt av automatiska uppföljningar för leadets typ. Ett jobb som
 * föll står under, i fara, med backendens skäl.
 */
function Nastalage({ rad, kort = false }: Readonly<{ rad: Rad; kort?: boolean }>) {
  const { text, locale } = useLocale();
  const lage = rad.avstangd ? (
    <span className="inline-flex items-center gap-1.5 text-ink-muted">
      <Prick ton="mineral" />
      {text({ sv: "Automatiska uppföljningar av", en: "Automatic follow-ups off" })}
    </span>
  ) : rad.dags ? (
    <span className="inline-flex items-center gap-1.5 font-semibold text-warning">
      <Prick ton="ockra" />
      {text({ sv: "Dags nu", en: "Due now" })}
    </span>
  ) : rad.nasta ? (
    <span className="inline-flex items-center gap-1.5 text-ink2">
      <Prick ton="bla" />
      {text({ sv: `Dags ${uppfoljningsdag(rad.nasta, locale)}`, en: `Due ${uppfoljningsdag(rad.nasta, locale)}` })}
    </span>
  ) : null;
  return (
    <span className={`flex min-w-0 flex-col ${kort ? "items-end" : ""}`}>
      <span className={kort ? "text-[0.75rem]" : "text-[0.875rem]"}>{lage}</span>
      {rad.fel ? (
        <span className={`text-[0.8125rem] text-danger ${kort ? "truncate" : "line-clamp-2 whitespace-normal"}`} title={rad.fel}>
          {kort ? text({ sv: "Gick inte att skriva", en: "Could not be written" }) : text({ sv: `Gick inte att skriva: ${rad.fel}`, en: `Could not be written: ${rad.fel}` })}
        </span>
      ) : null}
    </span>
  );
}
