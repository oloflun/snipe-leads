"use client";

import "@/components/crm/app/pagar/pagar.css";
import { useEffect, useId, useRef, useState } from "react";
import NextLink from "next/link";
import { Activity, ChevronUp, X } from "lucide-react";
import { Icon } from "@astryxdesign/core/Icon";
import { IconButton } from "@astryxdesign/core/IconButton";
import { ProgressBar } from "@astryxdesign/core/ProgressBar";
import { SideNavItem, useSideNavRenderMode } from "@astryxdesign/core/SideNav";
import { Timestamp } from "@astryxdesign/core/Timestamp";
import { Objektikon, Prick } from "@/components/crm/app/kit";
import { usePagar, type Pagarpost } from "@/components/crm/app/pagar/PagarKalla";
import { STANGD_NYCKEL, andel, arStangd, lasStangd, stangda } from "@/lib/crm/pagar";
import { useLocale } from "@/lib/i18n";

/** Raden under rubriken: kundens namn för ett samtal, annars hur långt det kommit. */
const detalj = (p: Pagarpost) => (p.slag === "samtal" ? p.vem || p.hur : p.hur || p.vem);

/** Allt om posten i en mening, för skärmläsare och tips. */
const helText = (p: Pagarpost) => [p.vad, p.vem, p.hur].filter(Boolean).join(", ");

/**
 * Rutan i sidofältet (DESIGN-CRM.md § Skalet, punkt 5; Antons beställning 2026-12-03):
 * det mest aktuella för kunden, i prioritetsordning ett samtal som väntar, en
 * Iris-körning och synken (PagarKalla.tsx). Pågår inget visar den det senaste som
 * blev klart, lugnt, som synkkortet gjorde.
 *
 * Den står i navigeringens flöde UNDER menyn, aldrig ovanpå den (CrmRam.tsx:
 * `crm-navflode`): räcker höjden inte rullar menyn och rutan i sitt eget utrymme.
 * Krysset stänger den till en rad som går att öppna igen, så att det fortfarande
 * syns att något pågår. Valet minns i webbläsaren tills något nytt börjar pågå.
 *
 * Läsrollen ser samma ruta: den leder bara vidare och ändrar ingenting.
 */
export function Pagarkort() {
  const { text } = useLocale();
  const { poster, aktuell, ovriga, pagar, senast } = usePagar();
  const post = aktuell ?? senast;
  const listId = useId();
  const [sparat, setSparat] = useState<string[] | null>(null);
  const [visaFler, setVisaFler] = useState(false);
  const oppnaRef = useRef<HTMLButtonElement>(null);
  const lankRef = useRef<HTMLAnchorElement>(null);
  const flytta = useRef<"stangd" | "oppen" | null>(null);

  useEffect(() => {
    try {
      setSparat(lasStangd(window.localStorage.getItem(STANGD_NYCKEL)));
    } catch {
      /* privat fönster: rutan är öppen */
    }
  }, []);

  const stangd = arStangd(sparat, poster);
  // Något nytt har börjat pågå sedan rutan stängdes: den visas igen, och valet glöms.
  useEffect(() => {
    if (sparat == null || stangd) return;
    setSparat(null);
    try {
      window.localStorage.removeItem(STANGD_NYCKEL);
    } catch {
      /* inget att glömma i */
    }
  }, [sparat, stangd]);

  // Fokus följer med: stängd ruta till raden som öppnar den, öppnad rad till rutans länk.
  useEffect(() => {
    if (flytta.current === "stangd") oppnaRef.current?.focus();
    if (flytta.current === "oppen") lankRef.current?.focus();
    flytta.current = null;
  }, [stangd]);

  if (!post) return null;

  const stang = () => {
    const ids = stangda(poster);
    flytta.current = "stangd";
    setVisaFler(false);
    setSparat(ids);
    try {
      window.localStorage.setItem(STANGD_NYCKEL, JSON.stringify(ids));
    } catch {
      /* utan lagring är rutan stängd tills sidan laddas om */
    }
  };
  const oppna = () => {
    flytta.current = "oppen";
    setSparat(null);
    try {
      window.localStorage.removeItem(STANGD_NYCKEL);
    } catch {
      /* inget att glömma i */
    }
  };

  const igang = post.lage === "pagar";

  if (stangd) {
    const kort =
      pagar > 1
        ? text({ sv: `${pagar} saker pågår`, en: `${pagar} things in progress` })
        : post.vad;
    return (
      <button
        ref={oppnaRef}
        type="button"
        onClick={oppna}
        className="crm-pagar-stangd mx-1 mb-1 flex h-9 w-[calc(100%-0.5rem)] items-center gap-2 rounded-[10px] px-2.5 text-left"
        aria-label={text({ sv: `Visa rutan: ${helText(post)}`, en: `Show the panel: ${helText(post)}` })}
      >
        <Prick ton={post.ton} pulserar={igang} />
        <span className="min-w-0 flex-1 truncate text-[0.8125rem] text-rail-muted">{kort}</span>
        <Icon icon={ChevronUp} size="sm" color="secondary" />
      </button>
    );
  }

  const varde = andel(post.forlopp);
  const under = detalj(post);

  return (
    <div className="crm-pagar crm-synkkort mx-1 mb-1 rounded-[16px]">
      <div className="flex items-start gap-1 py-3 pl-3 pr-1.5">
        <NextLink ref={lankRef} href={post.href} className="crm-pagar-lank min-w-0 flex-1 rounded-[8px] no-underline">
          <span className="flex items-center gap-2">
            <Prick ton={post.ton} pulserar={igang} />
            <span className="min-w-0 flex-1 truncate text-[0.8125rem] font-semibold text-rail-text">{post.vad}</span>
          </span>
          <span className="crm-pagar-detalj mt-1 flex items-center gap-1.5 text-[0.8125rem] text-rail-muted">
            {under ? <span className="min-w-0 truncate">{under}</span> : null}
            {post.tidpunkt ? (
              <span className="ml-auto shrink-0 text-[0.75rem]">
                <Timestamp value={post.tidpunkt} format="relative" isLive hasTooltip={false} />
              </span>
            ) : null}
          </span>
          <span className="sr-only">{text({ sv: `${helText(post)}. Öppna.`, en: `${helText(post)}. Open.` })}</span>
          {igang && post.slag !== "samtal" ? (
            <span className="mt-2 block">
              <ProgressBar
                label={text({ sv: "Förloppet", en: "Progress" })}
                isLabelHidden
                isIndeterminate={varde == null}
                value={post.forlopp?.klara ?? 0}
                max={Math.max(post.forlopp?.totalt ?? 1, 1)}
              />
            </span>
          ) : null}
        </NextLink>
        <IconButton
          label={text({ sv: "Stäng rutan", en: "Close the panel" })}
          tooltip={text({ sv: "Stäng. Rutan visas igen när något nytt börjar.", en: "Close. The panel shows again when something new starts." })}
          icon={<Icon icon={X} size="sm" />}
          variant="ghost"
          size="sm"
          className="crm-pagar-stang shrink-0"
          onClick={stang}
        />
      </div>
      {ovriga.length > 0 ? (
        <div className="crm-pagar-fler px-3 pb-2.5">
          <button
            type="button"
            aria-expanded={visaFler}
            aria-controls={listId}
            onClick={() => setVisaFler((v) => !v)}
            className="crm-pagar-flerknapp rounded-full px-2 py-0.5 text-[0.75rem] font-semibold tabular-nums"
          >
            {visaFler
              ? text({ sv: "Dölj de andra", en: "Hide the others" })
              : ovriga.length === 1
                ? text({ sv: "+1 till", en: "+1 more" })
                : text({ sv: `+${ovriga.length} till`, en: `+${ovriga.length} more` })}
          </button>
          {visaFler ? (
            <ul id={listId} className="mt-1.5 flex flex-col gap-0.5">
              {ovriga.map((p) => (
                <li key={p.id}>
                  <NextLink href={p.href} className="crm-pagar-rad flex items-center gap-2 rounded-[8px] px-1.5 py-1 no-underline">
                    <Prick ton={p.ton} pulserar={p.lage === "pagar"} />
                    <span className="min-w-0 flex-1">
                      <span className="block truncate text-[0.8125rem] text-rail-text">{p.vad}</span>
                      {detalj(p) ? <span className="block truncate text-[0.75rem] text-rail-muted">{detalj(p)}</span> : null}
                    </span>
                  </NextLink>
                </li>
              ))}
            </ul>
          ) : null}
        </div>
      ) : null}
    </div>
  );
}

/**
 * Hopfällt sidofält: rutan är en ikon i menyns form, med det mest aktuella som tips.
 * Står bara när något pågår eller just blev klart.
 */
export function PagarRailpost() {
  const { text } = useLocale();
  const { aktuell } = usePagar();
  if (!aktuell) return null;
  const ton = aktuell.ton === "fara" ? "mineral" : aktuell.ton;
  return (
    <SideNavItem
      label={helText(aktuell)}
      href={aktuell.href}
      icon={
        <span className="relative inline-flex">
          <Objektikon ikon={Activity} ton={ton} storlek={24} />
          {aktuell.lage === "pagar" ? (
            <span className="crm-pagar-railprick">
              <Prick ton="ockra" pulserar />
            </span>
          ) : null}
        </span>
      }
      aria-label={text({ sv: `Pågår: ${helText(aktuell)}`, en: `In progress: ${helText(aktuell)}` })}
    />
  );
}

/**
 * Mobilens toppfält: sidofältet ligger i en meny där, så det som pågår får en egen
 * knapp bredvid sökningen, bara medan något pågår. Den leder dit, som rutan.
 */
export function MobilPagar() {
  const { text } = useLocale();
  const { aktuell } = usePagar();
  const lage = useSideNavRenderMode();
  if (lage !== "topbar" || !aktuell || aktuell.lage !== "pagar") return null;
  return (
    <span className="relative inline-flex">
      <IconButton
        label={text({ sv: `Pågår: ${helText(aktuell)}`, en: `In progress: ${helText(aktuell)}` })}
        icon={<Icon icon={Activity} size="sm" />}
        variant="ghost"
        size="md"
        href={aktuell.href}
      />
      <span aria-hidden className="crm-pagar-railprick">
        <Prick ton="ockra" pulserar />
      </span>
    </span>
  );
}
