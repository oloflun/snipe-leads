"use client";

/**
 * Det översikterna delar (den totala, Leads och Support): hämtning per källa,
 * så att en källa som faller bara tömmer sitt kort, och raderna i korten.
 */

import { useCallback, useEffect, useRef, useState } from "react";
import NextLink from "next/link";
import { ArrowRight } from "lucide-react";
import { Button } from "@astryxdesign/core/Button";
import { Icon } from "@astryxdesign/core/Icon";
import { Skeleton } from "@astryxdesign/core/Skeleton";
import { Timestamp } from "@astryxdesign/core/Timestamp";
import { Prick, type Ton } from "@/components/crm/app/kit";
import { useLocale } from "@/lib/i18n";

/**
 * Ett svar ur en källa. `null` som funktion: källan hämtas inte (produkten
 * saknas). `fel` är satt när hämtningen föll; `data` står kvar från förra gången.
 */
export function useSvar<T>(hamta: (() => Promise<T>) | null): { data: T | null; fel: unknown; laddar: boolean; igen: () => void } {
  const [data, setData] = useState<T | null>(null);
  const [fel, setFel] = useState<unknown>(null);
  const [laddar, setLaddar] = useState(hamta != null);
  const ref = useRef(hamta);
  ref.current = hamta;
  const aktiv = hamta != null;
  const kor = useCallback(() => {
    const f = ref.current;
    if (!f) return;
    setLaddar(true);
    f()
      .then((d) => {
        setData(d);
        setFel(null);
      })
      .catch((e) => setFel(e))
      .finally(() => setLaddar(false));
  }, []);
  useEffect(() => {
    if (aktiv) kor();
    else setLaddar(false);
  }, [aktiv, kor]);
  return { data, fel, laddar, igen: kor };
}

/** Talet i användarens språk. */
export function useTal() {
  const { locale } = useLocale();
  return useCallback((n: number) => n.toLocaleString(locale === "sv" ? "sv-SE" : "en-GB"), [locale]);
}

/** Förändringen mot förra perioden i hela procent, eller null när förra perioden var tom. */
export function forandring(nu: number | null | undefined, forr: number | null | undefined): number | null {
  if (nu == null || forr == null || forr === 0) return null;
  return Math.round(((nu - forr) / forr) * 100);
}

/** Rader i listans form medan ett kort hämtar. */
export function Radskelett({ antal = 5 }: Readonly<{ antal?: number }>) {
  return (
    <div className="flex flex-col gap-4 py-1" aria-hidden>
      {Array.from({ length: antal }, (_, i) => (
        <div key={i} className="flex items-center gap-3">
          <Skeleton width={20} height={20} radius={1} index={i} />
          <Skeleton width={`${40 + ((i * 13) % 30)}%`} height={10} radius="rounded" index={i} />
          <span className="ml-auto">
            <Skeleton width={56} height={10} radius="rounded" index={i} />
          </span>
        </div>
      ))}
    </div>
  );
}

/**
 * En rad i ett kort: prick eller ikon, rubrik, en dämpad rad under och tiden
 * till höger. Hela raden är en länk dit raden kommer ifrån. Utan `href` står
 * raden som text: den publika demon (/demo) länkar inte till den riktiga arbetsytan.
 */
export function Kortrad({
  href,
  rubrik,
  under,
  tid,
  ton,
  pulserar = false,
  start,
  slut
}: Readonly<{
  href?: string;
  rubrik: string;
  under?: React.ReactNode;
  tid?: string | null;
  ton?: Ton | "fara" | null;
  pulserar?: boolean;
  start?: React.ReactNode;
  slut?: React.ReactNode;
}>) {
  const innehall = (
    <>
        {start ?? (ton !== undefined ? <Prick ton={ton} pulserar={pulserar} /> : null)}
        <span className="flex min-w-0 flex-1 flex-col">
          <span className="truncate text-[0.875rem] font-semibold text-ink">{rubrik}</span>
          {under ? <span className="line-clamp-2 text-[0.8125rem] text-ink-muted">{under}</span> : null}
          {/* På telefon står tiden under texten, så att texten får hela bredden. */}
          {!slut && tid ? (
            <span className="text-[0.75rem] text-ink-muted sm:hidden">
              <Timestamp value={tid} format="relative" />
            </span>
          ) : null}
        </span>
        {slut ??
          (tid ? (
            <span className="hidden shrink-0 whitespace-nowrap text-right sm:inline">
              <Timestamp value={tid} format="relative" />
            </span>
          ) : null)}
    </>
  );
  return (
    <li>
      {href ? (
        <NextLink href={href} className="crm-synkrad flex min-h-11 items-center gap-3 rounded-[10px] px-2 py-2 no-underline">
          {innehall}
        </NextLink>
      ) : (
        <div className="flex min-h-11 items-center gap-3 px-2 py-2">{innehall}</div>
      )}
    </li>
  );
}

/** Kortets länk uppe till höger: ett spöke med pil. */
export function Kortlank({ label, href }: Readonly<{ label: string; href: string }>) {
  return <Button variant="ghost" size="sm" label={label} endContent={<Icon icon={ArrowRight} size="sm" />} href={href} />;
}

/** Ett kort vars källa föll: en mening och Försök igen, i kortets egen yta. */
export function Kortfel({ igen }: Readonly<{ igen: () => void }>) {
  const { text } = useLocale();
  return (
    <div className="flex flex-col items-start gap-3 py-2">
      <p className="text-[0.875rem] text-ink-muted">{text({ sv: "Det gick inte att hämta det här just nu.", en: "This could not be loaded right now." })}</p>
      <Button size="sm" variant="secondary" label={text({ sv: "Försök igen", en: "Try again" })} onClick={igen} />
    </div>
  );
}
