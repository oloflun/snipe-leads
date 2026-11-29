"use client";

import { useEffect, useState } from "react";
import { Badge } from "@astryxdesign/core/Badge";
import { Button } from "@astryxdesign/core/Button";
import { Selector } from "@astryxdesign/core/Selector";
import { Text } from "@astryxdesign/core/Text";
import { Filval, Importforlopp, Importguide, Stegrubrik } from "@/components/crm/app/Importguide";
import type { Skrivratt } from "@/components/crm/app/kit";
import { LÄSBARA, läsbar } from "@/components/settings/Kunskapsbas";
import { KATEGORI } from "@/components/settings/WebbplatsForslag";
import { RUBRIK_MAX, RUBRIK_MIN, SATS, TEXT_MAX, TEXT_MIN, kb, kbFeltext, rubrikUrFilnamn } from "@/lib/crm/foretaget";
import { useLocale, type Localized } from "@/lib/i18n";

/**
 * Textfiler till artiklar (steg 5.2, IN-031, SU-121), i importguidens form
 * (`Importguide`, steg 4.9) med stegen Filer, Granska och Klart. Kolumnsteget
 * behövs inte: en fil är en artikel, filnamnet utan ändelse rubriken och
 * innehållet texten, som i dagens uppladdning.
 *
 * Filerna läses i webbläsaren. PDF och Word görs medvetet inte om här (en
 * halvläst PDF blir tyst sönderhackad text som agenten citerar): de hoppas över
 * med vägen vidare, klistra in texten under Ny artikel. Backenden fäller hela
 * anropet för en enda fil utanför gränserna (rubrik 3 till 200 tecken, text 10
 * till 8 000), så granskningen säger vilka filer som inte går och varför innan
 * något skickas. Resten skickas i satser om tio med förlopp, och en sats som
 * faller tar inte de andra med sig. Kvittot står kvar i guiden och, efter en
 * omladdning, i räknefoten (`Uppladdningsutfall`, sparat i webbläsaren).
 */

export type Skal = "format" | "tom" | "rubrik_kort" | "rubrik_lang" | "text_kort" | "text_lang";

const SKAL: Record<Skal, Localized> = {
  format: { sv: "Formatet läses inte här. PDF och Word: klistra in texten under Ny artikel.", en: "The format is not read here. PDF and Word: paste the text under New article." },
  tom: { sv: "Filen är tom.", en: "The file is empty." },
  rubrik_kort: { sv: "Filnamnet är kortare än tre tecken. Byt namn på filen.", en: "The file name is shorter than three characters. Rename the file." },
  rubrik_lang: { sv: "Filnamnet är längre än 200 tecken. Byt namn på filen.", en: "The file name is longer than 200 characters. Rename the file." },
  text_kort: { sv: "Texten är kortare än tio tecken.", en: "The text is shorter than ten characters." },
  text_lang: { sv: "Texten är längre än 8 000 tecken. Dela upp filen.", en: "The text is longer than 8,000 characters. Split the file." }
};

type Lasfil = { namn: string; titel: string; innehall: string };
type Hoppad = { namn: string; skal: Skal };

/** Utfallet av en uppladdning: står i guidens sista steg och i räknefoten efter en omladdning. */
export type Uppladdningsutfall = {
  nar: string;
  sparade: number;
  utanVektor: number;
  hoppade: Hoppad[];
  /** Filerna i en sats som föll, med felet. */
  ejSparade: { namn: string; fel: Localized }[];
};

export function Uppladdning({
  oppen,
  visa,
  stang,
  klar,
  skriv
}: Readonly<{
  oppen: boolean;
  /** Ett sparat utfall att visa (räknefotens länk): guiden öppnas då på Klart. */
  visa: Uppladdningsutfall | null;
  stang: () => void;
  klar: (ut: Uppladdningsutfall) => void;
  skriv: Skrivratt;
}>) {
  const { text, locale } = useLocale();
  const [steg, setSteg] = useState(0);
  const [laser, setLaser] = useState(false);
  const [filer, setFiler] = useState<Lasfil[]>([]);
  const [hoppade, setHoppade] = useState<Hoppad[]>([]);
  const [kategori, setKategori] = useState("ovrigt");
  const [skickar, setSkickar] = useState<{ klara: number; totalt: number } | null>(null);
  const [utfall, setUtfall] = useState<Uppladdningsutfall | null>(null);
  /** Det som sägs upp när uppladdningen är klar, i guidens statusregion (finns i alla steg och byter bara text). */
  const [annons, setAnnons] = useState<Localized | null>(null);
  const tal = (n: number) => n.toLocaleString(locale === "sv" ? "sv-SE" : "en-GB");

  useEffect(() => {
    if (!oppen) return;
    setAnnons(null);
    if (visa) {
      setUtfall(visa);
      setSteg(2);
      return;
    }
    setSteg(0);
    setFiler([]);
    setHoppade([]);
    setKategori("ovrigt");
    setSkickar(null);
    setUtfall(null);
  }, [oppen, visa]);

  async function las(valda: File[]) {
    setLaser(true);
    const ok: Lasfil[] = [];
    const bort: Hoppad[] = [];
    for (const fil of valda) {
      if (!läsbar(fil.name)) {
        bort.push({ namn: fil.name, skal: "format" });
        continue;
      }
      const innehall = (await fil.text().catch(() => "")).trim();
      const titel = rubrikUrFilnamn(fil.name);
      const skal: Skal | null = !innehall
        ? "tom"
        : titel.length < RUBRIK_MIN
          ? "rubrik_kort"
          : titel.length > RUBRIK_MAX
            ? "rubrik_lang"
            : innehall.length < TEXT_MIN
              ? "text_kort"
              : innehall.length > TEXT_MAX
                ? "text_lang"
                : null;
      if (skal) bort.push({ namn: fil.name, skal });
      else ok.push({ namn: fil.name, titel, innehall });
    }
    setFiler(ok);
    setHoppade(bort);
    setLaser(false);
    setSteg(1);
  }

  async function skicka() {
    if (!skriv.far || filer.length === 0) return;
    setSkickar({ klara: 0, totalt: filer.length });
    let sparade = 0;
    let utanVektor = 0;
    const ejSparade: Uppladdningsutfall["ejSparade"] = [];
    for (let i = 0; i < filer.length; i += SATS) {
      const sats = filer.slice(i, i + SATS);
      try {
        const svar = await kb.laggTill(sats.map((f) => ({ title: f.titel, content: f.innehall, category: kategori })));
        sparade += svar.created?.length ?? sats.length;
        utanVektor += svar.utan_vektor ?? 0;
      } catch (orsak) {
        const fel = kbFeltext(orsak);
        for (const f of sats) ejSparade.push({ namn: f.namn, fel });
      }
      setSkickar({ klara: Math.min(i + SATS, filer.length), totalt: filer.length });
    }
    const ut: Uppladdningsutfall = { nar: new Date().toISOString(), sparade, utanVektor, hoppade, ejSparade };
    const inte = hoppade.length + ejSparade.length;
    const sparadeText: Localized =
      sparade === 1 ? { sv: "1 artikel sparad.", en: "1 article saved." } : { sv: `${tal(sparade)} artiklar sparade.`, en: `${tal(sparade)} articles saved.` };
    const inteText: Localized | null = !inte
      ? null
      : inte === 1
        ? { sv: "1 fil blev inte en artikel.", en: "1 file did not become an article." }
        : { sv: `${tal(inte)} filer blev inte artiklar.`, en: `${tal(inte)} files did not become articles.` };
    setUtfall(ut);
    setSkickar(null);
    setSteg(2);
    setAnnons(inteText ? { sv: `${sparadeText.sv} ${inteText.sv}`, en: `${sparadeText.en} ${inteText.en}` } : sparadeText);
    klar(ut);
  }

  const upptagen = laser || skickar != null;
  const stegnamn = [text({ sv: "Filer", en: "Files" }), text({ sv: "Granska", en: "Review" }), text({ sv: "Klart", en: "Done" })];

  const fot =
    steg === 0 ? (
      <Button variant="ghost" label={text({ sv: "Avbryt", en: "Cancel" })} isDisabled={upptagen} onClick={stang} />
    ) : steg === 1 ? (
      <>
        <Button variant="ghost" label={text({ sv: "Tillbaka", en: "Back" })} isDisabled={upptagen} onClick={() => setSteg(0)} />
        <Button
          variant="primary"
          label={filer.length === 1 ? text({ sv: "Spara 1 artikel", en: "Save 1 article" }) : text({ sv: `Spara ${tal(filer.length)} artiklar`, en: `Save ${tal(filer.length)} articles` })}
          isLoading={skickar != null}
          isDisabled={!skriv.far || filer.length === 0}
          tooltip={skriv.skal ?? (filer.length === 0 ? text({ sv: "Ingen av filerna går att spara.", en: "None of the files can be saved." }) : undefined)}
          onClick={() => void skicka()}
        />
      </>
    ) : (
      <Button variant="primary" label={text({ sv: "Stäng", en: "Close" })} onClick={stang} />
    );

  return (
    <Importguide
      oppen={oppen}
      titel={text({ sv: "Ladda upp textfiler", en: "Upload text files" })}
      undertitel={text({ sv: "Varje fil blir en artikel i kunskapsbasen.", en: "Each file becomes an article in the knowledge base." })}
      steg={stegnamn}
      aktivt={steg}
      upptagen={upptagen}
      stang={stang}
      fot={fot}
    >
      <p role="status" className="sr-only">
        {annons ? text(annons) : ""}
      </p>
      {steg === 0 ? (
        <div className="flex flex-col gap-4">
          <Stegrubrik rubrik={text({ sv: "Välj filerna", en: "Choose the files" })} rad={text({ sv: "Filnamnet utan ändelse blir rubriken, innehållet blir texten.", en: "The file name without extension becomes the title, the content becomes the text." })} />
          <Filval
            label={text({ sv: "Textfiler", en: "Text files" })}
            beskrivning={text({ sv: `Dra hit eller välj. Läsbara format: ${LÄSBARA.join(", ")}.`, en: `Drag here or choose. Readable formats: ${LÄSBARA.join(", ")}.` })}
            laser={laser}
            fel={null}
            isDisabled={!skriv.far}
            disabledMessage={skriv.skal ?? undefined}
            onFiler={(f) => void las(f)}
          />
        </div>
      ) : steg === 1 ? (
        <div className="flex flex-col gap-4">
          <Stegrubrik
            rubrik={text({ sv: "Granska", en: "Review" })}
            rad={
              hoppade.length === 0
                ? filer.length === 1
                  ? text({ sv: "1 fil blir en artikel.", en: "1 file becomes an article." })
                  : text({ sv: `${tal(filer.length)} filer blir artiklar.`, en: `${tal(filer.length)} files become articles.` })
                : text({
                    sv: `${tal(filer.length)} av ${tal(filer.length + hoppade.length)} filer går att spara. De andra står nedanför med skälet.`,
                    en: `${tal(filer.length)} of ${tal(filer.length + hoppade.length)} files can be saved. The others are listed below with the reason.`
                  })
            }
          />
          {filer.length > 0 ? (
            <>
              <div className="sm:max-w-[320px]">
                <Selector
                  label={text({ sv: "Kategori för artiklarna", en: "Category for the articles" })}
                  value={kategori}
                  onChange={(v) => v && setKategori(String(v))}
                  options={Object.entries(KATEGORI).map(([v, namn]) => ({ value: v, label: text(namn) }))}
                  width="100%"
                  isDisabled={skickar != null}
                />
              </div>
              <ul className="crm-kallkort flex max-h-[16rem] flex-col overflow-y-auto rounded-[16px] px-3 py-1.5" aria-label={text({ sv: "Filer som sparas", en: "Files to be saved" })}>
                {filer.map((f) => (
                  <li key={f.namn} className="flex min-w-0 flex-col gap-0.5 border-b border-ink/[0.07] py-2 last:border-b-0">
                    <span className="flex min-w-0 items-center justify-between gap-3">
                      <span className="min-w-0 truncate text-[0.875rem] font-semibold text-ink">{f.titel}</span>
                      <span className="shrink-0 text-[0.8125rem] tabular-nums text-ink-muted">{text({ sv: `${tal(f.innehall.length)} tecken`, en: `${tal(f.innehall.length)} characters` })}</span>
                    </span>
                    <span className="line-clamp-1 text-[0.8125rem] text-ink-muted">{f.innehall}</span>
                  </li>
                ))}
              </ul>
            </>
          ) : null}
          {hoppade.length > 0 ? <Hoppade hoppade={hoppade} /> : null}
          {skickar ? (
            <Importforlopp
              klara={skickar.klara}
              totalt={skickar.totalt}
              etikett={text({ sv: `Sparar ${tal(skickar.klara)} av ${tal(skickar.totalt)}`, en: `Saving ${tal(skickar.klara)} of ${tal(skickar.totalt)}` })}
            />
          ) : null}
        </div>
      ) : utfall ? (
        <Kvitto utfall={utfall} />
      ) : null}
    </Importguide>
  );
}

function Hoppade({ hoppade }: Readonly<{ hoppade: Hoppad[] }>) {
  const { text } = useLocale();
  return (
    <div className="flex flex-col gap-2">
      <Text weight="semibold">{hoppade.length === 1 ? text({ sv: "1 fil hoppas över", en: "1 file is skipped" }) : text({ sv: `${hoppade.length} filer hoppas över`, en: `${hoppade.length} files are skipped` })}</Text>
      <ul className="flex flex-col" aria-label={text({ sv: "Filer som hoppas över", en: "Files that are skipped" })}>
        {hoppade.map((h) => (
          <li key={h.namn} className="flex min-w-0 flex-col gap-0.5 border-b border-ink/[0.07] py-2 last:border-b-0 sm:flex-row sm:items-baseline sm:gap-3">
            <code className="min-w-0 shrink-0 truncate text-[0.8125rem] text-ink sm:max-w-[45%]">{h.namn}</code>
            <span className="min-w-0 text-[0.8125rem] text-ink-muted">{text(SKAL[h.skal])}</span>
          </li>
        ))}
      </ul>
    </div>
  );
}

/** Kvittot: antalen i en ruta, och filerna som inte blev artiklar med skälet. */
export function Kvitto({ utfall }: Readonly<{ utfall: Uppladdningsutfall }>) {
  const { text, locale } = useLocale();
  const tal = (n: number) => n.toLocaleString(locale === "sv" ? "sv-SE" : "en-GB");
  const ejSparade = utfall.ejSparade.length;
  return (
    <div className="flex flex-col gap-4">
      <Stegrubrik
        rubrik={
          utfall.sparade === 1
            ? text({ sv: "1 artikel sparad", en: "1 article saved" })
            : text({ sv: `${tal(utfall.sparade)} artiklar sparade`, en: `${tal(utfall.sparade)} articles saved` })
        }
        rad={text({ sv: "Agenterna svarar ur dem från nästa fråga.", en: "The agents answer from them from the next question." })}
      />
      <div className="crm-kallkort flex flex-wrap gap-x-8 gap-y-3 rounded-[16px] px-4 py-3">
        <span className="flex flex-col">
          <span className="text-[0.8125rem] text-ink-muted">{text({ sv: "Sparade", en: "Saved" })}</span>
          <span className="crm-tal text-[1.5rem] text-ink">{tal(utfall.sparade)}</span>
        </span>
        <span className="flex flex-col">
          <span className="text-[0.8125rem] text-ink-muted">{text({ sv: "Hoppades över", en: "Skipped" })}</span>
          <span className="crm-tal text-[1.5rem] text-ink">{tal(utfall.hoppade.length)}</span>
        </span>
        {ejSparade ? (
          <span className="flex flex-col">
            <span className="text-[0.8125rem] text-ink-muted">{text({ sv: "Sparades inte", en: "Not saved" })}</span>
            <span className="crm-tal text-[1.5rem] text-danger">{tal(ejSparade)}</span>
          </span>
        ) : null}
      </div>
      {utfall.utanVektor > 0 ? (
        <Text type="supporting" color="secondary">
          {utfall.utanVektor === 1
            ? text({ sv: "1 artikel sparades utan sökvektor. Agenterna hittar den på orden i stället för på innebörden.", en: "1 article was saved without a search vector. The agents find it by its words instead of its meaning." })
            : text({
                sv: `${tal(utfall.utanVektor)} artiklar sparades utan sökvektor. Agenterna hittar dem på orden i stället för på innebörden.`,
                en: `${tal(utfall.utanVektor)} articles were saved without a search vector. The agents find them by their words instead of their meaning.`
              })}
        </Text>
      ) : null}
      {ejSparade ? (
        <div className="flex flex-col gap-2">
          <span className="inline-flex items-center gap-2">
            <Badge variant="red" label={text({ sv: "Sparades inte", en: "Not saved" })} />
            <Text type="supporting" color="secondary">
              {text({ sv: "Ladda upp de här filerna igen.", en: "Upload these files again." })}
            </Text>
          </span>
          <ul className="flex flex-col" aria-label={text({ sv: "Filer som inte sparades", en: "Files that were not saved" })}>
            {utfall.ejSparade.map((f) => (
              <li key={f.namn} className="flex min-w-0 flex-col gap-0.5 border-b border-ink/[0.07] py-2 last:border-b-0 sm:flex-row sm:items-baseline sm:gap-3">
                <code className="min-w-0 shrink-0 truncate text-[0.8125rem] text-ink sm:max-w-[45%]">{f.namn}</code>
                <span className="min-w-0 text-[0.8125rem] text-ink-muted">{text(f.fel)}</span>
              </li>
            ))}
          </ul>
        </div>
      ) : null}
      {utfall.hoppade.length > 0 ? <Hoppade hoppade={utfall.hoppade} /> : null}
    </div>
  );
}
