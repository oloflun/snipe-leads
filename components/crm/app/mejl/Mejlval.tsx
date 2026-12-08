"use client";

import { useEffect, useMemo, useState, type ReactNode } from "react";
import { RadioList, RadioListItem } from "@astryxdesign/core/RadioList";
import { TextInput } from "@astryxdesign/core/TextInput";
import { Prick, type Skrivratt } from "@/components/crm/app/kit";
import { CrmFel } from "@/lib/crm/api";
import { MEJLVAL, SATT, SVARSADRESS_FEL, inkorgsrad, salange, sattlage, svarsadressfel, type Mejloversikt, type Mejlval as Val, type Ton } from "@/lib/crm/mejl";
import { useLocale, type Localized } from "@/lib/i18n";
import { mejlanrop } from "./kalla";

/**
 * De tre sätten att skicka som ett val (P2 och tillägg A): Snajp-adress, kopplad
 * inkorg och egen domän, var och en med en mening, tiden det tar och läget just
 * nu. Samma val står på sidan Inställningar › Mejl och i rutan Välj hur ni
 * skickar; den som använder det ritar knappen och anropar `spara`.
 *
 * Snajp-adressen har ingen brevlåda. Utan kopplad inkorg frågar valet därför
 * efter adressen dit svaren ska gå, vilket sätt som än väljs: tills sättet är
 * klart går mejlen från Snajp-adressen (tillägg A punkt 4).
 */

const PRICK: Record<Ton, "mossa" | "ockra" | null> = { klar: "mossa", vantar: "ockra", inte: null };

/** Det valda sättet som utgångsläge: kundens val, annars det första som går att välja. */
export function forvalt(o: Mejloversikt): Val {
  return o.mejlval ?? MEJLVAL.find((v) => sattlage(o, v).valbart) ?? "inkorg";
}

export type Mejlvalslage = {
  val: Val;
  setVal: (v: Val) => void;
  svar: string;
  setSvar: (s: string) => void;
  /** Svarsadressen efterfrågas: Snajp-adressen har ingen brevlåda och ingen inkorg är kopplad. */
  behoverSvar: boolean;
  svarsfel: Localized | null;
  /** Något att spara: ett annat sätt än det sparade, eller en svarsadress som saknas. */
  andrad: boolean;
  sparar: boolean;
  fel: Localized | null;
  /** Sparar valet. Svarar den nya översikten, eller null när det inte gick. */
  spara: () => Promise<Mejloversikt | null>;
};

/**
 * Valets tillstånd, så att sidan och rutan kan rita sin egen knapp.
 *
 * `fragaSvar`: valet frågar efter svarsadressen när den behövs. Rutan gör det alltid. Sidan gör
 * det bara före det första valet: därefter står adressen i kortet Namn och svar, och två fält
 * för samma sak hade gett två svar.
 */
export function useMejlval(o: Mejloversikt, forifyll: string | null, fragaSvar = true): Mejlvalslage {
  const [val, setVal] = useState<Val>(() => forvalt(o));
  const [svar, setSvar] = useState(() => (o.behover_svarsadress ? (forifyll ?? "") : ""));
  const [svarsfel, setSvarsfel] = useState<Localized | null>(null);
  const [sparar, setSparar] = useState(false);
  const [fel, setFel] = useState<Localized | null>(null);

  // Valet följer det sparade när det ändras någon annanstans (rutan sparade medan sidan stod öppen).
  useEffect(() => {
    if (o.mejlval) setVal(o.mejlval);
  }, [o.mejlval]);

  const behoverSvar = o.behover_svarsadress && fragaSvar;
  const andrad = val !== o.mejlval || behoverSvar;

  async function spara(): Promise<Mejloversikt | null> {
    if (sparar) return null;
    const f = svarsadressfel(svar, behoverSvar);
    setSvarsfel(f);
    setFel(null);
    if (f) return null;
    setSparar(true);
    try {
      return await mejlanrop.valj(val, behoverSvar ? svar.trim() : undefined);
    } catch (orsak) {
      if (orsak instanceof CrmFel && orsak.kod === "vidare_till" && behoverSvar) setSvarsfel(SVARSADRESS_FEL);
      // Snajps egna domäner (plattformen, avsändar- och svarsdomänen): backendens text på båda språken.
      else if (orsak instanceof CrmFel && orsak.kod === "vidare_reserverad" && behoverSvar) setSvarsfel(orsak.text);
      else if (orsak instanceof CrmFel && orsak.kod === "vidare_till") {
        setFel({ sv: "Ange först vart svaren ska gå, under Namn och svar.", en: "First set where replies go, under Name and replies." });
      } else setFel(orsak instanceof CrmFel ? orsak.text : { sv: "Valet gick inte att spara. Försök igen om en stund.", en: "The choice could not be saved. Try again in a moment." });
      return null;
    } finally {
      setSparar(false);
    }
  }

  return {
    val,
    setVal: (v) => {
      setVal(v);
      setFel(null);
    },
    svar,
    setSvar: (s) => {
      setSvar(s);
      if (svarsfel) setSvarsfel(null);
    },
    behoverSvar,
    svarsfel,
    andrad,
    sparar,
    fel,
    spara
  };
}

export function Mejlval({
  oversikt: o,
  lage,
  skriv,
  etikett,
  efterListan
}: Readonly<{
  oversikt: Mejloversikt;
  lage: Mejlvalslage;
  skriv: Skrivratt;
  /** Radiolistans namn för skärmläsaren. Rubriken står redan i kortet eller i rutan. */
  etikett: string;
  /**
   * Ritas direkt under de tre sätten: på sidan Mejl punkten Koppla inkorg (Sebbe 2026-12-08:
   * knappen ska stå under Egen domän, inte längst ner på sidan). Ett inskickat formulär i
   * guiden stannar här och når aldrig valets formulär: React låter submit bubbla genom portalen.
   */
  efterListan?: ReactNode;
}>) {
  const { text } = useLocale();
  const lagen = useMemo(() => Object.fromEntries(MEJLVAL.map((v) => [v, sattlage(o, v)])) as Record<Val, ReturnType<typeof sattlage>>, [o]);
  const salangeText = salange(o, lage.val);

  return (
    <div className="flex flex-col gap-4">
      <RadioList
        label={etikett}
        isLabelHidden
        value={lage.val}
        onChange={(v) => lage.setVal(v as Val)}
        isDisabled={!skriv.far || lage.sparar}
        disabledMessage={skriv.skal ?? undefined}
        width="100%"
      >
        {MEJLVAL.map((v) => (
          <RadioListItem
            key={v}
            value={v}
            label={text(SATT[v].namn)}
            align="first-line"
            isDisabled={!lagen[v].valbart}
            description={
              <span className="flex flex-col gap-1">
                <span>
                  {text(SATT[v].mening)} {text(SATT[v].tid)}
                </span>
                {v === "inkorg" ? <span>{text(inkorgsrad(o))}</span> : null}
                <span data-satt={v} data-ton={lagen[v].ton} className="inline-flex items-baseline gap-2 text-ink2">
                  <span className="relative top-[-1px]">
                    <Prick ton={PRICK[lagen[v].ton]} />
                  </span>
                  <span className="min-w-0 break-words">{text(lagen[v].text)}</span>
                </span>
              </span>
            }
          />
        ))}
      </RadioList>

      {efterListan ? <div onSubmit={(e) => e.stopPropagation()}>{efterListan}</div> : null}

      {salangeText ? (
        <p data-mejl="salange" className="crm-kallkort rounded-[12px] px-4 py-3 text-[0.875rem] leading-relaxed text-ink2">
          {text(salangeText)}
        </p>
      ) : null}

      {lage.behoverSvar ? (
        <div id="mejl-svarsadress" className="scroll-mt-24">
          <TextInput
            type="email"
            label={text({ sv: "Skicka svaren till", en: "Send replies to" })}
            description={text({
              sv: "Snajp-adressen har ingen egen inkorg. Svaren på era mejl skickas vidare hit tills en inkorg är kopplad.",
              en: "The Snajp address has no mailbox of its own. Replies to your emails are forwarded here until a mailbox is connected."
            })}
            value={lage.svar}
            onChange={lage.setSvar}
            width="100%"
            autoComplete="email"
            placeholder={text({ sv: "namn@bolaget.se", en: "name@company.com" })}
            status={lage.svarsfel ? { type: "error", message: text(lage.svarsfel) } : undefined}
            isRequired
            isDisabled={!skriv.far || lage.sparar}
            disabledMessage={skriv.skal ?? undefined}
          />
        </div>
      ) : null}
    </div>
  );
}
