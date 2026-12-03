"use client";

import "@/components/crm/app/pagar/pagar.css";
import { useEffect, useId, useLayoutEffect, useRef, useState } from "react";
import NextLink from "next/link";
import { Activity, ChevronUp, X } from "lucide-react";
import { Icon } from "@astryxdesign/core/Icon";
import { IconButton } from "@astryxdesign/core/IconButton";
import { ProgressBar } from "@astryxdesign/core/ProgressBar";
import { SideNavItem, useSideNavRenderMode } from "@astryxdesign/core/SideNav";
import { Objektikon, Prick } from "@/components/crm/app/kit";
import { usePagar, type Pagarpost } from "@/components/crm/app/pagar/PagarKalla";
import { andel, rymsRutan } from "@/lib/crm/pagar";
import { useLocale } from "@/lib/i18n";

/** Raden under rubriken: kundens namn för ett samtal, annars hur långt det kommit. */
const detalj = (p: Pagarpost) => (p.slag === "samtal" ? p.vem || p.hur : p.hur || p.vem);

/** Allt om posten i en mening, för skärmläsare och tips. */
const helText = (p: Pagarpost) => [p.vad, p.vem, p.hur].filter(Boolean).join(", ");

/** Rutans och radens id, så att fokus kan följa med mellan flödet och foten. */
const LANK_ID = "crm-pagar-lank";
const RAD_ID = "crm-pagar-rad";
const fokus = (id: string) => window.requestAnimationFrame(() => document.getElementById(id)?.focus());

/** Rutans höjd innan den mätts: rubrik, detalj och stapel. */
const UPPSKATTAD_HOJD = 104;

/**
 * Rutans innehåll, i flödet under menyn och utfälld i foten: det mest aktuella,
 * detaljen hel på en egen rad (ett tal eller ett namn kapas aldrig, namn radbryts),
 * stapeln medan något går, "+N till" och krysset. Tiden står på sidan man kommer till.
 */
function Kort({ efterStang }: Readonly<{ efterStang?: () => void }>) {
  const { text } = useLocale();
  const { aktuell, ovriga, senast, stang } = usePagar();
  const post = aktuell ?? senast;
  const listId = useId();
  const [visaFler, setVisaFler] = useState(false);
  if (!post) return null;
  const igang = post.lage === "pagar";
  const varde = andel(post.forlopp);
  const under = detalj(post);

  return (
    <div className="crm-pagar crm-synkkort mx-1 mb-1 rounded-[16px]">
      <div className="flex items-start gap-1 py-3 pl-3 pr-1.5">
        <NextLink id={LANK_ID} href={post.href} className="crm-pagar-lank min-w-0 flex-1 rounded-[8px] no-underline">
          <span className="flex items-start gap-2">
            <span className="mt-[5px] inline-flex">
              <Prick ton={post.ton} pulserar={igang} />
            </span>
            <span className="crm-pagar-text min-w-0 flex-1 text-[0.8125rem] font-semibold text-rail-text">{post.vad}</span>
          </span>
          {under ? <span className="crm-pagar-text crm-pagar-detalj mt-1 block pl-4 text-[0.8125rem] tabular-nums text-rail-muted">{under}</span> : null}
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
          className="shrink-0"
          onClick={() => {
            stang();
            efterStang?.();
            fokus(RAD_ID);
          }}
        />
      </div>
      {ovriga.length > 0 ? (
        <div className="px-3 pb-2.5">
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
                  <NextLink href={p.href} className="crm-pagar-rad flex items-start gap-2 rounded-[8px] px-1.5 py-1 no-underline">
                    <span className="mt-[5px] inline-flex">
                      <Prick ton={p.ton} pulserar={p.lage === "pagar"} />
                    </span>
                    <span className="min-w-0 flex-1">
                      <span className="crm-pagar-text block text-[0.8125rem] text-rail-text">{p.vad}</span>
                      {detalj(p) ? <span className="crm-pagar-text block text-[0.75rem] tabular-nums text-rail-muted">{detalj(p)}</span> : null}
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
 * Rutan i sidofältet (DESIGN-CRM.md § Skalet, punkt 5; Antons beställning 2026-12-03):
 * det mest aktuella för kunden, i prioritetsordning ett samtal som väntar, en
 * Iris-körning och synken (PagarKalla.tsx). Pågår inget visar den det senaste som
 * blev klart, lugnt, som synkkortet gjorde.
 *
 * Den står i navigeringens flöde UNDER menyn, aldrig ovanpå den (CrmRam.tsx:
 * `crm-navflode`), och bara när den ryms där. Annars, och när den stängts, står den
 * som en rad i sidofältets fot (`PagarFotrad`) och menyn rullar i sitt eget utrymme.
 *
 * Läsrollen ser samma ruta: den leder bara vidare och ändrar ingenting.
 */
export function Pagarkort() {
  const { aktuell, senast, stangd, ryms, setRyms } = usePagar();
  const post = aktuell ?? senast;
  const plats = useRef<HTMLDivElement>(null);
  const hojd = useRef(UPPSKATTAD_HOJD);

  // Mät om menyn och rutan ryms i navigeringens synliga höjd, och mät om när någon av dem ändras.
  const synlig = Boolean(post) && !stangd;
  useLayoutEffect(() => {
    const el = plats.current;
    if (!el || !synlig) return;
    const flode = el.closest(".crm-navflode");
    const yta = flode?.parentElement;
    if (!flode || !yta) return;
    const mat = () => {
      const kort = el.firstElementChild as HTMLElement | null;
      if (kort) hojd.current = kort.offsetHeight;
      const meny = flode.querySelector<HTMLElement>(".crm-navniva");
      const stil = window.getComputedStyle(yta);
      const inre = yta.clientHeight - parseFloat(stil.paddingTop || "0") - parseFloat(stil.paddingBottom || "0");
      setRyms(rymsRutan(meny?.offsetHeight ?? 0, hojd.current, inre));
    };
    mat();
    const ro = new ResizeObserver(mat);
    ro.observe(yta);
    const foljMenyn = () => {
      const meny = flode.querySelector<HTMLElement>(".crm-navniva");
      if (meny) ro.observe(meny);
    };
    foljMenyn();
    // Menyns nivå byts ut (kategorierna, en kategoris poster): följ den nya.
    const mo = new MutationObserver(() => {
      foljMenyn();
      mat();
    });
    mo.observe(flode, { childList: true });
    return () => {
      ro.disconnect();
      mo.disconnect();
    };
  }, [synlig, setRyms]);

  if (!synlig) return null;
  return <div ref={plats}>{ryms ? <Kort /> : null}</div>;
}

/**
 * Rutan som en rad i sidofältets fot: när den stängts, och när den inte ryms under
 * menyn (låg skärm). Pricken, en kort text och en pil. Stängd öppnar raden rutan
 * igen; när den inte ryms fälls den ut här i foten, och menyn rullar.
 */
export function PagarFotrad() {
  const { text } = useLocale();
  const { aktuell, senast, pagar, stangd, ryms, oppna } = usePagar();
  const post = aktuell ?? senast;
  const [utfalld, setUtfalld] = useState(false);
  // Ryms rutan igen, eller stängs den, fälls foten ihop.
  useEffect(() => {
    if (ryms || stangd) setUtfalld(false);
  }, [ryms, stangd]);

  if (!post || (!stangd && ryms)) return null;
  if (!stangd && utfalld) return <Kort efterStang={() => setUtfalld(false)} />;

  const igang = post.lage === "pagar";
  const kort = pagar > 1 ? text({ sv: `${pagar} saker pågår`, en: `${pagar} things in progress` }) : post.vad;
  return (
    <button
      id={RAD_ID}
      type="button"
      onClick={() => {
        if (stangd) oppna();
        // Ryms den inte under menyn fälls den ut här i foten.
        if (!ryms) setUtfalld(true);
        fokus(LANK_ID);
      }}
      className="crm-pagar-stangd mx-1 flex h-9 w-[calc(100%-0.5rem)] items-center gap-2 rounded-[10px] px-2.5 text-left"
      aria-label={text({ sv: `Visa rutan: ${helText(post)}`, en: `Show the panel: ${helText(post)}` })}
    >
      <Prick ton={post.ton} pulserar={igang} />
      <span className="min-w-0 flex-1 truncate text-[0.8125rem] text-rail-muted">{kort}</span>
      <Icon icon={ChevronUp} size="sm" color="secondary" />
    </button>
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
 * Loggan krymper aldrig för den (pagar.css): arbetsytans namn kortas i stället.
 */
export function MobilPagar() {
  const { text } = useLocale();
  const { aktuell } = usePagar();
  const lage = useSideNavRenderMode();
  if (lage !== "topbar" || !aktuell || aktuell.lage !== "pagar") return null;
  return (
    <span className="relative inline-flex shrink-0">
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
