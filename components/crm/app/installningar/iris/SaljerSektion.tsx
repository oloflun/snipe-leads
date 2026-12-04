"use client";

import { useEffect, useMemo, useRef, useState } from "react";
import { ArrowDown, ArrowUp, Plus, Trash2 } from "lucide-react";
import { Button } from "@astryxdesign/core/Button";
import { CheckboxInput } from "@astryxdesign/core/CheckboxInput";
import { Icon } from "@astryxdesign/core/Icon";
import { IconButton } from "@astryxdesign/core/IconButton";
import { Text } from "@astryxdesign/core/Text";
import { TextArea } from "@astryxdesign/core/TextArea";
import { TextInput } from "@astryxdesign/core/TextInput";
import { Krocklank, Panelkort } from "@/components/crm/app/kit";
import { useOsparat } from "@/components/crm/app/installningar/Osparat";
import { Utfallsrad, useIrisKonfig, useKortsparning } from "@/components/crm/app/installningar/iris/delar";
import { CrmFel } from "@/lib/crm/api";
import {
  BRANSCH_MAX,
  MAX_PRODUKTER,
  MAX_SEGMENT,
  NYTTA_MAX,
  PRODUKTNAMN_MAX,
  VARFOR_MAX,
  pydantiskText,
  type Produkt,
  type Segment
} from "@/lib/crm/iris/installningar";
import { useLocale } from "@/lib/i18n";

/**
 * Vad ni säljer (IN-103 till IN-107, LK-068): kundens produkter (Iris väljer EN
 * per bolag och skriver bara om den), målsegmenten i rangordning och om bolaget
 * säljer till offentlig sektor. Allt sparas med en knapp; en borttagen rad går
 * att ångra. Facit för beteendet: components/leads/IrisProdukter.tsx.
 */

type ProduktRad = Produkt & { id: string };
type SegmentRad = Segment & { id: string };
type Borttagen = { typ: "produkt"; rad: ProduktRad; plats: number } | { typ: "segment"; rad: SegmentRad; plats: number };

let lopnr = 0;
const nyttId = () => `rad-${++lopnr}`;

function flytta<X>(lista: X[], i: number, steg: number): X[] {
  const j = i + steg;
  if (j < 0 || j >= lista.length) return lista;
  const ny = [...lista];
  [ny[i], ny[j]] = [ny[j], ny[i]];
  return ny;
}

const utanId = (p: ProduktRad[], s: SegmentRad[], o: boolean) =>
  JSON.stringify({ p: p.filter((x) => x.namn.trim()).map(({ namn, nytta }) => [namn.trim(), nytta.trim()]), s: s.filter((x) => x.bransch.trim()).map(({ bransch, varfor }) => [bransch.trim(), varfor.trim()]), o });

export function SaljerSektion({ bas = "/dashboard" }: Readonly<{ bas?: string }>) {
  const { text } = useLocale();
  const { konfig, spara, skriv } = useIrisKonfig();
  const startProdukter = useMemo(() => konfig.produkter.map((p) => ({ ...p, id: nyttId() })), [konfig.produkter]);
  const startSegment = useMemo(() => konfig.segment.map((s) => ({ ...s, id: nyttId() })), [konfig.segment]);
  const [produkter, setProdukter] = useState<ProduktRad[]>(startProdukter);
  const [segment, setSegment] = useState<SegmentRad[]>(startSegment);
  const [offentlig, setOffentlig] = useState(konfig.offentlig_sektor);
  const [borttagen, setBorttagen] = useState<Borttagen | null>(null);
  const [faltfel, setFaltfel] = useState<Record<string, string>>({});
  const [flyttbesked, setFlyttbesked] = useState("");
  const { sparar, utfall, setUtfall, kor } = useKortsparning();
  const fokusEfter = useRef<string | null>(null);

  useEffect(() => setProdukter(startProdukter), [startProdukter]);
  useEffect(() => setSegment(startSegment), [startSegment]);
  useEffect(() => setOffentlig(konfig.offentlig_sektor), [konfig.offentlig_sektor]);

  // Fokus efter en ändring: elementets id, satt före renderingen och läst efter den.
  useEffect(() => {
    if (!fokusEfter.current) return;
    document.getElementById(fokusEfter.current)?.focus();
    fokusEfter.current = null;
  });

  const andrad = utanId(produkter, segment, offentlig) !== utanId(startProdukter, startSegment, konfig.offentlig_sektor);
  useOsparat("iris-saljer", { sv: "produkterna och målsegmenten", en: "the products and target segments" }, andrad);

  const las = !skriv.far;
  const fel = (nyckel: string) => (faltfel[nyckel] ? { type: "error" as const, message: faltfel[nyckel] } : undefined);

  async function sparaAllt() {
    if (sparar || !andrad) return;
    setFaltfel({});
    const ut = {
      produkter: produkter.filter((p) => p.namn.trim()).map(({ namn, nytta }) => ({ namn: namn.trim(), nytta: nytta.trim() })),
      segment: segment.filter((s) => s.bransch.trim()).map(({ bransch, varfor }) => ({ bransch: bransch.trim(), varfor: varfor.trim() })),
      offentlig_sektor: offentlig
    };
    // Raderna som sparas, med sina id:n, så att backendens fältfel (`produkter.2.namn`) hamnar på rätt rad.
    const sparadeProdukter = produkter.filter((p) => p.namn.trim());
    const sparadeSegment = segment.filter((s) => s.bransch.trim());
    const ok = await kor(
      async () => {
        try {
          await spara(ut);
        } catch (orsak) {
          if (orsak instanceof CrmFel && orsak.falt.length) {
            const nya: Record<string, string> = {};
            for (const f of orsak.falt) {
              const [lista, plats, falt] = f.field.split(".");
              const rad = lista === "produkter" ? sparadeProdukter[Number(plats)] : lista === "segment" ? sparadeSegment[Number(plats)] : undefined;
              if (rad && falt) nya[`${rad.id}.${falt}`] = text(pydantiskText(f.code));
            }
            setFaltfel(nya);
          }
          throw orsak;
        }
      },
      { sv: "Sparat. Gäller från nästa körning.", en: "Saved. Applies from the next run." }
    );
    if (ok) setBorttagen(null);
  }

  function taBortProdukt(i: number) {
    const rad = produkter[i];
    const kvar = produkter.filter((_, j) => j !== i);
    setProdukter(kvar);
    setBorttagen({ typ: "produkt", rad, plats: i });
    const namn = rad.namn.trim() || text({ sv: `Produkt ${i + 1}`, en: `Product ${i + 1}` });
    setUtfall({ text: { sv: `${namn} borttagen.`, en: `${namn} removed.` }, fel: false });
    const granne = kvar[Math.min(i, kvar.length - 1)];
    fokusEfter.current = granne ? `produkt-namn-${granne.id}` : "lagg-till-produkt";
  }

  function taBortSegment(i: number) {
    const rad = segment[i];
    const kvar = segment.filter((_, j) => j !== i);
    setSegment(kvar);
    setBorttagen({ typ: "segment", rad, plats: i });
    const namn = rad.bransch.trim() || text({ sv: `Segment ${i + 1}`, en: `Segment ${i + 1}` });
    setUtfall({ text: { sv: `${namn} borttaget.`, en: `${namn} removed.` }, fel: false });
    const granne = kvar[Math.min(i, kvar.length - 1)];
    fokusEfter.current = granne ? `segment-bransch-${granne.id}` : "lagg-till-segment";
  }

  function angra() {
    if (!borttagen) return;
    if (borttagen.typ === "produkt") {
      const ny = [...produkter];
      ny.splice(borttagen.plats, 0, borttagen.rad);
      setProdukter(ny);
      fokusEfter.current = `produkt-namn-${borttagen.rad.id}`;
    } else {
      const ny = [...segment];
      ny.splice(borttagen.plats, 0, borttagen.rad);
      setSegment(ny);
      fokusEfter.current = `segment-bransch-${borttagen.rad.id}`;
    }
    setBorttagen(null);
    setUtfall(null);
  }

  function flyttaSegment(i: number, steg: number) {
    const ny = flytta(segment, i, steg);
    if (ny === segment) return;
    setSegment(ny);
    const plats = i + steg;
    const namn = segment[i].bransch.trim() || text({ sv: `Segment ${i + 1}`, en: `Segment ${i + 1}` });
    setFlyttbesked(text({ sv: `${namn} flyttat till plats ${plats + 1} av ${ny.length}.`, en: `${namn} moved to position ${plats + 1} of ${ny.length}.` }));
    // Fokus följer raden; vid kanten byts till den andra pilen, som går att trycka.
    const kant = plats === 0 || plats === ny.length - 1;
    fokusEfter.current = `segment-${kant ? (steg < 0 ? "ned" : "upp") : steg < 0 ? "upp" : "ned"}-${segment[i].id}`;
  }

  const produktnamn = (p: ProduktRad, i: number) => p.namn.trim() || text({ sv: `Produkt ${i + 1}`, en: `Product ${i + 1}` });
  const segmentnamn = (s: SegmentRad, i: number) => s.bransch.trim() || text({ sv: `Segment ${i + 1}`, en: `Segment ${i + 1}` });

  return (
    <div className="flex flex-col gap-4 pt-2">
      <Panelkort id="iris-saljer" titel={text({ sv: "Produkter och målsegment", en: "Products and target segments" })}>
        <div className="flex flex-col gap-6">
          <Text type="supporting" color="secondary">
            {text({
              sv: "Iris väljer den produkt som passar varje bolag bäst och skriver bara om den. Segmenten söks i den ordning de står.",
              en: "Iris picks the product that fits each company best and writes only about that one. The segments are searched in the order they are listed."
            })}
          </Text>
          <div className="grid grid-cols-1 gap-x-8 gap-y-6 lg:grid-cols-2">
            {/* Produkterna (IN-103) */}
            <fieldset className="crm-formgrupp flex min-w-0 flex-col gap-3">
              <legend className="mb-3 text-[0.8125rem] font-semibold text-ink-muted">
                {text({ sv: `Produkter, ${produkter.length} av ${MAX_PRODUKTER}`, en: `Products, ${produkter.length} of ${MAX_PRODUKTER}` })}
              </legend>
              {produkter.length === 0 ? (
                <Text type="supporting" color="secondary">
                  {text({ sv: "Inga produkter än. Utan dem skriver Iris om det affärskontexten säger att ni säljer.", en: "No products yet. Without them Iris writes about what the business context says you sell." })}
                </Text>
              ) : null}
              <ol className="flex flex-col gap-3">
                {produkter.map((p, i) => (
                  <li key={p.id} className="crm-kallkort flex flex-col gap-3 rounded-[16px] p-4">
                    <span className="flex items-center justify-between gap-2">
                      <span className="text-[0.8125rem] font-semibold tabular-nums text-ink-muted">{text({ sv: `Produkt ${i + 1}`, en: `Product ${i + 1}` })}</span>
                      <IconButton
                        label={text({ sv: `Ta bort ${produktnamn(p, i)}`, en: `Remove ${produktnamn(p, i)}` })}
                        icon={<Icon icon={Trash2} size="sm" />}
                        variant="ghost"
                        size="sm"
                        isDisabled={las}
                        onClick={() => taBortProdukt(i)}
                      />
                    </span>
                    <TextInput
                      id={`produkt-namn-${p.id}`}
                      label={text({ sv: "Namn", en: "Name" })}
                      value={p.namn}
                      onChange={(x) => setProdukter((l) => l.map((y) => (y.id === p.id ? { ...y, namn: x.slice(0, PRODUKTNAMN_MAX) } : y)))}
                      width="100%"
                      status={fel(`${p.id}.namn`)}
                      isDisabled={las}
                      disabledMessage={skriv.skal ?? undefined}
                    />
                    <TextArea
                      label={text({ sv: "Nyttan för kunden", en: "The benefit to the customer" })}
                      value={p.nytta}
                      onChange={(x) => setProdukter((l) => l.map((y) => (y.id === p.id ? { ...y, nytta: x } : y)))}
                      rows={2}
                      maxLength={NYTTA_MAX}
                      htmlMaxLength={NYTTA_MAX}
                      width="100%"
                      isOptional
                      status={fel(`${p.id}.nytta`)}
                      isDisabled={las}
                      disabledMessage={skriv.skal ?? undefined}
                    />
                  </li>
                ))}
              </ol>
              {produkter.length < MAX_PRODUKTER ? (
                <div>
                  <Button
                    id="lagg-till-produkt"
                    size="sm"
                    variant="secondary"
                    label={text({ sv: "Lägg till produkt", en: "Add product" })}
                    icon={<Icon icon={Plus} size="sm" />}
                    isDisabled={las}
                    tooltip={skriv.skal ?? undefined}
                    onClick={() => {
                      const rad = { id: nyttId(), namn: "", nytta: "" };
                      setProdukter((l) => [...l, rad]);
                      fokusEfter.current = `produkt-namn-${rad.id}`;
                    }}
                  />
                </div>
              ) : null}
            </fieldset>

            {/* Målsegmenten, bäst först (IN-104, LK-068) */}
            <fieldset className="crm-formgrupp flex min-w-0 flex-col gap-3">
              <legend className="mb-3 text-[0.8125rem] font-semibold text-ink-muted">
                {text({ sv: `Målsegment, bäst först, ${segment.length} av ${MAX_SEGMENT}`, en: `Target segments, best first, ${segment.length} of ${MAX_SEGMENT}` })}
              </legend>
              {segment.length === 0 ? (
                <Text type="supporting" color="secondary">
                  {text({ sv: "Inga egna segment. Iris använder segmenten den tolkat ur er text.", en: "No segments of your own. Iris uses the segments it interpreted from your text." })}
                </Text>
              ) : null}
              <ol className="flex flex-col gap-3">
                {segment.map((s, i) => (
                  <li key={s.id} className="crm-kallkort flex flex-col gap-3 rounded-[16px] p-4">
                    <span className="flex items-center justify-between gap-2">
                      <span className="text-[0.8125rem] font-semibold tabular-nums text-ink-muted">{text({ sv: `Plats ${i + 1}`, en: `Position ${i + 1}` })}</span>
                      <span className="flex items-center gap-1">
                        <IconButton
                          id={`segment-upp-${s.id}`}
                          label={text({ sv: `Flytta upp ${segmentnamn(s, i)}`, en: `Move up ${segmentnamn(s, i)}` })}
                          icon={<Icon icon={ArrowUp} size="sm" />}
                          variant="ghost"
                          size="sm"
                          isDisabled={las || i === 0}
                          onClick={() => flyttaSegment(i, -1)}
                        />
                        <IconButton
                          id={`segment-ned-${s.id}`}
                          label={text({ sv: `Flytta ned ${segmentnamn(s, i)}`, en: `Move down ${segmentnamn(s, i)}` })}
                          icon={<Icon icon={ArrowDown} size="sm" />}
                          variant="ghost"
                          size="sm"
                          isDisabled={las || i === segment.length - 1}
                          onClick={() => flyttaSegment(i, 1)}
                        />
                        <IconButton
                          label={text({ sv: `Ta bort ${segmentnamn(s, i)}`, en: `Remove ${segmentnamn(s, i)}` })}
                          icon={<Icon icon={Trash2} size="sm" />}
                          variant="ghost"
                          size="sm"
                          isDisabled={las}
                          onClick={() => taBortSegment(i)}
                        />
                      </span>
                    </span>
                    <TextInput
                      id={`segment-bransch-${s.id}`}
                      label={text({ sv: "Bransch", en: "Industry" })}
                      value={s.bransch}
                      onChange={(x) => setSegment((l) => l.map((y) => (y.id === s.id ? { ...y, bransch: x.slice(0, BRANSCH_MAX) } : y)))}
                      width="100%"
                      status={fel(`${s.id}.bransch`)}
                      isDisabled={las}
                      disabledMessage={skriv.skal ?? undefined}
                    />
                    <TextArea
                      label={text({ sv: "Varför de passar", en: "Why they fit" })}
                      value={s.varfor}
                      onChange={(x) => setSegment((l) => l.map((y) => (y.id === s.id ? { ...y, varfor: x } : y)))}
                      rows={2}
                      maxLength={VARFOR_MAX}
                      htmlMaxLength={VARFOR_MAX}
                      width="100%"
                      isOptional
                      status={fel(`${s.id}.varfor`)}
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
                    id="lagg-till-segment"
                    size="sm"
                    variant="secondary"
                    label={text({ sv: "Lägg till segment", en: "Add segment" })}
                    icon={<Icon icon={Plus} size="sm" />}
                    isDisabled={las}
                    tooltip={skriv.skal ?? undefined}
                    onClick={() => {
                      const rad = { id: nyttId(), bransch: "", varfor: "" };
                      setSegment((l) => [...l, rad]);
                      fokusEfter.current = `segment-bransch-${rad.id}`;
                    }}
                  />
                </div>
              ) : null}
            </fieldset>
          </div>

          {/* Offentlig sektor (IN-105) */}
          <CheckboxInput
            label={text({ sv: "Vi säljer till offentlig sektor och skolor", en: "We sell to the public sector and schools" })}
            description={text({ sv: "Annars väljer Iris bara privata bolag.", en: "Otherwise Iris only picks private companies." })}
            value={offentlig}
            onChange={(x) => setOffentlig(x)}
            isDisabled={las}
          />

          <Utfallsrad utfall={utfall}>
            {borttagen ? <Button variant="secondary" label={text({ sv: "Ångra", en: "Undo" })} onClick={angra} /> : null}
            <Button
              variant="primary"
              label={text({ sv: "Spara produkter och målsegment", en: "Save products and target segments" })}
              isLoading={sparar}
              isDisabled={las || !andrad}
              tooltip={skriv.skal ?? (!andrad ? text({ sv: "Inget är ändrat.", en: "Nothing has changed." }) : undefined)}
              onClick={() => void sparaAllt()}
            />
          </Utfallsrad>
        </div>
      </Panelkort>

      {/* Erbjudandena flyttade till Leads › Erbjudanden 2026-10-25 (IN-107); i CRM:et vyn Erbjudanden under Kampanjer (steg 4.10). */}
      <p className="flex flex-wrap items-baseline gap-x-1.5 px-1 text-[0.875rem] text-ink-muted">
        <span>{text({ sv: "Erbjudandena i mejlen och kampanjerna ställer du in under", en: "The offers in the emails and the campaigns are set up under" })}</span>
        <Krocklank etikett={text({ sv: "Leads › Kampanjer › Erbjudanden", en: "Leads › Campaigns › Offers" })} href={`${bas}/leads/kampanjer?vy=erbjudanden`} />
      </p>
    </div>
  );
}
