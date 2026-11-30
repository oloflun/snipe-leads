"use client";

import Image from "next/image";
import { X } from "lucide-react";
import { useEffect, useRef, useState } from "react";
import { SupportChat } from "@/components/snajp/SupportChat";
import type { TenantLogo } from "@/lib/tenants";
import { absolutAdress } from "@/lib/tenants/widget";
import { useLocale } from "@/lib/i18n";
import { bestandigtSessionsId } from "@/lib/sessionslagring";

/**
 * Widgetens innehåll — det som renderas INUTI iframen på kundens sajt.
 *
 * Klientkomponent av tre skäl: sessionsidentiteten bor i webbläsarens lagring
 * (egen nyckel per kund, så två kunders widgetar i samma webbläsare aldrig
 * delar samtal), stängknappen och Esc talar med föräldrasidan via postMessage
 * (public/widget.js lyssnar och fäller ihop panelen), och föräldern säger
 * till när panelen öppnats så att markören kan ställas i skrivfältet.
 *
 * Meddelandena till föräldern bär ingen kunddata: en typ, och för äldre
 * kopior av widget.js en färg och inbjudans text. Därför targetOrigin "*" —
 * kundens sajt-origin är inte känd härifrån, och det enda en tjuvlyssnare kan
 * läsa är det vi ändå visar öppet.
 */
export type EmbedYtaProps = {
  slug: string;
  /** Namnet besökaren ser (kundens varumärke). */
  namn: string;
  logo: TenantLogo;
  /** Accentfärgen som CSS-värde. Läses bara av widget.js från före 2026-11-30. */
  farg: string;
  /** Pratbubblan som frågar först. Samma sak: bara för äldre widget.js. */
  inbjudan?: { rubrik: string; text: string };
  /** Kundens integritetspolicy: hel adress, eller sökväg på kundens sajt. */
  integritetspolicy?: string;
  /** Kundens hemsida — reserv när sajten widgeten ligger på inte går att läsa ut. */
  webbplats: string;
};

function embedSessionId(slug: string): string {
  // Kastar aldrig: i en iframe med blockerad tredjepartslagring föll hela
  // widgeten här (lib/sessionslagring.ts). Delas mellan flikar och gäller
  // ett dygn efter senaste besöket.
  return bestandigtSessionsId(`snajp.embed.session.${slug}`);
}

function tillForaldern(data: Record<string, string>) {
  if (window.parent !== window) {
    window.parent.postMessage(data, "*");
  }
}

/** Sajten widgeten är inbäddad på, eller null när webbläsaren inte säger det. */
function vardsajt(): string | null {
  try {
    if (document.referrer) return new URL(document.referrer).origin;
  } catch {
    // Trasig referrer: prova nästa källa.
  }
  return window.location.ancestorOrigins?.[0] ?? null;
}

export function EmbedYta({ slug, namn, logo, farg, inbjudan, integritetspolicy, webbplats }: EmbedYtaProps) {
  const { text } = useLocale();
  const rotRef = useRef<HTMLDivElement>(null);
  // Sessionen skapas först på klienten — servern känner ingen identitet, och
  // utan vakten hade SSR och klient renderat olika props (hydreringskrock).
  const [session, setSession] = useState<string | null>(null);
  const [policy, setPolicy] = useState<string | null>(null);
  useEffect(() => {
    setSession(embedSessionId(slug));
    // En sökväg ("/integritetspolicy") räknas från sajten widgeten ligger på,
    // så att länken följer med när kunden byter domän.
    setPolicy(absolutAdress(integritetspolicy, vardsajt() ?? webbplats) ?? null);
    tillForaldern({
      typ: "snajp:redo",
      farg,
      ...(inbjudan
        ? { inbjudanRubrik: inbjudan.rubrik, inbjudanText: inbjudan.text }
        : {})
    });
  }, [slug, farg, inbjudan, integritetspolicy, webbplats]);

  useEffect(() => {
    // Esc stänger chatten även när fokus står HÄR inne: tangenttryckningar i
    // en iframe når aldrig föräldrasidans lyssnare. En öppen meny (Meny,
    // Dataskydd) stänger sig själv på samma tangent och går före.
    function vidTangent(event: KeyboardEvent) {
      if (event.key !== "Escape" || event.defaultPrevented) return;
      if (rotRef.current?.querySelector("[aria-expanded='true']")) return;
      tillForaldern({ typ: "snajp:stang", tangent: "1" });
    }
    // Panelen öppnades: ställ markören i skrivfältet, om föräldern ber om det
    // (bara där det finns ett riktigt tangentbord, se widget.js).
    function vidMeddelande(event: MessageEvent) {
      if (event.source !== window.parent || !event.data || typeof event.data !== "object") return;
      const data = event.data as { typ?: unknown; fokus?: unknown };
      if (data.typ === "snajp:oppnad" && data.fokus === true) {
        rotRef.current?.querySelector<HTMLTextAreaElement>("textarea")?.focus({ preventScroll: true });
      }
    }
    document.addEventListener("keydown", vidTangent);
    window.addEventListener("message", vidMeddelande);
    return () => {
      document.removeEventListener("keydown", vidTangent);
      window.removeEventListener("message", vidMeddelande);
    };
  }, []);

  const morkt = logo.background === "dark";

  return (
    <div ref={rotRef} className="embed-yta flex h-dvh min-h-0 flex-col bg-paper">
      <header className={morkt ? "bg-ink" : "border-b border-ink/10 bg-paper"}>
        <div className="flex items-center justify-between gap-3 py-1.5 pl-4 pr-1.5">
          <Image
            src={logo.src}
            alt={logo.alt}
            width={logo.width}
            height={logo.height}
            priority
            className="h-8 w-auto"
          />
          <div className="flex items-center gap-1">
            <span className={morkt ? "kicker text-paper-subtle" : "kicker text-mineral"}>
              Powered by Snajp
            </span>
            <button
              type="button"
              onClick={() => tillForaldern({ typ: "snajp:stang" })}
              // 44 px: på en telefon är krysset enda vägen ut ur chatten.
              className={
                "focus-ring inline-flex h-11 w-11 items-center justify-center rounded-full transition-colors " +
                (morkt ? "text-paper hover:bg-paper/10" : "text-ink hover:bg-ink/5")
              }
              aria-label={text({ sv: "Stäng chatt", en: "Close chat" })}
            >
              <X className="h-5 w-5" aria-hidden />
            </button>
          </div>
        </div>
      </header>

      <div className="min-h-0 flex-1">
        {session ? <SupportChat tenant={slug} session={session} layout="fyll" /> : null}
      </div>

      {/* Står synligt under skrivfältet, inte bakom en meny: besökaren ska ha
          läst det INNAN något skrivs. Kunden är personuppgiftsansvarig, så
          länken går till deras policy. Den fullständiga texten finns kvar
          under Meny › Dataskydd. */}
      <p className="shrink-0 bg-paper2/40 px-5 pb-3 text-[0.75rem] leading-[1.35] text-ink-subtle">
        {text({
          sv: "Chatten använder AI. Dela inte känsliga personuppgifter.",
          en: "This chat uses AI. Do not share sensitive personal data."
        })}{" "}
        {policy ? (
          <a
            href={policy}
            target="_blank"
            rel="noopener"
            className="focus-ring rounded-[2px] text-ink-muted underline underline-offset-2 hover:text-ink"
          >
            {text({ sv: "Integritetspolicy", en: "Privacy policy" })}
          </a>
        ) : null}
      </p>
    </div>
  );
}
