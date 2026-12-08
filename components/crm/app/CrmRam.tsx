"use client";

// Astryx egen CSS laddas bara här, alltså bara av CRM:et. Lagerordningen står
// överst i app/globals.css, som rotlayouten laddar före den här filen.
import { AutopilotForslag } from "@/components/crm/app/iris/AutopilotForslag";
import { ValjMejlvag } from "@/components/crm/app/mejl/ValjMejlvag";
import type { Mejlrutelage } from "@/lib/crm/mejl";
import "@astryxdesign/core/reset.css";
import "@astryxdesign/core/astryx.css";
import "@/lib/crm/astryx/snajp.css";
import "@/components/crm/app/crm.css";

import { createContext, useCallback, useContext, useEffect, useMemo, useRef, useState } from "react";
import NextLink from "next/link";
import { usePathname, useRouter } from "next/navigation";
import { ChevronLeft, ChevronRight, Lock, Search, Settings } from "lucide-react";
import { AppShell } from "@astryxdesign/core/AppShell";
import { Avatar } from "@astryxdesign/core/Avatar";
import { Icon } from "@astryxdesign/core/Icon";
import { InternationalizationProvider } from "@astryxdesign/core/i18n";
import { Kbd } from "@astryxdesign/core/Kbd";
import { LinkProvider } from "@astryxdesign/core/Link";
import svSE from "@astryxdesign/core/locales/sv-SE.generated.js";
import { IconButton } from "@astryxdesign/core/IconButton";
import { SideNav, SideNavHeading, SideNavItem, SideNavSection, useSideNavRenderMode } from "@astryxdesign/core/SideNav";
import { Text } from "@astryxdesign/core/Text";
import { Theme } from "@astryxdesign/core/theme";
import { Tooltip } from "@astryxdesign/core/Tooltip";
import { Logo } from "@/components/Logo";
import { HjalpRuta, useHjalpArenden } from "@/components/snajp/HjalpRuta";
import { ChattKnapp } from "@/components/snajp/ChattKnapp";
import { Arbetsytemeny, Skaldialoger, type Skaldialog } from "@/components/crm/app/Arbetsytemeny";
import { Banderoll } from "@/components/crm/app/Banderoll";
import { Kommandopalett } from "@/components/crm/app/Kommandopalett";
import { NotisKalla, notistal, useNotiser } from "@/components/crm/app/Notiser";
import { SkaletsAtgarder, type Skalatgarder } from "@/components/crm/app/Skalet";
import { Objektikon } from "@/components/crm/app/kit";
import { ArbetsytanAktiveras, Sida } from "@/components/crm/app/Sida";
import { useDashboard } from "@/components/dashboard/DashboardContext";
import { snajpTheme } from "@/lib/crm/astryx/snajp";
import { ASTRYX_SVENSKA } from "@/lib/crm/astryx/svenska";
import { SynklageKalla } from "@/components/crm/app/synklage";
import { PagarKalla } from "@/components/crm/app/pagar/PagarKalla";
import { MobilPagar, PagarFotrad, PagarRailpost, Pagarkort } from "@/components/crm/app/pagar/Pagarkort";
import { TillgangKalla, useNarCrm, useTillgang } from "@/components/crm/app/Tillagg";
import { TestlageKalla } from "@/components/crm/app/testlage/TestlageKalla";
import { HjalpOppnare } from "@/components/crm/app/HjalpOppnare";
import { adress, fastaPoster, flikarUnder, menynyckel, startpost, lastaPoster, narbar, nyckelUr, postForVag, synligaKategorier, synligaPoster, type Kategori, type Navpost, type Raknare, type SynligKategori } from "@/lib/crm/navigering";
import { saknadAgent } from "@/lib/crm/erbjudande";
import { useLocale } from "@/lib/i18n";
import { TEMA_COOKIE, colorScheme, dataTheme, type Tema } from "@/lib/tema";

/**
 * De vyer som fanns före navigeringsregistret. Nya vyer står bara i registret
 * (lib/crm/navigering.ts), med vägar i flera led (`leads/alla`).
 */
export type CrmVy = "oversikt" | "bolag" | "personer" | "affarer" | "uppgifter" | "kalender" | "synk" | "sparrar" | "utvecklare";

/**
 * Astryx rot-tema skriver `data-theme` på <html> och TAR BORT det när temat
 * avmonteras (Theme.js: useRootThemeSync). Snajps mörka läge bor i just det
 * attributet, stämplat av servern i app/layout.tsx. Utan vakten hade den som
 * valt mörkt fått en ljus arbetsyta när hon gick tillbaka från CRM:et, tills
 * nästa omladdning. Vakten ligger UTANFÖR temat och sätter tillbaka det senast
 * valda temat efter att temat har städat.
 *
 * Bara vid avmontering: temat ligger i en ref och effekten har tom
 * beroendelista. Körde avstädningen vid varje byte i menyn skrev den tillbaka
 * det GAMLA temat efter att Astryx redan satt det nya.
 */
function TemaVakt({ tema, children }: Readonly<{ tema: Tema; children: React.ReactNode }>) {
  const senaste = useRef(tema);
  useEffect(() => {
    senaste.current = tema;
  }, [tema]);
  useEffect(
    () => () => {
      window.setTimeout(() => {
        const nu = senaste.current;
        const rot = document.documentElement;
        const varde = dataTheme(nu);
        if (varde) rot.setAttribute("data-theme", varde);
        else rot.removeAttribute("data-theme");
        rot.style.colorScheme = colorScheme(nu);
      }, 0);
    },
    []
  );
  return children;
}

/**
 * Temat skalet bär, och bytet som arbetsytemenyns Mörkt läge gör (steg 5.5): samma
 * cookie (`snajp.tema`), samma `<html data-theme>`, samma tillstånd. Inställningar ›
 * Tema läser och byter det härifrån, så att menyn och sektionen aldrig visar två
 * olika lägen. Null utanför skalet.
 */
const TemaKontext = createContext<{ tema: Tema; valjTema: (tema: Tema) => void } | null>(null);

export const useSkaletsTema = () => useContext(TemaKontext);

/** Räknarens tal på en post eller på kategorin Leads: olästa notiser, eller samtal att ringa i dag. */
function Railtal({ tal, slag = "leadsnotiser", delar }: Readonly<{ tal: number; slag?: Raknare; delar?: { tal: number; slag: Raknare }[] }>) {
  const { text } = useLocale();
  if (tal <= 0) return null;
  const vad = (t: number, s: Raknare) =>
    s === "ringidag"
      ? text({ sv: " att ringa i dag", en: " to call today" })
      : s === "overlamnade"
        ? text({ sv: " väntar på svar", en: " waiting for a reply" })
      : s === "attgora"
        ? text({ sv: " väntar på ett beslut", en: " waiting for a decision" })
      : t === 1
        ? text({ sv: " oläst", en: " unread" })
        : text({ sv: " olästa", en: " unread" });
  // En post med flikar under sig (Konversationer) visar summan och läser upp varje del för sig.
  const flera = (delar ?? []).filter((d) => d.tal > 0);
  return (
    <span className="crm-railtal tabular-nums">
      {flera.length > 1 ? <span aria-hidden="true">{notistal(tal)}</span> : notistal(tal)}
      <span className="sr-only">{flera.length > 1 ? flera.map((d) => `${notistal(d.tal)}${vad(d.tal, d.slag)}`).join(", ") : vad(tal, slag)}</span>
    </span>
  );
}

/**
 * En kategori i sidofältets första nivå. Ett tryck byter sidofältets innehåll mot
 * kategorins poster. Står man redan i kategorin byts bara listan; annars går man
 * också till kategorins första sida (en länk, så att mellanklick och ny flik fungerar).
 */
function Kategoripost({
  kategori,
  bas,
  aktiv,
  oppna
}: Readonly<{ kategori: SynligKategori; bas: string; aktiv: boolean; oppna: () => void }>) {
  const { text } = useLocale();
  const { antal, overlamnade } = useNotiser();
  // Support bär de överlämnade samtalen som väntar (steg 5.9), Leads de olästa notiserna.
  const slag: Raknare = kategori.poster.some((p) => p.raknare === "overlamnade") ? "overlamnade" : "leadsnotiser";
  const tal = slag === "overlamnade" ? overlamnade : kategori.poster.some((p) => p.raknare === "leadsnotiser") ? antal : 0;
  const slut = (
    <span className="flex items-center gap-1.5">
      <Railtal tal={tal} slag={slag} />
      <Icon icon={ChevronRight} size="sm" color="secondary" />
    </span>
  );
  return (
    <SideNavItem
      label={text(kategori.namn)}
      icon={<Objektikon ikon={kategori.ikon} ton={kategori.ton} storlek={24} />}
      isSelected={aktiv}
      endContent={slut}
      {...(aktiv ? { onClick: oppna } : { href: adress(bas, kategori.poster[0].nyckel), onClick: oppna })}
    />
  );
}

/**
 * Sökningen i mobilens toppfält. Toppfältet ritar bara rubriken och
 * `footerIcons`, så sökraden under rubriken når inte dit; utan knappen fanns
 * kommandopaletten bara i lådan. Knappen syns bara i toppfältet: på skrivbordet
 * finns sökraden, och i lådan står den överst.
 */
function MobilSok({ oppna }: Readonly<{ oppna: () => void }>) {
  const { text } = useLocale();
  if (useSideNavRenderMode() !== "topbar") return null;
  return (
    <IconButton
      label={text({ sv: "Sök eller hoppa till", en: "Search or jump to" })}
      icon={<Icon icon={Search} size="sm" />}
      variant="ghost"
      size="md"
      className="crm-mobilsok"
      onClick={oppna}
    />
  );
}

/**
 * Vyn, eller helsidan om arbetsytan inte är kopplad till agenterna än (SK-157).
 * Avgörs en gång, i skalet. Tillägget avgörs inte här sedan steg 6.1 (UI-16): bara
 * vyerna under Kunder och Data kräver det, och de visar själva helsidan
 * (`KraverTillagg` i Tillagg.tsx). Översikten, Leads, Support och Inställningar
 * öppnas utan tillägget.
 */
function Innehall({ children }: Readonly<{ children: React.ReactNode }>) {
  const tillgang = useTillgang();
  if (tillgang === "aktiveras") {
    return (
      <Sida rubrik="Snajp CRM" utfyllnad="sida">
        <div className="pt-4">
          <ArbetsytanAktiveras yta="Snajp CRM" />
        </div>
      </Sida>
    );
  }
  return children;
}

/**
 * Bladet: banderollen (kundbesök, läsroll, demo) som en fast rad överst, och
 * vyn under den. Vyn fyller resten av höjden och rullar själv, så banderollen
 * står kvar när man rullar.
 */
function Blad({ children, publikDemo = false, bas }: Readonly<{ children: React.ReactNode; publikDemo?: boolean; bas: string }>) {
  return (
    <div className="flex h-full min-h-0 flex-col">
      <Banderoll publikDemo={publikDemo} bas={bas} />
      <div className="min-h-0 flex-1">
        <Innehall>{children}</Innehall>
      </div>
    </div>
  );
}

/** En post ur registret i sidofältet, med sitt tal (Leads: olästa notiser) när den har ett. */
function Menypost({ post, bas, vald }: Readonly<{ post: Navpost; bas: string; vald: boolean }>) {
  const { text } = useLocale();
  const { antal, ringIdag, overlamnade, attgora } = useNotiser();
  const talFor = (r: Raknare | undefined) =>
    r === "leadsnotiser" ? antal : r === "ringidag" ? ringIdag : r === "overlamnade" ? overlamnade : r === "attgora" ? attgora : 0;
  // Flikarna under posten (Samtal under Konversationer) lägger sina tal till postens, så att inget försvinner ur sidofältet.
  const delar = [post, ...flikarUnder(post.nyckel)].filter((p) => p.raknare).map((p) => ({ tal: talFor(p.raknare), slag: p.raknare! }));
  const tal = delar.reduce((s, d) => s + d.tal, 0);
  const slag = delar.find((d) => d.tal > 0)?.slag ?? post.raknare;
  return (
    <SideNavItem
      label={text(post.kortnamn ?? post.namn)}
      href={adress(bas, post.nyckel)}
      icon={<Objektikon ikon={post.ikon} ton={post.ton} storlek={24} />}
      isSelected={vald}
      endContent={tal > 0 ? <Railtal tal={tal} slag={slag} delar={delar} /> : undefined}
    />
  );
}

/**
 * En låst post för en agent arbetsytan saknar (lib/crm/navigering.ts: `lastaPoster`), mörklagd och
 * med ett lås, som dagens meny (AppShell: `morkaRoutes`, `vilandeRoutes`). Med erbjudande är den en
 * länk till agentens erbjudande, läsbar och klickbar (crm.css: `.crm-navlast`). Vilande (Kvitton) går
 * inte att öppna: dagens kundmeny visar namnet med "Kommer snart" och ingen länk.
 */
function LastMenypost({ post, bas, vald, hopfalld }: Readonly<{ post: Navpost; bas: string; vald: boolean; hopfalld: boolean }>) {
  const { text } = useLocale();
  const namn = text(post.namn);
  const ikon = <Objektikon ikon={post.ikon} ton={post.ton} storlek={24} />;
  if (post.last === "vilande") {
    // Vilande (Kvitton för en kund): går inte att köpa, så inget lås. Orden "Kommer snart" står synliga på
    // raden i dämpad text, som dagens meny säger. Hopfällt syns bara ikonen: orden följer då med i namnet,
    // som sidofältets egen tooltip och skärmläsaren läser.
    const snart = text({ sv: "Kommer snart", en: "Coming soon" });
    return (
      <SideNavItem
        label={hopfalld ? `${namn}, ${snart}` : namn}
        icon={ikon}
        isDisabled
        endContent={<span className="crm-navsnart">{snart}</span>}
        className="crm-navlast crm-navvilande"
      />
    );
  }
  // Köpbar: låset, och förklaringen när man hovrar eller fokuserar raden (dagens tooltip). Hopfällt bär
  // sidofältets egen tooltip namnet, och förklaringen följer med i det i stället för en andra tooltip.
  const skal = text({ sv: "Ingår inte i ert paket ännu", en: "Not in your plan yet" });
  const rad = (
    <SideNavItem
      label={hopfalld ? `${namn}, ${skal}` : namn}
      href={adress(bas, post.nyckel)}
      icon={ikon}
      isSelected={vald}
      endContent={
        <span className="crm-navlas flex items-center">
          <Icon icon={Lock} size="sm" color="inherit" />
          <span className="sr-only">{`, ${skal}`}</span>
        </span>
      }
      className="crm-navlast"
    />
  );
  if (hopfalld) return rad;
  return (
    <Tooltip content={skal} placement="end" focusTrigger="always" hasHoverIndication={false}>
      <div>{rad}</div>
    </Tooltip>
  );
}

const HOPFALLD_NYCKEL = "snajp.crm.nav-hopfalld";


/**
 * Skalet runt varje CRM-sida (DESIGN-CRM.md § Skalet): tema, språk, länkar,
 * den marinblå sidnavigeringen, banderollen, notiserna och kommandopaletten.
 * Innehållet ligger som ett upphöjt blad bredvid navigeringen (AppShell `elevated`).
 *
 * Navigeringen ritas ur registret (lib/crm/navigering.ts) i två nivåer:
 * huvudkategorierna, och en vald kategoris poster bakom en tillbakaknapp.
 * Översikt och Inställningar står fast (Antons beställning
 * 2026-11-28). Bara poster som gör något, och bara de den som tittar får se.
 *
 * `bas` är roten vyerna ligger under. Appen använder `/dashboard` (adminens vyer står på
 * `/admin`, lib/crm/adress.ts), förhandsvisningen `/forhandsvisning/crm` och den publika
 * demon `/demo`, och ramen är densamma i alla tre.
 *
 * Tillgången till tillägget (Tillagg.tsx) avgörs ytterst, så att navigeringen kan
 * läsa den: Kunder och Data syns bara när backenden släpper fram tillägget (UI-16).
 */
export function CrmRam(props: Parameters<typeof Ram>[0]) {
  return (
    <TillgangKalla>
      <Ram {...props} />
    </TillgangKalla>
  );
}

function Ram({
  tema,
  bas = "/dashboard",
  arbetsyta,
  hjalp = false,
  notiser = false,
  atgarder,
  publikDemo = false,
  children
}: Readonly<{
  tema: Tema;
  bas?: string;
  arbetsyta?: string;
  /**
   * Hjälprutan (components/snajp/HjalpRuta.tsx): samma ruta som i arbetsytan, så att en fråga,
   * kontext till kunskapsbasen och en felrapport går att lämna härifrån, med CRM-sidans adress i rapporten.
   * Av i demoläget och utan inloggning, som i arbetsytan.
   */
  hjalp?: boolean;
  /** Leadsnotiserna (Notiser.tsx). Av utan inloggning och i demoarbetsytor; skalet kräver dessutom produkten Leads. */
  notiser?: boolean;
  /** Förhandsvisningens egna åtgärder för vyväxeln och utloggningen (Skalet.tsx). */
  atgarder?: Partial<Skalatgarder>;
  /** Den publika demon (/demo): banderollen säger att bolagen är påhittade och visar vägen till ett eget konto. */
  publikDemo?: boolean;
  children: React.ReactNode;
}>) {
  const { locale, text } = useLocale();
  const router = useRouter();
  const vag = usePathname() ?? "";
  const { products, addons, isPlatformAdmin, vy, signedIn } = useDashboard();
  // Tillägget Snajp CRM: backendens besked när det kommit (provperioden räknas där),
  // dessförinnan arbetsytans `addons` (lib/crm/navigering.ts: Navlage.crm).
  const crm = useNarCrm();
  // `vy`: i adminens demovy syns inte gruppen Plattform (steg 5.14, AD-017).
  const lage =useMemo(() => ({ products, addons, isPlatformAdmin, crm, vy }), [products, addons, isPlatformAdmin, crm, vy]);
  const kategorier = useMemo(() => synligaKategorier(lage), [lage]);
  const fasta = useMemo(() => fastaPoster(lage), [lage]);
  // Stabila värden till paletten: en ny källa medan den är öppen kör om sökningen.
  const palettposter = useMemo(() => synligaPoster(lage), [lage]);
  // Agenterna arbetsytan saknar: låsta poster i sidofältet, och de med erbjudande i paletten
  // (lib/crm/erbjudande.ts). Aldrig i den publika demon.
  const lasta = useMemo(() => lastaPoster(lage, publikDemo), [lage, publikDemo]);
  const palettMedLasta = useMemo(() => [...palettposter, ...lasta.filter((p) => p.last === "erbjudande")], [palettposter, lasta]);
  const oppnaBytKund = useCallback(() => setDialog("bytkund"), []);
  const aktiv = postForVag(vag, bas);
  // Kategorin vars poster sidofältet visar. Adressen styr den; tillbakaknappen
  // visar kategorierna igen utan att byta sida (null), tills man byter sida.
  const aktivKategori = aktiv?.kategori ?? null;
  const [visad, setVisad] = useState<Kategori | null>(aktivKategori);
  const [riktning, setRiktning] = useState<"in" | "ut">("in");
  useEffect(() => {
    setRiktning("in");
    setVisad(aktivKategori);
  }, [aktivKategori, vag]);
  const visadKategori = kategorier.find((k) => k.nyckel === visad) ?? null;
  const oppnaKategori = (k: Kategori) => {
    setRiktning("in");
    setVisad(k);
  };
  const tillbaka = () => {
    setRiktning("ut");
    setVisad(null);
  };
  // Temat kan bytas i menyn: samma cookie som Inställningar › Tema, och <html> byts direkt.
  const [temaNu, setTemaNu] = useState<Tema>(tema);
  const morkt = temaNu === "morkt";
  const [palett, setPalett] = useState(false);
  const [hopfalld, setHopfalld] = useState(false);
  const [hjalpOppen, setHjalpOppen] = useState(false);
  // Fråga Snajp i felraden ger en osänd fråga om kravet (HjalpOppnare.tsx); Hjälp i menyn ingen.
  const [hjalpUtkast, setHjalpUtkast] = useState<string | undefined>(undefined);
  const oppnaHjalp = useCallback((utkast?: string) => {
    setHjalpUtkast(typeof utkast === "string" && utkast ? utkast : undefined);
    setHjalpOppen(true);
  }, []);
  const [dialog, setDialog] = useState<Skaldialog>(null);
  // Rutan Välj hur ni skickar går före frågan om autopiloten (ValjMejlvag: onLage).
  const [mejlruta, setMejlruta] = useState<Mejlrutelage>("okand");
  // Ärenden som väntar på kunden (ett svar, eller att prova en rättning) syns som ett tal på raden.
  const { vantar } = useHjalpArenden(hjalp, false);
  const hjalpVantar = hjalp ? vantar : 0;
  const namn = arbetsyta || "Snajp";

  // Hopfällningen är ett utseendeval per läsare: det får bo i webbläsaren.
  useEffect(() => {
    try {
      setHopfalld(window.localStorage.getItem(HOPFALLD_NYCKEL) === "1");
    } catch {
      /* privat fönster: utfälld */
    }
  }, []);
  const fallIhop = (varde: boolean) => {
    setHopfalld(varde);
    try {
      window.localStorage.setItem(HOPFALLD_NYCKEL, varde ? "1" : "0");
    } catch {
      /* inget att spara i */
    }
  };

  const valjTema = useCallback((nytt: Tema) => {
    setTemaNu(nytt);
    const rot = document.documentElement;
    const varde = dataTheme(nytt);
    if (varde) rot.setAttribute("data-theme", varde);
    else rot.removeAttribute("data-theme");
    rot.style.colorScheme = colorScheme(nytt);
    document.cookie = `${TEMA_COOKIE}=${nytt}; path=/; max-age=31536000; samesite=lax`;
  }, []);
  const temaval = useMemo(() => ({ tema: temaNu, valjTema }), [temaNu, valjTema]);

  /**
   * Skydd mot att bli strandad (SK-071): står man på en vy som arbetsytan inte
   * når (produkten saknas, eller bara plattformsadmin ser den), går man till
   * översikten. En vy som inte är byggd än har ingen sida och svarar 404 som förut.
   */
  // Utan tillägget strandas man inte: vyn under Kunder och Data visar själv vad tillägget är (KraverTillagg).
  // En agent arbetsytan saknar strandar ingen: dess del visar erbjudandet (AgentErbjudande.tsx, servergrindarna
  // i app/(app)/dashboard/leads|support/layout.tsx), och en underadress byts mot delens rot, som i dagens app.
  // Aldrig i den publika demon, som leder till översikten som förut.
  const under = nyckelUr(vag, bas);
  const saknad = publikDemo ? null : saknadAgent(under, products);
  const tillErbjudandet = saknad != null && under !== saknad ? adress(bas, saknad) : null;
  const strandad = saknad == null && aktiv != null && aktiv.byggd && !narbar(aktiv, { ...lage, crm: true });
  useEffect(() => {
    if (strandad) router.replace(`${bas}/oversikt`);
    // Frågedelen följer med: förhandsvisningen bär sitt läge där (`?produkter=leads&vy=kund`).
    else if (tillErbjudandet) router.replace(`${tillErbjudandet}${window.location.search}`);
  }, [strandad, tillErbjudandet, router, bas]);

  return (
    <TemaVakt tema={temaNu}>
      <TemaKontext.Provider value={temaval}>
      {/* Aldrig mode="system": då tar Astryx bort <html data-theme>, som Snajps mörka läge läser. */}
      <Theme theme={snajpTheme} mode={morkt ? "dark" : "light"}>
        <InternationalizationProvider
          locale={locale === "sv" ? "sv-SE" : "en"}
          messages={{ "sv-SE": svSE }}
          overrides={{ "sv-SE": ASTRYX_SVENSKA }}
        >
          <LinkProvider component={NextLink}>
            <SkaletsAtgarder atgarder={atgarder}>
            <SynklageKalla pa={crm}>
            <NotisKalla pa={notiser && products.includes("leads")} support={notiser && products.includes("support")} bas={bas}>
            {/* Det som pågår (pagar/PagarKalla.tsx): samtalen och körningarna bara där registret visar deras vyer. */}
            <PagarKalla
              bas={bas}
              samtal={notiser && palettposter.some((p) => p.nyckel === "support/overlamnade")}
              korningar={palettposter.some((p) => p.nyckel === "leads/korningar")}
            >
            {/* Testkundens läge (testlage/TestlageKalla.tsx): läst en gång här, aldrig i den publika demon eller utan arbetsyta. */}
            <TestlageKalla pa={!publikDemo && signedIn && Boolean(arbetsyta) && vy !== "demo"}>
            {/* Fråga Snajp i felraden (P4, HjalpOppnare.tsx): samma ruta som Hjälp i menyn, null utan hjälp. */}
            <HjalpOppnare varde={hjalp ? oppnaHjalp : null}>
            <AppShell
              variant="elevated"
              contentPadding={0}
              mobileNav={{ breakpoint: "md" }}
              sideNav={
                <SideNav
                  className={hopfalld ? "crm-rail" : "crm-rail crm-nav-bred"}
                  // Knappens text kommer ur Astryx egna språkfiler (sv-SE och en).
                  collapsible={{ isCollapsed: hopfalld, onCollapsedChange: fallIhop }}
                  header={
                    <div className="crm-rail-huvud">
                      <NextLink
                        href={adress(bas, startpost(lage))}
                        className={hopfalld ? "crm-logga crm-logga-mark" : "crm-logga"}
                        aria-label={text({ sv: "Snajp, till översikten", en: "Snajp, to the overview" })}
                      >
                        <Logo compact={hopfalld} tone="paper" />
                      </NextLink>
                      <SideNavHeading
                        heading={namn}
                        icon={
                          <span className="relative inline-flex">
                            <Avatar name={namn} size={24} shape="rounded" tooltip={false} className="crm-arbetsyta" />
                            {hjalpVantar > 0 ? (
                              <span className="crm-vaxlarprick">
                                <span className="sr-only">
                                  {hjalpVantar === 1
                                    ? text({ sv: "Ett ärende väntar på dig i Hjälp och fel", en: "A case is waiting for you in Help and issues" })
                                    : text({ sv: `${hjalpVantar} ärenden väntar på dig i Hjälp och fel`, en: `${hjalpVantar} cases are waiting for you in Help and issues` })}
                                </span>
                              </span>
                            ) : null}
                          </span>
                        }
                        menu={
                          <Arbetsytemeny
                            tema={temaNu}
                            valjTema={valjTema}
                            oppna={setDialog}
                            oppnaHjalp={hjalp ? () => oppnaHjalp() : undefined}
                            hjalpVantar={hjalpVantar}
                            bas={bas}
                            publikDemo={publikDemo}
                          />
                        }
                      />
                    </div>
                  }
                  topContent={
                    hopfalld ? (
                      <SideNavItem label={text({ sv: "Sök eller hoppa till", en: "Search or jump to" })} icon="search" onClick={() => setPalett(true)} />
                    ) : (
                      <button
                        type="button"
                        onClick={() => setPalett(true)}
                        className="crm-sokrad mx-1 mt-1 flex h-9 w-[calc(100%-0.5rem)] items-center gap-2 rounded-[10px] px-2.5 text-left"
                      >
                        <Icon icon={Search} size="sm" color="secondary" />
                        <Text color="secondary" maxLines={1}>
                          {text({ sv: "Sök eller hoppa till", en: "Search or jump to" })}
                        </Text>
                        <span className="ml-auto">
                          <Kbd keys="mod+k" />
                        </span>
                      </button>
                    )
                  }
                  footer={
                    <div className="flex flex-col gap-1">
                      {/* Rutan Pågår som rad, när den stängts eller inte ryms under menyn (pagar/Pagarkort.tsx). */}
                      {hopfalld ? null : <PagarFotrad />}
                      {/* Inställningsskalet (steg 5.1): sektionerna står i sidans egen undermeny, inte i sidofältet. */}
                      <SideNavItem
                        label={text({ sv: "Inställningar", en: "Settings" })}
                        href={`${bas}/installningar`}
                        icon={<Objektikon ikon={Settings} ton="mineral" storlek={24} />}
                        isSelected={nyckelUr(vag, bas) === "installningar" || nyckelUr(vag, bas).startsWith("installningar/")}
                      />
                    </div>
                  }
                  footerIcons={
                    <>
                      <MobilPagar />
                      <MobilSok oppna={() => setPalett(true)} />
                    </>
                  }
                >
                  {/* Menyn och rutan Pågår i samma flöde (pagar.css: crm-navflode): rutan står under menyn och
                      kan aldrig ligga ovanpå en menypost (Antons beställning 2026-12-03). */}
                  <div className="crm-navflode">
                  {/* Två nivåer: kategorierna, eller en kategoris poster. Nyckeln startar glidningen vid varje byte. */}
                  <div key={visadKategori?.nyckel ?? "kategorier"} className={`crm-navniva crm-navniva-${riktning}`}>
                    <SideNavSection title={text({ sv: "Navigering", en: "Navigation" })} isHeaderHidden>
                      {fasta.map((p) => (
                        <Menypost key={p.nyckel} post={p} bas={bas} vald={menynyckel(aktiv) === p.nyckel} />
                      ))}
                    </SideNavSection>
                    {visadKategori ? (
                      <SideNavSection title={text(visadKategori.namn)} isHeaderHidden>
                        <SideNavItem
                          label={text(visadKategori.namn)}
                          icon={ChevronLeft}
                          onClick={tillbaka}
                          aria-label={text({ sv: `Tillbaka från ${text(visadKategori.namn)} till alla delar`, en: `Back from ${text(visadKategori.namn)} to all sections` })}
                          className="crm-navtillbaka"
                        />
                        {visadKategori.poster.map((p) => (
                          <Menypost key={p.nyckel} post={p} bas={bas} vald={menynyckel(aktiv) === p.nyckel} />
                        ))}
                      </SideNavSection>
                    ) : (
                      <SideNavSection title={text({ sv: "Delar", en: "Sections" })} isHeaderHidden>
                        {kategorier.map((k) => (
                          <Kategoripost
                            key={k.nyckel}
                            kategori={k}
                            bas={bas}
                            aktiv={aktivKategori === k.nyckel}
                            oppna={() => oppnaKategori(k.nyckel)}
                          />
                        ))}
                      </SideNavSection>
                    )}
                    {/* Agenterna arbetsytan saknar, under kategorierna och skilda från dem: mörklagda och låsta,
                        en post per agent utan underposter (lib/crm/erbjudande.ts). Bara på kategorinivån. */}
                    {visadKategori == null && lasta.length > 0 ? (
                      <div className="crm-navlasta">
                        <SideNavSection title={text({ sv: "Ingår inte i ert paket", en: "Not in your plan" })} isHeaderHidden>
                          {lasta.map((p) => (
                            <LastMenypost key={p.nyckel} post={p} bas={bas} vald={saknad === p.nyckel} hopfalld={hopfalld} />
                          ))}
                        </SideNavSection>
                      </div>
                    ) : null}
                  </div>
                  <div className="crm-pagar-plats">{hopfalld ? <PagarRailpost /> : <Pagarkort />}</div>
                  </div>
                </SideNav>
              }
            >
              <Blad publikDemo={publikDemo} bas={bas}>{children}</Blad>
              <Kommandopalett
                oppen={palett}
                setOppen={setPalett}
                bas={bas}
                poster={palettMedLasta}
                bytKund={isPlatformAdmin ? oppnaBytKund : undefined}
              />
              <Skaldialoger dialog={dialog} stang={() => setDialog(null)} />
              {/* Frågan om autopiloten efter tre godkända utkast (handoffen 2026-11-30 § 4.2). Aldrig i den publika demon,
                  och först när rutan Välj hur ni skickar är stängd: valet går före (granskningen av P2, fynd 17). */}
              {publikDemo ? null : mejlruta === "stangd" ? <AutopilotForslag bas={bas} /> : null}
              {/* Rutan Välj hur ni skickar, för ägaren som inte valt än (tillägg A 2026-12-04). Aldrig i den publika demon. */}
              {publikDemo ? null : <ValjMejlvag bas={bas} onLage={setMejlruta} />}
              {hjalp && hjalpOppen ? <HjalpRuta utkast={hjalpUtkast} onStang={() => setHjalpOppen(false)} /> : null}
              {/* Chattknappen i hörnet: Hjälprutan för den inloggade med hjälp, annars Snajps publika supportchatt. */}
              <ChattKnapp oppna={hjalp && !publikDemo ? () => oppnaHjalp() : undefined} dold={hjalp && hjalpOppen} />
            </AppShell>
            </HjalpOppnare>
            </TestlageKalla>
            </PagarKalla>
            </NotisKalla>
            </SynklageKalla>
            </SkaletsAtgarder>
          </LinkProvider>
        </InternationalizationProvider>
      </Theme>
      </TemaKontext.Provider>
    </TemaVakt>
  );
}
