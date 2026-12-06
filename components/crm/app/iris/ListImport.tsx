"use client";

import { useEffect, useMemo, useRef, useState } from "react";
import { Banner } from "@astryxdesign/core/Banner";
import { Button } from "@astryxdesign/core/Button";
import { CheckboxInput } from "@astryxdesign/core/CheckboxInput";
import { List, ListItem } from "@astryxdesign/core/List";
import { Pagination } from "@astryxdesign/core/Pagination";
import { RadioList, RadioListItem } from "@astryxdesign/core/RadioList";
import { Selector } from "@astryxdesign/core/Selector";
import { Spinner } from "@astryxdesign/core/Spinner";
import { Table, pixel, proportional, type TableColumn } from "@astryxdesign/core/Table";
import { TextInput } from "@astryxdesign/core/TextInput";
import { Filval, Importforlopp, Importguide, Kolumnkoppling, Stegrubrik, type Filkolumn } from "@/components/crm/app/Importguide";
import { Vyval, useSmal, type Skrivratt } from "@/components/crm/app/kit";
import { CrmFel } from "@/lib/crm/api";
import { irisAnrop } from "@/lib/crm/iris/anrop";
import type { Hoppade, Importinfo, Lista } from "@/lib/crm/iris/listor";
import { KUNDTEXT, hamtaNyckel, laddaUppSummor, raknaSats } from "@/lib/crm/iris/skyddad";
import { uppladdningensHopp } from "@/lib/crm/iris/uppladdningskvitto";
import { useLocale, type Localized } from "@/lib/i18n";
import { ImportFel, MAX_FILSTORLEK, lasImportfil, type ImportFelkod, type Importfil } from "@/lib/leads/importfil";
import { FLERVAL, bytKolumnval, gissaKolumner, tolkaTabell, type ImportFalt, type Kolumnval } from "@/lib/leads/importmallar";
import { sammanfatta, tolkaRader, type Radutfall } from "@/lib/leads/importrader";
import type { Anmarkningskod } from "@/lib/leads/importvarden";

/**
 * Importen av en egen lista eller av befintliga kunder (LK-100 till LK-106,
 * LK-143 till LK-146), i importguidens fyra steg: Fil, Kolumner, Granska, Klart.
 * Beteendet följer dagens `components/leads/ImportLista.tsx`; filen tolkas av
 * samma `lib/leads/import*.ts` i webbläsaren, och inget skickas förrän
 * granskningen (som inte skriver något) och importen.
 *
 * `kalla="crm"`: kundens BEFINTLIGA kunder (migration 098). Samma steg, men
 * listan blir en uteslutningsmängd och granskas inte mot servern.
 *
 * En kundlista laddas upp SKYDDAD om kunden inte väljer annat (planen P10,
 * migration 200): raderna räknas om till kontrollsummor här i webbläsaren, och
 * bara summorna skickas (`lib/crm/iris/skyddad.ts`). Varken filnamnet,
 * kolumnerna eller en enda cell följer med, så listan får inget sparat kvitto.
 */

const MAX_RADER = 5000;
const SATS = 500;
const VISA_STEG = 50;

type Steg = "fil" | "kolumner" | "granska" | "klart";
const STEG: Steg[] = ["fil", "kolumner", "granska", "klart"];
const STEGNAMN: Record<Steg, Localized> = {
  fil: { sv: "Fil", en: "File" },
  kolumner: { sv: "Kolumner", en: "Columns" },
  granska: { sv: "Granska", en: "Review" },
  klart: { sv: "Klart", en: "Done" }
};

type Flagga = "kund" | "lead" | "sparrad";
type Radstatus = "ok" | "anmarkning" | "utan_bolag" | "dubblett" | Flagga;
type Radfilter = "alla" | "importeras" | "anmarkning" | "hoppas";
type Skydd = "skyddad" | "lasbar";
type Importsvar = { list: Lista; antal: number; hoppade_over: number; hoppade?: Partial<Hoppade> };

const VAL_ETIKETT: Record<Kolumnval, Localized> = {
  company_name: { sv: "Bolag", en: "Company" },
  orgnr: { sv: "Org.nr", en: "Org. no." },
  contact_name: { sv: "Kontaktperson", en: "Contact person" },
  fornamn: { sv: "Förnamn", en: "First name" },
  efternamn: { sv: "Efternamn", en: "Last name" },
  contact_role: { sv: "Roll", en: "Role" },
  contact_email: { sv: "E-post", en: "Email" },
  contact_phone: { sv: "Telefon", en: "Phone" },
  website: { sv: "Webbplats", en: "Website" },
  ort: { sv: "Ort", en: "City" },
  avtalsslut: { sv: "Avtalsslut", en: "Contract end" },
  extra: { sv: "Ta med som extra uppgift", en: "Keep as an extra detail" },
  hoppa: { sv: "Importera inte", en: "Do not import" }
};
const FALTVAL: Kolumnval[] = ["company_name", "orgnr", "contact_name", "fornamn", "efternamn", "contact_role", "contact_email", "contact_phone", "website", "ort", "avtalsslut", "extra", "hoppa"];

const FELTEXT: Record<ImportFelkod, Localized> = {
  xls: {
    sv: "Det gamla Excel-formatet (.xls) går inte att läsa. Öppna filen i Excel och spara den som Excel-arbetsbok (.xlsx) eller CSV.",
    en: "The old Excel format (.xls) cannot be read. Open the file in Excel and save it as an Excel workbook (.xlsx) or CSV."
  },
  format: { sv: "Filen innehåller ingen tabell som går att läsa. Ladda upp en CSV-fil eller en Excel-arbetsbok (.xlsx).", en: "The file holds no table that can be read. Upload a CSV file or an Excel workbook (.xlsx)." },
  stor: { sv: "Filen är större än 15 MB. Dela upp den, eller spara bara de kolumner som behövs.", en: "The file is larger than 15 MB. Split it, or save only the columns that are needed." },
  trasig: { sv: "Filen gick inte att öppna. Spara den på nytt från programmet den kommer ifrån och försök igen.", en: "The file could not be opened. Save it again from the program it came from and try again." },
  tom: { sv: "Filen har inga rader.", en: "The file has no rows." }
};

const ANMARKNING: Record<Anmarkningskod, Localized> = {
  epost: { sv: "är ingen giltig adress", en: "is not a valid address" },
  telefon: { sv: "är inget telefonnummer", en: "is not a phone number" },
  orgnr: { sv: "är inget giltigt org.nr", en: "is not a valid org. no." },
  personnummer: { sv: "är ett personnummer och sparas inte", en: "is a personal identity number and is not stored" },
  webb: { sv: "är ingen webbadress", en: "is not a web address" },
  datum: { sv: "går inte att läsa som datum", en: "cannot be read as a date" },
  excel: { sv: "är ett tal som Excel gjort om, siffrorna saknas", en: "is a number Excel has converted, the digits are gone" }
};

const HOPPSKAL: Record<Exclude<Radstatus, "ok" | "anmarkning">, Localized> = {
  utan_bolag: { sv: "bolagsnamn saknas", en: "no company name" },
  dubblett: { sv: "samma bolag står redan i filen", en: "the same company is already in the file" },
  kund: { sv: "redan din kund", en: "already your customer" },
  lead: { sv: "finns redan bland dina leads", en: "already among your leads" },
  sparrad: { sv: "adressen har avböjt kontakt", en: "the address has declined contact" }
};

function radstatus(u: Radutfall, flagga: Flagga | null, taMedLeads: boolean): Radstatus {
  if (!u.rad) return "utan_bolag";
  if (u.dubblettAv !== undefined) return "dubblett";
  if (flagga && !(flagga === "lead" && taMedLeads)) return flagga;
  return u.anmarkningar.length ? "anmarkning" : "ok";
}
const importeras = (s: Radstatus) => s === "ok" || s === "anmarkning";
const felText = (e: unknown, text: (v: Localized) => string) =>
  e instanceof CrmFel ? text(e.text) : text({ sv: "Något gick fel. Försök igen.", en: "Something went wrong. Try again." });

type Granskad = { index: number; u: Radutfall; s: Radstatus };

export function ListImport({
  oppen,
  kalla,
  demo,
  skriv,
  stang,
  onKlar,
  onOppna
}: Readonly<{
  oppen: boolean;
  kalla: "import" | "crm";
  demo: boolean;
  /** Importen har inget testläge i backenden: stängd under kundbesök och i läsrollen. */
  skriv: Skrivratt;
  stang: () => void;
  onKlar: (lista: Lista) => void;
  onOppna?: (lista: Lista) => void;
}>) {
  const crm = kalla === "crm";
  const { text, locale } = useLocale();
  const smal = useSmal();
  const tal = (n: number) => n.toLocaleString(locale === "en" ? "en-GB" : "sv-SE");

  const [steg, setSteg] = useState<Steg>("fil");
  const [fil, setFil] = useState<{ namn: string; innehall: Importfil } | null>(null);
  const [bladIndex, setBladIndex] = useState(0);
  const [rubrikrad, setRubrikrad] = useState<number | undefined>(undefined);
  const [val, setVal] = useState<Kolumnval[]>([]);
  const [titel, setTitel] = useState("");
  const [laser, setLaser] = useState(false);
  const [fel, setFel] = useState<string | null>(null);
  const [flaggor, setFlaggor] = useState<(Flagga | null)[] | null>(null);
  const [granskar, setGranskar] = useState(false);
  const [taMedLeads, setTaMedLeads] = useState(false);
  const [filter, setFilter] = useState<Radfilter>("alla");
  const [sida, setSida] = useState(1);
  const [forlopp, setForlopp] = useState<{ klara: number; totalt: number } | null>(null);
  const [importerar, setImporterar] = useState(false);
  const [kvitto, setKvitto] = useState<{ lista: Lista; importerade: number; hoppade: Hoppade; anmarkningar: number; skyddad: boolean } | null>(null);
  /** Kundlistans lagring. Skyddad är förvald; valet låses när uppladdningen har börjat. */
  const [skydd, setSkydd] = useState<Skydd>("skyddad");
  const skyddad = crm && skydd === "skyddad";
  /** En import som stannat halvvägs fortsätter härifrån i stället för att börja om (LK-105). */
  const pagaende = useRef<{ listId: string; klara: number; importerade: number; server: Hoppade } | null>(null);

  const blad = fil?.innehall.blad[bladIndex];
  const tabell = useMemo(() => (blad ? tolkaTabell(blad.rader, rubrikrad) : null), [blad, rubrikrad]);
  const utfall = useMemo(() => (tabell ? tolkaRader(tabell, val) : []), [tabell, val]);
  const summering = useMemo(() => sammanfatta(utfall), [utfall]);
  const kandidater = useMemo(() => utfall.filter((u) => u.rad && u.dubblettAv === undefined), [utfall]);
  const statusar = useMemo(() => {
    const flaggaFor = new Map(kandidater.map((u, i) => [u.index, flaggor?.[i] ?? null]));
    return utfall.map((u) => radstatus(u, flaggaFor.get(u.index) ?? null, taMedLeads));
  }, [utfall, kandidater, flaggor, taMedLeads]);
  const antal = useMemo(() => {
    const n: Record<Radstatus, number> = { ok: 0, anmarkning: 0, utan_bolag: 0, dubblett: 0, kund: 0, lead: 0, sparrad: 0 };
    for (const s of statusar) n[s]++;
    return n;
  }, [statusar]);
  const attImportera = useMemo(() => utfall.filter((_, i) => importeras(statusar[i])), [utfall, statusar]);
  const antalLeads = flaggor?.filter((f) => f === "lead").length ?? 0;

  const nollstall = () => {
    setFlaggor(null);
    setFilter("alla");
    setSida(1);
  };
  function valjTabell(innehall: Importfil, nyttBlad: number, nyRubrikrad: number | undefined) {
    setBladIndex(nyttBlad);
    setRubrikrad(nyRubrikrad);
    setVal(gissaKolumner(tolkaTabell(innehall.blad[nyttBlad].rader, nyRubrikrad)));
    nollstall();
  }

  async function lasFil(f: File) {
    if (laser) return;
    setFel(null);
    // För stor fil: importens egen text, innan filen läses in i minnet (lasImportfil prövar samma gräns).
    if (f.size > MAX_FILSTORLEK) {
      setFel(text(FELTEXT.stor));
      return;
    }
    setLaser(true);
    try {
      const innehall = await lasImportfil(new Uint8Array(await f.arrayBuffer()));
      setFil({ namn: f.name, innehall });
      valjTabell(innehall, 0, undefined);
      setTitel(crm ? text({ sv: "Befintliga kunder (CRM)", en: "Existing customers (CRM)" }) : f.name.replace(/\.[a-z0-9]+$/i, ""));
      pagaende.current = null;
      setKvitto(null);
      setForlopp(null);
      setSteg("kolumner");
    } catch (orsak) {
      setFel(orsak instanceof ImportFel ? text(FELTEXT[orsak.kod]) : text(FELTEXT.trasig));
    } finally {
      setLaser(false);
    }
  }

  async function granska() {
    setFel(null);
    setSteg("granska");
    if (demo || crm || kandidater.length === 0) {
      setFlaggor(kandidater.map(() => null));
      return;
    }
    setGranskar(true);
    try {
      const svar = await irisAnrop<{ flaggor: (Flagga | null)[] }>("/leads/import/granska", {
        method: "POST",
        body: JSON.stringify({ kalla, rader: kandidater.map((u) => ({ company_name: u.rad!.company_name, orgnr: u.rad!.orgnr, contact_email: u.rad!.contact_email })) })
      });
      setFlaggor(svar.flaggor);
    } catch (orsak) {
      setFel(felText(orsak, text));
      setSteg("kolumner");
    } finally {
      setGranskar(false);
    }
  }

  async function importera() {
    if (!fil || !tabell || importerar || !skriv.far || demo || attImportera.length === 0 || attImportera.length > MAX_RADER) return;
    const rader = attImportera.map((u) => u.rad!);
    const hallna: Hoppade = { utan_bolag: antal.utan_bolag, dubbletter: antal.dubblett, redan_kund: antal.kund, redan_lead: antal.lead, sparrade: antal.sparrad, allman_doman: 0 };
    const info: Importinfo = {
      fil: fil.namn,
      format: fil.innehall.format,
      rader_i_fil: tabell.data.length,
      importerade: rader.length,
      hoppade: hallna,
      anmarkningar: antal.anmarkning,
      kolumner: Object.fromEntries(tabell.rubriker.flatMap((r, i) => (val[i] === "hoppa" ? [] : [[r || `${i + 1}`, val[i]]]))),
      importerad_at: new Date().toISOString()
    };
    setImporterar(true);
    setFel(null);
    const lage = pagaende.current ?? { listId: "", klara: 0, importerade: 0, server: { utan_bolag: 0, dubbletter: 0, redan_kund: 0, redan_lead: 0, sparrade: 0, allman_doman: 0 } };
    setForlopp({ klara: lage.klara, totalt: rader.length });
    /**
     * Kvittot som sparas på listan (LK-105): det som hölls kvar här plus det servern hoppat över i
     * satserna som redan svarat. Det första anropet skapar listan med kvittot, och det sista ersätter
     * det (leads_suite.importera: med `list_id` ersätter `importinfo` det sparade), så att kvittot
     * efter en omladdning bär serverns summor. Den sista satsens egna överhopp vet servern först i
     * svaret; de räknas här som importerade (granskningen har redan sorterat bort kunder, leads,
     * spärrar och dubbletter, så de är i regel noll).
     */
    const kvittoFor = (satsen: number): Importinfo => {
      const h = { ...hallna };
      for (const k of Object.keys(h) as (keyof Hoppade)[]) h[k] = (h[k] ?? 0) + (lage.server[k] ?? 0);
      return { ...info, importerade: lage.importerade + satsen, hoppade: h };
    };
    try {
      let lista: Lista | null = null;
      // Skyddad kundlista: nyckeln hämtas en gång, och varje sats räknas om till summor innan den skickas.
      const nyckel = skyddad ? await hamtaNyckel() : null;
      while (nyckel && lage.klara < rader.length) {
        const sats = rader.slice(lage.klara, lage.klara + SATS);
        const summor = await raknaSats(
          nyckel,
          sats.map((r) => ({ namn: r.company_name, orgnr: r.orgnr, webbplats: r.website, epost: r.contact_email }))
        );
        // En sats där ingen rad gav något att räkna på (inget namn, nummer eller domän) skickas inte: backenden kräver minst en rad.
        if (summor.length) {
          const svar = await laddaUppSummor(lage.listId ? { list_id: lage.listId } : { titel: titel.trim() || text({ sv: "Befintliga kunder (CRM)", en: "Existing customers (CRM)" }) }, summor);
          lista = svar.list;
          lage.listId = svar.list.id;
          lage.importerade += svar.antal;
          const hopp = uppladdningensHopp(svar, sats.length - summor.length);
          lage.server.dubbletter += hopp.dubbletter;
          lage.server.allman_doman = (lage.server.allman_doman ?? 0) + hopp.allman_doman;
          lage.server.utan_bolag += hopp.utan_bolag;
        } else {
          lage.server.utan_bolag += sats.length;
        }
        lage.klara = Math.min(lage.klara + SATS, rader.length);
        pagaende.current = lage;
        setForlopp({ klara: lage.klara, totalt: rader.length });
      }
      while (!nyckel && lage.klara < rader.length) {
        const sats = rader.slice(lage.klara, lage.klara + SATS);
        const sista = lage.klara + sats.length >= rader.length;
        const svar = await irisAnrop<Importsvar>("/leads/import", {
          method: "POST",
          body: JSON.stringify({
            kalla,
            rader: sats,
            ta_med_leads: taMedLeads,
            ...(lage.listId
              ? { list_id: lage.listId, ...(sista ? { importinfo: kvittoFor(sats.length) } : {}) }
              : { titel: titel.trim() || fil.namn, importinfo: kvittoFor(sats.length) })
          })
        });
        lista = svar.list;
        lage.listId = svar.list.id;
        lage.klara = Math.min(lage.klara + SATS, rader.length);
        lage.importerade += svar.antal;
        for (const k of Object.keys(lage.server) as (keyof Hoppade)[]) lage.server[k] = (lage.server[k] ?? 0) + (svar.hoppade?.[k] ?? 0);
        pagaende.current = lage;
        setForlopp({ klara: lage.klara, totalt: rader.length });
      }
      if (!lista) return;
      const hoppade = { ...hallna };
      for (const k of Object.keys(hoppade) as (keyof Hoppade)[]) hoppade[k] = (hoppade[k] ?? 0) + (lage.server[k] ?? 0);
      setKvitto({ lista, importerade: lage.importerade, hoppade, anmarkningar: antal.anmarkning, skyddad });
      pagaende.current = null;
      setSteg("klart");
      onKlar(lista);
    } catch (orsak) {
      setFel(felText(orsak, text));
    } finally {
      setImporterar(false);
    }
  }

  function borjaOm() {
    setFil(null);
    setKvitto(null);
    setForlopp(null);
    setFel(null);
    pagaende.current = null;
    nollstall();
    setSteg("fil");
  }
  // En stängd guide som är klar börjar om nästa gång den öppnas; en pågående står kvar.
  useEffect(() => {
    if (!oppen && steg === "klart") borjaOm();
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [oppen]);

  // ---- Delarna ------------------------------------------------------------------------
  const harData = useMemo(() => (tabell ? tabell.rubriker.map((_, i) => tabell.data.some((rad) => (rad[i] ?? "").trim() !== "")) : []), [tabell]);
  const exempel = (kol: number) => {
    const sedda: string[] = [];
    for (const rad of tabell?.data ?? []) {
      const v = (rad[kol] ?? "").replace(/\s+/g, " ").trim();
      if (v && !sedda.includes(v)) sedda.push(v.length > 40 ? `${v.slice(0, 40)}…` : v);
      if (sedda.length === 3) break;
    }
    return sedda.join(" · ");
  };
  const tomma = harData.filter((d) => !d).length;
  const kanda = val.filter((v, i) => harData[i] && v !== "hoppa").length;
  const utanBolagskolumn = !val.includes("company_name");
  const visarAvtal = val.includes("avtalsslut");
  const harFlerval = [...FLERVAL].some((f) => val.filter((v) => v === f).length > 1);
  const kolumnnamn = (r: string, i: number) => r || text({ sv: `Kolumn ${i + 1}`, en: `Column ${i + 1}` });
  const filkolumner: Filkolumn[] = (tabell?.rubriker ?? []).flatMap((r, i) => (harData[i] ? [{ index: i, rubrik: kolumnnamn(r, i), exempel: exempel(i) }] : []));

  const hoppadeRader = (h: Hoppade): string[] =>
    (
      [
        [h.utan_bolag, { sv: "utan bolagsnamn", en: "without a company name" }],
        [h.dubbletter, h.dubbletter === 1 ? { sv: "dubblett", en: "duplicate" } : { sv: "dubbletter", en: "duplicates" }],
        [h.redan_kund, { sv: "som redan är kunder", en: "that are already customers" }],
        [h.redan_lead, { sv: "som redan är leads", en: "that are already leads" }],
        [h.sparrade, { sv: "som avböjt kontakt", en: "that have declined contact" }],
        [h.allman_doman ?? 0, { sv: "med bara en allmän e-postdomän (gmail, hotmail)", en: "with only a common email domain (gmail, hotmail)" }]
      ] as [number, Localized][]
    )
      .filter(([n]) => n > 0)
      .map(([n, l]) => `${tal(n)} ${text(l)}`);
  const hoppasNu = hoppadeRader({ utan_bolag: antal.utan_bolag, dubbletter: antal.dubblett, redan_kund: antal.kund, redan_lead: antal.lead, sparrade: antal.sparrad });

  const granskade: Granskad[] = useMemo(
    () =>
      utfall
        .map((u, i) => ({ index: u.index, u, s: statusar[i] }))
        .filter(({ s }) => filter === "alla" || (filter === "importeras" ? importeras(s) : filter === "anmarkning" ? s === "anmarkning" : !importeras(s))),
    [utfall, statusar, filter]
  );
  const sidansGranskade = granskade.slice((sida - 1) * VISA_STEG, sida * VISA_STEG);

  function utfallstext(u: Radutfall, s: Radstatus): string {
    if (s === "ok") return text({ sv: "Importeras", en: "Imported" });
    if (s === "anmarkning") return u.anmarkningar.map((a) => `${text(VAL_ETIKETT[a.falt as ImportFalt])}: ”${a.varde}” ${text(ANMARKNING[a.kod])}`).join(". ");
    return text({ sv: `Hoppas över: ${text(HOPPSKAL[s])}`, en: `Skipped: ${text(HOPPSKAL[s])}` });
  }

  // Bredderna ska rymmas i dialogen också med kolumnen Avtalsslut: tabellen är 870 px, de två
  // fasta kolumnerna tar 240, och resten delas på vikterna (4,7). Minsta bredd delat med vikt
  // får därför vara högst 134 för varje kolumn. Med 140 för Bolag blev tabellen 898 px, och
  // utfallets text ("Hoppas över: bolagsnamn saknas") klipptes i dialogens högerkant.
  const granskkolumner = useMemo<TableColumn<Granskad>[]>(
    () => [
      { key: "bolag", header: text({ sv: "Bolag", en: "Company" }), width: proportional(1, { minWidth: 130 }), renderCell: ({ u }) => <span className="block truncate font-semibold text-ink">{u.rad?.company_name ?? text({ sv: "(inget bolagsnamn)", en: "(no company name)" })}</span> },
      { key: "kontakt", header: text({ sv: "Kontakt", en: "Contact" }), width: proportional(1, { minWidth: 120 }), renderCell: ({ u }) => <span className="block truncate">{[u.rad?.contact_name, u.rad?.contact_role].filter(Boolean).join(", ") || "-"}</span> },
      { key: "epost", header: text(VAL_ETIKETT.contact_email), width: proportional(0.9, { minWidth: 120 }), renderCell: ({ u }) => <span className="block truncate">{u.rad?.contact_email ?? "-"}</span> },
      { key: "tel", header: text(VAL_ETIKETT.contact_phone), width: pixel(130), renderCell: ({ u }) => <span className="block truncate tabular-nums">{u.rad?.contact_phone ?? "-"}</span> },
      ...(visarAvtal ? [{ key: "avtal", header: text(VAL_ETIKETT.avtalsslut), width: pixel(110), renderCell: ({ u }: Granskad) => <span className="tabular-nums">{u.rad?.avtalsslut ?? "-"}</span> }] : []),
      {
        key: "utfall",
        header: text({ sv: "Utfall", en: "Outcome" }),
        width: proportional(1.8, { minWidth: 180 }),
        renderCell: ({ u, s }) => {
          const t = utfallstext(u, s);
          return (
            <span className={`line-clamp-2 whitespace-normal break-words ${s === "anmarkning" ? "text-warning" : importeras(s) ? "text-ink" : "text-ink-muted"}`} title={t}>
              {t}
            </span>
          );
        }
      }
    ],
    // eslint-disable-next-line react-hooks/exhaustive-deps
    [text, visarAvtal, locale]
  );

  // ---- Stegen -------------------------------------------------------------------------
  const nu = STEG.indexOf(steg);
  const stangd = !skriv.far ? (skriv.skal ?? undefined) : demo ? text({ sv: "Importen sparas inte i demon.", en: "The import is not saved in the demo." }) : undefined;
  const titelText = crm ? text({ sv: "Ladda upp befintliga kunder", en: "Upload existing customers" }) : text({ sv: "Importera lista", en: "Import a list" });

  let innehall: React.ReactNode = null;
  let fot: React.ReactNode = null;
  if (steg === "fil") {
    innehall = (
      <div className="flex flex-col gap-4">
        <Stegrubrik
          rubrik={text({ sv: "Välj filen", en: "Choose the file" })}
          rad={
            crm
              ? text({ sv: "Exportera kundlistan ur ert CRM. Iris och leadslistorna hoppar sedan över de bolagen, så att ni aldrig får en befintlig kund som lead.", en: "Export the customer list from your CRM. Iris and the lead lists then skip those companies, so you never get an existing customer as a lead." })
              : text({ sv: "Till exempel gamla prospekt eller förlorade affärer. Filen läses här i webbläsaren och inget sparas förrän du importerar.", en: "For example old prospects or lost deals. The file is read here in the browser and nothing is saved until you import." })
          }
        />
        <Filval
          label={text({ sv: "Släpp filen här eller välj en fil", en: "Drop the file here or choose a file" })}
          beskrivning={text({
            sv: "CSV, text eller Excel (.xlsx). Exporten kan komma ur HubSpot, Pipedrive, Salesforce, Dynamics, Lime, Upsales, SuperOffice, Fortnox, Visma eller ett eget kalkylblad.",
            en: "CSV, text or Excel (.xlsx). The export can come from HubSpot, Pipedrive, Salesforce, Dynamics, Lime, Upsales, SuperOffice, Fortnox, Visma or your own spreadsheet."
          })}
          laser={laser}
          fel={fel}
          onFil={(f) => void lasFil(f)}
        />
        {laser ? (
          <span className="inline-flex items-center gap-2 text-[0.875rem] text-ink-muted" role="status">
            <Spinner size="sm" />
            {text({ sv: "Läser filen", en: "Reading the file" })}
          </span>
        ) : null}
      </div>
    );
    fot = <Button label={text({ sv: "Avbryt", en: "Cancel" })} variant="ghost" isDisabled={laser} onClick={stang} />;
  } else if (steg === "kolumner" && fil && tabell) {
    innehall = (
      <div className="flex flex-col gap-4">
        <Stegrubrik
          rubrik={fil.namn}
          rad={
            tabell.data.length === 1
              ? text({ sv: `1 rad. ${kanda} av ${harData.length - tomma} kolumner kändes igen. Kontrollera valen och ändra där det behövs.`, en: `1 row. ${kanda} of ${harData.length - tomma} columns were recognised. Check the choices and change them where needed.` })
              : text({ sv: `${tal(tabell.data.length)} rader. ${kanda} av ${harData.length - tomma} kolumner kändes igen. Kontrollera valen och ändra där det behövs.`, en: `${tal(tabell.data.length)} rows. ${kanda} of ${harData.length - tomma} columns were recognised. Check the choices and change them where needed.` })
          }
        />
        {crm ? (
          <div className="flex flex-col gap-2">
            <RadioList label={text({ sv: "Så lagras listan", en: "How the list is stored" })} value={skydd} onChange={(v) => setSkydd(v as Skydd)} size="sm" isDisabled={importerar || pagaende.current !== null}>
              <RadioListItem
                value="skyddad"
                label={text({ sv: "Skyddad", en: "Protected" })}
                description={text({ sv: "Bara kontrollsummor lämnar din webbläsare. Ingen hos Snajp kan läsa listan.", en: "Only checksums leave your browser. Nobody at Snajp can read the list." })}
              />
              <RadioListItem
                value="lasbar"
                label={text({ sv: "Läsbar", en: "Readable" })}
                description={text({ sv: "Välj den om ni vill arbeta kunderna i Snajp CRM.", en: "Choose it if you want to work the customers in Snajp CRM." })}
              />
            </RadioList>
            {skyddad ? <p className="max-w-[75ch] text-[0.8125rem] leading-relaxed text-ink-muted">{text(KUNDTEXT)}</p> : null}
          </div>
        ) : null}
        <div className="grid gap-3 sm:grid-cols-3">
          <TextInput label={text({ sv: "Listans namn", en: "List name" })} value={titel} onChange={(v) => setTitel(v.slice(0, 200))} width="100%" />
          {fil.innehall.blad.length > 1 ? (
            <Selector
              label={text({ sv: "Blad", en: "Sheet" })}
              value={String(bladIndex)}
              onChange={(v) => v != null && valjTabell(fil.innehall, Number(v), undefined)}
              options={fil.innehall.blad.map((b, i) => ({ value: String(i), label: `${b.namn || text({ sv: `Blad ${i + 1}`, en: `Sheet ${i + 1}` })} (${tal(b.rader.length)})` }))}
              width="100%"
            />
          ) : null}
          <Selector
            label={text({ sv: "Rubrikrad", en: "Header row" })}
            value={String(tabell.rubrikrad)}
            onChange={(v) => v != null && valjTabell(fil.innehall, bladIndex, Number(v))}
            options={[
              ...(blad?.rader ?? []).slice(0, 10).map((rad, i) => ({ value: String(i), label: text({ sv: `Rad ${i + 1}: ${rad.filter(Boolean).slice(0, 3).join(", ").slice(0, 60)}`, en: `Row ${i + 1}: ${rad.filter(Boolean).slice(0, 3).join(", ").slice(0, 60)}` }) })),
              { value: "-1", label: text({ sv: "Filen saknar rubrikrad", en: "The file has no header row" }) }
            ]}
            width="100%"
          />
        </div>
        {tabell.data.length === 0 ? (
          <Banner status="error" container="card" title={text({ sv: "Filen har inga rader under rubrikraden.", en: "The file has no rows below the header row." })} />
        ) : (
          <>
            <Kolumnkoppling
              kolumner={filkolumner}
              val={val}
              alternativ={FALTVAL.map((v) => ({ value: v, label: text(VAL_ETIKETT[v]) }))}
              onVal={(i, v) => {
                setVal((nu) => bytKolumnval(nu, i, v as Kolumnval));
                nollstall();
              }}
            />
            <p className="max-w-[75ch] text-[0.8125rem] leading-relaxed text-ink-muted">
              {[
                text({ sv: "Extra uppgifter följer med raden som de står i filen. Kolumner du inte väljer lämnas utanför.", en: "Extra details follow the row as they stand in the file. Columns you do not choose are left out." }),
                harFlerval ? text({ sv: "Flera kolumner har samma fält. Den första med ett giltigt värde används, rad för rad.", en: "Several columns share a field. The first one with a valid value is used, row by row." }) : null,
                tomma === 1 ? text({ sv: "1 tom kolumn visas inte.", en: "1 empty column is not shown." }) : tomma > 1 ? text({ sv: `${tomma} tomma kolumner visas inte.`, en: `${tomma} empty columns are not shown.` }) : null,
                tabell.bortrensade > 0 ? text({ sv: `${tabell.bortrensade} rader är rapportfot, summor eller upprepade rubriker och räknas inte.`, en: `${tabell.bortrensade} rows are report footers, totals or repeated headers and are not counted.` }) : null
              ]
                .filter(Boolean)
                .join(" ")}
            </p>
          </>
        )}
        {utanBolagskolumn && tabell.data.length > 0 ? <Banner status="warning" container="card" title={text({ sv: "Välj vilken kolumn som är bolagsnamnet.", en: "Choose which column holds the company name." })} /> : null}
        <div role="status">{fel ? <p className="text-[0.8125rem] text-danger">{fel}</p> : null}</div>
      </div>
    );
    fot = (
      <>
        <Button label={text({ sv: "Välj en annan fil", en: "Choose another file" })} variant="ghost" onClick={borjaOm} />
        <Button
          label={summering.rader === 1 ? text({ sv: "Granska 1 rad", en: "Review 1 row" }) : text({ sv: `Granska ${tal(summering.rader)} rader`, en: `Review ${tal(summering.rader)} rows` })}
          variant="primary"
          isDisabled={utanBolagskolumn || summering.importeras === 0}
          onClick={() => void granska()}
        />
      </>
    );
  } else if (steg === "granska" && fil && tabell) {
    const filterval: { v: Radfilter; namn: string; n: number }[] = [
      { v: "alla", namn: text({ sv: "Alla", en: "All" }), n: statusar.length },
      { v: "importeras", namn: text({ sv: "Importeras", en: "Imported" }), n: antal.ok + antal.anmarkning },
      { v: "anmarkning", namn: text({ sv: "Med anmärkning", en: "With remarks" }), n: antal.anmarkning },
      { v: "hoppas", namn: text({ sv: "Hoppas över", en: "Skipped" }), n: statusar.length - antal.ok - antal.anmarkning }
    ];
    const rubrik =
      flaggor === null
        ? text({ sv: "Jämför med dina kunder och leads", en: "Comparing with your customers and leads" })
        : crm
          ? attImportera.length === 1
            ? text({ sv: "1 kund sparas", en: "1 customer will be saved" })
            : text({ sv: `${tal(attImportera.length)} kunder sparas`, en: `${tal(attImportera.length)} customers will be saved` })
          : text({ sv: `${tal(attImportera.length)} av ${tal(summering.rader)} rader importeras`, en: `${tal(attImportera.length)} of ${tal(summering.rader)} rows will be imported` });
    const medEpost = attImportera.filter((u) => u.rad?.contact_email).length;
    const medTel = attImportera.filter((u) => u.rad?.contact_phone).length;
    innehall = (
      <div className="flex flex-col gap-4">
        <Stegrubrik
          rubrik={rubrik}
          rad={
            flaggor === null
              ? null
              : [
                  crm ? null : text({ sv: `${tal(medEpost)} med e-post`, en: `${tal(medEpost)} with email` }),
                  crm ? null : text({ sv: `${tal(medTel)} med telefon`, en: `${tal(medTel)} with phone` }),
                  visarAvtal ? text({ sv: `${tal(attImportera.filter((u) => u.rad?.avtalsslut).length)} med avtalsslut`, en: `${tal(attImportera.filter((u) => u.rad?.avtalsslut).length)} with contract end` }) : null,
                  antal.anmarkning > 0 ? text({ sv: `${tal(antal.anmarkning)} med värden som lämnas tomma`, en: `${tal(antal.anmarkning)} with values that are left empty` }) : null,
                  hoppasNu.length ? text({ sv: `Hoppas över: ${hoppasNu.join(", ")}`, en: `Skipped: ${hoppasNu.join(", ")}` }) : null,
                  skyddad ? text({ sv: "Tabellen finns bara här i webbläsaren, bara kontrollsummor sparas", en: "The table exists only here in the browser, only checksums are saved" }) : null
                ]
                  .filter(Boolean)
                  .join(" · ")
          }
        />
        {granskar || flaggor === null ? (
          <span className="inline-flex items-center gap-2 text-[0.875rem] text-ink-muted" role="status">
            <Spinner size="sm" />
            {text({ sv: "Granskningen skriver ingenting", en: "The review writes nothing" })}
          </span>
        ) : (
          <>
            {antalLeads > 0 ? (
              <CheckboxInput
                label={text({ sv: `Ta med bolag som redan finns bland dina leads (${tal(antalLeads)})`, en: `Include companies that are already among your leads (${tal(antalLeads)})` })}
                value={taMedLeads}
                onChange={setTaMedLeads}
                isDisabled={importerar || pagaende.current !== null}
              />
            ) : null}
            {smal ? (
              <Selector
                label={text({ sv: "Utfall", en: "Outcome" })}
                isLabelHidden
                size="md"
                value={filter}
                onChange={(v) => {
                  if (!v) return;
                  setFilter(v as Radfilter);
                  setSida(1);
                }}
                options={filterval.map((f) => ({ value: f.v, label: `${f.namn}  ${tal(f.n)}` }))}
              />
            ) : (
              <Vyval
                value={filter}
                onChange={(v) => {
                  setFilter(v);
                  setSida(1);
                }}
                label={text({ sv: "Utfall", en: "Outcome" })}
                val={filterval.map((f) => ({ v: f.v, namn: f.namn, antal: tal(f.n) }))}
              />
            )}
            {smal ? (
              <List hasDividers density="balanced" aria-label={text({ sv: "Filens rader", en: "The file's rows" })}>
                {sidansGranskade.map(({ index, u, s }) => (
                  <ListItem
                    key={index}
                    label={<span className="font-semibold text-ink">{u.rad?.company_name ?? text({ sv: "(inget bolagsnamn)", en: "(no company name)" })}</span>}
                    description={
                      <span className="flex flex-col gap-0.5 pt-0.5">
                        <span className="truncate text-[0.8125rem] text-ink-muted">{[u.rad?.contact_email, u.rad?.contact_phone].filter(Boolean).join(" · ") || "-"}</span>
                        <span className={`whitespace-normal text-[0.8125rem] ${s === "anmarkning" ? "text-warning" : importeras(s) ? "text-ink2" : "text-ink-muted"}`}>{utfallstext(u, s)}</span>
                      </span>
                    }
                  />
                ))}
              </List>
            ) : (
              <div className="crm-tabell crm-tabell-utan-val crm-tabellram overflow-hidden">
                <Table<Granskad>
                  data={sidansGranskade}
                  columns={granskkolumner}
                  idKey="index"
                  density="compact"
                  dividers="rows"
                  textOverflow="truncate"
                  emptyState={<p className="py-6 text-center text-[0.875rem] text-ink-muted">{text({ sv: "Inga rader i det här urvalet.", en: "No rows in this selection." })}</p>}
                />
              </div>
            )}
            {granskade.length > VISA_STEG ? (
              <div className="flex justify-end">
                <Pagination page={sida} onChange={setSida} totalItems={granskade.length} pageSize={VISA_STEG} variant="compact" size="sm" label={text({ sv: "Sidor", en: "Pages" })} />
              </div>
            ) : null}
            {attImportera.length > MAX_RADER ? (
              <Banner
                status="error"
                container="card"
                title={text({
                  sv: `En lista rymmer högst ${tal(MAX_RADER)} rader och filen ger ${tal(attImportera.length)}. Dela upp filen, till exempel efter avtalsslut eller ort.`,
                  en: `A list holds at most ${tal(MAX_RADER)} rows and the file gives ${tal(attImportera.length)}. Split the file, for example by contract end or city.`
                })}
              />
            ) : null}
            {forlopp ? (
              <Importforlopp
                klara={forlopp.klara}
                totalt={forlopp.totalt}
                etikett={
                  skyddad
                    ? text({ sv: `Räknar kontrollsummor och sparar ${tal(forlopp.klara)} av ${tal(forlopp.totalt)}`, en: `Calculating checksums and saving ${tal(forlopp.klara)} of ${tal(forlopp.totalt)}` })
                    : text({ sv: `Importerar ${tal(forlopp.klara)} av ${tal(forlopp.totalt)}`, en: `Importing ${tal(forlopp.klara)} of ${tal(forlopp.totalt)}` })
                }
              />
            ) : null}
          </>
        )}
        <div role="status">{fel ? <p className="text-[0.8125rem] text-danger">{fel}</p> : null}</div>
      </div>
    );
    fot = (
      <>
        {/* En import som börjat går inte att backa ur: raderna som redan ligger i listan kom ur den här kopplingen. */}
        <Button label={text({ sv: "Tillbaka", en: "Back" })} variant="ghost" isDisabled={importerar || pagaende.current !== null} onClick={() => setSteg("kolumner")} />
        <Button
          variant="primary"
          label={
            pagaende.current && !importerar
              ? text({ sv: "Försök igen", en: "Try again" })
              : crm
                ? attImportera.length === 1
                  ? text({ sv: "Spara 1 kund", en: "Save 1 customer" })
                  : text({ sv: `Spara ${tal(attImportera.length)} kunder`, en: `Save ${tal(attImportera.length)} customers` })
                : attImportera.length === 1
                  ? text({ sv: "Importera 1 rad", en: "Import 1 row" })
                  : text({ sv: `Importera ${tal(attImportera.length)} rader`, en: `Import ${tal(attImportera.length)} rows` })
          }
          isLoading={importerar}
          isDisabled={flaggor === null || !!stangd || attImportera.length === 0 || attImportera.length > MAX_RADER}
          tooltip={stangd}
          onClick={() => void importera()}
        />
      </>
    );
  } else if (steg === "klart" && kvitto) {
    const hopp = hoppadeRader(kvitto.hoppade);
    innehall = (
      <div className="flex flex-col gap-4" role="status">
        <Stegrubrik
          rubrik={
            kvitto.skyddad
              ? kvitto.importerade === 1
                ? text({ sv: `1 kund sparad som kontrollsummor i ${kvitto.lista.titel}`, en: `1 customer saved as checksums to ${kvitto.lista.titel}` })
                : text({ sv: `${tal(kvitto.importerade)} kunder sparade som kontrollsummor i ${kvitto.lista.titel}`, en: `${tal(kvitto.importerade)} customers saved as checksums to ${kvitto.lista.titel}` })
              : crm
              ? kvitto.importerade === 1
                ? text({ sv: `1 kund sparad i ${kvitto.lista.titel}`, en: `1 customer saved to ${kvitto.lista.titel}` })
                : text({ sv: `${tal(kvitto.importerade)} kunder sparade i ${kvitto.lista.titel}`, en: `${tal(kvitto.importerade)} customers saved to ${kvitto.lista.titel}` })
              : kvitto.importerade === 1
                ? text({ sv: `1 bolag importerat till ${kvitto.lista.titel}`, en: `1 company imported to ${kvitto.lista.titel}` })
                : text({ sv: `${tal(kvitto.importerade)} bolag importerade till ${kvitto.lista.titel}`, en: `${tal(kvitto.importerade)} companies imported to ${kvitto.lista.titel}` })
          }
          rad={
            [
              crm ? text({ sv: "Iris och listorna hoppar över dem från och med nu.", en: "Iris and the lists skip them from now on." }) : null,
              hopp.length ? text({ sv: `Hoppades över: ${hopp.join(", ")}.`, en: `Skipped: ${hopp.join(", ")}.` }) : null,
              kvitto.anmarkningar === 1
                ? text({ sv: "1 rad har värden som lämnats tomma.", en: "1 row has values that were left empty." })
                : kvitto.anmarkningar
                  ? text({ sv: `${tal(kvitto.anmarkningar)} rader har värden som lämnats tomma.`, en: `${tal(kvitto.anmarkningar)} rows have values that were left empty.` })
                  : null,
              kvitto.skyddad
                ? text({ sv: "Listan går inte att läsa i efterhand, så behåll er egen fil. Under Befintliga kunder kan ni fråga om ett visst bolag står på den.", en: "The list cannot be read afterwards, so keep your own file. Under Existing customers you can ask whether a particular company is on it." })
                : text({ sv: "Kvittot står kvar på listan.", en: "The receipt stays on the list." })
            ]
              .filter(Boolean)
              .join(" ") || null
          }
        />
      </div>
    );
    fot = (
      <>
        <Button label={text({ sv: "Importera en fil till", en: "Import another file" })} variant="ghost" onClick={borjaOm} />
        {onOppna && !crm ? (
          <Button label={text({ sv: "Öppna listan", en: "Open the list" })} variant="primary" onClick={() => onOppna(kvitto.lista)} />
        ) : (
          <Button label={text({ sv: "Klar", en: "Done" })} variant="primary" onClick={stang} />
        )}
      </>
    );
  }

  return (
    <Importguide
      oppen={oppen}
      titel={titelText}
      undertitel={stangd}
      steg={STEG.map((s) => text(STEGNAMN[s]))}
      aktivt={nu}
      upptagen={laser || granskar || importerar}
      stang={stang}
      fot={fot}
    >
      {innehall}
    </Importguide>
  );
}
