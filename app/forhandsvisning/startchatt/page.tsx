"use client";

import Image from "next/image";
import { useEffect, useState } from "react";
import { Hornchatt } from "@/components/snajp/ChattKnapp";
import { glomHjalpArenden } from "@/components/snajp/HjalpRuta";
import { useLocale, type Locale, type Localized } from "@/lib/i18n";
import type { Startchatt } from "@/lib/snajp/startchatt";
import { cn } from "@/lib/utils";

/**
 * Förhandsvisning av chatten i hörnet på startsidan (uppgift 4.5), utan databas och
 * utan inloggning. Rotlayoutens egen knapp står inte här (lib/snajp/chattknapp.ts);
 * sidan monterar hörnet i det läge den visar, som layouten gör ur sessionen.
 *
 * `fetch` mot `/api/snajp-support/...` fångas i sidan och besvaras med påhittade
 * värden. Varje läge nås med `?lage=`, och panelen öppnas av sig själv:
 *
 *   som_i_dag      brytaren CHATT_HJALP_PA av: den publika chatten som förut
 *   anonym         brytaren på, utan inloggning: den publika chatten med länken till inloggningen
 *   anonym_samtal  samma, efter att besökaren sagt sig vara en kund: ett allmänt svar, ingen kontoinsyn
 *   inloggad       brytaren på, inloggad kund: hjälprutan i hörnet
 *   lasare         inloggad med läsrollen: hjälprutan med läsrollens spärrar
 */

type Lage = "som_i_dag" | "anonym" | "anonym_samtal" | "inloggad" | "lasare";

const LAGEN: { lage: Lage; namn: Localized }[] = [
  { lage: "som_i_dag", namn: { sv: "Brytaren av", en: "Switch off" } },
  { lage: "anonym", namn: { sv: "Anonym besökare", en: "Anonymous visitor" } },
  { lage: "anonym_samtal", namn: { sv: "Anonym, uppger en kund", en: "Anonymous, claims a customer" } },
  { lage: "inloggad", namn: { sv: "Inloggad kund", en: "Signed-in customer" } },
  { lage: "lasare", namn: { sv: "Inloggad, läsrollen", en: "Signed in, read access" } }
];

const HORNLAGE: Record<Lage, Startchatt> = {
  som_i_dag: "som_i_dag",
  anonym: "anonym",
  anonym_samtal: "anonym",
  inloggad: "hjalp",
  lasare: "hjalp"
};

const T = {
  rubrik: { sv: "Chatten på startsidan", en: "The chat on the home page" },
  ingress: {
    sv: "Kuliss för startsidan. Chatten står nere till höger, i det läge som valts nedan.",
    en: "Stand-in for the home page. The chat sits in the lower right, in the state chosen below."
  },
  lage: { sv: "Läge i förhandsvisningen", en: "Preview state" }
} satisfies Record<string, Localized>;

/** Ett påhittat samtal: besökaren säger sig vara en kund, och den publika chatten svarar allmänt. */
const SAMTAL: Record<Locale, { id: string; author: "customer" | "agent"; content: string }[]> = {
  sv: [
    { id: "f1", author: "customer", content: "Hej! Jag är från Exempelbolaget AB. Hur många körningar har vi kvar den här månaden?" },
    {
      id: "f2",
      author: "agent",
      content:
        "Härifrån kan jag inte se något konto, så jag kan inte svara på vad ni har kvar. Logga in, så öppnas hjälpen med ditt kontos läge i hörnet. Allmänt gäller att varje paket har ett antal körningar per månad, och att du ser vad som återstår under Leads."
    }
  ],
  en: [
    { id: "f1", author: "customer", content: "Hi! I am with Example Company Ltd. How many runs do we have left this month?" },
    {
      id: "f2",
      author: "agent",
      content:
        "I cannot see any account from here, so I cannot tell what you have left. Sign in, and help opens in the corner with your account's status. In general, each plan has a number of runs per month, and you can see what remains under Leads."
    }
  ]
};

function json(kropp: unknown, status = 200) {
  return Promise.resolve(new Response(JSON.stringify(kropp), { status, headers: { "Content-Type": "application/json" } }));
}

type Fonster = Window & { __startchattForhand?: boolean; __startchattLage?: Lage; __startchattSprak?: Locale };

function installeraFetch() {
  const w = window as Fonster;
  if (w.__startchattForhand) return;
  w.__startchattForhand = true;
  const riktig = window.fetch.bind(window);
  window.fetch = (input, init) => {
    const url = typeof input === "string" ? input : input instanceof URL ? input.href : input.url;
    if (!url.includes("/api/snajp-support/")) return riktig(input, init);
    const lage = w.__startchattLage ?? "anonym";
    if (url.endsWith("/chat/samtal")) {
      return json({ overlamnad: false, meddelanden: lage === "anonym_samtal" ? SAMTAL[w.__startchattSprak ?? "sv"] : [] });
    }
    if (url.endsWith("/hjalp/samtal")) return json({ overlamnad: false, meddelanden: [] });
    if (url.endsWith("/hjalp/arenden")) return json({ arenden: [] });
    if (url.includes("/jobb/") || url.includes("/jobs/")) return json({ status: "running", fas: "soker" });
    if (url.endsWith("/api/snajp-support/hjalp") || url.endsWith("/api/snajp-support/chat")) {
      return json({ job_id: "00000000-0000-4000-8000-00000000f045" });
    }
    return json({});
  };
}

export default function StartchattForhandsvisning() {
  const { locale, text } = useLocale();
  const [lage, setLage] = useState<Lage | null>(null);

  useEffect(() => {
    installeraFetch();
    const fran = new URLSearchParams(window.location.search).get("lage");
    const giltigt = LAGEN.find((l) => l.lage === fran)?.lage ?? "anonym";
    (window as Fonster).__startchattLage = giltigt;
    setLage(giltigt);
  }, []);

  useEffect(() => {
    (window as Fonster).__startchattSprak = locale;
  }, [locale]);

  // Panelen öppnas av sig själv i varje läge, så att den går att ta en bild på.
  useEffect(() => {
    if (!lage) return;
    const t = window.setTimeout(() => document.querySelector<HTMLButtonElement>(".chattknapp-rund")?.click(), 700);
    return () => window.clearTimeout(t);
  }, [lage]);

  const valj = (nytt: Lage) => {
    (window as Fonster).__startchattLage = nytt;
    glomHjalpArenden();
    window.history.replaceState(null, "", `?lage=${nytt}`);
    setLage(nytt);
  };

  if (!lage) return null;

  return (
    <div className="min-h-dvh bg-paper text-ink">
      <header className="border-b border-ink/10 px-4 py-3 sm:px-8">
        <Image src="/snajp-logo-v1-black.svg" alt="Snajp" width={84} height={24} className="chattknapp-logo h-6 w-auto" />
      </header>
      <main className="mx-auto max-w-3xl px-4 py-10 sm:px-8">
        <h1 className="font-display text-[2rem] leading-tight">{text(T.rubrik)}</h1>
        <p className="mt-3 max-w-prose text-[0.9375rem] leading-6 text-ink-muted">{text(T.ingress)}</p>
        <p className="mt-8 text-[0.8125rem] font-medium text-ink-muted">{text(T.lage)}</p>
        <div className="mt-2 flex flex-wrap gap-1.5">
          {LAGEN.map((l) => (
            <button
              key={l.lage}
              type="button"
              onClick={() => valj(l.lage)}
              aria-pressed={lage === l.lage}
              className={cn(
                "focus-ring inline-flex min-h-9 items-center rounded-full px-3 text-[0.8125rem] font-medium",
                lage === l.lage ? "bg-ink text-paper" : "text-ink-muted hover:bg-paper2"
              )}
            >
              {text(l.namn)}
            </button>
          ))}
        </div>
      </main>
      <Hornchatt key={lage} lage={HORNLAGE[lage]} lasare={lage === "lasare"} />
    </div>
  );
}
