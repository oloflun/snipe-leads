"use client";

/**
 * NYTT MÖNSTER (steg 5.15, AD-071): flödeskartan. Varje playbook är en bana, med stegen
 * i körordning och kodgrindarna som egna noder mellan dem. Återanvänd den för allt som
 * är "en kedja av steg där vissa är kod och vissa är modell" (en körnings spår, en
 * kampanjs steg).
 *
 * - Noden är en knapp (radie 12, 176 px): etikett (Steg N eller Kodgrind), namnet, och
 *   under det laddningen eller villkoret. En grind står på den tvättade ytan med streckad
 *   kant, ett steg på bladet.
 * - Med en vald körning bär noden utfallet både som färg (kant och prick, ritad i SVG ur
 *   tokens: mossa kördes eller släppt, fara fälld eller stoppad, streckad grå hoppades
 *   över eller nåddes inte) och som text, så att färgen aldrig är ensam bärare.
 * - Den valda noden har ockrans ring, som fokus i resten av appen.
 * - Pilarna mellan noderna är SVG i tokens. En lång bana bryts till flera rader, och pilen
 *   följer med till nästa rad, så att ingen nod skärs av i kortets kant.
 */
import { insynsord, ordEller } from "@/components/crm/app/admin/kunder/insynsord";
import type { Utfall } from "@/lib/crm/adminkunder";
import type { InsynBana, InsynGrind, InsynSteg } from "@/lib/data/admin";
import { useLocale } from "@/lib/i18n";

/** Utfallets färg som token, för kanten och pricken. */
export const UTFALLSFARG: Record<Utfall, string> = {
  kord: "oklch(var(--moss))",
  slappt: "oklch(var(--moss))",
  falld: "oklch(var(--danger))",
  stoppad: "oklch(var(--danger))",
  hoppad: "oklch(var(--ink) / 0.3)",
  ej_nadd: "oklch(var(--ink) / 0.2)",
  okant: "oklch(var(--ink) / 0.4)"
};

const STRECKAD: ReadonlySet<Utfall> = new Set(["hoppad", "ej_nadd"]);

function Pil() {
  return (
    <svg aria-hidden width="28" height="12" viewBox="0 0 28 12" className="shrink-0">
      <line x1="2" y1="6" x2="22" y2="6" stroke="oklch(var(--ink) / 0.28)" strokeWidth="1.5" strokeLinecap="round" />
      <path d="M20 2.5 L25 6 L20 9.5" fill="none" stroke="oklch(var(--ink) / 0.28)" strokeWidth="1.5" strokeLinecap="round" strokeLinejoin="round" />
    </svg>
  );
}

function Nod({ nod, vald, utfall, onValj }: Readonly<{ nod: InsynSteg | InsynGrind; vald: boolean; utfall?: Utfall; onValj: (id: string) => void }>) {
  const { text } = useLocale();
  const grind = nod.typ === "grind";
  const nummer = Number(nod.id.split(":")[1]);
  const nr = Number.isFinite(nummer) ? nummer + 1 : null;
  const etikett = grind
    ? text({ sv: "Kodgrind", en: "Code gate" })
    : nr == null
      ? text({ sv: "Steg", en: "Step" })
      : text({ sv: `Steg ${nr}`, en: `Step ${nr}` });
  const namn = grind ? ordEller(`grind_${nod.grind}`, text, nod.grind) : nod.skill;
  const kant = utfall ? UTFALLSFARG[utfall] : grind ? "oklch(var(--ink) / 0.25)" : "oklch(var(--ink) / 0.14)";
  const streckad = grind ? !utfall || STRECKAD.has(utfall) : utfall ? STRECKAD.has(utfall) : false;
  const utfallsord = utfall ? insynsord(`utfall_${utfall}`) : null;
  return (
    <button
      type="button"
      onClick={() => onValj(nod.id)}
      aria-pressed={vald}
      title={grind ? nod.kod : undefined}
      className={[
        "flex min-h-[5rem] w-44 shrink-0 flex-col items-start justify-between gap-1 rounded-[12px] border-2 px-3 py-2 text-left transition-colors hover:bg-ink/[0.04] focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ochre",
        grind ? "bg-paper2" : "bg-paper",
        streckad ? "border-dashed" : "border-solid",
        vald ? "ring-2 ring-ochre ring-offset-2 ring-offset-paper" : ""
      ].join(" ")}
      style={{ borderColor: kant }}
    >
      <span className="text-[0.75rem] text-ink-muted">{etikett}</span>
      <span className={grind ? "min-w-0 break-words text-[0.8125rem] font-semibold text-ink" : "min-w-0 break-all font-mono text-[0.8125rem] font-semibold text-ink"}>{namn}</span>
      {!grind ? (
        <span className="text-[0.75rem] text-ink-muted">
          {nod.laddning === "hel" ? text({ sv: "hela skillen", en: "whole skill" }) : text({ sv: "skopa", en: "scope" })}
          {nod.villkor ? text({ sv: " · villkor", en: " · condition" }) : ""}
        </span>
      ) : null}
      {utfall ? (
        <span className="flex items-center gap-1.5 text-[0.75rem] font-semibold text-ink2">
          <svg aria-hidden width="8" height="8" viewBox="0 0 8 8">
            <circle cx="4" cy="4" r="3.5" fill={UTFALLSFARG[utfall]} />
          </svg>
          {utfallsord ? text(utfallsord) : utfall}
        </span>
      ) : null}
    </button>
  );
}

export function Flodeskarta({ banor, vald, utfall, onValj }: Readonly<{ banor: InsynBana[]; vald: string | null; utfall: Record<string, Utfall>; onValj: (id: string) => void }>) {
  const { text } = useLocale();
  return (
    <div role="group" aria-label={text({ sv: "Flödeskarta, banor och steg i körordning", en: "Flow map, lanes and steps in run order" })} className="flex flex-col gap-5">
      {banor.map((bana) => {
        const namn = ordEller(`bana_${bana.id}`, text);
        const villkor = bana.villkor ? insynsord(`banaVillkor_${bana.villkor}`) : null;
        return (
          <section key={bana.id} aria-label={namn} className="min-w-0">
            <div className="flex flex-wrap items-baseline gap-x-3 gap-y-0.5">
              <h3 className="text-[0.875rem] font-semibold text-ink">{namn}</h3>
              {bana.villkor ? <p className="text-[0.8125rem] text-ink-muted">{villkor ? text(villkor) : bana.villkor}</p> : null}
            </div>
            <ol className="mt-2 flex flex-wrap items-center gap-y-3">
              {/* Pilen står i samma rad-element som noden efter den, så att den följer med när banan bryts. */}
              {bana.noder.map((nod, i) => (
                <li key={nod.id} className="flex shrink-0 items-center">
                  {i > 0 ? (
                    <span aria-hidden className="flex items-center px-0.5">
                      <Pil />
                    </span>
                  ) : null}
                  <Nod nod={nod} vald={vald === nod.id} utfall={utfall[nod.id]} onValj={onValj} />
                </li>
              ))}
            </ol>
          </section>
        );
      })}
    </div>
  );
}
