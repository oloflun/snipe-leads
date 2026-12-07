"use client";

import { ExternalLink } from "lucide-react";
import { Badge } from "@astryxdesign/core/Badge";
import { Icon } from "@astryxdesign/core/Icon";
import { vard } from "@/components/settings/WebbplatsForslag";
import type { Artikel } from "@/lib/crm/foretaget";
import { jamforBelagg, slagnamn, type Belagg } from "@/lib/crm/saljfakta";
import { useLocale } from "@/lib/i18n";

/**
 * Säljfaktans belägg (P7): varje faktum med sitt ordagranna citat ur sidan och
 * länken dit. Används i artikelns panel, i förslagsraden och i jämförelsen
 * mellan ett förslag och artikeln det ändrar. Citatet står i kunskapsbasens
 * källkort (`crm-kallkort`), så att det syns att det är sidans ord och inte
 * modellens.
 */

/** Sidans värd och sökväg i en rad: exempel.test/priser. */
export function kallrad(url: string): string {
  try {
    const u = new URL(url);
    return `${vard(url)}${u.pathname !== "/" ? u.pathname : ""}`;
  } catch {
    return url;
  }
}

/** Länken till sidan faktan står på, i ny flik. */
export function Kallank({ url, prefix = true }: Readonly<{ url: string; prefix?: boolean }>) {
  const { text } = useLocale();
  return (
    <a
      href={url}
      target="_blank"
      rel="noopener noreferrer"
      className="inline-flex max-w-full items-center gap-1 self-start rounded-[4px] text-[0.8125rem] text-ink-muted underline decoration-dotted underline-offset-4 hover:text-ink hover:decoration-solid"
    >
      <span className="truncate">
        {prefix ? text({ sv: "Källa: ", en: "Source: " }) : null}
        {kallrad(url)}
      </span>
      <Icon icon={ExternalLink} size="xsm" color="inherit" />
      <span className="sr-only">{text({ sv: "(öppnas i en ny flik)", en: "(opens in a new tab)" })}</span>
    </a>
  );
}

/** Ett faktum: texten Iris läser, och under den sidans egen mening. En ändring visar den gamla meningen (S7). */
function Faktum({ b, ton, tidigare }: Readonly<{ b: Belagg; ton?: "ny" | "borta" | "andrad"; tidigare?: string }>) {
  const { text } = useLocale();
  return (
    <li className="flex flex-col gap-1.5 py-2.5 first:pt-0 last:pb-0">
      <span className="flex min-w-0 flex-wrap items-start gap-2">
        {ton === "ny" ? (
          <Badge variant="green" label={text({ sv: "Nytt", en: "New" })} />
        ) : ton === "borta" ? (
          <Badge variant="red" label={text({ sv: "Borta", en: "Removed" })} />
        ) : ton === "andrad" ? (
          <Badge variant="yellow" label={text({ sv: "Ändrad", en: "Changed" })} />
        ) : null}
        <span className={`min-w-0 flex-1 text-[0.875rem] leading-6 ${ton === "borta" ? "text-ink-muted line-through" : "text-ink"}`}>{b.text}</span>
      </span>
      {tidigare != null ? (
        <span className="text-[0.8125rem] leading-5 text-ink-muted">
          {text({ sv: "Tidigare: ", en: "Before: " })}
          <del>{tidigare}</del>
        </span>
      ) : null}
      <blockquote className="crm-kallkort rounded-[10px] px-3 py-2 text-[0.8125rem] leading-5 text-ink2">
        <span className="sr-only">{text({ sv: "Citat ur sidan: ", en: "Quote from the page: " })}</span>
        {`”${b.citat}”`}
      </blockquote>
      {b.source_url ? <Kallank url={b.source_url} /> : null}
    </li>
  );
}

/** Beläggen i en lista. */
export function Belagglista({ belagg }: Readonly<{ belagg: readonly Belagg[] }>) {
  return (
    <ul className="flex flex-col divide-y divide-ink/[0.07]">
      {belagg.map((b, i) => (
        <Faktum key={`${i}-${b.citat}`} b={b} />
      ))}
    </ul>
  );
}

/**
 * Ett förslag bredvid artikeln det ändrar (p7.md): jämfört på citaten. Det
 * nya, det omskrivna (med den gamla meningen) och det borttagna står först, det
 * oförändrade sist, så att ändringen syns utan att man läser allt.
 */
export function Jamforelse({ nytt, gammal }: Readonly<{ nytt: readonly Belagg[]; gammal: NonNullable<Pick<Artikel, "title" | "belagg">> }>) {
  const { text } = useLocale();
  const j = jamforBelagg(nytt, gammal.belagg ?? []);
  return (
    <div className="flex flex-col gap-2">
      <p className="text-[0.8125rem] leading-5 text-ink-muted">
        {text({ sv: `Ändrar artikeln ${gammal.title}. Jämfört med den:`, en: `Changes the article ${gammal.title}. Compared with it:` })}
      </p>
      <ul className="flex flex-col divide-y divide-ink/[0.07]">
        {j.nya.map((b, i) => (
          <Faktum key={`n${i}-${b.citat}`} b={b} ton="ny" />
        ))}
        {j.andrade.map(({ nytt: b, gammal: g }, i) => (
          <Faktum key={`a${i}-${b.citat}`} b={b} ton="andrad" tidigare={g.text} />
        ))}
        {j.borta.map((b, i) => (
          <Faktum key={`b${i}-${b.citat}`} b={b} ton="borta" />
        ))}
        {j.oforandrade.map((b, i) => (
          <Faktum key={`o${i}-${b.citat}`} b={b} />
        ))}
      </ul>
    </div>
  );
}

/** Slaget och produkten som märken: "Bevis" och "Mobil växel" (eller Hela företaget). */
export function Saljmarken({ slag, produkt }: Readonly<{ slag: string | null | undefined; produkt: string | null | undefined }>) {
  const { text } = useLocale();
  const namn = slagnamn(slag);
  if (!namn) return null;
  return (
    <>
      <Badge variant="neutral" label={text(namn)} />
      <Badge variant="neutral" label={produkt ?? text({ sv: "Hela företaget", en: "The whole company" })} />
    </>
  );
}
