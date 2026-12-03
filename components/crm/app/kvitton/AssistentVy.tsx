"use client";

import "@/components/crm/app/crm-vyer.css";
import { useEffect, useRef, useState } from "react";
import { ShieldAlert, Sparkles } from "lucide-react";
import { Button } from "@astryxdesign/core/Button";
import { Icon } from "@astryxdesign/core/Icon";
import { Skeleton } from "@astryxdesign/core/Skeleton";
import { Chattvy, type Chattinlagg } from "@/components/crm/app/Chattvy";
import { Objektikon, Prick } from "@/components/crm/app/kit";
import { Forbehall, Integritetsnotis } from "@/components/crm/app/kvitton/delar";
import { Sida } from "@/components/crm/app/Sida";
import { CrmFel } from "@/lib/crm/api";
import { kvittoAnrop } from "@/lib/crm/kvittoanrop";
import { FORSLAG, NATFEL, SVARSFEL, chattkropp, innevarandeManad, kategoriAv, kronor, type Chattrad, type Sammanfattning } from "@/lib/crm/kvitton";
import { useLocale, type Localized } from "@/lib/i18n";

/** Frågans längd: backenden sätter ingen gräns, men fältet behöver en. */
const MAX_FRAGA = 2000;

const slumpad = (texter: readonly Localized[]) => texter[Math.floor(Math.random() * texter.length)];

/**
 * Sammanfattningen av innevarande månad (KV-40 till KV-45): totalt, antal och ingående
 * moms, fakturerat när det finns, summor per kategori och backendens text. Följer inte
 * listans period (samma som dag), och hämtas om var 15:e sekund så att en skanning eller
 * uppladdning syns utan koppling mellan vyerna. Ett fel låter en redan visad ruta stå kvar;
 * har inget hämtats än står felet i rutan i stället för att månaden ser tom ut.
 */
function useManadens(): { samman: Sammanfattning | null | undefined; fel: boolean } {
  const [samman, setSamman] = useState<Sammanfattning | null | undefined>(undefined);
  const [fel, setFel] = useState(false);
  useEffect(() => {
    const { fran, till } = innevarandeManad();
    let aktiv = true;
    const hamta = () =>
      kvittoAnrop<Sammanfattning>(`/sammanfattning?fran=${fran}&till=${till}`)
        .then((s) => {
          if (!aktiv) return;
          setSamman(s);
          setFel(false);
        })
        .catch(() => {
          if (!aktiv) return;
          setSamman((nu) => (nu === undefined ? null : nu));
          setFel(true);
        });
    void hamta();
    const t = window.setInterval(() => void hamta(), 15_000);
    return () => {
      aktiv = false;
      window.clearInterval(t);
    };
  }, []);
  return { samman, fel };
}

function Manadsruta({ samman, fel }: Readonly<{ samman: Sammanfattning | null | undefined; fel: boolean }>) {
  const { text, locale } = useLocale();
  const intakter = samman?.intakter;
  return (
    <section aria-labelledby="kvitto-manaden" className="flex flex-col gap-3">
      <h2 id="kvitto-manaden" className="font-sans text-[0.9375rem] font-semibold tracking-normal text-ink">
        {text({ sv: "Den här månaden", en: "This month" })}
      </h2>
      {samman === undefined ? (
        <div className="flex flex-col gap-2" aria-hidden>
          <Skeleton width={160} height={32} radius={2} />
          <Skeleton width="70%" height={10} radius="rounded" />
        </div>
      ) : !samman && fel ? (
        <p role="status" className="text-[0.875rem] text-danger">
          {text({ sv: "Månadens summor gick inte att hämta. Sidan försöker igen om en stund.", en: "This month's totals could not be loaded. The page tries again in a moment." })}
        </p>
      ) : !samman || (samman.antal === 0 && !intakter?.antal) ? (
        <p className="text-[0.875rem] text-ink-muted">{text({ sv: "Inga inlästa kvitton.", en: "No receipts read." })}</p>
      ) : (
        <>
          <div>
            <p className="crm-tal text-[2rem] leading-none text-ink">{kronor(samman.totalt, locale)}</p>
            <p className="mt-1.5 text-[0.8125rem] text-ink-muted">
              {samman.antal_klara === 1
                ? text({ sv: `1 avläst kvitto · ingående moms ${kronor(samman.moms, "sv")}`, en: `1 receipt read · input VAT ${kronor(samman.moms, "en")}` })
                : text({ sv: `${samman.antal_klara} avlästa kvitton · ingående moms ${kronor(samman.moms, "sv")}`, en: `${samman.antal_klara} receipts read · input VAT ${kronor(samman.moms, "en")}` })}
            </p>
          </div>
          {intakter?.antal_klara ? (
            <p className="flex items-baseline justify-between gap-3 rounded-[10px] px-3 py-2 text-[0.875rem] crm-ton-mossa crm-platta">
              <span>
                {text({ sv: "Fakturerat", en: "Invoiced" })}
                <span className="ml-1.5 text-[0.75rem]">×{intakter.antal_klara}</span>
              </span>
              <span className="font-semibold tabular-nums">+{kronor(intakter.totalt, locale)}</span>
            </p>
          ) : null}
          {samman.per_kategori.length ? (
            <dl className="flex flex-col divide-y divide-ink/[0.08] border-y border-ink/[0.08]">
              {samman.per_kategori.map((r) => (
                <div key={r.kategori || "okategoriserat"} className="flex items-baseline justify-between gap-3 py-2 text-[0.875rem]">
                  {/* Backendens etikett är svensk: kategorins namn på båda språken (KATEGORI), backendens etikett bara för en okänd kategori. */}
                  <dt className="min-w-0 truncate text-ink2">
                    {text(kategoriAv({ kategori: r.kategori || null, kategorietikett: r.etikett, riktning: "kostnad" }))}
                    <span className="ml-1.5 text-[0.75rem] text-ink-muted">×{r.antal}</span>
                  </dt>
                  <dd className="shrink-0 tabular-nums text-ink">{kronor(r.summa, locale)}</dd>
                </div>
              ))}
            </dl>
          ) : null}
          {/* Backendens text (summeringstext) är bara svensk och säger samma tal som rutan ovan: den visas bara på svenska. */}
          {samman.text && locale === "sv" ? <p className="text-[0.875rem] leading-6 text-ink2">{samman.text}</p> : null}
        </>
      )}
    </section>
  );
}

/**
 * Kvitto-assistenten (steg 5.13, KV-60 till KV-64, KV-140 till KV-144) i chattvyn från
 * steg 5.8 (`Chattvy`): frågor om kundens egna kvitton, där backenden hämtar varje siffra
 * med verktyg och beloppsgrinden (INV-BOOK-003) fäller ett svar med ett tal som inte
 * hämtats. Ett fällt svar märks under svaret i stället för att se ut som vilket svar som helst.
 *
 * Historiken lever i vyns minne och följer med varje fråga; den försvinner vid omladdning,
 * som i dag. Ett misslyckat anrop tar bort frågan ur flödet och lägger tillbaka texten i
 * fältet (KV-64). Inga bilagor här: uppladdningen har en egen väg i Kvitton.
 *
 * Bredvid samtalet, som dagens högerkolumn (KV-11): månadens sammanfattning och
 * integritetsnotisen. På smal skärm står summan i en rad ovanför samtalet.
 */
export function AssistentVy({ bas = "/dashboard" }: Readonly<{ bas?: string }>) {
  const { text, locale } = useLocale();
  const { samman, fel: manadsfel } = useManadens();
  const [rader, setRader] = useState<(Chattrad & { id: string })[]>([]);
  const [varde, setVarde] = useState("");
  const [upptagen, setUpptagen] = useState(false);
  const [fel, setFel] = useState<Localized | null>(null);
  const nr = useRef(0);
  const nyttId = () => `r${++nr.current}`;

  async function skicka(fraga: string) {
    const meddelande = fraga.trim();
    if (!meddelande || upptagen) return;
    setUpptagen(true);
    setFel(null);
    const historik = rader;
    const egen = { id: nyttId(), roll: "kund" as const, text: meddelande };
    setRader((f) => [...f, egen]);
    setVarde("");
    const aterstall = (t: Localized) => {
      setRader((f) => f.filter((r) => r.id !== egen.id));
      setVarde(meddelande);
      setFel(t);
    };
    try {
      const svar = await kvittoAnrop<{ reply?: string; grundad?: boolean }>("/chat", { method: "POST", body: JSON.stringify(chattkropp(meddelande, historik)) });
      if (typeof svar?.reply !== "string" || !svar.reply.trim()) {
        aterstall(slumpad(SVARSFEL));
        return;
      }
      setRader((f) => [...f, { id: nyttId(), roll: "assistent", text: svar.reply as string, grundad: svar.grundad !== false }]);
    } catch (e) {
      // KV-64: backendens eller proxyns text när den finns, annars ett av de korta beskeden.
      // Ett anrop som aldrig kom fram (inget svar alls) får nätfelets besked.
      if (!(e instanceof CrmFel)) aterstall(slumpad(NATFEL));
      else aterstall(e.text.sv.startsWith("Anropet gick inte igenom") ? slumpad(SVARSFEL) : e.text);
    } finally {
      setUpptagen(false);
    }
  }

  const inlagg: Chattinlagg[] = rader.map((r) =>
    r.roll === "kund"
      ? { id: r.id, slag: "egen", text: r.text }
      : {
          id: r.id,
          slag: "agent",
          text: r.text,
          under:
            r.grundad === false ? (
              <p className="flex max-w-[min(85%,40rem)] items-start gap-1.5 px-1 text-[0.8125rem] leading-5 text-warning">
                <span className="mt-0.5 inline-flex shrink-0">
                  <Icon icon={ShieldAlert} size="xsm" color="inherit" />
                </span>
                {text({ sv: "Stoppat av beloppskontrollen: en siffra gick inte att härleda.", en: "Stopped by the amount check: a figure could not be traced." })}
              </p>
            ) : undefined
        }
  );

  const tomt = (
    <div className="m-auto flex max-w-lg flex-col items-center gap-5 py-4 text-center">
      <Objektikon ikon={Sparkles} ton="ockra" storlek={32} />
      <p className="text-[0.9375rem] leading-6 text-ink2">
        {text({
          sv: "Fråga om dina kvitton och fakturor. Varje siffra hämtas ur underlagen, och ett svar med en siffra som inte går att härleda märks.",
          en: "Ask about your receipts and invoices. Every figure is fetched from the documents, and an answer with a figure that cannot be traced is marked."
        })}
      </p>
      <div className="flex flex-wrap justify-center gap-2">
        {FORSLAG.map((f) => (
          <Button key={f.sv} variant="secondary" size="sm" label={text(f)} isDisabled={upptagen} onClick={() => void skicka(text(f))} />
        ))}
      </div>
    </div>
  );

  const kortSumma =
    samman && (samman.antal || samman.intakter?.antal) ? (
      <p className="border-b border-ink/[0.08] px-4 py-2.5 text-[0.8125rem] text-ink-muted lg:hidden">
        {text({ sv: "Den här månaden: ", en: "This month: " })}
        <span className="font-semibold tabular-nums text-ink">{kronor(samman.totalt, locale)}</span>
        {samman.antal_klara === 1 ? text({ sv: " · 1 avläst kvitto", en: " · 1 receipt read" }) : text({ sv: ` · ${samman.antal_klara} avlästa kvitton`, en: ` · ${samman.antal_klara} receipts read` })}
      </p>
    ) : null;

  return (
    <Sida
      objekt="kvitton"
      rubrik={text({ sv: "Kvitto-assistenten", en: "Receipt assistant" })}
      utfyllnad="tavla"
      atgarder={rader.length ? <Button variant="ghost" label={text({ sv: "Nytt samtal", en: "New conversation" })} isDisabled={upptagen} onClick={() => { setRader([]); setFel(null); }} /> : undefined}
      vyrad={
        <span className="flex min-w-0 flex-wrap items-center gap-x-2 gap-y-0.5 text-[0.875rem] leading-5">
          <Prick ton="ockra" />
          <span className="font-semibold text-ink">{text({ sv: "Kvittohanteraren", en: "Receipts" })}</span>
          <span className="text-ink-muted">{text({ sv: "AI-assistent · svarar ur dina underlag", en: "AI assistant · answers from your documents" })}</span>
        </span>
      }
    >
      <div className="flex min-h-0 flex-1">
        <div className="flex min-h-0 min-w-0 flex-1 flex-col">
          <Chattvy
            etikett={text({ sv: "Samtal med Kvitto-assistenten", en: "Conversation with the receipt assistant" })}
            inlagg={inlagg}
            vantar={upptagen ? text({ sv: "Hämtar siffrorna", en: "Fetching the figures" }) : null}
            tomt={tomt}
            varde={varde}
            onVarde={setVarde}
            onSkicka={(t) => void skicka(t)}
            upptagen={upptagen}
            maxLangd={MAX_FRAGA}
            faltEtikett={text({ sv: "Ställ en fråga", en: "Ask a question" })}
            platshallare={text({ sv: "Ställ en fråga", en: "Ask a question" })}
            ovanfor={kortSumma}
            tips={fel ? text(fel) : undefined}
          />
          <div role="alert" className="sr-only">
            {fel ? text(fel) : ""}
          </div>
        </div>
        <aside className="hidden w-[340px] shrink-0 flex-col gap-5 overflow-y-auto border-l border-ink/[0.08] px-5 py-6 lg:flex" aria-label={text({ sv: "Sammanfattning", en: "Summary" })}>
          <Manadsruta samman={samman} fel={manadsfel} />
          <Integritetsnotis />
          <Forbehall />
          <Button variant="ghost" size="sm" label={text({ sv: "Till kvittona", en: "To the receipts" })} href={`${bas}/kvitton/underlag`} />
        </aside>
      </div>
    </Sida>
  );
}
