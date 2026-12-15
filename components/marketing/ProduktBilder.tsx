import {
  Check,
  Hand,
  MessageCircle,
  Paperclip,
  Scissors,
  Send,
  Smile,
  Sparkles,
  X
} from "lucide-react";
import Link from "next/link";
import { LiveText } from "@/components/marketing/LiveText";
import { PUBLIKT_EXEMPELMEJL } from "@/lib/data/exempelmejl";
import type { Locale, Localized } from "@/lib/i18n";
import type { ProductKey } from "@/lib/routes";
import { cn } from "@/lib/utils";

/* Snajp · genre: nordic-editorial · design-system: DESIGN.md · designed-as-app */

/**
 * Produktbilderna — sektionen som ersatte problemtexten (2026-09-21).
 *
 * Två renderade produktytor per agent, sida vid sida: ingen skärmdump, ingen
 * fejkad webbläsarram, utan samma ytor som produkten faktiskt ritar, byggda i
 * samma tokens. DESIGN.md:s ärlighetsregel gäller: allt innehåll är
 * exempeldata och raden under sektionen säger det.
 *
 * Ordningen växlar per produkt ("andra sidan uppifrån" — Sebbes ord): den som
 * bläddrar mellan flikarna ska se bilderna byta sida, inte samma uppställning
 * tre gånger.
 *
 * Ytan är en ILLUSTRATION: inga riktiga knappar, allt är spans och div:ar,
 * aria-hidden på interiören så en skärmläsare får bildtexten i stället för
 * fyrtio rader låtsas-UI. Widgetens ruta bär "Powered by Snajp" och medvetet
 * INGET företagsnamn — på kundens sajt står kundens logotyp där, och en
 * påhittad logga här hade varit ett påstående om en kund som inte finns.
 *
 * Språk: ytornas gränssnitt (rubriker, knappar, statusar) följer språkvalet.
 * Exempeldatan i dem (kundmejl, bolag, BAS-konton) är svensk med flit: det är
 * svenska kunders vardag som visas.
 */

/** `kompakt`: ytan svävar i startsidans hjälte, en tredjedel så bred som här. */
export type Yta = (props: Readonly<{ locale: Locale; kompakt?: boolean }>) => React.ReactNode;
type Falt = { rubrik: Localized; bild: Yta; not: Localized };

function T({ text, locale }: Readonly<{ text: Localized; locale: Locale }>) {
  return <>{text[locale]}</>;
}

const UI = {
  fraga: { sv: "Undrar du något?", en: "Any questions?" },
  fragaOss: { sv: "Fråga oss direkt här.", en: "Ask us right here." },
  skriv: { sv: "Skriv ditt meddelande …", en: "Write your message …" },
  vantar: { sv: "Väntar på dig", en: "Waiting for you" },
  skickat: { sv: "Skickat", en: "Sent" },
  eskalerat: { sv: "Eskalerat", en: "Escalated" },
  offertforfragan: { sv: "Offertförfrågan", en: "Quote request" },
  orderstatus: { sv: "Orderstatus", en: "Order status" },
  betalning: { sv: "Betalning", en: "Payment" },
  fran: { sv: "Från:", en: "From:" },
  agentensUtkast: { sv: "Agentens utkast", en: "Agent's draft" },
  godkannSkicka: { sv: "Godkänn & skicka", en: "Approve & send" },
  taOver: { sv: "Ta över", en: "Take over" },
  forbattra: { sv: "Förbättra", en: "Improve" },
  kortare: { sv: "Kortare", en: "Shorter" },
  personlig: { sv: "Mer personlig", en: "More personal" },
  nyaLeads: { sv: "Nya leads i natt", en: "New leads overnight" },
  irisLaste: {
    sv: "Iris har läst platsannonser, pressmeddelanden och bolagens egna sajter.",
    en: "Iris has read job ads, press releases and the companies' own sites."
  },
  poang: {
    sv: "Poängen är matchningen mot er kundprofil. Under 70 sorteras bort.",
    en: "The score is the match against your customer profile. Below 70 is filtered out."
  },
  utkastTill: { sv: "Utkast till", en: "Draft for" },
  till: { sv: "Till:", en: "To:" },
  amne: { sv: "Ämne:", en: "Subject:" },
  niSaljer: { sv: "Ni säljer kontorsstädning.", en: "You sell office cleaning." },
  irisHittade: {
    sv: "Iris hittade Fjällvind Energi, som öppnar nytt kontor i Östersund.",
    en: "Iris found Fjällvind Energi, which is opening a new office in Östersund."
  },
  godkannOchSkicka: { sv: "Godkänn och skicka", en: "Approve and send" },
  redigera: { sv: "Redigera", en: "Edit" },
  hoppaOver: { sv: "Hoppa över", en: "Skip" },
  kalla: {
    sv: "Varje rad i mejlet pekar på en källa: platsannonsen, pressnotisen eller bolagets egen sajt. Inget skickas utan ditt godkännande.",
    en: "Every line in the email points to a source: the job ad, the press note or the company's own site. Nothing is sent without your approval."
  },
  bokfort: { sv: "Bokfört", en: "Posted" },
  kvittonUrMejlen: { sv: "Kvitton ur mejlen", en: "Receipts from your email" },
  lasesIn: {
    sv: "Läses in av sig själva. Vidarebefordra eller fota resten.",
    en: "They come in on their own. Forward or photograph the rest."
  },
  aritmetik: {
    sv: "Modellen läser av kvittot; all aritmetik räknas i kod, på öret.",
    en: "The model reads the receipt; all arithmetic is done in code, to the öre."
  },
  verifikat: { sv: "Verifikat", en: "Voucher" },
  konto: { sv: "Konto", en: "Account" },
  debet: { sv: "Debet", en: "Debit" },
  kredit: { sv: "Kredit", en: "Credit" },
  godkann: { sv: "Godkänn", en: "Approve" },
  andraKonto: { sv: "Ändra konto", en: "Change account" },
  osakert: {
    sv: "Osäkert belopp eller utländsk valuta flaggas för granskning, aldrig en gissning i bokföringen.",
    en: "An uncertain amount or a foreign currency is flagged for review, never a guess in the books."
  }
} satisfies Record<string, Localized>;

/* Exempeldata: svenska kunders mejl, desamma på båda språken. */
const CHATT_FRAGA = "Hej! Vad kostar frakten?";
const CHATT_SVAR = "Frakten är 49 kr, och fri frakt över 499 kr. Beställer du före kl. 14 skickas paketet samma dag. Vill du veta leveranstiden till din ort?"; // inte-copy
const ARENDE_HLR = "Offert HLR-utbildning, 40 pers";
const ARENDE_ORDER = "Var är min beställning?"; // inte-copy
const ARENDE_OCR = "Faktura saknar OCR";
const MARIA_MEJL = "Hej! Vi vill utbilda 40 medarbetare i HLR under hösten. Vad skulle det landa på, och vad ingår?"; // inte-copy
const MARIA_UTKAST = "Hej Maria! Tack för er förfrågan. För 40 deltagare blir det 1 200 kr per person: totalt 48 000 kr exkl. moms. Instruktör, material och intyg ingår, hos er eller i våra lokaler. Offerten gäller 30 dagar. Vilka veckor passar er?"; // inte-copy
/* Exemplet bär hela kedjan: vad kunden säljer, bolaget Iris hittade och mejlet dit.
   Alla bolag i listan är tänkbara kunder till samma städfirma (Sebbe 2026-12-14). */
const IRIS_BOLAG = "Fjällvind Energi"; // inte-copy
const ANNA_MOTTAGARE = "Anna Lind, kontorschef";
const ANNA_AMNE = "Städning på nya kontoret"; // inte-copy
const ANNA_MEJL = "Hej Anna,\n\nSnart öppnar ert nya kontor i Östersund. Vi städar kontor åt företag i hela stan och kan börja samma dag som ni flyttar in.\n\nSka jag skicka ett pris på städning en gång i veckan?"; // inte-copy

/* -- Småbitar som återkommer i flera ytor ---------------------------------- */

function Badge({
  children,
  ton = "neutral"
}: Readonly<{ children: React.ReactNode; ton?: "neutral" | "warn" | "good" }>) {
  const toner = {
    neutral: "border-ink/10 bg-ink/[0.035] text-ink-muted",
    warn: "border-ochre/25 bg-ochre/10 text-ink",
    good: "border-moss/20 bg-moss/10 text-moss"
  };
  return (
    <span
      className={cn(
        "inline-flex shrink-0 items-center rounded-[6px] border px-2 py-0.5 text-[0.6875rem] font-medium",
        toner[ton]
      )}
    >
      {children}
    </span>
  );
}

/**
 * Fälten i ytorna svarar på pekaren som i Email Studio och supportinkorgen (Anton
 * 2026-11-09): knappar slår om, rader tonas och textfält får mörkare kant. Ytan är
 * en bild av produkten, så ett klick tar besökaren till demon där knapparna gör något
 * (länken runt ytan i ProduktBilder och Startsida).
 */
const RAD = "cursor-pointer transition-colors peka:bg-ink/[0.05]";
const TEXTFALT = "cursor-text transition-colors peka:border-ink/35";

function Knapp({
  children,
  variant = "sekundar"
}: Readonly<{ children: React.ReactNode; variant?: "primar" | "sekundar" }>) {
  return (
    <span
      className={cn(
        "inline-flex cursor-pointer items-center gap-1.5 rounded-input px-3 py-1.5 text-[0.75rem] font-semibold transition-colors active:translate-y-px",
        variant === "primar" ? "bg-ink text-paper peka:bg-ink2" : "border border-ink/15 bg-paper text-ink peka:border-ink peka:bg-ink peka:text-paper"
      )}
    >
      {children}
    </span>
  );
}

/* -- Ytan 1: chattwidgeten på kundens sajt ---------------------------------- */

function WidgetYta({ locale }: Readonly<{ locale: Locale }>) {
  return (
    <div aria-hidden className="relative flex min-h-[420px] items-end justify-end bg-paper2/50 p-5 sm:p-7">
      {/* Kundens sida antyds med två textplan — inte en fejkad webbläsare. */}
      <div className="absolute left-5 top-6 hidden opacity-45 sm:block">
        <div className="h-2.5 w-24 rounded-full bg-ink/20" />
        <div className="mt-3 h-2 w-40 rounded-full bg-ink/10" />
        <div className="mt-2 h-2 w-32 rounded-full bg-ink/10" />
      </div>

      <div className="flex w-full max-w-[300px] flex-col items-end gap-3">
        {/* Chattpanelen, öppen. Samma anatomi som EmbedYta/SupportChat. */}
        <div className="w-full overflow-hidden rounded-[16px] border border-ink/12 bg-paper shadow-[0_12px_36px_oklch(var(--ink)/0.16)]">
          <div className="flex items-center justify-between border-b border-ink/10 px-4 py-2.5">
            <span className="kicker text-mineral">Powered by Snajp</span>
            <X className="h-3.5 w-3.5 cursor-pointer text-ink-subtle transition-colors peka:text-ink" />
          </div>
          <div className="space-y-2.5 px-3.5 py-3.5 text-[0.75rem] leading-[1.5]">
            <div className="ml-auto w-fit max-w-[85%] rounded-[12px] rounded-br-[4px] bg-ink px-3 py-2 text-paper">
              {CHATT_FRAGA}
            </div>
            <div className="w-fit max-w-[90%] rounded-[12px] rounded-bl-[4px] border border-ink/10 bg-paper2/70 px-3 py-2 text-ink">
              {CHATT_SVAR}
            </div>
          </div>
          <div className="group/skriv flex cursor-text items-center gap-2 border-t border-ink/10 px-3.5 py-2.5 transition-colors peka:bg-ink/[0.04]">
            <span className="flex-1 text-[0.75rem] text-ink-subtle transition-colors group-hover/skriv:text-ink-muted">
              <T text={UI.skriv} locale={locale} />
            </span>
            <span className="flex h-7 w-7 cursor-pointer items-center justify-center rounded-full bg-ink text-paper transition-colors peka:bg-ink2">
              <Send className="h-3.5 w-3.5" />
            </span>
          </div>
        </div>

        {/* Inbjudan + knappen — stängda läget, Skatteverkets mönster. */}
        <div className="flex items-end gap-2.5">
          <div className="cursor-pointer rounded-[12px] border border-ink/10 bg-paper px-3 py-2 text-[0.75rem] shadow-[0_6px_20px_oklch(var(--ink)/0.10)] transition-colors peka:border-ink/35">
            <span className="block font-semibold text-ink">
              <T text={UI.fraga} locale={locale} />
            </span>
            <span className="block text-ink-muted">
              <T text={UI.fragaOss} locale={locale} />
            </span>
          </div>
          <span className="flex h-11 w-11 shrink-0 cursor-pointer items-center justify-center rounded-full bg-ink text-paper shadow-[0_6px_20px_oklch(var(--ink)/0.22)] transition-colors peka:bg-ink2">
            <MessageCircle className="h-5 w-5" />
          </span>
        </div>
      </div>
    </div>
  );
}

/* -- Ytan 2: supportinkorgen med offertutkastet ----------------------------- */

function InkorgYta({ locale, kompakt = false }: Readonly<{ locale: Locale; kompakt?: boolean }>) {
  return (
    <div
      aria-hidden
      className={cn("grid gap-0 bg-paper text-left", !kompakt && "min-h-[420px] sm:grid-cols-[minmax(0,2fr)_minmax(0,3fr)]")}
    >
      {/* Ärendelistan. Kompakt står bara det öppna ärendet: listan ryms inte i hjältens ruta. */}
      <div className={cn("hidden border-r border-ink/10 p-4", !kompakt && "sm:block")}>
        <div className="divide-y divide-ink/10 border-y border-ink/12 text-[0.75rem]">
          <div className="cursor-pointer bg-paper2/60 py-2.5 pl-2 pr-1 transition-colors peka:bg-paper2">
            <span className="flex items-baseline justify-between gap-2">
              <span className="truncate font-medium text-ink">{ARENDE_HLR}</span>
              <Badge ton="warn">
                <T text={UI.vantar} locale={locale} />
              </Badge>
            </span>
            <span className="mt-0.5 block truncate text-ink-subtle">
              Maria Ek · <T text={UI.offertforfragan} locale={locale} />
            </span>
          </div>
          <div className={cn("py-2.5 pl-2 pr-1", RAD)}>
            <span className="flex items-baseline justify-between gap-2">
              <span className="truncate font-medium text-ink">{ARENDE_ORDER}</span>
              <Badge ton="good">
                <T text={UI.skickat} locale={locale} />
              </Badge>
            </span>
            <span className="mt-0.5 block truncate text-ink-subtle">
              Johan Berg · <T text={UI.orderstatus} locale={locale} />
            </span>
          </div>
          <div className={cn("py-2.5 pl-2 pr-1", RAD)}>
            <span className="flex items-baseline justify-between gap-2">
              <span className="truncate font-medium text-ink">{ARENDE_OCR}</span>
              <Badge>
                <T text={UI.eskalerat} locale={locale} />
              </Badge>
            </span>
            <span className="mt-0.5 block truncate text-ink-subtle">
              Ali Rahim · <T text={UI.betalning} locale={locale} />
            </span>
          </div>
        </div>
      </div>

      {/* Det öppna ärendet med agentens utkast */}
      <div className="p-4 sm:p-5">
        <p className="text-[0.875rem] font-semibold text-ink">{ARENDE_HLR}</p>
        <p className="mt-0.5 text-[0.6875rem] text-ink-subtle">
          <T text={UI.fran} locale={locale} />{" "}Maria Ek &lt;maria.ek@exempel.se&gt;
        </p>
        <p className="mt-2 border-l border-ink/15 pl-3 text-[0.75rem] leading-[1.55] text-ink-muted">
          {MARIA_MEJL}
        </p>

        <p className="mt-4 font-display text-[0.9375rem] text-ink">
          <T text={UI.agentensUtkast} locale={locale} />
        </p>
        <div className={cn("mt-1.5 rounded-input border border-ink/12 bg-paper px-3 py-2.5 text-[0.75rem] leading-[1.55] text-ink", TEXTFALT)}>
          <LiveText text={MARIA_UTKAST} />
        </div>

        <div className="mt-3 flex flex-wrap items-center gap-1.5">
          <Knapp variant="primar">
            <Check className="h-3 w-3" />
            <T text={UI.godkannSkicka} locale={locale} />
          </Knapp>
          <Knapp>
            <Hand className="h-3 w-3" />
            <T text={UI.taOver} locale={locale} />
          </Knapp>
          <span className="mx-0.5 h-4 w-px bg-ink/15" />
          <Knapp>
            <Sparkles className="h-3 w-3" />
            <T text={UI.forbattra} locale={locale} />
          </Knapp>
          {kompakt ? null : (
            <>
              <Knapp>
                <Scissors className="h-3 w-3" />
                <T text={UI.kortare} locale={locale} />
              </Knapp>
              <Knapp>
                <Smile className="h-3 w-3" />
                <T text={UI.personlig} locale={locale} />
              </Knapp>
            </>
          )}
        </div>
      </div>
    </div>
  );
}

/* -- Ytan 3: Iris hittar och skriver ---------------------------------------- */

function IrisListYta({ locale }: Readonly<{ locale: Locale }>) {
  const rader = [
    { bolag: IRIS_BOLAG, grund: "Öppnar nytt kontor i Östersund", poang: "87" }, // inte-copy
    { bolag: "Byggnads AB Norr", grund: "Flyttar till större lokaler", poang: "82" }, // inte-copy
    { bolag: "Redovisningsbyrån Norr", grund: "Öppnar sitt andra kontor", poang: "74" }, // inte-copy
    { bolag: "Teknikkonsult Mitt", grund: "Anställer tio till kontoret", poang: "71" } // inte-copy
  ];
  return (
    <div aria-hidden className="flex min-h-[420px] flex-col bg-paper p-4 text-left sm:p-5">
      <p className="text-[0.875rem] font-semibold text-ink">
        <T text={UI.nyaLeads} locale={locale} />
      </p>
      <p className="mt-0.5 text-[0.6875rem] text-ink-subtle">
        <T text={UI.irisLaste} locale={locale} />
      </p>
      <div className="mt-3 divide-y divide-ink/10 border-y border-ink/12">
        {rader.map((rad) => (
          <div key={rad.bolag} className={cn("flex items-center gap-3 py-3", RAD)}>
            <span className="numeral w-12 text-[1.75rem]">{rad.poang}</span>
            <span className="min-w-0">
              <span className="block truncate text-[0.8125rem] font-medium text-ink">
                {rad.bolag}
              </span>
              <span className="block truncate text-[0.6875rem] text-ink-subtle">{rad.grund}</span>
            </span>
          </div>
        ))}
      </div>
      <p className="mt-auto pt-3 text-[0.6875rem] text-ink-subtle">
        <T text={UI.poang} locale={locale} />
      </p>
    </div>
  );
}

function IrisUtkastYta({ locale, kompakt = false }: Readonly<{ locale: Locale; kompakt?: boolean }>) {
  return (
    <div aria-hidden className={cn("flex flex-col bg-paper p-4 text-left sm:p-5", !kompakt && "min-h-[420px]")}>
      <p className="mb-3 border-b border-ink/10 pb-3 text-[0.75rem] leading-[1.5] text-ink-muted">
        <span className="font-semibold text-ink">
          <T text={UI.niSaljer} locale={locale} />
        </span>{" "}
        <T text={UI.irisHittade} locale={locale} />
      </p>
      <p className="text-[0.875rem] font-semibold text-ink">
        <T text={UI.utkastTill} locale={locale} /> {IRIS_BOLAG}
      </p>
      <p className="mt-0.5 text-[0.6875rem] text-ink-subtle">
        <T text={UI.till} locale={locale} /> {ANNA_MOTTAGARE} · <T text={UI.amne} locale={locale} />{" "}
        {ANNA_AMNE}
      </p>
      {/* Mejlet skriver sig självt: texten skrivs fram när rutan har landat. */}
      <div className={cn("mt-3 whitespace-pre-line rounded-input border border-ink/12 bg-paper px-3 py-2.5 text-[0.75rem] leading-[1.55] text-ink", TEXTFALT)}>
        <LiveText text={ANNA_MEJL} />
      </div>
      <div className="mt-3 flex flex-wrap items-center gap-1.5">
        <Knapp variant="primar">
          <Check className="h-3 w-3" />
          <T text={UI.godkannOchSkicka} locale={locale} />
        </Knapp>
        <Knapp>
          <T text={UI.redigera} locale={locale} />
        </Knapp>
        <Knapp>
          <T text={UI.hoppaOver} locale={locale} />
        </Knapp>
      </div>
      {/* Kompakt (hjälten): utan fotnoten, så att hela hjälten ryms i en skärm. */}
      {kompakt ? null : (
        <p className="mt-auto border-t border-ink/10 pt-2.5 text-[0.6875rem] leading-[1.5] text-ink-subtle">
          <T text={UI.kalla} locale={locale} />
        </p>
      )}
    </div>
  );
}

/* Knapparna i Email Studio, samma namn och ordning som i editorn
   (components/email/EmailStudioEditor.tsx, STUDIO_ACTIONS). Står här och inte
   importerade: editorn är en klientmodul, och ytorna renderas också på servern. */
const STUDIO_KNAPPAR: Localized[] = [
  { sv: "Kortare", en: "Shorter" },
  { sv: "Skriv om", en: "Rewrite" },
  { sv: "Förbättra", en: "Improve" },
  { sv: "Personalisera", en: "Personalise" },
  { sv: "Översätt", en: "Translate" },
  { sv: "A/B-varianter", en: "A/B variants" },
  { sv: "Uppföljning", en: "Follow-up" },
  { sv: "Analysera", en: "Analyse" }
];

const STUDIO = {
  amnesrad: { sv: "Ämnesrad", en: "Subject line" },
  mejltext: { sv: "Mejltext", en: "Email body" }
} satisfies Record<string, Localized>;

/**
 * Email Studio i hjälten (Sebbe 2026-12-15): samma mejl som Email Studio-panelen
 * längre ner på startsidan (lib/data/exempelmejl.ts), i stället för utkastet till
 * ett leadsbolag. Ytan är en bild; knapparna gör något i panelen och i demon.
 */
function EmailStudioYta({ locale, kompakt = false }: Readonly<{ locale: Locale; kompakt?: boolean }>) {
  return (
    <div aria-hidden className={cn("flex flex-col bg-paper text-left", !kompakt && "min-h-[420px]")}>
      <div className="border-b border-ink/10 bg-paper2/60 px-4 py-2.5 sm:px-5">
        <span className="text-[0.75rem] font-medium tracking-[0.02em] text-ink-subtle">Email Studio</span>
      </div>
      <div className="p-4 sm:p-5">
        <p className="text-[0.6875rem] text-ink-subtle">
          <T text={STUDIO.amnesrad} locale={locale} />
        </p>
        <div className={cn("mt-1 rounded-input border border-ink/12 bg-paper px-3 py-2 text-[0.8125rem] font-semibold text-ink", TEXTFALT)}>
          {PUBLIKT_EXEMPELMEJL.subject[locale]}
        </div>
        <p className="mt-3 text-[0.6875rem] text-ink-subtle">
          <T text={STUDIO.mejltext} locale={locale} />
        </p>
        {/* Mejlet skriver sig självt: texten skrivs fram när rutan har landat. */}
        <div className={cn("mt-1 whitespace-pre-line rounded-input border border-ink/12 bg-paper px-3 py-2.5 text-[0.75rem] leading-[1.55] text-ink", TEXTFALT)}>
          <LiveText text={PUBLIKT_EXEMPELMEJL.body[locale]} />
        </div>
        <div className="mt-3 flex flex-wrap gap-x-1 gap-y-0.5 border-t border-ink/10 pt-2.5 text-[0.6875rem] text-ink">
          {STUDIO_KNAPPAR.map((knapp) => (
            <span key={knapp.sv} className={cn("rounded-input px-1 py-0.5", RAD)}>
              <T text={knapp} locale={locale} />
            </span>
          ))}
        </div>
      </div>
    </div>
  );
}

/* -- Ytan 4: kvittoagenten -------------------------------------------------- */

function KvittoListYta({ locale }: Readonly<{ locale: Locale }>) {
  const rader = [
    { fran: "Circle K", belopp: "749,00 kr", status: UI.vantar, ton: "warn" as const },
    { fran: "ICA Maxi", belopp: "482,50 kr", status: UI.bokfort, ton: "good" as const },
    { fran: "SJ", belopp: "1 245,00 kr", status: UI.bokfort, ton: "good" as const },
    { fran: "Bauhaus", belopp: "1 899,00 kr", status: UI.bokfort, ton: "good" as const },
    { fran: "Postnord", belopp: "165,00 kr", status: UI.bokfort, ton: "good" as const }
  ];
  return (
    <div aria-hidden className="flex min-h-[420px] flex-col bg-paper p-4 text-left sm:p-5">
      <p className="text-[0.875rem] font-semibold text-ink">
        <T text={UI.kvittonUrMejlen} locale={locale} />
      </p>
      <p className="mt-0.5 text-[0.6875rem] text-ink-subtle">
        <T text={UI.lasesIn} locale={locale} />
      </p>
      <div className="mt-3 divide-y divide-ink/10 border-y border-ink/12 text-[0.75rem]">
        {rader.map((rad) => (
          <div key={rad.fran} className={cn("flex items-center justify-between gap-3 py-3", RAD)}>
            <span className="flex min-w-0 items-center gap-2.5">
              <Paperclip className="h-3.5 w-3.5 shrink-0 text-ink-subtle" />
              <span className="truncate font-medium text-ink">{rad.fran}</span>
            </span>
            <span className="flex shrink-0 items-center gap-2.5">
              <span className="tabular-nums text-ink">{rad.belopp}</span>
              <Badge ton={rad.ton}>
                <T text={rad.status} locale={locale} />
              </Badge>
            </span>
          </div>
        ))}
      </div>
      <p className="mt-auto pt-3 text-[0.6875rem] leading-[1.5] text-ink-subtle">
        <T text={UI.aritmetik} locale={locale} />
      </p>
    </div>
  );
}

function VerifikatYta({ locale }: Readonly<{ locale: Locale }>) {
  return (
    <div aria-hidden className="flex min-h-[420px] flex-col bg-paper p-4 text-left sm:p-5">
      <p className="text-[0.875rem] font-semibold text-ink">
        <T text={UI.verifikat} locale={locale} /> V-231 · Circle K
      </p>
      <p className="mt-0.5 text-[0.6875rem] text-ink-subtle">Drivmedel, betalkort · 18 sep 2026</p>
      <div className="mt-3 border-y border-ink/12 text-[0.75rem]">
        <div className="grid grid-cols-[1fr_auto_auto] gap-x-4 border-b border-ink/10 py-2 text-[0.6875rem] text-ink-subtle">
          <span>
            <T text={UI.konto} locale={locale} />
          </span>
          <span className="text-right">
            <T text={UI.debet} locale={locale} />
          </span>
          <span className="text-right">
            <T text={UI.kredit} locale={locale} />
          </span>
        </div>
        {[
          ["5611 Drivmedel", "599,20", ""],
          ["2641 Ingående moms", "149,80", ""], // inte-copy
          ["1930 Företagskonto", "", "749,00"] // inte-copy
        ].map(([konto, debet, kredit]) => (
          <div
            key={konto}
            className={cn("grid grid-cols-[1fr_auto_auto] gap-x-4 border-b border-ink/10 py-2 last:border-b-0", RAD)}
          >
            <span className="truncate text-ink">{konto}</span>
            <span className="min-w-[4.5rem] text-right tabular-nums text-ink">{debet}</span>
            <span className="min-w-[4.5rem] text-right tabular-nums text-ink">{kredit}</span>
          </div>
        ))}
      </div>
      <div className="mt-3 flex flex-wrap items-center gap-1.5">
        <Knapp variant="primar">
          <Check className="h-3 w-3" />
          <T text={UI.godkann} locale={locale} />
        </Knapp>
        <Knapp>
          <T text={UI.andraKonto} locale={locale} />
        </Knapp>
      </div>
      <p className="mt-auto pt-3 text-[0.6875rem] leading-[1.5] text-ink-subtle">
        <T text={UI.osakert} locale={locale} />
      </p>
    </div>
  );
}

/* -- Sektionen --------------------------------------------------------------- */

const FALT: Record<ProductKey, [Falt, Falt]> = {
  support: [
    {
      rubrik: { sv: "Chatten på er egen sajt", en: "The chat on your own site" },
      bild: WidgetYta,
      not: {
        sv: "En rad kod. Stängd tills besökaren behöver den, i era färger, och svaren kommer ur er kunskapsbas.",
        en: "One line of code. Closed until the visitor needs it, in your colours, with answers from your knowledge base."
      }
    },
    {
      rubrik: { sv: "Inkorgen sköter sig själv", en: "The inbox runs itself" },
      bild: InkorgYta,
      not: {
        sv: "Agenten sorterar, skriver utkastet och räknar fram offerten. Du trycker Godkänn, eller låter den skriva om sig.",
        en: "The agent sorts, drafts the reply and works out the quote. You press Approve, or have it rewrite itself."
      }
    }
  ],
  leads: [
    {
      rubrik: { sv: "Mejlet skriver sig självt", en: "The email writes itself" },
      bild: IrisUtkastYta,
      not: {
        sv: "Personligt, grundat i researchen och i ert erbjudande. Du är alltid den som trycker godkänn och skicka.",
        en: "Personal, grounded in the research and your offer. You are always the one who presses approve and send."
      }
    },
    {
      rubrik: { sv: "Iris hittar bolagen åt dig", en: "Iris finds the companies for you" },
      bild: IrisListYta,
      not: {
        sv: "Tjugo minuters research per bolag blir en poängsatt lista över dem som är värda din tid, varje morgon.",
        en: "Twenty minutes of research per company becomes a scored list of the ones worth your time, every morning."
      }
    }
  ],
  bookkeeping: [
    {
      rubrik: { sv: "Kvittona samlar ihop sig", en: "The receipts gather themselves" },
      bild: KvittoListYta,
      not: {
        sv: "Ur mejlen, ur plånboken, ur mobilen. Inget blir liggande till kvartalets sista kväll.",
        en: "From your inbox, your wallet, your phone. Nothing sits around until the last night of the quarter."
      }
    },
    {
      rubrik: { sv: "Färdiga verifikat, på öret", en: "Finished vouchers, to the öre" },
      bild: VerifikatYta,
      not: {
        sv: "Kontering och moms föreslås klart. Du godkänner raden, eller ändrar kontot med två klick.",
        en: "Posting and VAT come ready. You approve the row, or change the account in two clicks."
      }
    }
  ]
};

/**
 * Ytorna en och en, för sökordssidorna (components/marketing/Landningssida.tsx).
 * Kvittoytorna står inte med: tillägget säljs inte och har ingen sökordssida.
 */
export const PRODUKTYTOR = {
  widget: WidgetYta,
  inkorg: InkorgYta,
  irisLista: IrisListYta,
  irisUtkast: IrisUtkastYta,
  emailStudio: EmailStudioYta
} satisfies Record<string, Yta>;

export type ProduktYta = keyof typeof PRODUKTYTOR;

export const EXEMPELRAD: Localized = {
  sv: "Ytorna ovan är produktens egna, återgivna med exempeldata.",
  en: "The surfaces above are the product's own, shown with example data."
};

/**
 * `fullt`: startsidans flöde (Startsida.tsx). Rutan glider in först när den står
 * helt i bild, i samma kö som stegen runt den (useLandingMotion, data-full).
 */
/** Demon där ytans knappar gör något. Kvittoagenten är vilande och har ingen. */
const YTANS_DEMO: Partial<Record<ProductKey, string>> = { leads: "/demo/leads", support: "/demo/support" };

export function ProduktBilder({
  product,
  locale,
  fullt = false
}: Readonly<{ product: ProductKey; locale: Locale; fullt?: boolean }>) {
  const [vanster, hoger] = FALT[product];
  const demo = YTANS_DEMO[product];
  return (
    // Toppen nära löftet ovanför: punkterna där slutar i samma tanke som ytorna här
    // visar, och 240 px luft mellan dem lästes som att sidan tog slut (Anton 2026-10-19).
    <section data-mo="produktbilder" className="border-b border-ink/12">
      <div className="mx-auto max-w-[1480px] px-6 pb-24 pt-4 md:px-10 md:pb-32 md:pt-6">
        <div className="grid grid-cols-1 gap-y-14 lg:grid-cols-2 lg:gap-x-12">
          {[vanster, hoger].map((falt, i) => {
            const Bild = falt.bild;
            // data-case: rutan glider in från sin sida och fjädrar tillbaka, och
            // bildtexten avtäcks först när den landat; en ruta i taget
            // (useLandingMotion, caseEntry). key per språk på bildtexten: dess
            // rader spaltas av SplitText, och React ska byta noderna, inte diffa i dem.
            return (
              <figure key={falt.rubrik.sv} data-case data-full={fullt || undefined}>
                {/* data-hole: ytan lyfts ur dygnsljuset (LandingPhoto) så att
                    produktens egna färger står kvar. */}
                <div
                  data-case-box
                  data-from={i === 0 ? "left" : "right"}
                  data-hole
                  className="overflow-hidden rounded-panel border border-ink/12 bg-paper"
                >
                  <div className="case-zoom">
                    {/* Ytan är dekor för skärmläsaren (aria-hidden), så länken tar inte
                        fokus: vägen till demon med tangentbord är länken i sektionen. */}
                    {demo ? (
                      <Link href={demo} aria-hidden tabIndex={-1} className="block">
                        <Bild locale={locale} />
                      </Link>
                    ) : (
                      <Bild locale={locale} />
                    )}
                  </div>
                </div>
                <figcaption key={locale} className="mt-5">
                  <p data-case-text className="font-display text-[1.375rem] font-semibold leading-tight tracking-[-0.015em] text-ink">
                    <T text={falt.rubrik} locale={locale} />
                  </p>
                  <p data-case-text className="mt-2 max-w-[52ch] text-[0.9375rem] leading-[1.6] text-ink-muted">
                    <T text={falt.not} locale={locale} />
                  </p>
                </figcaption>
              </figure>
            );
          })}
        </div>
        <p className="mt-8 text-[0.8125rem] text-ink-subtle">
          <T text={EXEMPELRAD} locale={locale} />
        </p>
      </div>
    </section>
  );
}
