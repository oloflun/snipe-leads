"use client";

/* design · pre-emit critique: P4 H5 E4 S4 R5 V3
 * Komponentomfång: ingen sidstruktur. Formen är Livrustningswidgetens (public/widget.js:
 * etiketten, den runda knappen, panelen 380×600) i Snajps egna token, ingen ny riktning. */

import dynamic from "next/dynamic";
import Image from "next/image";
import { usePathname } from "next/navigation";
import { useCallback, useEffect, useRef, useState } from "react";
import { SupportChat } from "@/components/snajp/SupportChat";
import { useLocale, type Localized } from "@/lib/i18n";
import { bestandigtSessionsId } from "@/lib/sessionslagring";
import { chattknappPaSidan } from "@/lib/snajp/chattknapp";
import type { Startchatt } from "@/lib/snajp/startchatt";
import { cn } from "@/lib/utils";

/**
 * Chattknappen i hörnet på Snajps sidor (Sebbes beställning 2026-12-08): en rad
 * "Har du någon fråga?" ovanför en rund knapp, som öppnar Snajps supportchatt.
 *
 * Två lägen:
 * - Utan `oppna` (marknadssidorna, inloggningen, demon): knappen öppnar en egen
 *   panel med `SupportChat` mot tenanten `snajp`, som `/chat/snajp` gör. Samtalet
 *   bär ett beständigt sessions-id, så att det finns kvar efter en omladdning.
 * - Med `oppna` (inloggad med hjälp, CrmRam): knappen öppnar Hjälprutan, den
 *   inloggade supportagenten med kontext till kontot. En andra chatt bredvid den
 *   hade gett två svar på samma fråga.
 *
 * På marknadssidorna, bakom CHATT_HJALP_PA (uppgift 4.5), väljer layouten läget ur
 * sessionen: den inloggade får Hjälprutan i hörnet, den anonyma den egna panelen
 * med en länk till inloggningen (`ChattKnappPaSidan`).
 *
 * Aldrig på kundens domän (layouten monterar den inte där) och aldrig i
 * `/embed` eller `/chat`, som själva är chatten.
 */

export const CHATTKNAPP_ETIKETT: Localized = { sv: "Har du någon fråga?", en: "Got a question?" };

const TEXT = {
  oppna: { sv: "Öppna chatten med Snajps support", en: "Open chat with Snajp support" },
  stang: { sv: "Stäng chatten", en: "Close chat" },
  rubrik: { sv: "Snajps support", en: "Snajp support" },
  ai: {
    sv: "Chatten använder AI. Dela inte känsliga personuppgifter.",
    en: "This chat uses AI. Do not share sensitive personal data."
  },
  policy: { sv: "Integritetspolicy", en: "Privacy policy" },
  // Uppgift 4.5: bara för den anonyma besökaren, bakom CHATT_HJALP_PA.
  kundfraga: { sv: "Kund hos Snajp?", en: "Already a Snajp customer?" },
  loggaIn: { sv: "Logga in för hjälp med ditt konto", en: "Sign in for help with your account" }
} satisfies Record<string, Localized>;

/**
 * Hjälprutan laddas först när den inloggade öppnar den. Den är stor, och med en vanlig import
 * hade den följt med i varje marknadssidas paket, också när brytaren är av och ingen ser den.
 */
const HjalpRuta = dynamic(() => import("@/components/snajp/HjalpRuta").then((m) => m.HjalpRuta), { ssr: false });

/** Sessionen för chatten i hörnet. Skild från demons och widgetens, så att samtalen inte blandas. */
const SESSIONSNYCKEL = "snajp.sajtchatt.session";

/**
 * Layoutens variant: hoppar över sidorna ovan.
 *
 * `lage` sätts av rotlayouten ur serverns session (lib/snajp/startchattServer.ts,
 * uppgift 4.5). "som_i_dag" (brytaren CHATT_HJALP_PA av) är hörnet som förut.
 * "hjalp": den inloggade kunden får hjälprutan, samma som i appen. "anonym": den
 * publika chatten med en länk till inloggningen.
 */
export function ChattKnappPaSidan({ lage = "som_i_dag", lasare = false }: Readonly<{ lage?: Startchatt; lasare?: boolean }>) {
  const sokvag = usePathname();
  if (!chattknappPaSidan(sokvag)) return null;
  return <Hornchatt lage={lage} lasare={lasare} />;
}

/** Hörnet i ett givet läge, utan sidregeln (förhandsvisningen app/forhandsvisning/startchatt visar varje läge). */
export function Hornchatt({ lage, lasare = false }: Readonly<{ lage: Startchatt; lasare?: boolean }>) {
  const [hjalpOppen, setHjalpOppen] = useState(false);
  const stangHjalp = useCallback(() => setHjalpOppen(false), []);
  if (lage !== "hjalp") return <ChattKnapp inloggningslank={lage === "anonym"} />;
  return (
    <>
      {lage === "hjalp" && hjalpOppen ? <HjalpRuta plats="horn" lasare={lasare} onStang={stangHjalp} /> : null}
      <ChattKnapp oppna={() => setHjalpOppen(true)} dold={hjalpOppen} />
    </>
  );
}

const IKON_BUBBLA = (
  <svg className="chattknapp-bubbla" aria-hidden width="26" height="26" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round">
    <path d="M21 15a2 2 0 0 1-2 2H7l-4 4V5a2 2 0 0 1 2-2h14a2 2 0 0 1 2 2z" />
  </svg>
);
const IKON_KRYSS = (
  <svg className="chattknapp-kryss" aria-hidden width="24" height="24" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round">
    <path d="M18 6 6 18M6 6l12 12" />
  </svg>
);

export function ChattKnapp({
  oppna,
  dold = false,
  inloggningslank = false
}: Readonly<{
  oppna?: () => void;
  dold?: boolean;
  /** Uppgift 4.5: en rad i panelens fot som leder den anonyma besökaren till inloggningen. */
  inloggningslank?: boolean;
}>) {
  const { text } = useLocale();
  const [oppen, setOppen] = useState(false);
  // Chatten monteras först vid första öppningen och står sedan kvar, så att en stängd
  // och återöppnad panel visar samma samtal utan ny hämtning.
  const [session, setSession] = useState<string | null>(null);
  // Etiketten tonar in efter en stund, som widgetens: den ska inte tävla med sidans första intryck.
  const [synlig, setSynlig] = useState(false);
  const knappRef = useRef<HTMLButtonElement>(null);
  const panelRef = useRef<HTMLDivElement>(null);

  useEffect(() => {
    const t = window.setTimeout(() => setSynlig(true), 600);
    return () => window.clearTimeout(t);
  }, []);

  const vaxla = useCallback(() => {
    if (oppna) {
      oppna();
      return;
    }
    setOppen((nu) => {
      if (!nu && !session) setSession(bestandigtSessionsId(SESSIONSNYCKEL));
      return !nu;
    });
  }, [oppna, session]);

  // Fokus tillbaka till knappen när panelen stängts, efter renderingen: på en liten skärm är
  // knappen dold medan chatten är öppen och kan inte ta fokus i samma stund.
  const fokusTillbaka = useRef(false);
  const stang = useCallback(() => {
    fokusTillbaka.current = true;
    setOppen(false);
  }, []);
  useEffect(() => {
    if (oppen || !fokusTillbaka.current) return;
    fokusTillbaka.current = false;
    knappRef.current?.focus({ preventScroll: true });
  }, [oppen]);

  // Escape stänger, men inte när en meny eller ruta i chatten är öppen (som EmbedYta).
  useEffect(() => {
    if (!oppen) return;
    function vidTangent(event: KeyboardEvent) {
      if (event.key !== "Escape" || event.defaultPrevented) return;
      if (panelRef.current?.querySelector("[aria-expanded='true']")) return;
      stang();
    }
    document.addEventListener("keydown", vidTangent);
    // Markören i skrivfältet, bara där det finns ett riktigt tangentbord (en telefon hade fällt upp sitt).
    if (window.matchMedia("(hover: hover) and (pointer: fine)").matches) {
      const t = window.setTimeout(() => panelRef.current?.querySelector<HTMLTextAreaElement>("textarea")?.focus({ preventScroll: true }), 260);
      return () => {
        window.clearTimeout(t);
        document.removeEventListener("keydown", vidTangent);
      };
    }
    return () => document.removeEventListener("keydown", vidTangent);
  }, [oppen, stang]);

  if (dold) return null;

  return (
    <div className={cn("chattknapp", oppen && "chattknapp-oppen", synlig && "chattknapp-synlig")}>
      {oppna ? null : (
        <div
          ref={panelRef}
          role="dialog"
          aria-label={text(TEXT.rubrik)}
          aria-hidden={!oppen}
          // `inert` när den är stängd: inget i den nås med tabb.
          {...(oppen ? {} : { inert: true })}
          className="chattknapp-panel flex flex-col overflow-hidden bg-paper text-ink"
        >
          <header className="flex shrink-0 items-center justify-between gap-3 border-b border-ink/10 py-1.5 pl-4 pr-1.5">
            <Image src="/snajp-logo-v2-black.svg" alt="Snajp" width={60} height={24} className="chattknapp-logo h-6 w-auto" />
            <button
              type="button"
              onClick={stang}
              className="focus-ring inline-flex h-11 w-11 items-center justify-center rounded-full text-ink transition-colors hover:bg-ink/5"
              aria-label={text(TEXT.stang)}
            >
              {IKON_KRYSS}
            </button>
          </header>
          <div className="min-h-0 flex-1">
            {session ? <SupportChat tenant="snajp" session={session} layout="fyll" /> : null}
          </div>
          <p className="shrink-0 bg-paper2/40 px-5 pb-3 pt-1 text-[0.75rem] leading-[1.35] text-ink-subtle">
            {inloggningslank ? (
              <span className="mb-1 block text-[0.8125rem] text-ink-muted">
                {text(TEXT.kundfraga)}{" "}
                <a href="/login" className="focus-ring rounded-[2px] font-medium text-ink underline underline-offset-2 hover:text-ink-muted">
                  {text(TEXT.loggaIn)}
                </a>
              </span>
            ) : null}
            {text(TEXT.ai)}{" "}
            <a href="/integritetspolicy" className="focus-ring rounded-[2px] text-ink-muted underline underline-offset-2 hover:text-ink">
              {text(TEXT.policy)}
            </a>
          </p>
        </div>
      )}

      {/* Etiketten: en vanlig knapp för musen, dold för skärmläsaren (den runda knappen bär samma namn). */}
      <button type="button" className="chattknapp-etikett" onClick={vaxla} aria-hidden tabIndex={-1}>
        {text(CHATTKNAPP_ETIKETT)}
      </button>

      <button
        ref={knappRef}
        type="button"
        className="chattknapp-rund focus-ring"
        onClick={vaxla}
        aria-label={oppen ? text(TEXT.stang) : text(TEXT.oppna)}
        aria-expanded={oppna ? undefined : oppen}
        aria-haspopup="dialog"
      >
        {IKON_BUBBLA}
        {IKON_KRYSS}
      </button>
    </div>
  );
}
