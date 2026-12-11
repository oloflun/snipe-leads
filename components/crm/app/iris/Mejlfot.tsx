"use client";

import { fotrader } from "@/lib/crm/iris/mejl";
import { useLocale } from "@/lib/i18n";

/**
 * Den lagstadgade foten så som mottagaren ser den i mejlet: finstilt och grå,
 * med länktext i stället för nakna adresser (backendens signatur._fot_html, via
 * `fotrader`). En komponent för varje yta som visar ett mejl: utkasten,
 * konversationen, dagens granskningskö och signaturens förhandsvisning. Förut
 * visade ytorna fotens textdel rakt av, med "Klicka här: https://…", fast
 * rubriken sa "så som mottagaren ser det" (Buddy 2026-12-11).
 *
 * Avregistreringslänken bär leadets kod. Den ser ut som länken i mejlet men
 * går inte att följa här: ett klick i en förhandsvisning hade avregistrerat leadet.
 */
export function Mejlfot({ fot, className = "" }: Readonly<{ fot: string | null | undefined; className?: string }>) {
  const { text } = useLocale();
  const rader = fotrader(fot);
  if (rader.length === 0) return null;
  return (
    <p data-mejlfot className={`break-words font-[Arial,Helvetica,sans-serif] text-[11px] leading-[1.5] text-ink-muted ${className}`}>
      {rader.map((rad, i) => (
        <span key={i} className="block">
          {rad.href && rad.avregistrering ? (
            <span
              className="underline"
              title={text({ sv: "Avregistreringslänken. Den går inte att följa i en förhandsvisning.", en: "The unsubscribe link. It cannot be followed in a preview." })}
            >
              {rad.text}
            </span>
          ) : rad.href ? (
            <a href={rad.href} target="_blank" rel="noreferrer" className="text-inherit underline">
              {rad.text}
            </a>
          ) : (
            rad.text
          )}
        </span>
      ))}
    </p>
  );
}
