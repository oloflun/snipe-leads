"use client";

/**
 * NYTT MÖNSTER (steg 4.6): tråd- och inkorgsvyn. Listan till vänster och den
 * öppna tråden till höger, som Twentys mejlvy; på telefon listan, och tråden i
 * dess ställe när en rad öppnas. Iris konversationer bygger av den, och
 * Kundtjänsts ärendeinkorg (fas 5) ska bygga av samma delar:
 *
 * - `Tradvy`: ramen. Står i en `Sida` med `utfyllnad="tavla"`, så att listan och
 *   tråden rullar var för sig och tråden har sin fot i bladets nederkant.
 * - `Tradlista` och `Tradrad`: listan, en rad per tråd (avatar, namn, tid, utdrag,
 *   etiketter). Oläst är en ockra prick och halvfet text, vald rad en platta.
 * - `Tradpanel`: den öppna tråden, byggd med Astryx `Layout` som postens panel:
 *   huvud (`Tradhuvud`), innehåll som rullar och en fot där besluten står.
 * - `Meddelande`: ett mejl i tråden, i tidsordning, med avsändare och tid.
 *
 * Vyn äger adressen (`?trad=<id>`), hämtningen och handlingarna; delarna här
 * vet inget om Iris.
 */

import { useSyncExternalStore } from "react";
import { ArrowLeft } from "lucide-react";
import { Avatar } from "@astryxdesign/core/Avatar";
import { Button } from "@astryxdesign/core/Button";
import { Icon } from "@astryxdesign/core/Icon";
import { Layout, LayoutContent, LayoutFooter, LayoutHeader } from "@astryxdesign/core/Layout";
import { Skeleton } from "@astryxdesign/core/Skeleton";
import { Timestamp } from "@astryxdesign/core/Timestamp";
import { Prick, tonFor, tonklass, utanBolagsform, type Ton } from "@/components/crm/app/kit";
import { useLocale } from "@/lib/i18n";

const klasser = (...delar: (string | false | null | undefined)[]) => delar.filter(Boolean).join(" ");

/** Tiderna i tråden står i svensk tid, som i dagens app (LU-008), var användaren än sitter. */
export const TIDSZON = "Europe/Stockholm";

/** Under lg (1024 px) står listan och tråden var för sig, som i dagens Leads (LU-005). */
const ENSPALT = "(max-width: 1023.98px)";
function prenumereraEnspalt(anmal: () => void) {
  const m = window.matchMedia(ENSPALT);
  m.addEventListener("change", anmal);
  return () => m.removeEventListener("change", anmal);
}

/** Sant under lg: listan, och tråden i dess ställe när en rad öppnas. Vyn styr tillbakaknappen och vyraden med den. */
export function useEnspalt(): boolean {
  return useSyncExternalStore(
    prenumereraEnspalt,
    () => window.matchMedia(ENSPALT).matches,
    () => false
  );
}

/**
 * Ramen: listan och tråden bredvid varandra från lg, under lg den ena i taget.
 * `oppen` säger att en tråd är vald (adressen bär den). Listan står kvar,
 * dold, medan tråden är öppen under lg, så att rullningen och raden att
 * lämna tillbaka fokus till finns kvar när man går tillbaka.
 */
export function Tradvy({ lista, trad, oppen }: Readonly<{ lista: React.ReactNode; trad: React.ReactNode; oppen: boolean }>) {
  const enspalt = useEnspalt();
  const dold = enspalt && oppen;
  return (
    <div className="crm-tradvy relative flex min-h-0 flex-1">
      <div
        className={klasser("crm-tradlista flex min-h-0 w-full flex-col lg:w-[340px] lg:shrink-0 xl:w-[380px]", dold && "invisible absolute inset-0")}
        aria-hidden={dold || undefined}
        inert={dold || undefined}
      >
        {lista}
      </div>
      {!enspalt || oppen ? <div className="relative min-h-0 min-w-0 flex-1">{trad}</div> : null}
    </div>
  );
}

/** Pil upp och ned mellan listans rader, Home och End till första och sista. */
function pilar(e: React.KeyboardEvent<HTMLDivElement>) {
  if (!["ArrowDown", "ArrowUp", "Home", "End"].includes(e.key)) return;
  const rader = Array.from(e.currentTarget.querySelectorAll<HTMLButtonElement>("button.crm-tradrad"));
  const nu = rader.indexOf(document.activeElement as HTMLButtonElement);
  if (nu < 0) return;
  e.preventDefault();
  const mal = e.key === "Home" ? 0 : e.key === "End" ? rader.length - 1 : Math.min(rader.length - 1, Math.max(0, nu + (e.key === "ArrowDown" ? 1 : -1)));
  rader[mal]?.focus();
}

/**
 * Listans yta: ett valfritt huvud (fel, besked), raderna som rullar och en
 * räknefot. Raderna är en `ul` med `Tradrad`.
 */
export function Tradlista({
  etikett,
  huvud,
  fot,
  children
}: Readonly<{ etikett: string; huvud?: React.ReactNode; fot?: React.ReactNode; children: React.ReactNode }>) {
  return (
    <>
      {huvud}
      {/* Pil upp och ned flyttar mellan raderna, Enter öppnar (raden är en knapp). */}
      <div className="min-h-0 flex-1 overflow-y-auto px-2 py-2" role="region" aria-label={etikett} onKeyDown={pilar}>
        {children}
      </div>
      {fot ? <div className="border-t border-ink/[0.08]">{fot}</div> : null}
    </>
  );
}

/**
 * En tråd i listan: avatar och namn, tiden till höger, utdraget under (högst två
 * rader) och en rad etiketter (steg, utkast). Hela raden är en knapp som öppnar
 * tråden. `form` är avatarens: fyrkantig för ett bolag, rund för en person.
 */
export function Tradrad({
  id,
  namn,
  tid,
  utdrag,
  olast = false,
  vald,
  onValj,
  etiketter,
  form = "fyrkant",
  ton,
  halvfet = false
}: Readonly<{
  id: string;
  namn: string;
  tid?: string | null;
  utdrag?: string | null;
  olast?: boolean;
  /** Halvfet text utan olästpricken: Kundtjänsts ohanterade ärenden (SU-010), som inte är olästa i den meningen. */
  halvfet?: boolean;
  vald: boolean;
  /** `tangent`: raden valdes med tangentbordet (Enter eller mellanslag), så att vyn kan flytta fokus till tråden. */
  onValj: (tangent: boolean) => void;
  etiketter?: React.ReactNode;
  form?: "fyrkant" | "rund";
  ton?: Ton;
}>) {
  const { text } = useLocale();
  const initialnamn = form === "fyrkant" ? utanBolagsform(namn) : namn;
  return (
    <li>
      <button
        type="button"
        id={id}
        aria-current={vald ? "true" : undefined}
        onClick={(e) => onValj(e.detail === 0)}
        className={klasser("crm-tradrad flex w-full flex-col gap-1 rounded-[10px] px-3 py-2.5 text-left", vald && "crm-tradrad-vald")}
      >
        <span className="flex w-full min-w-0 items-center gap-2">
          <span aria-hidden className="inline-flex shrink-0">
            <Avatar name={initialnamn} size={20} shape={form === "fyrkant" ? "rounded" : "circle"} tooltip={false} className={klasser("crm-avatar", tonklass(ton ?? tonFor(initialnamn)))} />
          </span>
          <span className={klasser("min-w-0 flex-1 truncate text-[0.875rem] leading-5 text-ink", olast || halvfet ? "font-semibold" : "font-medium")}>{namn}</span>
          {olast ? (
            <span className="inline-flex shrink-0">
              <Prick ton="ockra" />
              <span className="sr-only">{text({ sv: "Oläst", en: "Unread" })}</span>
            </span>
          ) : null}
          {tid ? (
            <span className="shrink-0 whitespace-nowrap text-[0.75rem] text-ink-muted">
              <Timestamp timezoneID={TIDSZON} value={tid} format="relative" hasTooltip={false} />
            </span>
          ) : null}
        </span>
        {utdrag ? <span className={klasser("line-clamp-2 pl-7 text-[0.8125rem] leading-5", olast || halvfet ? "text-ink2" : "text-ink-muted")}>{utdrag}</span> : null}
        {etiketter ? <span className="flex flex-wrap items-center gap-x-2 gap-y-1 pl-7">{etiketter}</span> : null}
      </button>
    </li>
  );
}

/** Listans rader medan de hämtas, i radernas form. */
export function Tradskelett({ rader = 6, label }: Readonly<{ rader?: number; label: string }>) {
  return (
    <div role="status" aria-busy="true" aria-label={label} className="flex flex-col gap-1 px-2 py-2">
      {Array.from({ length: rader }, (_, i) => (
        <div key={i} className="flex flex-col gap-2 px-3 py-3">
          <span className="flex items-center gap-2">
            <Skeleton width={20} height={20} radius={1} index={i} />
            <Skeleton width={`${45 + ((i * 17) % 30)}%`} height={10} radius="rounded" index={i} />
            <span className="ml-auto">
              <Skeleton width={40} height={8} radius="rounded" index={i} />
            </span>
          </span>
          <span className="pl-7">
            <Skeleton width={`${70 + ((i * 11) % 25)}%`} height={8} radius="rounded" index={i} />
          </span>
        </div>
      ))}
    </div>
  );
}

/**
 * Den öppna trådens huvud: avatar och namn (Geist halvfet; Fraunces står bara i
 * sidhuvudet), en rad under (kontakt, steg) och trådens val till höger. På
 * telefon står tillbakaknappen överst.
 */
export function Tradhuvud({
  namn,
  under,
  atgarder,
  tillbaka,
  rubrikId
}: Readonly<{ namn: string; under?: React.ReactNode; atgarder?: React.ReactNode; tillbaka?: { etikett: string; gor: () => void } | null; rubrikId: string }>) {
  const initialnamn = utanBolagsform(namn);
  return (
    <div className="flex flex-col gap-3 px-4 pb-4 pt-3 sm:px-5">
      {tillbaka ? (
        <div>
          <Button variant="ghost" size="sm" label={tillbaka.etikett} icon={<Icon icon={ArrowLeft} size="sm" />} onClick={tillbaka.gor} />
        </div>
      ) : null}
      <div className="flex flex-wrap items-start justify-between gap-x-4 gap-y-3">
        <div className="flex min-w-0 items-start gap-3">
          <span aria-hidden className="inline-flex shrink-0">
            <Avatar name={initialnamn} size={40} shape="rounded" tooltip={false} className={klasser("crm-avatar crm-avatar-stor", tonklass(tonFor(initialnamn)))} />
          </span>
          <div className="flex min-w-0 flex-col gap-1">
            {/* tabIndex -1: vyn flyttar fokus hit när tråden öppnas (telefon, tangentbord). */}
            <h2 id={rubrikId} tabIndex={-1} className="break-words font-sans text-[1.0625rem] font-semibold leading-6 tracking-normal text-ink outline-none">
              {namn}
            </h2>
            {under}
          </div>
        </div>
        {atgarder ? <div className="flex flex-wrap items-end gap-2">{atgarder}</div> : null}
      </div>
    </div>
  );
}

/**
 * Den öppna tråden: huvud, innehåll som rullar, och en fot. Står i `Tradvy`s
 * högra del. `fot` är besluten (som postens panel: aldrig under vecket).
 */
export function Tradpanel({
  huvud,
  fot,
  rubrikId,
  children
}: Readonly<{ huvud: React.ReactNode; fot?: React.ReactNode; rubrikId?: string; children: React.ReactNode }>) {
  return (
    <section aria-labelledby={rubrikId} className="absolute inset-0">
      <Layout
        height="fill"
        header={
          <LayoutHeader padding={0} hasDivider>
            {huvud}
          </LayoutHeader>
        }
        content={
          <LayoutContent padding={0}>
            <div className="flex flex-col gap-4 px-4 pb-6 pt-4 sm:px-5">{children}</div>
          </LayoutContent>
        }
        footer={fot ? <LayoutFooter hasDivider>{fot}</LayoutFooter> : undefined}
      />
    </section>
  );
}

/** Tomt läge i trådens del: ingen tråd vald, eller tråden gick inte att hämta. */
export function Tradtom({ children }: Readonly<{ children: React.ReactNode }>) {
  return <div className="absolute inset-0 flex items-center justify-center overflow-y-auto p-6">{children}</div>;
}

/**
 * Ett mejl i tråden. `slag` styr formen: `in` (deras, tonat blått), `ut` (vårt,
 * hårlinje), `utanfor` (mejl utanför systemet, tvättad yta). Avsändaren står
 * halvfet med tiden till höger, en dämpad rad under (ämne, källa) och texten.
 */
export function Meddelande({
  slag,
  avsandare,
  tid,
  tidText,
  under,
  children
}: Readonly<{
  slag: "in" | "ut" | "utanfor";
  avsandare: React.ReactNode;
  tid?: string | null;
  /** I stället för tiden, när den inte är känd. */
  tidText?: string;
  under?: React.ReactNode;
  children: React.ReactNode;
}>) {
  return (
    <article
      className={klasser(
        "flex flex-col gap-2 rounded-[16px] px-4 py-3.5",
        slag === "in" ? "crm-kallkort crm-ton-bla" : slag === "utanfor" ? "crm-kallkort" : "border border-ink/[0.08]"
      )}
    >
      <div className="flex flex-wrap items-baseline justify-between gap-x-4 gap-y-0.5">
        <span className="min-w-0 break-words text-[0.875rem] font-semibold text-ink">{avsandare}</span>
        {tid ? <Timestamp timezoneID={TIDSZON} value={tid} format="date_time" color="secondary" /> : tidText ? <span className="text-[0.8125rem] text-ink-muted">{tidText}</span> : null}
      </div>
      {under ? <div className="-mt-1 flex flex-wrap gap-x-2 text-[0.8125rem] text-ink2">{under}</div> : null}
      {children}
    </article>
  );
}
