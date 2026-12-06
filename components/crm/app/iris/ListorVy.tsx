"use client";

import { useCallback, useDeferredValue, useEffect, useMemo, useRef, useState } from "react";
import NextLink from "next/link";
import { useRouter, useSearchParams } from "next/navigation";
import { CalendarClock, Combine, Download, ExternalLink, FileUp, Hash, List as ListIcon, MoreHorizontal, Plus, SearchX, Send, ShieldCheck, Tag, Trash2, Upload, Users } from "lucide-react";
import { Avatar } from "@astryxdesign/core/Avatar";
import { Badge } from "@astryxdesign/core/Badge";
import { Banner } from "@astryxdesign/core/Banner";
import { Button } from "@astryxdesign/core/Button";
import { CheckboxInput } from "@astryxdesign/core/CheckboxInput";
import { Dialog, DialogHeader } from "@astryxdesign/core/Dialog";
import { DropdownMenu, type DropdownMenuOption } from "@astryxdesign/core/DropdownMenu";
import { EmptyState } from "@astryxdesign/core/EmptyState";
import { Icon } from "@astryxdesign/core/Icon";
import { Layout, LayoutContent, LayoutFooter } from "@astryxdesign/core/Layout";
import { List, ListItem } from "@astryxdesign/core/List";
import { Selector } from "@astryxdesign/core/Selector";
import { HStack } from "@astryxdesign/core/Stack";
import { Table, TableSelectionToolbar, pixel, proportional, useTableSelection, useTableSelectionState, type TableColumn } from "@astryxdesign/core/Table";
import { Text } from "@astryxdesign/core/Text";
import { TextInput } from "@astryxdesign/core/TextInput";
import { useToast } from "@astryxdesign/core/Toast";
import { Bekraftelse } from "@/components/crm/app/iris/Bekraftelse";
import { ListImport } from "@/components/crm/app/iris/ListImport";
import { SaljlistaSida } from "@/components/crm/app/iris/Saljlista";
import { SkyddadLista } from "@/components/crm/app/iris/SkyddadLista";
import { useTestlage } from "@/components/crm/app/testlage/kalla";
import { Testlagesrad, useTaketText, useTestlagesgrans } from "@/components/crm/app/testlage/TestlageKalla";
import { Kolumnrubrik, Objektikon, Prick, Tabellskelett, Vyval, useBestallning, useSkrivratt, useSmal, type Skrivratt } from "@/components/crm/app/kit";
import { Felruta, Sida } from "@/components/crm/app/Sida";
import { useDashboard } from "@/components/dashboard/DashboardContext";
import { EXPORT_SKAL, useTestlageratt } from "@/components/crm/app/testlage/ratt";
import { mejlaOss } from "@/components/marketing/copy";
import { addonSpec } from "@/lib/addons";
import { CrmFel } from "@/lib/crm/api";
import {
  LISTSTATUS,
  PAGAENDE,
  arEgenLista,
  bedomningSynlig,
  bestallLista,
  byggListCsv,
  datumText,
  hamtaLista,
  hamtaListor,
  kallText,
  kombineraListor,
  laddaNer,
  pagar,
  taBortLista,
  type Kontaktfilter,
  type Lista
} from "@/lib/crm/iris/listor";
import type { Saljkalla } from "@/lib/crm/iris/saljlista";
import { useLocale, type Localized } from "@/lib/i18n";
import { taligHamtning } from "@/lib/leads/pollning";

/** Listans tre vyer, i adressen som `?vy=` (Listor = ingen parameter). */
export type Listvy = "listor" | "saljlista" | "kunder";
const VYNAMN: Record<Listvy, Localized> = {
  listor: { sv: "Listor", en: "Lists" },
  saljlista: { sv: "Säljlista", en: "Sales list" },
  kunder: { sv: "Befintliga kunder", en: "Existing customers" }
};

/** Kopiera eller flytta en lista till en annan kund (LR-131): serveraktionen `listaTillKund`, utbytbar i förhandsvisningen. */
export type TillKund = (listId: string, tillSlug: string, flytta: boolean) => Promise<{ kopierade?: number; upptagna?: number; flyttad?: boolean; error?: string; felkod?: "admin" | "nyckel" | "indata" | "kund" }>;

const TILLKUNDFEL: Record<string, Localized> = {
  admin: { sv: "Kräver plattformsadmin.", en: "Requires platform admin." },
  nyckel: { sv: "Masternyckeln saknas i den här miljön.", en: "The master key is missing in this environment." },
  indata: { sv: "Ogiltig lista eller kund.", en: "Invalid list or customer." },
  kund: { sv: "Kunden gick inte att läsa.", en: "The customer could not be read." }
};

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
 * Iris › Listor (steg 4.9, LR-120 till LR-135, LK-100 till LK-118): egna
 * importerade och beställda listor, säljlistan och befintliga kunder, som tre
 * vyer av samma sida (`?vy=`). Beteendet följer dagens
 * `components/leads/LeadslistorView.tsx`; formen är verktygslådans.
 *
 * - **Listor:** en rad per lista med källa, rader, status och datum. En klar
 *   lista öppnas på sin egen sida (`/dashboard/leads/listor/<id>`). Markerade klara
 *   listor kombineras (LR-123). Listor som byggs hämtas om var 5:e sekund och
 *   tål tillfälliga fel (LR-135).
 * - **Säljlista:** `Saljlista.tsx`, bara i kundens egen arbetsyta med tillägget.
 * - **Befintliga kunder:** kundlistan ur ert CRM (`kalla=crm`), som Iris och
 *   listorna hoppar över (LK-147).
 *
 * Importen (`ListImport`) står monterad utanför vyerna, så att en pågående
 * import överlever ett vybyte.
 */
export function ListorVy({ bas = "/dashboard", saljkalla, tillKund }: Readonly<{ bas?: string; saljkalla?: Saljkalla; tillKund?: TillKund }>) {
  const { text, locale } = useLocale();
  const smal = useSmal();
  const router = useRouter();
  const params = useSearchParams();
  const visa = useToast();
  const { isDemo, vy: dashboardvy, impersonation, addons, isPlatformAdmin, arLasare } = useDashboard();
  const demo = isDemo || dashboardvy === "demo";
  // Bara adminens demovy saknar listor. En testarbetsyta (isDemo) är ett konto med egna listor: de hämtas,
  // som i dagens LeadslistorView (kommentaren vid hamtaListor). `demo` ovan styr som där det andra:
  // säljlistan, testbeställningen, importen och att Ta bort och Kopiera döljs.
  const demovy = dashboardvy === "demo";
  const harTillagg = addons.includes("leadlists") || demo;
  const sprak = locale === "sv" ? "sv-SE" : "en-GB";
  const tal = useCallback((n: number) => n.toLocaleString(sprak), [sprak]);

  // Import, kombinera och ta bort har inget testläge i backenden: stängda under kundbesök och i läsrollen.
  const skriv = useSkrivratt();
  // Beställ en lista tar `is_test` (LeadsListaRequest): under kundbesök beställs den som test, som Kör Iris.
  const bestallRatt = useSkrivratt("test");
  // Export och kopiering är stängda i testläget (steg 7): bara gränssnittet kan låsa CSV:n.
  const exportratt = useTestlageratt(EXPORT_SKAL);

  // ---- Vyn i adressen -----------------------------------------------------------------
  // Säljlistan finns i demon och i kundens egen arbetsyta, aldrig under ett kundbesök (LR-120, LK-151).
  const vyer: Listvy[] = demo || (dashboardvy === "admin" && !impersonation) ? ["listor", "saljlista", "kunder"] : ["listor", "kunder"];
  const adressensVy = params?.get("vy") as Listvy | null;
  const [vy, setVyState] = useState<Listvy>(adressensVy && vyer.includes(adressensVy) ? adressensVy : "listor");
  useEffect(() => {
    if (adressensVy && vyer.includes(adressensVy)) setVyState(adressensVy);
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [adressensVy]);
  const setVy = (v: Listvy) => {
    setVyState(v);
    skrivAdress({ vy: v === "listor" ? null : v });
  };

  // ---- Listorna ---------------------------------------------------------------------------
  const [listor, setListor] = useState<Lista[] | null>(null);
  const [fel, setFel] = useState<unknown>(null);
  // Varje hämtning (även pollningens) tar ett nummer; bara den senast startade får skriva läget.
  const nr = useRef(0);
  const hamta = useCallback(async (): Promise<Lista[] | null> => {
    if (demovy) {
      setListor([]);
      return [];
    }
    const mitt = ++nr.current;
    try {
      const l = await hamtaListor();
      if (mitt === nr.current) {
        setListor(l);
        setFel(null);
      }
      return l;
    } catch (e) {
      if (mitt === nr.current) setFel(e);
      return null;
    }
  }, [demovy]);
  useEffect(() => {
    void hamta();
  }, [hamta]);

  // Medan något byggs eller processas: läget hämtas om var 5:e sekund, och ett varv som faller tålts (LR-135).
  // Ett varv som inte svarat än hoppas över, och ett svar som en senare hämtning hunnit förbi kastas.
  const pagarNagot = (listor ?? []).some((l) => PAGAENDE.has(l.status) || pagar(l.processering));
  const [pollfel, setPollfel] = useState<unknown>(null);
  useEffect(() => {
    if (!pagarNagot) return;
    const tyst = taligHamtning(hamtaListor);
    let vantar = false;
    const id = window.setInterval(() => {
      if (document.hidden || vantar) return;
      vantar = true;
      const mitt = ++nr.current;
      tyst()
        .then(
          (l) => {
            if (l && mitt === nr.current) {
              setListor(l);
              setPollfel(null);
            }
          },
          (e) => {
            if (mitt === nr.current) setPollfel(e);
          }
        )
        .finally(() => {
          vantar = false;
        });
    }, 5000);
    return () => window.clearInterval(id);
  }, [pagarNagot]);

  // ---- Sök och sortering ----------------------------------------------------------------
  const [sok, setSok] = useState("");
  const sokord = useDeferredValue(sok.trim().toLocaleLowerCase(sprak));
  const [ordning, setOrdning] = useState<"nyast" | "namn">("nyast");
  const egna = useMemo(() => (listor ?? []).filter(arEgenLista), [listor]);
  const kundlistor = useMemo(() => (listor ?? []).filter((l) => l.kalla === "crm"), [listor]);
  const visade = useMemo(() => {
    const kalla = vy === "kunder" ? kundlistor : egna;
    const urval = kalla.filter((l) => !sokord || l.titel.toLocaleLowerCase(sprak).includes(sokord));
    return [...urval].sort((a, b) =>
      ordning === "namn" ? a.titel.localeCompare(b.titel, "sv") : (b.created_at ?? "").localeCompare(a.created_at ?? "")
    );
  }, [vy, egna, kundlistor, sokord, ordning, sprak]);

  // ---- Markering för Kombinera (LR-123) --------------------------------------------------
  const [valda, setValda] = useState<Set<string>>(new Set());
  useEffect(() => setValda(new Set()), [vy, sokord]);
  const kombinerbar = (l: Lista) => l.status === "klar" && arEgenLista(l);
  const { selectionConfig, selectionState } = useTableSelectionState<Lista>({ data: visade, idKey: "id", selectedKeys: valda, setSelectedKeys: setValda });
  const markering = useTableSelection<Lista>({ ...selectionConfig, getIsItemSelectable: kombinerbar, getRowLabel: (l) => l.titel });
  const valt = visade.filter((l) => valda.has(l.id) && kombinerbar(l));

  // ---- Dialogerna ---------------------------------------------------------------------------
  // Listans import och kundlistans import är två guider, var och en monterad från första öppningen: en
  // pågående import i den ena går inte förlorad när den andra öppnas eller när vyn byts.
  const [monterade, setMonterade] = useState<{ import: boolean; crm: boolean }>({ import: false, crm: false });
  const [importOppen, setImportOppen] = useState<"import" | "crm" | null>(null);
  const oppnaImport = (k: "import" | "crm") => {
    setMonterade((m) => (m[k] ? m : { ...m, [k]: true }));
    setImportOppen(k);
  };
  useBestallning("importera", () => {
    setVy("listor");
    oppnaImport("import");
  });
  const [bestall, setBestall] = useState(false);
  const [kombinera, setKombinera] = useState(false);
  const [taBort, setTaBort] = useState<Lista | null>(null);
  const [tarBort, setTarBort] = useState(false);
  const [tillKundFor, setTillKundFor] = useState<Lista | null>(null);
  const [besked, setBesked] = useState<{ text: string; fel: boolean } | null>(null);
  const [statusbesked, setStatusbesked] = useState("");
  const sag = (t: string, arFel = false) => {
    setBesked({ text: t, fel: arFel });
    setStatusbesked(t);
    if (!arFel) visa({ body: t, uniqueID: "iris-listor" });
  };

  // En lista som blir klar eller faller, och ett Processa om eller Skapa utkast som tar slut, sägs upp
  // i vyns statusregion (som finns hela tiden), inte i räknefoten.
  const forraLagen = useRef<Map<string, string> | null>(null);
  useEffect(() => {
    if (!listor) return;
    const lage = (l: Lista) => `${l.status}|${l.processering && pagar(l.processering) ? "igang" : (l.processering?.status ?? "")}`;
    const forra = forraLagen.current;
    forraLagen.current = new Map(listor.map((l) => [l.id, lage(l)]));
    if (!forra) return;
    const nya: string[] = [];
    for (const l of listor) {
      const fore = forra.get(l.id);
      if (!fore || fore === lage(l)) continue;
      const [forStatus, forProc] = fore.split("|");
      if (PAGAENDE.has(forStatus) && l.status === "klar") {
        const n = l.item_count ?? 0;
        nya.push(n === 1 ? text({ sv: `Listan ${l.titel} är klar med 1 rad.`, en: `The list ${l.titel} is done with 1 row.` }) : text({ sv: `Listan ${l.titel} är klar med ${tal(n)} rader.`, en: `The list ${l.titel} is done with ${tal(n)} rows.` }));
      } else if (PAGAENDE.has(forStatus) && l.status === "fel") {
        nya.push(text({ sv: `Listan ${l.titel} kunde inte byggas.`, en: `The list ${l.titel} could not be built.` }));
      } else if (forProc === "igang" && l.processering && !pagar(l.processering)) {
        const utkast = l.processering.typ === "utkast";
        nya.push(
          l.processering.status === "klar"
            ? utkast
              ? text({ sv: `Skapa utkast är klart för ${l.titel}.`, en: `Create drafts is done for ${l.titel}.` })
              : text({ sv: `Processa om är klart för ${l.titel}.`, en: `Reprocessing is done for ${l.titel}.` })
            : utkast
              ? text({ sv: `Skapa utkast stannade för ${l.titel}.`, en: `Create drafts stopped for ${l.titel}.` })
              : text({ sv: `Processa om stannade för ${l.titel}.`, en: `Reprocessing stopped for ${l.titel}.` })
        );
      }
    }
    if (nya.length) setStatusbesked(nya.join(" "));
  }, [listor, text, tal]);

  async function laddaNerLista(l: Lista) {
    if (!exportratt.far) return;
    try {
      const svar = await hamtaLista(l.id);
      laddaNer(l.titel, text({ sv: "leadslista", en: "lead-list" }), byggListCsv(svar.list ?? l, svar.items ?? [], locale, bedomningSynlig(svar.items ?? [])));
    } catch (e) {
      sag(felText(e, text), true);
    }
  }

  async function bekraftaBorttagning() {
    if (!taBort || tarBort) return;
    setTarBort(true);
    try {
      await taBortLista(taBort.id);
      const namn = taBort.titel;
      setTaBort(null);
      setValda((v) => {
        const n = new Set(v);
        n.delete(taBort.id);
        return n;
      });
      await hamta();
      sag(text({ sv: `Listan ${namn} är borttagen. Bolagen i den är lediga för nästa körning.`, en: `The list ${namn} is deleted. Its companies are free for the next run.` }));
    } catch (e) {
      setTaBort(null);
      sag(felText(e, text), true);
    } finally {
      setTarBort(false);
    }
  }

  const listvag = (l: Lista) => `${bas}/leads/listor/${encodeURIComponent(l.id)}`;
  // En skyddad kundlista har inga rader att visa: den öppnas här i vyn (`?skyddad=<id>`), inte på listans sida.
  const [skyddadId, setSkyddadId] = useState<string | null>(params?.get("skyddad") ?? null);
  const oppnaSkyddad = (id: string | null) => {
    setSkyddadId(id);
    skrivAdress({ skyddad: id });
  };
  // Frågan "Står bolaget på listan?" ställs bara av kunden själv: under ett kundbesök nekar backenden den
  // (annars kunde Snajp pröva bolag efter bolag), och läsrollens anrop stoppas i proxyn.
  const fragaratt: Skrivratt = impersonation
    ? { far: false, skal: text({ sv: "Du tittar som kunden. Bara kunden själv kan fråga om ett bolag står på en skyddad lista.", en: "You are viewing as the customer. Only the customer can ask whether a company is on a protected list." }) }
    : arLasare
      ? { far: false, skal: text({ sv: "Du har läsbehörighet. Frågan ställs av den som får ändra i arbetsytan.", en: "You have read access. The question is asked by someone who may change the workspace." }) }
      : { far: true, skal: null };
  const skyddadLista = useMemo(() => (skyddadId ? ((listor ?? []).find((l) => l.id === skyddadId && l.skyddad) ?? null) : null), [listor, skyddadId]);
  const oppnaLista = (l: Lista) => {
    if (l.skyddad) oppnaSkyddad(l.id);
    else if (l.status === "klar") router.push(listvag(l));
  };

  // ---- Raden ----------------------------------------------------------------------------------
  const statusEtikett = useCallback(
    (l: Lista) => {
      const p = l.processering;
      if (l.status === "klar" && p && pagar(p)) {
        const n = `${tal(p.klara)}/${tal(p.totalt)}`;
        return <Badge variant="yellow" label={p.typ === "processa" ? text({ sv: `Processas ${n}`, en: `Reprocessing ${n}` }) : text({ sv: `Skriver utkast ${n}`, en: `Writing drafts ${n}` })} icon={<Prick ton="ockra" pulserar />} />;
      }
      if (PAGAENDE.has(l.status)) return <Badge variant="yellow" label={text(LISTSTATUS[l.status])} icon={<Prick ton="ockra" pulserar />} />;
      if (l.status === "fel") return <Badge variant="red" label={text(LISTSTATUS.fel)} icon={<Prick ton="fara" />} />;
      return <Badge variant="neutral" label={text(LISTSTATUS[l.status] ?? { sv: l.status, en: l.status })} icon={<Prick ton="mossa" />} />;
    },
    [text, tal]
  );

  const radmeny = (l: Lista): DropdownMenuOption[] => [
    ...(l.status === "klar" ? [{ label: text({ sv: "Öppna listan", en: "Open the list" }), icon: <Icon icon={ExternalLink} size="sm" />, onClick: () => oppnaLista(l) }] : []),
    // Testläget (TESTLAGE.md § 1.5): CSV:n byggs i webbläsaren och kopian går till en annan kund, så valen stängs här med skälet.
    // En skyddad lista har ingen export: servern har bara kontrollsummorna.
    ...(l.status === "klar" && !l.skyddad
      ? [{ label: text({ sv: "Ladda ner CSV", en: "Download CSV" }), icon: <Icon icon={Download} size="sm" />, isDisabled: !exportratt.far, description: exportratt.skal ?? undefined, onClick: () => void laddaNerLista(l) }]
      : []),
    // Kundens befintliga kundbas (`crm`) och en webbpoollista (`webbpool`, själva bedömningen) förs aldrig
    // över till en annan kund: orkestratorns beslut 2026-11-29 tills Anton säger annat.
    ...(isPlatformAdmin && l.status === "klar" && !demo && l.kalla !== "crm" && l.kalla !== "webbpool"
      ? [{ label: text({ sv: "Kopiera eller flytta till kund", en: "Copy or move to customer" }), icon: <Icon icon={Send} size="sm" />, isDisabled: !exportratt.far, description: exportratt.skal ?? undefined, onClick: () => setTillKundFor(l) }]
      : []),
    ...(!demo
      ? [
          { type: "divider" as const },
          {
            label: text({ sv: "Ta bort listan", en: "Delete the list" }),
            icon: <Icon icon={Trash2} size="sm" />,
            isDisabled: !skriv.far || PAGAENDE.has(l.status),
            description: !skriv.far ? (skriv.skal ?? undefined) : PAGAENDE.has(l.status) ? text({ sv: "Listan byggs fortfarande", en: "The list is still building" }) : undefined,
            onClick: () => setTaBort(l)
          }
        ]
      : [])
  ];

  const kolumner = useMemo<TableColumn<Lista>[]>(
    () => [
      {
        key: "titel",
        header: <Kolumnrubrik ikon={ListIcon}>{text({ sv: "Lista", en: "List" })}</Kolumnrubrik>,
        width: proportional(1.6, { minWidth: 260 }),
        renderCell: (l) => (
          <span className="flex min-w-0 flex-col items-start">
            <span className="flex min-w-0 max-w-full items-center gap-2">
              {l.skyddad ? (
                <button type="button" onClick={() => oppnaSkyddad(l.id)} className="crm-chip inline-flex h-7 min-w-0 max-w-full items-center gap-2 rounded-[6px] pl-1 pr-2">
                  <Objektikon ikon={ShieldCheck} ton="bla" storlek={20} />
                  <span className="min-w-0 truncate text-[0.875rem] font-semibold text-ink">{l.titel}</span>
                </button>
              ) : l.status === "klar" ? (
                <NextLink href={listvag(l)} className="crm-chip inline-flex h-7 min-w-0 max-w-full items-center gap-2 rounded-[6px] pl-1 pr-2">
                  <Objektikon ikon={ListIcon} ton="bla" storlek={20} />
                  <span className="min-w-0 truncate text-[0.875rem] font-semibold text-ink">{l.titel}</span>
                </NextLink>
              ) : (
                <span className="inline-flex h-7 min-w-0 max-w-full items-center gap-2 pl-1 pr-2">
                  <Objektikon ikon={ListIcon} ton="bla" storlek={20} />
                  <span className="min-w-0 truncate text-[0.875rem] font-semibold text-ink">{l.titel}</span>
                </span>
              )}
              {l.is_test ? <span className="shrink-0"><Badge variant="neutral" label={text({ sv: "Test", en: "Test" })} /></span> : null}
              {l.skyddad ? <span className="shrink-0"><Badge variant="neutral" label={text({ sv: "Skyddad", en: "Protected" })} /></span> : null}
            </span>
            {l.status === "fel" && l.felorsak ? (
              <span className="max-w-full truncate pl-8 text-[0.8125rem] text-danger" title={l.felorsak}>
                {l.felorsak}
              </span>
            ) : (
              <span className="max-w-full truncate pl-8 text-[0.8125rem] text-ink-muted">{kallText(l, text)}</span>
            )}
          </span>
        )
      },
      {
        key: "rader",
        header: <Kolumnrubrik ikon={Hash}>{text({ sv: "Rader", en: "Rows" })}</Kolumnrubrik>,
        width: pixel(110),
        renderCell: (l) => <span className="text-[0.875rem] tabular-nums text-ink2">{typeof l.item_count === "number" ? tal(l.item_count) : "-"}</span>
      },
      { key: "status", header: <Kolumnrubrik ikon={Tag}>{text({ sv: "Status", en: "Status" })}</Kolumnrubrik>, width: pixel(220), renderCell: statusEtikett },
      {
        key: "skapad",
        header: <Kolumnrubrik ikon={CalendarClock}>{text({ sv: "Skapad", en: "Created" })}</Kolumnrubrik>,
        width: pixel(140),
        renderCell: (l) => <span className="text-[0.875rem] tabular-nums text-ink2">{datumText(l.completed_at ?? l.created_at, locale) ?? "-"}</span>
      },
      {
        key: "meny",
        header: <span className="sr-only">{text({ sv: "Fler val", en: "More options" })}</span>,
        width: pixel(64),
        renderCell: (l) => (
          <DropdownMenu
            button={{ label: text({ sv: `Fler val för ${l.titel}`, en: `More options for ${l.titel}` }), isIconOnly: true, variant: "ghost", size: "sm", icon: <Icon icon={MoreHorizontal} size="sm" /> }}
            items={radmeny(l)}
          />
        )
      }
    ],
    // eslint-disable-next-line react-hooks/exhaustive-deps
    [text, locale, tal, statusEtikett, isPlatformAdmin, skriv.far, skriv.skal, demo, bas]
  );

  // ---- Säljlistans egen sida --------------------------------------------------------------
  const vyvalet = smal ? (
    <Selector
      label={text({ sv: "Vy", en: "View" })}
      isLabelHidden
      variant="secondary"
      size="md"
      value={vy}
      onChange={(v) => v && setVy(v as Listvy)}
      options={vyer.map((v) => ({ value: v, label: text(VYNAMN[v]) }))}
    />
  ) : (
    <Vyval
      value={vy}
      onChange={setVy}
      label={text({ sv: "Vy", en: "View" })}
      val={vyer.map((v) => ({ v, namn: text(VYNAMN[v]), antal: v === "listor" && listor && harTillagg ? tal(egna.length) : v === "kunder" && listor ? tal(kundlistor.length) : undefined }))}
    />
  );

  const importen = (
    <>
      {(["import", "crm"] as const).map((k) =>
        monterade[k] ? (
          <ListImport
            key={k}
            oppen={importOppen === k}
            kalla={k}
            demo={demo}
            skriv={skriv}
            stang={() => setImportOppen(null)}
            onKlar={() => void hamta()}
            onOppna={(l) => {
              setImportOppen(null);
              router.push(listvag(l));
            }}
          />
        ) : null
      )}
    </>
  );

  if (vy === "saljlista") {
    return (
      <>
        <SaljlistaSida vyval={vyvalet} kalla={saljkalla} bas={bas} listor={listor} hamtaListor={hamta} />
        {importen}
      </>
    );
  }

  // ---- Delarna ------------------------------------------------------------------------------
  const spec = addonSpec("leadlists");
  const utanTillagg = vy === "listor" && !harTillagg;
  const klara = visade.filter((l) => l.status === "klar").length;
  const fot = (
    <div className="crm-raknefot">
      {pagarNagot ? (
        <span className="inline-flex shrink-0 items-center gap-1.5">
          <Prick ton="ockra" pulserar />
          <span className="crm-raknefot-etikett">{text({ sv: "Uppdateras live", en: "Updating live" })}</span>
        </span>
      ) : null}
      <span>
        <span className="crm-raknefot-etikett">{text({ sv: "Listor", en: "Lists" })}</span> <span className="crm-raknefot-tal">{tal(visade.length)}</span>
      </span>
      <span>
        <span className="crm-raknefot-etikett">{text({ sv: "Klara", en: "Done" })}</span> <span className="crm-raknefot-tal">{tal(klara)}</span>
      </span>
      {vy === "listor" && klara >= 2 ? <span className="crm-raknefot-etikett">{text({ sv: "Markera två eller fler klara listor för att kombinera dem.", en: "Select two or more finished lists to combine them." })}</span> : null}
    </div>
  );

  const tomt = sokord ? (
    <EmptyState
      icon={<Icon icon={SearchX} size="lg" color="secondary" />}
      title={text({ sv: "Ingen lista matchar sökningen", en: "No list matches the search" })}
      description={text({ sv: "Sökningen går på listans namn.", en: "The search covers the list name." })}
      actions={<Button label={text({ sv: "Rensa sökningen", en: "Clear the search" })} variant="secondary" onClick={() => setSok("")} />}
    />
  ) : vy === "kunder" ? (
    <EmptyState
      icon={<Icon icon={Users} size="lg" color="secondary" />}
      title={text({ sv: "Ingen kundlista är uppladdad", en: "No customer list has been uploaded" })}
      description={text({ sv: "Ladda upp kundlistan ur ert CRM, så hoppar Iris och listorna över de bolagen.", en: "Upload the customer list from your CRM, and Iris and the lists skip those companies." })}
      actions={<Button label={text({ sv: "Ladda upp kundlista", en: "Upload customer list" })} variant="secondary" isDisabled={!skriv.far} tooltip={skriv.skal ?? undefined} onClick={() => oppnaImport("crm")} />}
    />
  ) : (
    <EmptyState
      icon={<Icon icon={ListIcon} size="lg" color="secondary" />}
      title={text({ sv: "Inga listor ännu", en: "No lists yet" })}
      description={text({ sv: "Importera en egen lista, till exempel gamla prospekt eller förlorade affärer, eller beställ en.", en: "Import a list of your own, for example old prospects or lost deals, or order one." })}
      actions={<Button label={text({ sv: "Importera lista", en: "Import a list" })} variant="secondary" icon={<Icon icon={Upload} size="sm" />} isDisabled={!skriv.far && !demo} tooltip={skriv.skal ?? undefined} onClick={() => oppnaImport("import")} />}
    />
  );

  const atgarder =
    vy === "kunder" ? (
      <Button label={text({ sv: "Ladda upp kundlista", en: "Upload customer list" })} variant="primary" icon={<Icon icon={FileUp} size="sm" />} isDisabled={!skriv.far && !demo} tooltip={skriv.skal ?? undefined} onClick={() => oppnaImport("crm")} />
    ) : harTillagg ? (
      <>
        {(
          <Button
            label={text({ sv: "Beställ en lista", en: "Order a list" })}
            isIconOnly={smal}
            variant="secondary"
            icon={<Icon icon={Plus} size="sm" />}
            isDisabled={!bestallRatt.far}
            tooltip={bestallRatt.skal ?? undefined}
            onClick={() => setBestall(true)}
          />
        )}
        <Button label={text({ sv: "Importera lista", en: "Import a list" })} variant="primary" icon={<Icon icon={Upload} size="sm" />} isDisabled={!skriv.far && !demo} tooltip={skriv.skal ?? undefined} onClick={() => oppnaImport("import")} />
      </>
    ) : null;

  const atgardsrad =
    !smal && selectionState.hasSelection ? (
      <div className="crm-atgardsrad-plats">
        <div className="crm-atgardsrad">
          <TableSelectionToolbar
            selection={selectionState}
            size="md"
            variant="transparent"
            label={text({ sv: "Åtgärder för markerade listor", en: "Actions for selected lists" })}
            renderSelectionLabel={(n) => <span className="tabular-nums">{n === 1 ? text({ sv: "1 markerad", en: "1 selected" }) : text({ sv: `${n} markerade`, en: `${n} selected` })}</span>}
            clearLabel={text({ sv: "Avmarkera", en: "Unselect" })}
            startContent={
              <Button
                label={text({ sv: `Kombinera ${valt.length}`, en: `Combine ${valt.length}` })}
                variant="primary"
                size="md"
                icon={<Icon icon={Combine} size="sm" />}
                isDisabled={!skriv.far || valt.length < 2 || valt.length > 10}
                tooltip={skriv.skal ?? (valt.length < 2 ? text({ sv: "Markera minst två klara listor", en: "Select at least two finished lists" }) : valt.length > 10 ? text({ sv: "Högst tio listor åt gången", en: "At most ten lists at a time" }) : undefined)}
                onClick={() => setKombinera(true)}
              />
            }
          />
        </div>
      </div>
    ) : null;

  return (
    <>
      <Sida
        objekt="listor"
        rubrik={text({ sv: "Listor", en: "Lists" })}
        antal={listor == null || utanTillagg ? undefined : tal(vy === "kunder" ? kundlistor.length : egna.length)}
        atgarder={atgarder}
        vyrad={vyvalet}
        vyradHoger={
          utanTillagg ? undefined : (
            <div className="flex w-full flex-wrap items-center gap-2 sm:w-auto sm:flex-nowrap">
              <div className="w-full min-w-0 sm:w-[220px] sm:flex-none">
                <TextInput type="search" label={text({ sv: "Sök listor", en: "Search lists" })} isLabelHidden placeholder={text({ sv: "Listans namn", en: "List name" })} startIcon="search" hasClear value={sok} onChange={setSok} width="100%" controlClassName="crm-sokfalt" />
              </div>
              <Selector
                label={text({ sv: "Sortera", en: "Sort" })}
                isLabelHidden
                variant="ghost"
                size="md"
                value={ordning}
                onChange={(v) => v && setOrdning(v as "nyast" | "namn")}
                options={[
                  { value: "nyast", label: text({ sv: "Senast skapad", en: "Newest first" }) },
                  { value: "namn", label: text({ sv: "Namn A till Ö", en: "Name A to Z" }) }
                ]}
              />
            </div>
          )
        }
      >
        <div className="crm-bolag">
          <div role="status" className="sr-only">
            {statusbesked}
          </div>
          {besked ? (
            <div className="px-4 pt-3 sm:px-6">
              <Banner status={besked.fel ? "error" : "success"} container="card" title={besked.text} endContent={<Button size="sm" variant="ghost" label={text({ sv: "Stäng", en: "Close" })} onClick={() => setBesked(null)} />} />
            </div>
          ) : null}
          {pollfel ? (
            <div className="px-4 pt-3 sm:px-6">
              <Felruta fel={pollfel} igen={<Button size="sm" label={text({ sv: "Försök igen", en: "Try again" })} onClick={() => void hamta().then(() => setPollfel(null))} />} />
            </div>
          ) : null}

          {utanTillagg ? (
            <div className="py-10">
              <EmptyState
                icon={<Icon icon={ListIcon} size="lg" color="secondary" />}
                title={text({ sv: `${spec.name.sv} är ett tillval`, en: `${spec.name.en} is an add-on` })}
                description={text(spec.what)}
                actions={
                  <>
                    <Button label={text({ sv: "Hör av dig om leadslistor", en: "Ask us about lead lists" })} variant="secondary" href={mejlaOss(text({ sv: "Tillägg: Leadslistor", en: "Add-on: Lead lists" }))} />
                    <Button label={text({ sv: "Befintliga kunder", en: "Existing customers" })} variant="ghost" onClick={() => setVy("kunder")} />
                  </>
                }
              />
            </div>
          ) : (
            <>
              <p className="max-w-[90ch] px-4 pb-1 pt-3 text-[0.875rem] text-ink-muted sm:px-6">
                {vy === "kunder"
                  ? text({
                      sv: "Ladda upp er kundlista som CSV eller Excel ur HubSpot, Pipedrive, Salesforce, Upsales eller ett eget kalkylark. Iris och leadslistorna hoppar sedan över de bolagen, så att ni aldrig får en befintlig kund som lead.",
                      en: "Upload your customer list as CSV or Excel from HubSpot, Pipedrive, Salesforce, Upsales or your own spreadsheet. Iris and the lead lists then skip those companies, so you never get an existing customer as a lead."
                    })
                  : text({
                      sv: "Egna listor ur ert CRM eller ett kalkylblad, och listor ni beställt. Varje bolag öppnas som ett lead, och Skapa utkast gör samma research och utkast som för Iris-leads.",
                      en: "Your own lists from your CRM or a spreadsheet, and lists you have ordered. Each company opens as a lead, and Create drafts runs the same research and drafts as for Iris leads."
                    })}
                {vy === "kunder" && kundlistor.some((l) => !l.skyddad)
                  ? ` ${text({
                      sv: "En läsbar lista blir skyddad genom att ni laddar upp filen igen som Skyddad och tar bort den gamla.",
                      en: "A readable list becomes protected when you upload the file again as Protected and delete the old one."
                    })}`
                  : null}
              </p>
              {fel && !listor ? (
                <div className="p-4 sm:p-6">
                  <Felruta fel={fel} igen={<Button size="sm" label={text({ sv: "Försök igen", en: "Try again" })} onClick={() => void hamta()} />} />
                </div>
              ) : !listor ? (
                <Tabellskelett rader={6} kolumner={smal ? 2 : 5} markering={!smal} label={text({ sv: "Hämtar listorna", en: "Loading the lists" })} />
              ) : smal ? (
                visade.length === 0 ? (
                  <div className="py-10">{tomt}</div>
                ) : (
                  <>
                    <div className="px-2">
                      <List hasDividers density="balanced" edge="padded">
                        {visade.map((l) => (
                          <ListItem
                            key={l.id}
                            label={<span className="font-semibold text-ink">{l.titel}</span>}
                            description={
                              l.status === "fel" && l.felorsak ? (
                                <span className="text-danger">{l.felorsak}</span>
                              ) : (
                                [l.skyddad ? text({ sv: "Skyddad", en: "Protected" }) : kallText(l, text), typeof l.item_count === "number" ? (l.item_count === 1 ? text({ sv: "1 rad", en: "1 row" }) : text({ sv: `${tal(l.item_count)} rader`, en: `${tal(l.item_count)} rows` })) : null, datumText(l.completed_at ?? l.created_at, locale)].filter(Boolean).join(" · ")
                              )
                            }
                            startContent={
                              <span aria-hidden className="inline-flex">
                                <Avatar name={l.titel} size={32} shape="rounded" tooltip={false} className="crm-avatar crm-ton-bla" />
                              </span>
                            }
                            endContent={statusEtikett(l)}
                            onClick={l.status === "klar" || l.skyddad ? () => oppnaLista(l) : undefined}
                          />
                        ))}
                      </List>
                    </div>
                    {fot}
                  </>
                )
              ) : (
                <div className={vy === "kunder" ? "crm-tabell crm-tabell-utan-val" : "crm-tabell"}>
                  <Table<Lista>
                    data={visade}
                    columns={kolumner}
                    idKey="id"
                    density="balanced"
                    dividers="rows"
                    hasHover
                    textOverflow="truncate"
                    plugins={vy === "listor" ? { selection: markering } : undefined}
                    emptyState={<div className="py-12">{tomt}</div>}
                  />
                  {visade.length > 0 ? fot : null}
                </div>
              )}
            </>
          )}
          {atgardsrad}
        </div>
      </Sida>

      {importen}

      <BestallLista oppen={bestall} demo={demo} demovy={demovy} ratt={bestallRatt} besok={Boolean(impersonation)} bas={bas} stang={() => setBestall(false)} bestalld={(t) => {
        setBestall(false);
        sag(t);
        void hamta();
      }} />

      <KombineraDialog oppen={kombinera} listor={valt} skriv={skriv} stang={() => setKombinera(false)} klar={(t) => {
        setKombinera(false);
        setValda(new Set());
        sag(t);
        void hamta();
      }} />

      {tillKundFor ? (
        <TillKundDialog lista={tillKundFor} tillKund={tillKund} besok={Boolean(impersonation)} lasare={arLasare} stang={() => setTillKundFor(null)} klar={(t, flyttad) => {
          setTillKundFor(null);
          sag(t);
          if (flyttad) void hamta();
        }} />
      ) : null}

      <SkyddadLista lista={skyddadLista} fraga={fragaratt} stang={() => oppnaSkyddad(null)} />

      <Bekraftelse
        oppen={taBort != null}
        titel={text({ sv: "Listan tas bort för gott:", en: "The list is deleted for good:" })}
        poster={taBort ? [{ id: taBort.id, namn: taBort.titel, under: typeof taBort.item_count === "number" ? (taBort.item_count === 1 ? text({ sv: "1 rad", en: "1 row" }) : text({ sv: `${tal(taBort.item_count)} rader`, en: `${tal(taBort.item_count)} rows` })) : null }] : []}
        forklaring={
          taBort?.kalla === "crm"
            ? text({ sv: "Det går inte att ångra. Raderna försvinner med listan, och Iris och listorna slutar hoppa över de här kunderna.", en: "This cannot be undone. The rows go with the list, and Iris and the lists stop skipping these customers." })
            : text({ sv: "Det går inte att ångra. Raderna försvinner med listan, och bolagen i den blir lediga för nästa körning.", en: "This cannot be undone. The rows go with the list, and its companies become free for the next run." })
        }
        handling={text({ sv: "Ta bort listan", en: "Delete the list" })}
        farlig
        upptagen={tarBort}
        bekrafta={() => void bekraftaBorttagning()}
        stang={() => setTaBort(null)}
      />
    </>
  );
}

// ---------------------------------------------------------------------------------------------
// Beställ en lista (LR-122, LK-110)
// ---------------------------------------------------------------------------------------------

// Testläget (steg 7 C, docs/crm/TESTLAGE.md § 2.6): antalet går inte över `max_rader_per_lista`, en rad
// säger gränsen och körningar kvar i dag, och när taket är nått är beställningen stängd med skälet och tiden.
// Ett listbygge räknas mot taket: läget läses om efter varje beställning och varje testlägesfel.
function BestallLista({
  oppen,
  demo,
  demovy,
  ratt,
  besok,
  bas,
  stang,
  bestalld
}: Readonly<{ oppen: boolean; demo: boolean; demovy: boolean; ratt: Skrivratt; besok: boolean; bas: string; stang: () => void; bestalld: (besked: string) => void }>) {
  const { text } = useLocale();
  const { lasOm } = useTestlage();
  const testgrans = useTestlagesgrans("lista");
  const taket = useTaketText();
  const maxAntal = testgrans.grans ?? 200;
  const [titel, setTitel] = useState("");
  const [antal, setAntal] = useState("25");
  const [faltfel, setFaltfel] = useState<{ titel?: string; antal?: string }>({});
  const [fel, setFel] = useState<string | null>(null);
  const [sparar, setSparar] = useState(false);
  useEffect(() => {
    if (!oppen) return;
    setFaltfel({});
    setFel(null);
  }, [oppen]);
  const stangOmFri = () => {
    if (!sparar) stang();
  };

  async function skicka(e: React.FormEvent) {
    e.preventDefault();
    if (sparar || !ratt.far || testgrans.slut) return;
    const n = Number(antal);
    const f: { titel?: string; antal?: string } = {};
    if (!titel.trim()) f.titel = text({ sv: "Beskriv vilka bolag listan ska hitta.", en: "Describe which companies the list should find." });
    if (!Number.isInteger(n) || n < 1 || n > maxAntal) {
      f.antal = testgrans.aktiv
        ? text({ sv: `Antal bolag: minst 1, högst ${maxAntal} i testläget.`, en: `Number of companies: at least 1, at most ${maxAntal} in test mode.` })
        : text({ sv: "Antal bolag: minst 1, högst 200.", en: "Number of companies: at least 1, at most 200." });
    }
    setFaltfel(f);
    if (Object.keys(f).length) return;
    setSparar(true);
    setFel(null);
    try {
      // Adminens demovy beställer som test, som dagens app (LeadslistorView: is_test i demovyn); kundbesöket märks av proxyn.
      // En testarbetsyta (isDemo) beställer också som test, som dagens (`is_test: isDemo || vy === "demo"`),
      // men ser sina listor: bara demovyns texter säger att listan inte syns.
      await bestallLista(titel.trim(), n, "lista", demo);
      lasOm();
      setTitel("");
      bestalld(
        demovy
          ? text({ sv: "Listan är beställd som test. Demovyn visar inga listor, och den räknas inte som kundvolym.", en: "The list is ordered as a test. The demo view shows no lists, and it does not count as customer volume." })
          : besok
            ? text({ sv: "Listan är beställd som test. Den syns här medan den byggs.", en: "The list is ordered as a test. It shows here while it builds." })
            : text({ sv: "Listan är beställd. Den syns här medan den byggs.", en: "The list is ordered. It shows here while it builds." })
      );
    } catch (orsak) {
      // Testlägets spärrar (taket, gränsen per lista): läget läses om, så att raden nedan visar det backenden säger.
      if (orsak instanceof CrmFel && orsak.kod?.startsWith("testlage")) lasOm();
      setFel(felText(orsak, text));
    } finally {
      setSparar(false);
    }
  }

  return (
    <Dialog isOpen={oppen} onOpenChange={(o) => !o && stangOmFri()} purpose="form" width={560}>
      <Layout
        header={<DialogHeader title={text({ sv: "Beställ en lista", en: "Order a list" })} onOpenChange={(o) => !o && stangOmFri()} />}
        content={
          <LayoutContent>
            <form id="crm-bestall-lista" noValidate onSubmit={(e) => void skicka(e)} className="flex flex-col gap-5">
              <Text type="supporting" color="secondary">
                {text({
                  sv: "Listorna är bredare och kallare än Iris: bolag med VD:ns telefon eller mejl, för samtal eller ett mer generellt utskick. Ett bolag som redan är ett Iris-lead, står i en annan lista eller är er befintliga kund kommer aldrig med.",
                  en: "Lists are broader and colder than Iris: companies with the CEO's phone or email, for calls or a more general outreach. A company that is already an Iris lead, sits in another list or is an existing customer is never included."
                })}
              </Text>
              <div className="grid gap-4 sm:grid-cols-[minmax(0,1fr)_140px]">
                <TextInput
                  label={text({ sv: "Vilka bolag ska listan hitta?", en: "Which companies should the list find?" })}
                  placeholder={text({ sv: "Bransch, ort, storlek", en: "Industry, city, size" })}
                  value={titel}
                  onChange={(v) => {
                    setTitel(v.slice(0, 200));
                    setFaltfel((f) => ({ ...f, titel: undefined }));
                  }}
                  isDisabled={sparar || !ratt.far}
                  status={faltfel.titel ? { type: "error", message: faltfel.titel } : undefined}
                  width="100%"
                />
                <TextInput
                  label={text({ sv: "Antal bolag", en: "Number of companies" })}
                  value={antal}
                  onChange={(v) => {
                    const siffror = v.replace(/[^\d]/g, "").slice(0, 3);
                    // I testläget går fältet inte över gränsen per lista.
                    setAntal(testgrans.aktiv && Number(siffror) > maxAntal ? String(maxAntal) : siffror);
                    setFaltfel((f) => ({ ...f, antal: undefined }));
                  }}
                  isDisabled={sparar || !ratt.far}
                  status={faltfel.antal ? { type: "error", message: faltfel.antal } : undefined}
                  width="100%"
                />
              </div>
              <div className="crm-kallkort flex flex-col gap-1.5 rounded-[16px] p-4 text-[0.875rem] leading-relaxed text-ink2">
                <span className="block">
                {demovy
                  ? text({ sv: "Demovyn: listan beställs som test och räknas inte som kundvolym. Agenten bygger den i bakgrunden, utan utkast och utan utskick.", en: "Demo view: the list is ordered as a test and does not count as customer volume. The agent builds it in the background, with no drafts and no sending." })
                  : besok
                  ? text({ sv: "Du tittar som kunden: listan beställs som test och räknas inte som kundens volym. Agenten bygger den i bakgrunden, utan utkast och utan utskick.", en: "You are viewing as the customer: the list is ordered as a test and does not count as the customer's volume. The agent builds it in the background, with no drafts and no sending." })
                  : text({ sv: "Agenten bygger listan i bakgrunden, utan utkast och utan utskick. Den syns här medan den byggs och räknas mot er dagliga budget.", en: "The agent builds the list in the background, with no drafts and no sending. It shows here while it builds and counts against your daily budget." })}
                </span>
                {/* Testlägets rad, i samma sammanfattning (steg 7 C). */}
                <Testlagesrad slag="lista" bas={bas} />
              </div>
              <div role="status">{fel ? <Banner status="error" container="card" title={fel} /> : null}</div>
            </form>
          </LayoutContent>
        }
        footer={
          <LayoutFooter>
            <HStack justify="end" gap={2}>
              <Button label={text({ sv: "Avbryt", en: "Cancel" })} variant="ghost" isDisabled={sparar} onClick={stang} />
              <Button
                type="submit"
                form="crm-bestall-lista"
                variant="primary"
                label={text({ sv: "Beställ listan", en: "Order the list" })}
                isLoading={sparar}
                isDisabled={!ratt.far || testgrans.slut}
                tooltip={ratt.skal ?? (testgrans.slut ? taket(testgrans) : undefined)}
              />
            </HStack>
          </LayoutFooter>
        }
      />
    </Dialog>
  );
}

// ---------------------------------------------------------------------------------------------
// Kombinera listor (LR-123)
// ---------------------------------------------------------------------------------------------

const KONTAKTFILTER: { v: Kontaktfilter; namn: Localized }[] = [
  { v: "alla", namn: { sv: "Alla rader", en: "All rows" } },
  { v: "telefon", namn: { sv: "Med telefon", en: "With phone" } },
  { v: "mejl", namn: { sv: "Med mejl", en: "With email" } },
  { v: "bada", namn: { sv: "Med både telefon och mejl", en: "With both phone and email" } }
];

function KombineraDialog({ oppen, listor, skriv, stang, klar }: Readonly<{ oppen: boolean; listor: Lista[]; skriv: Skrivratt; stang: () => void; klar: (besked: string) => void }>) {
  const { text, locale } = useLocale();
  const [titel, setTitel] = useState("");
  const [filter, setFilter] = useState<Kontaktfilter>("alla");
  const [titelfel, setTitelfel] = useState<string | null>(null);
  const [fel, setFel] = useState<string | null>(null);
  const [sparar, setSparar] = useState(false);
  useEffect(() => {
    if (!oppen) return;
    setTitelfel(null);
    setFel(null);
  }, [oppen]);
  const stangOmFri = () => {
    if (!sparar) stang();
  };
  const tal = (n: number) => n.toLocaleString(locale === "sv" ? "sv-SE" : "en-GB");

  async function skicka(e: React.FormEvent) {
    e.preventDefault();
    if (sparar || !skriv.far) return;
    if (!titel.trim()) {
      setTitelfel(text({ sv: "Ge den nya listan ett namn.", en: "Give the new list a name." }));
      return;
    }
    setSparar(true);
    setFel(null);
    try {
      const svar = await kombineraListor(titel.trim(), listor.map((l) => l.id), filter);
      setTitel("");
      const n = svar.items.length;
      const d = svar.dubbletter_bort;
      const rader = n === 1 ? text({ sv: "1 rad", en: "1 row" }) : text({ sv: `${tal(n)} rader`, en: `${tal(n)} rows` });
      const dubbletter = d === 1 ? text({ sv: "1 dubblett borttagen", en: "1 duplicate removed" }) : text({ sv: `${tal(d)} dubbletter borttagna`, en: `${tal(d)} duplicates removed` });
      klar(`${svar.list.titel}: ${rader}, ${dubbletter}.`);
    } catch (orsak) {
      setFel(felText(orsak, text));
    } finally {
      setSparar(false);
    }
  }

  return (
    <Dialog isOpen={oppen} onOpenChange={(o) => !o && stangOmFri()} purpose="form" width={560}>
      <Layout
        header={
          <DialogHeader
            title={text({ sv: `Kombinera ${listor.length} listor`, en: `Combine ${listor.length} lists` })}
            subtitle={text({ sv: "Dubbletter tas bort på organisationsnummer, annars på namnet. Källistorna rörs inte.", en: "Duplicates are removed by organisation number, otherwise by name. The source lists are left untouched." })}
            onOpenChange={(o) => !o && stangOmFri()}
          />
        }
        content={
          <LayoutContent>
            <form id="crm-kombinera" noValidate onSubmit={(e) => void skicka(e)} className="flex flex-col gap-5">
              <ul className="crm-kallkort flex max-h-[12rem] flex-col overflow-y-auto rounded-[16px] px-3 py-1.5" aria-label={text({ sv: "Listorna som kombineras", en: "The lists being combined" })}>
                {listor.map((l) => (
                  <li key={l.id} className="flex items-center gap-2 py-1.5">
                    <Objektikon ikon={ListIcon} ton="bla" storlek={20} />
                    <span className="min-w-0 flex-1 truncate text-[0.875rem] font-semibold text-ink">{l.titel}</span>
                    <span className="shrink-0 text-[0.8125rem] tabular-nums text-ink-muted">{typeof l.item_count === "number" ? (l.item_count === 1 ? text({ sv: "1 rad", en: "1 row" }) : text({ sv: `${tal(l.item_count)} rader`, en: `${tal(l.item_count)} rows` })) : null}</span>
                  </li>
                ))}
              </ul>
              <div className="grid gap-4 sm:grid-cols-2">
                <TextInput
                  label={text({ sv: "Namn på den nya listan", en: "Name of the new list" })}
                  placeholder={text({ sv: "Bygg i Västsverige", en: "Construction in western Sweden" })}
                  value={titel}
                  onChange={(v) => {
                    setTitel(v.slice(0, 200));
                    setTitelfel(null);
                  }}
                  isDisabled={sparar || !skriv.far}
                  status={titelfel ? { type: "error", message: titelfel } : undefined}
                  width="100%"
                />
                <Selector
                  label={text({ sv: "Kontaktväg", en: "Contact channel" })}
                  value={filter}
                  onChange={(v) => v && setFilter(v as Kontaktfilter)}
                  options={KONTAKTFILTER.map((f) => ({ value: f.v, label: text(f.namn) }))}
                  isDisabled={sparar || !skriv.far}
                  width="100%"
                />
              </div>
              <div role="status">{fel ? <Banner status="error" container="card" title={fel} /> : null}</div>
            </form>
          </LayoutContent>
        }
        footer={
          <LayoutFooter>
            <HStack justify="end" gap={2}>
              <Button label={text({ sv: "Avbryt", en: "Cancel" })} variant="ghost" isDisabled={sparar} onClick={stang} />
              <Button type="submit" form="crm-kombinera" variant="primary" label={text({ sv: "Kombinera", en: "Combine" })} isLoading={sparar} isDisabled={!skriv.far || listor.length < 2} tooltip={skriv.skal ?? undefined} />
            </HStack>
          </LayoutFooter>
        }
      />
    </Dialog>
  );
}

// ---------------------------------------------------------------------------------------------
// Kopiera eller flytta till en annan kund (LR-131, LR-132), bara plattformsadmin
// ---------------------------------------------------------------------------------------------

function TillKundDialog({
  lista,
  tillKund,
  besok,
  lasare,
  stang,
  klar
}: Readonly<{ lista: Lista; tillKund?: TillKund; besok: boolean; lasare: boolean; stang: () => void; klar: (besked: string, flyttad: boolean) => void }>) {
  const { text, locale } = useLocale();
  const [kunder, setKunder] = useState<{ slug: string; name: string }[] | null>(null);
  const [vald, setVald] = useState("");
  const [flytta, setFlytta] = useState(false);
  const [fel, setFel] = useState<string | null>(null);
  const [skickar, setSkickar] = useState(false);
  const tal = (n: number) => n.toLocaleString(locale === "sv" ? "sv-SE" : "en-GB");

  useEffect(() => {
    let avbruten = false;
    void (async () => {
      try {
        const svar = await fetch("/api/admin/kunder", { cache: "no-store" });
        const kropp = (await svar.json().catch(() => null)) as { tenants?: { slug?: string | null; name?: string | null }[] } | null;
        if (avbruten) return;
        if (!svar.ok || !kropp?.tenants) {
          setFel(text({ sv: "Kundlistan gick inte att hämta.", en: "The customer list could not be loaded." }));
          setKunder([]);
          return;
        }
        setKunder(
          kropp.tenants
            .filter((t): t is { slug: string; name: string } => Boolean(t.slug && t.name))
            .map((t) => ({ slug: t.slug, name: t.name }))
            .sort((a, b) => a.name.localeCompare(b.name, "sv"))
        );
      } catch {
        if (!avbruten) {
          setFel(text({ sv: "Kundlistan gick inte att hämta.", en: "The customer list could not be loaded." }));
          setKunder([]);
        }
      }
    })();
    return () => {
      avbruten = true;
    };
  }, [text]);

  // Kopian ändrar inget hos kunden man tittar på; flytten tar bort listan här och är stängd under ett kundbesök.
  const flyttSkal = lasare
    ? text({ sv: "Du har läsbehörighet. Du kan följa allt, men inte ändra något.", en: "You have read access. You can follow everything, but not change anything." })
    : besok
      ? text({ sv: "Du tittar som kunden: en flytt tar bort listan hos kunden och görs inte under ett kundbesök. Kopiera går.", en: "You are viewing as the customer: a move deletes the list at the customer and is not done during a customer visit. Copy works." })
      : null;

  async function skicka(e: React.FormEvent) {
    e.preventDefault();
    const kund = kunder?.find((k) => k.slug === vald);
    if (!kund || skickar || lasare) return;
    const f = flytta && !flyttSkal;
    setSkickar(true);
    setFel(null);
    try {
      const gor = tillKund ?? (await import("@/lib/actions/listor")).listaTillKund;
      const svar = await gor(lista.id, kund.slug, f);
      if (svar.error) {
        setFel(svar.felkod ? text(TILLKUNDFEL[svar.felkod]) : svar.error);
        return;
      }
      const n = svar.kopierade ?? 0;
      const u = svar.upptagna ?? 0;
      const rader = n === 1 ? text({ sv: "1 rad", en: "1 row" }) : text({ sv: `${tal(n)} rader`, en: `${tal(n)} rows` });
      const forr = u === 1 ? text({ sv: " 1 bolag fanns redan hos kunden och hoppades över.", en: " 1 company was already at the customer and was skipped." }) : u ? text({ sv: ` ${tal(u)} bolag fanns redan hos kunden och hoppades över.`, en: ` ${tal(u)} companies were already at the customer and were skipped.` }) : "";
      klar(
        svar.flyttad
          ? text({ sv: `${rader} flyttade till ${kund.name}.${forr}`, en: `${rader} moved to ${kund.name}.${forr}` })
          : text({ sv: `${rader} kopierade till ${kund.name}.${forr}`, en: `${rader} copied to ${kund.name}.${forr}` }),
        Boolean(svar.flyttad)
      );
    } catch {
      setFel(text({ sv: "Listan gick inte att föra över. Försök igen.", en: "The list could not be transferred. Try again." }));
    } finally {
      setSkickar(false);
    }
  }

  const stangOmFri = () => {
    if (!skickar) stang();
  };
  return (
    <Dialog isOpen onOpenChange={(o) => !o && stangOmFri()} purpose="form" width={560}>
      <Layout
        header={<DialogHeader title={text({ sv: "Kopiera eller flytta till kund", en: "Copy or move to customer" })} subtitle={lista.titel} onOpenChange={(o) => !o && stangOmFri()} />}
        content={
          <LayoutContent>
            <form id="crm-till-kund" noValidate onSubmit={(e) => void skicka(e)} className="flex flex-col gap-5">
              <Selector
                label={text({ sv: "Till kund", en: "To customer" })}
                placeholder={kunder === null ? text({ sv: "Hämtar kunder", en: "Loading customers" }) : text({ sv: "Välj kund", en: "Choose customer" })}
                value={vald}
                onChange={(v) => setVald(v ?? "")}
                options={(kunder ?? []).map((k) => ({ value: k.slug, label: `${k.name} (${k.slug})` }))}
                isDisabled={kunder === null || skickar}
                width="100%"
              />
              <CheckboxInput
                label={text({ sv: "Ta bort listan här när den kopierats", en: "Delete the list here once copied" })}
                description={flyttSkal ?? text({ sv: "Listan flyttas i stället för att kopieras.", en: "The list is moved instead of copied." })}
                value={flytta && !flyttSkal}
                onChange={setFlytta}
                isDisabled={Boolean(flyttSkal) || skickar}
              />
              <div className="crm-kallkort rounded-[16px] p-4 text-[0.875rem] leading-relaxed text-ink2">
                {text({
                  sv: "Bolagen, kontakterna, källorna och signalen följer med. Webbplatsbedömningen, länen, importens egna kolumner och listans utkast följer aldrig med, och en tilldelad listas skäl lämnas tomt. Bolag kunden redan har hoppas över.",
                  en: "The companies, contacts, sources and signal follow. The website assessment, the counties, the import's own columns and the list's drafts never follow, and an assigned list's reason is left empty. Companies the customer already has are skipped."
                })}
              </div>
              <div role="status">{fel ? <Banner status="error" container="card" title={fel} /> : null}</div>
            </form>
          </LayoutContent>
        }
        footer={
          <LayoutFooter>
            <HStack justify="end" gap={2}>
              <Button label={text({ sv: "Avbryt", en: "Cancel" })} variant="ghost" isDisabled={skickar} onClick={stang} />
              <Button
                type="submit"
                form="crm-till-kund"
                variant="primary"
                label={flytta && !flyttSkal ? text({ sv: "Flytta till kund", en: "Move to customer" }) : text({ sv: "Kopiera till kund", en: "Copy to customer" })}
                isLoading={skickar}
                isDisabled={!vald || lasare}
              />
            </HStack>
          </LayoutFooter>
        }
      />
    </Dialog>
  );
}
