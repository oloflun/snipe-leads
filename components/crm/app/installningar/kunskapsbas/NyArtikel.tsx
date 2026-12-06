"use client";

import { useEffect, useState } from "react";
import { Banner } from "@astryxdesign/core/Banner";
import { Button } from "@astryxdesign/core/Button";
import { Dialog, DialogHeader } from "@astryxdesign/core/Dialog";
import { Layout, LayoutContent, LayoutFooter } from "@astryxdesign/core/Layout";
import { Selector } from "@astryxdesign/core/Selector";
import { HStack } from "@astryxdesign/core/Stack";
import { TextArea } from "@astryxdesign/core/TextArea";
import { TextInput } from "@astryxdesign/core/TextInput";
import type { Skrivratt } from "@/components/crm/app/kit";
import { useOsparat } from "@/components/crm/app/installningar/Osparat";
import { KATEGORI } from "@/components/settings/WebbplatsForslag";
import { CrmFel } from "@/lib/crm/api";
import { RUBRIK_MAX, RUBRIK_MIN, TEXT_MAX, TEXT_MIN, kb, kbFeltext, type Sparsvar } from "@/lib/crm/foretaget";
import { SLAGEN, SLAGNAMN, type Slag } from "@/lib/crm/saljfakta";
import { useLocale, type Localized } from "@/lib/i18n";

type Falt = "title" | "content";

/**
 * Skriv eller klistra in en artikel (steg 5.2, IN-032, SU-122). Formuläret har
 * BolagFormulars form: en Dialog med Layout, fältfel vid rätt fält, och Avbryt
 * och Spara i foten. Dialogen stängs inte medan den sparar.
 *
 * Kategorin är kunskapsbasens fack (`config.KB_CATEGORIES`): supportagenten letar
 * i ärendets fack och eskalerar när den inte hittar något där. Standard är
 * Övrigt, som i dagens formulär, där kategorin inte gick att välja.
 *
 * Gränserna är backendens (schemas.KbArticle): rubrik 3 till 200 tecken, text 10
 * till 8 000. De sägs vid fältet innan anropet, och ett fel från backenden
 * hamnar vid samma fält.
 *
 * Skriv själv vid en lucka i säljunderlaget (P7, `salj`): kategorin är Sälj,
 * produkten är luckans (eller hela företaget) och slaget väljs bland de sex,
 * med luckan förvald. Backenden tar `slag` och `produkt` bara för kategorin
 * `salj` (schemas.KbArticle).
 */
export function NyArtikel({
  oppen,
  stang,
  sparad,
  skriv,
  salj = null
}: Readonly<{
  oppen: boolean;
  stang: () => void;
  sparad: (svar: Sparsvar, titel: string) => void;
  skriv: Skrivratt;
  /** Skriv själv vid en lucka: produkten (null = hela företaget) och slaget som saknas. */
  salj?: { produkt: string | null; slag: Slag } | null;
}>) {
  const { text } = useLocale();
  const [slag, setSlag] = useState<Slag>(salj?.slag ?? "erbjudande");
  const [titel, setTitel] = useState("");
  const [innehall, setInnehall] = useState("");
  const [kategori, setKategori] = useState("ovrigt");
  const [falt, setFalt] = useState<Partial<Record<Falt, Localized>>>({});
  const [allmant, setAllmant] = useState<Localized | null>(null);
  const [sparar, setSparar] = useState(false);

  // Rubriken luckan föreslår: "Mobil växel: Pris och villkor". Följer slaget så länge kunden inte skrivit en egen.
  const forslagstitel = (s: Slag) => (salj ? `${salj.produkt ?? text({ sv: "Företaget", en: "The company" })}: ${text(SLAGNAMN[s])}` : "");

  useEffect(() => {
    if (!oppen) return;
    setTitel(salj ? forslagstitel(salj.slag) : "");
    setInnehall("");
    setKategori(salj ? "salj" : "ovrigt");
    if (salj) setSlag(salj.slag);
    setFalt({});
    setAllmant(null);
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [oppen, salj?.slag, salj?.produkt]);

  useOsparat("kb-ny-artikel", { sv: "den nya artikeln", en: "the new article" }, oppen && (innehall.trim().length > 0 || (!salj && titel.trim().length > 0)));

  const stangOmFri = () => {
    if (!sparar) stang();
  };

  async function spara(e: React.FormEvent) {
    e.preventDefault();
    if (!skriv.far || sparar) return;
    const t = titel.trim();
    const c = innehall.trim();
    const lokala: Partial<Record<Falt, Localized>> = {};
    if (t.length < RUBRIK_MIN) lokala.title = { sv: "Rubriken behöver minst tre tecken.", en: "The title needs at least three characters." };
    else if (t.length > RUBRIK_MAX) lokala.title = { sv: `Rubriken får vara högst ${RUBRIK_MAX} tecken.`, en: `The title can be at most ${RUBRIK_MAX} characters.` };
    if (c.length < TEXT_MIN) lokala.content = { sv: "Texten behöver minst tio tecken.", en: "The text needs at least ten characters." };
    else if (c.length > TEXT_MAX) lokala.content = { sv: "Texten får vara högst 8 000 tecken. Dela upp den i flera artiklar.", en: "The text can be at most 8,000 characters. Split it into several articles." };
    setFalt(lokala);
    setAllmant(null);
    if (Object.keys(lokala).length) return;
    setSparar(true);
    try {
      const svar = await kb.laggTill([salj ? { title: t, content: c, category: "salj", slag, ...(salj.produkt ? { produkt: salj.produkt } : {}) } : { title: t, content: c, category: kategori }]);
      sparad(svar, t);
      stang();
    } catch (orsak) {
      // Pydantics fel bär fältet (`articles.0.title`): felet står vid det.
      const fran: Partial<Record<Falt, Localized>> = {};
      if (orsak instanceof CrmFel) {
        for (const f of orsak.falt) {
          if (f.field.endsWith(".title")) fran.title = { sv: "Rubriken går inte att spara så.", en: "The title cannot be saved like that." };
          if (f.field.endsWith(".content")) fran.content = { sv: "Texten går inte att spara så.", en: "The text cannot be saved like that." };
        }
      }
      if (Object.keys(fran).length) setFalt(fran);
      else setAllmant(kbFeltext(orsak));
    } finally {
      setSparar(false);
    }
  }

  const status = (k: Falt) => (falt[k] ? { type: "error" as const, message: text(falt[k]!) } : undefined);

  return (
    <Dialog isOpen={oppen} onOpenChange={(o) => !o && stangOmFri()} purpose="form" width={640}>
      <Layout
        header={
          <DialogHeader
            title={salj ? text({ sv: "Skriv själv", en: "Write it yourself" }) : text({ sv: "Ny artikel", en: "New article" })}
            subtitle={
              salj
                ? salj.produkt
                  ? text({ sv: `Säljfakta om ${salj.produkt}, som Iris läser när ett lead gäller produkten.`, en: `Sales facts about ${salj.produkt}, which Iris reads when a lead concerns the product.` })
                  : text({ sv: "Säljfakta om hela företaget, som Iris läser för varje lead.", en: "Sales facts about the whole company, which Iris reads for every lead." })
                : text({ sv: "Skriv eller klistra in texten agenterna ska svara ur.", en: "Write or paste the text the agents should answer from." })
            }
            onOpenChange={(o) => !o && stangOmFri()}
          />
        }
        content={
          <LayoutContent>
            <form id="kb-ny-artikel" onSubmit={(e) => void spara(e)} noValidate className="flex flex-col gap-5">
              {allmant ? <Banner status="error" container="card" title={text({ sv: "Det gick inte att spara", en: "Could not save" })} description={text(allmant)} /> : null}
              <div className="grid grid-cols-1 gap-4 sm:grid-cols-[1fr_220px]">
                <TextInput
                  label={text({ sv: "Rubrik", en: "Title" })}
                  value={titel}
                  onChange={(v) => {
                    setTitel(v);
                    if (falt.title) setFalt((x) => ({ ...x, title: undefined }));
                  }}
                  placeholder={text({ sv: "Till exempel Ångerrätt och returer", en: "For example Returns and cancellations" })}
                  isRequired
                  width="100%"
                  status={status("title")}
                  isDisabled={!skriv.far || sparar}
                  disabledMessage={skriv.skal ?? undefined}
                />
                {salj ? (
                  <Selector
                    label={text({ sv: "Slag", en: "Kind" })}
                    value={slag}
                    onChange={(v) => {
                      if (!v) return;
                      const nytt = v as Slag;
                      if (salj && titel === forslagstitel(slag)) setTitel(forslagstitel(nytt));
                      setSlag(nytt);
                    }}
                    options={SLAGEN.map((s) => ({ value: s, label: text(SLAGNAMN[s]) }))}
                    width="100%"
                    isDisabled={!skriv.far || sparar}
                  />
                ) : (
                  <Selector
                    label={text({ sv: "Kategori", en: "Category" })}
                    value={kategori}
                    onChange={(v) => v && setKategori(String(v))}
                    options={Object.entries(KATEGORI).map(([v, namn]) => ({ value: v, label: text(namn) }))}
                    width="100%"
                    isDisabled={!skriv.far || sparar}
                  />
                )}
              </div>
              <TextArea
                label={text({ sv: "Text", en: "Text" })}
                description={text({
                  sv: "Agenterna svarar ur texten som den står. PDF och Word: kopiera texten och klistra in den här.",
                  en: "The agents answer from the text as it stands. PDF and Word: copy the text and paste it here."
                })}
                value={innehall}
                onChange={(v) => {
                  setInnehall(v);
                  if (falt.content) setFalt((x) => ({ ...x, content: undefined }));
                }}
                placeholder={text({ sv: "Texten agenterna ska svara ur", en: "The text the agents answer from" })}
                rows={10}
                maxLength={TEXT_MAX}
                isRequired
                width="100%"
                status={status("content")}
                isDisabled={!skriv.far || sparar}
                disabledMessage={skriv.skal ?? undefined}
              />
            </form>
          </LayoutContent>
        }
        footer={
          <LayoutFooter>
            <HStack justify="end" gap={2}>
              <Button label={text({ sv: "Avbryt", en: "Cancel" })} variant="ghost" isDisabled={sparar} onClick={stangOmFri} />
              <Button
                type="submit"
                form="kb-ny-artikel"
                variant="primary"
                label={text({ sv: "Spara i kunskapsbasen", en: "Save to knowledge base" })}
                isLoading={sparar}
                isDisabled={!skriv.far || !titel.trim() || !innehall.trim()}
                tooltip={skriv.skal ?? (!titel.trim() || !innehall.trim() ? text({ sv: "Fyll i rubrik och text först.", en: "Fill in the title and text first." }) : undefined)}
              />
            </HStack>
          </LayoutFooter>
        }
      />
    </Dialog>
  );
}
