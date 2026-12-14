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

/** Textlänken bredvid menyn i samma sidhuvud. */
export function TillStartsidan() {
  const { text } = useLocale();
  return (
    <Link href="/" className="focus-ring rounded-input px-3 py-2 text-sm text-ink-muted hover:text-ink">
      {text(TILL_STARTSIDAN)}
    </Link>
  );
}
