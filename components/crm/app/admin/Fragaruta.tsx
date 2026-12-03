"use client";

/**
 * NYTT MÖNSTER (steg 5.14, AD-026): en frågeruta med regelbaserat svar. Ett kort i
 * översiktens rutnät (`Panelkort`) där man ställer en fråga om det som står på sidan
 * och får ett svar som räknas i webbläsaren ur samma data som korten visar. Ingen
 * språkmodell, inget nätverksanrop, och därmed inget svar som kan säga emot skärmen.
 *
 * Förslagen står som knappar innan något frågats; efter varje svar står svarets
 * följdfrågor där. Samtalet lever bara i komponenten. Svaren sägs upp i en region som
 * finns hela tiden (`aria-live`). Återanvänd den för varje "fråga om siffrorna":
 * `svara` är regeln, `forslag` de första frågorna.
 */

import { useState } from "react";
import { Button } from "@astryxdesign/core/Button";
import { TextInput } from "@astryxdesign/core/TextInput";
import { Panelkort } from "@/components/crm/app/kit";
import { useLocale } from "@/lib/i18n";

/** Ett svar: texten och de följdfrågor som passar efter det. */
export type Fragesvar = { text: string; foljdfragor?: string[] };

type Tur = { fran: "du" | "svar"; text: string; foljdfragor?: string[] };

export function Fragaruta({
  id,
  titel,
  forslag,
  svara,
  platshallare,
  fot
}: Readonly<{
  id: string;
  titel: string;
  /** Frågorna som står som knappar innan något frågats. */
  forslag: string[];
  /** Regeln: frågan in, svaret ut. Körs i webbläsaren. */
  svara: (fraga: string) => Fragesvar;
  platshallare: string;
  fot?: string;
}>) {
  const { text } = useLocale();
  const [turer, setTurer] = useState<Tur[]>([]);
  const [fraga, setFraga] = useState("");

  function stall(varde: string) {
    const rensad = varde.trim();
    if (!rensad) return;
    const svar = svara(rensad);
    setTurer((f) => [...f, { fran: "du", text: rensad }, { fran: "svar", text: svar.text, foljdfragor: svar.foljdfragor }]);
    setFraga("");
  }

  const knappar = turer.length === 0 ? forslag : (turer.at(-1)?.foljdfragor ?? []);

  return (
    <Panelkort id={id} titel={titel} fot={fot}>
      <div className="flex flex-col">
        <div aria-live="polite" className="flex flex-col gap-3">
          {turer.map((tur, i) => (
            <div key={i} className={tur.fran === "du" ? "flex flex-col items-end" : "flex flex-col items-start"}>
              <span className="text-[0.8125rem] text-ink-muted">{tur.fran === "du" ? text({ sv: "Du", en: "You" }) : text({ sv: "Svaret", en: "The answer" })}</span>
              <p
                className={
                  tur.fran === "du"
                    ? "mt-1 max-w-[52ch] whitespace-pre-line rounded-[12px] bg-ink px-3.5 py-2.5 text-[0.875rem] leading-relaxed text-paper"
                    : "mt-1 max-w-[68ch] whitespace-pre-line rounded-[12px] bg-paper2 px-3.5 py-2.5 text-[0.875rem] leading-relaxed text-ink2"
                }
              >
                {tur.text}
              </p>
            </div>
          ))}
        </div>
        {knappar.length ? (
          <div className={turer.length ? "mt-4 flex flex-wrap gap-2" : "flex flex-wrap gap-2"}>
            {knappar.map((f) => (
              <Button key={f} size="sm" variant="secondary" label={f} onClick={() => stall(f)} />
            ))}
          </div>
        ) : null}
        <div className="mt-4 flex items-end gap-2">
          <div className="min-w-0 flex-1">
            <TextInput
              label={text({ sv: "Din fråga", en: "Your question" })}
              isLabelHidden
              value={fraga}
              onChange={(v) => setFraga(v)}
              onEnter={() => stall(fraga)}
              placeholder={platshallare}
              enterKeyHint="send"
              width="100%"
            />
          </div>
          <Button variant="primary" label={text({ sv: "Fråga", en: "Ask" })} onClick={() => stall(fraga)} isDisabled={!fraga.trim()} />
        </div>
      </div>
    </Panelkort>
  );
}
