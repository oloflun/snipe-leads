"use client";

import { useLocale, type Localized } from "@/lib/i18n";

/**
 * Personens egna ord under namn och titel på /vart-team: kursivt, dämpat och
 * med talstreck i stället för citattecken. Strecket hänger utanför texten så
 * att raderna linjerar med varandra.
 */
export function TeamCitat({ citat }: Readonly<{ citat: Localized }>) {
  const { text } = useLocale();
  return (
    <blockquote className="mt-4 flex gap-2 font-display text-[1.0625rem] italic leading-[1.6] text-ink-muted">
      <span aria-hidden>–</span>
      <p>{text(citat)}</p>
    </blockquote>
  );
}
