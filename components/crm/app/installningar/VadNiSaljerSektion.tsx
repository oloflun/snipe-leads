"use client";

import { useCallback, useEffect, useMemo, useState } from "react";
import { Button } from "@astryxdesign/core/Button";
import { Skeleton } from "@astryxdesign/core/Skeleton";
import { TextArea } from "@astryxdesign/core/TextArea";
import { Panelkort, useSkrivratt } from "@/components/crm/app/kit";
import { useDashboard } from "@/components/dashboard/DashboardContext";
import { Sektion } from "@/components/crm/app/installningar/Installningsskal";
import { OsparatSkydd, useOsparat } from "@/components/crm/app/installningar/Osparat";
import { SPARAT, Utfallsrad } from "@/components/crm/app/installningar/iris/delar";
import { SERVERKALLA, affarsbesked, arProduktfel, type Affarskalla, type Affarskontextfalt } from "@/lib/crm/foretaget";
import { useLocale, type Localized } from "@/lib/i18n";

/**
 * Vad ni säljer (steg 5.2, IN-020 till IN-026): affärskontexten i fyra fält som
 * båda agenterna läser. Facit för beteendet: components/settings/Affarskontext.tsx
 * och lib/actions/affarskontext.ts, som sparar raden i arbetsytan och skickar
 * texten vidare till agenterna som kontextdokument (i demo och kundbesök bara
 * dit, IN-024). Ett misslyckat vidareskick är en varning i kortets statusrad,
 * inte ett fel (IN-023).
 *
 * Tonläget och målgruppens branscher, orter och roller står inte här: de ägs av
 * Så ska agenten låta och av Iris målgrupp, och skrivs tillbaka orörda av servern.
 *
 * Avvikelse från facit: under ett kundbesök är fälten avstängda (`useSkrivratt`),
 * som Iris inställningar i CRM:et. Inställningarna har inget testläge, och dagens
 * app skrev i den besökta kundens riktiga underlag.
 */

type Falt = keyof Affarskontextfalt;

const FALT: { nyckel: Falt; etikett: Localized; hjalp: Localized }[] = [
  { nyckel: "product", etikett: { sv: "Vad ni säljer", en: "What you sell" }, hjalp: { sv: "En eller två meningar.", en: "One or two sentences." } },
  { nyckel: "target_audience", etikett: { sv: "Vem ni säljer till", en: "Who you sell to" }, hjalp: { sv: "Vilka bolag och vilka roller.", en: "Which companies and which roles." } },
  { nyckel: "offer", etikett: { sv: "Erbjudandet", en: "The offer" }, hjalp: { sv: "Vad kunden får.", en: "What the customer gets." } },
  { nyckel: "cta", etikett: { sv: "Nästa steg ni vill ha", en: "The next step you want" }, hjalp: { sv: "Samtal, demo eller prisförslag.", en: "A call, a demo or a quote." } }
];

const TOMT: Affarskontextfalt = { product: "", target_audience: "", offer: "", cta: "" };

const PRODUKT_SAKNAS: Localized = {
  sv: "Skriv en rad om vad ni säljer. Det är det agenterna ska sälja.",
  en: "Write a line about what you sell. That is what the agents will sell."
};

export function VadNiSaljerSektion({ kalla = SERVERKALLA }: Readonly<{ kalla?: Affarskalla }>) {
  return (
    <OsparatSkydd>
      <Sektion>
        <Formular kalla={kalla} />
      </Sektion>
    </OsparatSkydd>
  );
}

function Formular({ kalla }: Readonly<{ kalla: Affarskalla }>) {
  const { text } = useLocale();
  const { products } = useDashboard();
  const skriv = useSkrivratt("stangt");
  const [sparat, setSparat] = useState<Affarskontextfalt | null>(null);
  const [falt, setFalt] = useState<Affarskontextfalt>(TOMT);
  const [laddfel, setLaddfel] = useState<Localized | null>(null);
  const [faltfel, setFaltfel] = useState<Partial<Record<Falt, Localized>>>({});
  const [sparar, setSparar] = useState(false);
  const [utfall, setUtfall] = useState<{ text: Localized; fel: boolean } | null>(null);
  /** Sparat i arbetsytan men inte hos agenterna (IN-023): Spara skickar då texten igen, också utan ändring. */
  const [ejSkickat, setEjSkickat] = useState(false);

  const hamta = useCallback(async () => {
    setLaddfel(null);
    try {
      const rad = (await kalla.hamta()) ?? TOMT;
      setSparat(rad);
      setFalt(rad);
    } catch (orsak) {
      // IN-021: tomma fält och felraden, så att man kan skriva ändå.
      setSparat(TOMT);
      setFalt(TOMT);
      setLaddfel(orsak instanceof Error && orsak.message ? affarsbesked(orsak.message) : { sv: "Kunde inte hämta affärskontexten.", en: "Could not load the business context." });
    }
  }, [kalla]);

  useEffect(() => {
    void hamta();
  }, [hamta]);

  const andrat = useMemo(() => sparat != null && FALT.some((f) => falt[f.nyckel] !== sparat[f.nyckel]), [falt, sparat]);
  useOsparat("vad-ni-saljer", { sv: "vad ni säljer", en: "what you sell" }, andrat);

  async function spara() {
    if (!skriv.far || sparar) return;
    setUtfall(null);
    if (!falt.product.trim()) {
      setFaltfel({ product: PRODUKT_SAKNAS });
      return;
    }
    setFaltfel({});
    setSparar(true);
    try {
      const svar = await kalla.spara(falt);
      if (!svar.success) {
        const sv = svar.error ?? "";
        if (arProduktfel(sv)) setFaltfel({ product: PRODUKT_SAKNAS });
        else setUtfall({ text: sv ? affarsbesked(sv) : { sv: "Kunde inte spara.", en: "Could not save." }, fel: true });
        return;
      }
      // Servern sparar ett tomt erbjudande som produkten; fältet visar det som skrevs tills nästa hämtning.
      setSparat(falt);
      // Raden är sparad: ett hämtfel från början gäller inte längre.
      setLaddfel(null);
      setEjSkickat(Boolean(svar.varning));
      setUtfall({ text: svar.varning ? affarsbesked(svar.varning) : SPARAT, fel: false });
    } catch (orsak) {
      setUtfall({ text: orsak instanceof Error && orsak.message ? affarsbesked(orsak.message) : { sv: "Kunde inte spara.", en: "Could not save." }, fel: true });
    } finally {
      setSparar(false);
    }
  }

  // Iris inställningar finns bara med produkten Leads (steg 7 D): utan den nämns de inte.
  const fot = products.includes("leads")
    ? text({
        sv: "Tonen ställs in under Så ska agenten låta, och målgruppens branscher och orter under Iris.",
        en: "The tone is set under How the agent should sound, and the target group's industries and places under Iris."
      })
    : text({ sv: "Tonen ställs in under Så ska agenten låta.", en: "The tone is set under How the agent should sound." });

  if (sparat == null) {
    return (
      <div className="pt-2" role="status" aria-busy="true" aria-label={text({ sv: "Hämtar affärskontexten", en: "Loading the business context" })}>
        <Panelkort titel={text({ sv: "Affärskontexten", en: "The business context" })}>
          <div className="grid grid-cols-1 gap-x-6 gap-y-5 lg:grid-cols-2">
            {FALT.map((f, i) => (
              <div key={f.nyckel} className="flex flex-col gap-2">
                <Skeleton width={140} height={12} radius="rounded" index={i} />
                <Skeleton width="100%" height={92} radius={2} index={i} />
              </div>
            ))}
          </div>
        </Panelkort>
      </div>
    );
  }

  return (
    <div className="pt-2">
      <Panelkort titel={text({ sv: "Affärskontexten", en: "The business context" })} fot={fot}>
        <form
          noValidate
          onSubmit={(e) => {
            e.preventDefault();
            void spara();
          }}
          className="flex flex-col gap-5"
        >
          {laddfel ? <p className="text-[0.875rem] text-danger">{text(laddfel)}</p> : null}
          <div className="grid grid-cols-1 gap-x-6 gap-y-5 lg:grid-cols-2">
            {FALT.map((f) => (
              <TextArea
                key={f.nyckel}
                label={text(f.etikett)}
                description={text(f.hjalp)}
                isRequired={f.nyckel === "product"}
                value={falt[f.nyckel]}
                onChange={(v) => {
                  setFalt((x) => ({ ...x, [f.nyckel]: v }));
                  if (faltfel[f.nyckel]) setFaltfel((x) => ({ ...x, [f.nyckel]: undefined }));
                  if (utfall) setUtfall(null);
                }}
                rows={3}
                width="100%"
                status={faltfel[f.nyckel] ? { type: "error", message: text(faltfel[f.nyckel]!) } : undefined}
                isDisabled={!skriv.far || sparar}
                disabledMessage={skriv.skal ?? undefined}
              />
            ))}
          </div>
          <Utfallsrad utfall={utfall}>
            <Button
              type="submit"
              variant="primary"
              label={text({ sv: "Spara affärskontexten", en: "Save business context" })}
              isLoading={sparar}
              isDisabled={!skriv.far || (!andrat && !ejSkickat)}
              tooltip={
                !skriv.far
                  ? (skriv.skal ?? undefined)
                  : !andrat && ejSkickat
                    ? text({ sv: "Skickar texten till agenterna igen.", en: "Sends the text to the agents again." })
                    : !andrat
                      ? text({ sv: "Inget är ändrat sedan det sparades.", en: "Nothing has changed since it was saved." })
                      : undefined
              }
            />
          </Utfallsrad>
        </form>
      </Panelkort>
    </div>
  );
}
