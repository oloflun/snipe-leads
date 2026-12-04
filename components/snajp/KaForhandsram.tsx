"use client";

import { X } from "lucide-react";
import { useEffect, useId, useRef, type RefObject } from "react";
import { createPortal } from "react-dom";
import { btnLiten, btnSecondary, meta, rubrikPanel } from "@/components/ui";
import { RAMENS_SANDLADA, besvara, forhandsursprung, kaPa, type Svar } from "@/lib/crm/forhandsram";
import { useLocale } from "@/lib/i18n";
import { cn } from "@/lib/utils";

/** Brytaren och mönstret för förhandsmiljöernas ursprung, inbyggda vid bygget (DEPLOY.md). */
const KA_PA = kaPa(process.env.NEXT_PUBLIC_KA_PA);
const MONSTER = process.env.NEXT_PUBLIC_KA_FORHANDS_MONSTER;

/**
 * Den kodande agentens förhandsvisning för den kund som anmälde (planen 2026-12-04, del L steg L8).
 * Ramen visas bara när brytaren är på och adressen är en förhandsmiljö (`forhandsursprung`). Ärendet
 * syns bara för den som skrev rapporten (backenden filtrerar Mina ärenden på rapportören), så ramen
 * visas för den inloggade kund som äger ärendet och ingen annan.
 *
 * Förhandsvisningen ber ramen om data (`lib/crm/forhandsram.ts`). Den här komponenten gör läsningen
 * med kundens egen session, bara GET mot vitlistan, och svarar bara ramens fönster från dess
 * ursprung. En skrivning får "Sparas inte i förhandsvisningen". Sandlådan saknar rätt att navigera
 * bort, öppna fönster och skicka formulär. Ramen öppnas i den befintliga ytan, aldrig i en ny flik.
 */
export function KaForhandsram({ adress, stang }: Readonly<{ adress: string; stang: () => void }>) {
  const ramRef = useRef<HTMLIFrameElement>(null);
  const appensUrsprung = typeof window === "undefined" ? "" : window.location.origin;
  const ursprung = KA_PA ? forhandsursprung(adress, MONSTER, appensUrsprung) : null;

  useEffect(() => {
    if (!ursprung) return;
    const lyssna = (e: MessageEvent) => {
      void besvara(
        { origin: e.origin, source: e.source, data: e.data },
        {
          fonster: ramRef.current?.contentWindow ?? null,
          ursprung,
          appensUrsprung: window.location.origin,
          las: async (vag) => {
            const svar = await fetch(vag, { method: "GET", credentials: "same-origin", headers: { Accept: "application/json" } });
            return { status: svar.status, kropp: await svar.text() };
          },
          svara: (svar: Svar, malursprung: string) => ramRef.current?.contentWindow?.postMessage(svar, malursprung)
        }
      );
    };
    const tangent = (e: KeyboardEvent) => {
      if (e.key === "Escape") stang();
    };
    window.addEventListener("message", lyssna);
    window.addEventListener("keydown", tangent);
    return () => {
      window.removeEventListener("message", lyssna);
      window.removeEventListener("keydown", tangent);
    };
  }, [ursprung, stang]);

  if (!ursprung || typeof document === "undefined") return null;
  return createPortal(<ForhandsramYta adress={adress} stang={stang} ramRef={ramRef} />, document.body);
}

/**
 * Ramens yta utan grindar och utan läsningar: rubriken, beskedet, Stäng och den avgränsade ramen.
 * Används av `KaForhandsram` och av förhandsvisningen `/forhandsvisning/forhandsram`, som bara
 * visar hur ramen ser ut.
 */
export function ForhandsramYta({
  adress,
  stang,
  ramRef
}: Readonly<{ adress: string; stang: () => void; ramRef?: RefObject<HTMLIFrameElement | null> }>) {
  const { text } = useLocale();
  const rubrikId = useId();
  return (
    <div role="dialog" aria-modal="true" aria-labelledby={rubrikId} className="fixed inset-0 z-[70] flex flex-col bg-paper">
      <div className="flex items-start gap-3 border-b border-ink/10 px-4 py-3">
        <div className="min-w-0 flex-1">
          <h2 id={rubrikId} className={rubrikPanel}>
            {text({ sv: "Förhandsvisningen av rättningen", en: "The preview of the fix" })}
          </h2>
          <p className={cn(meta, "mt-0.5")}>
            {text({
              sv: "Bara du ser den, med dina egna uppgifter. Det du ändrar här sparas inte.",
              en: "Only you see it, with your own data. Changes you make here are not saved."
            })}
          </p>
        </div>
        <button type="button" onClick={stang} className={cn(btnSecondary, btnLiten)}>
          <X className="h-3.5 w-3.5" aria-hidden />
          {text({ sv: "Stäng", en: "Close" })}
        </button>
      </div>
      <iframe
        ref={ramRef}
        src={adress}
        title={text({ sv: "Förhandsvisningen av rättningen", en: "The preview of the fix" })}
        sandbox={RAMENS_SANDLADA}
        referrerPolicy="no-referrer"
        allow=""
        className="min-h-0 w-full flex-1 border-0"
      />
    </div>
  );
}

/** Ska ärendet visa ramen i stället för länken till testversionen? */
export function visarForhandsram(adress: string | null | undefined): boolean {
  if (!KA_PA || !adress || typeof window === "undefined") return false;
  return forhandsursprung(adress, MONSTER, window.location.origin) !== null;
}
