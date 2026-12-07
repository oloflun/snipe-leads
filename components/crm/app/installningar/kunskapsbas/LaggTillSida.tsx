"use client";

import { useEffect, useState } from "react";
import { Banner } from "@astryxdesign/core/Banner";
import { Button } from "@astryxdesign/core/Button";
import { Dialog, DialogHeader } from "@astryxdesign/core/Dialog";
import { Layout, LayoutContent, LayoutFooter } from "@astryxdesign/core/Layout";
import { HStack } from "@astryxdesign/core/Stack";
import { TextArea } from "@astryxdesign/core/TextArea";
import type { Skrivratt } from "@/components/crm/app/kit";
import { useOsparat } from "@/components/crm/app/installningar/Osparat";
import { useDashboard } from "@/components/dashboard/DashboardContext";
import { CrmFel } from "@/lib/crm/api";
import { kb, kbFeltext, type Startsvar } from "@/lib/crm/foretaget";
import { ADRESSER_TAK, adresserUrText, kodtext } from "@/lib/crm/saljfakta";
import { useLocale, type Localized } from "@/lib/i18n";

/** Nejen som gäller en av adresserna: de står vid fältet, med adressen. */
const SIDKODER = new Set(["sida_olaslig", "sida_annan_webbplats", "sida_hittades_inte", "webbplats_saknas"]);

/**
 * Lägg till sida (P7, planen 2026-12-04 avsnitt 4 rad 5): en eller flera
 * adresser på kundens egen webbplats hämtas som egna källor, utan att resten
 * av webbplatsen läses om. Dialogen har NyArtikels form (fältfel vid fältet,
 * Avbryt och Starta i foten, stängs inte medan den startar).
 *
 * Starten svarar direkt; hämtningen tar en stund. Förloppet och utfallet står
 * där kunden startade den (källkortet och Förslag), och finns kvar efter en
 * omladdning eftersom backenden sparar hämtningen.
 *
 * `lucka`: dialogen öppnades från en lucka ("Pris och villkor saknas för
 * Mobil växel"). Det är bara en upplysning: backenden knyter faktan till
 * produkten själv.
 */
export function LaggTillSida({
  oppen,
  stang,
  startad,
  skriv,
  vard,
  lucka
}: Readonly<{
  oppen: boolean;
  stang: () => void;
  /** Hämtningen startade (eller en annan pågick redan): sektionen läser läget och säger utfallet. */
  startad: (svar: Startsvar, antal: number) => void;
  skriv: Skrivratt;
  /** Kundens webbplats, för upplysningen om att sidorna måste ligga där. */
  vard: string | null;
  lucka?: Localized | null;
}>) {
  const { text } = useLocale();
  const { products } = useDashboard();
  const [ra, setRa] = useState("");
  const [faltfel, setFaltfel] = useState<Localized | null>(null);
  const [allmant, setAllmant] = useState<Localized | null>(null);
  const [startar, setStartar] = useState(false);

  useEffect(() => {
    if (!oppen) return;
    setRa("");
    setFaltfel(null);
    setAllmant(null);
  }, [oppen]);

  useOsparat("kb-lagg-till-sida", { sv: "sidorna att lägga till", en: "the pages to add" }, oppen && ra.trim().length > 0);

  const stangOmFri = () => {
    if (!startar) stang();
  };

  async function starta(e: React.FormEvent) {
    e.preventDefault();
    if (!skriv.far || startar) return;
    const { adresser, forMinga, forLanga } = adresserUrText(ra);
    setAllmant(null);
    if (adresser.length === 0) {
      setFaltfel({ sv: "Skriv minst en adress, till exempel https://exempel.se/priser.", en: "Enter at least one address, for example https://example.se/prices." });
      return;
    }
    if (forMinga) {
      setFaltfel({ sv: `Högst ${ADRESSER_TAK} sidor åt gången. Ta bort några och lägg till dem efteråt.`, en: `At most ${ADRESSER_TAK} pages at a time. Remove some and add them afterwards.` });
      return;
    }
    if (forLanga.length) {
      setFaltfel({ sv: `Adressen går inte att läsa: ${forLanga[0]}`, en: `The address cannot be read: ${forLanga[0]}` });
      return;
    }
    setFaltfel(null);
    setStartar(true);
    try {
      const svar = await kb.sidor(adresser, products);
      startad(svar, adresser.length);
      stang();
    } catch (orsak) {
      if (orsak instanceof CrmFel && orsak.kod && SIDKODER.has(orsak.kod)) setFaltfel(kodtext(orsak.kod, orsak.detalj ?? {}, orsak.text));
      else if (orsak instanceof CrmFel && orsak.falt.length) setFaltfel({ sv: "En av adresserna är för lång.", en: "One of the addresses is too long." });
      else setAllmant(kbFeltext(orsak));
    } finally {
      setStartar(false);
    }
  }

  return (
    <Dialog isOpen={oppen} onOpenChange={(o) => !o && stangOmFri()} purpose="form" width={600}>
      <Layout
        header={
          <DialogHeader
            title={text({ sv: "Lägg till sida", en: "Add page" })}
            subtitle={lucka ? text(lucka) : text({ sv: "Sidor som hämtningen inte hittade själv, till exempel en prislista eller ett kundcase.", en: "Pages the fetch did not find on its own, for example a price list or a customer case." })}
            onOpenChange={(o) => !o && stangOmFri()}
          />
        }
        content={
          <LayoutContent>
            <form id="kb-lagg-till-sida" onSubmit={(e) => void starta(e)} noValidate className="flex flex-col gap-5">
              {allmant ? <Banner status="error" container="card" title={text({ sv: "Hämtningen startade inte", en: "The fetch did not start" })} description={text(allmant)} /> : null}
              <TextArea
                label={text({ sv: "Adresser", en: "Addresses" })}
                description={
                  vard
                    ? text({ sv: `En per rad, högst ${ADRESSER_TAK}. Sidorna måste ligga på er egen webbplats, ${vard}. Bara de här sidorna hämtas.`, en: `One per line, at most ${ADRESSER_TAK}. The pages must be on your own website, ${vard}. Only these pages are fetched.` })
                    : text({ sv: `En per rad, högst ${ADRESSER_TAK}. Sidorna måste ligga på er egen webbplats. Bara de här sidorna hämtas.`, en: `One per line, at most ${ADRESSER_TAK}. The pages must be on your own website. Only these pages are fetched.` })
                }
                value={ra}
                onChange={(v) => {
                  setRa(v);
                  if (faltfel) setFaltfel(null);
                }}
                placeholder={vard ? `https://${vard}/priser` : "https://exempel.se/priser"}
                rows={5}
                isRequired
                width="100%"
                status={faltfel ? { type: "error", message: text(faltfel) } : undefined}
                isDisabled={!skriv.far || startar}
                disabledMessage={skriv.skal ?? undefined}
              />
            </form>
          </LayoutContent>
        }
        footer={
          <LayoutFooter>
            <HStack justify="end" gap={2}>
              <Button label={text({ sv: "Avbryt", en: "Cancel" })} variant="ghost" isDisabled={startar} onClick={stangOmFri} />
              <Button
                type="submit"
                form="kb-lagg-till-sida"
                variant="primary"
                label={text({ sv: "Hämta sidorna", en: "Fetch the pages" })}
                isLoading={startar}
                isDisabled={!skriv.far || !ra.trim()}
                tooltip={skriv.skal ?? (!ra.trim() ? text({ sv: "Skriv minst en adress först.", en: "Enter at least one address first." }) : undefined)}
              />
            </HStack>
          </LayoutFooter>
        }
      />
    </Dialog>
  );
}

/** Beskedet efter en start: en hämtning som startade, eller en som redan pågick (`kod: pagar`). */
export function startbesked(svar: Startsvar, antal: number | null): { text: Localized; fel: boolean } {
  if (svar.kod === "pagar" || (svar.job_id == null && svar.status === "pagar")) return { text: kodtext("pagar"), fel: true };
  if (antal == null) return { text: { sv: "Hämtningen har startat. Förloppet står här tills den är klar.", en: "The fetch has started. The progress stays here until it is done." }, fel: false };
  return {
    text:
      antal === 1
        ? { sv: "Hämtningen av sidan har startat. Förloppet står här tills den är klar.", en: "The fetch of the page has started. The progress stays here until it is done." }
        : { sv: `Hämtningen av ${antal} sidor har startat. Förloppet står här tills den är klar.`, en: `The fetch of ${antal} pages has started. The progress stays here until it is done.` },
    fel: false
  };
}
