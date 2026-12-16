"use client";

import { useLocale, type Localized } from "@/lib/i18n";

/**
 * Personens egna ord under namn och titel på /vart-team: brödtextens typsnitt,
 * grad och färg (Sebbe 2026-12-14), men kursivt och
 * med talstreck i stället för citattecken. Strecket hänger utanför texten så
 * att raderna linjerar med varandra.
 */
export function TeamCitat({ citat }: Readonly<{ citat: Localized }>) {
  const { text } = useLocale();
  return (
    <blockquote className="mt-3 flex gap-2 text-[0.9375rem] italic leading-[1.65] text-ink-muted">
      <span aria-hidden>–</span>
      <p>{text(citat)}</p>
    </blockquote>
  );
}
