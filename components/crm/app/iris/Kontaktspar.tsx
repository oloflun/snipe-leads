"use client";

import { useState } from "react";
import { Check, Copy, Mail, Route } from "lucide-react";
import { Icon } from "@astryxdesign/core/Icon";
import { IconButton } from "@astryxdesign/core/IconButton";
import { Popover } from "@astryxdesign/core/Popover";
import { Lankpiller, Prick, type Ton } from "@/components/crm/app/kit";
import { useDashboard } from "@/components/dashboard/DashboardContext";
import { kortrad, kostnadText, narText, sparton, stangtRader, stegnamn, stegrader, utfallText, type Kontaktspar } from "@/lib/crm/iris/kontaktspar";
import { useLocale } from "@/lib/i18n";
import { KOPIERING_GICK_INTE, kopiera } from "@/lib/crm/kopiera";

/**
 * Efterkontrollens spår på en rad (P8): en kort rad med vad kontrollen hittade
 * och när, och bakom den hela spåret i en ruta (stegen, adresserna som prövades,
 * steg som inte kördes). Spåret bär aldrig webbplatsbedömningen; en sajt som
 * inte används står bara som "valdes inte". Kostnaden visas bara för
 * plattformsadmin.
 */

/** Prickens ton: mossa när kontrollen gav en kontakt, ockra för avvecklat, grå annars. */
const PRICK: Record<ReturnType<typeof sparton>, Ton | null> = {
  green: "mossa",
  yellow: "ockra",
  neutral: null
};

/** Spårets innehåll: används i rutan och i leadets detalj. */
export function Spardetalj({ spar }: Readonly<{ spar: Kontaktspar }>) {
  const { text, locale } = useLocale();
  const { isPlatformAdmin } = useDashboard();
  const rubrik = utfallText(spar);
  const nar = narText(spar);
  const tid = spar.tid ? new Date(spar.tid) : null;
  const tidText =
    tid && !Number.isNaN(tid.getTime())
      ? tid.toLocaleString(locale === "en" ? "en-GB" : "sv-SE", { day: "numeric", month: "short", hour: "2-digit", minute: "2-digit", timeZone: "Europe/Stockholm" })
      : null;
  const kostnad = isPlatformAdmin ? kostnadText(spar) : null;
  // Driftens skäl (nyckel, kredit, avstängt) bara för plattformsadmin; kunden får "kördes inte den här gången".
  const stangt = stangtRader(spar.stangt, isPlatformAdmin);
  const steg = spar.steg ?? [];
  return (
    <div className="flex flex-col gap-3 text-[0.8125rem] leading-5">
      <div className="flex flex-col gap-0.5">
        {rubrik ? <p className="text-[0.875rem] font-semibold text-ink">{text(rubrik)}</p> : null}
        {nar ? <p className="text-ink-muted">{tidText ? `${text(nar)}, ${tidText}` : text(nar)}</p> : null}
      </div>
      {spar.webbplats || spar.kontakt?.contact_email || spar.kontakt?.contact_phone ? (
        <div className="flex flex-wrap gap-1.5">
          {spar.webbplats ? <Lankpiller slag="webb" varde={spar.webbplats} /> : null}
          {spar.kontakt?.contact_email ? <Lankpiller slag="epost" varde={spar.kontakt.contact_email} /> : null}
          {spar.kontakt?.contact_phone ? <Lankpiller slag="telefon" varde={spar.kontakt.contact_phone} /> : null}
        </div>
      ) : null}
      {steg.length ? (
        <ol className="flex flex-col gap-2 border-l border-ink/[0.1] pl-3">
          {steg.map((st, i) => {
            const rader = stegrader(st);
            return (
              <li key={`${st.steg}-${i}`} className="flex flex-col gap-0.5">
                <span className="font-medium text-ink">{text(stegnamn(st.steg))}</span>
                {rader.length ? (
                  <ul className="flex flex-col text-ink2">
                    {rader.map((r, j) => (
                      <li key={j} className="break-words">
                        {text(r)}
                      </li>
                    ))}
                  </ul>
                ) : (
                  <span className="text-ink-muted">{text({ sv: "Gav inget.", en: "Gave nothing." })}</span>
                )}
              </li>
            );
          })}
        </ol>
      ) : null}
      {stangt.length ? (
        <ul className="flex flex-col text-ink-muted">
          {stangt.map((t) => (
            <li key={t.sv}>{text(t)}</li>
          ))}
        </ul>
      ) : null}
      {spar.omprova ? (
        <p className="text-ink2">
          {text({ sv: "Kontrollen blev inte klar. Bolaget prövas igen efter körningen eller i dagens svep.", en: "The check did not finish. The company is tried again after the run or in today's sweep." })}
        </p>
      ) : null}
      {kostnad ? (
        <p className="text-ink-muted">
          {text({ sv: "Kostnad, bara för plattformsadmin: ", en: "Cost, platform admin only: " })}
          {text(kostnad)}
        </p>
      ) : null}
    </div>
  );
}

/**
 * Spårets korta rad, som öppnar hela spåret. `bolag` namnger rutan för
 * skärmläsare. Utan spår visas ingenting: raden har inte kontrollerats.
 */
export function Sparrad({
  spar,
  bolag,
  kompakt = false,
  statisk = false
}: Readonly<{
  spar: Kontaktspar | null | undefined;
  bolag: string;
  /** En rad som kortas med ellips (listornas tabell): bara vad kontrollen hittade, och Prövas igen. */
  kompakt?: boolean;
  /** Raden själv är en knapp (en klickbar listpost): bara pricken och texten, ingen knapp i knappen. */
  statisk?: boolean;
}>) {
  const { text } = useLocale();
  const [oppen, setOppen] = useState(false);
  const lang = kortrad(spar);
  const rubrik = utfallText(spar);
  const kort =
    kompakt && rubrik
      ? spar?.omprova
        ? { sv: `${rubrik.sv}. Prövas igen.`, en: `${rubrik.en}. Will be tried again.` }
        : rubrik
      : lang;
  if (!spar || !kort) return null;
  if (statisk) {
    return (
      <span className="inline-flex min-w-0 max-w-full items-start gap-2 text-[0.8125rem] leading-5 text-ink2">
        <span className="mt-[6px] inline-flex shrink-0">
          <Prick ton={PRICK[sparton(spar)]} />
        </span>
        <span className="min-w-0 whitespace-normal">{text(kort)}</span>
      </span>
    );
  }
  return (
    <span className="inline-flex min-w-0 max-w-full" onClick={(e) => e.stopPropagation()}>
      <Popover
        label={text({ sv: `Kontrollen av ${bolag}`, en: `The check of ${bolag}` })}
        content={<Spardetalj spar={spar} />}
        isOpen={oppen}
        onOpenChange={setOppen}
        placement="below"
        alignment="start"
        width={360}
        padding={3}
      >
        {(p) => (
          <button
            type="button"
            ref={p.ref}
            onClick={() => p.onClick()}
            aria-haspopup={p["aria-haspopup"]}
            aria-expanded={p["aria-expanded"]}
            aria-controls={p["aria-controls"]}
            title={kompakt ? text(lang ?? kort) : undefined}
            className={`group inline-flex min-w-0 max-w-full items-start gap-2 rounded-[4px] text-left text-[0.8125rem] leading-5 text-ink2 hover:text-ink focus-visible:outline-2 focus-visible:outline-offset-2 ${kompakt ? "overflow-hidden whitespace-nowrap" : "whitespace-normal"}`}
          >
            <span className="mt-[6px] inline-flex shrink-0">
              <Prick ton={PRICK[sparton(spar)]} />
            </span>
            <span className={`min-w-0 underline-offset-4 group-hover:underline ${kompakt ? "truncate" : "whitespace-normal"}`}>{text(kort)}</span>
            {kompakt ? null : (
              <span className="mt-[3px] inline-flex shrink-0 text-ink-muted">
                <Icon icon={Route} size="xsm" color="inherit" />
              </span>
            )}
          </button>
        )}
      </Popover>
    </span>
  );
}

/** Adressen med brytpunkter efter @ och före varje punkt och bindestreck. */
function brytbar(adress: string) {
  const delar = adress.split(/(?<=@)|(?=[.-])/);
  return delar.map((d, i) => (
    <span key={i}>
      {i > 0 ? <wbr /> : null}
      {d}
    </span>
  ));
}

/**
 * Hela mejladressen (p8.md): visas utan avkortning, klick öppnar `mailto:` med
 * hela adressen och knappen bredvid kopierar hela adressen.
 */
export function Helmejl({ adress, bolag }: Readonly<{ adress: string; bolag: string }>) {
  const { text } = useLocale();
  // "ja" efter en kopiering, "nej" när urklippet inte gick att nå (osäkert sammanhang, nekad behörighet).
  const [kopierad, setKopierad] = useState<"ja" | "nej" | null>(null);
  return (
    <span className="inline-flex min-w-0 max-w-full items-start gap-0.5" onClick={(e) => e.stopPropagation()}>
      <a
        href={`mailto:${adress}`}
        aria-label={text({ sv: `Mejla ${bolag}: ${adress}`, en: `Email ${bolag}: ${adress}` })}
        className="inline-flex min-w-0 items-start gap-1.5 rounded-[4px] py-1 text-[0.875rem] leading-5 text-ink2 underline decoration-ink/25 underline-offset-4 hover:text-ink hover:decoration-ink"
      >
        <Icon icon={Mail} size="xsm" color="secondary" className="mt-[3px] shrink-0" />
        <span className="min-w-0 whitespace-normal [overflow-wrap:anywhere]">{brytbar(adress)}</span>
      </a>
      <IconButton
        label={kopierad === "ja" ? text({ sv: "Kopierad", en: "Copied" }) : kopierad === "nej" ? text(KOPIERING_GICK_INTE) : text({ sv: `Kopiera ${adress}`, en: `Copy ${adress}` })}
        icon={<Icon icon={kopierad === "ja" ? Check : Copy} size="sm" />}
        variant="ghost"
        size="sm"
        onClick={() => {
          void kopiera(adress).then((ok) => {
            setKopierad(ok ? "ja" : "nej");
            window.setTimeout(() => setKopierad(null), ok ? 1800 : 4000);
          });
        }}
      />
    </span>
  );
}
