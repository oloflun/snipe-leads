"use client";

// Samma stilar som skalet (CrmRam.tsx): Astryx, Snajps tema och CRM:ets klasser.
import "@astryxdesign/core/reset.css";
import "@astryxdesign/core/astryx.css";
import "@/lib/crm/astryx/snajp.css";
import "@/components/crm/app/crm.css";
import "@/components/crm/app/konto/konto.css";

import { useEffect, useRef } from "react";
import Image from "next/image";
import NextLink from "next/link";
import { InternationalizationProvider } from "@astryxdesign/core/i18n";
import { LinkProvider } from "@astryxdesign/core/Link";
import svSE from "@astryxdesign/core/locales/sv-SE.generated.js";
import { Theme } from "@astryxdesign/core/theme";
import { Logo } from "@/components/Logo";
import { snajpTheme } from "@/lib/crm/astryx/snajp";
import { ASTRYX_SVENSKA } from "@/lib/crm/astryx/svenska";
import { useLocale } from "@/lib/i18n";
import { colorScheme, dataTheme, type Tema } from "@/lib/tema";

/**
 * NYTT MÖNSTER (steg 5.17): en sida UTANFÖR skalet, i skalets form. Inloggningen,
 * återställningen, onboardingen och offlinebeskedet har ingen navigering att visa,
 * men ska se ut som samma produkt: den marinblå tvätten i fasta `--rail`-tokens,
 * Snajps logga i papperston överst, och innehållet som ett upphöjt blad (radie 24,
 * hårlinje, mjuk skugga) som i `CrmRam`.
 *
 * - `foto` (inloggningen, SK-130): Göteborgsfotot över hela skärmen från 900 px,
 *   med rubriken direkt på fotot och bladet till höger. Under 900 px är fotot ett
 *   band överst och bladet ligger under det med rundade övre hörn.
 * - Utan `foto`: loggan och `hoger` (till exempel Logga ut) i en rad överst, och
 *   bladet centrerat, `smal` (480 px) eller `bred` (960 px).
 *
 * Ramen bär Astryx tema och språk själv, som skalet: sidorna ligger inte under
 * `CrmRam`. Temat följer samma cookie som resten av appen (`tema` från servern).
 */
export function KontoRam({
  tema,
  foto,
  bredd = "smal",
  hoger,
  startsida = "/",
  children
}: Readonly<{
  tema: Tema;
  /** Inloggningens foto med rubriken på. Bladet blir då en spalt till höger. */
  foto?: { rubrik: React.ReactNode; kredit: string };
  bredd?: "smal" | "bred";
  /** Det som står till höger om loggan (utan foto). */
  hoger?: React.ReactNode;
  /** Vart loggan leder. */
  startsida?: string;
  children: React.ReactNode;
}>) {
  const { locale, text } = useLocale();
  const morkt = tema === "morkt";
  const logga = (
    <NextLink href={startsida} aria-label={text({ sv: "Snajp, till startsidan", en: "Snajp, back to home" })} className="crm-konto-logga">
      <Logo tone="paper" />
    </NextLink>
  );

  return (
    <TemaVakt tema={tema}>
      {/* Aldrig mode="system": då tar Astryx bort <html data-theme>, som Snajps mörka läge läser. */}
      <Theme theme={snajpTheme} mode={morkt ? "dark" : "light"}>
        <InternationalizationProvider
          locale={locale === "sv" ? "sv-SE" : "en"}
          messages={{ "sv-SE": svSE }}
          overrides={{ "sv-SE": ASTRYX_SVENSKA }}
        >
          <LinkProvider component={NextLink}>
            {foto ? (
              <main className="crm-konto relative flex flex-col min-[900px]:block">
                <div className="relative h-[clamp(240px,40svh,400px)] overflow-hidden min-[900px]:fixed min-[900px]:inset-0 min-[900px]:h-auto">
                  <Image
                    src="/photos/goteborg-golden.webp"
                    alt=""
                    fill
                    priority
                    sizes="100vw"
                    className="object-cover object-[50%_78%] min-[900px]:object-[50%_60%]"
                  />
                  <div aria-hidden className="crm-konto-fotoband-topp pointer-events-none absolute inset-x-0 top-0 h-28" />
                  <div aria-hidden className="crm-konto-fotoband pointer-events-none absolute inset-0" />
                  <div className="crm-rail absolute left-5 top-5 min-[900px]:left-[clamp(24px,3vw,48px)] min-[900px]:top-[clamp(24px,3vw,40px)]">
                    {logga}
                  </div>
                  <div className="absolute bottom-10 left-5 right-5 min-[900px]:bottom-[clamp(40px,9vh,96px)] min-[900px]:left-[clamp(24px,3vw,48px)] min-[900px]:right-[calc(clamp(400px,34vw,480px)+clamp(72px,9vw,144px))]">
                    <h1 className="font-display text-[clamp(2.25rem,10vw,3.5rem)] font-light leading-[1] tracking-[-0.02em] text-rail-text min-[900px]:text-[clamp(3rem,6.4vw,6rem)]">
                      {foto.rubrik}
                    </h1>
                  </div>
                </div>
                <div className="relative z-10 -mt-6 flex flex-1 flex-col min-[900px]:mt-0 min-[900px]:flex-row min-[900px]:min-h-[100svh] min-[900px]:items-stretch min-[900px]:justify-end min-[900px]:p-2">
                  <section
                    data-form="spalt"
                    className="crm-konto-blad flex w-full flex-1 flex-col px-5 pb-8 pt-7 min-[900px]:flex-none min-[900px]:w-[clamp(400px,34vw,480px)] min-[900px]:p-[clamp(28px,3vw,44px)]"
                  >
                    <div className="flex flex-1 flex-col justify-center">{children}</div>
                    <p className="mt-8 text-[0.8125rem] text-ink-muted">{foto.kredit}</p>
                  </section>
                </div>
              </main>
            ) : (
              <div className="crm-konto flex flex-col">
                <header className="crm-rail flex min-h-16 items-center justify-between gap-4 px-4 py-3 sm:px-6">
                  {logga}
                  {hoger ? <div className="flex items-center gap-2">{hoger}</div> : null}
                </header>
                <main className="flex flex-1 justify-center px-2 pb-2 sm:px-4 sm:pb-4">
                  <div
                    className={`crm-konto-blad w-full self-start px-5 py-7 sm:px-8 sm:py-9 ${bredd === "bred" ? "max-w-[960px]" : "mt-[8vh] max-w-[480px]"}`}
                  >
                    {children}
                  </div>
                </main>
              </div>
            )}
          </LinkProvider>
        </InternationalizationProvider>
      </Theme>
    </TemaVakt>
  );
}

/**
 * Astryx rot-tema tar bort `<html data-theme>` när det avmonteras, och Snajps mörka
 * läge bor i just det attributet. Samma vakt som `TemaVakt` i CrmRam.tsx, upprepad
 * här för att sidorna utanför skalet inte ska behöva ladda hela skalet: den sätter
 * tillbaka temat efter att Astryx städat.
 */
function TemaVakt({ tema, children }: Readonly<{ tema: Tema; children: React.ReactNode }>) {
  const senaste = useRef(tema);
  useEffect(() => {
    senaste.current = tema;
  }, [tema]);
  useEffect(
    () => () => {
      window.setTimeout(() => {
        const rot = document.documentElement;
        const varde = dataTheme(senaste.current);
        if (varde) rot.setAttribute("data-theme", varde);
        else rot.removeAttribute("data-theme");
        rot.style.colorScheme = colorScheme(senaste.current);
      }, 0);
    },
    []
  );
  return children;
}
