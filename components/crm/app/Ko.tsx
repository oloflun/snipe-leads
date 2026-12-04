"use client";

/**
 * NYTT MÖNSTER (steg 5.10): en kö med åtgärd i raden. Flera köer på en sida (en per
 * agent och sort), varje kö ett kort i översikternas form (`Panelkort`-formen:
 * titel, antal, länk till köns vy och en dämpad rad), raderna i `Kortrad`-formen
 * med åtgärderna direkt i raden, och detaljen i den vy som redan finns (raden är en
 * länk dit, med posten öppen). Åldershinkarna är liggande staplar i översiktens
 * form (Största orterna).
 *
 * Återanvänd `Kokort`, `Kolista`, `Korad` och `Hinkstaplar` för nästa sida som
 * samlar beslut från flera håll. Logiken (vilka köer, ordningen, räkningen, vad som
 * får göras i raden) bor i lib/crm/attgora.ts.
 */

import { useState } from "react";
import NextLink from "next/link";
import { ArrowRight, CheckCircle2 } from "lucide-react";
import { Badge } from "@astryxdesign/core/Badge";
import { Button } from "@astryxdesign/core/Button";
import { Card } from "@astryxdesign/core/Card";
import { Icon } from "@astryxdesign/core/Icon";
import { HStack, StackItem } from "@astryxdesign/core/Stack";
import { Text } from "@astryxdesign/core/Text";
import { Timestamp } from "@astryxdesign/core/Timestamp";
import { Tooltip } from "@astryxdesign/core/Tooltip";
import { Radskelett } from "@/components/crm/app/oversiktdelar";
import { useLocale, type Localized } from "@/lib/i18n";

/** Så många rader en kö visar innan "Visa alla". */
export const KOTAK = 5;

/**
 * En kö: titel med antal, länken till köns egen vy, köns förklaring, en statusrad
 * som alltid finns (utfallet av en åtgärd i kön sägs där) och raderna. `larm` ger
 * kortet ockrans linje överst när kön inte är tom (det eskalerade, OV-066).
 */
export function Kokort({
  id,
  titel,
  antal,
  fler = false,
  forklaring,
  lank,
  larm = false,
  fyll = true,
  skal,
  status,
  children
}: Readonly<{
  id: string;
  titel: string;
  antal: number | null;
  /** Svaret nådde sitt tak (50 eller 200): antalet står som "50+". */
  fler?: boolean;
  forklaring: string;
  lank?: { etikett: string; href: string } | null;
  larm?: boolean;
  /** Kortet fyller sin cell i rutnätet (samma höjd som grannen). Falskt i en kolumn där korten står på varandra. */
  fyll?: boolean;
  /** Varför åtgärderna i raderna är stängda (läsroll, kundbesök): utskrivet, inte bara som tips. */
  skal?: string | null;
  status?: React.ReactNode;
  children: React.ReactNode;
}>) {
  const { locale } = useLocale();
  return (
    <Card padding={5} className={larm && (antal ?? 0) > 0 ? "crm-kort crm-kokort-larm" : "crm-kort"} height={fyll ? "100%" : undefined}>
      <section id={id} aria-labelledby={`${id}-rubrik`} className="flex h-full scroll-mt-6 flex-col gap-3">
        <HStack gap={3} vAlign="center">
          <StackItem size="fill">
            {/* Fokus landar här när köns sista rad lämnar kön (`${id}-fokus`), i stället för på sidan. */}
            <span id={`${id}-fokus`} tabIndex={-1} className="flex min-w-0 items-center gap-2 rounded-[6px] outline-none focus-visible:outline focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-[var(--focus-outline-color)]">
              <Text as="h2" id={`${id}-rubrik`} weight="semibold" maxLines={1}>
                {titel}
              </Text>
              {antal != null ? (
                <Badge variant="neutral" label={<span className="tabular-nums">{`${antal.toLocaleString(locale === "sv" ? "sv-SE" : "en-GB")}${fler ? "+" : ""}`}</span>} />
              ) : null}
            </span>
          </StackItem>
          {lank ? <Button variant="ghost" size="sm" label={lank.etikett} endContent={<Icon icon={ArrowRight} size="sm" />} href={lank.href} /> : null}
        </HStack>
        <Text type="supporting" color="secondary">
          {forklaring}
        </Text>
        {skal ? (
          <Text type="supporting" color="secondary">
            <span className="text-ink2">{skal}</span>
          </Text>
        ) : null}
        <div role="status" aria-live="polite" className="empty:hidden">
          {status}
        </div>
        <div className="flex-1">{children}</div>
      </section>
    </Card>
  );
}

/** Köns rader, de första `KOTAK`, och "Visa alla (N)" / "Visa färre" när de är fler. */
export function Kolista({ etikett, antal, children }: Readonly<{ etikett: string; antal: number; children: (tak: number) => React.ReactNode }>) {
  const { text } = useLocale();
  const [alla, setAlla] = useState(false);
  const tak = alla ? Infinity : KOTAK;
  return (
    <div className="flex flex-col gap-2">
      <ul className="-mx-2 flex flex-col" aria-label={etikett}>
        {children(tak)}
      </ul>
      {antal > KOTAK ? (
        <div>
          <Button
            size="sm"
            variant="ghost"
            label={alla ? text({ sv: "Visa färre", en: "Show fewer" }) : text({ sv: `Visa alla (${antal})`, en: `Show all (${antal})` })}
            aria-expanded={alla}
            onClick={() => setAlla((x) => !x)}
          />
        </div>
      ) : null}
    </div>
  );
}

/**
 * En rad i en kö: ikon eller prick, rubriken som länk till posten i sin vy, en
 * dämpad rad under (vem, tid, märkningar) och åtgärderna till höger. På telefon
 * står åtgärderna under texten. Ett avbockat ärende står nedtonat med grön bock.
 */
export function Korad({
  id,
  rubrik,
  href,
  start,
  under,
  tid,
  hanterad = false,
  atgarder,
  slut,
  notis
}: Readonly<{
  /** Radens nyckel (`data-korad`), så att fokus kan gå vidare när raden lämnar kön. */
  id: string;
  rubrik: string;
  href?: string | null;
  start?: React.ReactNode;
  under?: React.ReactNode;
  tid?: string | null;
  hanterad?: boolean;
  atgarder?: React.ReactNode;
  /** Ett värde till höger i stället för åtgärder (kvittots belopp). */
  slut?: React.ReactNode;
  /** En egen rad under texten: varför åtgärden saknas (ett tomt utkast går inte att godkänna härifrån). */
  notis?: React.ReactNode;
}>) {
  const { text } = useLocale();
  const titel = href ? (
    <NextLink href={href} className="crm-uppgiftstitel max-w-full truncate text-[0.875rem] font-semibold text-ink">
      {rubrik}
    </NextLink>
  ) : (
    <span className="truncate text-[0.875rem] font-semibold text-ink">{rubrik}</span>
  );
  return (
    <li data-korad={id} className="flex flex-wrap items-center gap-x-3 gap-y-2 rounded-[10px] px-2 py-2 sm:flex-nowrap">
      <span className="flex min-w-0 flex-1 basis-[14rem] items-center gap-3">
        {start}
        <span className={hanterad ? "flex min-w-0 flex-1 flex-col opacity-70" : "flex min-w-0 flex-1 flex-col"}>
          {titel}
          <span className="flex min-w-0 flex-wrap items-center gap-x-1.5 gap-y-0.5 text-[0.8125rem] text-ink-muted">
            {hanterad ? (
              <span className="inline-flex items-center gap-1 text-moss">
                <Icon icon={CheckCircle2} size="xsm" color="inherit" />
                {text({ sv: "Hanterat", en: "Handled" })}
              </span>
            ) : null}
            {under}
            {tid ? (
              <span className="whitespace-nowrap">
                <Timestamp value={tid} format="relative" />
              </span>
            ) : null}
          </span>
          {notis ? <span className="mt-0.5 text-[0.8125rem] text-ink2">{notis}</span> : null}
        </span>
      </span>
      {slut ? <span className="shrink-0">{slut}</span> : null}
      {atgarder ? <span className="flex shrink-0 flex-wrap items-center gap-1.5 pl-8 sm:pl-0">{atgarder}</span> : null}
    </li>
  );
}

/** Raderna i en kö medan den hämtas. */
export function Koskelett() {
  return <Radskelett antal={3} />;
}

/**
 * Åldershinkarna (OV-065): liggande staplar i fast ordning, från lugn till
 * brådskande, med antal och andel. Färgen bär aldrig betydelsen ensam: namnet står
 * vid varje stapel.
 */
export function Hinkstaplar({ hinkar }: Readonly<{ hinkar: { id: string; namn: Localized; antal: number; andel: number }[] }>) {
  const { text, locale } = useLocale();
  const tal = (n: number) => n.toLocaleString(locale === "sv" ? "sv-SE" : "en-GB");
  const storst = Math.max(1, ...hinkar.map((h) => h.antal));
  const FARG: Record<string, string> = {
    timme: "oklch(var(--moss))",
    dygn: "oklch(var(--chart-blue))",
    tre: "oklch(var(--ochre))",
    mer: "oklch(var(--danger))"
  };
  return (
    <ul className="flex flex-col gap-3.5">
      {hinkar.map((h) => {
        const namn = text(h.namn);
        const antal = tal(h.antal);
        return (
        <li key={h.id}>
          <Tooltip
            content={text({ sv: `${namn}: ${antal}, ${h.andel} %`, en: `${namn}: ${antal}, ${h.andel}%` })}
            hasHoverIndication={false}
          >
            <span
              className="grid grid-cols-[7.5rem_1fr_4.5rem] items-center gap-3 rounded-[6px] focus-visible:outline focus-visible:outline-2 focus-visible:outline-offset-4 focus-visible:outline-[var(--focus-outline-color)]"
              tabIndex={0}
            >
              <span className="truncate text-[0.875rem] text-ink2">{namn}</span>
              <span className="h-3 overflow-hidden rounded-full bg-ink/[0.06]">
                <span className="block h-full rounded-full" style={{ width: h.antal ? `${Math.max(4, (h.antal / storst) * 100)}%` : "0%", backgroundColor: FARG[h.id] }} />
              </span>
              <span className="whitespace-nowrap text-right text-[0.875rem] tabular-nums">
                <span className="font-semibold text-ink">{antal}</span>{" "}
                <span className="text-ink-muted">{text({ sv: `${h.andel} %`, en: `${h.andel}%` })}</span>
              </span>
            </span>
          </Tooltip>
        </li>
        );
      })}
    </ul>
  );
}
