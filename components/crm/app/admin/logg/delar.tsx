"use client";

/** Det loggens vyer delar (steg 5.16): typnamnen, dagetiketterna och de liggande staplarna. */

import NextLink from "next/link";
import { KORNINGSTYPNAMN } from "@/lib/admin/korningstyper";
import { ADMIN } from "@/lib/admin/sprak";
import { useLocale, type Localized } from "@/lib/i18n";

/** Agenttypens namn: produktens (Iris, Kundtjänst, Kvitton), annars koden själv. */
export function typnamn(agentType: string): Localized {
  const nyckel = KORNINGSTYPNAMN.get(agentType);
  return nyckel ? ADMIN[nyckel] : { sv: agentType, en: agentType };
}

/** Okänd typ: koden står i kodstil, så att ingen ny typ döljs bakom ett påhittat namn. */
export function Typ({ agentType }: Readonly<{ agentType: string }>) {
  const { text } = useLocale();
  return KORNINGSTYPNAMN.has(agentType) ? <span className="truncate text-[0.875rem] text-ink2">{text(typnamn(agentType))}</span> : <code className="crm-kod truncate">{agentType}</code>;
}

/**
 * Tiden i en tabell: den råa UTC-tiden (AD-083) i två rader, datumet och klockslaget
 * under, så att den aldrig kapas i en smal kolumn.
 */
export function Tvaradstid({ iso }: Readonly<{ iso: string }>) {
  return (
    <span className="flex flex-col leading-tight tabular-nums">
      <span className="text-[0.875rem] text-ink2">{iso.slice(0, 10)}</span>
      <span className="text-[0.8125rem] text-ink-muted">{iso.slice(11, 16)}</span>
    </span>
  );
}

/** En dag (`ÅÅÅÅ-MM-DD`) som "3 nov." eller "3 Nov". */
export function useDagEtikett() {
  const { locale } = useLocale();
  const format = new Intl.DateTimeFormat(locale === "en" ? "en-GB" : "sv-SE", { day: "numeric", month: "short" });
  return (dag: string) => format.format(new Date(`${dag}T12:00:00Z`));
}

/** Fönstret i en mening: "120 händelser, 3 nov.–14 nov." */
export function useSpann() {
  const dag = useDagEtikett();
  return (forsta: string | null, sista: string | null) => (forsta && sista ? `${dag(forsta.slice(0, 10))}–${dag(sista.slice(0, 10))}` : "");
}

/**
 * Liggande staplar med rundade ändar, som Admin-översiktens topplistor: namnet och
 * värdet på en rad, stapeln under och en dämpad rad under den. Raden är en länk när
 * den har `href`.
 */
export function Staplar({
  rader,
  farg
}: Readonly<{ rader: { id: string; namn: string; varde: number; visning: string; under?: string; href?: string; farg?: string }[]; farg: string }>) {
  const storst = Math.max(1, ...rader.map((r) => r.varde));
  return (
    <ul className="flex flex-col gap-3.5">
      {rader.map((r) => (
        <li key={r.id} className="flex flex-col gap-1.5">
          <span className="flex min-w-0 items-center gap-3">
            {r.href ? (
              <NextLink href={r.href} className="crm-synkrad min-w-0 flex-1 truncate rounded-[6px] text-[0.875rem] font-semibold text-ink no-underline">
                {r.namn}
              </NextLink>
            ) : (
              <span className="min-w-0 flex-1 truncate text-[0.875rem] font-semibold text-ink">{r.namn}</span>
            )}
            <span className="shrink-0 text-[0.875rem] font-semibold tabular-nums text-ink">{r.visning}</span>
          </span>
          <span className="h-2 overflow-hidden rounded-full bg-ink/[0.06]" aria-hidden>
            <span className="block h-full rounded-full" style={{ width: `${Math.max(r.varde > 0 ? 4 : 0, (r.varde / storst) * 100)}%`, backgroundColor: r.farg ?? farg }} />
          </span>
          {r.under ? <span className="truncate text-[0.8125rem] text-ink-muted">{r.under}</span> : null}
        </li>
      ))}
    </ul>
  );
}
