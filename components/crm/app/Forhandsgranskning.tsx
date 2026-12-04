"use client";

import { useCallback, useEffect, useRef, useState } from "react";
import { Eye, RotateCcw } from "lucide-react";
import { Badge } from "@astryxdesign/core/Badge";
import { Banner } from "@astryxdesign/core/Banner";
import { Button } from "@astryxdesign/core/Button";
import { Dialog, DialogHeader } from "@astryxdesign/core/Dialog";
import { Icon } from "@astryxdesign/core/Icon";
import { Layout, LayoutContent, LayoutFooter } from "@astryxdesign/core/Layout";
import { Skeleton } from "@astryxdesign/core/Skeleton";
import { HStack } from "@astryxdesign/core/Stack";
import { Text } from "@astryxdesign/core/Text";
import { TextArea } from "@astryxdesign/core/TextArea";
import { CheckboxInput } from "@astryxdesign/core/CheckboxInput";
import { Timestamp } from "@astryxdesign/core/Timestamp";
import { Panelkort } from "@/components/crm/app/kit";
import { Felruta } from "@/components/crm/app/Sida";
import { useOsparat } from "@/components/crm/app/installningar/Osparat";
import { CrmFel } from "@/lib/crm/api";
import type { Andring, Bakning, Dokumentlage, Forhandsgranskningsanrop, Version } from "@/lib/crm/onskemal";
import { andradForHand, sparbarGranskning } from "@/lib/crm/plattformen";
import { useLocale, type Localized } from "@/lib/i18n";

/**
 * NYTT MÖNSTER (steg 4.5): förhandsgranskning med versioner. Fritext in, en
 * förhandsgranskning av hur den bakas in i dokumentet agenten läser, godkänn och
 * spara, och historiken med återställning (IN-061 till IN-063, IN-108; samma form
 * ska bära IN-135 till IN-137, SU-151, SU-152, SU-216 och AD-110 till AD-115).
 *
 * Två kort i bredd: till vänster det agenten läser nu och fältet för det nya, till
 * höger de sparade versionerna. Förhandsgranskningen är en Dialog med Layout där
 * varje ändring står med sitt skäl och före och efter sida vid sida på bred skärm;
 * Godkänn och spara står i dialogens fot. En version öppnas i en egen dialog med
 * Återställ i foten. Dialogerna stängs inte medan de sparar, och utfallet står i
 * kortet där man började, i en statusregion som finns hela tiden.
 *
 * Anropen kommer utifrån (`Forhandsgranskningsanrop`, se lib/crm/onskemal.ts),
 * så att samma komponent bär kundens önskemål till Iris och supportagenten och
 * plattformens agentinstruktioner.
 *
 * `lage="dokument"` (steg 5.2, röstdokumentet IN-040, IN-041): fältet ÄR dokumentet.
 * Det står ifyllt med det som gäller, räknaren visar längden mot taket (och Spara
 * spärras över det), förhandsgranskningen visar hela före och efter, och
 * blocket med det agenten läser nu står inte (det står redan i fältet). Utan
 * `lage` är allt som förut.
 *
 * `granskning` (steg 5.6, plattformens agentinstruktioner IN-136, AD-113, AD-114):
 * dokumentet efter är redigerbart i dialogen med räknaren mot taket ("redigerad för
 * hand"), ändringar som inte gick att tillämpa står med felet, en varning om stora
 * borttagningar låser Spara tills kryssrutan är ikryssad, och `bekraftelse` lägger
 * ett andra steg i samma dialog som säger vad sparningen slår mot innan den görs.
 * Spara sparar exakt det visade dokumentet. `nuMeta` står under det agenten läser
 * nu (källa, tid, hash), och versionerna kan bära `aktiv` och en `etikett`.
 * Utan propparna är allt som förut.
 */

const TYP: Record<Andring["typ"], { namn: Localized; variant: "green" | "yellow" | "red" }> = {
  lagg_till: { namn: { sv: "Läggs till", en: "Added" }, variant: "green" },
  ersatt: { namn: { sv: "Ersätts", en: "Replaced" }, variant: "yellow" },
  ta_bort: { namn: { sv: "Tas bort", en: "Removed" }, variant: "red" }
};

const feltext = (e: unknown): Localized => (e instanceof CrmFel ? e.text : { sv: "Det gick inte. Försök igen.", en: "It did not work. Try again." });

/** Ett textblock i kallkortets form: dokumentet, eller före och efter en ändring. */
function Textblock({ children, struken = false }: Readonly<{ children: React.ReactNode; struken?: boolean }>) {
  return (
    <p
      className={`crm-kallkort whitespace-pre-wrap break-words rounded-[12px] px-3.5 py-3 text-[0.875rem] leading-6 ${struken ? "text-ink-muted line-through decoration-ink/40" : "text-ink"}`}
    >
      {children}
    </p>
  );
}

const Etikett = ({ children, id }: Readonly<{ children: React.ReactNode; id?: string }>) => (
  <span id={id} className="text-[0.8125rem] font-semibold text-ink-muted">
    {children}
  </span>
);

/**
 * Ändringarna i förhandsgranskningens form: varje ändring med sin etikett (Läggs
 * till, Ersätts, Tas bort) och sitt skäl, före och efter sida vid sida på bred
 * skärm. Lärande (steg 5.11) visar med den vad ett godkänt förslag lägger till.
 */
export function Andringslista({
  andringar,
  efterEtikett,
  enSpalt = false
}: Readonly<{
  andringar: Andring[];
  /** Etiketten över det nya ("Efter"). */
  efterEtikett?: string;
  /** Före och efter under varandra också på bred skärm: i en panel, där två spalter blir för smala. */
  enSpalt?: boolean;
}>) {
  const { text } = useLocale();
  return (
    <ol className="flex flex-col" aria-label={text({ sv: "Ändringar", en: "Changes" })}>
      {andringar.map((a, i) => (
        <li key={i} className="flex flex-col gap-2.5 border-b border-ink/[0.07] py-3.5 first:pt-0 last:border-b-0">
          <span className="flex flex-wrap items-center gap-2">
            <Badge variant={TYP[a.typ].variant} label={text(TYP[a.typ].namn)} />
            {a.skal ? <span className="min-w-0 text-[0.875rem] text-ink2">{a.skal}</span> : null}
          </span>
          <div className={enSpalt ? "grid grid-cols-1 gap-3" : "grid grid-cols-1 gap-3 md:grid-cols-2"}>
            {a.typ !== "lagg_till" && a.befintlig ? (
              <div className="flex min-w-0 flex-col gap-1.5">
                <Etikett>{text({ sv: "Före", en: "Before" })}</Etikett>
                <Textblock struken>{a.befintlig}</Textblock>
              </div>
            ) : null}
            {a.typ !== "ta_bort" && a.ny ? (
              <div className="flex min-w-0 flex-col gap-1.5">
                <Etikett>{efterEtikett ?? text({ sv: "Efter", en: "After" })}</Etikett>
                <Textblock>{a.ny}</Textblock>
              </div>
            ) : null}
          </div>
        </li>
      ))}
    </ol>
  );
}

export function Forhandsgranskning({
  anrop,
  id,
  titel,
  om,
  nuEtikett,
  osparatNamn,
  sparatText = { sv: "Sparat. Gäller från nästa svar.", en: "Saved. Applies from the next reply." },
  aterstalldText = { sv: "Återställd. Gäller från nästa svar.", en: "Restored. Applies from the next reply." },
  skrivratt,
  lage: slag = "onskemal",
  falt,
  nuMeta,
  feedbackMax,
  granskning
}: Readonly<{
  anrop: Forhandsgranskningsanrop;
  /** Prefix för elementens id, unikt på sidan. */
  id: string;
  titel: string;
  om: string;
  /** "Det Iris läser nu". */
  nuEtikett: string;
  /** Det varningen nämner när fältet har osparad text ("önskemålen till Iris"). */
  osparatNamn: Localized;
  sparatText?: Localized;
  aterstalldText?: Localized;
  skrivratt: { far: boolean; skal: string | null };
  /** `onskemal` (standard): fältet är det man vill ändra. `dokument`: fältet är hela dokumentet. */
  lage?: "onskemal" | "dokument";
  /** Fältets etikett, förklaring och platshållare (i läget `onskemal` bara när det ges). */
  falt?: { etikett: string; beskrivning?: string; platshallare?: string };
  /** En rad under "det agenten läser nu": källa, tid och hash (steg 5.6). Den långa texten rullar då i sin ruta. */
  nuMeta?: React.ReactNode;
  /** Fältets tak i läget `onskemal` när det skiljer sig från dokumentets (steg 5.6: feedback 20 000, dokumentet backendens tak). */
  feedbackMax?: number;
  /** Plattformens granskning (steg 5.6): se kommentaren ovan. */
  granskning?: {
    redigerbar?: boolean;
    /** Etiketten på knappen som sparar ("Spara och aktivera"). */
    handling?: string;
    /** Andra steget innan sparningen: vad den slår mot. */
    bekraftelse?: { titel: string; text: string; handling: string };
  };
}>) {
  const dokumentlage = slag === "dokument";
  const { locale, text } = useLocale();
  const [lage, setLage] = useState<Dokumentlage | null>(null);
  const [laddfel, setLaddfel] = useState<unknown>(null);
  const [feedback, setFeedback] = useState("");
  const [bakning, setBakning] = useState<Bakning | null>(null);
  const [arbetar, setArbetar] = useState<"granskar" | "sparar" | "aterstaller" | null>(null);
  const [fel, setFel] = useState<Localized | null>(null);
  const [dialogfel, setDialogfel] = useState<Localized | null>(null);
  const [kvitto, setKvitto] = useState<Localized | null>(null);
  const [visadVersion, setVisadVersion] = useState<Version | null>(null);
  // Plattformens granskning (steg 5.6): dokumentet som det står i dialogen, kryssrutan och bekräftelsesteget.
  const [utkast, setUtkast] = useState("");
  const [lastBort, setLastBort] = useState(false);
  const [bekraftar, setBekraftar] = useState(false);
  const anropRef = useRef(anrop);
  anropRef.current = anrop;

  // I dokumentläget är fältet ändrat när det skiljer sig från det som gäller.
  const andrat = dokumentlage ? lage != null && feedback !== lage.dokument : feedback.trim().length > 0;
  useOsparat(`${id}-feedback`, osparatNamn, andrat);

  /** `fyllI`: i dokumentläget står fältet sedan med det som gäller (första hämtningen, efter sparning och återställning). */
  const hamta = useCallback(
    async (fyllI = false) => {
      setLaddfel(null);
      try {
        const nytt = await anropRef.current.hamta();
        setLage(nytt);
        if (fyllI) setFeedback(nytt.dokument);
      } catch (orsak) {
        setLaddfel(orsak);
      }
    },
    []
  );

  useEffect(() => {
    void hamta(dokumentlage);
  }, [hamta, dokumentlage]);

  const max = lage?.max_tecken ?? 4000;
  const faltMax = !dokumentlage && feedbackMax ? feedbackMax : max;
  const forLangt = dokumentlage && feedback.length > max;
  const tom = dokumentlage ? !andrat || forLangt : !feedback.trim();

  async function forhandsgranska() {
    if (tom || arbetar || !skrivratt.far) return;
    setArbetar("granskar");
    setFel(null);
    setKvitto(null);
    setDialogfel(null);
    try {
      const ny = await anropRef.current.forhandsgranska(feedback);
      setBakning(ny);
      setUtkast(ny.dokument);
      setLastBort(false);
      setBekraftar(false);
      setKvitto({ sv: "Förhandsgranskningen är klar. Inget är sparat än.", en: "The preview is ready. Nothing is saved yet." });
    } catch (orsak) {
      setFel(feltext(orsak));
    } finally {
      setArbetar(null);
    }
  }

  /** Avbryt i förhandsgranskningen: dialogen stängs, och kvittot om att den var klar gäller inte längre. */
  function avbryt() {
    if (arbetar === "sparar") return;
    setBakning(null);
    setKvitto(null);
    setDialogfel(null);
    setBekraftar(false);
  }

  async function godkann() {
    if (!bakning || arbetar) return;
    setArbetar("sparar");
    setDialogfel(null);
    // Med `granskning.redigerbar` sparas exakt det som står i dialogen, handredigerat eller inte.
    const sparas = granskning?.redigerbar ? utkast : bakning.dokument;
    try {
      const svar = await anropRef.current.spara(feedback, sparas);
      setBakning(null);
      setBekraftar(false);
      if (dokumentlage) {
        // Fältet ÄR dokumentet: det står kvar med det som sparades, också om hämtningen efteråt faller.
        setFeedback(sparas);
        setLage((l) => (l ? { ...l, dokument: sparas } : l));
      } else setFeedback("");
      // Modellens anmärkning när den inte kom i mål går före kvittot, ordagrant som i dag. Bara med
      // `granskning`: kundens önskemål får svenska anmärkningar också i det engelska gränssnittet.
      const anmarkning = granskning && svar && typeof svar === "object" && "anmarkning" in svar && typeof svar.anmarkning === "string" ? svar.anmarkning : "";
      setKvitto(anmarkning ? { sv: anmarkning, en: anmarkning } : sparatText);
      await hamta(dokumentlage);
    } catch (orsak) {
      setDialogfel(feltext(orsak));
    } finally {
      setArbetar(null);
    }
  }

  async function aterstall(v: Version) {
    if (arbetar) return;
    setArbetar("aterstaller");
    setDialogfel(null);
    try {
      await anropRef.current.aterstall(v.id);
      setVisadVersion(null);
      if (dokumentlage) {
        setFeedback(v.content);
        setLage((l) => (l ? { ...l, dokument: v.content } : l));
      }
      setKvitto(aterstalldText);
      await hamta(dokumentlage);
    } catch (orsak) {
      setDialogfel(feltext(orsak));
    } finally {
      setArbetar(null);
    }
  }

  if (laddfel && !lage) {
    return <Felruta fel={laddfel} igen={<Button size="sm" label={text({ sv: "Försök igen", en: "Try again" })} onClick={() => void hamta(dokumentlage)} />} />;
  }

  const historik = lage?.historik ?? [];
  // Versionen som gäller: backendens markering när den finns, annars den senaste.
  const aktivId = historik.some((v) => v.aktiv !== undefined) ? (historik.find((v) => v.aktiv)?.id ?? null) : (historik[0]?.id ?? null);
  const redigerbar = granskning?.redigerbar === true;
  // Talen i dialogens fot i samma form som räknaren intill: "12 000" på svenska, "12,000" på engelska.
  const talform = (n: number) => n.toLocaleString(locale === "sv" ? "sv-SE" : "en-GB");
  const efterTal = bakning ? talform((redigerbar ? utkast : bakning.dokument).length) : "";
  const maxTal = talform(max);
  const sparbar = bakning && redigerbar ? sparbarGranskning({ dokument: utkast, tak: max, varning: bakning.varning, lastBorttagning: lastBort }) : { far: true, skal: null };

  return (
    <>
      <div className="grid grid-cols-1 gap-4 lg:grid-cols-2">
        <Panelkort id={`${id}-rubrik`} titel={titel}>
          <div className="flex flex-col gap-5">
            <Text type="supporting" color="secondary">
              {om}
            </Text>
            {dokumentlage ? null : (
              <div className="flex flex-col gap-2">
                <Etikett>{nuEtikett}</Etikett>
                {nuMeta && lage ? <div className="text-[0.8125rem] leading-5 text-ink-muted">{nuMeta}</div> : null}
                {lage ? (
                  nuMeta ? (
                    // En hel grundprompt är tiotusentals tecken: den rullar i sin ruta (IN-135).
                    <div className="max-h-80 overflow-y-auto rounded-[12px]" tabIndex={0} role="region" aria-label={nuEtikett}>
                      <Textblock>{lage.dokument || <span className="text-ink-muted">{text({ sv: "Tomt.", en: "Empty." })}</span>}</Textblock>
                    </div>
                  ) : (
                    <Textblock>{lage.dokument || <span className="text-ink-muted">{text({ sv: "Inga önskemål sparade.", en: "No instructions saved." })}</span>}</Textblock>
                  )
                ) : (
                  <Skeleton width="100%" height={72} radius={2} />
                )}
              </div>
            )}
            {dokumentlage && !lage ? (
              <Skeleton width="100%" height={224} radius={2} />
            ) : (
              <TextArea
                label={falt ? falt.etikett : text({ sv: "Det ni vill ändra", en: "What you want to change" })}
                description={
                  dokumentlage || falt
                    ? falt?.beskrivning
                    : text({
                        sv: "Skriv med egna ord. Ni ser ändringarna innan något sparas.",
                        en: "Write in your own words. You see the changes before anything is saved."
                      })
                }
                placeholder={falt?.platshallare}
                value={feedback}
                onChange={(v) => {
                  setFeedback(v);
                  if (bakning) setBakning(null);
                  // Felet gällde den förra texten.
                  if (fel) setFel(null);
                  // Kvittot gällde det som sparades, inte det som står nu (IN-041).
                  if (dokumentlage && kvitto) setKvitto(null);
                }}
                rows={dokumentlage ? 10 : 5}
                maxLength={faltMax}
                // I dokumentläget går det att skriva förbi taket: räknaren blir röd och Förhandsgranska spärras, som i dagens röstdokument.
                htmlMaxLength={dokumentlage ? undefined : faltMax}
                status={
                  forLangt
                    ? { type: "error", message: text({ sv: `Texten är för lång. Korta den till högst ${max} tecken.`, en: `The text is too long. Shorten it to at most ${max} characters.` }) }
                    : undefined
                }
                width="100%"
                isDisabled={!skrivratt.far || !lage}
                disabledMessage={skrivratt.skal ?? undefined}
              />
            )}
            {fel ? <Banner status="error" container="card" title={text({ sv: "Det gick inte att förhandsgranska", en: "Could not preview" })} description={text(fel)} /> : null}
            {/* En hämtning efter sparning eller återställning som föll: det som står är det som sparades, men versionerna kan vara gamla. */}
            {laddfel && lage ? (
              <Banner
                status="error"
                container="card"
                title={text({ sv: "Det gick inte att hämta det senaste", en: "Could not load the latest" })}
                description={text(feltext(laddfel))}
                endContent={<Button size="sm" label={text({ sv: "Försök igen", en: "Try again" })} onClick={() => void hamta(false)} />}
              />
            ) : null}
            <div className="flex flex-wrap items-center justify-end gap-3">
              <span role="status" className="mr-auto min-w-0 text-[0.8125rem] text-ink-muted">
                {kvitto && !bakning ? text(kvitto) : ""}
              </span>
              <Button
                variant="primary"
                label={text({ sv: "Förhandsgranska", en: "Preview" })}
                icon={<Icon icon={Eye} size="sm" />}
                isLoading={arbetar === "granskar"}
                isDisabled={tom || !skrivratt.far}
                tooltip={
                  !skrivratt.far
                    ? (skrivratt.skal ?? undefined)
                    : forLangt
                      ? text({ sv: "Korta texten först.", en: "Shorten the text first." })
                      : tom && dokumentlage
                        ? text({ sv: "Inget är ändrat sedan det sparades.", en: "Nothing has changed since it was saved." })
                        : tom
                          ? text({ sv: "Skriv först vad ni vill ändra.", en: "First write what you want to change." })
                          : undefined
                }
                onClick={() => void forhandsgranska()}
              />
            </div>
          </div>
        </Panelkort>

        <Panelkort
          id={`${id}-historik`}
          titel={text({ sv: "Tidigare versioner", en: "Earlier versions" })}
          hoger={historik.length ? <Badge variant="neutral" label={<span className="tabular-nums">{historik.length}</span>} /> : undefined}
        >
          {!lage ? (
            <div className="flex flex-col gap-3">
              {[0, 1, 2].map((i) => (
                <Skeleton key={i} width="100%" height={40} radius={2} index={i} />
              ))}
            </div>
          ) : historik.length === 0 ? (
            <Text type="supporting" color="secondary">
              {text({ sv: "Inga sparade versioner än. Den första sparas när ni godkänner en förhandsgranskning.", en: "No saved versions yet. The first is saved when you approve a preview." })}
            </Text>
          ) : (
            <ol className="flex flex-col" aria-labelledby={`${id}-historik`}>
              {historik.map((v) => (
                <li key={v.id} className="flex min-w-0 items-center gap-3 border-b border-ink/[0.07] py-2.5 last:border-b-0">
                  <span className="flex min-w-0 flex-1 flex-col gap-0.5">
                    <span className="truncate text-[0.875rem] font-semibold text-ink">{v.feedback || text({ sv: "Utan beskrivning", en: "No description" })}</span>
                    <span className="text-[0.8125rem] text-ink-muted">
                      {v.created_at ? <Timestamp value={v.created_at} format="auto" /> : text({ sv: "Okänd tid", en: "Unknown time" })}
                      {v.etikett ? ` · ${text(v.etikett)}` : null}
                    </span>
                  </span>
                  {v.id === aktivId ? <Badge variant="green" label={text({ sv: "Aktiv", en: "Active" })} /> : null}
                  <Button
                    size="sm"
                    variant="secondary"
                    label={text({ sv: "Visa", en: "Show" })}
                    tooltip={v.id === aktivId ? text({ sv: "Visa versionen som gäller nu", en: "Show the version that applies now" }) : text({ sv: "Visa versionen och återställ den", en: "Show the version and restore it" })}
                    onClick={() => {
                      setDialogfel(null);
                      setVisadVersion(v);
                    }}
                  />
                </li>
              ))}
            </ol>
          )}
        </Panelkort>
      </div>

      {/* Förhandsgranskningen: före och efter sida vid sida, beslutet i foten. */}
      <Dialog isOpen={bakning != null} onOpenChange={(o) => !o && avbryt()} purpose="form" width={880}>
        <Layout
          header={
            <DialogHeader
              title={text({ sv: "Förhandsgranskning", en: "Preview" })}
              subtitle={text({ sv: "Så här ändras det agenten läser. Inget är sparat än.", en: "This is how what the agent reads changes. Nothing is saved yet." })}
              onOpenChange={(o) => !o && avbryt()}
            />
          }
          content={
            <LayoutContent>
              {bakning ? (
                <div className="flex flex-col gap-4">
                  {bekraftar && granskning?.bekraftelse ? (
                    <Banner status="warning" container="card" title={granskning.bekraftelse.titel} description={granskning.bekraftelse.text} />
                  ) : null}
                  {bakning.sammanfattning ? <Text>{bakning.sammanfattning}</Text> : null}
                  {/* Anmärkningen och Ej tillämpade bara med `granskning` (plattformens instruktioner): för kundens
                      önskemål svarar servern på svenska också i det engelska gränssnittet, och där ritas de inte, som före steg 5.6. */}
                  {granskning && bakning.anmarkning ? <Banner status="info" container="card" title={text({ sv: "Anmärkning", en: "Note" })} description={bakning.anmarkning} /> : null}
                  {bakning.varning ? <Banner status="warning" container="card" title={text({ sv: "Tänk på", en: "Note" })} description={bakning.varning} /> : null}
                  {/* Kryssrutan står vid varningen, så att den syns utan att rulla: Spara är låst tills den är ikryssad. */}
                  {redigerbar && bakning.varning ? (
                    <CheckboxInput
                      label={text({ sv: "Jag har läst borttagningarna", en: "I have read the removals" })}
                      value={lastBort}
                      onChange={(v) => setLastBort(v)}
                      isDisabled={bekraftar || arbetar === "sparar"}
                    />
                  ) : null}
                  {bakning.andringar.length === 0 ? (
                    <Text color="secondary">{text({ sv: "Förhandsgranskningen ändrar ingenting i dokumentet.", en: "The preview changes nothing in the document." })}</Text>
                  ) : (
                    <Andringslista andringar={bakning.andringar} />
                  )}
                  {granskning && bakning.ej_tillampade?.length ? (
                    <div className="flex flex-col gap-1.5">
                      <Etikett>{text({ sv: "Ej tillämpade", en: "Not applied" })}</Etikett>
                      <ul className="flex flex-col gap-1 text-[0.875rem] leading-6 text-ink-muted">
                        {bakning.ej_tillampade.map((a, i) => (
                          <li key={i} className="break-words">
                            {a.fel}
                            {a.skal ? ` (${a.skal})` : ""}
                          </li>
                        ))}
                      </ul>
                    </div>
                  ) : null}
                  {redigerbar ? (
                    <div className="flex flex-col gap-1.5">
                      <TextArea
                        label={text({ sv: "Dokumentet efter", en: "The document after" })}
                        description={text({ sv: "Det här sparas, ordagrant. Du kan ändra det för hand.", en: "This is what is saved, word for word. You can edit it by hand." })}
                        value={utkast}
                        onChange={(v) => {
                          setUtkast(v);
                          setDialogfel(null);
                        }}
                        rows={12}
                        maxLength={max}
                        status={utkast.length > max ? { type: "error", message: text(sparbar.skal ?? { sv: "För långt.", en: "Too long." }) } : undefined}
                        width="100%"
                        isDisabled={bekraftar || arbetar === "sparar"}
                      />
                      {andradForHand(bakning.dokument, utkast) ? (
                        <span className="text-[0.8125rem] text-ink-muted">{text({ sv: "Redigerad för hand.", en: "Edited by hand." })}</span>
                      ) : null}
                    </div>
                  ) : null}

                  {dialogfel ? <Banner status="error" container="card" title={text({ sv: "Det gick inte att spara", en: "Could not save" })} description={text(dialogfel)} /> : null}
                </div>
              ) : null}
            </LayoutContent>
          }
          footer={
            <LayoutFooter>
              <div className="flex flex-wrap items-center justify-between gap-3">
                <span className="text-[0.8125rem] tabular-nums text-ink-muted">
                  {bakning
                    ? text({ sv: `Dokumentet blir ${efterTal} av ${maxTal} tecken`, en: `The document becomes ${efterTal} of ${maxTal} characters` })
                    : ""}
                </span>
                <HStack gap={2}>
                  {bekraftar ? (
                    <Button variant="ghost" label={text({ sv: "Tillbaka", en: "Back" })} isDisabled={arbetar === "sparar"} onClick={() => setBekraftar(false)} />
                  ) : (
                    <Button variant="ghost" label={text({ sv: "Avbryt", en: "Cancel" })} isDisabled={arbetar === "sparar"} onClick={avbryt} />
                  )}
                  <Button
                    variant="primary"
                    label={bekraftar && granskning?.bekraftelse ? granskning.bekraftelse.handling : (granskning?.handling ?? text({ sv: "Godkänn och spara", en: "Approve and save" }))}
                    isLoading={arbetar === "sparar"}
                    isDisabled={!sparbar.far}
                    tooltip={sparbar.skal ? text(sparbar.skal) : undefined}
                    onClick={() => (granskning?.bekraftelse && !bekraftar ? setBekraftar(true) : void godkann())}
                  />
                </HStack>
              </div>
            </LayoutFooter>
          }
        />
      </Dialog>

      {/* En sparad version: det kunden skrev, dokumentet, och Återställ i foten. */}
      <Dialog isOpen={visadVersion != null} onOpenChange={(o) => !o && arbetar !== "aterstaller" && setVisadVersion(null)} purpose="form" width={640}>
        <Layout
          header={
            <DialogHeader
              title={visadVersion && aktivId === visadVersion.id ? text({ sv: "Versionen som gäller", en: "The version that applies" }) : text({ sv: "Tidigare version", en: "Earlier version" })}
              subtitle={visadVersion?.created_at ? new Date(visadVersion.created_at).toLocaleString(locale === "sv" ? "sv-SE" : "en-GB", { dateStyle: "long", timeStyle: "short" }) : undefined}
              onOpenChange={(o) => !o && arbetar !== "aterstaller" && setVisadVersion(null)}
            />
          }
          content={
            <LayoutContent>
              {visadVersion ? (
                <div className="flex flex-col gap-4">
                  {/* I dokumentläget är det som skrevs dokumentet självt. */}
                  {dokumentlage ? null : (
                    <div className="flex flex-col gap-1.5">
                      <Etikett>{text({ sv: "Det som skrevs", en: "What was written" })}</Etikett>
                      <Text wordBreak="break-word">{visadVersion.feedback || text({ sv: "Utan beskrivning", en: "No description" })}</Text>
                    </div>
                  )}
                  <div className="flex flex-col gap-1.5">
                    <Etikett>{text({ sv: "Dokumentet", en: "The document" })}</Etikett>
                    <Textblock>{visadVersion.content || <span className="text-ink-muted">{text({ sv: "Tomt", en: "Empty" })}</span>}</Textblock>
                  </div>
                  {/* I dokumentläget ersätter återställningen fältet: osparad text där försvinner. */}
                  {dokumentlage && andrat && aktivId !== visadVersion.id ? (
                    <Banner
                      status="warning"
                      container="card"
                      title={text({ sv: "Fältet har osparad text", en: "The field has unsaved text" })}
                      description={text({
                        sv: "Återställer ni den här versionen ersätts texten i fältet, och det ni skrivit sedan det sparades försvinner.",
                        en: "If you restore this version the text in the field is replaced, and what you wrote since it was saved is lost."
                      })}
                    />
                  ) : null}
                  {dialogfel ? <Banner status="error" container="card" title={text({ sv: "Det gick inte att återställa", en: "Could not restore" })} description={text(dialogfel)} /> : null}
                </div>
              ) : null}
            </LayoutContent>
          }
          footer={
            <LayoutFooter>
              <HStack justify="end" gap={2}>
                <Button variant="ghost" label={text({ sv: "Stäng", en: "Close" })} isDisabled={arbetar === "aterstaller"} onClick={() => setVisadVersion(null)} />
                {visadVersion && aktivId !== visadVersion.id ? (
                  <Button
                    variant="primary"
                    label={text({ sv: "Återställ den här versionen", en: "Restore this version" })}
                    icon={<Icon icon={RotateCcw} size="sm" />}
                    isLoading={arbetar === "aterstaller"}
                    isDisabled={!skrivratt.far}
                    tooltip={skrivratt.skal ?? text({ sv: "Versionen blir den som gäller, som en ny version i historiken.", en: "The version becomes the one that applies, as a new version in the history." })}
                    onClick={() => visadVersion && void aterstall(visadVersion)}
                  />
                ) : null}
              </HStack>
            </LayoutFooter>
          }
        />
      </Dialog>
    </>
  );
}
