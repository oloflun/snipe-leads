"use client";

/**
 * NYTT MÖNSTER (steg 5.15, AD-075): källmatrisen, varje underlag mot varje steg. En cell
 * säger var underlaget läses (S systemposition, A användarmeddelandet) och hur många
 * tecken. En rad i fara är ett ifyllt underlag som inte når något steg; en cell i fara
 * är ett steg som kräver ett underlag som är tomt. Ett klick på en cell väljer steget i
 * kartan och markerar lagret i stapeln. Matrisen rullar i sidled, med underlagen fasta
 * till vänster.
 */
import { Badge } from "@astryxdesign/core/Badge";
import { ordEller } from "@/components/crm/app/admin/kunder/insynsord";
import type { Insyn } from "@/lib/data/admin";
import { useLocale } from "@/lib/i18n";

export function Kallmatris({ matris, onValj }: Readonly<{ matris: Insyn["matris"]; onValj: (steg: string, hash: string | null) => void }>) {
  const { text, locale } = useLocale();
  const tal = (n: number) => n.toLocaleString(locale === "sv" ? "sv-SE" : "en-GB");
  const pos = (p: "system" | "user") => (p === "system" ? text({ sv: "S", en: "S" }) : text({ sv: "A", en: "U" }));
  const tomt = text({ sv: "tomt", en: "empty" });
  const saknasText = text({ sv: "Steget kräver underlaget, som är tomt", en: "The step requires this input, which is empty" });

  return (
    <div className="flex flex-col gap-2">
      <div className="overflow-x-auto rounded-[12px] border border-ink/[0.08]">
        <table aria-label={text({ sv: "Underlag mot steg", en: "Inputs against steps" })} className="border-collapse text-[0.8125rem]">
          <thead>
            <tr className="border-b border-ink/[0.08] text-left">
              <th scope="col" className="sticky left-0 z-10 min-w-[12rem] bg-paper px-3 py-2 font-semibold text-ink-muted">
                {text({ sv: "Underlag", en: "Input" })}
              </th>
              {matris.kolumner.map((k) => (
                <th key={k.id} scope="col" className="min-w-[6.5rem] px-2 py-2 align-bottom font-normal">
                  <span className="block font-mono text-[0.75rem] text-ink-muted">{k.id}</span>
                  <span className="block break-all font-mono text-[0.75rem] text-ink">{k.skill}</span>
                </th>
              ))}
            </tr>
          </thead>
          <tbody>
            {matris.rader.map((rad) => (
              <tr key={rad.id} className="border-b border-ink/[0.06] last:border-b-0" style={rad.dott ? { backgroundColor: "oklch(var(--danger) / 0.06)" } : undefined}>
                <th scope="row" className="sticky left-0 z-10 bg-paper px-3 py-2 text-left align-top font-normal">
                  <span className="block font-semibold text-ink">{ordEller(`underlag_${rad.id}`, text, rad.id)}</span>
                  <span className="block tabular-nums text-ink-muted">{rad.tecken ? tal(rad.tecken) : tomt}</span>
                  {rad.dott ? (
                    <span className="mt-1 block">
                      <Badge variant="red" label={text({ sv: "Ifyllt men når inget steg", en: "Filled in but reaches no step" })} />
                    </span>
                  ) : rad.okant ? (
                    <span className="mt-1 block text-ink-muted">{text({ sv: "Okänt tills en körning finns", en: "Unknown until a run exists" })}</span>
                  ) : null}
                </th>
                {matris.kolumner.map((k) => {
                  const cell = rad.celler[k.id];
                  const saknas = rad.saknas_i.includes(k.id);
                  if (!cell && !saknas) {
                    return (
                      <td key={k.id} className="px-2 py-2 align-top text-ink-muted">
                        <span aria-hidden>·</span>
                      </td>
                    );
                  }
                  return (
                    <td key={k.id} className="px-1.5 py-1.5 align-top" style={saknas ? { backgroundColor: "oklch(var(--danger) / 0.1)" } : undefined}>
                      <button
                        type="button"
                        onClick={() => onValj(k.id, cell?.hash ?? null)}
                        title={saknas ? saknasText : undefined}
                        className="inline-flex min-h-8 items-center gap-1 rounded-[8px] px-1.5 text-left tabular-nums text-ink hover:bg-ink/[0.05] focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ochre"
                      >
                        {cell ? (
                          <>
                            <span className="font-semibold">{pos(cell.position)}</span>
                            <span>{tal(cell.tecken)}</span>
                          </>
                        ) : (
                          <span className="font-semibold">{tomt}</span>
                        )}
                        {saknas ? <span className="sr-only">{saknasText}</span> : null}
                      </button>
                    </td>
                  );
                })}
              </tr>
            ))}
          </tbody>
        </table>
      </div>
      <p className="text-[0.8125rem] text-ink-muted">{text({ sv: "S = systemposition, A = användarmeddelandet, talet = tecken.", en: "S = system position, U = user message, the number = characters." })}</p>
    </div>
  );
}
