"use client";

import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import { Button } from "@astryxdesign/core/Button";
import { useDashboard } from "@/components/dashboard/DashboardContext";
import { PROVPERIOD_NYCKEL, TestlageContext, useTestlage, type Testlagesbesked } from "@/components/crm/app/testlage/kalla";
import { adress } from "@/lib/crm/adress";
import { useLocale, type Localized } from "@/lib/i18n";
import type { Testlage } from "@/lib/snajp/testlage";

/**
 * Källan till testkundens läge (docs/crm/TESTLAGE.md § 2.1), monterad EN gång i skalet
 * (CrmRam.tsx), som notiserna. Varje vy läser `useTestlage()` ur kalla.tsx och frågar
 * aldrig ändpunkten själv.
 *
 * - Hämtar `GET /api/snajp-support/testlage` när skalet monteras, igen vid `lasOm()`
 *   (efter en startad körning eller provperiod) och när fliken blir synlig igen. Inget
 *   tätt intervall: taket ändras bara av kundens egna starter, och de läser om.
 * - `pa` är falskt i den publika demon och utan arbetsyta: då hämtas inget och inget låses.
 * - `last`: backendens `testlage` när svaret kommit. Innan dess, och när läget inte gick
 *   att läsa, låses en testkund (`arTestkund`, sluggen) som fortfarande bär `isDemo`: en testkund
 *   skapas med `is_demo` och tappar det när provperioden startar (TESTLAGE.md § 1.1 och 2.2).
 *   En vanlig demoarbetsyta låses aldrig. Bara backendens besked låser upp.
 * - `agare`: arbetsytans ägare (`arAgare` i DashboardState, `profiles.role = 'owner'`, läst ur
 *   samma profilrad som läsrollen), inloggad, inte kundbesök och inte adminens demovy. Samma
 *   villkor som serveråtgärden `startaProvperiod`, så att en medlem aldrig ser en knapp som
 *   bara ger avslag. Ett läge utan fältet (förhandsvisningen) räknas som ägare.
 */
/** Kortaste tiden mellan två hämtningar som bara beror på att fliken blev synlig. `lasOm()` hämtar alltid. */
const SYNLIG_PAUS_MS = 15_000;

export function TestlageKalla({ pa, children }: Readonly<{ pa: boolean; children: React.ReactNode }>) {
  const { isDemo, signedIn, arLasare, arAgare, arTestkund, impersonation, vy } = useDashboard();
  const [testlage, setTestlage] = useState<Testlage | null>(null);
  const [laddat, setLaddat] = useState(false);
  const omgang = useRef(0);
  // Numret på det svar som senast skrevs in. Ett svar gäller om inget NYARE redan skrivits: förut gällde
  // bara det allra senast startade anropet, så en tät följd av hämtningar lämnade läget oläst.
  const inskrivet = useRef(0);
  // När läget senast hämtades: fliken som blir synlig hämtar inte oftare än var femtonde sekund.
  const senast = useRef(0);

  const hamta = useCallback(async () => {
    if (!pa) return;
    const denna = ++omgang.current;
    senast.current = Date.now();
    try {
      const svar = await fetch("/api/snajp-support/testlage", { cache: "no-store" });
      const kropp = svar.ok ? ((await svar.json().catch(() => null)) as Testlage | null) : null;
      if (denna < inskrivet.current) return;
      inskrivet.current = denna;
      // Ett svar utan fältet är inget besked: det låser inte upp.
      setTestlage(kropp && typeof kropp.testlage === "boolean" ? kropp : null);
      setLaddat(true);
    } catch {
      if (denna < inskrivet.current) return;
      inskrivet.current = denna;
      setTestlage(null);
      setLaddat(true);
    }
  }, [pa]);

  useEffect(() => {
    void hamta();
  }, [hamta]);

  useEffect(() => {
    if (!pa) return;
    const vidSynlig = () => {
      if (document.visibilityState === "visible" && Date.now() - senast.current >= SYNLIG_PAUS_MS) void hamta();
    };
    document.addEventListener("visibilitychange", vidSynlig);
    return () => document.removeEventListener("visibilitychange", vidSynlig);
  }, [pa, hamta]);

  const varde = useMemo<Testlagesbesked>(() => {
    if (!pa) return { testlage: null, laddat: false, last: false, agare: false, lasOm: () => {} };
    // Före svaret (och när läsningen faller) låses bara en testkund som fortfarande är märkt som
    // demo: sluggen ur DashboardState (`arTestkund`) och `isDemo`, som provperioden tar bort. En
    // vanlig demoarbetsyta ser varken banderollen eller låsen. Utan fältet (förhandsvisningen)
    // gäller `isDemo` som förut.
    const last = testlage ? testlage.testlage : arTestkund === undefined ? isDemo : arTestkund && isDemo;
    const agare = signedIn && !arLasare && arAgare !== false && !impersonation && vy === "admin";
    return { testlage, laddat, last, agare, lasOm: () => void hamta() };
  }, [pa, testlage, laddat, isDemo, signedIn, arLasare, arAgare, arTestkund, impersonation, vy, hamta]);

  return <TestlageContext.Provider value={varde}>{children}</TestlageContext.Provider>;
}

// ---------------------------------------------------------------------------
// Det vyerna delar: gränserna, tiden och raderna i dialogerna
// ---------------------------------------------------------------------------

/** Gränserna i kontraktet (§ 2.1), när läget är låst men svaret inte kommit. Backenden spärrar ändå. */
const GRANS_IRIS = 5;
const GRANS_LISTA = 25;
const KORNINGAR_PER_DYGN = 10;

/** Adressen till sidan där provperioden startas (`PROVPERIOD_NYCKEL`). */
export function provperiodAdress(bas: string): string {
  return adress(bas, PROVPERIOD_NYCKEL);
}

/** När taket nollställs, i svensk tid: "4 dec. 00:00". */
export function nollstallsText(iso: string | null | undefined, locale: "sv" | "en"): string | null {
  if (!iso) return null;
  const d = new Date(iso);
  if (Number.isNaN(d.getTime())) return null;
  return new Intl.DateTimeFormat(locale === "sv" ? "sv-SE" : "en-GB", {
    day: "numeric",
    month: "short",
    hour: "2-digit",
    minute: "2-digit",
    timeZone: "Europe/Stockholm"
  }).format(d);
}

export type Testlagesgrans = {
  /** Gäller testlägets gränser för den som tittar. */
  aktiv: boolean;
  /** Högsta antal i fältet: leads per körning eller rader per lista. Null utanför testläget. */
  grans: number | null;
  kvar: number | null;
  perDygn: number;
  /** Dagens körningar är gjorda: starten är stängd. */
  slut: boolean;
  /** När taket nollställs, formaterat. */
  nollstalls: string | null;
};

/** Testlägets gränser för en Iris-körning eller ett listbygge (§ 2.6). */
export function useTestlagesgrans(slag: "iris" | "lista"): Testlagesgrans {
  const { last, testlage } = useTestlage();
  const { locale } = useLocale();
  if (!last) return { aktiv: false, grans: null, kvar: null, perDygn: KORNINGAR_PER_DYGN, slut: false, nollstalls: null };
  const grans = slag === "iris" ? (testlage?.max_leads_per_korning ?? GRANS_IRIS) : (testlage?.max_rader_per_lista ?? GRANS_LISTA);
  const kvar = testlage?.korningar_kvar_idag ?? null;
  return {
    aktiv: true,
    grans,
    kvar,
    perDygn: testlage?.korningar_per_dygn ?? KORNINGAR_PER_DYGN,
    slut: kvar != null && kvar <= 0,
    nollstalls: nollstallsText(testlage?.nollstalls, locale)
  };
}

/** Skälet till att starten är stängd när taket är nått, med tiden. Används som knappens tooltip och i raden. */
export function useTaketText(): (g: Testlagesgrans) => string {
  const { text } = useLocale();
  return (g) =>
    g.nollstalls
      ? text({ sv: `Dagens ${g.perDygn} körningar i testläget är gjorda. Nya går att starta ${g.nollstalls}.`, en: `Today's ${g.perDygn} runs in test mode are used. New ones can start ${g.nollstalls}.` })
      : text({ sv: `Dagens ${g.perDygn} körningar i testläget är gjorda. Nya går att starta efter midnatt.`, en: `Today's ${g.perDygn} runs in test mode are used. New ones can start after midnight.` });
}

/** Supportärendenas tak (TESTLAGE.md § 1.4): eget tak bredvid körningarnas, och högst så många meddelanden per ärende. */
export type Arendegrans = {
  aktiv: boolean;
  kvar: number | null;
  perDygn: number;
  /** Dagens ärenden är gjorda: ett nytt ärende går inte att starta. */
  slut: boolean;
  nollstalls: string | null;
  /** Meddelanden från kunden per ärende (5). */
  maxMeddelanden: number;
};

const ARENDEN_PER_DYGN = 10;
const MAX_MEDDELANDEN = 5;

/** Testlägets gränser för ett supportärende: testchatten, testmejlet, en körning av supportagenten. */
export function useArendegrans(): Arendegrans {
  const { last, testlage } = useTestlage();
  const { locale } = useLocale();
  const maxMeddelanden = testlage?.max_meddelanden_per_arende ?? MAX_MEDDELANDEN;
  if (!last) return { aktiv: false, kvar: null, perDygn: ARENDEN_PER_DYGN, slut: false, nollstalls: null, maxMeddelanden };
  const kvar = testlage?.arenden_kvar_idag ?? null;
  return {
    aktiv: true,
    kvar,
    perDygn: testlage?.arenden_per_dygn ?? ARENDEN_PER_DYGN,
    slut: kvar != null && kvar <= 0,
    nollstalls: nollstallsText(testlage?.nollstalls, locale),
    maxMeddelanden
  };
}

/** Skälet till att ett nytt ärende inte går att starta, med tiden. */
export function useArendetakText(): (g: Arendegrans) => string {
  const { text } = useLocale();
  return (g) =>
    g.nollstalls
      ? text({ sv: `Dagens ${g.perDygn} supportärenden i testläget är gjorda. Nya går att starta ${g.nollstalls}.`, en: `Today's ${g.perDygn} support cases in test mode are used. New ones can start ${g.nollstalls}.` })
      : text({ sv: `Dagens ${g.perDygn} supportärenden i testläget är gjorda. Nya går att starta efter midnatt.`, en: `Today's ${g.perDygn} support cases in test mode are used. New ones can start after midnight.` });
}

/** "8 av 10 supportärenden kvar i dag. Ett ärende har högst 5 meddelanden." för supportens testytor. */
export function useArendeText(): (g: Arendegrans) => string {
  const { text } = useLocale();
  return (g) => {
    const kvar = g.kvar ?? g.perDygn;
    return text({
      sv: `Testläge: ${kvar} av ${g.perDygn} supportärenden kvar i dag. Ett ärende har högst ${g.maxMeddelanden} meddelanden.`,
      en: `Test mode: ${kvar} of ${g.perDygn} support cases left today. A case has at most ${g.maxMeddelanden} messages.`
    });
  };
}

/**
 * Knappen till provperioden, bara för den som får starta den. Den enda knappen med det namnet:
 * dialogernas rader här och det låsta mönstret (Last.tsx, `TestlageSkal`) ritar samma.
 */
export function TillProvperioden({ bas }: Readonly<{ bas: string }>) {
  const { text } = useLocale();
  const { agare } = useTestlage();
  if (!agare) return null;
  return <Button size="sm" variant="secondary" label={text({ sv: "Starta provperioden", en: "Start the trial" })} href={provperiodAdress(bas)} />;
}

/**
 * Testlägets rad i dialogen som startar en körning eller bygger en lista (punkt 4): en rad
 * INNE I dialogens befintliga sammanfattning, ingen egen ruta (orkestratören 2026-12-03).
 * Gränsen, körningar kvar i dag och att inget skickas; när taket är nått i stället skälet
 * till att startknappen är avstängd, och bara då knappen Starta provperioden bredvid det
 * (annars finns den redan i banderollen bakom). Ett `span`, så att den får stå i en `p`.
 */
export function Testlagesrad({ slag, bas }: Readonly<{ slag: "iris" | "lista"; bas: string }>) {
  const { text } = useLocale();
  const g = useTestlagesgrans(slag);
  const taket = useTaketText();
  if (!g.aktiv) return null;
  if (g.slut) {
    return (
      <span className="flex flex-wrap items-center gap-x-3 gap-y-2">
        <span className="min-w-0 flex-1 basis-60">{taket(g)}</span>
        <TillProvperioden bas={bas} />
      </span>
    );
  }
  const kvar = g.kvar ?? g.perDygn;
  return (
    <span className="block">
      {slag === "iris"
        ? text({
            sv: `Testläge: högst ${g.grans} leads per körning, ${kvar} av ${g.perDygn} körningar kvar i dag. Utkasten skapas men skickas inte.`,
            en: `Test mode: at most ${g.grans} leads per run, ${kvar} of ${g.perDygn} runs left today. The drafts are created but not sent.`
          })
        : text({
            sv: `Testläge: högst ${g.grans} rader per lista, ${kvar} av ${g.perDygn} körningar kvar i dag. Inget skickas.`,
            en: `Test mode: at most ${g.grans} rows per list, ${kvar} of ${g.perDygn} runs left today. Nothing is sent.`
          })}
    </span>
  );
}

/**
 * Där knappen Godkänn och skicka annars står (körningens sida, utkastvyn): att utkasten
 * inte skickas i testläget, med vägen till provperioden.
 */
export function EjSkickasITestlaget({ bas }: Readonly<{ bas: string }>) {
  const { text } = useLocale();
  return (
    <span className="inline-flex flex-wrap items-center gap-2">
      <span className="text-[0.875rem] text-ink2">{text({ sv: "Testläge: utkasten skickas inte.", en: "Test mode: the drafts are not sent." })}</span>
      <TillProvperioden bas={bas} />
    </span>
  );
}

/** Köpostens regler från testläget (§ 2.5) och deras text. */
const HALLSKAL: Record<string, Localized> = {
  testlage: {
    sv: "Arbetsytan är i testläge: utkastet skapas och visas, men skickas inte. Starta provperioden för att skicka.",
    en: "The workspace is in test mode: the draft is created and shown, but not sent. Start the trial to send."
  },
  testlage_fore_lyft: {
    sv: "Utkastet skrevs medan arbetsytan var i testläge och skickas inte av sig självt. Läs det och välj Godkänn och skicka om det ska gå ut.",
    en: "The draft was written while the workspace was in test mode and is not sent automatically. Read it and choose Approve and send if it should go out."
  }
};

/**
 * Skälet en köpost hålls med (`gate_checks.send_guard_regel`, § 2.5), eller null.
 * `gate_checks` kan komma som objekt eller som JSON-text. Bara testlägets två regler.
 */
export function hallskal(gateChecks: unknown): { regel: "testlage" | "testlage_fore_lyft"; text: Localized } | null {
  let g: unknown = gateChecks;
  if (typeof g === "string") {
    try {
      g = JSON.parse(g);
    } catch {
      return null;
    }
  }
  if (!g || typeof g !== "object") return null;
  const regel = (g as { send_guard_regel?: unknown }).send_guard_regel;
  if (regel !== "testlage" && regel !== "testlage_fore_lyft") return null;
  return { regel, text: HALLSKAL[regel] };
}
