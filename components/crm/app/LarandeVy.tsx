"use client";

import "@/components/crm/app/crm-vyer.css";
import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import { useSearchParams } from "next/navigation";
import { ArrowLeft, ArrowRight, BookOpen, Bot, Check, CheckCheck, Clock, Gavel, History, Lightbulb, ListFilter, MessageCircle, PenLine, Tag, X } from "lucide-react";
import { Badge } from "@astryxdesign/core/Badge";
import { Banner } from "@astryxdesign/core/Banner";
import { Button } from "@astryxdesign/core/Button";
import { Drawer, DrawerHeader } from "@astryxdesign/core/Drawer";
import { EmptyState } from "@astryxdesign/core/EmptyState";
import { Icon } from "@astryxdesign/core/Icon";
import { Layout, LayoutContent, LayoutFooter } from "@astryxdesign/core/Layout";
import { MetadataList, MetadataListItem } from "@astryxdesign/core/MetadataList";
import { Selector } from "@astryxdesign/core/Selector";
import { HStack } from "@astryxdesign/core/Stack";
import { Table, pixel, proportional, type TableColumn } from "@astryxdesign/core/Table";
import { Text } from "@astryxdesign/core/Text";
import { TextArea } from "@astryxdesign/core/TextArea";
import { Timestamp } from "@astryxdesign/core/Timestamp";
import { Andringslista } from "@/components/crm/app/Forhandsgranskning";
import { Kolumnrubrik, Objektikon, Tabellskelett, Vyval, grannfokus, useSkrivratt, useSmal } from "@/components/crm/app/kit";
import { ArbetsytanAktiveras, Felruta, Sida, arEjAktiverad } from "@/components/crm/app/Sida";
import { useSparatBesked } from "@/components/crm/app/arbetsytenyckel";
import { arendeAnrop } from "@/components/crm/app/kundtjanst/delar";
import { useDashboard } from "@/components/dashboard/DashboardContext";
import { CrmFel } from "@/lib/crm/api";
import { fackNamn } from "@/lib/crm/arenden";
import { sektionsvag } from "@/lib/crm/installningar";
import {
  OKANT_FORSLAG,
  TAK,
  agentNamn,
  andring,
  antalFragor,
  beslutstext,
  beslutsutfall,
  delar,
  domNamn,
  efterFel,
  filtrera,
  forslagslage,
  historik,
  kanAvgoras,
  kvarAttFyllaI,
  laddfel,
  oftastForst,
  redanAvgjort,
  slagNamn,
  statusNamn,
  type Agentval,
  type Dom,
  type Forslag
} from "@/lib/crm/larande";
import { useLocale, type Localized } from "@/lib/i18n";

type Vy = "vantar" | "historik" | "domar";
type Handling = "godkann" | "avfard";

const VYNAMN: Record<Vy, Localized> = {
  vantar: { sv: "Väntar på beslut", en: "Waiting for a decision" },
  historik: { sv: "Historik", en: "History" },
  domar: { sv: "Domar från teamet", en: "Verdicts from the team" }
};

const fragadText = (n: number): Localized => ({ sv: `${n} gånger`, en: `${n} times` });

/** Sätter eller tar bort en parameter i adressen utan att ladda om (samma sätt som Ärenden). */
function sattParam(nyckel: string, varde: string | null) {
  const q = new URLSearchParams(window.location.search);
  if (varde) q.set(nyckel, varde);
  else q.delete(nyckel);
  const s = q.toString();
  window.history.replaceState(window.history.state, "", `${window.location.pathname}${s ? `?${s}` : ""}`);
}

/**
 * Det senaste beslutets utfall står kvar efter en omladdning, i den här fliken och
 * en kvart (samma regel som Ärendens besked), per arbetsyta och rot
 * (`useSparatBesked`): ett besked med en artikelrubrik ur förhandsvisningen eller en
 * annan arbetsyta står aldrig över den här listan. Förslaget självt står i Historik.
 */
type Besked = { text: Localized; ton: "ok" | "fel" | "varning" };
/** Panelens besked: fel och varningar vid knapparna, "redan avgjort" vid beslutet. */
type Panelbesked = { text: Localized; ton: "fel" | "varning" | "info" | "ok" };

/** Ett laddningsfel i OV-089:s ord: 5xx som att tjänsten inte svarar. Proxyns koder (läsroll, ej aktiverad, offline) står kvar. */
function laddningsfel(e: unknown): unknown {
  if (e instanceof CrmFel && !e.kod && e.status >= 400) return new CrmFel(laddfel(e.status), e.status, null);
  return e;
}

const hamtaForslag = async (status: string) => (await arendeAnrop<{ suggestions?: Forslag[] }>(`/agent/forslag?status=${status}&limit=${TAK}`))?.suggestions ?? [];

/**
 * Lärande (steg 5.11, `/dashboard/larande`, OV-080 till OV-091, SU-132): det agenterna
 * lärt sig, som förslag för en människa att godkänna eller avfärda. Agenten
 * skriver aldrig själv i underlaget (INV-LEARN-001); vyn är människan i loopen.
 *
 * - **Väntar på beslut**: supportagentens kunskapsartiklar ur frågor den inte kunde
 *   svara på, och Iris marknadsinsikter ur researchvarven (`status=ny`). Det kunderna
 *   frågat oftast står överst, och artikelns text går att ändra före godkännandet.
 * - **Historik**: de godkända och de avfärdade (backenden bär ingen beslutstid, så
 *   ordningen är när förslaget kom).
 * - **Domar från teamet**: domarna på testchattens svar, att läsa (OV-086).
 *
 * Förslaget öppnas i en panel från höger, styrd av adressen (`?forslag=<id>`), så
 * att supportöversiktens luckor kan länka hit. Panelen visar vad som ändras när
 * förslaget godkänns, i förhandsgranskningens form (`Andringslista`), och besluten i
 * foten. Utfallet står i listans statusrad och är kvar efter en omladdning.
 *
 * Att godkänna skriver i kundens riktiga kunskapsbas, och backenden läser inte
 * `is_test` på de vägarna: under ett kundbesök är godkänn och avfärda avstängda med
 * skälet, som testchattens förslag. Läsrollen ser allt men avgör inget.
 *
 * Beteendet följer dagens `components/leads/AgentLarande.tsx`; formen är
 * verktygslådans och Twentys, som Uppgifter med sin panel.
 */
export function LarandeVy({ bas = "/dashboard" }: Readonly<{ bas?: string }>) {
  const { text, locale } = useLocale();
  const { products } = useDashboard();
  const smal = useSmal();
  const tal = useCallback((n: number) => n.toLocaleString(locale === "sv" ? "sv-SE" : "en-GB"), [locale]);
  // Godkänn skriver i kundens kunskapsbas: stängt för läsrollen och under ett kundbesök.
  const skriv = useSkrivratt("stangt");

  // ---- Adressen: vyn och det öppna förslaget -----------------------------------------------
  const params = useSearchParams();
  const adressensVy = params?.get("vy");
  const [vy, setVyState] = useState<Vy>(adressensVy === "historik" || adressensVy === "domar" ? adressensVy : "vantar");
  const setVy = (v: Vy) => {
    setVyState(v);
    sattParam("vy", v === "vantar" ? null : v);
  };
  // Det öppna förslaget hålls i vyn och skrivs till adressen, som Ärendens öppna ärende: en länk
  // hit (`?forslag=<id>`) öppnar det, och en omladdning landar rätt.
  const adressensForslag = params?.get("forslag") ?? null;
  const [valdId, setValdId] = useState<string | null>(adressensForslag);
  useEffect(() => setValdId(adressensForslag), [adressensForslag]);
  const sattPanel = useCallback((id: string | null) => {
    setValdId(id);
    sattParam("forslag", id);
  }, []);
  const [agent, setAgent] = useState<Agentval>("alla");

  // ---- Listorna ----------------------------------------------------------------------------
  const [vantar, setVantar] = useState<Forslag[] | null>(null);
  const [fel, setFel] = useState<unknown>(null);
  const [avgjorda, setAvgjorda] = useState<Forslag[] | null>(null);
  const [historikfel, setHistorikfel] = useState<unknown>(null);
  const [domar, setDomar] = useState<Dom[] | null>(null);
  const nr = useRef(0);

  /**
   * Läser alla tre listorna och sätter dem tillsammans (så att ett förslag aldrig står
   * i ingen av dem mellan två svar). Svarar med det som lästes, också när en senare
   * hämtning hunnit före, så att beslutet kan pröva förslagets läge på färsk data.
   */
  const hamta = useCallback(async (): Promise<{ vantar: Forslag[] | null; avgjorda: Forslag[] | null }> => {
    const mitt = ++nr.current;
    const [ny, avgj, dom] = await Promise.allSettled([
      hamtaForslag("ny"),
      Promise.all([hamtaForslag("godkand"), hamtaForslag("avfard")]).then(([g, a]) => historik(g, a)),
      arendeAnrop<{ feedback?: Dom[] }>("/agent/feedback")
    ]);
    if (mitt === nr.current) {
      if (ny.status === "fulfilled") {
        setVantar(oftastForst(ny.value));
        setFel(null);
      } else setFel(laddningsfel(ny.reason));
      if (avgj.status === "fulfilled") {
        setAvgjorda(avgj.value);
        setHistorikfel(null);
      } else setHistorikfel(laddningsfel(avgj.reason));
      // Domarna är en läsvy: ett hämtningsfel döljs och listan blir tom, som i dag (OV-086).
      setDomar(dom.status === "fulfilled" ? (dom.value?.feedback ?? []) : []);
    }
    return { vantar: ny.status === "fulfilled" ? ny.value : null, avgjorda: avgj.status === "fulfilled" ? avgj.value : null };
  }, []);
  useEffect(() => {
    void hamta();
  }, [hamta]);

  // ---- Beskeden ----------------------------------------------------------------------------
  // Utfallet sparas per arbetsyta och rot; `visaBesked` visar ett besked utan att spara det.
  const [besked, setBesked, visaBesked] = useSparatBesked<Besked>("snajp.crm.larande.besked", bas);

  // ---- Beslutet ----------------------------------------------------------------------------
  // Spärren är synkron (ref): två snabba klick, eller ett klick medan ett annat beslut sparas,
  // når aldrig backenden två gånger. Backenden godkänner dessutom bara ett väntande förslag.
  const [arbetar, setArbetar] = useState<{ id: string; handling: Handling } | null>(null);
  const arbetarRef = useRef(false);
  const valdRef = useRef(valdId);
  valdRef.current = valdId;
  const [panelbesked, setPanelbesked] = useState<Panelbesked | null>(null);
  useEffect(() => setPanelbesked(null), [valdId]);
  // Panelen stängs bara om det är samma förslag som fortfarande står öppet.
  const stangOm = (id: string) => {
    if (valdRef.current === id) sattPanel(null);
  };

  async function avgor(f: Forslag, handling: Handling, egenText?: string) {
    if (arbetarRef.current || !skriv.far || !kanAvgoras(f)) return;
    arbetarRef.current = true;
    setArbetar({ id: f.id, handling });
    setPanelbesked(null);
    try {
      // Läs om förslagets läge först: två flikar, eller ett svar som tappades, ska inte ge ett andra beslut.
      const fore = await hamta();
      if (!fore.vantar) {
        setPanelbesked({
          text: { sv: "Kunde inte läsa om förslaget, så inget beslut skickades. Försök igen.", en: "Could not reload the suggestion, so no decision was sent. Try again." },
          ton: "fel"
        });
        return;
      }
      const lage = forslagslage(f.id, fore.vantar, fore.avgjorda ?? []);
      if (lage === "godkand" || lage === "avfard") {
        // Panelen visar nu beslutet (förslaget står i historiken), och säger varför inget skickades.
        setPanelbesked({ text: redanAvgjort(lage), ton: "info" });
        return;
      }
      if (lage === "okand") {
        // Inte längre bland de väntande: utan historiken vet vyn inte hur det avgjordes, men skickar inget.
        setPanelbesked({
          text: fore.avgjorda ? OKANT_FORSLAG : { sv: "Förslaget väntar inte längre på beslut, så inget skickades.", en: "The suggestion is no longer waiting for a decision, so nothing was sent." },
          ton: "fel"
        });
        return;
      }
      try {
        await arendeAnrop(`/agent/forslag/${encodeURIComponent(f.id)}/${handling}`, {
          method: "POST",
          ...(handling === "godkann" && egenText ? { body: JSON.stringify({ content: egenText }) } : {})
        });
      } catch (e) {
        // Läs om efter varje fel: godkännandet kan ha registrerats trots felet (svaret tappades på vägen).
        const efter = await hamta();
        const u = efter.vantar ? efterFel(f, handling, forslagslage(f.id, efter.vantar, efter.avgjorda ?? [])) : null;
        if (u) {
          // Ett godkänt förslag visar beslutet, med länken till kunskapsbasen under: där kontrolleras artikeln.
          setPanelbesked({ text: u.text, ton: u.ton });
          return;
        }
        // Proxyns och backendens egen mening (läsroll, finns inte) står efter vår, på läsarens språk.
        const orsak = e instanceof CrmFel ? ` ${text(e.text)}` : "";
        setPanelbesked({
          text:
            handling === "godkann"
              ? { sv: `Kunde inte godkänna förslaget.${orsak}`, en: `Could not approve the suggestion.${orsak}` }
              : { sv: `Kunde inte avfärda förslaget.${orsak}`, en: `Could not dismiss the suggestion.${orsak}` },
          ton: "fel"
        });
        return;
      }
      // Raden lämnar listan: fokus till nästa rad, panelen stängs och utfallet står överst i listan.
      const fokusVidare = grannfokus(document.querySelector(`[data-forslag="${CSS.escape(f.id)}"]`), "button[data-forslag]");
      setVantar((nu) => (nu ? nu.filter((x) => x.id !== f.id) : nu));
      const varOppen = valdRef.current === f.id;
      stangOm(f.id);
      setBesked({ text: beslutsutfall(f, handling), ton: "ok" });
      if (varOppen) fokusVidare();
      void hamta();
    } finally {
      arbetarRef.current = false;
      setArbetar(null);
    }
  }

  // ---- Det som visas -----------------------------------------------------------------------
  const alla = useMemo(() => [...(vantar ?? []), ...(avgjorda ?? [])], [vantar, avgjorda]);
  const vald = valdId ? (alla.find((f) => f.id === valdId) ?? null) : null;
  // `?forslag=` som inte står i någon av listorna (de 200 senaste av varje): sägs, och parametern rensas.
  // Bara när båda listorna är lästa; utan historiken kan förslaget stå där.
  useEffect(() => {
    if (!valdId || arbetarRef.current || vantar == null || avgjorda == null) return;
    if (alla.some((f) => f.id === valdId)) return;
    visaBesked({ text: OKANT_FORSLAG, ton: "varning" });
    sattPanel(null);
  }, [valdId, vantar, avgjorda, alla, visaBesked, sattPanel]);
  const rader = useMemo(() => filtrera(vy === "historik" ? (avgjorda ?? []) : (vantar ?? []), agent), [vy, vantar, avgjorda, agent]);
  const totalt = vy === "historik" ? (avgjorda?.length ?? 0) : (vantar?.length ?? 0);
  const laddar = vy === "domar" ? domar == null : vy === "historik" ? avgjorda == null && !historikfel : vantar == null;

  const titel = (f: Forslag) => {
    const d = delar(f);
    return (
      <span className="flex min-w-0 flex-col items-start">
        <button
          type="button"
          data-forslag={f.id}
          title={text({ sv: "Visa förslaget", en: "Show the suggestion" })}
          className="crm-uppgiftstitel max-w-full truncate text-left text-[0.875rem] font-semibold text-ink"
          onClick={() => sattPanel(f.id)}
        >
          {d.rubrik || text({ sv: "Utan rubrik", en: "Untitled" })}
        </button>
        {d.brodtext ? <span className="max-w-full truncate text-[0.8125rem] text-ink-muted">{d.brodtext.replace(/\s+/g, " ")}</span> : null}
      </span>
    );
  };
  const sort = (f: Forslag) => <Badge variant={f.kind === "kb_article" ? "blue" : f.kind === "marknadsinsikt" ? "yellow" : "neutral"} label={text(slagNamn(f.kind))} />;
  const agentcell = (f: Forslag) => <span className="truncate text-[0.875rem] text-ink2">{text(agentNamn(f.agent_type))}</span>;
  const beslut = (f: Forslag) => <Badge variant={f.status === "godkand" ? "green" : "neutral"} label={text(statusNamn(f.status))} />;
  const fragad = (f: Forslag) => (antalFragor(f) > 1 ? <span className="text-[0.875rem] text-ink2">{text(fragadText(antalFragor(f)))}</span> : null);
  const kom = (f: Forslag) => (f.created_at ? <Timestamp value={f.created_at} format="relative" /> : null);

  const kolumner = useMemo<TableColumn<Forslag>[]>(
    () => [
      { key: "title", header: <Kolumnrubrik ikon={Lightbulb}>{text({ sv: "Förslag", en: "Suggestion" })}</Kolumnrubrik>, width: proportional(1, { minWidth: 280 }), renderCell: titel },
      { key: "kind", header: <Kolumnrubrik ikon={Tag}>{text({ sv: "Sort", en: "Kind" })}</Kolumnrubrik>, width: pixel(170), renderCell: sort },
      ...(vy === "vantar" ? [{ key: "antal", header: <Kolumnrubrik ikon={MessageCircle}>{text({ sv: "Frågad", en: "Asked" })}</Kolumnrubrik>, width: pixel(130), renderCell: fragad }] : []),
      { key: "agent_type", header: <Kolumnrubrik ikon={Bot}>{text({ sv: "Agent", en: "Agent" })}</Kolumnrubrik>, width: pixel(150), renderCell: agentcell },
      ...(vy === "historik" ? [{ key: "status", header: <Kolumnrubrik ikon={Gavel}>{text({ sv: "Beslut", en: "Decision" })}</Kolumnrubrik>, width: pixel(130), renderCell: beslut }] : []),
      { key: "created_at", header: <Kolumnrubrik ikon={Clock}>{text({ sv: "Kom", en: "Arrived" })}</Kolumnrubrik>, width: pixel(170), renderCell: kom }
    ],
    // eslint-disable-next-line react-hooks/exhaustive-deps
    [text, locale, vy]
  );

  const domkolumner = useMemo<TableColumn<Dom>[]>(
    () => [
      {
        key: "verdict",
        header: <Kolumnrubrik ikon={Gavel}>{text({ sv: "Dom", en: "Verdict" })}</Kolumnrubrik>,
        width: pixel(120),
        renderCell: (r) => <Badge variant={r.verdict === "good" ? "green" : r.verdict === "bad" ? "red" : "yellow"} label={text(domNamn(r.verdict))} />
      },
      {
        key: "comment",
        header: <Kolumnrubrik ikon={MessageCircle}>{text({ sv: "Kommentar", en: "Comment" })}</Kolumnrubrik>,
        width: proportional(1, { minWidth: 220 }),
        renderCell: (r) => (r.comment ? <span className="truncate text-[0.875rem] text-ink" title={r.comment}>{r.comment}</span> : <span className="text-ink-muted">-</span>)
      },
      {
        key: "corrected_output",
        header: <Kolumnrubrik ikon={PenLine}>{text({ sv: "Rättad text", en: "Corrected text" })}</Kolumnrubrik>,
        width: proportional(1, { minWidth: 220 }),
        renderCell: (r) => (r.corrected_output ? <span className="truncate text-[0.875rem] text-ink2" title={r.corrected_output}>{r.corrected_output}</span> : <span className="text-ink-muted">-</span>)
      },
      { key: "created_at", header: <Kolumnrubrik ikon={Clock}>{text({ sv: "Datum", en: "Date" })}</Kolumnrubrik>, width: pixel(140), renderCell: (r) => (r.created_at ? <Timestamp value={r.created_at} format="relative" /> : null) }
    ],
    [text]
  );

  // ---- Tomlägen, med väg vidare ------------------------------------------------------------------
  const harSupport = products.includes("support");
  const valdAgent = text(agentNamn(agent));
  const tomt =
    vy === "domar" ? (
      <EmptyState
        icon={<Icon icon={Gavel} size="lg" color="secondary" />}
        title={text({ sv: "Inga domar ännu.", en: "No verdicts yet." })}
        description={text({ sv: "Domarna lämnas i testchatten, på agentens svar. De samlas här.", en: "Verdicts are given in the test chat, on the agent's replies. They are collected here." })}
        actions={harSupport ? <Button variant="secondary" label={text({ sv: "Till testchatten", en: "To the test chat" })} icon={<Icon icon={MessageCircle} size="sm" />} href={`${bas}/support/testchatt`} /> : undefined}
      />
    ) : agent !== "alla" && totalt > 0 ? (
      <EmptyState
        icon={<Icon icon={ListFilter} size="lg" color="secondary" />}
        title={text({ sv: `Inget från ${valdAgent} här`, en: `Nothing from ${valdAgent} here` })}
        actions={<Button variant="secondary" label={text({ sv: "Visa alla agenter", en: "Show all agents" })} onClick={() => setAgent("alla")} />}
      />
    ) : vy === "historik" ? (
      <EmptyState
        icon={<Icon icon={History} size="lg" color="secondary" />}
        title={text({ sv: "Inget är avgjort än", en: "Nothing has been decided yet" })}
        description={text({ sv: "Förslag du godkänner eller avfärdar hamnar här.", en: "Suggestions you approve or dismiss end up here." })}
      />
    ) : (
      <EmptyState
        icon={<Icon icon={CheckCheck} size="lg" color="secondary" />}
        title={text({ sv: "Inga förslag just nu", en: "No suggestions right now" })}
        description={text({
          sv: "När supportagenten inte hittar svaret i kunskapsbasen, eller Iris ser något nytt om målgruppen, kommer förslaget hit.",
          en: "When the support agent cannot find the answer in the knowledge base, or Iris notices something new about the target group, the suggestion comes here."
        })}
        actions={(avgjorda?.length ?? 0) > 0 ? <Button variant="secondary" label={text({ sv: "Visa historiken", en: "Show the history" })} icon={<Icon icon={History} size="sm" />} onClick={() => setVy("historik")} /> : undefined}
      />
    );

  const fot = (n: number, av: number) => (
    <div className="crm-raknefot" role="status">
      <span>
        <span className="crm-raknefot-etikett">{text({ sv: "Visar", en: "Showing" })}</span> <span className="crm-raknefot-tal">{tal(n)}</span>
        {av !== n ? (
          <>
            {" "}
            <span className="crm-raknefot-etikett">{text({ sv: "av", en: "of" })}</span> <span className="crm-raknefot-tal">{tal(av)}</span>
          </>
        ) : null}
      </span>
    </div>
  );

  // ---- Statusraden: utfallet av det senaste beslutet --------------------------------------------
  const statusrad = (
    <div role="status" aria-live="polite" className="empty:hidden">
      {besked ? (
        <div className="px-4 pt-3 sm:px-6">
          <Banner
            status={besked.ton === "fel" ? "error" : besked.ton === "varning" ? "warning" : "success"}
            container="card"
            title={text(besked.text)}
            endContent={<Button size="sm" variant="ghost" label={text({ sv: "Stäng", en: "Close" })} onClick={() => setBesked(null)} />}
          />
        </div>
      ) : null}
    </div>
  );

  const innehall = () => {
    if (vy === "domar") {
      const lista = domar ?? [];
      if (domar == null) return <Tabellskelett rader={5} kolumner={smal ? 2 : 4} markering={false} label={text({ sv: "Hämtar domarna", en: "Loading the verdicts" })} />;
      if (lista.length === 0) return <div className="py-12">{tomt}</div>;
      if (smal) {
        return (
          <>
            <ul className="flex flex-col px-4">
              {lista.map((r) => (
                <li key={r.id} className="crm-filrad flex flex-col gap-1.5 py-3">
                  <span className="flex flex-wrap items-center gap-2">
                    <Badge variant={r.verdict === "good" ? "green" : r.verdict === "bad" ? "red" : "yellow"} label={text(domNamn(r.verdict))} />
                    {r.created_at ? (
                      <span className="text-[0.8125rem] text-ink-muted">
                        <Timestamp value={r.created_at} format="relative" />
                      </span>
                    ) : null}
                  </span>
                  {r.comment ? <span className="text-[0.875rem] text-ink">{r.comment}</span> : null}
                  {r.corrected_output ? (
                    <span className="text-[0.8125rem] leading-5 text-ink2">
                      {text({ sv: "Rättad text:", en: "Corrected text:" })} {r.corrected_output}
                    </span>
                  ) : null}
                </li>
              ))}
            </ul>
            {fot(lista.length, lista.length)}
          </>
        );
      }
      return (
        <div className="crm-tabell crm-tabell-utan-val">
          <Table<Dom> data={lista} columns={domkolumner} idKey="id" density="balanced" dividers="rows" hasHover textOverflow="truncate" />
          {fot(lista.length, lista.length)}
        </div>
      );
    }
    if (vy === "historik" && historikfel && !avgjorda) {
      return (
        <div className="p-4 sm:p-6">
          <Felruta fel={historikfel} igen={<Button size="sm" label={text({ sv: "Försök igen", en: "Try again" })} onClick={() => void hamta()} />} />
        </div>
      );
    }
    if (laddar) return <Tabellskelett rader={6} kolumner={smal ? 2 : 4} markering={false} label={text({ sv: "Hämtar förslagen", en: "Loading the suggestions" })} />;
    if (rader.length === 0) return <div className="py-12">{tomt}</div>;
    if (smal) {
      return (
        <>
          <ul className="flex flex-col px-4">
            {rader.map((f) => (
              <li key={f.id} className="crm-filrad flex flex-col gap-1.5 py-3">
                {titel(f)}
                <span className="flex flex-wrap items-center gap-x-2 gap-y-1 text-[0.8125rem] text-ink-muted">
                  {sort(f)}
                  {vy === "historik" ? beslut(f) : fragad(f)}
                  <span>{text(agentNamn(f.agent_type))}</span>
                  {f.created_at ? (
                    <span>
                      <Timestamp value={f.created_at} format="relative" />
                    </span>
                  ) : null}
                </span>
              </li>
            ))}
          </ul>
          {fot(rader.length, totalt)}
        </>
      );
    }
    return (
      <div className="crm-tabell crm-tabell-utan-val">
        <Table<Forslag> data={rader} columns={kolumner} idKey="id" density="balanced" dividers="rows" hasHover textOverflow="truncate" />
        {fot(rader.length, totalt)}
      </div>
    );
  };

  const vyer: { v: Vy; namn: string; antal?: string }[] = [
    { v: "vantar", namn: text(VYNAMN.vantar), antal: vantar ? tal(vantar.length) : undefined },
    { v: "historik", namn: text(VYNAMN.historik), antal: avgjorda ? tal(avgjorda.length) : undefined },
    { v: "domar", namn: text(VYNAMN.domar), antal: domar ? tal(domar.length) : undefined }
  ];
  const agentval: { value: Agentval; label: string }[] = [
    { value: "alla", label: text({ sv: "Alla agenter", en: "All agents" }) },
    { value: "support", label: text(agentNamn("support")) },
    { value: "leads", label: text(agentNamn("leads")) }
  ];

  const ejAktiverad = arEjAktiverad(fel) && !vantar;

  // Lärande står utanför menyn (som i dag), så ingen post i sidofältet är markerad här. Vägen
  // tillbaka står i sidhuvudet, som körningens "Alla körningar": till supportöversikten, där
  // luckorna länkar hit, och utan Support till översikten.
  const tillbaka = harSupport ? (
    <Button variant="ghost" label={text({ sv: "Support-översikt", en: "Support overview" })} icon={<Icon icon={ArrowLeft} size="sm" />} isIconOnly={smal} tooltip={smal ? text({ sv: "Support-översikt", en: "Support overview" }) : undefined} href={`${bas}/support`} />
  ) : (
    <Button variant="ghost" label={text({ sv: "Översikt", en: "Overview" })} icon={<Icon icon={ArrowLeft} size="sm" />} isIconOnly={smal} tooltip={smal ? text({ sv: "Översikt", en: "Overview" }) : undefined} href={`${bas}/oversikt`} />
  );

  return (
    <Sida
      objekt="larande"
      rubrik={text({ sv: "Lärande", en: "Learning" })}
      antal={vantar ? tal(vantar.length) : undefined}
      atgarder={tillbaka}
      vyrad={
        ejAktiverad || (fel && !vantar) ? undefined : smal ? (
          <Selector
            label={text({ sv: "Vy", en: "View" })}
            isLabelHidden
            variant="secondary"
            size="md"
            value={vy}
            onChange={(x) => x && setVy(x as Vy)}
            options={vyer.map((x) => ({ value: x.v, label: x.antal ? `${x.namn}  ${x.antal}` : x.namn }))}
          />
        ) : (
          <Vyval value={vy} onChange={setVy} label={text({ sv: "Vy", en: "View" })} val={vyer} />
        )
      }
      vyradHoger={
        ejAktiverad || (fel && !vantar) || vy === "domar" ? undefined : (
          <Selector
            label={text({ sv: "Filtrera på agent", en: "Filter by agent" })}
            isLabelHidden
            variant={agent === "alla" ? "ghost" : "secondary"}
            size="md"
            startIcon={ListFilter}
            value={agent}
            onChange={(x) => x && setAgent(x as Agentval)}
            options={agentval}
          />
        )
      }
    >
      {ejAktiverad ? (
        <div className="p-4 sm:p-6">
          <ArbetsytanAktiveras yta={text({ sv: "Lärande", en: "Learning" })} />
        </div>
      ) : fel && !vantar ? (
        <div className="p-4 sm:p-6">
          <Felruta fel={fel} igen={<Button size="sm" label={text({ sv: "Försök igen", en: "Try again" })} onClick={() => void hamta()} />} />
        </div>
      ) : (
        <>
          {statusrad}
          {innehall()}
        </>
      )}

      <ForslagPanel forslag={vald} bas={bas} arbetar={arbetar} besked={panelbesked} stang={() => sattPanel(null)} avgor={(f, h, t) => void avgor(f, h, t)} />
    </Sida>
  );
}

// ---------------------------------------------------------------------------
// Förslagets panel
// ---------------------------------------------------------------------------

const ETIKETT_BRED = { position: "start" as const, width: 150 };
const ETIKETT_SMAL = { position: "start" as const, width: 128 };

/** En rubrik för ett block i panelen, i samma form som MetadataListans. */
function Blockrubrik({ children }: Readonly<{ children: React.ReactNode }>) {
  return (
    <Text as="h3" weight="semibold">
      {children}
    </Text>
  );
}

/**
 * Förslagets panel: samma form som uppgiftens (DESIGN-CRM.md § Postens panel), en
 * Drawer från höger med förslaget, det som ändras när det godkänns och besluten i
 * foten. Artikelns text går att ändra före godkännandet: agenten vet inte det
 * kunskapsbasen saknar. Ett förslag som redan är avgjort visar vad som hände, och
 * inga knappar.
 */
function ForslagPanel({
  forslag,
  bas,
  arbetar,
  besked,
  stang,
  avgor
}: Readonly<{
  forslag: Forslag | null;
  bas: string;
  /** Beslutet som sparas just nu, i det här förslaget eller ett annat. */
  arbetar: { id: string; handling: Handling } | null;
  besked: Panelbesked | null;
  stang: () => void;
  avgor: (f: Forslag, handling: Handling, egenText?: string) => void;
}>) {
  const { text } = useLocale();
  const smal = useSmal();
  const skriv = useSkrivratt("stangt");
  const ETIKETT = smal ? ETIKETT_SMAL : ETIKETT_BRED;
  const d = forslag ? delar(forslag) : null;
  const a = forslag ? andring(forslag) : null;
  const vantar = forslag ? kanAvgoras(forslag) : false;
  const upptagen = arbetar != null && arbetar.id === forslag?.id;
  // Medarbetarens text hör till ett förslag: ett annat förslag börjar på sin egen.
  const [egen, setEgen] = useState<{ id: string; text: string } | null>(null);
  const artikeltext = egen && egen.id === forslag?.id ? egen.text : (a?.text ?? "");
  const redigerbar = vantar && a != null && skriv.far;
  const textfel = !redigerbar
    ? null
    : !artikeltext.trim()
      ? text({ sv: "Skriv svaret först.", en: "Write the answer first." })
      : kvarAttFyllaI(artikeltext)
        ? text({ sv: "Fyll i det som står inom hakparentes först.", en: "Fill in the parts in square brackets first." })
        : null;
  // Medan ett annat förslag sparas är knapparna här avstängda, med skälet: inga knappar som tyst inte gör något.
  const annatSparas = arbetar != null && !upptagen;
  const vantaSkal = annatSparas ? text({ sv: "Ett annat beslut sparas. Vänta tills det är klart.", en: "Another decision is being saved. Wait until it is done." }) : null;
  const banner = (b: Panelbesked) => (
    <Banner status={b.ton === "fel" ? "error" : b.ton === "varning" ? "warning" : b.ton === "info" ? "info" : "success"} container="card" title={text(b.text)} />
  );
  const ikon = (i: typeof Tag) => <Icon icon={i} size="sm" color="inherit" />;
  const fack = a ? text(fackNamn(a.kategori)) : "";

  return (
    <Drawer isOpen={forslag != null} onOpenChange={(o) => !o && !upptagen && stang()} label={d?.rubrik ?? text({ sv: "Förslaget", en: "The suggestion" })} width={520} hasScrim={false}>
      <Layout
        header={
          <DrawerHeader
            hasDivider={false}
            startContent={<Objektikon objekt="larande" storlek={32} />}
            title={<span className="crm-postnamn">{d?.rubrik || text({ sv: "Utan rubrik", en: "Untitled" })}</span>}
            subtitle={
              forslag ? (
                <span className="mt-1 inline-flex flex-wrap items-center gap-2">
                  <Badge variant={forslag.kind === "kb_article" ? "blue" : forslag.kind === "marknadsinsikt" ? "yellow" : "neutral"} label={text(slagNamn(forslag.kind))} />
                  {vantar ? null : <Badge variant={forslag.status === "godkand" ? "green" : "neutral"} label={text(statusNamn(forslag.status))} />}
                </span>
              ) : undefined
            }
            onOpenChange={(o) => !o && !upptagen && stang()}
          />
        }
        content={
          <LayoutContent padding={0}>
            <div data-autofocus tabIndex={-1} className="crm-autofokus">
              {forslag && d ? (
                <div className="crm-panelinnehall border-t border-ink/[0.08] px-5 pb-6 pt-5">
                  <div className="flex flex-col gap-6">
                    {/* Ett avgjort förslag har ingen fot: beskedet (redan avgjort, registrerat trots felet) står överst. */}
                    <div role="status" aria-live="polite" className="empty:hidden">
                      {besked && !vantar ? banner(besked) : null}
                    </div>
                    <MetadataList title={text({ sv: "Förslag", en: "Suggestion" })} label={ETIKETT}>
                      <MetadataListItem label={text({ sv: "Från", en: "From" })} icon={ikon(Bot)}>
                        {text(agentNamn(forslag.agent_type))}
                      </MetadataListItem>
                      <MetadataListItem label={text({ sv: "Kom", en: "Arrived" })} icon={ikon(Clock)}>
                        {forslag.created_at ? <Timestamp value={forslag.created_at} format="relative" /> : <span className="text-ink-muted">-</span>}
                      </MetadataListItem>
                      {d.kategori ? (
                        <MetadataListItem label={text({ sv: "Fack", en: "Category" })} icon={ikon(Tag)}>
                          {text(fackNamn(d.kategori))}
                        </MetadataListItem>
                      ) : null}
                    </MetadataList>

                    {!d.kand ? (
                      <p className="text-[0.875rem] text-ink-muted">
                        {text({ sv: "Vyn känner inte igen den här sortens förslag, så innehållet visas inte.", en: "The view does not recognise this kind of suggestion, so its content is not shown." })}
                      </p>
                    ) : forslag.kind === "marknadsinsikt" ? (
                      <section className="flex flex-col gap-2.5">
                        <Blockrubrik>{text({ sv: "Det Iris såg", en: "What Iris noticed" })}</Blockrubrik>
                        {d.brodtext ? (
                          <p className="crm-kallkort whitespace-pre-wrap break-words rounded-[12px] px-3.5 py-3 text-[0.875rem] leading-6 text-ink">{d.brodtext}</p>
                        ) : null}
                        {d.belagg.length ? (
                          <ul className="flex flex-col gap-1.5" aria-label={text({ sv: "Belägg", en: "Evidence" })}>
                            {d.belagg.map((b, i) => (
                              <li key={i} className="border-l-2 border-ink/15 pl-3 text-[0.8125rem] leading-5 text-ink-muted">
                                ”{b}”
                              </li>
                            ))}
                          </ul>
                        ) : null}
                      </section>
                    ) : null}

                    {/* Det som ändras: förhandsgranskningens form, bara för ett förslag som väntar. */}
                    {vantar && d.kand ? (
                      <section className="flex flex-col gap-2.5">
                        <Blockrubrik>{text({ sv: "Det här ändras när du godkänner", en: "This changes when you approve" })}</Blockrubrik>
                        {a && redigerbar ? (
                          <>
                            <Text color="secondary">
                              {text({
                                sv: `En ny artikel i kunskapsbasen, i facket ${fack}. Supportagenten använder den från nästa svar.`,
                                en: `A new article in the knowledge base, in the category ${fack}. The support agent uses it from the next reply.`
                              })}
                            </Text>
                            <TextArea
                              label={a.rubrik}
                              description={text({ sv: "Kontrollera uppgifterna. Du kan ändra texten.", en: "Check the facts. You can edit the text." })}
                              value={artikeltext}
                              onChange={(v) => setEgen({ id: forslag.id, text: v })}
                              rows={8}
                              maxLength={8000}
                              width="100%"
                              isDisabled={upptagen}
                              status={textfel ? { type: "warning", message: textfel } : undefined}
                            />
                          </>
                        ) : a ? (
                          <Andringslista
                            enSpalt
                            efterEtikett={a.rubrik}
                            andringar={[
                              {
                                typ: "lagg_till",
                                ny: a.text || text({ sv: "(utan text)", en: "(no text)" }),
                                skal: text({
                                  sv: `En ny artikel i kunskapsbasen, i facket ${fack}. Supportagenten använder den från nästa svar.`,
                                  en: `A new article in the knowledge base, in the category ${fack}. The support agent uses it from the next reply.`
                                })
                              }
                            ]}
                          />
                        ) : (
                          <Text color="secondary">
                            {text({
                              sv: "Ingenting ändras av sig självt. Förslaget markeras som godkänt, och målgruppen ändrar ni själva i Inställningar, Iris, med insikten som underlag.",
                              en: "Nothing changes on its own. The suggestion is marked as approved, and you change the target group yourselves in Settings, Iris, with the insight as input."
                            })}
                          </Text>
                        )}
                      </section>
                    ) : null}

                    {!vantar ? (
                      <section className="flex flex-col gap-2">
                        <Blockrubrik>{text({ sv: "Beslutet", en: "The decision" })}</Blockrubrik>
                        {/* Vyn vet att förslaget godkändes, inte att artikeln skapades (statusen sätts före artikeln). */}
                        <Text color="secondary">{text(beslutstext(forslag))}</Text>
                      </section>
                    ) : null}

                    {d.kand && (forslag.kind === "kb_article" ? forslag.status === "godkand" : forslag.kind === "marknadsinsikt") ? (
                      <div>
                        <Button
                          size="sm"
                          variant="ghost"
                          label={forslag.kind === "kb_article" ? text({ sv: "Till kunskapsbasen", en: "To the knowledge base" }) : text({ sv: "Till inställningarna för Iris", en: "To the Iris settings" })}
                          icon={<Icon icon={forslag.kind === "kb_article" ? BookOpen : ArrowRight} size="sm" />}
                          href={sektionsvag(bas, forslag.kind === "kb_article" ? "kunskapsbas" : "iris")}
                        />
                      </div>
                    ) : null}
                  </div>
                </div>
              ) : null}
            </div>
          </LayoutContent>
        }
        footer={
          forslag && vantar ? (
            <LayoutFooter>
              <div className="flex flex-col gap-3">
                <div role="status" aria-live="polite" className="empty:hidden">
                  {besked && vantar ? banner(besked) : null}
                </div>
                {/* Läsrollen och kundbesöket: skälet står vid knapparna, inte bara i tipset. */}
                {!skriv.far && skriv.skal ? (
                  <Text type="supporting" color="secondary">
                    {skriv.skal}
                  </Text>
                ) : null}
                {/* Två knappar i bredd ryms inte i panelen på telefon: de bryts, och står kvar i full längd. */}
                <HStack gap={2} justify="end" vAlign="center" wrap="wrap">
                  <Button
                    label={text({ sv: "Avfärda", en: "Dismiss" })}
                    variant="ghost"
                    icon={<Icon icon={X} size="sm" />}
                    isLoading={upptagen && arbetar?.handling === "avfard"}
                    isDisabled={!skriv.far || annatSparas || (upptagen && arbetar?.handling !== "avfard")}
                    tooltip={skriv.skal ?? vantaSkal ?? text({ sv: "Förslaget lämnar listan. Inget ändras i kunskapsbasen.", en: "The suggestion leaves the list. Nothing changes in the knowledge base." })}
                    onClick={() => avgor(forslag, "avfard")}
                  />
                  <Button
                    label={forslag.kind === "kb_article" ? text({ sv: "Godkänn och skapa artikeln", en: "Approve and create the article" }) : text({ sv: "Godkänn", en: "Approve" })}
                    variant="primary"
                    icon={<Icon icon={Check} size="sm" />}
                    isLoading={upptagen && arbetar?.handling === "godkann"}
                    isDisabled={!skriv.far || annatSparas || textfel != null || (upptagen && arbetar?.handling !== "godkann")}
                    tooltip={skriv.skal ?? vantaSkal ?? textfel ?? undefined}
                    onClick={() => avgor(forslag, "godkann", redigerbar && artikeltext !== a?.text ? artikeltext.trim() : undefined)}
                  />
                </HStack>
              </div>
            </LayoutFooter>
          ) : undefined
        }
      />
    </Drawer>
  );
}
