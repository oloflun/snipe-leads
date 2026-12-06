"use client";

import "@/components/crm/app/crm-vyer.css";
import { useCallback, useEffect, useRef, useState } from "react";
import NextLink from "next/link";
import { useRouter, useSearchParams } from "next/navigation";
import { ArrowDown, ArrowLeft, ArrowUp, Archive, ArchiveRestore, Plus, Radar, Trash2 } from "lucide-react";
import { Badge } from "@astryxdesign/core/Badge";
import { Banner } from "@astryxdesign/core/Banner";
import { Button } from "@astryxdesign/core/Button";
import { CheckboxInput } from "@astryxdesign/core/CheckboxInput";
import { EmptyState } from "@astryxdesign/core/EmptyState";
import { Icon } from "@astryxdesign/core/Icon";
import { IconButton } from "@astryxdesign/core/IconButton";
import { List, ListItem } from "@astryxdesign/core/List";
import { Selector } from "@astryxdesign/core/Selector";
import { Skeleton } from "@astryxdesign/core/Skeleton";
import { Table, pixel, proportional, type TableColumn } from "@astryxdesign/core/Table";
import { Text } from "@astryxdesign/core/Text";
import { TextArea } from "@astryxdesign/core/TextArea";
import { TextInput } from "@astryxdesign/core/TextInput";
import { Bekraftelse } from "@/components/crm/app/iris/Bekraftelse";
import { ErbjudandenSida } from "@/components/crm/app/iris/Erbjudanden";
import { KorIris } from "@/components/crm/app/iris/KorIris";
import { Korningsstatus, korningstid, lamnaStart } from "@/components/crm/app/iris/KorningarVy";
import { useDashboard } from "@/components/dashboard/DashboardContext";
import { ProduktMejl } from "@/components/crm/app/iris/ProduktMejl";
import { iBrukText } from "@/components/crm/app/iris/ProdukterVy";
import { Utfallsrad } from "@/components/crm/app/installningar/iris/delar";
import { Kolumnrubrik, Panelkort, Tabellskelett, Vyval, useRollratt, useSmal, type Skrivratt } from "@/components/crm/app/kit";
import { Felruta, Sida } from "@/components/crm/app/Sida";
import { adress } from "@/lib/crm/adress";
import { CrmFel } from "@/lib/crm/api";
import type { KorningsRad } from "@/lib/crm/iris/korning";
import { andraProdukt, arkiveraProdukt, hamtaProdukt, hamtaProduktensKorningar } from "@/lib/crm/iris/produktanrop";
import {
  BRANSCH_MAX,
  ETIKETT_MAX,
  FLIKAR,
  FLIKNAMN,
  INSTRUKTION_MAX,
  MAX_LANKAR,
  MAX_SEGMENT,
  NYTTA_MAX,
  PRODUKT_NAMN_MAX,
  URL_MAX,
  VARFOR_MAX,
  flikUr,
  giltigUrl,
  korningensUpplagg,
  testlage,
  type Lank,
  type Produkt,
  type Produktflik,
  type Segment,
  type UpplaggKort
} from "@/lib/crm/iris/produkter";
import { useLocale, type Localized } from "@/lib/i18n";

type Utfall = { text: Localized; fel: boolean } | null;
const felUtfall = (e: unknown): Utfall => ({ text: e instanceof CrmFel ? e.text : { sv: "Något gick fel. Försök igen.", en: "Something went wrong. Try again." }, fel: true });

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
 * Leads › Produkter › [produkt] (planen P6 steg 7): produkten som projekt, med flikarna
 * i vyraden (`?flik=`, mönstret från kundens sida i Plattform › Kunder):
 *
 * - **Översikt:** namn, nytta, instruktion och länkar, sparade med en knapp, vad mejlen
 *   skrivs i just nu, och Arkivera (eller Ta tillbaka).
 * - **Målgrupp:** segmenten i rangordning och offentlig sektor. De blir körningens
 *   branscher när Iris körs för produkten (flyttade hit från Inställningar › Iris).
 * - **Erbjudanden:** Erbjudanden.tsx inbäddad med produkten förvald.
 * - **Mejl:** uppläggen, redigeraren, Visa exempel och testet (ProduktMejl.tsx).
 * - **Körningar:** körningarna som beställts för produkten, med länk till körningens sida.
 *
 * Skrivningarna är stängda i läsrollen och under ett kundbesök (`useSkrivratt()`), och
 * backenden nekar dem på samma sätt (`require_skrivande_tenant`).
 */
export function ProduktVy({ id, bas = "/dashboard" }: Readonly<{ id: string; bas?: string }>) {
  const { text } = useLocale();
  const smal = useSmal();
  const params = useSearchParams();
  // Produkten, upplägget och testet: ägare och admin (rolltabellens produkter). Kör Iris för
  // produkten: rolltabellens kora_iris, så att en säljare med körrätt kör (planen P11).
  const skriv = useRollratt("produkter");
  const korratt = useRollratt("kora_iris");
  const [flik, setFlikState] = useState<Produktflik>(flikUr(params?.get("flik")));
  const setFlik = (f: Produktflik) => {
    setFlikState(f);
    // Flikens egna parametrar (en öppen panel) följer inte med till nästa flik.
    skrivAdress({ flik: f === "oversikt" ? null : f, upplagg: null, erbjudande: null });
  };

  const [produkt, setProdukt] = useState<Produkt | null>(null);
  const [fel, setFel] = useState<unknown>(null);
  const hamta = useCallback(async () => {
    try {
      setProdukt(await hamtaProdukt(id));
      setFel(null);
    } catch (e) {
      setFel(e);
    }
  }, [id]);
  useEffect(() => {
    void hamta();
  }, [hamta]);

  const flikval = smal ? (
    <Selector
      label={text({ sv: "Visa", en: "Show" })}
      isLabelHidden
      variant="secondary"
      size="md"
      value={flik}
      onChange={(v) => v && setFlik(v as Produktflik)}
      options={FLIKAR.map((f) => ({ value: f, label: text(FLIKNAMN[f]) }))}
    />
  ) : (
    <Vyval value={flik} onChange={setFlik} label={text({ sv: "Visa", en: "Show" })} val={FLIKAR.map((f) => ({ v: f, namn: text(FLIKNAMN[f]) }))} />
  );
  const tillbaka = adress(bas, "leads/produkter") + "?lista=1";
  const tillbakaKnapp = smal ? (
    <Button size="md" variant="ghost" href={tillbaka} icon={<Icon icon={ArrowLeft} size="sm" />} isIconOnly label={text({ sv: "Tillbaka till produkterna", en: "Back to the products" })} />
  ) : (
    <Button size="md" variant="ghost" href={tillbaka} icon={<Icon icon={ArrowLeft} size="sm" />} label={text({ sv: "Tillbaka till produkterna", en: "Back to the products" })}>
      {text({ sv: "Produkter", en: "Products" })}
    </Button>
  );

  return (
    <Sida
      objekt="produkter"
      rubrik={produkt?.namn || text({ sv: "Produkten", en: "The product" })}
      atgarder={tillbakaKnapp}
      vyrad={flikval}
      vyradHoger={produkt?.arkiverad ? <Badge variant="neutral" label={text({ sv: "Arkiverad", en: "Archived" })} /> : undefined}
    >
      {fel && !produkt ? (
        <div className="p-4 sm:p-6">
          <Felruta fel={fel} igen={<Button size="sm" label={text({ sv: "Försök igen", en: "Try again" })} onClick={() => void hamta()} />} />
        </div>
      ) : !produkt ? (
        <div className="flex flex-col gap-4 px-4 py-6 sm:px-6" aria-busy="true" aria-label={text({ sv: "Hämtar produkten", en: "Loading the product" })}>
          <Skeleton width="40%" height={20} />
          <Skeleton width="100%" height={120} />
          <Skeleton width="100%" height={120} />
        </div>
      ) : flik === "erbjudanden" ? (
        <ErbjudandenSida produkt={produkt.namn} bas={bas} />
      ) : (
        <div className="px-4 pb-8 pt-4 sm:px-6">
          {flik === "oversikt" ? (
            <OversiktFlik produkt={produkt} skriv={skriv} sparad={setProdukt} visaMejl={() => setFlik("mejl")} />
          ) : flik === "malgrupp" ? (
            <MalgruppFlik produkt={produkt} skriv={skriv} sparad={setProdukt} />
          ) : flik === "mejl" ? (
            produkt.id ? <ProduktMejl produkt={produkt} skriv={skriv} andrad={() => void hamta()} bas={bas} /> : null
          ) : (
            <KorningarFlik produkt={produkt} bas={bas} skriv={korratt} />
          )}
        </div>
      )}
    </Sida>
  );
}

// ---------------------------------------------------------------------------------------------
// Översikt
// ---------------------------------------------------------------------------------------------

type Lankrad = Lank & { nr: number };
let lopnr = 0;
const medNr = (l: Lank[]): Lankrad[] => l.map((x) => ({ ...x, nr: ++lopnr }));

function OversiktFlik({ produkt, skriv, sparad, visaMejl }: Readonly<{ produkt: Produkt; skriv: Skrivratt; sparad: (p: Produkt) => void; visaMejl: () => void }>) {
  const { text, locale } = useLocale();
  const tal = (n: number) => n.toLocaleString(locale === "sv" ? "sv-SE" : "en-GB");
  const [namn, setNamn] = useState(produkt.namn);
  const [nytta, setNytta] = useState(produkt.nytta);
  const [instruktion, setInstruktion] = useState(produkt.instruktion);
  const [lankar, setLankar] = useState<Lankrad[]>(() => medNr(produkt.lankar));
  const [sparar, setSparar] = useState(false);
  const [utfall, setUtfall] = useState<Utfall>(null);
  const [lankfel, setLankfel] = useState<Record<number, string>>({});
  const [namnfel, setNamnfel] = useState<string | null>(null);
  const [arkivera, setArkivera] = useState(false);
  const las = !skriv.far || sparar;

  const rena = lankar.map(({ etikett, url }) => ({ etikett: etikett.trim(), url: url.trim() }));
  const andrad =
    namn.trim() !== produkt.namn || nytta.trim() !== produkt.nytta || instruktion.trim() !== produkt.instruktion || JSON.stringify(rena) !== JSON.stringify(produkt.lankar);

  function angra() {
    setNamn(produkt.namn);
    setNytta(produkt.nytta);
    setInstruktion(produkt.instruktion);
    setLankar(medNr(produkt.lankar));
    setLankfel({});
    setNamnfel(null);
    setUtfall(null);
  }

  async function spara() {
    if (las || !produkt.id) return;
    const fel: Record<number, string> = {};
    for (const l of lankar) if (!giltigUrl(l.url)) fel[l.nr] = text({ sv: "Adressen ska börja med https:// eller http://.", en: "The address must start with https:// or http://." });
    setLankfel(fel);
    setNamnfel(namn.trim() ? null : text({ sv: "Ge produkten ett namn.", en: "Give the product a name." }));
    if (Object.keys(fel).length || !namn.trim()) return;
    setSparar(true);
    setUtfall(null);
    try {
      const ny = await andraProdukt(produkt.id, { namn: namn.trim(), nytta: nytta.trim(), instruktion: instruktion.trim(), lankar: rena });
      sparad(ny);
      setLankar(medNr(ny.lankar));
      setUtfall({ text: { sv: "Produkten är sparad. Gäller nya utkast.", en: "The product is saved. Applies to new drafts." }, fel: false });
    } catch (e) {
      setUtfall(felUtfall(e));
    } finally {
      setSparar(false);
    }
  }

  async function bytArkivering(arkiverad: boolean) {
    if (!produkt.id) return;
    setSparar(true);
    try {
      const ny = arkiverad ? await arkiveraProdukt(produkt.id) : await andraProdukt(produkt.id, { arkiverad: false });
      // Arkiveringen svarar utan uppläggen och testet: de står kvar som de var, utom testet som avslutas.
      sparad({ ...produkt, ...ny, upplagg: produkt.upplagg, test: arkiverad ? null : produkt.test });
      setUtfall({ text: arkiverad ? { sv: "Produkten är arkiverad.", en: "The product is archived." } : { sv: "Produkten är tillbaka.", en: "The product is back." }, fel: false });
    } catch (e) {
      setUtfall(felUtfall(e));
    } finally {
      setSparar(false);
      setArkivera(false);
    }
  }

  const tl = testlage(produkt.test ? { status: produkt.test.status, ledare: null } : null);
  return (
    <div className="flex max-w-[960px] flex-col gap-4">
      {produkt.arkiverad ? (
        <Banner
          status="info"
          container="card"
          title={text({ sv: "Produkten är arkiverad", en: "The product is archived" })}
          description={text({ sv: "Iris skriver inga nya mejl för den. Leads och trådar som hör till den går att läsa som förut.", en: "Iris writes no new emails for it. Leads and threads that belong to it can be read as before." })}
          endContent={<Button size="sm" variant="secondary" label={text({ sv: "Ta tillbaka produkten", en: "Bring the product back" })} icon={<Icon icon={ArchiveRestore} size="sm" />} isDisabled={!skriv.far || sparar} tooltip={skriv.skal ?? undefined} onClick={() => void bytArkivering(false)} />}
        />
      ) : null}

      <Panelkort id="produkt-mejlen" titel={text({ sv: "Mejlen just nu", en: "The emails right now" })} hoger={<Button size="sm" variant="ghost" label={text({ sv: "Visa mejlen", en: "Show the emails" })} onClick={visaMejl} />}>
        <p className="text-[0.875rem] text-ink2">
          {text({ sv: "Nya utkast skrivs i ", en: "New drafts are written in " })}
          <span className="font-semibold text-ink">{iBrukText(produkt, text, tal)}</span>
          {tl === "inget"
            ? text({ sv: ". Starta ett test under Mejl för att pröva två till fyra upplägg mot varandra.", en: ". Start a test under Emails to try two to four formats against each other." })
            : tl === "pausat"
              ? text({ sv: ". Testet är pausat, så nya utkast skrivs i standardupplägget tills det återupptas.", en: ". The test is paused, so new drafts use the default format until it resumes." })
              : text({ sv: ". Nya leads lottas mellan testets upplägg efter vikten.", en: ". New leads are spread across the test's formats by weight." })}
        </p>
      </Panelkort>

      <Panelkort id="produkt-uppgifter" titel={text({ sv: "Produkten", en: "The product" })}>
        <div className="flex flex-col gap-5">
          <TextInput
            label={text({ sv: "Namn", en: "Name" })}
            value={namn}
            onChange={(v) => {
              setNamn(v.slice(0, PRODUKT_NAMN_MAX));
              setNamnfel(null);
            }}
            width="100%"
            isDisabled={las}
            disabledMessage={skriv.skal ?? undefined}
            status={namnfel ? { type: "error", message: namnfel } : undefined}
          />
          <TextArea
            label={text({ sv: "Nyttan för kunden", en: "The benefit for the customer" })}
            description={text({ sv: "Vad kunden får, i en eller två meningar. Iris bygger mejlet kring det.", en: "What the customer gets, in one or two sentences. Iris builds the email around it." })}
            value={nytta}
            onChange={(v) => setNytta(v.slice(0, NYTTA_MAX))}
            rows={3}
            maxLength={NYTTA_MAX}
            htmlMaxLength={NYTTA_MAX}
            width="100%"
            isOptional
            isDisabled={las}
            disabledMessage={skriv.skal ?? undefined}
          />
          <TextArea
            label={text({ sv: "Det Iris ska veta om produkten", en: "What Iris should know about the product" })}
            description={text({
              sv: "Till exempel vad som skiljer den från andras, eller vad mejlen aldrig ska lova. Iris läser det som er beskrivning av produkten.",
              en: "For example what sets it apart, or what the emails must never promise. Iris reads it as your description of the product."
            })}
            value={instruktion}
            onChange={(v) => setInstruktion(v.slice(0, INSTRUKTION_MAX))}
            rows={4}
            maxLength={INSTRUKTION_MAX}
            htmlMaxLength={INSTRUKTION_MAX}
            width="100%"
            isOptional
            isDisabled={las}
            disabledMessage={skriv.skal ?? undefined}
          />
          <fieldset className="crm-formgrupp flex min-w-0 flex-col gap-3">
            <legend className="mb-3 text-[0.8125rem] font-semibold text-ink-muted">
              {text({ sv: `Länkar, ${lankar.length} av ${MAX_LANKAR}`, en: `Links, ${lankar.length} of ${MAX_LANKAR}` })}
            </legend>
            {lankar.length === 0 ? (
              <Text type="supporting" color="secondary">
                {text({ sv: "Inga länkar. En produktsida eller ett prisblad hjälper Iris att beskriva produkten rätt.", en: "No links. A product page or a price sheet helps Iris describe the product correctly." })}
              </Text>
            ) : null}
            <ol className="flex flex-col gap-3">
              {lankar.map((l, i) => (
                <li key={l.nr} className="crm-kallkort flex flex-col gap-3 rounded-[16px] p-4">
                  {/* Länkens huvudrad bär papperskorgen, som segmentlistan: på mobil hamnar den inte på en egen rad. */}
                  <span className="flex items-center justify-between gap-2">
                    <span className="text-[0.8125rem] font-semibold tabular-nums text-ink-muted">{text({ sv: `Länk ${i + 1}`, en: `Link ${i + 1}` })}</span>
                    <IconButton
                      label={text({ sv: `Ta bort länk ${i + 1}`, en: `Remove link ${i + 1}` })}
                      icon={<Icon icon={Trash2} size="sm" />}
                      variant="ghost"
                      size="sm"
                      isDisabled={las}
                      onClick={() => setLankar((x) => x.filter((y) => y.nr !== l.nr))}
                    />
                  </span>
                  <div className="grid grid-cols-1 items-start gap-3 sm:grid-cols-[minmax(0,1fr)_minmax(0,2fr)]">
                  <TextInput
                    label={text({ sv: "Etikett", en: "Label" })}
                    value={l.etikett}
                    onChange={(v) => setLankar((x) => x.map((y) => (y.nr === l.nr ? { ...y, etikett: v.slice(0, ETIKETT_MAX) } : y)))}
                    width="100%"
                    isOptional
                    isDisabled={las}
                  />
                  <TextInput
                    label={text({ sv: "Adress", en: "Address" })}
                    value={l.url}
                    onChange={(v) => {
                      setLankar((x) => x.map((y) => (y.nr === l.nr ? { ...y, url: v.slice(0, URL_MAX) } : y)));
                      setLankfel((f) => ({ ...f, [l.nr]: "" }));
                    }}
                    placeholder="https://"
                    width="100%"
                    isDisabled={las}
                    status={lankfel[l.nr] ? { type: "error", message: lankfel[l.nr] } : undefined}
                  />
                  </div>
                </li>
              ))}
            </ol>
            {lankar.length < MAX_LANKAR ? (
              <div>
                <Button size="sm" variant="secondary" label={text({ sv: "Lägg till länk", en: "Add link" })} icon={<Icon icon={Plus} size="sm" />} isDisabled={las} tooltip={skriv.skal ?? undefined} onClick={() => setLankar((x) => [...x, { etikett: "", url: "", nr: ++lopnr }])} />
              </div>
            ) : null}
          </fieldset>
          <Utfallsrad utfall={utfall}>
            {andrad ? <Button variant="ghost" label={text({ sv: "Ångra", en: "Undo" })} isDisabled={sparar} onClick={angra} /> : null}
            <Button
              variant="primary"
              label={text({ sv: "Spara produkten", en: "Save the product" })}
              isLoading={sparar}
              isDisabled={!skriv.far || !andrad}
              tooltip={skriv.skal ?? (!andrad ? text({ sv: "Inget är ändrat.", en: "Nothing has changed." }) : undefined)}
              onClick={() => void spara()}
            />
          </Utfallsrad>
        </div>
      </Panelkort>

      {!produkt.arkiverad ? (
        <Panelkort id="produkt-arkivera" titel={text({ sv: "Arkivera produkten", en: "Archive the product" })}>
          <div className="flex flex-wrap items-center justify-between gap-3">
            <p className="max-w-[62ch] text-[0.875rem] text-ink2">
              {text({
                sv: "Iris slutar skriva mejl för produkten och ett pågående test avslutas. Leads, trådar och mått står kvar, och produkten går att ta tillbaka.",
                en: "Iris stops writing emails for the product and a running test ends. Leads, threads and measures stay, and the product can be brought back."
              })}
            </p>
            <Button variant="secondary" className="crm-farlig" label={text({ sv: "Arkivera", en: "Archive" })} icon={<Icon icon={Archive} size="sm" />} isDisabled={!skriv.far || sparar} tooltip={skriv.skal ?? undefined} onClick={() => setArkivera(true)} />
          </div>
        </Panelkort>
      ) : null}

      <Bekraftelse
        oppen={arkivera}
        titel={text({ sv: "Produkten arkiveras:", en: "The product is archived:" })}
        poster={[{ id: produkt.id ?? "produkt", namn: produkt.namn }]}
        forklaring={text({ sv: "Iris skriver inga nya mejl för den och ett pågående test avslutas. Det går att ta tillbaka produkten.", en: "Iris writes no new emails for it and a running test ends. The product can be brought back." })}
        handling={text({ sv: "Arkivera produkten", en: "Archive the product" })}
        farlig
        upptagen={sparar}
        bekrafta={() => void bytArkivering(true)}
        stang={() => setArkivera(false)}
      />
    </div>
  );
}

// ---------------------------------------------------------------------------------------------
// Målgrupp
// ---------------------------------------------------------------------------------------------

type Segmentrad = Segment & { nr: number };
const segMedNr = (s: Segment[]): Segmentrad[] => s.map((x) => ({ ...x, nr: ++lopnr }));

function MalgruppFlik({ produkt, skriv, sparad }: Readonly<{ produkt: Produkt; skriv: Skrivratt; sparad: (p: Produkt) => void }>) {
  const { text } = useLocale();
  const [segment, setSegment] = useState<Segmentrad[]>(() => segMedNr(produkt.malgrupp.segment));
  const [offentlig, setOffentlig] = useState(produkt.malgrupp.offentlig_sektor);
  const [sparar, setSparar] = useState(false);
  const [utfall, setUtfall] = useState<Utfall>(null);
  const [flyttbesked, setFlyttbesked] = useState("");
  const fokusEfter = useRef<string | null>(null);
  useEffect(() => {
    if (!fokusEfter.current) return;
    document.getElementById(fokusEfter.current)?.focus();
    fokusEfter.current = null;
  });
  const las = !skriv.far || sparar;
  const rena = segment.map(({ bransch, varfor }) => ({ bransch: bransch.trim(), varfor: varfor.trim() })).filter((s) => s.bransch);
  const andrad = JSON.stringify(rena) !== JSON.stringify(produkt.malgrupp.segment) || offentlig !== produkt.malgrupp.offentlig_sektor;
  const segmentnamn = (s: Segmentrad, i: number) => s.bransch.trim() || text({ sv: `Segment ${i + 1}`, en: `Segment ${i + 1}` });

  function flytta(i: number, steg: -1 | 1) {
    const j = i + steg;
    if (j < 0 || j >= segment.length) return;
    const ny = [...segment];
    [ny[i], ny[j]] = [ny[j], ny[i]];
    setSegment(ny);
    setFlyttbesked(text({ sv: `${segmentnamn(segment[i], i)} flyttat till plats ${j + 1} av ${ny.length}.`, en: `${segmentnamn(segment[i], i)} moved to position ${j + 1} of ${ny.length}.` }));
    const kant = j === 0 || j === ny.length - 1;
    fokusEfter.current = `produktsegment-${kant ? (steg < 0 ? "ned" : "upp") : steg < 0 ? "upp" : "ned"}-${segment[i].nr}`;
  }

  async function spara() {
    if (las || !produkt.id) return;
    setSparar(true);
    setUtfall(null);
    try {
      const ny = await andraProdukt(produkt.id, { malgrupp: { segment: rena, offentlig_sektor: offentlig } });
      sparad(ny);
      setSegment(segMedNr(ny.malgrupp.segment));
      setUtfall({ text: { sv: "Målgruppen är sparad. Gäller nästa körning för produkten.", en: "The audience is saved. Applies to the next run for the product." }, fel: false });
    } catch (e) {
      setUtfall(felUtfall(e));
    } finally {
      setSparar(false);
    }
  }

  return (
    <div className="flex max-w-[960px] flex-col gap-4">
      <Panelkort id="produkt-malgrupp" titel={text({ sv: "Målgrupp", en: "Audience" })}>
        <div className="flex flex-col gap-5">
          <Text type="supporting" color="secondary">
            {text({
              sv: "Segmenten blir körningens branscher när ni kör Iris för produkten och inte anger egna. De söks i den ordning de står. Utan egna segment söker Iris efter er gemensamma profil.",
              en: "The segments become the run's industries when you run Iris for the product without entering your own. They are searched in the order listed. Without segments of its own, Iris searches by your shared profile."
            })}
          </Text>
          <fieldset className="crm-formgrupp flex min-w-0 flex-col gap-3">
            <legend className="mb-3 text-[0.8125rem] font-semibold text-ink-muted">
              {text({ sv: `Segment, bäst först, ${segment.length} av ${MAX_SEGMENT}`, en: `Segments, best first, ${segment.length} of ${MAX_SEGMENT}` })}
            </legend>
            {segment.length === 0 ? (
              <Text type="supporting" color="secondary">
                {text({ sv: "Inga segment för produkten än.", en: "No segments for the product yet." })}
              </Text>
            ) : null}
            <ol className="flex flex-col gap-3">
              {segment.map((s, i) => (
                <li key={s.nr} className="crm-kallkort flex flex-col gap-3 rounded-[16px] p-4">
                  <span className="flex items-center justify-between gap-2">
                    <span className="text-[0.8125rem] font-semibold tabular-nums text-ink-muted">{text({ sv: `Plats ${i + 1}`, en: `Position ${i + 1}` })}</span>
                    <span className="flex items-center gap-1">
                      <IconButton id={`produktsegment-upp-${s.nr}`} label={text({ sv: `Flytta upp ${segmentnamn(s, i)}`, en: `Move up ${segmentnamn(s, i)}` })} icon={<Icon icon={ArrowUp} size="sm" />} variant="ghost" size="sm" isDisabled={las || i === 0} onClick={() => flytta(i, -1)} />
                      <IconButton id={`produktsegment-ned-${s.nr}`} label={text({ sv: `Flytta ned ${segmentnamn(s, i)}`, en: `Move down ${segmentnamn(s, i)}` })} icon={<Icon icon={ArrowDown} size="sm" />} variant="ghost" size="sm" isDisabled={las || i === segment.length - 1} onClick={() => flytta(i, 1)} />
                      <IconButton label={text({ sv: `Ta bort ${segmentnamn(s, i)}`, en: `Remove ${segmentnamn(s, i)}` })} icon={<Icon icon={Trash2} size="sm" />} variant="ghost" size="sm" isDisabled={las} onClick={() => setSegment((x) => x.filter((y) => y.nr !== s.nr))} />
                    </span>
                  </span>
                  <TextInput
                    id={`produktsegment-bransch-${s.nr}`}
                    label={text({ sv: "Bransch", en: "Industry" })}
                    value={s.bransch}
                    onChange={(v) => setSegment((x) => x.map((y) => (y.nr === s.nr ? { ...y, bransch: v.slice(0, BRANSCH_MAX) } : y)))}
                    width="100%"
                    isDisabled={las}
                    disabledMessage={skriv.skal ?? undefined}
                  />
                  <TextArea
                    label={text({ sv: "Varför de passar", en: "Why they fit" })}
                    value={s.varfor}
                    onChange={(v) => setSegment((x) => x.map((y) => (y.nr === s.nr ? { ...y, varfor: v.slice(0, VARFOR_MAX) } : y)))}
                    rows={2}
                    maxLength={VARFOR_MAX}
                    htmlMaxLength={VARFOR_MAX}
                    width="100%"
                    isOptional
                    isDisabled={las}
                    disabledMessage={skriv.skal ?? undefined}
                  />
                </li>
              ))}
            </ol>
            <span role="status" className="sr-only">
              {flyttbesked}
            </span>
            {segment.length < MAX_SEGMENT ? (
              <div>
                <Button
                  size="sm"
                  variant="secondary"
                  label={text({ sv: "Lägg till segment", en: "Add segment" })}
                  icon={<Icon icon={Plus} size="sm" />}
                  isDisabled={las}
                  tooltip={skriv.skal ?? undefined}
                  onClick={() => {
                    const rad = { bransch: "", varfor: "", nr: ++lopnr };
                    setSegment((x) => [...x, rad]);
                    fokusEfter.current = `produktsegment-bransch-${rad.nr}`;
                  }}
                />
              </div>
            ) : null}
          </fieldset>
          <CheckboxInput
            label={text({ sv: "Produkten säljs till offentlig sektor och skolor", en: "The product is sold to the public sector and schools" })}
            description={text({ sv: "Annars väljer Iris bara privata bolag för produkten.", en: "Otherwise Iris only picks private companies for the product." })}
            value={offentlig}
            onChange={(v) => setOffentlig(v)}
            isDisabled={las}
          />
          <Utfallsrad utfall={utfall}>
            <Button
              variant="primary"
              label={text({ sv: "Spara målgruppen", en: "Save the audience" })}
              isLoading={sparar}
              isDisabled={!skriv.far || !andrad}
              tooltip={skriv.skal ?? (!andrad ? text({ sv: "Inget är ändrat.", en: "Nothing has changed." }) : undefined)}
              onClick={() => void spara()}
            />
          </Utfallsrad>
        </div>
      </Panelkort>
    </div>
  );
}

// ---------------------------------------------------------------------------------------------
// Körningar
// ---------------------------------------------------------------------------------------------

/**
 * Kör Iris för produkten (planen P6 steg 8): dialogen öppnas med produkten förvald, och
 * starten lämnas till Leads › Körningar, där förloppet och utfallet följs som för en start
 * därifrån, också efter en omladdning.
 */
function KorningarFlik({ produkt, bas, skriv }: Readonly<{ produkt: Produkt; bas: string; skriv: Skrivratt }>) {
  const { text } = useLocale();
  const router = useRouter();
  const { identitet } = useDashboard();
  const [ny, setNy] = useState(false);
  return (
    <div className="flex flex-col gap-4">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <p className="max-w-[70ch] text-[0.875rem] text-ink2">
          {text({
            sv: "En körning för produkten letar i produktens målgrupp och skriver utkasten i produktens upplägg.",
            en: "A run for the product searches the product's target group and writes the drafts in the product's format."
          })}
        </p>
        <Button
          variant="secondary"
          label={text({ sv: "Kör Iris för produkten", en: "Run Iris for the product" })}
          icon={<Icon icon={Radar} size="sm" />}
          isDisabled={!skriv.far || produkt.arkiverad || !produkt.id}
          tooltip={skriv.skal ?? (produkt.arkiverad ? text({ sv: "Produkten är arkiverad. Ta tillbaka den först.", en: "The product is archived. Restore it first." }) : undefined)}
          onClick={() => setNy(true)}
        />
      </div>
      <KorningarLista produkt={produkt} bas={bas} />
      <KorIris
        oppen={ny}
        stang={() => setNy(false)}
        produktId={produkt.id}
        bas={bas}
        startad={(s) => {
          setNy(false);
          lamnaStart(identitet, s);
          router.push(adress(bas, "leads/korningar"));
        }}
      />
    </div>
  );
}

function KorningarLista({ produkt, bas }: Readonly<{ produkt: Produkt; bas: string }>) {
  const { text, locale } = useLocale();
  const smal = useSmal();
  const router = useRouter();
  const tal = (n: number) => n.toLocaleString(locale === "sv" ? "sv-SE" : "en-GB");
  const [rader, setRader] = useState<KorningsRad[] | null>(null);
  const [fel, setFel] = useState<unknown>(null);
  const hamta = useCallback(async () => {
    if (!produkt.id) return;
    try {
      setRader((await hamtaProduktensKorningar(produkt.id)).korningar ?? []);
      setFel(null);
    } catch (e) {
      setFel(e);
    }
  }, [produkt.id]);
  useEffect(() => {
    void hamta();
  }, [hamta]);

  const vag = (id: string) => adress(bas, `leads/korningar/${encodeURIComponent(id)}`);
  const upplaggText = (r: KorningsRad) => {
    const namn = korningensUpplagg(r.korning?.struktur ?? null, produkt.upplagg.map((u: UpplaggKort) => ({ ...u, last: u.bas !== "eget" })));
    return namn ? text(namn) : text({ sv: "Produktens upplägg", en: "The product's format" });
  };
  const leadsText = (r: KorningsRad) => (r.korning ? text({ sv: `${tal(r.korning.levererade)} av ${tal(r.korning.mal)}`, en: `${tal(r.korning.levererade)} of ${tal(r.korning.mal)}` }) : "-");
  const kolumner: TableColumn<KorningsRad>[] = [
    {
      key: "created_at",
      header: <Kolumnrubrik ikon={Radar}>{text({ sv: "Körning", en: "Run" })}</Kolumnrubrik>,
      width: proportional(1, { minWidth: 200 }),
      renderCell: (r) => (
        <NextLink
          href={vag(r.job_id)}
          className="crm-chip inline-flex h-7 items-center rounded-[6px] px-2 text-[0.875rem] font-semibold text-ink"
          aria-label={text({ sv: `Öppna körningen ${korningstid(r.created_at, locale)}`, en: `Open the run ${korningstid(r.created_at, locale)}` })}
        >
          {korningstid(r.created_at, locale)}
        </NextLink>
      )
    },
    { key: "status", header: text({ sv: "Läge", en: "Status" }), width: pixel(200), renderCell: (r) => <Korningsstatus rad={r} /> },
    { key: "leads", header: text({ sv: "Leads", en: "Leads" }), width: pixel(120), renderCell: (r) => <span className="text-[0.875rem] tabular-nums text-ink2">{leadsText(r)}</span> },
    { key: "upplagg", header: text({ sv: "Upplägg", en: "Format" }), width: pixel(220), renderCell: (r) => <span className="block truncate text-[0.875rem] text-ink2">{upplaggText(r)}</span> }
  ];

  if (fel && !rader) return <Felruta fel={fel} igen={<Button size="sm" label={text({ sv: "Försök igen", en: "Try again" })} onClick={() => void hamta()} />} />;
  if (!rader) return <Tabellskelett rader={3} kolumner={smal ? 2 : 4} markering={false} label={text({ sv: "Hämtar körningarna", en: "Loading the runs" })} />;
  if (!rader.length) {
    return (
      <EmptyState
        icon={<Icon icon={Radar} size="lg" color="secondary" />}
        title={text({ sv: "Inga körningar för produkten än", en: "No runs for the product yet" })}
        description={text({
          sv: "Körningar ni startar för produkten står här. När Iris väljer produkt per bolag står körningen bara under Körningar.",
          en: "Runs you start for the product are listed here. When Iris picks the product per company, the run is only listed under Runs."
        })}
        actions={<Button variant="secondary" label={text({ sv: "Till körningarna", en: "Go to the runs" })} href={adress(bas, "leads/korningar")} />}
      />
    );
  }
  return smal ? (
    <List hasDividers density="balanced" edge="padded">
      {rader.map((r) => (
        <ListItem key={r.job_id} label={<span className="font-semibold text-ink">{korningstid(r.created_at, locale)}</span>} description={`${leadsText(r)} leads. ${upplaggText(r)}.`} endContent={<Korningsstatus rad={r} />} onClick={() => router.push(vag(r.job_id))} />
      ))}
    </List>
  ) : (
    <div className="crm-tabell crm-tabell-utan-val -mx-4 sm:-mx-6">
      <Table<KorningsRad> data={rader} columns={kolumner} idKey="job_id" density="balanced" dividers="rows" hasHover textOverflow="truncate" />
    </div>
  );
}
