"use client";

import { useCallback, useDeferredValue, useEffect, useMemo, useRef, useState } from "react";
import { Building2, CalendarClock, Download, Hash, Mail, NotebookPen, Phone, Plus, Radar, SearchX, Trash2, UserRound } from "lucide-react";
import { Badge } from "@astryxdesign/core/Badge";
import { Banner } from "@astryxdesign/core/Banner";
import { Button } from "@astryxdesign/core/Button";
import { Dialog, DialogHeader } from "@astryxdesign/core/Dialog";
import { DropdownMenu } from "@astryxdesign/core/DropdownMenu";
import { EmptyState } from "@astryxdesign/core/EmptyState";
import { Icon } from "@astryxdesign/core/Icon";
import { IconButton } from "@astryxdesign/core/IconButton";
import { Layout, LayoutContent, LayoutFooter } from "@astryxdesign/core/Layout";
import { Pagination } from "@astryxdesign/core/Pagination";
import { Selector } from "@astryxdesign/core/Selector";
import { HStack } from "@astryxdesign/core/Stack";
import { Table, pixel, proportional, type TableColumn, type TablePlugin } from "@astryxdesign/core/Table";
import { Text } from "@astryxdesign/core/Text";
import { TextArea } from "@astryxdesign/core/TextArea";
import { TextInput } from "@astryxdesign/core/TextInput";
import { useToast } from "@astryxdesign/core/Toast";
import { SIDSTORLEK, useSida } from "@/components/leads/sidindelning";
import { Bekraftelse } from "@/components/crm/app/iris/Bekraftelse";
import { Cellfalt } from "@/components/crm/app/Cellfalt";
import { useTestlage } from "@/components/crm/app/testlage/kalla";
import { Testlagesrad, useTaketText, useTestlagesgrans } from "@/components/crm/app/testlage/TestlageKalla";
import { Kolumnrubrik, Prick, Tabellskelett, useMedel, useSkrivratt, useSmal, type Skrivratt } from "@/components/crm/app/kit";
import { Felruta, Sida } from "@/components/crm/app/Sida";
import { useDashboard } from "@/components/dashboard/DashboardContext";
import { EXPORT_SKAL, useTestlageratt } from "@/components/crm/app/testlage/ratt";
import { mejlaOss } from "@/components/marketing/copy";
import { CrmFel } from "@/lib/crm/api";
import { bestallLista, type Lista } from "@/lib/crm/iris/listor";
import { FALTNAMN, SALJFEL, SALJSTATUS, SALJ_EXEMPEL, SERVERKALLA, minneskalla, type Saljkalla } from "@/lib/crm/iris/saljlista";
import { useLocale, type Localized } from "@/lib/i18n";
import { SALJLISTA_FALT, byggSaljCsv, dagarSedan, dubblettnycklar, idagLokalt, telefonlank, type Saljfalt, type Saljrad, type Saljstatus, type Saljsvar } from "@/lib/leads/saljlista";

type Filter = "alla" | "aldrig" | "vecka" | "gammal";
type Ordning = "nya" | "kontakt" | "langst" | "namn";

const FILTER: { v: Filter; namn: Localized }[] = [
  { v: "alla", namn: { sv: "Alla", en: "All" } },
  { v: "aldrig", namn: { sv: "Ej kontaktade", en: "Not contacted" } },
  { v: "vecka", namn: { sv: "Kontaktade senaste 7 dagarna", en: "Contacted in the last 7 days" } },
  { v: "gammal", namn: { sv: "Över 30 dagar sedan", en: "Over 30 days ago" } }
];
const ORDNING: { v: Ordning; namn: Localized }[] = [
  { v: "nya", namn: { sv: "Senast tillagda", en: "Recently added" } },
  { v: "kontakt", namn: { sv: "Senast kontaktad", en: "Last contacted" } },
  { v: "langst", namn: { sv: "Längst sedan kontakt", en: "Longest since contact" } },
  { v: "namn", namn: { sv: "Företagsnamn A till Ö", en: "Company name A to Z" } }
];

const statusInfo = (s: Saljstatus) => SALJSTATUS.find((x) => x.v === s) ?? null;

/** Fältens längd, samma tak som serverns normalisering (lib/leads/saljlista.ts), i tabellen och på korten. */
const MAXLANGD: Record<Saljfalt, number> = { foretagsnamn: 200, orgnr: 20, kontaktperson: 200, kontaktnummer: 50, kontaktmail: 254, senast_kontaktad: 10, anteckningar: 5000 };

/**
 * Radens färg efter status också i tabellen (LK-150), som på telefonens kort: raden bär statusen som
 * `data-saljstatus`, och crm-vyer.css ger den objektfärgens platta.
 */
const RADFARG: TablePlugin<Saljrad> = {
  rowModel: "flat",
  transformBodyRow: (props, rad) => (rad.status ? { ...props, htmlProps: { ...props.htmlProps, "data-saljstatus": rad.status } as typeof props.htmlProps } : props)
};

/** En lagom kontroll av adressen innan Mejla erbjuds: något@något.något. */
const mejllank = (adress: string) => (/^[^\s@]+@[^\s@]+\.[^\s@]+$/.test(adress.trim()) ? `mailto:${adress.trim()}` : null);

/**
 * Iris › Listor › Säljlista (steg 4.9, LK-117 till LK-151): CRM:et över bolagen
 * man ringt, som kalkylarket det ersätter. Varje cell redigeras i tabellen
 * (`Cellfalt`) och sparas när fältet lämnas; statusen väljs i radens första
 * kolumn. Beteendet följer dagens `components/leads/Saljlista.tsx`.
 *
 * Grinden: tillägget `leadlists` och kundens egen arbetsyta (aldrig ett
 * kundbesök: vyn finns då inte alls, LR-120). Utan tillägget visas tillvalet
 * med en demo ur minnet; demon är öppen med påhittade bolag. Läsrollen ser
 * listan men kan inte ändra den.
 */
export function SaljlistaSida({
  vyval,
  kalla,
  bas,
  listor,
  hamtaListor
}: Readonly<{
  vyval: React.ReactNode;
  kalla?: Saljkalla;
  bas: string;
  /** Listorna ur `/leads/listor`: beställningen till säljlistan står där med sitt läge (LK-118). */
  listor: Lista[] | null;
  hamtaListor: () => Promise<Lista[] | null>;
}>) {
  const { text } = useLocale();
  const { addons, isDemo, vy, arLasare } = useDashboard();
  const demovy = isDemo || vy === "demo";
  const [utforskar, setUtforskar] = useState(false);
  const [demokalla] = useState(() => minneskalla(SALJ_EXEMPEL));

  if (!demovy && !addons.includes("leadlists") && !utforskar) {
    return (
      <Sida objekt="listor" rubrik={text({ sv: "Listor", en: "Lists" })} vyrad={vyval}>
        <div className="py-12">
          <EmptyState
            icon={<Icon icon={Phone} size="lg" color="secondary" />}
            title={text({ sv: "Säljlistan ingår i tillägget Leadslistor", en: "The sales list is part of the Lead lists add-on" })}
            description={text({
              sv: "Håll ordning på bolagen ni ringt: kontaktuppgifter, senaste samtalet och status för sålt, väntar på signering, nej och ej svar. Hör av dig så slår vi på det.",
              en: "Keep track of the companies you have called: contact details, the latest call and a status for sold, awaiting signing, no and no answer. Get in touch and we will turn it on."
            })}
            actions={
              <>
                <Button label={text({ sv: "Utforska i demo", en: "Explore in demo" })} variant="secondary" onClick={() => setUtforskar(true)} />
                <Button label={text({ sv: "Hör av dig om leadslistor", en: "Ask us about lead lists" })} variant="ghost" href={mejlaOss(text({ sv: "Tillägg: Leadslistor", en: "Add-on: Lead lists" }))} />
              </>
            }
          />
        </div>
      </Sida>
    );
  }
  const demo = demovy || utforskar;
  return (
    <Saljtabell
      vyval={vyval}
      kalla={demo ? demokalla : (kalla ?? SERVERKALLA)}
      demo={demo}
      las={arLasare}
      bas={bas}
      listor={listor}
      hamtaListor={hamtaListor}
      stangDemo={utforskar ? () => setUtforskar(false) : undefined}
    />
  );
}

function Saljtabell({
  vyval,
  kalla,
  demo,
  las,
  bas,
  listor,
  hamtaListor,
  stangDemo
}: Readonly<{
  vyval: React.ReactNode;
  kalla: Saljkalla;
  demo: boolean;
  las: boolean;
  bas: string;
  listor: Lista[] | null;
  hamtaListor: () => Promise<Lista[] | null>;
  stangDemo?: () => void;
}>) {
  const { text, locale } = useLocale();
  const smal = useSmal();
  const medel = useMedel();
  const visa = useToast();
  const sprak = locale === "sv" ? "sv-SE" : "en-GB";
  const tal = useCallback((n: number) => n.toLocaleString(sprak), [sprak]);
  // Säljlistan är kundens egen: läsrollen läser. (Kundbesöket når aldrig hit, LR-120.)
  const skriv: Skrivratt = useSkrivratt();
  // Testläget (TESTLAGE.md § 1.5): CSV:n byggs i webbläsaren, så knappen är det enda låset.
  const exportratt = useTestlageratt(EXPORT_SKAL);
  const lasSkal = skriv.skal ?? undefined;
  const lasning = las || !skriv.far;

  const [rader, setRader] = useState<Saljrad[] | null>(null);
  const [laddfel, setLaddfel] = useState<string | null>(null);
  const [fel, setFel] = useState<string | null>(null);
  const [pagaende, setPagaende] = useState(0);
  const [harSparat, setHarSparat] = useState(false);
  const [idag, setIdag] = useState("");
  useEffect(() => setIdag(idagLokalt()), []);

  const felText = useCallback((s: { fel: keyof typeof SALJFEL }) => text(SALJFEL[s.fel]), [text]);
  const hamta = useCallback(async () => {
    setLaddfel(null);
    try {
      const svar = await kalla.hamta();
      if (svar.ok) setRader(svar.data);
      else setLaddfel(felText(svar));
    } catch {
      setLaddfel(text({ sv: "Säljlistan kunde inte hämtas.", en: "The sales list could not be loaded." }));
    }
  }, [kalla, felText, text]);
  useEffect(() => {
    void hamta();
  }, [hamta]);

  /** En skrivning med sparstatus; svarar med svaret, eller null vid nätverksfel. */
  const skrivning = useCallback(
    async <D,>(gor: () => Promise<Saljsvar<D>>): Promise<Saljsvar<D> | null> => {
      setPagaende((n) => n + 1);
      setFel(null);
      try {
        const svar = await gor();
        if (!svar.ok) setFel(felText(svar));
        else setHarSparat(true);
        return svar;
      } catch {
        setFel(text(SALJFEL.databasfel));
        return null;
      } finally {
        setPagaende((n) => n - 1);
      }
    },
    [felText, text]
  );

  const uppdatera = useCallback(
    async (id: string, namn: Saljfalt, varde: string): Promise<string | null> => {
      const svar = await skrivning(() => kalla.uppdatera(id, namn, varde));
      if (svar?.ok) {
        setRader((nu) => nu?.map((r) => (r.id === id ? svar.data : r)) ?? nu);
        return null;
      }
      return svar && !svar.ok ? felText(svar) : text(SALJFEL.databasfel);
    },
    [kalla, skrivning, felText, text]
  );
  const sattStatus = useCallback(
    async (id: string, status: Saljstatus) => {
      const svar = await skrivning(() => kalla.sattStatus(id, status));
      if (svar?.ok) setRader((nu) => nu?.map((r) => (r.id === id ? svar.data : r)) ?? nu);
    },
    [kalla, skrivning]
  );

  // ---- Sök, filter och ordning (LK-117) ------------------------------------------------
  const [sok, setSok] = useState("");
  const sokord = useDeferredValue(sok.trim().toLowerCase());
  const [filter, setFilter] = useState<Filter>("alla");
  const [ordning, setOrdning] = useState<Ordning>("nya");
  const dagar = useCallback((r: Saljrad) => (r.senast_kontaktad && idag ? dagarSedan(r.senast_kontaktad, idag) : null), [idag]);
  const iFilter = useCallback(
    (r: Saljrad, f: Filter) => {
      const d = dagar(r);
      if (f === "aldrig") return !r.senast_kontaktad;
      if (f === "vecka") return d !== null && d >= 0 && d <= 7;
      if (f === "gammal") return d !== null && d > 30;
      return true;
    },
    [dagar]
  );
  const antal = useMemo(() => Object.fromEntries(FILTER.map((f) => [f.v, (rader ?? []).filter((r) => iFilter(r, f.v)).length])) as Record<Filter, number>, [rader, iFilter]);
  const synliga = useMemo(() => {
    const siffror = sokord.replace(/\D/g, "");
    const urval = (rader ?? []).filter((r) => {
      if (!iFilter(r, filter)) return false;
      if (!sokord) return true;
      if ([r.foretagsnamn, r.orgnr, r.kontaktperson, r.kontaktnummer, r.kontaktmail, r.anteckningar].join(" ").toLowerCase().includes(sokord)) return true;
      // "0701740641" hittar "070-174 06 41", och org.nr med bindestreck (från fyra siffror).
      return siffror.length >= 4 && [r.orgnr, r.kontaktnummer].some((v) => v.replace(/\D/g, "").includes(siffror));
    });
    const k = (r: Saljrad) => r.senast_kontaktad ?? "";
    return [...urval].sort((a, b) => {
      if (ordning === "namn") return a.foretagsnamn.localeCompare(b.foretagsnamn, "sv");
      if (ordning === "kontakt") return k(b).localeCompare(k(a)) || b.created_at.localeCompare(a.created_at);
      if (ordning === "langst") return k(a).localeCompare(k(b)) || a.created_at.localeCompare(b.created_at);
      return b.created_at.localeCompare(a.created_at);
    });
  }, [rader, sokord, filter, ordning, iFilter]);
  const sidor = useSida(synliga.length, `${filter}|${sokord}|${ordning}`);
  const sidansRader = useMemo(() => synliga.slice(sidor.fran, sidor.till), [synliga, sidor.fran, sidor.till]);

  // ---- Export (LK-150) ------------------------------------------------------------------
  function exportera() {
    if (!synliga.length || !exportratt.far) return;
    const rubriker = [...SALJLISTA_FALT.map((n) => text(FALTNAMN[n])), text({ sv: "Status", en: "Status" })];
    const csv = byggSaljCsv(synliga, rubriker, (r) => {
      const s = statusInfo(r.status);
      return s ? text(s.namn) : "";
    });
    const blob = new Blob([csv], { type: "text/csv;charset=utf-8" });
    const url = URL.createObjectURL(blob);
    const a = document.createElement("a");
    a.href = url;
    a.download = `snajp-saljlista-${idagLokalt()}.csv`;
    document.body.appendChild(a);
    a.click();
    a.remove();
    URL.revokeObjectURL(url);
  }

  // ---- Lägg till, ta bort och beställ -----------------------------------------------------
  const [ny, setNy] = useState(false);
  const [taBort, setTaBort] = useState<Saljrad | null>(null);
  const [tarBort, setTarBort] = useState(false);
  const [bestall, setBestall] = useState(false);
  const [statusbesked, setStatusbesked] = useState("");
  async function bekraftaBorttagning() {
    if (!taBort || tarBort) return;
    setTarBort(true);
    const r = taBort;
    const svar = await skrivning(() => kalla.taBort(r.id));
    setTarBort(false);
    setTaBort(null);
    if (svar?.ok) {
      setRader((nu) => nu?.filter((x) => x.id !== r.id) ?? nu);
      const t = text({ sv: `${r.foretagsnamn} är borttaget ur säljlistan.`, en: `${r.foretagsnamn} is removed from the sales list.` });
      setStatusbesked(t);
      visa({ body: t, uniqueID: "iris-saljlista" });
    }
  }

  // Beställningen till säljlistan (LK-118): listan med `kalla=saljlista` står i /leads/listor och bär
  // läget även efter en omladdning. Medan den byggs hämtar vyn om listorna och, när den är klar, raderna.
  // Utfallet läses ur raderna: backenden skriver "Ur beställningen ”titel”." först i anteckningen på
  // varje bolag den lägger hit (leads.py:saljlista_kvalificerade), så det står kvar efter en omladdning.
  const senaste = useMemo(
    () => (listor ?? []).filter((l) => l.kalla === "saljlista").sort((a, b) => (b.created_at ?? "").localeCompare(a.created_at ?? ""))[0] ?? null,
    [listor]
  );
  const bestallningPagar = senaste != null && (senaste.status === "bestalld" || senaste.status === "byggs");
  const forraStatus = useRef<string | null>(null);
  useEffect(() => {
    if (!bestallningPagar || demo) return;
    let vantar = false;
    const id = window.setInterval(() => {
      if (document.hidden || vantar) return;
      vantar = true;
      void hamtaListor().finally(() => {
        vantar = false;
      });
    }, 5000);
    return () => window.clearInterval(id);
  }, [bestallningPagar, demo, hamtaListor]);
  useEffect(() => {
    const s = senaste?.status ?? null;
    if (forraStatus.current && forraStatus.current !== "klar" && s === "klar") void hamta();
    forraStatus.current = s;
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [senaste?.status, senaste?.id]);
  const urBestallningen = useMemo(() => {
    if (!senaste || senaste.status !== "klar" || !rader) return null;
    // Backendens märkning ("Ur beställningen ”titel”."), ingen text att visa: läses med ett mönster utan
    // svenska bokstäver, så att språkgrinden (INV-COPY-001) inte tar den för en etikett.
    const BORJAN = /^Ur best.llningen ./u;
    return rader.filter((r) => {
      const m = BORJAN.exec(r.anteckningar);
      if (!m) return false;
      const rest = r.anteckningar.slice(m[0].length);
      return rest.startsWith(senaste.titel) && /^.\./u.test(rest.slice(senaste.titel.length));
    }).length;
  }, [senaste, rader]);
  // Utfallet står kvar en vecka efter att körningen blev klar, tills det stängs (en bekvämlighet i den här webbläsaren).
  const STANGD_NYCKEL = "snajp.crm.saljlista.bestallning-stangd";
  const [stangdBestallning, setStangdBestallning] = useState<string | null>(null);
  useEffect(() => {
    try {
      setStangdBestallning(window.localStorage.getItem(STANGD_NYCKEL));
    } catch {
      // Lagringen kan vara avstängd: då står utfallet kvar tills det stängs i den här visningen.
    }
  }, []);
  const stangBestallning = (id: string) => {
    setStangdBestallning(id);
    try {
      window.localStorage.setItem(STANGD_NYCKEL, id);
    } catch {
      // Se ovan.
    }
  };
  const klarAt = Date.parse(senaste?.completed_at ?? senaste?.created_at ?? "");
  const visaUtfall = senaste != null && urBestallningen != null && stangdBestallning !== senaste.id && Number.isFinite(klarAt) && Date.now() - klarAt < 7 * 86_400_000;

  // ---- Delarna ------------------------------------------------------------------------------
  /**
   * Kolumnerna i 1440 (orkestratorns bildgranskning 2026-11-29): tabellen ryms i bladet och inget kapas
   * medan en annan kolumn har plats. Företag och org.nr står i en kolumn, kontaktperson och mejl i en
   * (två rader, som Bolags namn och ort), Ring och Mejla är ikonknappar bredvid värdet, och datumet står
   * utan extra text: hur länge sedan står i filtret Över 30 dagar sedan och på telefonens kort.
   */
  const kolumner = useMemo<TableColumn<Saljrad>[]>(
    () => [
      { key: "status", header: <span className="sr-only">{text({ sv: "Status", en: "Status" })}</span>, width: pixel(64), renderCell: (r) => <Statusval rad={r} lasning={lasning} lasSkal={lasSkal} satt={sattStatus} /> },
      {
        key: "foretagsnamn",
        header: <Kolumnrubrik ikon={Building2}>{text({ sv: "Företag och org.nr", en: "Company and reg. no." })}</Kolumnrubrik>,
        width: proportional(1, { minWidth: 180 }),
        renderCell: (r) => (
          <span className="flex min-w-0 flex-col gap-0.5 py-1.5">
            <Cellfalt etikett={`${text(FALTNAMN.foretagsnamn)}, ${r.foretagsnamn}`} varde={r.foretagsnamn} las={lasning} lasSkal={lasSkal} maxLangd={MAXLANGD.foretagsnamn} spara={(v) => uppdatera(r.id, "foretagsnamn", v)} />
            <Cellfalt etikett={`${text(FALTNAMN.orgnr)}, ${r.foretagsnamn}`} varde={r.orgnr} las={lasning} lasSkal={lasSkal} maxLangd={MAXLANGD.orgnr} platshallare={text({ sv: "Org.nr", en: "Reg. no." })} dampad spara={(v) => uppdatera(r.id, "orgnr", v)} />
          </span>
        )
      },
      {
        key: "kontakt",
        header: <Kolumnrubrik ikon={UserRound}>{text({ sv: "Kontakt och mejl", en: "Contact and email" })}</Kolumnrubrik>,
        width: proportional(1.3, { minWidth: 220 }),
        renderCell: (r) => (
          <span className="flex min-w-0 flex-col gap-0.5 py-1.5">
            <Cellfalt etikett={`${text(FALTNAMN.kontaktperson)}, ${r.foretagsnamn}`} varde={r.kontaktperson} las={lasning} lasSkal={lasSkal} maxLangd={MAXLANGD.kontaktperson} spara={(v) => uppdatera(r.id, "kontaktperson", v)} />
            <span className="flex min-w-0 items-center gap-1">
              <span className="min-w-0 flex-1">
                <Cellfalt etikett={`${text(FALTNAMN.kontaktmail)}, ${r.foretagsnamn}`} typ="email" varde={r.kontaktmail} las={lasning} lasSkal={lasSkal} maxLangd={MAXLANGD.kontaktmail} platshallare={text({ sv: "Mejl", en: "Email" })} dampad spara={(v) => uppdatera(r.id, "kontaktmail", v)} />
              </span>
              <Mejla rad={r} />
            </span>
          </span>
        )
      },
      {
        key: "kontaktnummer",
        header: <Kolumnrubrik ikon={Phone}>{text({ sv: "Nummer", en: "Number" })}</Kolumnrubrik>,
        width: pixel(168),
        renderCell: (r) => (
          <span className="flex min-w-0 items-center gap-1">
            <span className="min-w-0 flex-1">
              <Cellfalt etikett={`${text(FALTNAMN.kontaktnummer)}, ${r.foretagsnamn}`} typ="tel" varde={r.kontaktnummer} las={lasning} lasSkal={lasSkal} maxLangd={MAXLANGD.kontaktnummer} spara={(v) => uppdatera(r.id, "kontaktnummer", v)} />
            </span>
            <Ring rad={r} />
          </span>
        )
      },
      {
        key: "senast",
        header: <Kolumnrubrik ikon={CalendarClock}>{text(FALTNAMN.senast_kontaktad)}</Kolumnrubrik>,
        width: pixel(192),
        renderCell: (r) => <Kontaktdag rad={r} idag={idag} lasning={lasning} lasSkal={lasSkal} kompakt spara={(v) => uppdatera(r.id, "senast_kontaktad", v)} />
      },
      {
        key: "anteckningar",
        header: <Kolumnrubrik ikon={NotebookPen}>{text({ sv: "Anteckningar", en: "Notes" })}</Kolumnrubrik>,
        width: proportional(1.2, { minWidth: 180 }),
        renderCell: (r) => <Cellfalt etikett={`${text(FALTNAMN.anteckningar)}, ${r.foretagsnamn}`} typ="fritext" varde={r.anteckningar} las={lasning} lasSkal={lasSkal} maxLangd={MAXLANGD.anteckningar} spara={(v) => uppdatera(r.id, "anteckningar", v)} />
      },
      {
        key: "bort",
        header: <span className="sr-only">{text({ sv: "Ta bort", en: "Delete" })}</span>,
        width: pixel(64),
        renderCell: (r) => (
          <IconButton
            label={text({ sv: `Ta bort ${r.foretagsnamn}`, en: `Delete ${r.foretagsnamn}` })}
            icon={<Icon icon={Trash2} size="sm" />}
            variant="ghost"
            size="sm"
            isDisabled={lasning}
            tooltip={lasning ? lasSkal : undefined}
            onClick={() => setTaBort(r)}
          />
        )
      }
    ],
    [text, lasning, lasSkal, sattStatus, uppdatera, idag]
  );

  const sparstatus = pagaende > 0 ? text({ sv: "Sparar", en: "Saving" }) : harSparat && !fel ? text({ sv: "Alla ändringar sparade", en: "All changes saved" }) : "";
  const fot = (
    <div className="crm-raknefot">
      <span>
        <span className="crm-raknefot-tal">{tal(synliga.length)}</span> <span className="crm-raknefot-etikett">{text({ sv: "av", en: "of" })}</span>{" "}
        <span className="crm-raknefot-tal">{tal(rader?.length ?? 0)}</span> <span className="crm-raknefot-etikett">{text({ sv: "företag", en: "companies" })}</span>
      </span>
      {sparstatus ? <span className="crm-raknefot-etikett">{sparstatus}</span> : null}
      {sidor.antalSidor > 1 ? (
        <span className="ml-auto">
          <Pagination page={sidor.sida + 1} onChange={(n) => sidor.setSida(n - 1)} totalItems={synliga.length} pageSize={SIDSTORLEK} variant="compact" size="sm" label={text({ sv: "Sidor", en: "Pages" })} />
        </span>
      ) : null}
    </div>
  );

  const tomt =
    (rader?.length ?? 0) > 0 ? (
      <EmptyState
        icon={<Icon icon={SearchX} size="lg" color="secondary" />}
        title={text({ sv: "Inga företag matchar sökningen eller filtret", en: "No companies match the search or filter" })}
        actions={
          <Button
            label={text({ sv: "Rensa", en: "Clear" })}
            variant="secondary"
            onClick={() => {
              setSok("");
              setFilter("alla");
            }}
          />
        }
      />
    ) : (
      <EmptyState
        icon={<Icon icon={Phone} size="lg" color="secondary" />}
        title={text({ sv: "Inga företag i listan än", en: "No companies in the list yet" })}
        description={text({ sv: "Lägg till det första bolaget du ringer, eller beställ en leads-lista hit.", en: "Add the first company you call, or order a lead list here." })}
        actions={<Button label={text({ sv: "Lägg till företag", en: "Add company" })} variant="secondary" isDisabled={lasning} tooltip={lasning ? lasSkal : undefined} onClick={() => setNy(true)} />}
      />
    );

  const bestallningsrad = (() => {
    if (demo || !senaste) return null;
    if (bestallningPagar) {
      return (
        <Banner
          status="info"
          container="card"
          title={text({ sv: `Beställningen ${senaste.titel} pågår`, en: `The order ${senaste.titel} is in progress` })}
          description={text({ sv: "Bolagen läggs här i säljlistan när körningen är klar, och du kan lämna sidan under tiden.", en: "The companies are added to this sales list when the run finishes, and you can leave the page meanwhile." })}
          endContent={<Prick ton="ockra" pulserar />}
        />
      );
    }
    if (senaste.status === "fel") {
      return <Banner status="error" container="card" title={text({ sv: `Beställningen ${senaste.titel} föll`, en: `The order ${senaste.titel} failed` })} description={senaste.felorsak ?? undefined} />;
    }
    if (visaUtfall && urBestallningen != null) {
      const n = urBestallningen;
      return (
        <Banner
          status={n > 0 ? "success" : "warning"}
          container="card"
          title={
            n > 0
              ? n === 1
                ? text({ sv: `Beställningen ${senaste.titel} är klar: 1 bolag ur den står i säljlistan.`, en: `The order ${senaste.titel} is done: 1 company from it is in the sales list.` })
                : text({ sv: `Beställningen ${senaste.titel} är klar: ${tal(n)} bolag ur den står i säljlistan.`, en: `The order ${senaste.titel} is done: ${tal(n)} companies from it are in the sales list.` })
              : text({ sv: `Beställningen ${senaste.titel} är klar, men inget bolag ur den står i säljlistan.`, en: `The order ${senaste.titel} is done, but no company from it is in the sales list.` })
          }
          description={n > 0 ? text({ sv: "Bolagen bär beställningens namn först i anteckningen.", en: "The companies carry the order's name first in the notes." }) : text({ sv: "Bara bolag med org.nr, kontaktperson, nummer och mejl läggs hit.", en: "Only companies with reg. no., contact person, number and email are added here." })}
          endContent={<Button size="sm" variant="ghost" label={text({ sv: "Stäng", en: "Close" })} onClick={() => stangBestallning(senaste.id)} />}
        />
      );
    }
    return null;
  })();

  const filterSelector = (
    <Selector
      label={text({ sv: "Filtrera på kontakt", en: "Filter by contact" })}
      isLabelHidden
      variant={filter === "alla" ? "ghost" : "secondary"}
      size="md"
      value={filter}
      onChange={(v) => v && setFilter(v as Filter)}
      options={FILTER.map((f) => ({ value: f.v, label: `${text(f.namn)}  ${tal(antal[f.v] ?? 0)}` }))}
    />
  );

  return (
    <>
      <Sida
        objekt="listor"
        rubrik={text({ sv: "Listor", en: "Lists" })}
        antal={rader ? tal(rader.length) : undefined}
        atgarder={
          <>
            {<Button label={text({ sv: "Exportera CSV", en: "Export CSV" })} isIconOnly={medel} variant="ghost" icon={<Icon icon={Download} size="sm" />} isDisabled={!synliga.length || !exportratt.far} tooltip={exportratt.skal ?? undefined} onClick={exportera} />}
            {demo ? null : <Button label={text({ sv: "Beställ leads-lista", en: "Order a lead list" })} isIconOnly={medel} variant="secondary" icon={<Icon icon={Radar} size="sm" />} isDisabled={lasning || bestallningPagar} tooltip={lasning ? lasSkal : bestallningPagar ? text({ sv: "En beställning pågår redan", en: "An order is already running" }) : undefined} onClick={() => setBestall(true)} />}
            <Button label={text({ sv: "Lägg till företag", en: "Add company" })} variant="primary" icon={<Icon icon={Plus} size="sm" />} isDisabled={lasning} tooltip={lasning ? lasSkal : undefined} onClick={() => setNy(true)} />
          </>
        }
        vyrad={vyval}
        vyradHoger={
          <div className="flex w-full flex-wrap items-center gap-2 sm:w-auto sm:flex-nowrap">
            <div className="w-full min-w-0 sm:w-[252px] sm:flex-none">
              <TextInput type="search" label={text({ sv: "Sök i säljlistan", en: "Search the sales list" })} isLabelHidden placeholder={text({ sv: "Företag, person eller nummer", en: "Company, person or number" })} startIcon="search" hasClear value={sok} onChange={setSok} width="100%" controlClassName="crm-sokfalt" />
            </div>
            {filterSelector}
            <Selector label={text({ sv: "Sortera", en: "Sort" })} isLabelHidden variant="ghost" size="md" value={ordning} onChange={(v) => v && setOrdning(v as Ordning)} options={ORDNING.map((o) => ({ value: o.v, label: text(o.namn) }))} />
          </div>
        }
      >
        <div className="crm-bolag">
          <div role="status" className="sr-only">
            {statusbesked}
          </div>
          {/* Sparstatusen har en egen region, så att den inte byter ut ett besked om en borttagning eller ett tillägg. */}
          <div role="status" className="sr-only">
            {sparstatus}
          </div>
          <div className="flex flex-wrap items-center gap-x-5 gap-y-2 px-4 pb-1 pt-3 sm:px-6">
            {demo ? (
              <Badge variant="yellow" label={text({ sv: "Demo", en: "Demo" })} />
            ) : las ? (
              <Badge variant="neutral" label={text({ sv: "Läsbehörighet", en: "Read-only" })} />
            ) : (
              <Badge variant="neutral" label={text({ sv: "Ingår i Leadslistor", en: "Included in Lead lists" })} />
            )}
            {/* Förklaringen av statusfärgerna står alltid framme (LK-150). */}
            {SALJSTATUS.map((s) => (
              <span key={s.v} className="inline-flex items-center gap-1.5 text-[0.8125rem] text-ink-muted">
                <Prick ton={s.ton} />
                {text(s.namn)}
              </span>
            ))}
            {stangDemo ? <Button size="sm" variant="ghost" label={text({ sv: "Stäng demon", en: "Close the demo" })} onClick={stangDemo} /> : null}
          </div>
          {demo ? <p className="px-4 pt-1 text-[0.875rem] text-ink-muted sm:px-6">{text({ sv: "Demon är ifylld med påhittade bolag. Ändringarna sparas inte.", en: "The demo is filled with fictional companies. Changes are not saved." })}</p> : null}
          {bestallningsrad ? <div className="px-4 pt-3 sm:px-6">{bestallningsrad}</div> : null}
          {fel ? (
            <div className="px-4 pt-3 sm:px-6">
              <Banner status="error" container="card" title={fel} endContent={<Button size="sm" variant="ghost" label={text({ sv: "Stäng", en: "Close" })} onClick={() => setFel(null)} />} />
            </div>
          ) : null}

          {laddfel ? (
            <div className="p-4 sm:p-6">
              <Felruta fel={new CrmFel({ sv: laddfel, en: laddfel }, 500, null)} igen={<Button size="sm" label={text({ sv: "Försök igen", en: "Try again" })} onClick={() => void hamta()} />} />
            </div>
          ) : !rader ? (
            <Tabellskelett rader={6} kolumner={smal ? 2 : 7} markering={false} label={text({ sv: "Hämtar säljlistan", en: "Loading the sales list" })} />
          ) : smal ? (
            synliga.length === 0 ? (
              <div className="py-10">{tomt}</div>
            ) : (
              <>
                {/* Telefon (LK-150): ett kort per bolag med numret överst att ringa från, samma fält och status.
                    Ingen Astryx List: kortet bär redigerbara fält, och ListItem läser upp beskrivningen som text. */}
                <ul className="flex flex-col gap-3 px-4 pt-3">
                  {sidansRader.map((r) => (
                    <li key={r.id} className={`crm-kallkort rounded-[16px] p-3 ${r.status ? `crm-saljrad-${r.status}` : ""}`}>
                      <div className="flex items-center gap-2">
                        <Statusval rad={r} lasning={lasning} lasSkal={lasSkal} satt={sattStatus} />
                        <span className="min-w-0 flex-1 truncate text-[0.9375rem] font-semibold text-ink">{r.foretagsnamn}</span>
                        <IconButton label={text({ sv: `Ta bort ${r.foretagsnamn}`, en: `Delete ${r.foretagsnamn}` })} icon={<Icon icon={Trash2} size="sm" />} variant="ghost" size="sm" isDisabled={lasning} tooltip={lasning ? lasSkal : undefined} onClick={() => setTaBort(r)} />
                      </div>
                      {telefonlank(r.kontaktnummer) ? (
                        <div className="pt-2">
                          <Button label={text({ sv: `Ring ${r.kontaktnummer}`, en: `Call ${r.kontaktnummer}` })} variant="secondary" size="md" icon={<Icon icon={Phone} size="sm" />} href={telefonlank(r.kontaktnummer) ?? undefined} width="100%" />
                        </div>
                      ) : null}
                      <div className="grid gap-1 pt-2">
                        {/* Fältet bär sitt namn själv (etikett med bolaget); den synliga texten bredvid läses inte upp en gång till. */}
                        {(["foretagsnamn", "orgnr", "kontaktperson", "kontaktnummer", "kontaktmail"] as Saljfalt[]).map((n) => (
                          <div key={n} className="grid grid-cols-[7.5rem_minmax(0,1fr)] items-center gap-2">
                            <span aria-hidden="true" className="text-[0.8125rem] text-ink-muted">{n === "orgnr" ? text({ sv: "Org.nr", en: "Reg. no." }) : text(FALTNAMN[n])}</span>
                            <span className="flex min-w-0 items-center gap-1">
                              <span className="min-w-0 flex-1">
                                <Cellfalt etikett={`${text(FALTNAMN[n])}, ${r.foretagsnamn}`} typ={n === "kontaktnummer" ? "tel" : n === "kontaktmail" ? "email" : "text"} varde={r[n] ?? ""} las={lasning} lasSkal={lasSkal} maxLangd={MAXLANGD[n]} spara={(v) => uppdatera(r.id, n, v)} />
                              </span>
                              {n === "kontaktmail" ? <Mejla rad={r} /> : null}
                            </span>
                          </div>
                        ))}
                        <div className="grid grid-cols-[7.5rem_minmax(0,1fr)] items-start gap-2">
                          <span aria-hidden="true" className="pt-2 text-[0.8125rem] text-ink-muted">{text(FALTNAMN.senast_kontaktad)}</span>
                          <Kontaktdag rad={r} idag={idag} lasning={lasning} lasSkal={lasSkal} spara={(v) => uppdatera(r.id, "senast_kontaktad", v)} />
                        </div>
                        <Cellfalt etikett={`${text(FALTNAMN.anteckningar)}, ${r.foretagsnamn}`} typ="fritext" varde={r.anteckningar} las={lasning} lasSkal={lasSkal} platshallare={text(FALTNAMN.anteckningar)} maxLangd={MAXLANGD.anteckningar} spara={(v) => uppdatera(r.id, "anteckningar", v)} />
                      </div>
                    </li>
                  ))}
                </ul>
                {fot}
              </>
            )
          ) : (
            <div className="crm-tabell crm-tabell-utan-val">
              <Table<Saljrad> data={sidansRader} columns={kolumner} idKey="id" density="balanced" dividers="rows" hasHover textOverflow="truncate" plugins={{ radfarg: RADFARG }} emptyState={<div className="py-12">{tomt}</div>} />
              {synliga.length > 0 ? fot : null}
            </div>
          )}
        </div>
      </Sida>

      <NyttForetag
        oppen={ny}
        rader={rader ?? []}
        stang={() => setNy(false)}
        spara={async (falt) => {
          const svar = await skrivning(() => kalla.laggTill(falt));
          if (svar?.ok) {
            setRader((nu) => [svar.data, ...(nu ?? [])]);
            const t = text({ sv: `${svar.data.foretagsnamn} är tillagt i säljlistan.`, en: `${svar.data.foretagsnamn} is added to the sales list.` });
            setStatusbesked(t);
            visa({ body: t, uniqueID: "iris-saljlista" });
            return null;
          }
          return svar && !svar.ok ? felText(svar) : text(SALJFEL.databasfel);
        }}
      />

      <BestallSaljlista
        oppen={bestall}
        bas={bas}
        stang={() => setBestall(false)}
        bestalld={() => {
          setBestall(false);
          void hamtaListor();
        }}
      />

      <Bekraftelse
        oppen={taBort != null}
        titel={text({ sv: "Företaget tas bort ur säljlistan:", en: "The company is removed from the sales list:" })}
        poster={taBort ? [{ id: taBort.id, namn: taBort.foretagsnamn, under: taBort.kontaktperson || taBort.kontaktnummer || null }] : []}
        forklaring={text({ sv: "Det går inte att ångra.", en: "This cannot be undone." })}
        handling={text({ sv: "Ta bort", en: "Delete" })}
        farlig
        upptagen={tarBort}
        bekrafta={() => void bekraftaBorttagning()}
        stang={() => setTaBort(null)}
      />
    </>
  );
}

/** Statusen som prick i radens första kolumn: en meny med de fyra färgerna och Ingen status. */
function Statusval({ rad, lasning, lasSkal, satt }: Readonly<{ rad: Saljrad; lasning: boolean; lasSkal?: string; satt: (id: string, s: Saljstatus) => void }>) {
  const { text } = useLocale();
  const aktiv = statusInfo(rad.status);
  const namn = aktiv ? text(aktiv.namn) : text({ sv: "Ingen status", en: "No status" });
  return (
    <DropdownMenu
      hasChevron={false}
      button={{
        label: text({ sv: `Status för ${rad.foretagsnamn}: ${namn}`, en: `Status for ${rad.foretagsnamn}: ${namn}` }),
        isIconOnly: true,
        variant: "ghost",
        size: "sm",
        icon: <Prick ton={aktiv?.ton ?? null} />,
        isDisabled: lasning,
        tooltip: lasning ? lasSkal : namn
      }}
      items={[
        ...SALJSTATUS.map((s) => ({ label: text(s.namn), icon: <Prick ton={s.ton} />, onClick: () => satt(rad.id, rad.status === s.v ? "" : s.v) })),
        { type: "divider" as const },
        { label: text({ sv: "Ingen status", en: "No status" }), icon: <Prick ton={null} />, onClick: () => satt(rad.id, "") }
      ]}
    />
  );
}

/** Ring: ikonknappen bredvid numret, när numret går att ringa. */
function Ring({ rad }: Readonly<{ rad: Saljrad }>) {
  const { text } = useLocale();
  const lank = telefonlank(rad.kontaktnummer);
  return lank ? <IconButton label={text({ sv: `Ring ${rad.foretagsnamn}`, en: `Call ${rad.foretagsnamn}` })} icon={<Icon icon={Phone} size="sm" />} variant="ghost" size="sm" href={lank} /> : null;
}

/** Mejla: ikonknappen bredvid mejlet, som Ring, när adressen ser ut som en adress. */
function Mejla({ rad }: Readonly<{ rad: Saljrad }>) {
  const { text } = useLocale();
  const lank = mejllank(rad.kontaktmail);
  return lank ? <IconButton label={text({ sv: `Mejla ${rad.foretagsnamn}`, en: `Email ${rad.foretagsnamn}` })} icon={<Icon icon={Mail} size="sm" />} variant="ghost" size="sm" href={lank} /> : null;
}

/**
 * Senast kontaktad: datumet och I dag med ett tryck. På telefonens kort står också hur länge sedan;
 * i tabellen (`kompakt`) bara datumet och I dag, så att cellen inte trängs.
 */
function Kontaktdag({ rad, idag, lasning, lasSkal, kompakt = false, spara }: Readonly<{ rad: Saljrad; idag: string; lasning: boolean; lasSkal?: string; kompakt?: boolean; spara: (v: string) => Promise<string | null> }>) {
  const { text } = useLocale();
  const d = rad.senast_kontaktad && idag ? dagarSedan(rad.senast_kontaktad, idag) : null;
  const relativ =
    d === null ? null : d === 0 ? text({ sv: "I dag", en: "Today" }) : d === 1 ? text({ sv: "I går", en: "Yesterday" }) : d < 0 ? text({ sv: `om ${-d} dagar`, en: `in ${-d} days` }) : text({ sv: `för ${d} dagar sedan`, en: `${d} days ago` });
  const iDag =
    idag && rad.senast_kontaktad !== idag && !lasning ? (
      <Button
        label={text({ sv: "I dag", en: "Today" })}
        tooltip={text({ sv: `Sätt senast kontaktad till i dag, ${rad.foretagsnamn}`, en: `Set last contacted to today, ${rad.foretagsnamn}` })}
        aria-label={text({ sv: `Sätt senast kontaktad till i dag, ${rad.foretagsnamn}`, en: `Set last contacted to today, ${rad.foretagsnamn}` })}
        variant="ghost"
        size="sm"
        onClick={() => void spara(idag)}
      />
    ) : null;
  const falt = <Cellfalt etikett={`${text({ sv: "Senast kontaktad", en: "Last contacted" })}, ${rad.foretagsnamn}`} typ="datum" varde={rad.senast_kontaktad ?? ""} las={lasning} lasSkal={lasSkal} spara={spara} />;
  if (kompakt) {
    return (
      <span className="flex min-w-0 flex-col items-start gap-0.5 py-1.5">
        <span className="w-full">{falt}</span>
        {iDag}
      </span>
    );
  }
  return (
    <span className="flex min-w-0 flex-col gap-0.5">
      {falt}
      <span className="flex items-center gap-1.5 pl-2">
        {relativ ? (
          <span className={`text-[0.75rem] ${d !== null && d > 30 ? "font-medium text-warning" : "text-ink-muted"}`}>{relativ}</span>
        ) : (
          <span className="text-[0.75rem] text-ink-muted">{text({ sv: "Ej kontaktad", en: "Not contacted" })}</span>
        )}
        {iDag}
      </span>
    </span>
  );
}

/**
 * Lägg till företag (LK-117, LK-149): en dialog som BolagFormular. Ett bolag som
 * redan står i listan (samma org.nr eller namn utan bolagsform) ger en varning
 * medan man skriver, och knappen heter då Lägg till ändå. Ett klick sparar: varningen
 * syns redan när man trycker. Servern stoppar inte dubbletter.
 */
function NyttForetag({ oppen, rader, stang, spara }: Readonly<{ oppen: boolean; rader: Saljrad[]; stang: () => void; spara: (falt: Record<Saljfalt, string>) => Promise<string | null> }>) {
  const { text } = useLocale();
  const tomt = (): Record<Saljfalt, string> => ({ foretagsnamn: "", orgnr: "", kontaktperson: "", kontaktnummer: "", kontaktmail: "", senast_kontaktad: "", anteckningar: "" });
  const [falt, setFalt] = useState<Record<Saljfalt, string>>(tomt);
  const [namnfel, setNamnfel] = useState<string | null>(null);
  const [fel, setFel] = useState<string | null>(null);
  const [sparar, setSparar] = useState(false);
  useEffect(() => {
    if (oppen) {
      setFalt(tomt());
      setNamnfel(null);
      setFel(null);
    }
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [oppen]);
  const dubblett = useMemo(() => {
    const mina = dubblettnycklar({ foretagsnamn: falt.foretagsnamn, orgnr: falt.orgnr });
    if (!mina.length) return null;
    return rader.find((r) => dubblettnycklar(r).some((k) => mina.includes(k))) ?? null;
  }, [falt.foretagsnamn, falt.orgnr, rader]);
  const stangOmFri = () => {
    if (!sparar) stang();
  };
  const satt = (n: Saljfalt) => (v: string) => setFalt((f) => ({ ...f, [n]: v }));

  async function skicka(e: React.FormEvent) {
    e.preventDefault();
    if (sparar) return;
    if (!falt.foretagsnamn.trim()) {
      setNamnfel(text({ sv: "Företagsnamn måste fyllas i.", en: "Company name is required." }));
      return;
    }
    setSparar(true);
    setFel(null);
    const f = await spara(falt);
    setSparar(false);
    if (f) setFel(f);
    else stang();
  }

  return (
    <Dialog isOpen={oppen} onOpenChange={(o) => !o && stangOmFri()} purpose="form" width={600}>
      <Layout
        header={<DialogHeader title={text({ sv: "Lägg till företag", en: "Add company" })} onOpenChange={(o) => !o && stangOmFri()} />}
        content={
          <LayoutContent>
            <form id="crm-nytt-foretag" noValidate onSubmit={(e) => void skicka(e)} className="flex flex-col gap-4">
              <div className="grid gap-4 sm:grid-cols-2">
                <TextInput
                  label={text(FALTNAMN.foretagsnamn)}
                  placeholder={text({ sv: "Exempelbolaget AB", en: "Example Company Ltd" })}
                  value={falt.foretagsnamn}
                  onChange={(v) => {
                    satt("foretagsnamn")(v.slice(0, 200));
                    setNamnfel(null);
                  }}
                  isRequired
                  status={namnfel ? { type: "error", message: namnfel } : undefined}
                  width="100%"
                />
                <TextInput label={text(FALTNAMN.orgnr)} placeholder="556677-8899" value={falt.orgnr} onChange={(v) => satt("orgnr")(v.slice(0, 20))} width="100%" />
                <TextInput label={text(FALTNAMN.kontaktperson)} placeholder={text({ sv: "Förnamn Efternamn", en: "First Last" })} value={falt.kontaktperson} onChange={(v) => satt("kontaktperson")(v.slice(0, 200))} width="100%" />
                <TextInput label={text(FALTNAMN.kontaktnummer)} type="tel" placeholder="070-174 06 00" value={falt.kontaktnummer} onChange={(v) => satt("kontaktnummer")(v.slice(0, 50))} width="100%" />
                <TextInput label={text(FALTNAMN.kontaktmail)} type="email" placeholder={text({ sv: "namn@bolag.test", en: "name@company.test" })} value={falt.kontaktmail} onChange={(v) => satt("kontaktmail")(v.slice(0, 254))} width="100%" />
              </div>
              <TextArea label={text(FALTNAMN.anteckningar)} isOptional placeholder={text({ sv: "Vad sades, nästa steg, återkom när", en: "What was said, next step, call back when" })} value={falt.anteckningar} onChange={satt("anteckningar")} rows={3} maxLength={5000} width="100%" />
              {dubblett ? (
                <Banner
                  status="warning"
                  container="card"
                  title={
                    dubblett.senast_kontaktad
                      ? text({ sv: `${dubblett.foretagsnamn} finns redan i listan, senast kontaktad ${dubblett.senast_kontaktad}.`, en: `${dubblett.foretagsnamn} is already in the list, last contacted ${dubblett.senast_kontaktad}.` })
                      : text({ sv: `${dubblett.foretagsnamn} finns redan i listan.`, en: `${dubblett.foretagsnamn} is already in the list.` })
                  }
                />
              ) : null}
              <div role="status">{fel ? <p className="text-[0.8125rem] text-danger">{fel}</p> : null}</div>
            </form>
          </LayoutContent>
        }
        footer={
          <LayoutFooter>
            <HStack justify="end" gap={2}>
              <Button label={text({ sv: "Avbryt", en: "Cancel" })} variant="ghost" isDisabled={sparar} onClick={stang} />
              <Button type="submit" form="crm-nytt-foretag" variant="primary" label={dubblett ? text({ sv: "Lägg till ändå", en: "Add anyway" }) : text({ sv: "Spara företag", en: "Save company" })} isLoading={sparar} />
            </HStack>
          </LayoutFooter>
        }
      />
    </Dialog>
  );
}

/**
 * Beställ leads-lista till säljlistan (LK-118): en färdig körning vars bolag med
 * alla fält ifyllda läggs direkt i säljlistan. Läget följs i vyn ur
 * `/leads/listor` (listan med `kalla=saljlista`), även efter en omladdning.
 */
// Testläget (steg 7 C): samma gräns, rad och tak som Beställ en lista (ListorVy), eftersom det är samma listbygge.
function BestallSaljlista({ oppen, bas, stang, bestalld }: Readonly<{ oppen: boolean; bas: string; stang: () => void; bestalld: (listId: string) => void }>) {
  const { text } = useLocale();
  const { lasOm } = useTestlage();
  const testgrans = useTestlagesgrans("lista");
  const taket = useTaketText();
  const maxAntal = testgrans.grans != null ? Math.min(testgrans.grans, 50) : 50;
  const [fraga, setFraga] = useState("");
  const [antal, setAntal] = useState("10");
  const [faltfel, setFaltfel] = useState<{ fraga?: string; antal?: string }>({});
  const [fel, setFel] = useState<string | null>(null);
  const [sparar, setSparar] = useState(false);
  useEffect(() => {
    if (oppen) {
      setFaltfel({});
      setFel(null);
    }
  }, [oppen]);
  const stangOmFri = () => {
    if (!sparar) stang();
  };
  async function skicka(e: React.FormEvent) {
    e.preventDefault();
    if (sparar || testgrans.slut) return;
    const n = Number(antal);
    const f: { fraga?: string; antal?: string } = {};
    if (!fraga.trim()) f.fraga = text({ sv: "Beskriv vilka bolag vi letar efter.", en: "Describe which companies we are looking for." });
    if (!Number.isInteger(n) || n < 1 || n > maxAntal) {
      f.antal = testgrans.aktiv
        ? text({ sv: `Antal bolag: minst 1, högst ${maxAntal} i testläget.`, en: `Number of companies: at least 1, at most ${maxAntal} in test mode.` })
        : text({ sv: "Antal bolag: minst 1, högst 50.", en: "Number of companies: at least 1, at most 50." });
    }
    setFaltfel(f);
    if (Object.keys(f).length) return;
    setSparar(true);
    setFel(null);
    try {
      const svar = await bestallLista(fraga.trim(), n, "saljlista");
      lasOm();
      setFraga("");
      bestalld(svar.list_id);
    } catch (orsak) {
      if (orsak instanceof CrmFel && orsak.kod?.startsWith("testlage")) lasOm();
      setFel(orsak instanceof CrmFel ? text(orsak.text) : text({ sv: "Beställningen gick inte att starta.", en: "The order could not be started." }));
    } finally {
      setSparar(false);
    }
  }
  return (
    <Dialog isOpen={oppen} onOpenChange={(o) => !o && stangOmFri()} purpose="form" width={560}>
      <Layout
        header={<DialogHeader title={text({ sv: "Beställ leads-lista", en: "Order a lead list" })} onOpenChange={(o) => !o && stangOmFri()} />}
        content={
          <LayoutContent>
            <form id="crm-bestall-salj" noValidate onSubmit={(e) => void skicka(e)} className="flex flex-col gap-5">
              <Text type="supporting" color="secondary">
                {text({
                  sv: "Iris gör en färdig körning och lägger bolagen direkt här i säljlistan. Bara bolag med allt ifyllt kommer med: organisationsnummer, kontaktperson, kontaktnummer och kontaktmail.",
                  en: "Iris runs a full search and puts the companies straight into this sales list. Only companies with everything filled in make it: registration number, contact person, phone number and contact email."
                })}
              </Text>
              <div className="grid gap-4 sm:grid-cols-[minmax(0,1fr)_140px]">
                <TextInput
                  label={text({ sv: "Vilka bolag letar vi efter?", en: "What companies are we looking for?" })}
                  placeholder={text({ sv: "Till exempel byggbolag i Umeå", en: "For example construction companies in Umeå" })}
                  value={fraga}
                  onChange={(v) => {
                    setFraga(v.slice(0, 200));
                    setFaltfel((x) => ({ ...x, fraga: undefined }));
                  }}
                  isDisabled={sparar}
                  status={faltfel.fraga ? { type: "error", message: faltfel.fraga } : undefined}
                  width="100%"
                />
                <TextInput
                  label={text({ sv: "Antal bolag", en: "Number of companies" })}
                  value={antal}
                  onChange={(v) => {
                    const siffror = v.replace(/[^\d]/g, "").slice(0, 2);
                    // I testläget går fältet inte över gränsen per lista.
                    setAntal(testgrans.aktiv && Number(siffror) > maxAntal ? String(maxAntal) : siffror);
                    setFaltfel((x) => ({ ...x, antal: undefined }));
                  }}
                  isDisabled={sparar}
                  status={faltfel.antal ? { type: "error", message: faltfel.antal } : undefined}
                  width="100%"
                />
              </div>
              <Text type="supporting" color="secondary">
                {text({ sv: "Körningen syns också under Körningar, där den går att följa steg för steg.", en: "The run also shows under Runs, where it can be followed step by step." })}{" "}
                <a className="crm-krocklank" href={`${bas}/leads/korningar`}>
                  {text({ sv: "Till körningarna", en: "To the runs" })}
                </a>
                {/* Testlägets rad, som en andra rad i samma sammanfattning (steg 7 C). */}
                {testgrans.aktiv ? (
                  <span className="mt-1.5 block">
                    <Testlagesrad slag="lista" bas={bas} />
                  </span>
                ) : null}
              </Text>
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
                form="crm-bestall-salj"
                variant="primary"
                label={text({ sv: "Beställ körningen", en: "Order the run" })}
                isLoading={sparar}
                isDisabled={testgrans.slut}
                tooltip={testgrans.slut ? taket(testgrans) : undefined}
              />
            </HStack>
          </LayoutFooter>
        }
      />
    </Dialog>
  );
}

