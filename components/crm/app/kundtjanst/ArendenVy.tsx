"use client";

import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import { useSearchParams } from "next/navigation";
import { EyeOff, Image as Bildikon, Inbox, Link2, ListFilter, Mail, RefreshCw, SearchX, Settings2, Sparkles } from "lucide-react";
import { Badge } from "@astryxdesign/core/Badge";
import { Banner } from "@astryxdesign/core/Banner";
import { Button } from "@astryxdesign/core/Button";
import { EmptyState } from "@astryxdesign/core/EmptyState";
import { Icon } from "@astryxdesign/core/Icon";
import { Selector } from "@astryxdesign/core/Selector";
import { TextInput } from "@astryxdesign/core/TextInput";
import { Prick, Vyval, useMedel, useSkrivratt, useSmal, type Skrivratt } from "@/components/crm/app/kit";
import { ArbetsytanAktiveras, Felruta, Sida, arEjAktiverad } from "@/components/crm/app/Sida";
import { useSparatBesked } from "@/components/crm/app/arbetsytenyckel";
import { Tradlista, Tradrad, Tradskelett, Tradtom, Tradvy, useEnspalt } from "@/components/crm/app/Tradvy";
import { Arende } from "@/components/crm/app/kundtjanst/Arende";
import { Statusetikett, arendeAnrop } from "@/components/crm/app/kundtjanst/delar";
import { useDashboard } from "@/components/dashboard/DashboardContext";
import { CrmFel } from "@/lib/crm/api";
import { testlagetext } from "@/lib/crm/felkoder";
import { useTestlage } from "@/components/crm/app/testlage/kalla";
import { useArendegrans, useArendeText, useArendetakText } from "@/components/crm/app/testlage/TestlageKalla";
import {
  PROVSORTERA_TAK,
  SOK_MS,
  STATUSAR,
  byterKlass,
  fackNamn,
  fackval,
  forslagAttTillampa,
  inkorgsfraga,
  klassrad,
  lasesNu,
  pollschema,
  summering,
  synkutfall,
  synligaRader,
  testmailutfall,
  verktyg,
  vyer as vyerFor,
  KLASSER,
  KLASSKALLOR,
  beskedAttSpara,
  urvalUrAdress,
  SORTERA_BORT_TAK,
  grupperaLarm,
  larmgrupp,
  sorteraBortKropp,
  sorteraBortSyns,
  sorteraBortUtfall,
  type Arende as Arenderad,
  type Arendevy,
  type Forslag,
  type Inkorgssvar,
  type Listbesked
} from "@/lib/crm/arenden";
import { sektionsvag } from "@/lib/crm/installningar";
import { useLocale, type Localized } from "@/lib/i18n";

const VYNAMN: Record<Arendevy, Localized> = {
  arenden: { sv: "Ärenden", en: "Cases" },
  testmail: { sv: "Testmail", en: "Test email" },
  dolda: { sv: "Dolda", en: "Hidden" }
};

/** Sätter eller tar bort en parameter i adressen utan att ladda om (samma sätt som konversationerna). */
function sattParam(nyckel: string, varde: string | null) {
  const q = new URLSearchParams(window.location.search);
  if (varde) q.set(nyckel, varde);
  else q.delete(nyckel);
  const s = q.toString();
  window.history.replaceState(window.history.state, "", `${window.location.pathname}${s ? `?${s}` : ""}`);
}

type Besked = Listbesked;

/**
 * Det senaste UTFALLET av testmail, synk och sortering står kvar efter en
 * omladdning (SU-036), i den här fliken och en kvart, per arbetsyta och rot
 * (`useSparatBesked`). Ett besked om något som pågår sparas aldrig
 * (`beskedAttSpara`): listan bär själva läget.
 */
const BESKED_NYCKEL = "snajp.crm.arenden.besked";

/**
 * Kundtjänstens ärenden (steg 5.7, `/dashboard/support/arenden`, SU-003 till SU-041):
 * inkorgen för supportmejlen i tråd- och inkorgsvyn (Tradvy.tsx). Listan till
 * vänster, det öppna ärendet till höger och i adressen (`?arende=<id>`), så att
 * översikten kan länka hit och en omladdning landar rätt.
 *
 * - **Ärenden**, **Testmail** (bara när backenden svarar `visar_test_i_arenden=false`,
 *   en riktig kund) och **Dolda** (det klassningen sorterade bort) i vyraden.
 * - Sök på servern, status (inte i Dolda), fack med antal och Bara ohanterade.
 * - Verktygen i sidhuvudet: Hämta testmail och Uppdatera i sandlådan, Synka inkorg
 *   eller Koppla inkorg, Provsortera och Regler. Förloppet efter testmail och synk
 *   står i listan ("Agenten läser") och i räknefoten medan listan läses om, som
 *   dagens `bearbetas`; utfallet står i listan (status, utkast) efter en omladdning.
 * - Adressen bär det öppna ärendet, vyn, statusen och facket. Ett vybyte stänger ärendet.
 * - Kölägena ur dagens Att göra, under statusfiltret (SU-032, SU-042): med Eskalerat
 *   finns Sortera bort utskick, som flyttar nyhetsbrev, notiser och maskinadresser
 *   bland de eskalerade till Dolda; med Att hantera blir larm med samma ämne en rad
 *   med räknaren ×n, som öppnar det senaste.
 *
 * Beteendet följer dagens `components/snajp/Dashboard.tsx`; formen är
 * verktygslådans och Twentys, som Iris konversationer.
 */
export function ArendenVy({ bas = "/dashboard" }: Readonly<{ bas?: string }>) {
  const { text, locale } = useLocale();
  const { vy: lage } = useDashboard();
  // Bara adminens demovy döljer Synka, Koppla, Provsortera, Regler och Sortera bort. En testarbetsyta
  // (isDemo) är ett konto med egen inkorg och får dem, som i dagens snajp/Dashboard (`demo` är där bara
  // /demo; SupportWorkspaceTabs ger ingen). Hämta testmail beror inte på `demo`. Jfr LeadslistorView.tsx.
  const demo = lage === "demo";
  const smal = useSmal();
  const medel = useMedel();
  const enspalt = useEnspalt();
  const params = useSearchParams();
  const tal = useCallback((n: number) => n.toLocaleString(locale === "sv" ? "sv-SE" : "en-GB"), [locale]);
  // Skriver i kundens inkorg (testmail, synk, tillämpa): stängt i läsrollen och under ett kundbesök.
  const skriv = useSkrivratt("stangt");
  // Provsortera skriver ingenting: öppen under ett kundbesök, stängd för läsrollen (proxyn tar ingen POST från den).
  const provratt = useSkrivratt("test");

  // ---- Adressen: det öppna ärendet, vyn, statusen och facket --------------------------------
  const adressensArende = params?.get("arende") ?? null;
  const [arende, setArende] = useState<string | null>(adressensArende);
  useEffect(() => setArende(adressensArende), [adressensArende]);
  const urval = urvalUrAdress(params);
  const [vy, setVyState] = useState<Arendevy>(urval.vy);
  // Vyn läses ur adressen som ärendet (en länk hit med `?vy=` byter vy också när sidan redan står öppen).
  useEffect(() => setVyState(urval.vy), [urval.vy]);
  const [status, setStatusState] = useState<string>(urval.status);
  const [fack, setFackState] = useState<string | null>(urval.fack);
  // Statusen och facket skrivs till adressen, så att en omladdning landar i samma urval.
  const setStatus = useCallback((s: string) => {
    setStatusState(s);
    sattParam("status", s === "alla" ? null : s);
  }, []);
  const setFack = useCallback((f: string | null) => {
    setFackState(f);
    sattParam("fack", f);
  }, []);
  const [baraOhanterade, setBaraOhanterade] = useState(false);
  const [sok, setSok] = useState("");
  const [sokning, setSokning] = useState("");
  useEffect(() => {
    const t = window.setTimeout(() => setSokning(sok.trim()), SOK_MS);
    return () => window.clearTimeout(t);
  }, [sok]);

  const [fokus, setFokus] = useState(false);
  const atervand = useRef<string | null>(null);
  const sattArende = useCallback((id: string | null) => {
    setArende(id);
    sattParam("arende", id);
  }, []);
  const setVy = (v: Arendevy) => {
    setFokus(false);
    setVyState(v);
    setSortering(null);
    sattParam("vy", v === "arenden" ? null : v);
    if (v === "dolda") setStatus("alla");
    // Ett vybyte stänger det öppna ärendet: dess handlingar hör till mejlet, och listan bredvid är en annan.
    if (v !== vy) sattArende(null);
  };
  useEffect(() => {
    const id = atervand.current;
    if (!id || arende) return;
    atervand.current = null;
    window.requestAnimationFrame(() => document.getElementById(id)?.focus());
  }, [arende]);

  // ---- Listan --------------------------------------------------------------------------
  const [svar, setSvar] = useState<Inkorgssvar | null>(null);
  const [fel, setFel] = useState<unknown>(null);
  const [visarTest, setVisarTest] = useState<boolean | null>(null);
  // Ökar vid varje hämtning: det öppna ärendet läser om sig när listan gjort det.
  const [version, setVersion] = useState(0);
  const nr = useRef(0);
  const fraga = inkorgsfraga(vy, { q: sokning, status: status === "alla" ? null : status, fack });
  const hamta = useCallback(async () => {
    const mitt = ++nr.current;
    try {
      const s = await arendeAnrop<Inkorgssvar>(fraga);
      if (mitt !== nr.current) return;
      // Ett svar utan listan visas som en tom lista, inte som en krasch (SU-010).
      setSvar({ ...s, emails: Array.isArray(s?.emails) ? s.emails : [] });
      if (typeof s?.visar_test_i_arenden === "boolean") setVisarTest(s.visar_test_i_arenden);
      setFel(null);
      setVersion((n) => n + 1);
    } catch (e) {
      if (mitt === nr.current) setFel(e);
    }
  }, [fraga]);
  useEffect(() => {
    void hamta();
  }, [hamta]);

  // Står man på Testmail när det visar sig att fliken inte ska finnas byts den till Ärenden (SU-003).
  useEffect(() => {
    if (visarTest === true && vy === "testmail") setVy("arenden");
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [visarTest, vy]);

  // ---- Inkorgarna: finns någon att synka (SU-035, SU-037) --------------------------------
  const [inkorgKopplad, setInkorgKopplad] = useState<boolean | null>(null);
  useEffect(() => {
    let av = false;
    void arendeAnrop<{ kan_synka?: boolean }>("/inbox/mailboxes")
      .then((s) => !av && setInkorgKopplad(Boolean(s?.kan_synka)))
      // Utan svar vet vi inte: ingen knapp lovar något, och tomläget säger var man kopplar.
      .catch(() => !av && setInkorgKopplad(false));
    return () => {
      av = true;
    };
  }, []);

  // ---- Förloppet: listan läses om medan agenten arbetar (SU-036) ------------------------
  const rader = useMemo(() => svar?.emails ?? [], [svar]);
  const [pollar, setPollar] = useState(false);
  const pollId = useRef(0);
  const avmonterad = useRef(false);
  useEffect(() => {
    avmonterad.current = false;
    return () => {
      avmonterad.current = true;
      pollId.current += 1;
    };
  }, []);
  const hamtaRef = useRef(hamta);
  hamtaRef.current = hamta;
  const polla = useCallback(async () => {
    const mitt = ++pollId.current;
    setPollar(true);
    try {
      for (const ms of pollschema()) {
        await new Promise((r) => window.setTimeout(r, ms));
        if (avmonterad.current || mitt !== pollId.current) return;
        await hamtaRef.current();
      }
    } finally {
      if (!avmonterad.current && mitt === pollId.current) setPollar(false);
    }
  }, []);
  // "Agenten läser" bara medan listan läses om efter testmail eller synk: inget annat startar bearbetningen.
  const lases = rader.filter((r) => lasesNu(r, pollar)).length;

  // ---- Beskeden ------------------------------------------------------------------------
  const [besked, setBesked] = useSparatBesked<Besked>(BESKED_NYCKEL, bas, beskedAttSpara);

  // ---- Verktygen -----------------------------------------------------------------------
  const [busy, setBusy] = useState<"seed" | "sync" | "sortera" | "tillampa" | "bortsortera" | null>(null);
  const v = verktyg({ vy, inkorgKopplad, visarTest, demo, antal: rader.length });

  // Testläget (steg 7 C, TESTLAGE.md § 1.4): varje inläst testmejl är ett supportärende, högst 10 per dygn.
  // Knappen säger hur många som är kvar och stängs med skäl och tid när dygnets är gjorda; läget läses om efteråt.
  const { lasOm } = useTestlage();
  const testarende = useArendegrans();
  const arendetak = useArendetakText();
  const arendetext = useArendeText();
  // I testläge hämtar ett tryck högst 3 testmejl, aldrig fler än dygnets kvarvarande ärenden (backendens standard är 8,
  // och varje inläst mejl tar en av dygnets 10 platser). Utanför testläget skickas inget antal: samma beteende som förut.
  const testmailAntal = testarende.aktiv ? Math.max(1, Math.min(3, testarende.kvar ?? 3)) : null;
  const testmailForklaring =
    testmailAntal == null
      ? null
      : testmailAntal === 1
        ? text({ sv: "Hämtar 1 testmejl. Varje testmejl räknas som ett supportärende i dag.", en: "Fetches 1 test email. Each test email counts as one support case today." })
        : text({ sv: `Hämtar ${testmailAntal} testmejl. Varje testmejl räknas som ett supportärende i dag.`, en: `Fetches ${testmailAntal} test emails. Each test email counts as one support case today.` });
  const testmailSkal = skriv.skal ?? (testarende.aktiv ? (testarende.slut ? arendetak(testarende) : `${testmailForklaring} ${arendetext(testarende)}`) : undefined);
  // I testläge läser Uppdatera bara om listan: att hämta testmejl tar av dygnets tak och ersätter de som redan bearbetats.
  const uppdateraHamtar = v.uppdateraHamtar && !testarende.aktiv;

  /** Hämta testmail (SU-033). Står man i ett fack fylls det facket på. */
  async function hamtaTestmail(kategori: string | null) {
    if (!skriv.far || busy) return;
    if (testarende.slut) {
      setBesked({ text: testlagetext({ kod: "testlage_dagstak", tak: "arenden", per_dygn: testarende.perDygn }) ?? { sv: "", en: "" }, ton: "varning" });
      return;
    }
    setBusy("seed");
    setBesked({ text: { sv: "Hämtar testmail …", en: "Fetching test email …" }, ton: "ok", pagar: true });
    try {
      const s = await arendeAnrop<{ ingested?: number; kb_tom?: boolean; processing?: boolean }>("/inbox/mock", {
        method: "POST",
        body: JSON.stringify({ ...(kategori ? { category: kategori } : {}), ...(testmailAntal != null ? { antal: testmailAntal } : {}) })
      });
      const u = testmailutfall(s);
      setBesked({ text: u.text, ton: u.varning ? "varning" : "ok" });
      await hamta();
      if (u.bearbetar) void polla();
    } catch (e) {
      setBesked({ text: e instanceof CrmFel ? e.text : { sv: "Något gick fel.", en: "Something went wrong." }, ton: "fel" });
    } finally {
      setBusy(null);
      // Nya ärenden (eller testlägets 429) ändrar vad som är kvar i dag. Gör inget utanför testläget.
      lasOm();
    }
  }

  /** Synka inkorg nu (SU-035): hämtar olästa mejl ur kundens brevlådor; agenten sorterar i bakgrunden. */
  async function synka() {
    if (!skriv.far || busy) return;
    setBusy("sync");
    setBesked({ text: { sv: "Hämtar nya mejl ur inkorgen …", en: "Fetching new email from the mailbox …" }, ton: "ok", pagar: true });
    try {
      const u = synkutfall(await arendeAnrop("/inbox/sync", { method: "POST" }));
      if (!u.kopplad) setInkorgKopplad(false);
      setBesked({ text: u.text, ton: u.fel ? "fel" : "ok" });
      await hamta();
      if (u.bearbetar) void polla();
    } catch (e) {
      setBesked({ text: e instanceof CrmFel ? e.text : { sv: "Något gick fel.", en: "Something went wrong." }, ton: "fel" });
    } finally {
      setBusy(null);
    }
  }

  // ---- Provsorteringen (SU-030, SU-031) -------------------------------------------------
  const [sortering, setSortering] = useState<{ jev: string; forslag: Record<string, Forslag> } | null>(null);
  const synliga = useMemo(() => synligaRader(rader, baraOhanterade), [rader, baraOhanterade]);
  // Att hantera: larm med samma ämne blir en rad, den senaste, med räknaren (SU-042).
  const larmgrupper = useMemo(() => (status === "att_hantera" && vy !== "dolda" ? grupperaLarm(synliga, rader) : null), [status, vy, synliga, rader]);
  // Gruppen det öppna larmet hör till: dess rad markeras och får fokus tillbaka, också när ett äldre larm står öppet.
  const oppenGrupp = larmgrupper && arende ? larmgrupp(arende, synliga, rader) : null;
  const andrade = sortering ? forslagAttTillampa(Object.values(sortering.forslag), rader) : [];

  async function provsortera() {
    if (!provratt.far || busy) return;
    setBusy("sortera");
    try {
      const s = await arendeAnrop<{ jev: string; forslag: Forslag[] }>("/inbox/sortera", {
        method: "POST",
        body: JSON.stringify({ email_ids: synliga.slice(0, PROVSORTERA_TAK).map((r) => r.id) })
      });
      setSortering({ jev: s.jev, forslag: Object.fromEntries(s.forslag.map((f) => [f.email_id, f])) });
    } catch (e) {
      setBesked({ text: e instanceof CrmFel ? e.text : { sv: "Något gick fel.", en: "Something went wrong." }, ton: "fel" });
    } finally {
      setBusy(null);
    }
  }

  async function tillampa() {
    if (!skriv.far || busy || !andrade.length) return;
    setBusy("tillampa");
    const n = andrade.length;
    try {
      await arendeAnrop("/inbox/sortera", { method: "POST", body: JSON.stringify({ email_ids: andrade.map((f) => f.email_id), tillampa: true }) });
      setSortering(null);
      setBesked({
        text: n === 1 ? { sv: "1 mejl är omsorterat.", en: "1 email is re-sorted." } : { sv: `${n} mejl är omsorterade.`, en: `${n} emails are re-sorted.` },
        ton: "ok"
      });
      await hamta();
    } catch (e) {
      setBesked({ text: e instanceof CrmFel ? e.text : { sv: "Något gick fel.", en: "Something went wrong." }, ton: "fel" });
    } finally {
      setBusy(null);
    }
  }

  /**
   * Sortera bort utskick (SU-032, OV-079): kodreglerna, utan förbedömningen, på upp till
   * 200 eskalerade mejl. Nyhetsbrev, notiser och maskinadresser flyttar till Dolda, och
   * deras väntande utkast och ärenden följer med bort. Förloppet står i listans huvud
   * medan det går, och utfallet står kvar efter en omladdning.
   */
  async function sorteraBort() {
    if (!skriv.far || busy) return;
    setBusy("bortsortera");
    setBesked({ text: { sv: "Går igenom de eskalerade mejlen med reglerna …", en: "Going through the escalated emails with the rules …" }, ton: "ok", pagar: true });
    try {
      const s = await arendeAnrop<{ forslag?: Forslag[] }>("/inbox/sortera", { method: "POST", body: JSON.stringify(sorteraBortKropp()) });
      const u = sorteraBortUtfall(s?.forslag ?? []);
      // Nåddes taket kan fler finnas kvar: beskedet säger det, i varningens ton.
      setBesked({ text: u.text, ton: u.taket ? "varning" : "ok" });
      await hamta();
    } catch (e) {
      setBesked({ text: e instanceof CrmFel ? e.text : { sv: "Något gick fel.", en: "Something went wrong." }, ton: "fel" });
    } finally {
      setBusy(null);
    }
  }

  const forslagText = (f: Forslag) => {
    const decimal = (n: number) => (locale === "sv" ? n.toFixed(2).replace(".", ",") : n.toFixed(2));
    const klass = text(KLASSER[f.klass] ?? { sv: f.klass, en: f.klass });
    const kalla = f.kalla === "jev" && f.jev ? `${text(KLASSKALLOR.jev)} ${decimal(f.jev.konfidens)}` : text(KLASSKALLOR[f.kalla] ?? { sv: f.kalla, en: f.kalla });
    return text({ sv: `Förslag: ${klass} (${kalla})`, en: `Suggested: ${klass} (${kalla})` });
  };

  // ---- Listans innehåll ------------------------------------------------------------------
  const counts = svar?.category_counts ?? {};
  const facken = fackval(counts, rader.length, fack);
  const sum = summering(rader);
  const vyerna = vyerFor(visarTest);

  const nollstall = () => {
    setSok("");
    setSokning("");
    setStatus("alla");
    setFack(null);
    setBaraOhanterade(false);
  };
  const filtrerat = Boolean(sokning) || status !== "alla" || fack != null || baraOhanterade;

  const valjArende = (id: string, tangent: boolean) => {
    setFokus(enspalt || tangent);
    sattArende(id);
  };

  const raden = (m: Arenderad, grupp = 1) => {
    const lasesRad = lasesNu(m, pollar);
    const kat = m.classification?.category;
    const k = klassrad(m);
    const f = sortering?.forslag[m.id];
    return (
      <Tradrad
        key={m.id}
        id={`arende-rad-${m.id}`}
        namn={m.from_name || m.from_email}
        form="rund"
        tid={m.received_at}
        utdrag={m.subject || text({ sv: "(utan ämne)", en: "(no subject)" })}
        halvfet={!m.hanterad_at}
        vald={arende === m.id || (oppenGrupp != null && oppenGrupp.antal > 1 && oppenGrupp.rad === m.id)}
        onValj={(tangent) => valjArende(m.id, tangent)}
        etiketter={
          <>
            <Statusetikett status={m.status} lases={lasesRad} hanterad={Boolean(m.hanterad_at)} />
            {grupp > 1 ? (
              <span
                className="crm-chip inline-flex h-5 shrink-0 items-center rounded-[6px] px-1.5 text-[0.75rem] font-medium tabular-nums text-ink2"
                aria-label={text({ sv: `${grupp} larm med samma ämne`, en: `${grupp} alerts with the same subject` })}
              >
                ×{grupp}
              </span>
            ) : null}
            {m.is_test ? <Badge variant="neutral" label={text({ sv: "Test", en: "Test" })} /> : null}
            {kat ? <span className="text-[0.75rem] text-ink-muted">{text(fackNamn(kat))}</span> : null}
            {k ? (
              <span className="text-[0.75rem] text-ink-muted">
                {text(k.klass)}
                {k.kalla ? ` (${text(k.kalla)})` : ""}
              </span>
            ) : null}
            {m.has_image ? (
              <span className="inline-flex text-ink-muted" title={text({ sv: "Bild bifogad", en: "Image attached" })}>
                <Icon icon={Bildikon} size="xsm" color="secondary" />
                <span className="sr-only">{text({ sv: "Bild bifogad", en: "Image attached" })}</span>
              </span>
            ) : null}
            {m.besvarat_i_brevladan ? (
              <span className="text-[0.75rem] font-medium text-ink-muted">{text({ sv: "Besvarat i brevlådan", en: "Answered in the mailbox" })}</span>
            ) : m.last_i_brevladan ? (
              <span className="text-[0.75rem] font-medium text-warning">{text({ sv: "Öppnat, obesvarat", en: "Opened, unanswered" })}</span>
            ) : null}
            {m.classification?.offertforfragan ? <span className="text-[0.75rem] font-medium text-warning">{text({ sv: "Offert", en: "Quote" })}</span> : null}
            {m.classification?.utbildningsintresse ? <span className="text-[0.75rem] font-medium text-moss">{text({ sv: "Utbildning", en: "Training" })}</span> : null}
            {f ? <span className={byterKlass(f) ? "text-[0.75rem] font-semibold text-ink" : "text-[0.75rem] text-ink-muted"}>{forslagText(f)}</span> : null}
          </>
        }
      />
    );
  };

  const reglerVag = sektionsvag(bas, "kundtjanst");
  // Inkorgarna står på sidan Mejl sedan P2 (lib/crm/vyregister.ts: SEKTIONSALIAS).
  const inkorgarVag = `${sektionsvag(bas, "mejl")}#mejl-inkorgar`;

  const tomt =
    vy === "dolda" ? (
      <EmptyState
        isCompact
        icon={<Icon icon={EyeOff} size="lg" color="secondary" />}
        title={text({ sv: "Inget har sorterats bort", en: "Nothing has been sorted out" })}
        description={text({ sv: "Nyhetsbrev och automatiska utskick hamnar här.", en: "Newsletters and automated mail land here." })}
      />
    ) : (
      <EmptyState
        isCompact
        icon={<Icon icon={Inbox} size="lg" color="secondary" />}
        title={text({ sv: "Inkorgen är tom", en: "The inbox is empty" })}
        description={
          v.hamtaTestmail
            ? `${text({
                sv: "Tryck på Hämta testmail för att skicka testärenden mot er kunskapsbas och se hur agenten svarar.",
                en: "Press Fetch test email to send test cases against your knowledge base and see how the agent replies."
              })}${testarende.aktiv ? ` ${testarende.slut ? arendetak(testarende) : arendetext(testarende)}` : ""}`
            : text({ sv: "Inga ärenden ännu. När en inkorg är kopplad hamnar kundmejlen här.", en: "No cases yet. When a mailbox is connected, customer email lands here." })
        }
        actions={
          v.hamtaTestmail ? (
            <Button size="sm" variant="secondary" label={text({ sv: "Hämta testmail", en: "Fetch test email" })} icon={<Icon icon={Inbox} size="sm" />} isLoading={busy === "seed"} isDisabled={!skriv.far || testarende.slut} tooltip={testmailSkal} onClick={() => void hamtaTestmail(null)} />
          ) : v.koppla ? (
            <Button size="sm" variant="secondary" label={text({ sv: "Inställningar, Mejl", en: "Settings, Email" })} icon={<Icon icon={Link2} size="sm" />} href={inkorgarVag} />
          ) : undefined
        }
      />
    );

  const lista =
    fel && !svar ? (
      <div className="p-4">
        <Felruta fel={fel} igen={<Button size="sm" label={text({ sv: "Försök igen", en: "Try again" })} onClick={() => void hamta()} />} />
      </div>
    ) : !svar ? (
      <Tradskelett label={text({ sv: "Hämtar ärendena", en: "Loading the cases" })} />
    ) : rader.length === 0 && !filtrerat ? (
      <div className="px-3 py-10">{tomt}</div>
    ) : synliga.length === 0 ? (
      <div className="px-3 py-10">
        <EmptyState
          isCompact
          icon={<Icon icon={SearchX} size="lg" color="secondary" />}
          title={sokning ? text({ sv: "Inget matchar sökningen", en: "Nothing matches the search" }) : text({ sv: "Inget i det här urvalet", en: "Nothing in this selection" })}
          actions={<Button size="sm" variant="secondary" label={text({ sv: "Visa alla ärenden", en: "Show all cases" })} onClick={nollstall} />}
        />
      </div>
    ) : (
      <ul className="flex flex-col gap-0.5" aria-label={text({ sv: "Ärenden, nyast först", en: "Cases, newest first" })}>
        {larmgrupper ? larmgrupper.map((g) => raden(g.rad, g.antal)) : synliga.map((m) => raden(m))}
      </ul>
    );

  const fot =
    svar && rader.length > 0 ? (
      <div className="crm-raknefot flex-wrap" role="status">
        {pollar || lases > 0 ? (
          <span className="inline-flex shrink-0 items-center gap-1.5">
            <Prick ton="ockra" pulserar={pollar} />
            <span className="crm-raknefot-etikett">
              {lases === 1 ? text({ sv: "Agenten läser 1 mejl", en: "The agent is reading 1 email" }) : lases > 1 ? text({ sv: `Agenten läser ${lases} mejl`, en: `The agent is reading ${lases} emails` }) : text({ sv: "Uppdateras live", en: "Updating live" })}
            </span>
          </span>
        ) : null}
        {larmgrupper ? (
          <span>
            <span className="crm-raknefot-tal">{tal(rader.length)}</span> <span className="crm-raknefot-etikett">{text({ sv: "larm i", en: "alerts in" })}</span>{" "}
            <span className="crm-raknefot-tal">{tal(larmgrupper.length)}</span>{" "}
            <span className="crm-raknefot-etikett">{larmgrupper.length === 1 ? text({ sv: "rad", en: "row" }) : text({ sv: "rader", en: "rows" })}</span>
          </span>
        ) : (
          <span>
            <span className="crm-raknefot-etikett">{text({ sv: "Visar", en: "Showing" })}</span> <span className="crm-raknefot-tal">{tal(synliga.length)}</span>{" "}
            <span className="crm-raknefot-etikett">{text({ sv: "av", en: "of" })}</span> <span className="crm-raknefot-tal">{tal(rader.length)}</span>
          </span>
        )}
        {sum.vantar > 0 || sum.eskalerade > 0 ? (
          <span>
            {sum.vantar > 0 ? (
              <>
                <span className="crm-raknefot-tal">{tal(sum.vantar)}</span> <span className="crm-raknefot-etikett">{text({ sv: "väntar på dig", en: "waiting for you" })}</span>
              </>
            ) : null}
            {sum.vantar > 0 && sum.eskalerade > 0 ? <span className="crm-raknefot-etikett"> · </span> : null}
            {sum.eskalerade > 0 ? (
              <>
                <span className="crm-raknefot-tal">{tal(sum.eskalerade)}</span>{" "}
                <span className="crm-raknefot-etikett">{sum.eskalerade === 1 ? text({ sv: "eskalerat", en: "escalated" }) : text({ sv: "eskalerade", en: "escalated" })}</span>
              </>
            ) : null}
          </span>
        ) : null}
      </div>
    ) : undefined;

  // ---- Listans huvud: besked, provsortering, fel när listan redan finns ---------------------
  const huvud = (
    <div className="flex flex-col gap-2 px-2 pt-2 empty:hidden">
      <div role="status" aria-live="polite" className="empty:hidden">
        {besked ? (
          <Banner
            status={besked.ton === "fel" ? "error" : besked.ton === "varning" ? "warning" : besked.pagar ? "info" : "success"}
            container="card"
            title={text(besked.text)}
            endContent={<Button size="sm" variant="ghost" label={text({ sv: "Stäng", en: "Close" })} onClick={() => setBesked(null)} />}
          />
        ) : null}
      </div>
      {sortering ? (
        <div className="crm-kallkort flex flex-col gap-3 rounded-[16px] p-4" role="status">
          <p className="text-[0.875rem] text-ink">
            {Object.keys(sortering.forslag).length === 1
              ? text({ sv: `Förslag för 1 mejl, ${andrade.length} skulle flyttas.`, en: `Suggestion for 1 email, ${andrade.length} would move.` })
              : text({
                  sv: `Förslag för ${Object.keys(sortering.forslag).length} mejl, ${andrade.length} skulle flyttas.`,
                  en: `Suggestions for ${Object.keys(sortering.forslag).length} emails, ${andrade.length} would move.`
                })}
          </p>
          <p className="text-[0.8125rem] text-ink-muted">
            {sortering.jev === "off"
              ? text({ sv: "Förbedömningen är avstängd i inkorgen, så bara reglerna har sorterat.", en: "The pre-assessment is off for the inbox, so only the rules sorted." })
              : text({ sv: "Reglerna först, sedan förbedömningen när den är säker (minst 0,90). Inget flyttas förrän du tillämpar.", en: "Rules first, then the pre-assessment when it is confident (0.90 or more). Nothing moves until you apply." })}
          </p>
          <div className="flex flex-wrap gap-2">
            {andrade.length > 0 ? (
              <Button size="sm" variant="primary" label={text({ sv: `Tillämpa ${andrade.length}`, en: `Apply ${andrade.length}` })} isLoading={busy === "tillampa"} isDisabled={!skriv.far || (busy != null && busy !== "tillampa")} tooltip={skriv.skal ?? undefined} onClick={() => void tillampa()} />
            ) : null}
            <Button size="sm" variant="ghost" label={text({ sv: "Stäng", en: "Close" })} isDisabled={busy === "tillampa"} onClick={() => setSortering(null)} />
          </div>
        </div>
      ) : null}
      {sorteraBortSyns({ vy, status, demo, antal: rader.length, fack, sok: sokning, baraOhanterade }) ? (
        <div className="crm-kallkort flex flex-wrap items-center gap-x-3 gap-y-2 rounded-[16px] p-3">
          <Button
            size="sm"
            variant="secondary"
            label={text({ sv: "Sortera bort utskick", en: "Clear out automated mail" })}
            icon={<Icon icon={Sparkles} size="sm" />}
            isLoading={busy === "bortsortera"}
            isDisabled={!skriv.far || (busy != null && busy !== "bortsortera")}
            tooltip={skriv.skal ?? undefined}
            onClick={() => void sorteraBort()}
          />
          <span className="min-w-0 flex-1 basis-[16rem] text-[0.8125rem] leading-5 text-ink-muted">
            {skriv.skal ??
              text({
                sv: `Reglerna går igenom alla eskalerade mejl, också testmejl, högst ${SORTERA_BORT_TAK} åt gången, och flyttar nyhetsbrev, notiser och automatiska utskick till Dolda. Riktiga ärenden står kvar.`,
                en: `The rules go through all escalated emails, test emails too, at most ${SORTERA_BORT_TAK} at a time, and move newsletters, notices and automated mail to Hidden. Real cases stay.`
              })}
          </span>
        </div>
      ) : null}
      {fel && svar ? <Felruta fel={fel} igen={<Button size="sm" label={text({ sv: "Försök igen", en: "Try again" })} onClick={() => void hamta()} />} /> : null}
    </div>
  );

  // ---- Höger: det öppna ärendet ------------------------------------------------------------
  const tillbaka = () => {
    // Fokus tillbaka till raden: i en larmgrupp gruppens rad, som också står för ett äldre larm.
    if (arende) atervand.current = `arende-rad-${oppenGrupp?.rad ?? arende}`;
    sattArende(null);
  };
  const hoger = arende ? (
    <Arende
      key={arende}
      id={arende}
      vy={vy}
      version={version}
      grupp={oppenGrupp && oppenGrupp.antal > 1 ? oppenGrupp : null}
      oppnaSenaste={(id) => sattArende(id)}
      bearbetar={pollar}
      tillbaka={enspalt ? tillbaka : null}
      fokusera={fokus}
      andrad={() => void hamta()}
      lamnat={(b, ton = "ok") => {
        // Mejlet lämnade vyn (flyttat, dolt, sorterat bort): tillbaka till listan, med beskedet där.
        // Ingen pollning: ingen av de handlingarna startar någon bearbetning.
        setBesked({ text: b, ton });
        sattArende(null);
        void hamta();
      }}
    />
  ) : (
    <Tradtom>
      <EmptyState
        icon={<Icon icon={Inbox} size="lg" color="secondary" />}
        title={text({ sv: "Välj ett ärende i listan", en: "Pick a case in the list" })}
        description={text({ sv: "Mejlet visas här, med agentens bedömning, svarsutkastet och beslutsloggen.", en: "The email shows here, with the agent's assessment, the reply draft and the decision log." })}
      />
    </Tradtom>
  );

  // ---- Sidhuvudets verktyg ---------------------------------------------------------------------
  const ikon = smal || medel;
  const uppdateraTips = uppdateraHamtar
    ? fack
      ? text({ sv: "Hämtar nya testmail till det här facket", en: "Fetches new test email for this category" })
      : text({ sv: "Hämtar nya testmail till alla fack", en: "Fetches new test email for all categories" })
    : text({ sv: "Läser om listan", en: "Reloads the list" });
  const uppdateraRatt: Skrivratt = uppdateraHamtar ? skriv : { far: true, skal: null };
  const atgarder = (
    <>
      {v.provsortera ? (
        <Button
          variant="ghost"
          label={text({ sv: "Provsortera", en: "Test sorting" })}
          icon={<Icon icon={Sparkles} size="sm" />}
          isIconOnly={ikon}
          isLoading={busy === "sortera"}
          isDisabled={!provratt.far || (busy != null && busy !== "sortera")}
          tooltip={provratt.skal ?? text({ sv: "Visar hur mejlen hade sorterats i support, lead och ej relaterat. Inget flyttas förrän du tillämpar.", en: "Shows how the emails would be sorted into support, lead and unrelated. Nothing moves until you apply." })}
          onClick={() => void provsortera()}
        />
      ) : null}
      {v.regler ? <Button variant="ghost" label={text({ sv: "Regler", en: "Rules" })} icon={<Icon icon={Settings2} size="sm" />} isIconOnly={ikon} tooltip={ikon ? text({ sv: "Regler", en: "Rules" }) : undefined} href={reglerVag} /> : null}
      <Button
        variant="ghost"
        label={text({ sv: "Uppdatera", en: "Refresh" })}
        icon={<Icon icon={RefreshCw} size="sm" />}
        isIconOnly={ikon}
        isLoading={uppdateraHamtar && busy === "seed"}
        isDisabled={!uppdateraRatt.far || (busy != null && busy !== "seed")}
        tooltip={uppdateraRatt.skal ?? uppdateraTips}
        onClick={() => (uppdateraHamtar ? void hamtaTestmail(fack) : void hamta())}
      />
      {v.hamtaTestmail ? (
        <Button variant="secondary" label={text({ sv: "Hämta testmail", en: "Fetch test email" })} icon={<Icon icon={Inbox} size="sm" />} isIconOnly={smal} isLoading={busy === "seed"} isDisabled={!skriv.far || testarende.slut || (busy != null && busy !== "seed")} tooltip={testmailSkal} onClick={() => void hamtaTestmail(null)} />
      ) : null}
      {v.synka ? (
        <Button
          variant="secondary"
          label={text({ sv: "Synka inkorg", en: "Sync mailbox" })}
          icon={<Icon icon={Mail} size="sm" />}
          isIconOnly={smal}
          isLoading={busy === "sync"}
          // Testläget: backenden svarar 403 `testlage` på synken, så knappen säger det i förväg.
          isDisabled={!skriv.far || testarende.aktiv || (busy != null && busy !== "sync")}
          tooltip={
            skriv.skal ??
            (testarende.aktiv
              ? text({ sv: "I testläget kopplas ingen inkorg, och inga mejl hämtas eller skickas.", en: "In test mode no mailbox is connected, and no email is fetched or sent." })
              : text({ sv: "Hämtar olästa mejl från er kopplade inkorg", en: "Fetches unread email from your connected mailbox" }))
          }
          onClick={() => void synka()}
        />
      ) : v.koppla ? (
        <Button variant="secondary" label={text({ sv: "Koppla inkorg", en: "Connect mailbox" })} icon={<Icon icon={Link2} size="sm" />} isIconOnly={smal} tooltip={smal ? text({ sv: "Koppla inkorg", en: "Connect mailbox" }) : undefined} href={inkorgarVag} />
      ) : null}
    </>
  );

  const ejAktiverad = arEjAktiverad(fel) && !svar;
  const listansRad = !(enspalt && arende) && !ejAktiverad;
  const vyantal = (x: Arendevy) => (x === vy && svar ? tal(rader.length) : undefined);
  const fackLabel = (f: (typeof facken)[number]) => `${text(f.namn)}  ${tal(f.antal)}`;

  return (
    <Sida
      objekt="arenden"
      rubrik={text({ sv: "Ärenden", en: "Cases" })}
      antal={svar ? tal(rader.length) : undefined}
      atgarder={ejAktiverad ? undefined : atgarder}
      utfyllnad="tavla"
      vyrad={
        !listansRad ? undefined : smal ? (
          <Selector
            label={text({ sv: "Vy", en: "View" })}
            isLabelHidden
            variant="secondary"
            size="md"
            value={vy}
            onChange={(x) => x && setVy(x as Arendevy)}
            options={vyerna.map((x) => ({ value: x, label: vyantal(x) ? `${text(VYNAMN[x])}  ${vyantal(x)}` : text(VYNAMN[x]) }))}
          />
        ) : (
          <Vyval value={vy} onChange={setVy} label={text({ sv: "Vy", en: "View" })} val={vyerna.map((x) => ({ v: x, namn: text(VYNAMN[x]), antal: vyantal(x) }))} />
        )
      }
      vyradHoger={
        !listansRad ? undefined : (
          <div className="flex w-full flex-wrap items-center gap-2 sm:w-auto sm:flex-nowrap">
            <div className="min-w-0 basis-full sm:w-[220px] sm:basis-auto sm:flex-none">
              <TextInput
                type="search"
                label={text({ sv: "Sök i ärendena", en: "Search the cases" })}
                isLabelHidden
                placeholder={text({ sv: "Avsändare, ämne eller text", en: "Sender, subject or text" })}
                startIcon="search"
                hasClear
                value={sok}
                onChange={setSok}
                width="100%"
                controlClassName="crm-sokfalt"
              />
            </div>
            {vy !== "dolda" ? (
              <Selector
                label={text({ sv: "Filtrera på status", en: "Filter by status" })}
                isLabelHidden
                variant={status === "alla" ? "ghost" : "secondary"}
                size="md"
                startIcon={ListFilter}
                value={status}
                onChange={(x) => x && setStatus(x)}
                options={[{ value: "alla", label: text({ sv: "Alla statusar", en: "All statuses" }) }, ...STATUSAR.map((s) => ({ value: s.v, label: text(s.namn) }))]}
              />
            ) : null}
            <Selector
              label={text({ sv: "Filtrera på fack", en: "Filter by category" })}
              isLabelHidden
              variant={fack ? "secondary" : "ghost"}
              size="md"
              value={fack ?? "alla"}
              onChange={(x) => x && setFack(x === "alla" ? null : x)}
              options={facken.map((f) => ({ value: f.v ?? "alla", label: fackLabel(f) }))}
            />
            <Selector
              label={text({ sv: "Filtrera på hanterat", en: "Filter by handled" })}
              isLabelHidden
              variant={baraOhanterade ? "secondary" : "ghost"}
              size="md"
              value={baraOhanterade ? "ohanterade" : "alla"}
              onChange={(x) => x && setBaraOhanterade(x === "ohanterade")}
              options={[
                { value: "alla", label: text({ sv: "Hanterade och ohanterade", en: "Handled and unhandled" }) },
                { value: "ohanterade", label: text({ sv: "Bara ohanterade", en: "Unhandled only" }) }
              ]}
            />
          </div>
        )
      }
    >
      {ejAktiverad ? (
        <div className="p-4 sm:p-6">
          <ArbetsytanAktiveras yta={text({ sv: "Kundtjänst", en: "Customer service" })} />
        </div>
      ) : (
        <Tradvy
          oppen={arende != null}
          lista={
            <Tradlista etikett={text(VYNAMN[vy])} huvud={huvud} fot={fot}>
              {lista}
            </Tradlista>
          }
          trad={hoger}
        />
      )}
    </Sida>
  );
}
