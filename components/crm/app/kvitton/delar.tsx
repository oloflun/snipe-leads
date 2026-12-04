"use client";

import { ChevronRight, Info, LifeBuoy, Receipt, ShieldCheck } from "lucide-react";
import { Badge } from "@astryxdesign/core/Badge";
import { Button } from "@astryxdesign/core/Button";
import { EmptyState } from "@astryxdesign/core/EmptyState";
import { Icon } from "@astryxdesign/core/Icon";
import { Prick } from "@/components/crm/app/kit";
import { Sida } from "@/components/crm/app/Sida";
import { useDashboard } from "@/components/dashboard/DashboardContext";
import { KONTAKT_MEJL } from "@/components/marketing/copy";
import { FLAGGOR, STATUS, kandaFlaggor, statusAv, type Kvitto } from "@/lib/crm/kvitton";
import { useLocale } from "@/lib/i18n";
import { adress } from "@/lib/crm/adress";

/**
 * Kvittons delar (steg 5.13), delade av översikten, listan, panelen och assistenten:
 * statusmärket, flaggorna, förbehållet med felanmälan, integritetsnotisen och grinden
 * för en arbetsyta utan produkten.
 */

/** Statusen som helt rundad etikett med prick: det skarpaste skälet, ett märke per rad (KV-33). */
export function Kvittostatus({ kvitto }: Readonly<{ kvitto: Pick<Kvitto, "status" | "granskningsstatus"> }>) {
  const { text } = useLocale();
  const s = STATUS[statusAv(kvitto)];
  return <Badge variant={s.badge} label={text(s.namn)} icon={<Prick ton={s.prick} />} />;
}

/** Granskningens flaggor som små lugna piller (KV-34). Okända flaggor visas inte. */
export function Flaggrad({ flaggor }: Readonly<{ flaggor?: string[] | null }>) {
  const { text } = useLocale();
  const kanda = kandaFlaggor(flaggor);
  if (kanda.length === 0) return null;
  return (
    <ul aria-label={text({ sv: "Flaggor", en: "Flags" })} className="flex flex-wrap gap-1.5">
      {kanda.map((f) => (
        <li key={f} className="inline-flex h-6 items-center rounded-full border border-ink/[0.12] bg-paper px-2.5 text-[0.75rem] text-ink2">
          {text(FLAGGOR[f])}
        </li>
      ))}
    </ul>
  );
}

/** Flaggorna som en mening, för en rad som bara har plats för en rad text. */
export function useFlaggtext() {
  const { text } = useLocale();
  return (flaggor?: string[] | null) => kandaFlaggor(flaggor).map((f) => text(FLAGGOR[f])).join(" · ");
}

/** Felanmälans mejl (KV-13), med underlaget när det finns, så att Snajp vet vilket det gäller. */
export function useFelanmalan() {
  const { text } = useLocale();
  return (kvitto?: Pick<Kvitto, "datum" | "motpart" | "filnamn" | "id"> | null) => {
    const amne = text({ sv: "Snajp Kvittohanteraren, felanmälan", en: "Snajp Receipts: error report" });
    const vilket = kvitto ? `${kvitto.motpart || kvitto.filnamn || "-"}, ${kvitto.datum ?? "-"} (${kvitto.id})` : "";
    const brod = text({
      sv: `Beskriv gärna kort:\n\n1. Vilket kvitto eller vilken period gäller det?${vilket ? ` ${vilket}` : ""}\n2. Vad blev fel?\n3. Vad hade du förväntat dig i stället?\n`,
      en: `Please describe briefly:\n\n1. Which receipt or period is it about?${vilket ? ` ${vilket}` : ""}\n2. What went wrong?\n3. What did you expect instead?\n`
    });
    return `mailto:${KONTAKT_MEJL}?subject=${encodeURIComponent(amne)}&body=${encodeURIComponent(brod)}`;
  };
}

/**
 * Förbehållet, hopfällt (KV-12), och felanmälan bredvid (KV-13). Originalet är `FORBEHALL`
 * i snajp-support/app/agent/kvitto_agent.py. Står längst ned i varje kvittovy.
 */
export function Forbehall() {
  const { text } = useLocale();
  const felanmalan = useFelanmalan();
  return (
    <div className="flex flex-col gap-3 border-t border-ink/[0.08] pt-4 text-[0.8125rem] leading-6 text-ink-muted">
      <details className="group">
        <summary className="inline-flex cursor-pointer list-none items-center gap-2 rounded-[6px] hover:text-ink2">
          <Icon icon={Info} size="xsm" color="inherit" />
          {text({ sv: "Förslag, inte bokföring", en: "Suggestions, not bookkeeping" })}
          <span aria-hidden className="inline-flex transition-transform group-open:rotate-90">
            <Icon icon={ChevronRight} size="xsm" color="inherit" />
          </span>
        </summary>
        <p className="mt-2 max-w-[78ch]">
          {text({
            sv: "Beloppen är maskinellt avlästa och ska granskas av en människa innan de används i bokföring eller deklaration.",
            en: "The amounts are read by machine and must be checked by a person before they are used in bookkeeping or a tax return."
          })}
        </p>
      </details>
      <p className="flex flex-wrap items-center gap-x-2 gap-y-1">
        <Icon icon={LifeBuoy} size="xsm" color="inherit" />
        {text({ sv: "Fel i en avläsning?", en: "Wrong reading?" })}
        <a href={felanmalan()} className="font-semibold text-ink underline underline-offset-4 hover:text-ink2">
          {text({ sv: "Anmäl det", en: "Report it" })}
        </a>
      </p>
    </div>
  );
}

/**
 * Integritetsnotisen, synlig text och inte en länk (KV-45). Originalet är `INTEGRITETSNOTIS`
 * i kvitto_agent.py; formuleringen säger med flit inte "allt sker lokalt", eftersom
 * kvittotexten tolkas av en extern modell. Ändras den ena ska den andra ändras i samma commit.
 */
export function Integritetsnotis() {
  const { text } = useLocale();
  return (
    <p className="crm-kallkort flex items-start gap-2.5 rounded-[12px] px-3.5 py-3 text-[0.8125rem] leading-6 text-ink2">
      <span className="mt-1 inline-flex shrink-0 text-moss">
        <Icon icon={ShieldCheck} size="sm" color="inherit" />
      </span>
      <span>
        {text({
          sv: "Endast läsbehörighet. Inget säljs eller delas med tredje part utöver AI-tjänsten som tolkar kvittotexten, under personuppgiftsbiträdesavtal. Mejlens text sparas inte, bara kvittofälten, avsändare, ämnesrad och en kontrollsumma.",
          en: "Read-only access. Nothing is sold or shared with third parties beyond the AI service that interprets the receipt text, under a data processing agreement. The email text is not stored, only the receipt fields, sender, subject line and a checksum."
        })}
      </span>
    </p>
  );
}

/**
 * Grinden för en arbetsyta utan produkten (KV-03): en förklaring i stället för en 404, med
 * vägen till Paket där admin slår på tillägget. Behörigheten (bara plattformsadmin, KV-01,
 * KV-02) sitter i servern (app/(app)/dashboard/kvitton/layout.tsx) och i kvittoproxyn (KV-04).
 */
export function KvittoGrind({ bas, rubrik, children }: Readonly<{ bas: string; rubrik: string; children: React.ReactNode }>) {
  const { text } = useLocale();
  const { products } = useDashboard();
  if (products.includes("bookkeeping")) return <>{children}</>;
  return (
    <Sida objekt="kvitton" rubrik={rubrik} utfyllnad="sida">
      <div className="py-10">
        <EmptyState
          icon={<Icon icon={Receipt} size="lg" color="secondary" />}
          title={text({ sv: "Kvittohanteraren är inte påslagen", en: "Receipts is not switched on" })}
          description={text({
            sv: "Kvittohanteraren är ett tillägg till Support och är inte påslaget för den här kunden. Slå på det under Paket i adminytan.",
            en: "Receipts is an add-on to Support and is not switched on for this customer. Switch it on under Plans in the admin area."
          })}
          actions={<Button variant="secondary" label={text({ sv: "Till Paket", en: "To Plans" })} href={adress(bas, `admin/paket`)} />}
        />
      </div>
    </Sida>
  );
}

/** Ett tal med en dämpad etikett, för rader under ett diagram och i en summering. */
export function Etikettal({ etikett, varde, under }: Readonly<{ etikett: string; varde: string; under?: string | null }>) {
  return (
    <div className="flex min-w-0 items-baseline justify-between gap-3 sm:block">
      <dt className="text-[0.8125rem] text-ink-muted">{etikett}</dt>
      <dd className="min-w-0 text-right sm:mt-1 sm:text-left">
        <span className="crm-tal block text-[1.25rem] font-semibold tabular-nums text-ink">{varde}</span>
        {under ? <span className="block truncate text-[0.8125rem] text-ink-muted">{under}</span> : null}
      </dd>
    </div>
  );
}
