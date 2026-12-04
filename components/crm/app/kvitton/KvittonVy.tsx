"use client";

import "@/components/crm/app/crm-vyer.css";
import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import NextLink from "next/link";
import { usePathname, useRouter, useSearchParams } from "next/navigation";
import { Banknote, CalendarDays, CalendarRange, Check, CircleDot, Download, Inbox, Mail, Percent, Receipt, ScanLine, Tag, Trash2, Upload } from "lucide-react";
import { Badge } from "@astryxdesign/core/Badge";
import { Button } from "@astryxdesign/core/Button";
import type { ISODateString } from "@astryxdesign/core/Calendar";
import { DateInput } from "@astryxdesign/core/DateInput";
import { EmptyState } from "@astryxdesign/core/EmptyState";
import { Icon } from "@astryxdesign/core/Icon";
import { List, ListItem } from "@astryxdesign/core/List";
import { Selector } from "@astryxdesign/core/Selector";
import { Table, pixel, proportional, type TableColumn } from "@astryxdesign/core/Table";
import { Bekraftelse } from "@/components/crm/app/iris/Bekraftelse";
import { Kolumnrubrik, Objektikon, Prick, Tabellskelett, Vyval, useMedel, useSkrivratt, useSmal } from "@/components/crm/app/kit";
import { Forbehall, Kvittostatus, useFlaggtext } from "@/components/crm/app/kvitton/delar";
import { KvittoPanel } from "@/components/crm/app/kvitton/KvittoPanel";
import { Skanningsrad, useSkanning } from "@/components/crm/app/kvitton/Skanning";
import { Uppladdning } from "@/components/crm/app/kvitton/Uppladdning";
import { Felruta, Sida } from "@/components/crm/app/Sida";
import { useDashboard } from "@/components/dashboard/DashboardContext";
import { CrmFel } from "@/lib/crm/api";
import { kvittoAnrop, kvittoArbetsyta, lasUppladdning, laddaNerExport } from "@/lib/crm/kvittoanrop";
import {
  arIntakt,
  hamtningar,
  kallaText,
  kanRensa,
  kategoriAv,
  kronor,
  namnAv,
  omvandPeriod,
  PERIODVAL,
  periodFor,
  periodUrAdress,
  periodvalFor,
  radbelopp,
  rensatext,
  satsEtikett,
  sorteraGranska,
  uppladdningstext,
  vantar,
  type Kvitto,
  type Mejlkonto,
  type Sammanfattning,
  type Periodval,
  type Uppladdningsutfall
} from "@/lib/crm/kvitton";
import { useLocale, type Localized } from "@/lib/i18n";

type Urval = "alla" | "granska" | "klara";
const URVAL: Urval[] = ["alla", "granska", "klara"];
const iso = (v: string): ISODateString => v as ISODateString;

/**
 * Kvitton › Kvitton (steg 5.13, KV-20 till KV-37): periodens underlag som lista och panel,
 * i bolagslistans form. Beteendet är dagens arbetsyta (components/kvitton/KvittoYta.tsx);
 * formen CRM:ets.
 *
 * - Perioden (KV-20) står i adressen (`?fran=&till=`), innevarande månad som standard, och
 *   urvalet i vyraden (`?urval=`): Alla, Att granska (det som väntar på dig, mest angeläget
 *   först, KV-31) och Klara.
 * - Mejlkontot, listan och periodens summor hämtas tillsammans (KV-21). Summorna står i
 *   räknefoten, inkorgen i vyraden (KV-22).
 * - Skanna inkorgen (KV-23 till KV-25), Ladda upp i importmönstret (KV-26 till KV-28),
 *   Exportera (KV-29) och Rensa med bekräftelse som listar det som raderas (KV-30).
 * - En rad öppnar underlagets panel (`?kvitto=<id>`), där det godkänns och riktningen byts.
 *
 * Varje skrivning går till kundens riktiga underlag: läsrollen och kundbesöket stängs av
 * med skälet (`useSkrivratt`). Exporten och skanningens läsning är öppna för alla.
 */
export function KvittonVy({ bas = "/dashboard" }: Readonly<{ bas?: string }>) {
  const { text, locale } = useLocale();
  const smal = useSmal();
  const medel = useMedel();
  const skriv = useSkrivratt();
  const flaggtext = useFlaggtext();
  const router = useRouter();
  const vag = usePathname();
  const params = useSearchParams();
  const tal = useCallback((n: number) => n.toLocaleString(locale === "sv" ? "sv-SE" : "en-GB"), [locale]);

  const period = periodUrAdress(params?.get("fran"), params?.get("till"));
  const periodvalet = periodvalFor(period);
  // En egen period väljs med två datumfält under vyraden; de syns också när adressen bär en egen period.
  const [egen, setEgen] = useState(false);
  const visaEgen = egen || periodvalet === "egen";
  const urvalet = (URVAL as string[]).includes(params?.get("urval") ?? "") ? (params?.get("urval") as Urval) : "alla";
  const andraAdress = useCallback(
    (andring: Record<string, string | null>) => {
      const q = new URLSearchParams(params?.toString() ?? "");
      for (const [k, v] of Object.entries(andring)) {
        if (v == null) q.delete(k);
        else q.set(k, v);
      }
      const fraga = q.toString();
      router.replace(fraga ? `${vag}?${fraga}` : (vag ?? ""), { scroll: false });
    },
    [params, router, vag]
  );
  const panelvag = (id: string) => {
    const q = new URLSearchParams(params?.toString() ?? "");
    q.set("kvitto", id);
    return `${vag}?${q.toString()}`;
  };

  const [konto, setKonto] = useState<Mejlkonto | null>(null);
  const [kvitton, setKvitton] = useState<Kvitto[] | null>(null);
  const [samman, setSamman] = useState<Sammanfattning | null>(null);
  const [fel, setFel] = useState<unknown>(null);
  const [besked, setBesked] = useState("");

  // Bara det senaste anropet för perioden som visas skriver till vyn (KV-30: Rensa raderar
  // den visade perioden och listar dess underlag, så listan får aldrig vara en annan periods).
  const periodnyckel = `${period.fran}|${period.till}`;
  const lopnr = useRef(hamtningar());
  lopnr.current.visa(periodnyckel);

  const hamta = useCallback(async () => {
    const nyckel = `${period.fran}|${period.till}`;
    const nr = lopnr.current.starta(nyckel);
    if (nr == null) return;
    try {
      const [k, lista, s] = await Promise.all([
        kvittoAnrop<Mejlkonto>("/mejlkonto"),
        kvittoAnrop<{ kvitton?: Kvitto[] }>(`?fran=${period.fran}&till=${period.till}`),
        kvittoAnrop<Sammanfattning>(`/sammanfattning?fran=${period.fran}&till=${period.till}`)
      ]);
      if (!lopnr.current.galler(nr, nyckel)) return;
      setKonto(k ?? { kopplad: false });
      setKvitton(lista?.kvitton ?? []);
      setSamman(s);
      setFel(null);
    } catch (e) {
      if (!lopnr.current.galler(nr, nyckel)) return;
      // KV-21: faller ett av de tre faller alla, och listan står tom med felet, som i dagens
      // kvittoyta. Mejlkontot lämnas som det var: okänt är inte detsamma som ej kopplat.
      setFel(e);
      setKvitton([]);
      setSamman(null);
    }
  }, [period.fran, period.till]);

  useEffect(() => {
    void hamta();
  }, [hamta]);

  // ---- Skanningen, uppladdningen, exporten och rensningen ---------------------------
  const skanning = useSkanning(period, () => {
    setBesked(text({ sv: "Skanningen är klar.", en: "The scan is done." }));
    void hamta();
  });
  const skannar = skanning.lage.fas === "pagar";

  const [uppladdning, setUppladdning] = useState<{ visa: Uppladdningsutfall | null } | null>(null);
  const [senast, setSenast] = useState<Uppladdningsutfall | null>(null);
  // Utfallet sparas per arbetsyta, så att ett kundbesök inte visar en annan arbetsytas uppladdning.
  const arbetsyta = kvittoArbetsyta(useDashboard());
  useEffect(() => setSenast(lasUppladdning<Uppladdningsutfall>(arbetsyta)), [arbetsyta]);

  const [exporterar, setExporterar] = useState(false);
  const [exportfel, setExportfel] = useState<Localized | null>(null);
  async function exportera() {
    setExporterar(true);
    setExportfel(null);
    try {
      await laddaNerExport(period.fran, period.till);
      setBesked(text({ sv: "Exporten är nedladdad.", en: "The export is downloaded." }));
    } catch (e) {
      setExportfel(e instanceof CrmFel ? e.text : { sv: "Exporten gick inte att hämta.", en: "The export could not be downloaded." });
    } finally {
      setExporterar(false);
    }
  }

  const [rensa, setRensa] = useState(false);
  const [rensar, setRensar] = useState(false);
  const [rensfel, setRensfel] = useState<Localized | null>(null);
  const [datumfel, setDatumfel] = useState(false);

  // Perioden byts: listan, summorna och felet hör till den gamla perioden och töms direkt,
  // och en öppen bekräftelse stängs (React: justera state när en prop ändras, under renderingen).
  const [visadPeriod, setVisadPeriod] = useState(periodnyckel);
  if (visadPeriod !== periodnyckel) {
    setVisadPeriod(periodnyckel);
    setKvitton(null);
    setSamman(null);
    setFel(null);
    setRensa(false);
    setRensfel(null);
    setDatumfel(false);
  }

  const laddar = kvitton == null;
  const omvand = omvandPeriod(period);
  // Utan `rensar`: bekräftelsen står kvar medan rensningen pågår, men stängs om listan slutar vara periodens.
  const rensaOk = kanRensa({ far: skriv.far, laddar, fel: Boolean(fel), antal: (kvitton ?? []).length, rensar: false, period });
  async function rensaPerioden() {
    if (!rensaOk || rensar) return;
    setRensar(true);
    setRensfel(null);
    try {
      const svar = await kvittoAnrop<{ raderade?: number }>(`/period?fran=${period.fran}&till=${period.till}`, { method: "DELETE" });
      const n = svar?.raderade ?? 0;
      setRensa(false);
      skanning.stang();
      setBesked(n === 1 ? text({ sv: "1 underlag raderat.", en: "1 document deleted." }) : text({ sv: `${tal(n)} underlag raderade.`, en: `${tal(n)} documents deleted.` }));
      await hamta();
    } catch (e) {
      setRensfel(e instanceof CrmFel ? e.text : { sv: "Perioden gick inte att rensa.", en: "The period could not be cleared." });
    } finally {
      setRensar(false);
    }
  }

  // ---- Urvalet ----------------------------------------------------------------------
  const alla = useMemo(() => kvitton ?? [], [kvitton]);
  const raknat = { alla: alla.length, granska: alla.filter(vantar).length, klara: alla.filter((k) => !vantar(k)).length };
  const visade = useMemo(() => (urvalet === "granska" ? sorteraGranska(alla.filter(vantar)) : urvalet === "klara" ? alla.filter((k) => !vantar(k)) : alla), [alla, urvalet]);
  const urvalsnamn: Record<Urval, Localized> = { alla: { sv: "Alla", en: "All" }, granska: { sv: "Att granska", en: "To review" }, klara: { sv: "Klara", en: "Done" } };
  const valdId = params?.get("kvitto") ?? null;
  const vald = valdId ? (alla.find((k) => k.id === valdId) ?? null) : null;
  const harKvitton = alla.length > 0;

  // ---- Tabellen ---------------------------------------------------------------------
  const namncell = (k: Kvitto) => {
    const under = k.anmarkning || flaggtext(k.flaggor);
    const namn = text(namnAv(k));
    return (
      <div className="flex min-w-0 flex-col gap-0.5 py-1">
        <NextLink href={panelvag(k.id)} scroll={false} className="crm-chip inline-flex h-7 min-w-0 max-w-full items-center gap-2 self-start rounded-[6px] pl-1 pr-2" aria-label={text({ sv: `Öppna ${namn}`, en: `Open ${namn}` })}>
          <Objektikon objekt="kvitton" storlek={20} />
          <span className="min-w-0 truncate text-[0.875rem] font-semibold text-ink">{namn}</span>
        </NextLink>
        {under ? (
          <span className="whitespace-normal break-words pl-1 text-[0.8125rem] leading-5 text-ink-muted">
            {under}
          </span>
        ) : null}
      </div>
    );
  };

  const kolumner: TableColumn<Kvitto>[] = [
    { key: "namn", header: <Kolumnrubrik ikon={Receipt}>{text({ sv: "Underlag", en: "Document" })}</Kolumnrubrik>, width: proportional(1, { minWidth: 220 }), renderCell: namncell },
    { key: "datum", header: <Kolumnrubrik ikon={CalendarDays}>{text({ sv: "Datum", en: "Date" })}</Kolumnrubrik>, width: pixel(112), renderCell: (k) => <span className="whitespace-nowrap tabular-nums text-ink2">{k.datum ?? "-"}</span> },
    {
      key: "kategori",
      header: <Kolumnrubrik ikon={Tag}>{text({ sv: "Kategori", en: "Category" })}</Kolumnrubrik>,
      width: pixel(196),
      renderCell: (k) => (arIntakt(k) ? <Badge variant="green" label={text({ sv: "Kundfaktura", en: "Customer invoice" })} /> : <span className="whitespace-normal text-ink2">{text(kategoriAv(k))}</span>)
    },
    { key: "kalla", header: <Kolumnrubrik ikon={Inbox}>{text({ sv: "Källa", en: "Source" })}</Kolumnrubrik>, width: pixel(108), renderCell: (k) => <span className="text-ink2">{text(kallaText(k.kalla))}</span> },
    { key: "moms", header: <Kolumnrubrik ikon={Percent}>{text({ sv: "Moms", en: "VAT" })}</Kolumnrubrik>, width: pixel(84), renderCell: (k) => <span className="tabular-nums text-ink2">{satsEtikett(k.momssats)}</span> },
    {
      key: "belopp",
      header: <Kolumnrubrik ikon={Banknote}>{text({ sv: "Belopp", en: "Amount" })}</Kolumnrubrik>,
      width: pixel(140),
      renderCell: (k) => <span className={`whitespace-nowrap font-semibold tabular-nums ${arIntakt(k) ? "text-moss" : "text-ink"}`}>{radbelopp(k, locale)}</span>
    },
    { key: "status", header: <Kolumnrubrik ikon={CircleDot}>{text({ sv: "Status", en: "Status" })}</Kolumnrubrik>, width: pixel(140), renderCell: (k) => <Kvittostatus kvitto={k} /> },
    {
      key: "atgard",
      header: <span className="sr-only">{text({ sv: "Åtgärd", en: "Action" })}</span>,
      // Knappen med ikon och "Granska"/"Review" behöver sin bredd plus cellens marginal: aldrig kapad.
      width: pixel(144),
      renderCell: (k) => {
        if (!vantar(k)) return null;
        const namn = text(namnAv(k));
        return <Button size="sm" variant="ghost" label={text({ sv: "Granska", en: "Review" })} icon={<Icon icon={Check} size="sm" />} href={panelvag(k.id)} aria-label={text({ sv: `Granska ${namn}`, en: `Review ${namn}` })} />;
      }
    }
  ];

  // ---- Delarna ----------------------------------------------------------------------
  const ingenInkorg = text({ sv: "Ingen inkorg kopplad.", en: "No mailbox connected." });
  const kontofel = text({ sv: "Mejlkontot gick inte att hämta.", en: "The email account could not be loaded." });
  const skannaSkal = !skriv.far ? skriv.skal : konto == null && fel ? kontofel : konto && !konto.kopplad ? ingenInkorg : null;
  const atgarder = (
    <>
      <Button
        variant="ghost"
        className="crm-farlig"
        label={text({ sv: "Rensa", en: "Clear" })}
        icon={<Icon icon={Trash2} size="sm" />}
        isIconOnly={medel}
        isDisabled={!rensaOk || rensar}
        tooltip={
          !skriv.far
            ? (skriv.skal ?? undefined)
            : laddar
              ? text({ sv: "Periodens underlag hämtas.", en: "The period's documents are loading." })
              : fel
                ? text({ sv: "Listan gick inte att hämta. Försök igen innan du rensar.", en: "The list could not be loaded. Try again before you clear." })
                : omvand
                  ? text({ sv: "Från-datumet ligger efter till-datumet.", en: "The from date is after the to date." })
                  : !harKvitton
                    ? text({ sv: "Det finns inget att rensa i perioden.", en: "There is nothing to clear in the period." })
                    : medel
                      ? text({ sv: "Rensa", en: "Clear" })
                      : undefined
        }
        onClick={() => {
          setRensfel(null);
          setRensa(true);
        }}
      />
      <Button
        variant="secondary"
        label={text({ sv: "Exportera", en: "Export" })}
        icon={<Icon icon={Download} size="sm" />}
        isIconOnly={medel}
        isLoading={exporterar}
        isDisabled={!harKvitton}
        tooltip={!harKvitton ? text({ sv: "Det finns inga kvitton att exportera.", en: "There are no receipts to export." }) : medel ? text({ sv: "Exportera CSV", en: "Export CSV" }) : undefined}
        onClick={() => void exportera()}
      />
      <Button
        variant="secondary"
        label={text({ sv: "Ladda upp", en: "Upload" })}
        icon={<Icon icon={Upload} size="sm" />}
        isIconOnly={medel}
        isDisabled={!skriv.far}
        tooltip={skriv.skal ?? (medel ? text({ sv: "Ladda upp", en: "Upload" }) : undefined)}
        onClick={() => setUppladdning({ visa: null })}
      />
      <Button
        variant="primary"
        label={skannar ? text({ sv: "Skannar", en: "Scanning" }) : text({ sv: "Skanna inkorgen", en: "Scan mailbox" })}
        icon={<Icon icon={ScanLine} size="sm" />}
        isLoading={skannar}
        isDisabled={Boolean(skannaSkal) || konto == null || skannar}
        tooltip={skannaSkal ?? undefined}
        onClick={() => void skanning.starta()}
      />
    </>
  );

  const vyval = smal ? (
    <Selector
      label={text({ sv: "Visa underlag", en: "Show documents" })}
      isLabelHidden
      variant="secondary"
      size="md"
      value={urvalet}
      onChange={(v) => v && andraAdress({ urval: v === "alla" ? null : v, kvitto: null })}
      options={URVAL.map((u) => ({ value: u, label: `${text(urvalsnamn[u])}  ${tal(raknat[u])}` }))}
    />
  ) : (
    <Vyval value={urvalet} onChange={(v) => andraAdress({ urval: v === "alla" ? null : v, kvitto: null })} label={text({ sv: "Visa underlag", en: "Show documents" })} val={URVAL.map((u) => ({ v: u, namn: text(urvalsnamn[u]), antal: tal(raknat[u]) }))} />
  );

  // KV-20: perioden som ett val i vyraden, som de andra listornas filter (admin/logg/AdminLoggVy.tsx).
  const periodval = (
    <Selector
      label={text({ sv: "Period", en: "Period" })}
      isLabelHidden
      variant="ghost"
      size="md"
      startIcon={CalendarRange}
      value={visaEgen ? "egen" : periodvalet}
      onChange={(v) => {
        if (!v) return;
        if (v === "egen") return setEgen(true);
        setEgen(false);
        const p = periodFor(v as Periodval);
        andraAdress({ fran: p.fran, till: p.till, kvitto: null });
      }}
      options={[...PERIODVAL.map((x) => ({ value: x.v, label: text(x.namn) })), { value: "egen", label: text({ sv: "Egen period", en: "Custom period" }) }]}
    />
  );

  // KV-20, KV-30: en period där från ligger efter till avvisas i fälten (adressen ändras inte),
  // och en sådan period ur adressen får en rad och håller Rensa avstängd.
  const valjDatum = (andring: { fran: string } | { till: string }) => {
    const ny = { ...period, ...andring };
    if (omvandPeriod(ny)) return setDatumfel(true);
    setDatumfel(false);
    andraAdress({ ...andring, kvitto: null });
  };
  const periodfalt = visaEgen ? (
    <div className="px-4 pt-3 sm:px-6">
      <div className="grid max-w-[24rem] grid-cols-1 items-center gap-2 min-[430px]:grid-cols-[minmax(0,1fr)_auto_minmax(0,1fr)]">
        <DateInput label={text({ sv: "Från", en: "From" })} isLabelHidden size="md" format="date" weekStartsOn="mon" width="100%" value={iso(period.fran)} onChange={(v) => v && valjDatum({ fran: v })} />
        <span className="hidden min-[430px]:inline text-[0.8125rem] text-ink-muted">{text({ sv: "till", en: "to" })}</span>
        <DateInput label={text({ sv: "Till", en: "To" })} isLabelHidden size="md" format="date" weekStartsOn="mon" width="100%" value={iso(period.till)} onChange={(v) => v && valjDatum({ till: v })} />
      </div>
      {datumfel || omvand ? (
        <p role="alert" className="pt-2 text-[0.8125rem] text-danger">
          {text({ sv: "Från-datumet kan inte ligga efter till-datumet.", en: "The from date cannot be after the to date." })}
        </p>
      ) : null}
    </div>
  ) : omvand ? (
    <p role="alert" className="px-4 pt-3 text-[0.8125rem] text-danger sm:px-6">
      {text({ sv: "Från-datumet ligger efter till-datumet. Välj en annan period.", en: "The from date is after the to date. Choose another period." })}
    </p>
  ) : null;

  const inkorg = (
    // KV-22: vilken inkorg som är kopplad, eller hur man får en kopplad. Kunden kopplar den inte själv.
    <p className="flex flex-wrap items-center gap-x-2 gap-y-1 px-4 pt-3 text-[0.8125rem] text-ink-muted sm:px-6">
      <Icon icon={Mail} size="xsm" color="inherit" />
      {konto == null ? (
        // KV-21: ett fel är okänt, inte "ingen inkorg kopplad". Felet med Försök igen står under.
        fel ? kontofel : text({ sv: "Hämtar mejlkontot", en: "Loading the email account" })
      ) : konto.kopplad ? (
        <>
          {text({ sv: "Kopplad inkorg:", en: "Connected mailbox:" })} <span className="font-semibold text-ink">{konto.adress}</span>
          <Badge variant="green" label={konto.leverantor === "gmail" ? "Gmail" : konto.leverantor === "microsoft" ? "Outlook/Hotmail" : text({ sv: "Demokonto", en: "Demo account" })} />
        </>
      ) : (
        <>
          {ingenInkorg}{" "}
          <a href={`mailto:kontakt@snajp.se?subject=${encodeURIComponent(text({ sv: "Koppla mejl till Kvittohanteraren", en: "Connect email to Receipts" }))}`} className="font-semibold text-ink underline underline-offset-4 hover:text-ink2">
            {text({ sv: "Hör av dig", en: "Get in touch" })}
          </a>{" "}
          {text({ sv: "så kopplar vi den.", en: "and we will connect it." })}
        </>
      )}
    </p>
  );

  const tomt = (
    <EmptyState
      icon={<Icon icon={Receipt} size="lg" color="secondary" />}
      title={harKvitton ? text({ sv: "Inga underlag i det här urvalet", en: "No documents in this selection" }) : text({ sv: "Inga kvitton i perioden", en: "No receipts in the period" })}
      description={
        harKvitton
          ? text({ sv: "De andra urvalen har underlag.", en: "The other selections have documents." })
          : text({ sv: "Skanna inkorgen eller ladda upp kvitton, så står de här med status och belopp.", en: "Scan the mailbox or upload receipts, and they show here with status and amount." })
      }
      actions={
        harKvitton ? (
          <Button variant="secondary" label={text({ sv: "Visa alla", en: "Show all" })} onClick={() => andraAdress({ urval: null })} />
        ) : (
          <Button variant="secondary" label={text({ sv: "Ladda upp", en: "Upload" })} icon={<Icon icon={Upload} size="sm" />} isDisabled={!skriv.far} tooltip={skriv.skal ?? undefined} onClick={() => setUppladdning({ visa: null })} />
        )
      }
    />
  );

  const intakter = samman?.intakter;
  const fot = (
    <div className="crm-raknefot" role="status">
      <span>
        <span className="crm-raknefot-tal">{tal(alla.length)}</span> <span className="crm-raknefot-etikett">{alla.length === 1 ? text({ sv: "underlag", en: "document" }) : text({ sv: "underlag", en: "documents" })}</span>
        {raknat.granska ? (
          <>
            {" · "}
            <span className="crm-raknefot-tal">{tal(raknat.granska)}</span> <span className="crm-raknefot-etikett">{text({ sv: "väntar på dig", en: "waiting for you" })}</span>
          </>
        ) : null}
      </span>
      {/* KV-41, KV-42: periodens summor ur sammanfattningen, bara klara underlag räknas. */}
      {samman && (samman.antal_klara || intakter?.antal_klara) ? (
        <span>
          <span className="crm-raknefot-etikett">{text({ sv: "Utlägg", en: "Expenses" })}</span> <span className="crm-raknefot-tal">{kronor(samman.totalt, locale)}</span>
          {" · "}
          <span className="crm-raknefot-etikett">{text({ sv: "ingående moms", en: "input VAT" })}</span> <span className="crm-raknefot-tal">{kronor(samman.moms, locale)}</span>
          {intakter?.antal_klara ? (
            <>
              {" · "}
              <span className="crm-raknefot-etikett">{text({ sv: "fakturerat", en: "invoiced" })}</span> <span className="crm-raknefot-tal">+{kronor(intakter.totalt, locale)}</span>
            </>
          ) : null}
        </span>
      ) : null}
      {skannar ? (
        <span className="inline-flex items-center gap-2">
          <Prick ton="ockra" pulserar />
          <span className="crm-raknefot-etikett">{text({ sv: "Följer skanningen", en: "Following the scan" })}</span>
        </span>
      ) : null}
      {senast ? (
        <button type="button" className="crm-krocklank" onClick={() => setUppladdning({ visa: senast })}>
          {text({ sv: "Senaste uppladdningen: ", en: "Latest upload: " })}
          {text(uppladdningstext(senast))}
        </button>
      ) : null}
    </div>
  );

  return (
    <Sida objekt="kvitton" rubrik={text({ sv: "Kvitton", en: "Receipts" })} antal={kvitton ? tal(alla.length) : undefined} atgarder={atgarder} vyrad={vyval} vyradHoger={smal ? undefined : periodval}>
      <div role="status" className="sr-only">
        {besked}
      </div>
      {/* På telefon står periodvalet överst i innehållet, så att vyraden får plats på en rad (som Loggen). */}
      {smal ? <div className="flex justify-end px-4 pt-3">{periodval}</div> : null}
      {periodfalt}
      {inkorg}
      <Skanningsrad lage={skanning.lage} stang={skanning.stang} />
      {exportfel ? (
        <div className="px-4 pt-3 sm:px-6">
          <Felruta fel={new CrmFel(exportfel, 0, null)} igen={<Button size="sm" variant="ghost" label={text({ sv: "Stäng", en: "Close" })} onClick={() => setExportfel(null)} />} />
        </div>
      ) : null}
      {fel ? (
        <div className="px-4 pt-3 sm:px-6">
          <Felruta fel={fel} igen={<Button size="sm" label={text({ sv: "Försök igen", en: "Try again" })} onClick={() => void hamta()} />} />
        </div>
      ) : null}

      <div className="pt-3">
        {laddar ? (
          <Tabellskelett rader={6} kolumner={smal ? 2 : 7} markering={false} label={text({ sv: "Hämtar kvitton", en: "Loading receipts" })} />
        ) : visade.length === 0 ? (
          <>
            <div className="py-10">{tomt}</div>
            {fot}
          </>
        ) : smal ? (
          <>
            <div className="px-2">
              <List hasDividers density="balanced" edge="padded">
                {visade.map((k) => (
                  <ListItem
                    key={k.id}
                    startContent={<Objektikon objekt="kvitton" storlek={28} />}
                    label={<span className="font-semibold text-ink">{text(namnAv(k))}</span>}
                    description={[k.datum ?? "-", arIntakt(k) ? text({ sv: "Kundfaktura", en: "Customer invoice" }) : text(kategoriAv(k)), radbelopp(k, locale)].join(" · ")}
                    endContent={<Kvittostatus kvitto={k} />}
                    onClick={() => router.replace(panelvag(k.id), { scroll: false })}
                  />
                ))}
              </List>
            </div>
            {fot}
          </>
        ) : (
          <div className="crm-tabell crm-tabell-utan-val">
            <Table<Kvitto> data={visade} columns={kolumner} idKey="id" density="balanced" dividers="rows" hasHover textOverflow="wrap" />
            {fot}
          </div>
        )}
      </div>

      <div className="px-4 pb-8 pt-2 sm:px-6">
        <Forbehall />
      </div>

      <KvittoPanel kvitto={vald} stang={() => andraAdress({ kvitto: null })} andrat={hamta} />
      <Uppladdning
        oppen={uppladdning != null}
        visa={uppladdning?.visa ?? null}
        stang={() => setUppladdning(null)}
        klar={(u) => {
          // Uppladdningen sparar utfallet själv, efter varje fil (Uppladdning.tsx).
          setSenast(u);
          setBesked(text(uppladdningstext(u)));
          void hamta();
        }}
      />
      <Bekraftelse
        oppen={rensa && (rensaOk || rensar)}
        titel={text({ sv: `Rensa ${period.fran} till ${period.till}?`, en: `Clear ${period.fran} to ${period.till}?` })}
        poster={alla.map((k) => ({ id: k.id, namn: text(namnAv(k)), under: [k.datum ?? text({ sv: "utan datum", en: "no date" }), radbelopp(k, locale)].join(" · ") }))}
        tillagg={rensfel ? <p className="text-[0.875rem] text-danger">{text(rensfel)}</p> : undefined}
        forklaring={text(rensatext(alla.length, alla.filter((k) => !k.datum).length))}
        handling={text({ sv: "Rensa perioden", en: "Clear the period" })}
        farlig
        upptagen={rensar}
        bekrafta={() => void rensaPerioden()}
        stang={() => setRensa(false)}
      />
    </Sida>
  );
}
