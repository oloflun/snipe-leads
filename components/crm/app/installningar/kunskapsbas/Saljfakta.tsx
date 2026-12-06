"use client";

import { useCallback, useEffect, useRef, useState } from "react";
import { usePathname } from "next/navigation";
import { ArrowRight, FilePlus2, Globe, PenLine, RotateCcw } from "lucide-react";
import { Badge } from "@astryxdesign/core/Badge";
import { Button } from "@astryxdesign/core/Button";
import { Icon } from "@astryxdesign/core/Icon";
import { ProgressBar } from "@astryxdesign/core/ProgressBar";
import { Selector } from "@astryxdesign/core/Selector";
import { Skeleton } from "@astryxdesign/core/Skeleton";
import { Timestamp } from "@astryxdesign/core/Timestamp";
import { Panelkort, useSmal, type Skrivratt } from "@/components/crm/app/kit";
import { Felruta } from "@/components/crm/app/Sida";
import { Utfallsrad } from "@/components/crm/app/installningar/iris/delar";
import { Kallank } from "@/components/crm/app/installningar/kunskapsbas/Belagg";
import { Hamtutfall } from "@/components/crm/app/installningar/kunskapsbas/Hamtutfall";
import { LaggTillSida, startbesked } from "@/components/crm/app/installningar/kunskapsbas/LaggTillSida";
import { NyArtikel } from "@/components/crm/app/installningar/kunskapsbas/NyArtikel";
import { useDashboard } from "@/components/dashboard/DashboardContext";
import { skanningsfel, vard } from "@/components/settings/WebbplatsForslag";
import { kb, kbFeltext, type Kallor, type Lucka, type Luckor, type Skanning, type Sparsvar, type Startsvar } from "@/lib/crm/foretaget";
import { KROCK, SLAGEN, SLAGNAMN, forloppstext, lastMedJs, sidhamtningUtfall, type Slag } from "@/lib/crm/saljfakta";
import { useLocale, type Localized } from "@/lib/i18n";

/**
 * Fliken Säljfakta i kunskapsbasen (P7, planen 2026-12-04 avsnitt 4 rad 5 och
 * tillägg B punkt 8). Bara för en kund med Leads: det är Iris underlag.
 *
 * - **Luckorna** per produkt och för hela företaget: vilka av de sex slagen som
 *   finns, väntar på beslut eller saknas, med Lägg till sida och Skriv själv vid
 *   varje rad som har en lucka. En tjänst på webbplatsen som inte är en av
 *   kundens produkter (`kand: false`) sägs ärligt: Iris använder inte de fakta
 *   förrän tjänsten är en produkt. Fakta under ett namn som inte är en produkt
 *   (`fakta_utan_produkt`) kan flyttas till en produkt eller till hela företaget.
 * - **Källorna**: sidorna faktan kommer ifrån, med Hämta om per källa och Lägg
 *   till sida. Hämtningen som pågår står överst i kortet med sitt förlopp, och
 *   när den är klar eller har fallit står dess utfall där, läst ur hämtningens
 *   rad hos servern, så att det står kvar efter en omladdning (granskningen M3).
 *
 * Planen lägger luckorna på produktens flik Översikt (P6). Den finns inte på
 * den här grenen; `Luckkort` är byggt så att P6 kan lyfta in det som det är.
 */
export function Saljfakta({
  skanning,
  laddaOmSkanning,
  skriv,
  artiklarAndrade,
  visaArtiklar
}: Readonly<{
  skanning: Skanning | null;
  laddaOmSkanning: () => Promise<void>;
  skriv: Skrivratt;
  /** En artikel skrevs eller flyttades: artikellistan hämtas om. */
  artiklarAndrade: () => void;
  /** Till artiklarna från webbplatsen (utfallets länk, som under Förslag). */
  visaArtiklar: () => void;
}>) {
  const { text } = useLocale();
  const [luckor, setLuckor] = useState<Luckor | null>(null);
  const [kallor, setKallor] = useState<Kallor | null>(null);
  const [fel, setFel] = useState<unknown>(null);
  const [sida, setSida] = useState<{ lucka: Localized | null } | null>(null);
  const [skrivSjalv, setSkrivSjalv] = useState<{ produkt: string | null; slag: Slag } | null>(null);
  const [utfall, setUtfall] = useState<{ text: Localized; fel: boolean } | null>(null);
  // Startbeskedet, med hämtningen som var den senaste när det gavs: när servern har en nyare (eller
  // samma har slutat) står hämtningens utfall i stället (granskningen M3).
  const [kallutfall, setKallutfall] = useState<{ text: Localized; fel: boolean; fore: string | null } | null>(null);

  // Svar i fel ordning: bara det senaste anropets svar (och fel) räknas (granskningen, småsak).
  const anrop = useRef(0);
  const hamta = useCallback(async () => {
    const nr = ++anrop.current;
    try {
      const [l, k] = await Promise.all([kb.luckor(), kb.kallor()]);
      if (nr !== anrop.current) return;
      setLuckor(l);
      setKallor(k);
      setFel(null);
    } catch (orsak) {
      if (nr === anrop.current) setFel(orsak);
    }
  }, []);

  useEffect(() => {
    void hamta();
  }, [hamta]);

  // En hämtning som blir klar ändrar källorna och kanske luckorna: läs om dem när den slutar.
  const forraStatus = useRef(skanning?.status);
  useEffect(() => {
    const forr = forraStatus.current;
    forraStatus.current = skanning?.status;
    if (forr === "pagar" && skanning?.status !== "pagar") void hamta();
  }, [skanning?.status, hamta]);

  const webbvard = kallor?.webbplats ? vard(kallor.webbplats) : skanning ? vard(skanning.webbplats) : null;

  function efterStart(svar: Startsvar, antal: number | null) {
    setKallutfall({ ...startbesked(svar, antal), fore: skanning?.id ?? null });
    void laddaOmSkanning();
  }
  // Startbeskedet gäller tills servern visar den nya hämtningen som pågående eller slutad. Ett nej står kvar.
  const visatBesked = kallutfall && (kallutfall.fel || skanning?.status === "pagar" || (skanning?.id ?? null) === kallutfall.fore) ? kallutfall : null;

  if (!luckor && fel) {
    return (
      <div className="pt-2">
        <Felruta fel={fel} igen={<Button size="sm" label={text({ sv: "Försök igen", en: "Try again" })} onClick={() => void hamta()} />} />
      </div>
    );
  }
  if (!luckor || !kallor) {
    return (
      <div className="flex flex-col gap-4 pt-2" role="status" aria-busy="true" aria-label={text({ sv: "Hämtar säljfaktan", en: "Loading the sales facts" })}>
        <Skeleton width="100%" height={260} radius={4} />
        <Skeleton width="100%" height={180} radius={4} index={1} />
      </div>
    );
  }

  return (
    <div className="flex flex-col gap-4 pt-2">
      {fel ? <Felruta fel={fel} igen={<Button size="sm" label={text({ sv: "Försök igen", en: "Try again" })} onClick={() => void hamta()} />} /> : null}
      <Luckkort
        luckor={luckor}
        kallor={kallor}
        skriv={skriv}
        utfall={utfall}
        laggTillSida={(lucka) => setSida({ lucka })}
        skrivSjalv={(produkt, slag) => setSkrivSjalv({ produkt, slag })}
        flyttad={(t, f) => {
          setUtfall({ text: t, fel: f });
          if (!f) {
            void hamta();
            artiklarAndrade();
          }
        }}
      />
      <Kallkort
        kallor={kallor}
        skanning={skanning}
        skriv={skriv}
        utfall={visatBesked}
        visaArtiklar={visaArtiklar}
        laggTillSida={() => setSida({ lucka: null })}
        startad={efterStart}
        fel={(t) => setKallutfall({ text: t, fel: true, fore: skanning?.id ?? null })}
      />
      <LaggTillSida oppen={sida != null} lucka={sida?.lucka} vard={webbvard} skriv={skriv} stang={() => setSida(null)} startad={(svar, n) => efterStart(svar, n)} />
      <NyArtikel
        oppen={skrivSjalv != null}
        salj={skrivSjalv}
        skriv={skriv}
        stang={() => setSkrivSjalv(null)}
        sparad={(_: Sparsvar, titel: string) => {
          setUtfall({ text: { sv: `${titel} är sparad. Iris läser den från nästa utkast.`, en: `${titel} is saved. Iris reads it from the next draft.` }, fel: false });
          void hamta();
          artiklarAndrade();
        }}
      />
    </div>
  );
}

/** Ett slags läge i en rad: finns (med antal), väntar på beslut, eller saknas. */
function Slagmarke({ lucka, slag }: Readonly<{ lucka: Lucka; slag: Slag }>) {
  const { text } = useLocale();
  const namn = text(SLAGNAMN[slag]);
  const finns = lucka.finns[slag] ?? 0;
  const vantar = lucka.vantar[slag] ?? 0;
  if (finns > 0) return <Badge variant="green" label={finns > 1 ? `${namn} ${finns}` : namn} />;
  if (vantar > 0) return <Badge variant="yellow" label={text({ sv: `${namn}, väntar`, en: `${namn}, pending` })} />;
  return <Badge variant="neutral" label={text({ sv: `${namn} saknas`, en: `${namn} missing` })} />;
}

/**
 * Luckorna: en rad för hela företaget och en per produkt, med slagen som
 * märken och vägarna att fylla en lucka. Utfallet av Skriv själv och flytten
 * står i kortets statusrad.
 */
export function Luckkort({
  luckor,
  kallor,
  skriv,
  utfall,
  laggTillSida,
  skrivSjalv,
  flyttad
}: Readonly<{
  luckor: Luckor;
  /** Källorna, för taket på egna sidor (Lägg till sida stängs vid taket, som i källkortet). */
  kallor?: Pick<Kallor, "tillagda" | "tillagda_tak"> | null;
  skriv: Skrivratt;
  utfall: { text: Localized; fel: boolean } | null;
  laggTillSida: (lucka: Localized) => void;
  skrivSjalv: (produkt: string | null, slag: Slag) => void;
  flyttad: (text: Localized, fel: boolean) => void;
}>) {
  const { text } = useLocale();
  const vag = usePathname();
  // Kundens produkter står under leadsagentens inställningar, Vad ni säljer.
  const produktvag = `${(vag ?? "").replace(/\/kunskapsbas$/, "/iris")}?flik=saljer`;
  const rader: Lucka[] = [luckor.foretaget, ...luckor.produkter];
  const egna = luckor.produkter.filter((p) => p.kand).map((p) => p.produkt as string);
  const luckorTotalt = rader.filter((r) => r.kand).reduce((s, r) => s + r.saknas.length, 0);
  const vidTaket: Localized | null =
    kallor && kallor.tillagda >= kallor.tillagda_tak
      ? { sv: `Ni har lagt till ${kallor.tillagda_tak} sidor, som är taket.`, en: `You have added ${kallor.tillagda_tak} pages, which is the limit.` }
      : null;

  return (
    <Panelkort
      id="kb-luckor-rubrik"
      titel={text({ sv: "Luckor i säljunderlaget", en: "Gaps in the sales material" })}
      hoger={<span className="text-[0.875rem] tabular-nums text-ink-muted">{luckorTotalt === 1 ? text({ sv: "1 lucka", en: "1 gap" }) : text({ sv: `${luckorTotalt} luckor`, en: `${luckorTotalt} gaps` })}</span>}
      fot={
        luckor.utan_slag > 0
          ? luckor.utan_slag === 1
            ? text({ sv: "1 säljartikel från före säljfaktan har inget slag och räknas inte här.", en: "1 sales article from before sales facts has no kind and is not counted here." })
            : text({ sv: `${luckor.utan_slag} säljartiklar från före säljfaktan har inget slag och räknas inte här.`, en: `${luckor.utan_slag} sales articles from before sales facts have no kind and are not counted here.` })
          : undefined
      }
    >
      <div className="flex flex-col gap-3">
        <p className="max-w-[75ch] text-[0.875rem] leading-6 text-ink2">
          {text({
            sv: "Iris skriver till varje lead ur fakta om leadets produkt och om hela företaget. Det som saknas kan Iris inte använda: lägg till sidan där det står, eller skriv det själv.",
            en: "Iris writes to each lead from facts about the lead's product and about the whole company. What is missing Iris cannot use: add the page where it is written, or write it yourself."
          })}
        </p>
        <Utfallsrad utfall={utfall} />
        <ul className="flex flex-col" aria-labelledby="kb-luckor-rubrik">
          {rader.map((r) => (
            <Luckrad key={r.produkt ?? ""} r={r} skriv={skriv} vidTaket={vidTaket} laggTillSida={laggTillSida} skrivSjalv={skrivSjalv} produktvag={produktvag} />
          ))}
        </ul>
        {luckor.fakta_utan_produkt.length > 0 ? (
          <section aria-labelledby="kb-utan-produkt" className="flex flex-col gap-2 border-t border-ink/[0.07] pt-4">
            <h3 id="kb-utan-produkt" className="font-sans text-[0.875rem] font-semibold tracking-normal text-ink">
              {text({ sv: "Fakta under ett namn som inte är en av era produkter", en: "Facts under a name that is not one of your products" })}
            </h3>
            <p className="max-w-[75ch] text-[0.8125rem] leading-5 text-ink-muted">
              {text({
                sv: "En tjänst på webbplatsen som ni inte lagt upp, eller en produkt ni döpt om. De når inget lead förrän de står under en produkt: lägg upp produkten, eller flytta faktan.",
                en: "A service on the website you have not set up, or a product you renamed. They reach no lead until they are under a product: set up the product, or move the facts."
              })}
            </p>
            <ul className="flex flex-col">
              {luckor.fakta_utan_produkt.map((f) => (
                <Flyttrad key={f.produkt} fran={f.produkt} artiklar={f.artiklar} forslag={f.forslag} egna={egna} skriv={skriv} produktvag={produktvag} flyttad={flyttad} />
              ))}
            </ul>
          </section>
        ) : null}
      </div>
    </Panelkort>
  );
}

function Luckrad({
  r,
  skriv,
  vidTaket,
  laggTillSida,
  skrivSjalv,
  produktvag
}: Readonly<{
  r: Lucka;
  skriv: Skrivratt;
  vidTaket: Localized | null;
  laggTillSida: (lucka: Localized) => void;
  skrivSjalv: (produkt: string | null, slag: Slag) => void;
  produktvag: string;
}>) {
  const { text } = useLocale();
  const namn = r.produkt ?? text({ sv: "Hela företaget", en: "The whole company" });
  const saknas = r.saknas.filter((s): s is Slag => (SLAGEN as readonly string[]).includes(s));
  const forsta = saknas[0] ?? "erbjudande";
  const luckText: Localized = saknas.length
    ? {
        sv: `Saknas för ${r.produkt ?? "hela företaget"}: ${saknas.map((s) => SLAGNAMN[s].sv.toLocaleLowerCase("sv")).join(", ")}.`,
        en: `Missing for ${r.produkt ?? "the whole company"}: ${saknas.map((s) => SLAGNAMN[s].en.toLocaleLowerCase("en")).join(", ")}.`
      }
    : { sv: `Lägg till en sida om ${r.produkt ?? "företaget"}.`, en: `Add a page about ${r.produkt ?? "the company"}.` };
  return (
    <li className="flex flex-col gap-3 border-b border-ink/[0.07] py-3.5 first:pt-1 last:border-b-0 lg:flex-row lg:items-start lg:justify-between">
      <div className="flex min-w-0 flex-col gap-2">
        <span className="flex min-w-0 flex-wrap items-center gap-2">
          <span className="min-w-0 break-words text-[0.875rem] font-semibold text-ink">{namn}</span>
          {!r.kand ? <Badge variant="yellow" label={text({ sv: "Inte bland era produkter", en: "Not among your products" })} /> : null}
        </span>
        <span className="flex flex-wrap gap-1.5">
          {SLAGEN.map((s) => (
            <Slagmarke key={s} lucka={r} slag={s} />
          ))}
        </span>
        {!r.kand ? (
          <span className="max-w-[75ch] text-[0.8125rem] leading-5 text-ink-muted">
            {text({ sv: "Iris använder de här fakta först när tjänsten är en av era produkter. ", en: "Iris uses these facts only once the service is one of your products. " })}
            <a href={produktvag} className="crm-krocklank inline-flex items-center gap-1">
              {text({ sv: "Till era produkter", en: "To your products" })}
              <Icon icon={ArrowRight} size="xsm" color="inherit" />
            </a>
          </span>
        ) : null}
      </div>
      {r.kand && saknas.length > 0 ? (
        <div className="flex shrink-0 flex-wrap gap-2">
          <Button
            size="sm"
            variant="secondary"
            label={text({ sv: "Lägg till sida", en: "Add page" })}
            aria-label={text({ sv: `Lägg till sida för ${namn}`, en: `Add page for ${namn}` })}
            icon={<Icon icon={FilePlus2} size="sm" />}
            isDisabled={!skriv.far || vidTaket != null}
            tooltip={skriv.skal ?? (vidTaket ? text(vidTaket) : undefined)}
            onClick={() => laggTillSida(luckText)}
          />
          <Button
            size="sm"
            variant="ghost"
            label={text({ sv: "Skriv själv", en: "Write it yourself" })}
            aria-label={text({ sv: `Skriv själv för ${namn}`, en: `Write it yourself for ${namn}` })}
            icon={<Icon icon={PenLine} size="sm" />}
            isDisabled={!skriv.far}
            tooltip={skriv.skal ?? undefined}
            onClick={() => skrivSjalv(r.produkt, forsta)}
          />
        </div>
      ) : null}
    </li>
  );
}

const HELA = "__hela_foretaget__";

/** En tjänst eller ett gammalt produktnamn med fakta: flytta till en produkt eller hela företaget. */
function Flyttrad({
  fran,
  artiklar,
  forslag,
  egna,
  skriv,
  produktvag,
  flyttad
}: Readonly<{
  fran: string;
  artiklar: number;
  forslag: number;
  egna: string[];
  skriv: Skrivratt;
  produktvag: string;
  flyttad: (text: Localized, fel: boolean) => void;
}>) {
  const { text } = useLocale();
  const [valt, setTill] = useState<string>(egna[0] ?? HELA);
  // Produktlistan kan ändras medan raden står (en produkt döps om eller tas bort): ett mål som inte
  // längre finns byts mot det första som finns, så att flytten aldrig går till ett försvunnet namn.
  const till = valt === HELA || egna.includes(valt) ? valt : (egna[0] ?? HELA);
  const [flyttar, setFlyttar] = useState(false);
  const antal = [
    artiklar === 1 ? text({ sv: "1 artikel", en: "1 article" }) : artiklar ? text({ sv: `${artiklar} artiklar`, en: `${artiklar} articles` }) : null,
    forslag === 1 ? text({ sv: "1 förslag", en: "1 suggestion" }) : forslag ? text({ sv: `${forslag} förslag`, en: `${forslag} suggestions` }) : null
  ]
    .filter(Boolean)
    .join(", ");

  async function flytta() {
    if (!skriv.far || flyttar) return;
    setFlyttar(true);
    const mal = till === HELA ? null : till;
    try {
      const svar = await kb.flytta(fran, mal);
      const malnamn: Localized = mal ? { sv: mal, en: mal } : { sv: "hela företaget", en: "the whole company" };
      const n = svar.flyttade + svar.forslag;
      const delar: Localized[] = [
        n === 0
          ? { sv: `Inget flyttades till ${malnamn.sv}.`, en: `Nothing was moved to ${malnamn.en}.` }
          : n === 1
            ? { sv: `1 faktum flyttades till ${malnamn.sv}.`, en: `1 fact was moved to ${malnamn.en}.` }
            : { sv: `${n} fakta flyttades till ${malnamn.sv}.`, en: `${n} facts were moved to ${malnamn.en}.` }
      ];
      for (const k of svar.krockar) {
        const skal = KROCK[k.kod] ?? { sv: k.kod, en: k.kod };
        delar.push({ sv: `${k.title} stod kvar: ${skal.sv} Ta bort den ena och flytta igen.`, en: `${k.title} stayed: ${skal.en} Delete one of them and move again.` });
      }
      flyttad({ sv: delar.map((d) => d.sv).join(" "), en: delar.map((d) => d.en).join(" ") }, svar.krockar.length > 0 && n === 0);
    } catch (orsak) {
      flyttad(kbFeltext(orsak), true);
    } finally {
      setFlyttar(false);
    }
  }

  return (
    <li className="flex flex-col gap-3 border-b border-ink/[0.07] py-3 last:border-b-0 lg:flex-row lg:items-end lg:justify-between">
      <div className="flex min-w-0 flex-col gap-1">
        <span className="min-w-0 break-words text-[0.875rem] font-semibold text-ink">{fran}</span>
        <span className="text-[0.8125rem] text-ink-muted">
          {antal}
          {" · "}
          <a href={produktvag} className="crm-krocklank inline-flex items-center gap-1">
            {text({ sv: "Lägg upp produkten", en: "Set up the product" })}
            <Icon icon={ArrowRight} size="xsm" color="inherit" />
          </a>
        </span>
      </div>
      <div className="flex shrink-0 flex-wrap items-end gap-2">
        <div className="w-full sm:w-[220px]">
          <Selector
            label={text({ sv: `Flytta ${fran} till`, en: `Move ${fran} to` })}
            isLabelHidden
            value={till}
            onChange={(v) => v && setTill(String(v))}
            options={[...egna.map((p) => ({ value: p, label: p })), { value: HELA, label: text({ sv: "Hela företaget", en: "The whole company" }) }]}
            width="100%"
            isDisabled={!skriv.far || flyttar}
          />
        </div>
        <Button
          size="md"
          variant="secondary"
          label={text({ sv: "Flytta", en: "Move" })}
          aria-label={text({ sv: `Flytta fakta från ${fran}`, en: `Move facts from ${fran}` })}
          isLoading={flyttar}
          isDisabled={!skriv.far}
          tooltip={skriv.skal ?? text({ sv: "Flyttar faktan. Det som redan finns i målet skrivs aldrig över.", en: "Moves the facts. What is already in the target is never overwritten." })}
          onClick={() => void flytta()}
        />
      </div>
    </li>
  );
}

/**
 * Källorna: sidorna faktan kommer ifrån, sidor kunden lagt till först. Den
 * pågående hämtningen står överst med sitt förlopp, och en källa som hämtas
 * just nu säger det på sin rad.
 */
function Kallkort({
  kallor,
  skanning,
  skriv,
  utfall,
  visaArtiklar,
  laggTillSida,
  startad,
  fel
}: Readonly<{
  kallor: Kallor;
  skanning: Skanning | null;
  skriv: Skrivratt;
  utfall: { text: Localized; fel: boolean } | null;
  visaArtiklar: () => void;
  laggTillSida: () => void;
  startad: (svar: Startsvar, antal: number | null) => void;
  fel: (t: Localized) => void;
}>) {
  const { text } = useLocale();
  const { products } = useDashboard();
  const smal = useSmal();
  const [hamtar, setHamtar] = useState<string | null>(null);
  const pagar = skanning?.status === "pagar";
  const iHamtning = new Set(pagar ? (skanning?.adresser ?? []) : []);
  const f = forloppstext(skanning?.forlopp);
  // Den senaste hämtningen av enskilda sidor, klar eller fallen: dess utfall ur serverns rad (M3).
  const sidutfall = sidhamtningUtfall(skanning, skanning?.fel ? skanningsfel(skanning.fel) : null);

  async function hamtaOm(url: string) {
    if (!skriv.far || hamtar) return;
    setHamtar(url);
    try {
      startad(await kb.sidor([url], products, true), 1);
    } catch (orsak) {
      fel(kbFeltext(orsak));
    } finally {
      setHamtar(null);
    }
  }

  const laggTill = (
    <Button
      size="sm"
      variant="secondary"
      label={text({ sv: "Lägg till sida", en: "Add page" })}
      icon={<Icon icon={FilePlus2} size="sm" />}
      isDisabled={!skriv.far || kallor.tillagda >= kallor.tillagda_tak}
      tooltip={skriv.skal ?? (kallor.tillagda >= kallor.tillagda_tak ? text({ sv: `Ni har lagt till ${kallor.tillagda_tak} sidor, som är taket.`, en: `You have added ${kallor.tillagda_tak} pages, which is the limit.` }) : undefined)}
      onClick={laggTillSida}
    />
  );

  return (
    <Panelkort id="kb-kallor-rubrik" titel={text({ sv: "Källor", en: "Sources" })} hoger={smal ? undefined : laggTill}>
      <div className="flex flex-col gap-3">
        <p className="max-w-[75ch] text-[0.875rem] leading-6 text-ink2">
          {kallor.tillagda > 0
            ? text({
                sv: `Sidorna faktan kommer ifrån. Ni har lagt till ${kallor.tillagda} av högst ${kallor.tillagda_tak} egna sidor, och de läses med varje hel hämtning.`,
                en: `The pages the facts come from. You have added ${kallor.tillagda} of at most ${kallor.tillagda_tak} pages of your own, and they are read with every full fetch.`
              })
            : text({
                sv: `Sidorna faktan kommer ifrån. Hittade hämtningen inte en sida, lägg till den här (högst ${kallor.tillagda_tak}).`,
                en: `The pages the facts come from. If the fetch did not find a page, add it here (at most ${kallor.tillagda_tak}).`
              })}
        </p>
        {smal ? <div>{laggTill}</div> : null}
        {pagar ? (
          <div className="flex flex-col gap-2" role="status">
            <p className="text-[0.875rem] text-ink2">{text(f.text)}</p>
            {f.max ? (
              <ProgressBar label={text({ sv: "Hämtningens förlopp", en: "Progress of the fetch" })} isLabelHidden value={f.varde ?? 0} max={f.max} />
            ) : (
              <ProgressBar label={text({ sv: "Hämtningens förlopp", en: "Progress of the fetch" })} isLabelHidden isIndeterminate />
            )}
          </div>
        ) : null}
        <Utfallsrad utfall={utfall} />
        {sidutfall && skanning && !utfall ? (
          <div className="flex flex-col gap-2" role="status">
            <p className={`max-w-[75ch] text-[0.875rem] leading-6 ${sidutfall.fel ? "text-danger" : "text-ink2"}`}>
              {text(sidutfall.text)}{" "}
              <span className="text-[0.8125rem] text-ink-muted">
                <Timestamp value={skanning.klar_at ?? skanning.startad_at} format="relative" />
              </span>
            </p>
            {skanning.status === "klar" && skanning.utfall ? <Hamtutfall utfall={skanning.utfall} visaArtiklar={visaArtiklar} forslagPa="flik" /> : null}
          </div>
        ) : null}
        {kallor.kallor.length === 0 ? (
          <p className="text-[0.875rem] text-ink-muted">{text({ sv: "Ingen källa ännu. Läs in webbplatsen under Förslag, eller lägg till en sida.", en: "No source yet. Read the website under Suggestions, or add a page." })}</p>
        ) : (
          <ul className="flex flex-col" aria-labelledby="kb-kallor-rubrik">
            {kallor.kallor.map((k) => {
              const nu = iHamtning.has(k.url) || hamtar === k.url;
              const antal = [
                k.artiklar === 1 ? text({ sv: "1 artikel", en: "1 article" }) : text({ sv: `${k.artiklar} artiklar`, en: `${k.artiklar} articles` }),
                k.forslag ? (k.forslag === 1 ? text({ sv: "1 förslag", en: "1 suggestion" }) : text({ sv: `${k.forslag} förslag`, en: `${k.forslag} suggestions` })) : null
              ]
                .filter(Boolean)
                .join(", ");
              return (
                <li key={k.url} className="flex flex-col gap-2 border-b border-ink/[0.07] py-3 last:border-b-0 sm:flex-row sm:items-center sm:justify-between">
                  <div className="flex min-w-0 flex-col gap-1">
                    <span className="flex min-w-0 flex-wrap items-center gap-2">
                      <Kallank url={k.url} prefix={false} />
                      {k.tillagd_av_kund ? <Badge variant="blue" label={text({ sv: "Tillagd av er", en: "Added by you" })} /> : null}
                      {lastMedJs(k.via) ? <Badge variant="neutral" label={text({ sv: "Läst med JavaScript", en: "Read with JavaScript" })} /> : null}
                      {k.lasbar === false ? <Badge variant="red" label={text({ sv: "Ingen läsbar text", en: "No readable text" })} /> : null}
                    </span>
                    <span className="text-[0.8125rem] text-ink-muted">
                      {antal}
                      {nu ? (
                        text({ sv: " · hämtas nu", en: " · being fetched now" })
                      ) : k.senast_hamtad ? (
                        <>
                          {text({ sv: " · hämtad ", en: " · fetched " })}
                          <Timestamp value={k.senast_hamtad} format="relative" />
                        </>
                      ) : (
                        text({ sv: " · inte hämtad ännu", en: " · not fetched yet" })
                      )}
                    </span>
                  </div>
                  <div className="shrink-0">
                    <Button
                      size="sm"
                      variant="ghost"
                      label={text({ sv: "Hämta om", en: "Fetch again" })}
                      aria-label={text({ sv: `Hämta om: ${k.url}`, en: `Fetch again: ${k.url}` })}
                      icon={<Icon icon={RotateCcw} size="sm" />}
                      isLoading={hamtar === k.url}
                      isDisabled={!skriv.far || pagar || (hamtar != null && hamtar !== k.url)}
                      tooltip={skriv.skal ?? (pagar ? text({ sv: "En hämtning pågår. Hämta om när den är klar.", en: "A fetch is running. Fetch again when it is done." }) : text({ sv: "Läser sidan igen. Det som ändrats blir förslag.", en: "Reads the page again. What changed becomes suggestions." }))}
                      onClick={() => void hamtaOm(k.url)}
                    />
                  </div>
                </li>
              );
            })}
          </ul>
        )}
        {kallor.webbplats ? (
          <p className="inline-flex items-center gap-1.5 text-[0.8125rem] text-ink-muted">
            <Icon icon={Globe} size="xsm" color="inherit" />
            {text({ sv: `Er webbplats: ${vard(kallor.webbplats)}`, en: `Your website: ${vard(kallor.webbplats)}` })}
          </p>
        ) : null}
      </div>
    </Panelkort>
  );
}
