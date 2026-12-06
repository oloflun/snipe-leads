"use client";

/**
 * Snajp CRM:s verktygslåda: de små delarna varje vy bygger av
 * (docs/crm/DESIGN-CRM.md). Importera härifrån i stället för att rita egna
 * chips, piller eller kort, så att samma post ser likadan ut i tabell, panel,
 * översikt och kommandopalett.
 *
 * Färg kommer bara ur objektfärgerna (crm.css: .crm-ton-*), som i sin tur bara
 * läser Snajps tokens.
 */

import { useEffect, useId, useMemo, useRef, useState, useSyncExternalStore } from "react";
import NextLink from "next/link";
import { usePathname, useRouter, useSearchParams } from "next/navigation";
import {
  ArrowRight,
  Ban,
  Box,
  Building2,
  CalendarClock,
  CalendarDays,
  Check,
  Code2,
  Copy,
  FilePen,
  Globe,
  HandHelping,
  Handshake,
  Inbox,
  LayoutDashboard,
  Lightbulb,
  List,
  ListChecks,
  ListTodo,
  Mail,
  Megaphone,
  MessageCircle,
  MessagesSquare,
  Package,
  Phone,
  PhoneCall,
  Plug,
  Radar,
  Receipt,
  RefreshCw,
  ScrollText,
  SlidersHorizontal,
  Target,
  Users,
  type LucideIcon
} from "lucide-react";
import { Avatar } from "@astryxdesign/core/Avatar";
import { Badge } from "@astryxdesign/core/Badge";
import { Card } from "@astryxdesign/core/Card";
import { ClickableCard } from "@astryxdesign/core/ClickableCard";
import { Icon } from "@astryxdesign/core/Icon";
import { IconButton } from "@astryxdesign/core/IconButton";
import { SegmentedControl, SegmentedControlItem } from "@astryxdesign/core/SegmentedControl";
import { Skeleton } from "@astryxdesign/core/Skeleton";
import { HStack, StackItem, VStack } from "@astryxdesign/core/Stack";
import { useTableSortable, type TableSortState } from "@astryxdesign/core/Table";
import { Text } from "@astryxdesign/core/Text";
import { Token } from "@astryxdesign/core/Token";
import { useDashboard } from "@/components/dashboard/DashboardContext";
import { far as rollenFar, type Handling } from "@/lib/auth/roller";
import { RELATIONER, type Ordning, type Relation } from "@/lib/crm/api";
import { useLocale, type Localized } from "@/lib/i18n";
import { OBJEKTNAMN, type Objekt } from "@/lib/crm/vyregister";
import { KOPIERING_GICK_INTE, kopiera } from "@/lib/crm/kopiera";

// ---------------------------------------------------------------------------
// Objekt och färger
// ---------------------------------------------------------------------------

/** Objektfärgerna, bara ur paletten (DESIGN-CRM.md § Tema). */
export type Ton = "ockra" | "bla" | "mossa" | "sigill" | "mineral";

/**
 * CRM:ets vyer (`/dashboard/<vy>`). Nycklarna och namnen står i lib/crm/vyregister.ts, som
 * går att läsa utan React (funktionsgrafen); här bär de sin färg och ikon.
 */
export type { Objekt } from "@/lib/crm/vyregister";

export const OBJEKT: Record<Objekt, { ton: Ton; ikon: LucideIcon; namn: Localized }> = {
  oversikt: { ton: "ockra", ikon: LayoutDashboard, namn: OBJEKTNAMN.oversikt },
  // Att göra (/dashboard/att-gora, steg 5.10): kön över det som väntar på ett beslut. Mineral, med bocklistan; i menyn direkt under Översikt sedan steg 7 D.
  attgora: { ton: "mineral", ikon: ListChecks, namn: OBJEKTNAMN.attgora },
  bolag: { ton: "bla", ikon: Building2, namn: OBJEKTNAMN.bolag },
  personer: { ton: "mossa", ikon: Users, namn: OBJEKTNAMN.personer },
  // Sigill, som Synk: de står i var sin sektion av navigeringen och möts aldrig.
  affarer: { ton: "sigill", ikon: Handshake, namn: OBJEKTNAMN.affarer },
  // Mineral, som Utvecklare: också de står i var sin sektion.
  uppgifter: { ton: "mineral", ikon: ListTodo, namn: OBJEKTNAMN.uppgifter },
  // Kalender (/dashboard/kalender, planen 2026-12-04 del H): möten, uppgifter och återkomdatum. Ockra, som Översikt: under Kunder möter den inget annat ockra.
  kalender: { ton: "ockra", ikon: CalendarDays, namn: OBJEKTNAMN.kalender },
  // Iris leads (/dashboard/leads/alla): ockra, som Översikt och Spärrar, i en egen sektion av navigeringen.
  leads: { ton: "ockra", ikon: Target, namn: OBJEKTNAMN.leads },
  // Iris utkast (/dashboard/leads/utkast, steg 4.3): blått, som Bolag, i Iris-sektionen bredvid leadsens ockra.
  utkast: { ton: "bla", ikon: FilePen, namn: OBJEKTNAMN.utkast },
  // Iris körningar (/dashboard/leads/korningar, steg 4.4): mossa, den tredje färgen i Iris-sektionen bredvid ockra och blått.
  korningar: { ton: "mossa", ikon: Radar, namn: OBJEKTNAMN.korningar },
  // Iris konversationer (/dashboard/leads/konversationer, steg 4.6): sigill, den fjärde färgen i Iris-sektionen.
  konversationer: { ton: "sigill", ikon: MessagesSquare, namn: OBJEKTNAMN.konversationer },
  // Iris uppföljningar (/dashboard/leads/uppfoljningar, steg 4.7): mineral, den femte färgen i Iris-sektionen.
  uppfoljningar: { ton: "mineral", ikon: CalendarClock, namn: OBJEKTNAMN.uppfoljningar },
  // Iris samtal (/dashboard/leads/samtal, steg 4.8): mossa, som Körningar, med luren.
  samtal: { ton: "mossa", ikon: PhoneCall, namn: OBJEKTNAMN.samtal },
  // Iris listor (/dashboard/leads/listor, steg 4.9): blått, som Utkast, med listan. Importen, säljlistan och kundlistan bor här.
  listor: { ton: "bla", ikon: List, namn: OBJEKTNAMN.listor },
  // Iris kampanjer och erbjudanden (/dashboard/leads/kampanjer, steg 4.10): sigill, som Konversationer, med megafonen.
  kampanjer: { ton: "sigill", ikon: Megaphone, namn: OBJEKTNAMN.kampanjer },
  // Iris produkter (/dashboard/leads/produkter, planen P6 steg 7): ockra med lådan, det kunden säljer. Står längst ned i
  // Iris-sektionen, under Kampanjernas sigill, och möter Leads ockra först fem poster upp.
  produkter: { ton: "ockra", ikon: Box, namn: OBJEKTNAMN.produkter },
  // Kundtjänstens ärenden (/dashboard/support/arenden, steg 5.7): mossa, som kategorin Support, med inkorgen.
  arenden: { ton: "mossa", ikon: Inbox, namn: OBJEKTNAMN.arenden },
  // Kundtjänstens testchatt (/dashboard/support/testchatt, steg 5.8): blått, bredvid ärendenas mossa, med pratbubblan.
  testchatt: { ton: "bla", ikon: MessageCircle, namn: OBJEKTNAMN.testchatt },
  // Kundtjänstens överlämnade samtal (/dashboard/support/overlamnade, steg 5.9): ockra, som ett samtal som väntar på en människa, med handen.
  overlamnade: { ton: "ockra", ikon: HandHelping, namn: OBJEKTNAMN.overlamnade },
  // Lärande (/dashboard/larande, steg 5.11): agenternas förslag. Sigill, med glödlampan; den står utanför menyn och möter inget annat sigill.
  larande: { ton: "sigill", ikon: Lightbulb, namn: OBJEKTNAMN.larande },
  // Kvitton (/dashboard/kvitton, steg 5.13): mineral med kvittot, som kategorin Kvitton i sidofältet. Vilande, bara plattformsadmin.
  kvitton: { ton: "mineral", ikon: Receipt, namn: OBJEKTNAMN.kvitton },
  synk: { ton: "sigill", ikon: RefreshCw, namn: OBJEKTNAMN.synk },
  // Ockra, som Översikt: också de står i var sin sektion.
  sparrar: { ton: "ockra", ikon: Ban, namn: OBJEKTNAMN.sparrar },
  utvecklare: { ton: "mineral", ikon: Code2, namn: OBJEKTNAMN.utvecklare },
  // Inställningar (steg 4.5, /dashboard/installningar/iris): mineral, som Inställningar i sidofältets fot.
  installningar: { ton: "mineral", ikon: SlidersHorizontal, namn: OBJEKTNAMN.installningar },
  // Plattformens Paket och avtal och Logg (steg 5.16, /admin/paket och /admin/logg): som posterna i sidofältet.
  paket: { ton: "ockra", ikon: Package, namn: OBJEKTNAMN.paket },
  logg: { ton: "sigill", ikon: ScrollText, namn: OBJEKTNAMN.logg }
};

/** Klassen som bär en tons tre värden (färg, platta, textsäker ton). */
export const tonklass = (ton: Ton) => `crm-ton-${ton}`;

const TONER: Ton[] = ["bla", "mossa", "ockra", "sigill", "mineral"];

/**
 * Samma namn får alltid samma färg, i tabell, panel, kort och palett (Twentys
 * detalj 14). En enkel, stabil hash; ingen slump.
 */
export function tonFor(namn: string): Ton {
  let h = 0;
  for (let i = 0; i < namn.length; i++) h = (h * 31 + namn.charCodeAt(i)) | 0;
  return TONER[Math.abs(h) % TONER.length];
}

/** "Byggbolaget Norr AB" blir "Byggbolaget Norr", så att initialerna blir BN. */
export function utanBolagsform(namn: string) {
  return namn.replace(/\s+(AB|HB|KB|Ek\.?\s*för\.?|Aktiebolag)$/i, "").trim() || namn;
}

/** Klasser utan tomma delar. */
const klasser = (...delar: (string | false | null | undefined)[]) => delar.filter(Boolean).join(" ");

// ---------------------------------------------------------------------------
// Objektikon
// ---------------------------------------------------------------------------

const IKONPLATTA = {
  20: { ruta: "size-5 rounded-[6px]", ikon: "xsm" },
  24: { ruta: "size-6 rounded-[6px]", ikon: "sm" },
  28: { ruta: "size-7 rounded-[8px]", ikon: "sm" },
  32: { ruta: "size-8 rounded-[10px]", ikon: "sm" }
} as const;

/**
 * Ikonplattan: objektets färg med 14 procents alfa, ikonen i färgens textsäkra
 * ton. Ange `objekt` för en av CRM:ets vyer, eller `ikon` och `ton` för något annat.
 */
export function Objektikon({
  objekt,
  ikon,
  ton,
  storlek = 32
}: Readonly<{ objekt?: Objekt; ikon?: LucideIcon; ton?: Ton; storlek?: 20 | 24 | 28 | 32 }>) {
  const o = objekt ? OBJEKT[objekt] : null;
  const glyf = ikon ?? o?.ikon ?? Building2;
  const farg = ton ?? o?.ton ?? "mineral";
  const matt = IKONPLATTA[storlek];
  return (
    <span aria-hidden className={klasser("crm-platta inline-flex shrink-0 items-center justify-center", tonklass(farg), matt.ruta)}>
      <Icon icon={glyf} size={matt.ikon} color="inherit" />
    </span>
  );
}

// ---------------------------------------------------------------------------
// Postchip och personchip
// ---------------------------------------------------------------------------

type ChipProps = Readonly<{
  /** Postens namn som det ska stå. */
  namn: string;
  /** Färg på avatarens platta. Utelämnad: ur namnets hash. */
  ton?: Ton;
  /** Öppnar posten. Utan `onClick` och `href` är chipet passivt. */
  onClick?: () => void;
  href?: string;
  /** Tillgängligt namn när chipet gör något annat än att öppna posten. */
  label?: string;
  /** `md` i tabeller och listor, `sm` i täta rader. */
  storlek?: "sm" | "md";
  /**
   * `stark` (standard) för posten raden handlar om, `lugn` för en post som bara
   * nämns i en annan rad (ansvarig i bolagstabellen): normal vikt och utan platta.
   */
  vikt?: "stark" | "lugn";
}>;

function Chip({ namn, ton, onClick, href, label, storlek = "md", vikt = "stark", form }: ChipProps & { form: "fyrkant" | "rund" }) {
  const initialnamn = form === "fyrkant" ? utanBolagsform(namn) : namn;
  const farg = ton ?? tonFor(initialnamn);
  // Namnet står bredvid: avataren är dold för skärmläsare, annars läses namnet två gånger.
  const avatar = (
    <span aria-hidden className="inline-flex shrink-0">
      <Avatar
        name={initialnamn}
        size={storlek === "md" ? 20 : 16}
        shape={form === "fyrkant" ? "rounded" : "circle"}
        tooltip={false}
        className={klasser("crm-avatar", tonklass(farg))}
      />
    </span>
  );
  const innehall = (
    <>
      {avatar}
      <span className={klasser("min-w-0 truncate text-[0.875rem] leading-5", vikt === "stark" ? "font-semibold text-ink" : "text-ink2")}>{namn}</span>
    </>
  );
  const form_ = klasser(
    "inline-flex max-w-full items-center gap-2 rounded-[6px] text-left align-middle",
    vikt === "stark" || onClick || href ? "crm-chip" : "!pl-0",
    storlek === "md" ? "h-7 pl-1 pr-2" : "h-6 pl-1 pr-1.5"
  );
  if (href) {
    return (
      <NextLink href={href} className={form_} aria-label={label} onClick={onClick}>
        {innehall}
      </NextLink>
    );
  }
  if (onClick) {
    return (
      <button type="button" className={form_} onClick={onClick} aria-label={label}>
        {innehall}
      </button>
    );
  }
  return <span className={form_}>{innehall}</span>;
}

/** Ett bolag: fyrkantig avatar med initialer på objektfärgad platta, plus namnet. */
export function Postchip(props: ChipProps) {
  return <Chip {...props} form="fyrkant" />;
}

/** En person: rund avatar, plus namnet. */
export function Personchip(props: ChipProps) {
  return <Chip {...props} form="rund" />;
}

// ---------------------------------------------------------------------------
// Länkpiller
// ---------------------------------------------------------------------------

/** Länkar som lämnar appen: webbplats, e-post och telefon, som rundade piller. */
export function Lankpiller({
  slag,
  varde,
  passiv = false,
  etikett
}: Readonly<{
  slag: "webb" | "epost" | "telefon";
  varde: string;
  /** Uppgiften visas men går inte att klicka: personen ska inte kontaktas. */
  passiv?: boolean | null;
  /** Länkens namn för skärmläsare när värdet ensamt inte säger vem det gäller ("Ring Exempel AB"). */
  etikett?: string;
}>) {
  const { text } = useLocale();
  const ikon = slag === "webb" ? Globe : slag === "epost" ? Mail : Phone;
  const visning = slag === "webb" ? varde.replace(/^https?:\/\//, "").replace(/\/$/, "") : varde;
  const ikonElement = <Icon icon={ikon} size="xsm" color="secondary" />;
  if (passiv) {
    return <Token label={visning} size="sm" icon={ikonElement} className="crm-lankpiller crm-lankpiller-passiv" />;
  }
  if (slag === "webb") {
    // Token har ingen target-prop; webbplatsen öppnas i en ny flik.
    const adress = /^https?:\/\//.test(varde) ? varde : `https://${varde}`;
    return (
      <Token
        label={visning}
        size="sm"
        icon={ikonElement}
        className="crm-lankpiller"
        description={text({ sv: "Öppnar webbplatsen i en ny flik", en: "Opens the website in a new tab" })}
        onClick={(e) => {
          e.stopPropagation();
          window.open(adress, "_blank", "noopener,noreferrer");
        }}
      />
    );
  }
  const href = slag === "epost" ? `mailto:${varde}` : `tel:${varde.replace(/[^\d+]/g, "")}`;
  return <Token label={visning} size="sm" icon={ikonElement} href={href} className="crm-lankpiller" aria-label={etikett} />;
}

/**
 * Varifrån en post kom: anslutningens namn (eller Snajp och API:t) som dämpad
 * text med kontaktikon. Ingen platta: raden bär redan postchip, länkpiller och
 * relation, och källan är en uppgift, inte något att klicka på.
 */
export function Kallpiller({ kalla }: Readonly<{ kalla: string }>) {
  return (
    <span className="inline-flex min-w-0 max-w-full items-center gap-1.5 text-[0.8125rem] text-ink-muted">
      <Icon icon={Plug} size="xsm" color="inherit" />
      <span className="truncate">{kalla}</span>
    </span>
  );
}

/** Ett värde i kodstil med en kopieringsknapp bredvid (id, adresser, rubriknamn). */
export function Kopierbar({ varde, label, bryt = false }: Readonly<{ varde: string; label?: string; bryt?: boolean }>) {
  const { text } = useLocale();
  // "ja" efter en kopiering, "nej" när urklippet inte gick att nå (osäkert sammanhang, nekad behörighet).
  const [kopierad, setKopierad] = useState<"ja" | "nej" | null>(null);
  return (
    <span className={bryt ? "inline-flex min-w-0 items-start gap-1" : "inline-flex min-w-0 items-center gap-1"}>
      {/* `bryt`: hela värdet syns, radbrutet (en adress eller ett anrop kunden ska kunna läsa före kopieringen). */}
      <code className={bryt ? "crm-kod min-w-0 whitespace-normal break-all" : "crm-kod min-w-0 truncate"}>{varde}</code>
      <IconButton
        label={kopierad === "ja" ? text({ sv: "Kopierad", en: "Copied" }) : kopierad === "nej" ? text(KOPIERING_GICK_INTE) : (label ?? text({ sv: `Kopiera ${varde}`, en: `Copy ${varde}` }))}
        icon={<Icon icon={kopierad === "ja" ? Check : Copy} size="sm" />}
        variant="ghost"
        size="md"
        onClick={() => {
          void kopiera(varde).then((ok) => {
            setKopierad(ok ? "ja" : "nej");
            window.setTimeout(() => setKopierad(null), ok ? 1800 : 4000);
          });
        }}
      />
    </span>
  );
}

/**
 * Vägen till posten som redan har numret eller adressen, under ett fält eller
 * en rad som krockade (409 `conflict` med `conflicting_id`). En textlänk med
 * pil, inte en knapp: den leder bort, den ändrar ingenting.
 */
export function Krocklank({ etikett, onClick, href }: Readonly<{ etikett: string; onClick?: () => void; href?: string }>) {
  const innehall = (
    <>
      <span>{etikett}</span>
      <Icon icon={ArrowRight} size="xsm" color="inherit" />
    </>
  );
  return href ? (
    <NextLink href={href} onClick={onClick} className="crm-krocklank">
      {innehall}
    </NextLink>
  ) : (
    <button type="button" onClick={onClick} className="crm-krocklank">
      {innehall}
    </button>
  );
}

/**
 * Vyvalet ovanför en lista: namnet, och antalet i dämpad ton bredvid
 * (DESIGN-CRM.md § Sidhuvud och vyrad). SegmentedControlItem tar bara en
 * sträng som etikett, så antalet ritas av crm.css ur `data-antal`.
 */
export function Vyval<V extends string>({
  value,
  onChange,
  label,
  val
}: Readonly<{ value: V; onChange: (v: V) => void; label: string; val: { v: V; namn: string; antal?: string }[] }>) {
  return (
    <div className="crm-vyval min-w-0">
      <SegmentedControl value={value} onChange={(v) => onChange(v as V)} label={label} size="md">
        {val.map((f) => (
          <SegmentedControlItem key={f.v} value={f.v} label={f.namn} data-antal={f.antal} />
        ))}
      </SegmentedControl>
    </div>
  );
}

// ---------------------------------------------------------------------------
// Smal skärm
// ---------------------------------------------------------------------------

const SMAL = "(max-width: 639.98px)";

function prenumereraSmal(anmal: () => void) {
  const m = window.matchMedia(SMAL);
  m.addEventListener("change", anmal);
  return () => m.removeEventListener("change", anmal);
}

/**
 * Sant under 640 px, där tabeller blir listor (DESIGN-CRM.md § Tabellen, Mobil).
 * Servern antar bred skärm; klienten rättar vid första målningen.
 */
/**
 * När en rad tas ur en lista medan något i den har fokus hamnar fokus på sidan
 * och tangentbordet börjar om överst. Anropas FÖRE borttagningen med ett
 * element i raden, och svarar med en funktion som efter borttagningen lägger
 * fokus på samma slags kontroll i raden efter (annars raden före, annars `reserv`).
 */
export function grannfokus(fran: Element | null | undefined, valjare: string, reserv = ".crm-sokfalt input, input.crm-sokfalt"): () => void {
  const rad = fran?.closest("tr, li");
  const granne = (rad?.nextElementSibling ?? rad?.previousElementSibling ?? null) as HTMLElement | null;
  return () => {
    window.setTimeout(() => {
      const mal = (granne?.isConnected ? granne.querySelector<HTMLElement>(valjare) : null) ?? document.querySelector<HTMLElement>(reserv);
      mal?.focus();
    }, 80);
  };
}

const MEDEL = "(max-width: 1023.98px)";

function prenumereraMedel(anmal: () => void) {
  const m = window.matchMedia(MEDEL);
  m.addEventListener("change", anmal);
  return () => m.removeEventListener("change", anmal);
}

/**
 * Sant under 1024 px (en surfplatta, eller ett smalt fönster med sidofältet ute):
 * sidhuvudets sekundära knappar blir då ikoner med namnet som tips, så att de
 * ryms bredvid rubriken (steg 4.9).
 */
export function useMedel(): boolean {
  return useSyncExternalStore(
    prenumereraMedel,
    () => window.matchMedia(MEDEL).matches,
    () => false
  );
}

export function useSmal(): boolean {
  return useSyncExternalStore(
    prenumereraSmal,
    () => window.matchMedia(SMAL).matches,
    () => false
  );
}

// ---------------------------------------------------------------------------
// Relationsetikett och statusprick
// ---------------------------------------------------------------------------

/** Kontraktets relationsfärger: kund mossa, prospekt ockra, tidigare kund mineral, partner och leverantör blå. */
export const RELATIONSTON: Record<Relation, { badge: "green" | "yellow" | "neutral" | "blue"; prick: Ton | null }> = {
  customer: { badge: "green", prick: "mossa" },
  prospect: { badge: "yellow", prick: "ockra" },
  former_customer: { badge: "neutral", prick: "mineral" },
  partner: { badge: "blue", prick: "bla" },
  supplier: { badge: "blue", prick: "bla" },
  not_relevant: { badge: "neutral", prick: null },
  other: { badge: "neutral", prick: null }
};

/**
 * En liten fylld prick i en objektfärg (StatusDot har bara fem varianter).
 * Bär ingen egen betydelse: texten bredvid säger alltid vad den betyder.
 */
export function Prick({ ton, pulserar = false }: Readonly<{ ton: Ton | "fara" | null; pulserar?: boolean }>) {
  const farg = ton === "fara" ? "oklch(var(--danger))" : ton ? "var(--crm-ton)" : "oklch(var(--ink) / 0.35)";
  return (
    <span aria-hidden className={klasser("relative inline-flex size-2 shrink-0", ton && ton !== "fara" && tonklass(ton))}>
      {pulserar ? <span className="absolute inset-0 animate-ping rounded-full opacity-60 motion-reduce:hidden" style={{ backgroundColor: farg }} /> : null}
      <span className="relative size-2 rounded-full" style={{ backgroundColor: farg }} />
    </span>
  );
}

/** Relationen som helt rundad etikett med statusprick. */
export function Relationsetikett({ relation }: Readonly<{ relation: Relation }>) {
  const { text } = useLocale();
  const stil = RELATIONSTON[relation];
  return <Badge variant={stil.badge} label={text(RELATIONER[relation])} icon={<Prick ton={stil.prick} />} />;
}

/**
 * En privatperson, i relationsetikettens form. Privatpersoner kontaktas
 * aldrig: etiketten säger det också, i en dold rad för skärmläsare och i
 * tipset, så att märkningen aldrig står utan sin följd.
 */
export function Privatpersonetikett() {
  const { text } = useLocale();
  return (
    <span title={text({ sv: "Privatperson. Kontaktas aldrig.", en: "Private person. Never contacted." })} className="inline-flex">
      <Badge variant="neutral" label={text({ sv: "Privatperson", en: "Private person" })} icon={<Prick ton="mineral" />} />
      <span className="sr-only">{text({ sv: ", kontaktas aldrig", en: ", never contacted" })}</span>
    </span>
  );
}

// ---------------------------------------------------------------------------
// Tabellens delar
// ---------------------------------------------------------------------------

/** Sorteringens val i vyraden (Bolag, Personer). Samma ordning som kolumnrubrikerna ger. */
export const ORDNINGAR: { v: Ordning; namn: Localized; vad: Localized }[] = [
  { v: "-updated", namn: { sv: "Senast ändrad", en: "Last changed" }, vad: { sv: "Det som ändrades senast står först", en: "What changed last comes first" } },
  { v: "updated", namn: { sv: "Ändringsordning", en: "Change order" }, vad: { sv: "Det som ändrades för längst sedan står först", en: "What changed longest ago comes first" } },
  { v: "name", namn: { sv: "Namn", en: "Name" }, vad: { sv: "A till Ö", en: "A to Z" } }
];

/**
 * Sorterbara kolumnrubriker för en lista som API:t sorterar (Bolag, Personer).
 * Rubriken med `sortable: true` och nyckeln `name` ger `name`; nyckeln
 * `updated_at` vänds mellan senast ändrad först (`-updated`) och äldst först
 * (`updated`). API:t har ingen omvänd namnordning, så namnet står kvar A till Ö.
 * Pluginet sorterar inga rader: vyn hämtar om när ordningen byts.
 */
export function useKolumnsortering<T extends Record<string, unknown>>(ordning: Ordning, satt: (o: Ordning) => void) {
  const sort = useMemo<TableSortState>(
    () =>
      ordning === "name"
        ? [{ sortKey: "name", direction: "ascending" }]
        : [{ sortKey: "updated_at", direction: ordning === "-updated" ? "descending" : "ascending" }],
    [ordning]
  );
  return useTableSortable<T>({
    sort,
    allowUnsortedState: false,
    onSortChange: (ny) => {
      const forsta = ny[0];
      if (!forsta) satt("-updated");
      else if (forsta.sortKey === "name") satt("name");
      // Från namnordningen börjar Ändrad med det senast ändrade, som listan öppnar med.
      else if (ordning === "name") satt("-updated");
      else satt(forsta.direction === "descending" ? "-updated" : "updated");
    }
  });
}

/** Kolumnrubrik: liten dämpad ikon per fälttyp plus rubriken. Svagare än datan under. */
export function Kolumnrubrik({ ikon, children }: Readonly<{ ikon: LucideIcon; children: string }>) {
  return (
    <span className="inline-flex min-w-0 items-center gap-1.5 text-[0.8125rem] font-semibold text-ink-muted">
      <Icon icon={ikon} size="xsm" color="inherit" />
      <span className="truncate">{children}</span>
    </span>
  );
}

/**
 * Laddning i tabellens form: rader på tabellens höjd med kryssruta, avatar och
 * celler, inte en naken förloppsstapel.
 */
export function Tabellskelett({
  rader = 8,
  kolumner = 5,
  markering = true,
  label
}: Readonly<{ rader?: number; kolumner?: number; markering?: boolean; label?: string }>) {
  const { text } = useLocale();
  const bredder = ["30%", "18%", "14%", "12%", "10%", "8%"];
  return (
    <div role="status" aria-busy="true" aria-label={label ?? text({ sv: "Hämtar", en: "Loading" })} className="divide-y divide-ink/[0.07]">
      {Array.from({ length: rader }, (_, i) => (
        <div key={i} className="flex h-11 items-center gap-4 px-3">
          {markering ? <Skeleton width={16} height={16} radius={1} index={i} /> : null}
          <span className="flex w-[30%] items-center gap-2">
            <Skeleton width={20} height={20} radius={1} index={i} />
            <Skeleton width={`${55 + ((i * 17) % 35)}%`} height={10} radius="rounded" index={i} />
          </span>
          {Array.from({ length: Math.max(0, kolumner - 1) }, (_, k) => (
            <Skeleton key={k} width={bredder[(k + 1) % bredder.length]} height={10} radius="rounded" index={i + k} />
          ))}
        </div>
      ))}
    </div>
  );
}

// ---------------------------------------------------------------------------
// Kort
// ---------------------------------------------------------------------------

/**
 * Talets höjd i ett nyckeltalskort: 2,5 rem med radhöjden 1,05 är 42 px. Skelettet
 * för talet har samma höjd (det var 40), så att kortet inte växer två pixlar och
 * flyttar allt under raden när talet kommer.
 */
const NYCKELTAL_HOJD = 42;

/**
 * Ett nyckeltal: etikett överst, talet i Fraunces 2,5 rem, en dämpad rad under.
 * `framhavd` är sidans enda framhävda ruta (ockratonad). Med `href` är hela kortet
 * en länk dit talet kommer ifrån. `jamforelse` är förändringen mot förra perioden
 * i procent, med `battre` som säger om en ökning är bra (inkomna) eller dålig (svarstid).
 */
export function Nyckeltalskort({
  etikett,
  varde,
  rad,
  href,
  label,
  framhavd = false,
  laddar = false,
  jamforelse
}: Readonly<{
  etikett: string;
  varde: number | string | null;
  rad?: string;
  href?: string;
  label?: string;
  framhavd?: boolean;
  laddar?: boolean;
  jamforelse?: { procent: number; battre: "upp" | "ned" } | null;
}>) {
  const { locale, text } = useLocale();
  const bra = jamforelse ? (jamforelse.procent === 0 ? null : (jamforelse.procent > 0) === (jamforelse.battre === "upp")) : null;
  const innehall = (
    <VStack gap={2}>
      <span className="flex items-center gap-2">
        <Text type="label" color="secondary" weight="medium">
          {etikett}
        </Text>
        {jamforelse ? (
          <span className={klasser("crm-jamforelse ml-auto tabular-nums", bra === true && "crm-jamforelse-bra", bra === false && "crm-jamforelse-samre")}>
            {jamforelse.procent > 0 ? "+" : jamforelse.procent < 0 ? "−" : ""}
            {text({ sv: `${Math.abs(jamforelse.procent)} %`, en: `${Math.abs(jamforelse.procent)}%` })}
            <span className="sr-only">{text({ sv: " mot förra perioden", en: " against the previous period" })}</span>
          </span>
        ) : null}
      </span>
      {laddar || varde == null ? (
        <Skeleton width={72} height={NYCKELTAL_HOJD} radius={2} />
      ) : (
        <span className="crm-tal block text-[2.5rem] leading-[1.05] text-ink">
          {typeof varde === "number" ? varde.toLocaleString(locale === "sv" ? "sv-SE" : "en-GB") : varde}
        </span>
      )}
      {rad ? (
        <Text type="supporting" color="secondary" maxLines={2}>
          {rad}
        </Text>
      ) : null}
    </VStack>
  );
  const klass = framhavd ? "crm-kort-framhavd" : "crm-kort";
  if (href) {
    return (
      <ClickableCard label={label ?? etikett} href={href} variant={framhavd ? "yellow" : "default"} padding={5} className={klass} height="100%">
        {innehall}
      </ClickableCard>
    );
  }
  return (
    <Card variant={framhavd ? "yellow" : "default"} padding={5} className={klass} height="100%">
      {innehall}
    </Card>
  );
}

/**
 * Ett nyckeltal vars innehåll inte är valt än: samma kort och samma höjd som
 * `Nyckeltalskort`, med skelett där etiketten, talet och raden kommer. Översikten
 * visar fyra sådana tills backenden sagt om arbetsytan når tillägget, så att
 * raden inte först ritas med fel tal och sedan byts.
 */
export function Nyckeltalsskelett({ index = 0 }: Readonly<{ index?: number }>) {
  // Raderna får sin höjd av samma textstilar som kortet, så att inget flyttar sig när talen kommer.
  const textrad = (typ: "label" | "supporting", bredd: number) => (
    <span className="relative flex" aria-hidden>
      <Text type={typ} color="secondary">
        <span className="invisible">–</span>
      </Text>
      <span className="absolute inset-y-0 left-0 flex items-center">
        <Skeleton width={bredd} height={10} radius="rounded" index={index} />
      </span>
    </span>
  );
  return (
    <Card padding={5} className="crm-kort" height="100%">
      <VStack gap={2}>
        {textrad("label", 96)}
        <Skeleton width={72} height={NYCKELTAL_HOJD} radius={2} index={index} />
        {textrad("supporting", 132)}
      </VStack>
    </Card>
  );
}

/**
 * Ett kort i översiktens rutnät: titel uppe till vänster (Geist halvfet), valfritt
 * innehåll till höger om titeln, och en dämpad fot.
 */
export function Panelkort({
  titel,
  hoger,
  fot,
  children,
  id
}: Readonly<{ titel: string; hoger?: React.ReactNode; fot?: React.ReactNode; children: React.ReactNode; id?: string }>) {
  return (
    <Card padding={5} className="crm-kort" height="100%">
      <section aria-labelledby={id} className="flex h-full flex-col gap-4">
        <HStack gap={3} vAlign="center">
          <StackItem size="fill">
            <Text as="h2" id={id} weight="semibold" maxLines={1}>
              {titel}
            </Text>
          </StackItem>
          {hoger}
        </HStack>
        <div className="flex-1">{children}</div>
        {/* En text i foten står som förklaring; ett element (talen under ett diagram) står som det är. */}
        {typeof fot === "string" ? (
          <Text type="supporting" color="secondary">
            {fot}
          </Text>
        ) : fot ? (
          <div className="min-w-0">{fot}</div>
        ) : null}
      </section>
    </Card>
  );
}

// ---------------------------------------------------------------------------
// Skrivrätt
// ---------------------------------------------------------------------------

/**
 * Får den som tittar skriva, och varför inte (SK-039, AD-008). Varje vy stänger
 * av sina skrivande knappar med `far` och visar `skal` som förklaring (knappens
 * `tooltip`), i stället för att låta anropet falla på proxyns 403.
 *
 * - Läsrollen skriver ingenting, någonstans.
 * - Under ett kundbesök beror det på vad knappen ändrar. `stangt` (standard):
 *   kundens riktiga uppgifter, som CRM:ets register, där proxyn vägrar
 *   (`impersonation_read_only`). `test`: agenternas körningar och utkast, som
 *   proxyn märker som test och släpper igenom.
 * - `skicka`: stängt som `stangt`, med förklaringen för mejl. Godkänn och skicka,
 *   Skicka nu, schemaläggningen och kundens utkast (spara, avvisa, Tillbaka till
 *   Iris) har inget testläge i backenden: `skicka_godkant` skickar på riktigt även
 *   när proxyn lagt `is_test` på anropet. Provmejlet till en själv är äkta test
 *   och använder `test`.
 *
 * Det här är hövlighet. För CRM-registret sitter spärren i proxyn
 * (app/api/snajp-support/_auth.ts); för leads-kön finns ingen spärr där, så
 * knappen är det enda som stoppar ett riktigt utskick under ett kundbesök.
 */
export function useSkrivratt(underBesok: "stangt" | "test" | "skicka" = "stangt"): { far: boolean; skal: string | null } {
  const { text } = useLocale();
  const { arLasare, impersonation } = useDashboard();
  if (arLasare) {
    return {
      far: false,
      skal: text({ sv: "Du har läsbehörighet. Du kan följa allt, men inte ändra något.", en: "You have read access. You can follow everything, but not change anything." })
    };
  }
  if (impersonation && underBesok === "skicka") {
    return {
      far: false,
      skal: text({
        sv: "Du tittar som kunden. Under ett kundbesök skickas inget mejl och kundens utkast ändras inte. Ett provmejl till dig själv går att skicka.",
        en: "You are viewing as the customer. During a customer visit no email is sent and the customer's drafts do not change. You can send a test email to yourself."
      })
    };
  }
  if (impersonation && underBesok === "stangt") {
    return {
      far: false,
      skal: text({
        sv: "Du tittar som kunden. Under ett kundbesök ändras ingenting i kundens riktiga uppgifter.",
        en: "You are viewing as the customer. Nothing in the customer's real records changes during a customer visit."
      })
    };
  }
  return { far: true, skal: null };
}

/** Skälet när rollen inte får handlingen (planen P11), sagt där knappen står. */
const ROLLSKAL: Record<Handling, Localized> = {
  betalning: { sv: "Betalningen sköts av arbetsytans ägare.", en: "Billing is handled by the workspace owner." },
  team: { sv: "Teamet hanteras av ägaren och admin.", en: "The team is managed by the owner and admins." },
  mejl: { sv: "Inkorgen och mejlvägen hanteras av ägaren och admin.", en: "The inbox and the email route are managed by the owner and admins." },
  foretag: { sv: "Företagets uppgifter och inställningar hanteras av ägaren och admin.", en: "The company details and settings are managed by the owner and admins." },
  produkter: { sv: "Produkterna hanteras av ägaren och admin.", en: "The products are managed by the owner and admins." },
  kora_iris: {
    sv: "Din roll kör inte Iris. Be ägaren eller en admin om körrätt under Inställningar › Team.",
    en: "Your role does not run Iris. Ask the owner or an admin for run access under Settings › Team."
  },
  arbeta: { sv: "Din roll följer arbetet men ändrar inget.", en: "Your role follows the work but changes nothing." },
  ansvarig: { sv: "Ansvarig byts av ägaren och admin.", en: "The owner and admins change who is responsible." }
};

/**
 * Som `useSkrivratt`, och dessutom rolltabellens handling (planen P11): en
 * säljare utan körrätt ser Kör Iris avstängd med skälet, en säljare ändrar inga
 * produkter. Hövlighet: backenden nekar samma sak (`roll_saknar_ratt`). Utan
 * känd roll (kundbesöket, demon, förhandsvisningen utan `?roll=`) gäller
 * `useSkrivratt` ensam.
 */
export function useRollratt(handling: Handling, underBesok: "stangt" | "test" | "skicka" = "stangt"): { far: boolean; skal: string | null } {
  const bas = useSkrivratt(underBesok);
  const { text } = useLocale();
  const { roll, insyn } = useDashboard();
  if (!bas.far || !roll) return bas;
  if (rollenFar(roll, handling, insyn?.korIris === true)) return bas;
  return { far: false, skal: text(ROLLSKAL[handling]) };
}

/**
 * Ser rollen en länk till en yta som hör till `handling` (planen P11)? Iris inställningar
 * hör till `foretag`: en säljare och en läsare får inte sektionen, så länken dit visas inte.
 * Utan känd roll (plattformsadmin, förhandsvisningen utan `?roll=`) visas den som förut.
 */
export function useRollenSer(handling: Handling): boolean {
  const { roll, insyn } = useDashboard();
  return !roll || rollenFar(roll, handling, insyn?.korIris === true);
}

/** Svaret från `useSkrivratt`: får den som tittar göra det här, och skälet när inte. */
export type Skrivratt = { far: boolean; skal: string | null };

/**
 * Knappen och, när den är avstängd, skälet som synlig text bredvid (granskningen
 * S4). En tooltip når varken pekskärmen eller den som inte hovrar, så texten
 * står vid alla bredder och bryts under knappen när raden är för smal.
 */
export function MedSkal({ ratt, children }: Readonly<{ ratt: Skrivratt; children: React.ReactNode }>) {
  const visa = !ratt.far && ratt.skal;
  return (
    <span className="inline-flex max-w-full flex-wrap items-center justify-end gap-x-3 gap-y-1">
      {children}
      {visa ? <span className="max-w-[28rem] text-sm text-ink-muted">{ratt.skal}</span> : null}
    </span>
  );
}

/** Båda rätterna krävs: `far` bara när båda släpper, och det första skälet som finns. */
export function bada(a: Skrivratt, b: Skrivratt): Skrivratt {
  return { far: a.far && b.far, skal: a.skal ?? b.skal };
}

/**
 * NYTT MÖNSTER (steg 5.19): en vanlig knapp i CRM:ets egen form (`crm-lagg-till`,
 * `crm-lagg-till-rad`, `crm-tavla-lagg-till`, `crm-nytt-kort`) som stängs av som
 * Astryx `Button`: `aria-disabled` i stället för `disabled`, så att den stannar i
 * tabbordningen, klicket spärras och skälet läses upp genom `aria-describedby`.
 * Musen får skälet som `title`. Utseendet styrs av `[aria-disabled="true"]` i crm.css.
 */
export function Skrivknapp({
  skriv,
  onClick,
  className,
  children,
  ...rest
}: Readonly<{
  skriv: Skrivratt;
  onClick: () => void;
  className: string;
  children: React.ReactNode;
  "aria-label"?: string;
}>) {
  const id = useId();
  const av = !skriv.far;
  return (
    <>
      <button
        type="button"
        className={className}
        aria-disabled={av || undefined}
        aria-describedby={av && skriv.skal ? id : undefined}
        title={av ? (skriv.skal ?? undefined) : undefined}
        onClick={av ? undefined : onClick}
        {...rest}
      >
        {children}
      </button>
      {av && skriv.skal ? (
        <span id={id} hidden>
          {skriv.skal}
        </span>
      ) : null}
    </>
  );
}

// ---------------------------------------------------------------------------
// Beställningar via adressen
// ---------------------------------------------------------------------------

/**
 * Kommandopaletten beställer saker av vyerna genom adressen: `?ny=1` öppnar
 * vyns skapa-dialog, `?bolag=<id>` öppnar ett bolags panel. Adressen överlever
 * både klientnavigering och omladdning, och vyn behöver ingen delad kontext.
 *
 * Hooken anropar `gor(varde)` en gång per nytt värde och tar sedan bort
 * parametern ur adressen, så att en omladdning inte öppnar dialogen igen.
 */
export function useBestallning(nyckel: string, gor: (varde: string) => void) {
  const params = useSearchParams();
  const router = useRouter();
  const vag = usePathname();
  const varde = params?.get(nyckel) ?? null;
  const senast = useRef<string | null>(null);
  const gorRef = useRef(gor);
  gorRef.current = gor;

  useEffect(() => {
    if (!varde || senast.current === varde) return;
    senast.current = varde;
    gorRef.current(varde);
    const kvar = new URLSearchParams(params?.toString() ?? "");
    kvar.delete(nyckel);
    const fraga = kvar.toString();
    router.replace(fraga ? `${vag}?${fraga}` : (vag ?? ""), { scroll: false });
  }, [varde, nyckel, params, router, vag]);

  useEffect(() => {
    if (!varde) senast.current = null;
  }, [varde]);
}
