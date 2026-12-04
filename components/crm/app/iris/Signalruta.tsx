"use client";

import { useEffect, useState } from "react";
import { Dialog, DialogHeader } from "@astryxdesign/core/Dialog";
import { Layout, LayoutContent } from "@astryxdesign/core/Layout";
import { Skeleton } from "@astryxdesign/core/Skeleton";
import { irisAnrop } from "@/lib/crm/iris/anrop";
import type { Lead, LeadSvar } from "@/lib/crm/iris/lead";
import { useLocale } from "@/lib/i18n";

/**
 * Hela signalen för ett lead (Sebbes beställning 2026-12-04): listans kolumn Signal visar en
 * avklippt mening, och ett tryck på den öppnar den här rutan med hela texten. Rutan stängs med
 * krysset, med Escape eller med ett tryck utanför (`purpose="info"`).
 *
 * Listläget bär bara motiveringens första mening (listvy.listrad), så hela texten hämtas ur
 * leadets egen post när rutan öppnas. Radens mening står där direkt och byts mot hela texten när
 * den kommit: rutan är aldrig tom. Bara motiveringen och skälen visas, aldrig webbplatsbedömningen
 * (den är hemlig för de flesta kunder och hör hemma i panelen, där svaret avgör om den syns).
 */
export function Signalruta({
  lead,
  rad,
  skalForst,
  stang
}: Readonly<{
  /** Leadet vars signal visas. Null: rutan är stängd. */
  lead: Lead | null;
  /** Meningen som stod i raden: visas tills hela texten är hämtad, och om den inte går att hämta. */
  rad: string | null;
  /** Bortvalda och Arkiverade: skälen till att bolaget valdes bort står före motiveringen. */
  skalForst: boolean;
  stang: () => void;
}>) {
  const { text } = useLocale();
  const id = lead?.id ?? null;
  const pafylld = Boolean(lead?.pafylld);
  const [hel, setHel] = useState<{ id: string; motivering: string | null; skal: string[] } | null>(null);
  const [hamtar, setHamtar] = useState(false);
  const [fel, setFel] = useState(false);

  useEffect(() => {
    if (!id) return;
    let aktuell = true;
    setHamtar(true);
    setFel(false);
    irisAnrop<LeadSvar>(`/leads/prospects/${encodeURIComponent(id)}`)
      .then((svar) => {
        if (!aktuell) return;
        const p = svar?.prospect;
        setHel({ id, motivering: p?.motivering?.trim() || null, skal: (p?.disqualifiers ?? []).map((s) => String(s).trim()).filter(Boolean) });
      })
      .catch(() => {
        if (aktuell) setFel(true);
      })
      .finally(() => {
        if (aktuell) setHamtar(false);
      });
    return () => {
      aktuell = false;
    };
  }, [id]);

  const post = hel && hel.id === id ? hel : null;
  // Skälen visas där de förklarar raden: alltid under Bortvalda och Arkiverade, annars bara utan motivering.
  const skal = post && (skalForst || !post.motivering) ? post.skal : [];
  const stycken = (post?.motivering ?? "").split(/\n{2,}/).map((s) => s.trim()).filter(Boolean);
  const namn = lead?.company_name || text({ sv: "Namnlöst bolag", en: "Unnamed company" });

  const skalruta = skal.length ? (
    <section className="flex flex-col gap-1.5">
      <h3 className="text-[0.8125rem] font-medium text-ink-muted">{text({ sv: "Varför bortvald", en: "Why ruled out" })}</h3>
      <ul className="flex flex-col gap-1.5">
        {skal.map((s) => (
          <li key={s} className="border-l-2 border-danger pl-3 text-[0.9375rem] leading-7 text-ink">
            {s}
          </li>
        ))}
      </ul>
    </section>
  ) : null;

  return (
    <Dialog isOpen={lead != null} onOpenChange={(o) => !o && stang()} purpose="info" width={560}>
      <Layout
        header={<DialogHeader title={namn} subtitle={text({ sv: "Signal", en: "Signal" })} onOpenChange={(o) => !o && stang()} />}
        content={
          <LayoutContent>
            <div className="flex flex-col gap-4 pb-2" aria-busy={hamtar}>
              {pafylld && rad ? <p className="crm-kallkort rounded-[16px] p-3 text-[0.875rem] text-ink2">{rad}</p> : null}
              {skalForst ? skalruta : null}
              {post ? (
                stycken.length ? (
                  <div className="flex flex-col gap-3">
                    {stycken.map((s) => (
                      <p key={s} className="max-w-[65ch] whitespace-pre-line text-[0.9375rem] leading-7 text-ink">
                        {s}
                      </p>
                    ))}
                  </div>
                ) : skal.length || pafylld ? null : (
                  <p className="text-[0.9375rem] leading-7 text-ink">{rad}</p>
                )
              ) : (
                <>
                  {pafylld ? null : <p className="max-w-[65ch] text-[0.9375rem] leading-7 text-ink">{rad}</p>}
                  {hamtar ? (
                    <div className="flex flex-col gap-2" role="status" aria-label={text({ sv: "Hämtar hela texten", en: "Loading the full text" })}>
                      <Skeleton width="92%" height={10} radius="rounded" />
                      <Skeleton width="78%" height={10} radius="rounded" index={1} />
                    </div>
                  ) : null}
                </>
              )}
              {skalForst ? null : skalruta}
              <div role="status">
                {fel ? <p className="text-[0.8125rem] text-ink-muted">{text({ sv: "Resten av texten gick inte att hämta just nu. Stäng rutan och försök igen.", en: "The rest of the text could not be loaded right now. Close the box and try again." })}</p> : null}
              </div>
            </div>
          </LayoutContent>
        }
      />
    </Dialog>
  );
}
