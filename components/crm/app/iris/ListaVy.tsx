"use client";

import { useCallback, useDeferredValue, useEffect, useMemo, useRef, useState } from "react";
import { useSearchParams } from "next/navigation";
import { ArrowLeft, Building2, Download, FilePen, Link2, ListFilter, MessageSquareText, Phone, RefreshCw, Route, SearchX, ShieldCheck, UserRound } from "lucide-react";
import { Avatar } from "@astryxdesign/core/Avatar";
import { Badge } from "@astryxdesign/core/Badge";
import { Banner } from "@astryxdesign/core/Banner";
import { Button } from "@astryxdesign/core/Button";
import { DropdownMenu, type DropdownMenuOption } from "@astryxdesign/core/DropdownMenu";
import { EmptyState } from "@astryxdesign/core/EmptyState";
import { Icon } from "@astryxdesign/core/Icon";
import { List, ListItem } from "@astryxdesign/core/List";
import { Pagination } from "@astryxdesign/core/Pagination";
import { ProgressBar } from "@astryxdesign/core/ProgressBar";
import { Selector } from "@astryxdesign/core/Selector";
import { Table, TableSelectionToolbar, pixel, proportional, useTableSelection, useTableSelectionState, type TableColumn } from "@astryxdesign/core/Table";
import { TextInput } from "@astryxdesign/core/TextInput";
import { useToast } from "@astryxdesign/core/Toast";
import { SIDSTORLEK, useSida, useSidaFor } from "@/components/leads/sidindelning";
import { Bekraftelse } from "@/components/crm/app/iris/Bekraftelse";
import { LeadPanel } from "@/components/crm/app/iris/LeadPanel";
import { Sparrad } from "@/components/crm/app/iris/Kontaktspar";
import { Kolumnrubrik, Lankpiller, Postchip, Prick, Tabellskelett, Vyval, tonFor, tonklass, useMedel, useSkrivratt, useSmal, utanBolagsform } from "@/components/crm/app/kit";
import { Felruta, Sida } from "@/components/crm/app/Sida";
import { useDashboard } from "@/components/dashboard/DashboardContext";
import { EXPORT_SKAL, useTestlageratt } from "@/components/crm/app/testlage/ratt";
import { CrmFel } from "@/lib/crm/api";
import { LEADS_UPPDATERADE, PANELENS_KALLA, meddelaLeadsUppdaterade } from "@/lib/crm/iris/anrop";
import { UTAN_UTKAST, UTKASTTON, utkastText, type Lead } from "@/lib/crm/iris/lead";
import { utkastSkal } from "@/lib/leads/utkast";
import {
  AVTALSFACK,
  INGET_FILTER,
  KONTAKTVAG_ETIKETT,
  BEDOMDA_NIVAER,
  LANNAMN,
  NIVAETIKETT,
  avtalsfack,
  arWebbpoolsrad,
  bedomningSynlig,
  byggListCsv,
  datumText,
  hamtaLista,
  idagISO,
  kallText,
  klockslag,
  kontaktniva,
  kontaktvag,
  laddaNer,
  pagar,
  radensLead,
  signaltext,
  startaListutkast,
  startaOmprova,
  synligaRader,
  type Kontaktvag,
  type Lista,
  type Listrad,
  type Processering,
  type Radfilter,
  type Radsortering
} from "@/lib/crm/iris/listor";
import { useLocale, type Locale, type Localized } from "@/lib/i18n";
import { taligHamtning } from "@/lib/leads/pollning";

/** Källan vyn sänder med när den själv ändrat leads: den har redan läst om. */
const VYNS_KALLA = "crm-iris-lista";

const felText = (e: unknown, text: (v: Localized) => string) =>
  e instanceof CrmFel ? text(e.text) : text({ sv: "Något gick fel. Försök igen.", en: "Something went wrong. Try again." });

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
 * En lista (steg 4.9, LR-124 till LR-129, LR-134, LK-113 till LK-115):
 * `/dashboard/leads/listor/<id>`, byggd som Iris leads. Kontaktvägen är vyerna, sök,
 * filter och sortering står till höger, och varje bolag öppnas som ett lead i
 * panelen (`?lead=`); saknar raden ett lead skapas det först, och raden stannar
 * i listan (LR-126).
 *
 * Skapa utkast och Processa om gäller de markerade, annars alla som syns.
 * Förloppet står kvar på listan (`processering`) och hämtas om var fjärde
 * sekund medan det pågår, och ett varv som faller tålts (LR-135).
 *
 * Webbplatsbedömningen (nivå, län, webbpoolens skäl) visas, filtreras och
 * sorteras bara när svaret bär den; CSV-filen bär den aldrig.
 */
export function ListaVy({ id, bas = "/dashboard" }: Readonly<{ id: string; bas?: string }>) {
  const { text, locale } = useLocale();
  const smal = useSmal();
  const medel = useMedel();
  const params = useSearchParams();
  const visa = useToast();
  const { isDemo, vy: dashboardvy, impersonation } = useDashboard();
  const demo = isDemo || dashboardvy === "demo";
  const sprak = locale === "sv" ? "sv-SE" : "en-GB";
  const tal = useCallback((n: number) => n.toLocaleString(sprak), [sprak]);
  // Skapa utkast skapar leads ur listans rader (i listans härkomst, inte som test), och Processa om
  // skriver fynden på raderna: båda ändrar kundens riktiga data och är stängda under kundbesök.
  const skriv = useSkrivratt();
  const exportratt = useTestlageratt(EXPORT_SKAL);
  const listvag = `${bas}/leads/listor`;

  // ---- Hämtning -------------------------------------------------------------------------
  const [lista, setLista] = useState<Lista | null>(null);
  const [items, setItems] = useState<Listrad[] | null>(null);
  const [fel, setFel] = useState<unknown>(null);
  const nr = useRef(0);
  const hamta = useCallback(async () => {
    const mitt = ++nr.current;
    try {
      const svar = await hamtaLista(id);
      if (mitt !== nr.current) return;
      setLista(svar.list ?? null);
      setItems(svar.items ?? []);
      setFel(null);
    } catch (e) {
      if (mitt === nr.current) setFel(e);
    }
  }, [id]);
  useEffect(() => {
    void hamta();
  }, [hamta]);

  const p = lista?.processering ?? null;
  const igang = pagar(p);
  const [pollfel, setPollfel] = useState<unknown>(null);
  // Pollningen tar samma nummer som `hamta`: ett svar som en senare hämtning hunnit förbi kastas, och
  // ett varv som inte svarat än hoppas över i stället för att ställa en ny fråga bredvid.
  useEffect(() => {
    if (!igang) return;
    const tyst = taligHamtning(() => hamtaLista(id));
    let vantar = false;
    const t = window.setInterval(() => {
      if (document.hidden || vantar) return;
      vantar = true;
      const mitt = ++nr.current;
      tyst()
        .then(
          (svar) => {
            if (!svar || mitt !== nr.current) return;
            setLista(svar.list ?? null);
            setItems(svar.items ?? []);
            setPollfel(null);
          },
          (e) => {
            if (mitt === nr.current) setPollfel(e);
          }
        )
        .finally(() => {
          vantar = false;
        });
    }, 4000);
    return () => window.clearInterval(t);
  }, [igang, id]);
  useEffect(() => {
    const om = (e: Event) => {
      if ((e as CustomEvent).detail !== VYNS_KALLA) void hamta();
    };
    window.addEventListener(LEADS_UPPDATERADE, om);
    return () => window.removeEventListener(LEADS_UPPDATERADE, om);
  }, [hamta]);

  // ---- Urval -------------------------------------------------------------------------------
  const rader = useMemo(() => items ?? [], [items]);
  const synlig = useMemo(() => bedomningSynlig(rader), [rader]);
  const harAvtal = rader.some((r) => r.avtalsslut);
  const [filter, setFilter] = useState<Radfilter>(INGET_FILTER);
  const [sortering, setSortering] = useState<Radsortering | null>(null);
  const aktivSortering: Radsortering = sortering ?? (synlig ? "niva" : harAvtal ? "avtal" : "kontakt");
  const [sok, setSok] = useState("");
  const sokord = useDeferredValue(sok);
  const idag = idagISO();
  const urval = useMemo(() => synligaRader(rader, filter, aktivSortering, sokord, synlig, idag), [rader, filter, aktivSortering, sokord, synlig, idag]);
  const lanen = useMemo(() => (synlig ? [...new Set(rader.map((r) => r.lan).filter((l): l is string => Boolean(l)))].sort() : []), [rader, synlig]);
  const nivaer = useMemo(() => (synlig ? BEDOMDA_NIVAER.filter((n) => rader.some((r) => r.webbniva === n)) : []), [rader, synlig]);
  const antalVag = (v: "alla" | Kontaktvag) => (v === "alla" ? rader.length : rader.filter((r) => kontaktvag(r) === v).length);

  // En CRM-kundlista prospekteras aldrig (LK-107): inga utkast, ingen panel. Demon kör ingenting.
  const atgarder = Boolean(lista) && lista?.kalla !== "crm" && !demo;

  // ---- Markering --------------------------------------------------------------------------
  const [valda, setValda] = useState<Set<string>>(new Set());
  useEffect(() => setValda(new Set()), [filter, sokord, aktivSortering]);
  const { selectionConfig, selectionState } = useTableSelectionState<Listrad>({ data: urval, idKey: "id", selectedKeys: valda, setSelectedKeys: setValda });
  const markering = useTableSelection<Listrad>({ ...selectionConfig, getRowLabel: (r) => r.company_name });
  const valt = urval.filter((r) => valda.has(r.id));
  const mal = valt.length ? valt : urval;

  // ---- Sidindelning och panelen ----------------------------------------------------------
  const sidor = useSida(urval.length, `${JSON.stringify(filter)}|${sokord}|${aktivSortering}`);
  const sidansRader = useMemo(() => urval.slice(sidor.fran, sidor.till), [urval, sidor.fran, sidor.till]);
  const adressensLead = params?.get("lead") ?? null;
  const [leadId, setLeadId] = useState<string | null>(adressensLead);
  const [leadrad, setLeadrad] = useState<Lead | null>(null);
  useEffect(() => setLeadId(adressensLead), [adressensLead]);
  const prospektIds = useMemo(() => urval.map((r) => r.prospect_id ?? r.id), [urval]);
  useSidaFor(leadId, prospektIds, sidor.setSida);
  const oppnaLead = useCallback((pid: string | null, rad: Lead | null = null) => {
    setLeadId(pid);
    setLeadrad(rad);
    skrivAdress({ lead: pid });
  }, []);

  const [oppnar, setOppnar] = useState<string | null>(null);
  const [besked, setBesked] = useState<{ text: string; fel: boolean } | null>(null);
  const [statusbesked, setStatusbesked] = useState("");
  const sag = (t: string, arFel = false) => {
    setBesked({ text: t, fel: arFel });
    setStatusbesked(t);
  };
  // När Processa om eller Skapa utkast tar slut (klart, stannat eller avbrutet) sägs utfallet upp i
  // statusregionen, som finns hela tiden; kortet ovanför listan står kvar med samma rad.
  const varIgang = useRef(false);
  useEffect(() => {
    if (varIgang.current && !igang && p) setStatusbesked(forloppRad(p, text, locale).rad);
    varIgang.current = igang;
  }, [igang, p, text, locale]);

  /**
   * En rad utan lead går inte att öppna när den som tittar inte får skriva: att öppna den skapar leadet
   * (POST .../prospekt), och skrivningen är stängd under kundbesök och i läsrollen. Skälet står vid raden.
   */
  const stangdRad = (r: Listrad) => atgarder && !r.prospect_id && !skriv.far;
  const stangdKort = impersonation
    ? text({ sv: "Låst under kundbesök", en: "Locked during a visit" })
    : text({ sv: "Inget lead än, läsbehörighet", en: "No lead yet, read access" });
  const stangdSkal = impersonation
    ? text({ sv: "Bolaget har inget lead än. Att öppna det skapar leadet, och under ett kundbesök ändras ingenting i kundens riktiga uppgifter.", en: "The company has no lead yet. Opening it creates the lead, and nothing in the customer's real records changes during a customer visit." })
    : (skriv.skal ?? stangdKort);

  /** Bolaget öppnas som lead. Saknar raden ett skapas det först (idempotent), och raden stannar i listan (LR-126). */
  async function oppnaRad(rad: Listrad) {
    if (!atgarder) return;
    if (rad.prospect_id) {
      oppnaLead(rad.prospect_id);
      return;
    }
    if (!skriv.far) {
      sag(skriv.skal ?? text({ sv: "Bolaget kunde inte öppnas.", en: "The company could not be opened." }), true);
      return;
    }
    setOppnar(rad.id);
    try {
      const svar = await radensLead(id, rad.id);
      if (!svar.prospect?.id) throw new Error("prospekt");
      oppnaLead(svar.prospect.id, svar.prospect);
      void hamta();
    } catch (e) {
      sag(e instanceof CrmFel ? text(e.text) : text({ sv: "Bolaget kunde inte öppnas.", en: "The company could not be opened." }), true);
    } finally {
      setOppnar(null);
    }
  }

  // ---- Skapa utkast och Processa om (LR-127) -------------------------------------------
  const [startar, setStartar] = useState<"processa" | "utkast" | null>(null);
  const [bekrafta, setBekrafta] = useState<Listrad[] | null>(null);
  async function starta(typ: "processa" | "utkast", rader_: Listrad[]) {
    const ids = rader_.map((r) => r.id);
    if (!ids.length || startar || igang || !skriv.far) return;
    setStartar(typ);
    setBesked(null);
    try {
      if (typ === "utkast") await startaListutkast(id, ids);
      else await startaOmprova(id, ids);
      setValda(new Set());
      setBekrafta(null);
      await hamta();
      meddelaLeadsUppdaterade(VYNS_KALLA);
      const t =
        typ === "utkast"
          ? ids.length === 1
            ? text({ sv: "Iris skriver ett utkast för 1 bolag. Förloppet står här ovanför listan.", en: "Iris is writing a draft for 1 company. The progress shows above the list." })
            : text({ sv: `Iris skriver utkast för ${tal(ids.length)} bolag. Förloppet står här ovanför listan.`, en: `Iris is writing drafts for ${tal(ids.length)} companies. The progress shows above the list.` })
          : ids.length === 1
            ? text({ sv: "Kontaktuppgifterna söks på nytt för 1 bolag.", en: "Contact details are searched again for 1 company." })
            : text({ sv: `Kontaktuppgifterna söks på nytt för ${tal(ids.length)} bolag.`, en: `Contact details are searched again for ${tal(ids.length)} companies.` });
      setStatusbesked(t);
      visa({ body: t, uniqueID: "iris-lista" });
    } catch (e) {
      setBekrafta(null);
      sag(felText(e, text), true);
    } finally {
      setStartar(null);
    }
  }

  // ---- Kolumnerna --------------------------------------------------------------------------
  const okant = text({ sv: "Okänt bolag", en: "Unknown company" });
  const radlage = useCallback(
    (rad: Listrad, pp: Processering | null) => {
      const status = rad.utkast_status?.utkast_status ?? "saknas";
      if (pp && pagar(pp) && pp.rader?.includes(rad.id)) {
        const processad = rad.processad_at ? Date.parse(rad.processad_at) : Number.NaN;
        if (pp.typ === "processa" && !(processad >= Date.parse(pp.startad))) return <span className="text-[0.875rem] text-warning">{text({ sv: "Söks", en: "Searching" })}</span>;
        if (pp.typ === "utkast" && UTAN_UTKAST.has(status)) return <span className="text-[0.875rem] text-warning">{text({ sv: "Iris skriver utkast", en: "Iris is writing a draft" })}</span>;
      }
      if (!rad.utkast_status || status === "saknas") return <span className="text-[0.875rem] text-ink-muted">-</span>;
      const etikett = utkastText(rad.utkast_status, locale, text);
      const ton = UTKASTTON[status];
      const klass = ton === "varning" ? "text-warning" : ton === "mossa" ? "text-moss" : ton === "fara" ? "text-danger" : "text-ink-muted";
      return (
        <span className={`block truncate text-[0.875rem] ${klass}`} title={utkastSkal(rad.utkast_status, locale) ?? undefined}>
          {etikett}
        </span>
      );
    },
    [text, locale]
  );

  /**
   * Kolumner som är tomma på varje rad i listan visas inte (en webbpoollista bär varken kontakt, telefon
   * eller kontaktnivå), så att de andra får platsen och tabellen ryms i bladet. Prövas mot hela listan,
   * inte mot filtret, så att kolumnerna inte hoppar medan man filtrerar.
   */
  const tomKolumn = useMemo(() => {
    const ingen = (har: (r: Listrad) => unknown) => !rader.some((r) => Boolean(har(r)));
    return {
      kontakt: ingen((r) => r.contact_name || r.contact_role || r.contact_email),
      telefon: ingen((r) => r.contact_phone),
      // Efterkontrollens spår (P8): bara listspårets listor (ringlistan, ej kvalificerade) bär det.
      kontroll: ingen((r) => r.kontaktspar),
      niva: ingen((r) => kontaktniva(r, locale)),
      signal: ingen((r) => signaltext(r, lista, text, locale)),
      // Utkastkolumnen behövs också medan Iris skriver, då raderna visar läget innan de har ett utkast.
      utkast: !igang && ingen((r) => r.utkast_status && r.utkast_status.utkast_status !== "saknas"),
      kalla: ingen((r) => !(arWebbpoolsrad(r, lista) && !synlig) && (r.source_url || r.source_name))
    } as Record<string, boolean>;
  }, [rader, lista, synlig, igang, text, locale]);

  const kolumner = useMemo<TableColumn<Listrad>[]>(
    () => ([
      {
        key: "bolag",
        header: <Kolumnrubrik ikon={Building2}>{text({ sv: "Bolag", en: "Company" })}</Kolumnrubrik>,
        width: proportional(1.6, { minWidth: 200 }),
        renderCell: (r) => {
          const namn = r.company_name || okant;
          const stangd = stangdRad(r);
          return (
            <span className="flex min-w-0 flex-col items-start">
              {atgarder && !stangd ? (
                <Postchip namn={namn} onClick={() => void oppnaRad(r)} label={oppnar === r.id ? text({ sv: `Öppnar ${namn}`, en: `Opening ${namn}` }) : text({ sv: `Öppna ${namn} som lead`, en: `Open ${namn} as a lead` })} />
              ) : (
                <Postchip namn={namn} />
              )}
              {stangd ? (
                <span className="max-w-full truncate pl-8 text-[0.8125rem] text-ink-muted" title={stangdSkal}>
                  {stangdKort}
                </span>
              ) : (
                <span className="max-w-full truncate pl-8 text-[0.8125rem] text-ink-muted">{[r.ort, r.website?.replace(/^https?:\/\//, "").replace(/\/$/, "")].filter(Boolean).join(" · ") || "-"}</span>
              )}
            </span>
          );
        }
      },
      {
        key: "kontakt",
        header: <Kolumnrubrik ikon={UserRound}>{text({ sv: "Kontakt", en: "Contact" })}</Kolumnrubrik>,
        width: proportional(1.1, { minWidth: 140 }),
        renderCell: (r) => {
          const namnRoll = [r.contact_name, r.contact_role].filter(Boolean).join(", ");
          return (
            <span className="flex min-w-0 flex-col">
              <span className="truncate text-[0.875rem] text-ink">{namnRoll || r.contact_email || "-"}</span>
              {namnRoll && r.contact_email ? <span className="truncate text-[0.8125rem] text-ink-muted">{r.contact_email}</span> : null}
            </span>
          );
        }
      },
      {
        key: "telefon",
        header: <Kolumnrubrik ikon={Phone}>{text({ sv: "Telefon", en: "Phone" })}</Kolumnrubrik>,
        width: pixel(150),
        renderCell: (r) => (r.contact_phone ? <Lankpiller slag="telefon" varde={r.contact_phone} etikett={text({ sv: `Ring ${r.company_name}`, en: `Call ${r.company_name}` })} /> : <span className="text-ink-muted">-</span>)
      },
      {
        key: "kontroll",
        header: <Kolumnrubrik ikon={Route}>{text({ sv: "Kontrollen", en: "The check" })}</Kolumnrubrik>,
        width: proportional(1, { minWidth: 180 }),
        renderCell: (r) => (r.kontaktspar ? <Sparrad spar={r.kontaktspar} bolag={r.company_name || okant} kompakt /> : <span className="text-[0.8125rem] text-ink-muted">-</span>)
      },
      {
        key: "niva",
        header: <Kolumnrubrik ikon={ShieldCheck}>{text({ sv: "Kontaktnivå", en: "Contact level" })}</Kolumnrubrik>,
        width: pixel(196),
        renderCell: (r) => <span className="block truncate text-[0.875rem] text-ink2">{kontaktniva(r, locale) ?? "-"}</span>
      },
      {
        key: "signal",
        header: <Kolumnrubrik ikon={MessageSquareText}>{text({ sv: "Signal", en: "Signal" })}</Kolumnrubrik>,
        width: proportional(1, { minWidth: 120 }),
        renderCell: (r) => {
          const s = signaltext(r, lista, text, locale);
          return (
            <span className="block truncate text-[0.875rem] text-ink2" title={s ?? undefined}>
              {s ?? "-"}
            </span>
          );
        }
      },
      { key: "utkast", header: <Kolumnrubrik ikon={FilePen}>{text({ sv: "Utkast", en: "Draft" })}</Kolumnrubrik>, width: pixel(140), renderCell: (r) => radlage(r, p) },
      {
        key: "kalla",
        header: <Kolumnrubrik ikon={Link2}>{text({ sv: "Källa", en: "Source" })}</Kolumnrubrik>,
        width: pixel(108),
        renderCell: (r) =>
          // Att raden kommer ur webbpoolen är en del av bedömningen: källan visas bara när bedömningen får synas.
          arWebbpoolsrad(r, lista) && !synlig ? (
            <span className="text-ink-muted">-</span>
          ) : r.source_url ? (
            <a href={r.source_url} target="_blank" rel="noopener noreferrer" className="crm-krocklank max-w-full truncate" onClick={(e) => e.stopPropagation()}>
              <span className="truncate">{r.source_name || text({ sv: "Källa", en: "Source" })}</span>
            </a>
          ) : (
            <span className="block truncate text-[0.875rem] text-ink-muted">{r.source_name ?? "-"}</span>
          )
      }
    ] as TableColumn<Listrad>[]).filter((k) => !tomKolumn[String(k.key)]),
    // eslint-disable-next-line react-hooks/exhaustive-deps
    [text, locale, okant, atgarder, oppnar, lista, p, radlage, synlig, tomKolumn, skriv.far, stangdKort, stangdSkal]
  );

  // ---- Delarna -------------------------------------------------------------------------------
  const medTel = rader.filter((r) => r.contact_phone).length;
  const medMejl = rader.filter((r) => r.contact_email).length;
  const info = lista?.importinfo;
  const hoppade = Object.values(info?.hoppade ?? {}).reduce((s, n) => s + (Number(n) || 0), 0);
  const iLage = (...lagen: string[]) => rader.filter((r) => lagen.includes(r.utkast_status?.utkast_status ?? "saknas")).length;
  const [vantar, godkanda, skickade] = [iLage("vantar", "koad"), iLage("godkant"), iLage("skickat")];
  const kallrad = lista
    ? lista.kalla === "webbpool" && synlig
      ? text({ sv: "Webbpoolen, bedömda sajter", en: "Website pool, assessed sites" })
      : kallText(lista, text)
    : null;
  const inforader = [
    [
      kallrad,
      rader.length === 1 ? text({ sv: "1 bolag", en: "1 company" }) : text({ sv: `${tal(rader.length)} bolag`, en: `${tal(rader.length)} companies` }),
      text({ sv: `${tal(medTel)} med telefon`, en: `${tal(medTel)} with a phone number` }),
      text({ sv: `${tal(medMejl)} med mejladress`, en: `${tal(medMejl)} with an email address` })
    ]
      .filter(Boolean)
      .join(" · "),
    info
      ? text({
          sv: `Importerad ${datumText(info.importerad_at, locale) ?? ""} ur ${info.fil}: ${tal(info.importerade)} av ${tal(info.rader_i_fil)} rader${hoppade ? `, ${tal(hoppade)} hoppades över` : ""}.`,
          en: `Imported ${datumText(info.importerad_at, locale) ?? ""} from ${info.fil}: ${tal(info.importerade)} of ${tal(info.rader_i_fil)} rows${hoppade ? `, ${tal(hoppade)} skipped` : ""}.`
        })
      : null,
    vantar + godkanda + skickade > 0
      ? text({ sv: `${tal(vantar)} utkast väntar på ditt ja · ${tal(godkanda)} godkända i kön · ${tal(skickade)} skickade`, en: `${tal(vantar)} drafts waiting for your yes · ${tal(godkanda)} approved in the queue · ${tal(skickade)} sent` })
      : null
  ].filter(Boolean) as string[];

  const filterval: DropdownMenuOption[] = [
    {
      type: "section",
      title: text({ sv: "Webbplats", en: "Website" }),
      items: (
        [
          ["alla", { sv: "Med och utan webbplats", en: "With and without website" }, rader.length],
          ["med", { sv: "Med webbplats", en: "With website" }, rader.filter((r) => r.website).length],
          ["utan", { sv: "Utan webbplats", en: "Without website" }, rader.filter((r) => !r.website).length]
        ] as const
      ).map(([v, namn, n]) => ({ label: `${text(namn)}  ${tal(n)}`, icon: <Prick ton={filter.webb === v ? "ockra" : null} />, onClick: () => setFilter((f) => ({ ...f, webb: v })) }))
    },
    ...(harAvtal
      ? [
          {
            type: "section" as const,
            title: text({ sv: "Avtalsslut", en: "Contract end" }),
            items: [
              { label: `${text({ sv: "Alla avtal", en: "All contracts" })}  ${tal(rader.length)}`, icon: <Prick ton={filter.avtal === "alla" ? "ockra" : null} />, onClick: () => setFilter((f) => ({ ...f, avtal: "alla" })) },
              ...AVTALSFACK.map((a) => ({
                label: `${text(a.namn)}  ${tal(rader.filter((r) => avtalsfack(r.avtalsslut, idag) === a.v).length)}`,
                icon: <Prick ton={filter.avtal === a.v ? "ockra" : null} />,
                onClick: () => setFilter((f) => ({ ...f, avtal: a.v }))
              }))
            ]
          }
        ]
      : []),
    // Bedömningen är hemlig: nivå och län är val bara när svaret bär dem (LR-125, LR-092).
    ...(nivaer.length
      ? [
          {
            type: "section" as const,
            title: text({ sv: "Webbnivå", en: "Website level" }),
            items: [
              { label: text({ sv: "Alla nivåer", en: "All levels" }), icon: <Prick ton={filter.niva === "alla" ? "ockra" : null} />, onClick: () => setFilter((f) => ({ ...f, niva: "alla" })) },
              ...nivaer.map((n) => ({ label: `${text(NIVAETIKETT[n])}  ${tal(rader.filter((r) => r.webbniva === n).length)}`, icon: <Prick ton={filter.niva === n ? "ockra" : null} />, onClick: () => setFilter((f) => ({ ...f, niva: n })) }))
            ]
          }
        ]
      : []),
    ...(lanen.length > 1
      ? [
          {
            type: "section" as const,
            title: text({ sv: "Län", en: "County" }),
            items: [
              { label: text({ sv: "Alla län", en: "All counties" }), icon: <Prick ton={filter.lan === "alla" ? "ockra" : null} />, onClick: () => setFilter((f) => ({ ...f, lan: "alla" })) },
              ...lanen.map((l) => ({ label: LANNAMN[l] ? text(LANNAMN[l]) : l, icon: <Prick ton={filter.lan === l ? "ockra" : null} />, onClick: () => setFilter((f) => ({ ...f, lan: l })) }))
            ]
          }
        ]
      : [])
  ];
  const antalFilter = [filter.webb !== "alla", filter.avtal !== "alla", synlig && filter.niva !== "alla", synlig && filter.lan !== "alla"].filter(Boolean).length;
  const sorteringar: { value: Radsortering; label: string }[] = [
    ...(synlig ? [{ value: "niva" as const, label: text({ sv: "Webbnivå, akut först", en: "Website level, urgent first" }) }] : []),
    ...(harAvtal ? [{ value: "avtal" as const, label: text({ sv: "Avtalsslut, närmast först", en: "Contract end, soonest first" }) }] : []),
    { value: "kontakt", label: text({ sv: "Kontaktväg", en: "Contact channel" }) },
    { value: "bolag", label: text({ sv: "Bolag A till Ö", en: "Company A to Z" }) }
  ];

  const vagar: ("alla" | Kontaktvag)[] = ["alla", "telefon", "mejl", "bada"];
  const vagnamn = (v: "alla" | Kontaktvag) => (v === "alla" ? text({ sv: "Alla", en: "All" }) : text(KONTAKTVAG_ETIKETT[v]));

  const rensa = () => {
    setFilter(INGET_FILTER);
    setSok("");
  };
  const tomt =
    rader.length === 0 ? (
      <EmptyState icon={<Icon icon={Building2} size="lg" color="secondary" />} title={text({ sv: "Listan är tom", en: "The list is empty" })} actions={<Button label={text({ sv: "Alla listor", en: "All lists" })} variant="secondary" href={listvag} />} />
    ) : (
      <EmptyState
        icon={<Icon icon={SearchX} size="lg" color="secondary" />}
        title={text({ sv: "Inga bolag matchar filtret", en: "No companies match the filter" })}
        description={text({ sv: "Sökningen går på bolag, kontakt, mejl, ort och org.nr.", en: "The search covers company, contact, email, town and org. no." })}
        actions={<Button label={text({ sv: "Rensa filtret", en: "Clear the filter" })} variant="secondary" onClick={rensa} />}
      />
    );

  const fot = (
    <div className="crm-raknefot">
      {igang ? (
        <span className="inline-flex shrink-0 items-center gap-1.5">
          <Prick ton="ockra" pulserar />
          <span className="crm-raknefot-etikett">{text({ sv: "Uppdateras live", en: "Updating live" })}</span>
        </span>
      ) : null}
      <span>
        <span className="crm-raknefot-etikett">{text({ sv: "Visar", en: "Showing" })}</span>{" "}
        <span className="crm-raknefot-tal">{urval.length ? `${tal(sidor.fran + 1)}–${tal(sidor.till)}` : "0"}</span>{" "}
        <span className="crm-raknefot-etikett">{text({ sv: "av", en: "of" })}</span> <span className="crm-raknefot-tal">{tal(urval.length)}</span>
      </span>
      {sidor.antalSidor > 1 ? (
        <span className="ml-auto">
          <Pagination page={sidor.sida + 1} onChange={(n) => sidor.setSida(n - 1)} totalItems={urval.length} pageSize={SIDSTORLEK} variant="compact" size="sm" label={text({ sv: "Sidor", en: "Pages" })} />
        </span>
      ) : null}
    </div>
  );

  const av = { isDisabled: !skriv.far || startar != null || igang, tooltip: skriv.skal ?? (igang ? text({ sv: "Vänta tills förloppet är klart", en: "Wait until the progress is done" }) : undefined) };
  const tillbaka = <Button variant="ghost" isIconOnly={medel} label={text({ sv: "Alla listor", en: "All lists" })} icon={<Icon icon={ArrowLeft} size="sm" />} href={listvag} />;
  // Testläget (TESTLAGE.md § 1.5): CSV:n byggs här i webbläsaren, så knappen är det enda låset.
  const csv = lista && items ? <Button variant="ghost" isIconOnly={medel} label={text({ sv: "Ladda ner CSV", en: "Download CSV" })} icon={<Icon icon={Download} size="sm" />} isDisabled={!exportratt.far} tooltip={exportratt.skal ?? undefined} onClick={() => exportratt.far && laddaNer(lista.titel, text({ sv: "leadslista", en: "lead-list" }), byggListCsv(lista, rader, locale, synlig))} /> : null;
  const sidhuvud = (
    <>
      {tillbaka}
      {csv}
      {atgarder && !selectionState.hasSelection ? (
        <>
          {<Button variant="secondary" isIconOnly={medel} label={text({ sv: `Processa om (${tal(urval.length)})`, en: `Reprocess (${tal(urval.length)})` })} icon={<Icon icon={RefreshCw} size="sm" />} isLoading={startar === "processa"} {...av} isDisabled={av.isDisabled || urval.length === 0} onClick={() => void starta("processa", urval)} />}
          <Button variant="primary" label={text({ sv: `Skapa utkast (${tal(urval.length)})`, en: `Create drafts (${tal(urval.length)})` })} icon={<Icon icon={FilePen} size="sm" />} isLoading={startar === "utkast"} {...av} isDisabled={av.isDisabled || urval.length === 0} onClick={() => setBekrafta(urval)} />
        </>
      ) : null}
    </>
  );

  const atgardsrad =
    atgarder && !smal && selectionState.hasSelection ? (
      <div className="crm-atgardsrad-plats">
        <div className="crm-atgardsrad">
          <TableSelectionToolbar
            selection={selectionState}
            size="md"
            variant="transparent"
            label={text({ sv: "Åtgärder för markerade bolag", en: "Actions for selected companies" })}
            renderSelectionLabel={(n) => <span className="tabular-nums">{n === 1 ? text({ sv: "1 markerat", en: "1 selected" }) : text({ sv: `${n} markerade`, en: `${n} selected` })}</span>}
            clearLabel={text({ sv: "Avmarkera", en: "Unselect" })}
            startContent={
              <>
                <Button label={text({ sv: `Skapa utkast (${tal(valt.length)})`, en: `Create drafts (${tal(valt.length)})` })} variant="primary" size="md" icon={<Icon icon={FilePen} size="sm" />} isLoading={startar === "utkast"} {...av} onClick={() => setBekrafta(valt)} />
                <Button label={text({ sv: `Processa om (${tal(valt.length)})`, en: `Reprocess (${tal(valt.length)})` })} variant="ghost" size="md" icon={<Icon icon={RefreshCw} size="sm" />} isLoading={startar === "processa"} {...av} onClick={() => void starta("processa", valt)} />
              </>
            }
          />
        </div>
      </div>
    ) : null;

  const rubrik = lista?.titel ?? text({ sv: "Lista", en: "List" });

  return (
    <Sida
      objekt="listor"
      rubrik={rubrik}
      antal={items ? tal(rader.length) : undefined}
      atgarder={sidhuvud}
      vyrad={
        items ? (
          smal ? (
            <Selector label={text({ sv: "Kontaktväg", en: "Contact channel" })} isLabelHidden variant="secondary" size="md" value={filter.kontakt} onChange={(v) => v && setFilter((f) => ({ ...f, kontakt: v as Radfilter["kontakt"] }))} options={vagar.map((v) => ({ value: v, label: `${vagnamn(v)}  ${tal(antalVag(v))}` }))} />
          ) : (
            <Vyval value={filter.kontakt} onChange={(v) => setFilter((f) => ({ ...f, kontakt: v }))} label={text({ sv: "Kontaktväg", en: "Contact channel" })} val={vagar.map((v) => ({ v, namn: vagnamn(v), antal: tal(antalVag(v)) }))} />
          )
        ) : undefined
      }
      vyradHoger={
        items ? (
          <div className="flex w-full flex-wrap items-center gap-2 sm:w-auto sm:flex-nowrap">
            <div className="w-full min-w-0 sm:w-[220px] sm:flex-none">
              <TextInput type="search" label={text({ sv: "Sök i listan", en: "Search the list" })} isLabelHidden placeholder={text({ sv: "Bolag, kontakt eller ort", en: "Company, contact or town" })} startIcon="search" hasClear value={sok} onChange={setSok} width="100%" controlClassName="crm-sokfalt" />
            </div>
            <DropdownMenu button={{ label: antalFilter ? text({ sv: `Filter ${antalFilter}`, en: `Filter ${antalFilter}` }) : text({ sv: "Filter", en: "Filter" }), variant: antalFilter ? "secondary" : "ghost", size: "md", icon: <Icon icon={ListFilter} size="sm" /> }} items={filterval} />
            <Selector label={text({ sv: "Sortera", en: "Sort" })} isLabelHidden variant="ghost" size="md" value={aktivSortering} onChange={(v) => v && setSortering(v as Radsortering)} options={sorteringar} />
          </div>
        ) : undefined
      }
    >
      <div className="crm-bolag">
        <div role="status" className="sr-only">
          {statusbesked}
        </div>
        {items && inforader.length ? (
          <div className="flex flex-col gap-0.5 px-4 pb-1 pt-3 sm:px-6">
            {inforader.map((r, i) => (
              <p key={i} className={`max-w-[110ch] text-[0.875rem] ${i === 0 ? "text-ink2" : "text-ink-muted"}`}>
                {r}
              </p>
            ))}
            {lista?.is_test ? <span className="pt-1"><Badge variant="neutral" label={text({ sv: "Test", en: "Test" })} /></span> : null}
          </div>
        ) : null}
        {besked ? (
          <div className="px-4 pt-3 sm:px-6">
            <Banner status={besked.fel ? "error" : "success"} container="card" title={besked.text} endContent={<Button size="sm" variant="ghost" label={text({ sv: "Stäng", en: "Close" })} onClick={() => setBesked(null)} />} />
          </div>
        ) : null}
        {p && atgarder ? (
          <div className="px-4 pt-3 sm:px-6">
            <Forlopp p={p} korningHref={p.job_id ? `${bas}/leads/korningar/${encodeURIComponent(p.job_id)}` : null} />
          </div>
        ) : null}
        {pollfel ? (
          <div className="px-4 pt-3 sm:px-6">
            <Felruta fel={pollfel} igen={<Button size="sm" label={text({ sv: "Försök igen", en: "Try again" })} onClick={() => void hamta().then(() => setPollfel(null))} />} />
          </div>
        ) : null}

        {fel && !items ? (
          <div className="p-4 sm:p-6">
            <Felruta fel={fel} igen={<Button size="sm" label={text({ sv: "Försök igen", en: "Try again" })} onClick={() => void hamta()} />} />
          </div>
        ) : !items ? (
          <Tabellskelett rader={8} kolumner={smal ? 2 : 7} markering={!smal} label={text({ sv: "Hämtar listan", en: "Loading the list" })} />
        ) : smal ? (
          urval.length === 0 ? (
            <div className="py-10">{tomt}</div>
          ) : (
            <>
              <div className="px-2">
                <List hasDividers density="balanced" edge="padded">
                  {sidansRader.map((r) => {
                    const namn = r.company_name || okant;
                    const s = signaltext(r, lista, text, locale);
                    return (
                      <ListItem
                        key={r.id}
                        label={<span className="font-semibold text-ink">{namn}</span>}
                        description={
                          <span className="flex flex-col gap-1 pt-0.5">
                            <span className="text-[0.8125rem] text-ink-muted">{[[r.contact_name, r.contact_role].filter(Boolean).join(", ") || r.contact_email, r.ort].filter(Boolean).join(" · ") || "-"}</span>
                            {stangdRad(r) ? <span className="text-[0.8125rem] text-ink-muted">{stangdKort}</span> : null}
                            {s ? <span className="text-[0.8125rem] text-ink2">{s}</span> : null}
                            {r.kontaktspar ? <Sparrad spar={r.kontaktspar} bolag={namn} statisk={Boolean(atgarder && !stangdRad(r))} /> : null}
                            {r.contact_phone ? (
                              <span onClick={(e) => e.stopPropagation()}>
                                <Lankpiller slag="telefon" varde={r.contact_phone} etikett={text({ sv: `Ring ${namn}`, en: `Call ${namn}` })} />
                              </span>
                            ) : null}
                          </span>
                        }
                        startContent={
                          <span aria-hidden className="inline-flex">
                            <Avatar name={utanBolagsform(namn)} size={32} shape="rounded" tooltip={false} className={`crm-avatar ${tonklass(tonFor(utanBolagsform(namn)))}`} />
                          </span>
                        }
                        endContent={<span className="max-w-[8rem] text-right">{radlage(r, p)}</span>}
                        onClick={atgarder && !stangdRad(r) ? () => void oppnaRad(r) : undefined}
                        isSelected={leadId != null && r.prospect_id === leadId}
                      />
                    );
                  })}
                </List>
              </div>
              {fot}
            </>
          )
        ) : (
          <div className={atgarder ? "crm-tabell" : "crm-tabell crm-tabell-utan-val"}>
            <Table<Listrad>
              data={sidansRader}
              columns={kolumner}
              idKey="id"
              density="balanced"
              dividers="rows"
              hasHover
              textOverflow="truncate"
              plugins={atgarder ? { selection: markering } : undefined}
              emptyState={<div className="py-12">{tomt}</div>}
            />
            {urval.length > 0 ? fot : null}
          </div>
        )}
        {atgardsrad}
      </div>

      {atgarder ? <LeadPanel id={leadId} listrad={leadrad} bas={bas} stang={() => oppnaLead(null)} andrat={() => {
        meddelaLeadsUppdaterade(PANELENS_KALLA);
        void hamta();
      }} /> : null}

      <Bekraftelse
        oppen={bekrafta != null}
        titel={
          (bekrafta?.length ?? 0) === 1
            ? text({ sv: "Ett utkast skrivs för 1 bolag:", en: "A draft is written for 1 company:" })
            : text({ sv: `Utkast skrivs för ${tal(bekrafta?.length ?? 0)} bolag:`, en: `Drafts are written for ${tal(bekrafta?.length ?? 0)} companies:` })
        }
        poster={(bekrafta ?? []).slice(0, 200).map((r) => ({ id: r.id, namn: r.company_name || okant, under: r.contact_email ?? r.contact_phone ?? null }))}
        forklaring={text({
          sv: "Varje bolag får samma research och utkast som ett Iris-lead och räknas mot er leadsbudget. Bolag som redan har ett utkast hoppas över. Utkasten väntar på ditt ja innan något skickas.",
          en: "Each company gets the same research and draft as an Iris lead and counts against your leads budget. Companies that already have a draft are skipped. The drafts wait for your yes before anything is sent."
        })}
        handling={(bekrafta?.length ?? 0) === 1 ? text({ sv: "Skriv 1 utkast", en: "Write 1 draft" }) : text({ sv: `Skriv ${tal(bekrafta?.length ?? 0)} utkast`, en: `Write ${tal(bekrafta?.length ?? 0)} drafts` })}
        upptagen={startar === "utkast"}
        bekrafta={() => bekrafta && void starta("utkast", bekrafta)}
        stang={() => setBekrafta(null)}
      />
    </Sida>
  );
}

/** Förloppets rad och om den är ett fel; samma text i kortet och i statusregionen när förloppet tagit slut. */
function forloppRad(p: Processering, text: (v: Localized) => string, locale: Locale): { rad: string; fel: boolean } {
  const tal = (n: number) => n.toLocaleString(locale === "sv" ? "sv-SE" : "en-GB");
  const igang = pagar(p);
  const stannat = p.status === "pagar" && !igang;
  const u = p.utfall ?? {};
  const lev = p.levererade ?? 0;
  const tid = klockslag(p.klar_at ?? p.senast, locale);
  const delar = (sk: string) =>
    [
      text({ sv: `${tal(u.mejl ?? 0)} mejladress`, en: `${tal(u.mejl ?? 0)} email address` }),
      text({ sv: `${tal(u.telefon ?? 0)} telefon`, en: `${tal(u.telefon ?? 0)} phone` }),
      text({ sv: `${tal(u.utan ?? 0)} utan kontakt`, en: `${tal(u.utan ?? 0)} without contact` }),
      u.avvecklade ? text({ sv: `${tal(u.avvecklade)} avvecklas`, en: `${tal(u.avvecklade)} winding up` }) : null
    ]
      .filter(Boolean)
      .join(sk);
  let rad: string;
  if (p.typ === "processa") {
    rad = igang
      ? text({ sv: `Processar om ${tal(p.klara)} av ${tal(p.totalt)} · ${delar(" · ")}`, en: `Reprocessing ${tal(p.klara)} of ${tal(p.totalt)} · ${delar(" · ")}` })
      : stannat
        ? text({ sv: `Processa om stannade efter ${tal(p.klara)} av ${tal(p.totalt)}. Starta igen för resten.`, en: `Reprocessing stopped after ${tal(p.klara)} of ${tal(p.totalt)}. Start again for the rest.` })
        : p.status === "fallen"
          ? text({ sv: "Processa om avbröts", en: "Reprocessing failed" })
          : text({ sv: `Processa om klar ${tid}: ${delar(", ")}.`, en: `Reprocessing done ${tid}: ${delar(", ")}.` });
  } else {
    rad = igang
      ? text({ sv: `Skapar utkast ${tal(p.klara)} av ${tal(p.totalt)} · ${tal(lev)} utkast klara`, en: `Creating drafts ${tal(p.klara)} of ${tal(p.totalt)} · ${tal(lev)} drafts ready` })
      : p.status === "fallen"
        ? text({ sv: "Skapa utkast avbröts", en: "Creating drafts failed" })
        : text({ sv: `Skapa utkast klar ${tid}: ${tal(lev)} utkast av ${tal(p.totalt)} bolag. Utkasten väntar på ditt ja innan något skickas.`, en: `Creating drafts done ${tid}: ${tal(lev)} drafts for ${tal(p.totalt)} companies. The drafts wait for your yes before anything is sent.` });
  }
  if (p.status === "fallen" && p.fel) rad = `${rad}: ${p.fel}`;
  return { rad, fel: p.status === "fallen" || stannat };
}

/**
 * Förloppet i listan (Antons regel 2026-10-10): medan det pågår räknare och
 * stapel, efteråt en bestående rad med tiden. Läses ur `lead_lists.processering`.
 * Kortet läses inte upp själv: utfallet sägs i vyns statusregion när förloppet tar slut.
 */
function Forlopp({ p, korningHref }: Readonly<{ p: Processering; korningHref: string | null }>) {
  const { text, locale } = useLocale();
  const igang = pagar(p);
  const { rad, fel } = forloppRad(p, text, locale);
  return (
    <div className="crm-kallkort flex flex-col gap-2 rounded-[16px] p-4">
      <p className={`max-w-[90ch] text-[0.875rem] leading-relaxed ${fel ? "text-danger" : "text-ink"}`}>
        <span className="tabular-nums">{rad}</span>
      </p>
      {igang ? <ProgressBar label={p.typ === "processa" ? text({ sv: "Processa om", en: "Reprocess" }) : text({ sv: "Skapa utkast", en: "Create drafts" })} isLabelHidden value={p.klara} max={Math.max(1, p.totalt)} /> : null}
      {p.typ === "utkast" && p.sammanfattning && !igang ? <p className="max-w-[90ch] text-[0.8125rem] leading-relaxed text-ink-muted">{p.sammanfattning}</p> : null}
      {p.typ === "utkast" && korningHref ? (
        <span>
          <a className="crm-krocklank" href={korningHref}>
            {igang ? text({ sv: "Följ körningen", en: "Follow the run" }) : text({ sv: "Se körningen", en: "See the run" })}
          </a>
        </span>
      ) : null}
    </div>
  );
}

