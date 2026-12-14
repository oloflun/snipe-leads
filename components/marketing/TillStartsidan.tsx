"use client";

import Link from "next/link";
import { Logo } from "@/components/Logo";
import { useLocale } from "@/lib/i18n";

const TILL_STARTSIDAN = { sv: "Till startsidan", en: "To the start page" };

/** Loggan i innehållssidornas sidhuvud, som leder hem. */
export function LoggaHem() {
  const { text } = useLocale();
  return (
    <Link href="/" className="focus-ring" aria-label={text(TILL_STARTSIDAN)}>
      <Logo />
    </Link>
  );
}

/**
 * Textlänken i samma sidhuvud. Luften runt den passar bredvid menyn; de juridiska
 * sidorna har ingen meny och skickar `luft=""`.
 */
export function TillStartsidan({ luft = "rounded-input px-3 py-2" }: Readonly<{ luft?: string }>) {
  const { text } = useLocale();
  return (
    <Link href="/" className={`focus-ring ${luft} text-sm text-ink-muted hover:text-ink`}>
      {text(TILL_STARTSIDAN)}
    </Link>
  );
}
