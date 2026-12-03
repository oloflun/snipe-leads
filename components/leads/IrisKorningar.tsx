"use client";

import Link from "next/link";
import { usePathname, useSearchParams } from "next/navigation";
import { Loader2 } from "lucide-react";
import { useCallback, useEffect, useState } from "react";
import { Cell, Nyckeltal, Tabell, Tomt, btnLiten, btnSecondary, meta, tabellRad } from "@/components/ui";
import { felmeddelande, kroppsbesked, readJsonBody } from "@/lib/http/json";
import { useLocale, type Locale, type Localized } from "@/lib/i18n";
import { cn } from "@/lib/utils";
import { KorningensUtkast } from "./KorningensUtkast";

/**
 * Körningar — det kunden kan följa, lämna och återvända till.
 *
 * ## Varför vyn finns
 *
 * Anton startade en Iris-körning 2026-09-30, lämnade sidan, och när han kom
 * tillbaka fanns inget spår: inga nya leads, ingen felorsak, ingen lista.
 * Motorns tillstånd bodde i Redis (TTL en timme) och i körformulärets
 * React-state. Sedan migration 080 (INV-JOB-003) skriver motorn tillståndet
 * till liggaren efter varje steg, och den här vyn läser därifrån:
 * `GET /leads/korningar` (listan) och `GET /leads/korningar/{id}` (en).
 *
 * En pågående körning pollas var tredje sekund tills den säger `klar`.
 * Allt annat är statiskt tills användaren laddar om.
 *
 * Den pågående körningen går att pausa, återuppta och avbryta
 * (POST /leads/korningar/{id}/pausa|aterupta|avbryt). Paus köar inga nya
 * bolag; avbrott hoppar dessutom över köade bolag som inte hunnit startas.
 * Bolag som redan researchas blir klara i båda fallen.
 */

type Tratt = { namn: string; steg: string; skal: string; belagg?: string | null };
type Jobb = { job_id: string; prospect_id?: string; company_name?: string | null };

export type Korning = {
  mal: number;
  levererade: number;
  undersokta: number;
  pagaende: number;
  rundor?: number;
  tak?: number;
  klar: boolean;
  slut_orsak?: string | null;
  flaskhals?: string | null;
  sammanfattning?: string | null;
  /** Samma mening på engelska (korning.sammanfatta_en); saknas hos en äldre backend. */
  sammanfattning_en?: string | null;
  scope?: string;
  /** Utkastens struktur (A/B, Sebbe 2026-11-05); saknas i äldre körningar = A. */
  struktur?: "a" | "b";
  tratt?: Tratt[];
  jobs?: Jobb[];
  /** Körningslistan bär antalen i stället för listorna (2026-11-15,
   *  snajp-support/app/leads/listvy.py:korning_sammandrag); listorna ger
   *  GET /leads/korningar/{id}, som den utfällda raden hämtar. */
  tratt_antal?: number;
  jobs_antal?: number;
  /** Kundens styrning: satt av pausa/avbryt, borta när körningen går. */
  styrning?: "paus" | "avbruten" | null;
  /** Under målet och alla påfyllnadssteg tömda (Antons regel 2026-11-24,
   *  korning.vila): körningen vilar och prövas igen en gång per dygn. */
  vilande?: { sedan: string; skal: string } | null;
};

export type KorningsRad = {
  job_id: string;
  status: "queued" | "processing" | "completed" | "failed";
  scope: "batch" | "lista";
  is_test: boolean;
  created_at: string | null;
  updated_at: string | null;
  completed_at: string | null;
  error: string | null;
  korning: Korning | null;
};

const T = {
  hamtar: { sv: "Hämtar körningar…", en: "Loading runs…" },
  hamtaFel: { sv: "Körningarna gick inte att hämta.", en: "The runs could not be loaded." },
  tillBolag: { sv: "Till Leads", en: "To Leads" },
  oppnaBolaget: { sv: "Öppna bolaget", en: "Open the company" },
  tomt: {
    sv: "Inga körningar än. Starta en under Leads, så syns den här med förlopp och resultat.",
    en: "No runs yet. Start one under Leads and it shows up here with progress and results."
  },
  tabell: { sv: "Körningar", en: "Runs" },
  kolStartad: { sv: "Startad", en: "Started" },
  kolTyp: { sv: "Typ", en: "Type" },
  kolBestallt: { sv: "Beställt", en: "Ordered" },
  kolLeads: { sv: "Leads · undersökta", en: "Leads · researched" },
  kolStatus: { sv: "Status", en: "Status" },
  kolUtfall: { sv: "Utfall", en: "Outcome" },
  pagar: { sv: "Pågår", en: "Running" },
  researcharNasta: { sv: "Researchar nästa bolag", en: "Researching the next company" },
  letarFler: { sv: "Letar fler bolag", en: "Looking for more companies" },
  seListor: { sv: "Se Leads › Listor", en: "See Leads › Lists" },
  klar: { sv: "Klar", en: "Done" },
  leadsKlara: { sv: "Leads klara", en: "Leads done" },
  bolagUndersokta: { sv: "Bolag undersökta", en: "Companies researched" },
  bortvalda: { sv: "Bortvalda", en: "Dropped" },
  justNu: { sv: "Just nu", en: "Right now" },
  tak: { sv: "tak", en: "cap" },
  underResearch: { sv: "bolag under research", en: "companies in research" },
  sokrunda: { sv: "sökrunda", en: "search round" },
  fortsatter: {
    sv: "Körningen fortsätter på servern. Du kan lämna sidan och komma tillbaka hit.",
    en: "The run continues on the server. You can leave this page and come back."
  },
  test: { sv: "test", en: "test" },
  doljDetaljer: { sv: ", dölj detaljer", en: ", hide details" },
  visaDetaljer: { sv: ", visa detaljer", en: ", show details" },
  undersoktaBolag: { sv: "Undersökta bolag", en: "Companies researched" },
  raderUnderListor: { sv: "Raderna finns under Leads › Listor.", en: "The rows are under Leads › Lists." },
  ingaUndersokta: { sv: "Inga bolag undersökta.", en: "No companies researched." },
  ingetBortvalt: { sv: "Inget bolag valdes bort.", en: "No company was dropped." },
  uppdaterad: { sv: "uppdaterad", en: "updated" },
  av: { sv: "av", en: "of" },
  pausad: { sv: "Pausad", en: "Paused" },
  avbryter: { sv: "Avbryts", en: "Cancelling" },
  pausa: { sv: "Pausa", en: "Pause" },
  aterupta: { sv: "Återuppta", en: "Resume" },
  avbryt: { sv: "Avbryt körningen", en: "Cancel run" },
  styrning: { sv: "Styr körningen", en: "Control the run" },
  bekraftaAvbryt: {
    sv: "Avbryta körningen? Bolag som redan researchas blir klara, inga nya startas. Det går inte att ångra.",
    en: "Cancel the run? Companies already in research finish, no new ones start. This cannot be undone."
  },
  pausNotis: {
    sv: "Pausad. Inga nya bolag startas; de som redan researchas blir klara.",
    en: "Paused. No new companies start; those already in research finish."
  },
  avbrytNotis: {
    sv: "Avbryts. Körningen avslutas när bolagen som redan researchas är klara.",
    en: "Cancelling. The run ends once the companies already in research are done."
  },
  styrFel: { sv: "Körningen gick inte att styra.", en: "The run could not be controlled." },
  stannade: { sv: "Stannade utan leads", en: "Stalled without leads" },
  underMalet: { sv: "Klar, under målet", en: "Done, under target" },
  letarVidare: { sv: "letar vidare", en: "still searching" },
  // Statuscellen för en vilande körning (korning.vila): den väntar på nästa
  // dygnsväckning, den arbetar inte just nu. Skälet står i utfallscellen.
  vilar: { sv: "Letar vidare", en: "Still looking" },
  fortsatt: { sv: "Fortsätt körningen", en: "Continue the run" },
  fortsattFel: { sv: "Körningen gick inte att fortsätta.", en: "The run could not be continued." }
} satisfies Record<string, Localized>;

/** Lägesfraserna i "Just nu" (Sebbe 2026-10-18): börjar i det sakliga
 *  ("Researchar"/"Letar") och byter var tionde sekund till en fras som
 *  berättar vad körningen faktiskt gör, i rundgång. Bytet tonas in via
 *  .animate-statusbyte (globals.css). */
const RESEARCH_FRASER: Localized[] = [
  { sv: "Researchar", en: "Researching" },
  { sv: "Hittar dina nästa kunder…", en: "Finding your next customers…" },
  { sv: "Gräver i registren", en: "Digging through the registers" },
  { sv: "Läser bolagens sajter", en: "Reading the companies' sites" },
  { sv: "Väger bolagen mot din målgrupp", en: "Weighing companies against your target group" },
  { sv: "Letar rätt kontaktväg", en: "Finding the right way in" },
  { sv: "Sållar fram guldkornen", en: "Sifting out the gold" }
];

const LETAR_FRASER: Localized[] = [
  { sv: "Letar", en: "Searching" },
  { sv: "Gräver i registren", en: "Digging through the registers" },
  { sv: "Hittar dina nästa kunder…", en: "Finding your next customers…" },
  { sv: "Ringar in nästa område", en: "Circling the next area" }
];

const FRAS_MS = 10_000;

/** Roterar genom fraserna var tionde sekund. `key={i}` startar om
 *  intoningen vid varje byte. Långa fraser sätts i panelens mindre grad så
 *  att nyckeltalsrutan inte spricker — och på smal skärm gäller den mindre
 *  graden alla fraser: i 2 rem bröts redan "Researchar" mitt i ordet i den
 *  smala kolumnen (mobilens overflow-wrap, HANDOFF 2026-10-05 punkt 3). */
function RoterandeStatus({ fraser }: Readonly<{ fraser: Localized[] }>) {
  const { text } = useLocale();
  const [i, setI] = useState(0);
  useEffect(() => {
    const timer = window.setInterval(() => setI((v) => (v + 1) % fraser.length), FRAS_MS);
    return () => window.clearInterval(timer);
  }, [fraser.length]);
  const fras = text(fraser[i % fraser.length]);
  return (
    <span
      key={i}
      className={cn(
        "animate-statusbyte block max-sm:text-[1.25rem] max-sm:leading-[1.2]",
        fras.length > 14 && "text-[1.25rem] leading-[1.2] tracking-normal"
      )}
    >
      {fras}
    </span>
  );
}

export const KORNINGSSTATUS: Record<KorningsRad["status"], Localized> = {
  queued: { sv: "Köad", en: "Queued" },
  processing: { sv: "Pågår", en: "Running" },
  completed: { sv: "Klar", en: "Done" },
  failed: { sv: "Misslyckades", en: "Failed" }
};

/** Motorns slutorsaker (app/leads/korning.py) i kundens ord. */
const SLUT_ETIKETT: Record<string, Localized> = {
  klar: { sv: "Målet nått", en: "Target reached" },
  // Gamla rader: taket på antalet undersökta bolag. Sedan 2026-11-24 förlängs
  // det under målet och är inget slut längre, och talet har ändrats; därför
  // inget tal här.
  tak: {
    sv: "Taket för antalet undersökta bolag nåddes",
    en: "The cap on the number of companies researched was reached"
  },
  slut_pa_kandidater: { sv: "Inga fler bolag att pröva i målgruppen", en: "No more companies to try in the target group" },
  sokningen_foll: { sv: "Sökningen gick inte att genomföra", en: "The search could not be completed" },
  inga_traffar: {
    sv: "Sökningen hittade inga bolag. Kontrollera orterna eller bredda bransch eller område.",
    en: "The search found no companies. Check the locations or widen the industry or area."
  },
  budget: { sv: "Dagens budget för körningar är slut", en: "Today's budget for runs is used up" },
  kredittak: {
    sv: "Körningens tak för sidhämtningar är nått",
    en: "The run's cap on page fetches was reached"
  },
  ingen_malgrupp: {
    sv: "Ingen målgrupp att söka i. Fyll i målgrupp under Inställningar eller välj bransch i filtret.",
    en: "No target group to search in. Fill in your target group under Settings or choose an industry in the filter."
  },
  avbruten: { sv: "Avbruten", en: "Cancelled" }
};

/** Vad som håller en vilande körning (app/leads/korning.py:vilans_skal). */
const VILA_SKAL: Record<string, Localized> = {
  registret: {
    sv: "inga fler bolag i målgruppen just nu, Iris prövar igen i morgon",
    en: "no more companies in the target group right now, Iris tries again tomorrow"
  },
  kredittak: {
    sv: "körningens tak för sidhämtningar är nått, Iris fortsätter i morgon",
    en: "the run's cap on page fetches was reached, Iris continues tomorrow"
  },
  sokningen_foll: {
    sv: "sökningen gick inte att genomföra, Iris försöker igen i morgon",
    en: "the search could not be completed, Iris tries again tomorrow"
  },
  ingen_malgrupp: {
    sv: "ingen målgrupp att söka i. Fyll i målgrupp under Inställningar",
    en: "no target group to search in. Fill in your target group under Settings"
  },
  inga_traffar: {
    sv: "sökningen hittade inga bolag. Kontrollera orterna eller bredda bransch eller område",
    en: "the search found no companies. Check the locations or widen the industry or area"
  }
};

/** "8 av 10, letar vidare: <skäl>" för en vilande körning, annars null. */
export function vilaText(k: Korning | null | undefined, text: (l: Localized) => string): string | null {
  if (!k?.vilande) return null;
  const skal = VILA_SKAL[k.vilande.skal] ?? VILA_SKAL.registret;
  return `${k.levererade} ${text(T.av)} ${k.mal}, ${text(T.letarVidare)}: ${text(skal)}`;
}

/**
 * Hur gick det? En avslutad körning utan ett enda lead är ett MISSLYCKANDE
 * för kunden, inte ett grönt "Klar" (Sebbe 2026-10-06: tre körningar
 * stannade på 0 och såg klara ut). Under målet är gult: den levererade,
 * men inte det som beställdes.
 */
export type Utfallston = "ok" | "under" | "stannade";

export function utfallston(rad: KorningsRad): Utfallston {
  const k = rad.korning;
  if (rad.status !== "completed" || !k?.klar || !k.mal) return "ok";
  if (k.slut_orsak === "avbruten") return "ok";
  if (k.levererade === 0) return "stannade";
  if (k.levererade < k.mal) return "under";
  return "ok";
}

/** Statusen i kundens ord. Paus och avbrott har ingen egen liggarstatus:
 *  raden står i 'processing' tills motorn säger klar. */
export function statusText(rad: KorningsRad): Localized {
  if (!pagar(rad)) {
    const ton = utfallston(rad);
    if (ton === "stannade") return T.stannade;
    if (ton === "under") return T.underMalet;
    return KORNINGSSTATUS[rad.status];
  }
  if (rad.korning?.styrning === "paus") return T.pausad;
  if (rad.korning?.styrning === "avbruten") return T.avbryter;
  if (rad.korning?.vilande) return T.vilar;
  return T.pagar;
}

function nar(iso: string | null, locale: Locale): string {
  if (!iso) return "–";
  return new Date(iso).toLocaleString(locale === "en" ? "en-GB" : "sv-SE", { dateStyle: "short", timeStyle: "short" });
}

export function korningsTyp(rad: KorningsRad): Localized {
  if (rad.scope === "lista") return { sv: "Leadslista", en: "Lead list" };
  if (!rad.korning) return { sv: "Egna bolag", en: "Own companies" };
  if (rad.korning.scope !== "research_and_draft") return { sv: "Iris · research", en: "Iris · research" };
  // Strukturen syns på körningen, så att det går att följa vilka utkast som
  // skrevs i A och vilka i B.
  return rad.korning.struktur === "b"
    ? { sv: "Iris · research och utkast, struktur B", en: "Iris · research and drafts, structure B" }
    : { sv: "Iris · research och utkast, struktur A", en: "Iris · research and drafts, structure A" };
}

/** Pågår? Både liggarens status och motorns eget `klar` räknas: raden kan
 *  stå i 'completed' från sökjobbet medan motorn fortfarande fyller på. */
export function pagar(rad: KorningsRad): boolean {
  if (rad.status === "queued" || rad.status === "processing") return true;
  return Boolean(rad.korning && !rad.korning.klar && rad.status !== "failed");
}

export function IrisKorningar({
  demoRader,
  tak
}: Readonly<{
  /** /demo: fasta rader, ingen hämtning och ingen styrning (lib/demo/aktivitet.ts). */
  demoRader?: KorningsRad[];
  /** Visa högst så många rader tills användaren ber om alla (Aktivitet). */
  tak?: number;
}> = {}) {
  const { locale, text } = useLocale();
  const demo = demoRader !== undefined;
  const pathname = usePathname() ?? "/dashboard";
  const sok = useSearchParams();
  // Samma vy på översikten (/dashboard, /admin/arbetsyta, /demo) och i
  // Leads › Körningar: Leads-länken går alltid till ytans Leads.
  const bas = `${pathname.replace(/\/(arbetsyta|aktivitet|iris|leads)(\/.*)?$/, "")}/leads`;
  const [rader, setRader] = useState<KorningsRad[] | null>(demoRader ?? null);
  const [fel, setFel] = useState<string | null>(null);
  const [oppen, setOppen] = useState<string | null>(sok?.get("id") ?? null);
  const [visaAlla, setVisaAlla] = useState(false);
  // Stoppad = sessionen är borta (401/403) eller vyn saknas (404): att polla
  // vidare var tredje sekund ger bara samma svar.
  const [stoppad, setStoppad] = useState(false);

  const hamta = useCallback(async () => {
    if (demo) return;
    try {
      const response = await fetch("/api/snajp-support/leads/korningar?limit=30", { cache: "no-store" });
      const kropp = await readJsonBody<{ korningar?: KorningsRad[]; detail?: string }>(response);
      if (!response.ok || !kropp?.korningar) {
        if ([401, 403, 404].includes(response.status)) setStoppad(true);
        setFel(kroppsbesked(kropp) ?? text(T.hamtaFel));
        return;
      }
      setFel(null);
      setRader(kropp.korningar);
    } catch (cause) {
      setFel(felmeddelande(cause));
    }
  }, [text, demo]);

  useEffect(() => {
    void hamta();
  }, [hamta]);

  useEffect(() => {
    if (demoRader) setRader(demoRader);
  }, [demoRader]);

  // Poll bara när något pågår, och nästa hämtning schemaläggs först när den
  // förra svarat: ett intervall överlappade sig självt vid kallstart (proxyn
  // tillåter 60 s) och kunde skriva ett äldre svar över ett nyare.
  // En vilande körning väcks en gång per dygn: den pollas inte var tredje sekund.
  const nagotPagar = !demo && !stoppad && (rader ?? []).some((r) => pagar(r) && !r.korning?.vilande);
  useEffect(() => {
    if (!nagotPagar) return;
    let timer = 0;
    let aktiv = true;
    // En flik i bakgrunden hämtar inte: listan är ~365 KB, och två glömda
    // flikar pollade den var tredje sekund under hela körningen (uppmätt
    // 2026-10-09). När fliken syns igen hämtas den direkt.
    const varv = async () => {
      if (document.visibilityState === "visible") await hamta();
      if (aktiv) timer = window.setTimeout(() => void varv(), 3000);
    };
    const synlig = () => {
      if (document.visibilityState === "visible") void hamta();
    };
    timer = window.setTimeout(() => void varv(), 3000);
    document.addEventListener("visibilitychange", synlig);
    return () => {
      aktiv = false;
      window.clearTimeout(timer);
      document.removeEventListener("visibilitychange", synlig);
    };
  }, [nagotPagar, hamta]);

  // Körformuläret och Bolag-listan lyssnar på samma händelse.
  useEffect(() => {
    const lyssnare = () => void hamta();
    window.addEventListener("snipra:leads-korning-steg", lyssnare);
    window.addEventListener("snipra:leads-korning-klar", lyssnare);
    return () => {
      window.removeEventListener("snipra:leads-korning-steg", lyssnare);
      window.removeEventListener("snipra:leads-korning-klar", lyssnare);
    };
  }, [hamta]);

  if (fel && rader === null) {
    return (
      <p role="alert" className="text-[15px] text-danger">
        {fel}
      </p>
    );
  }
  if (rader === null) {
    return <p className={meta}>{text(T.hamtar)}</p>;
  }
  if (rader.length === 0) {
    return (
      <Tomt
        action={
          <Link href={bas} className={btnSecondary}>
            {text(T.tillBolag)}
          </Link>
        }
      >
        {text(T.tomt)}
      </Tomt>
    );
  }

  // Styrningen (Pausa/Avbryt) bor i den utfällda raden, inte ovanför
  // tabellen: med flera pågående körningar gick det inte att se vilken
  // panelen gällde (den tog bara den första). Sebbe 2026-10-07.
  return (
    <div className="space-y-10">
      {fel ? (
        <p role="alert" className="text-[15px] text-danger">
          {fel}
        </p>
      ) : null}

      {/* Behållaren som detaljradens 100cqw mäter mot (RadMedDetalj). */}
      <div style={{ containerType: "inline-size" }}>
      <Tabell
        ariaLabel={text(T.tabell)}
        kolumner={[
          { rubrik: text(T.kolStartad), bredd: "16%" },
          { rubrik: text(T.kolTyp), bredd: "22%" },
          { rubrik: text(T.kolBestallt), bredd: "10%", hoger: true },
          { rubrik: text(T.kolLeads), bredd: "16%", hoger: true },
          { rubrik: text(T.kolStatus), bredd: "12%" },
          { rubrik: text(T.kolUtfall) }
        ]}
      >
        {(tak && !visaAlla ? rader.slice(0, tak) : rader).map((rad) => {
          const k = rad.korning;
          const arOppen = oppen === rad.job_id;
          const vila = vilaText(k, text);
          // En vilande körning arbetar inte just nu: dämpad text och en tom
          // ring i stället för Pågårs fyllda ochre.
          const vilar = Boolean(vila) && pagar(rad) && !rad.error;
          return (
            <RadMedDetalj
              key={rad.job_id}
              rad={rad}
              bas={bas}
              oppen={arOppen}
              onToggle={() => setOppen(arOppen ? null : rad.job_id)}
              onStyrd={hamta}
              styrbar={!demo}
            >
              <Cell>{text(korningsTyp(rad))}</Cell>
              <Cell hoger>{k ? k.mal : "–"}</Cell>
              <Cell hoger>
                {k ? (
                  <>
                    <span className="num tabular-nums">{k.levererade}</span>
                    <span className={meta}> · {k.undersokta}</span>
                  </>
                ) : (
                  "–"
                )}
              </Cell>
              <Cell>
                <span
                  className={cn(
                    "inline-flex items-center gap-1.5",
                    rad.status === "failed" || utfallston(rad) === "stannade"
                      ? "text-danger"
                      : vilar
                        ? "text-ink-muted"
                        : pagar(rad) || utfallston(rad) === "under"
                          ? "text-warning"
                          : "text-ink"
                  )}
                >
                  <span
                    aria-hidden
                    className={cn(
                      "h-1.5 w-1.5 rounded-full",
                      rad.status === "failed" || utfallston(rad) === "stannade"
                        ? "bg-danger"
                        : vilar
                          ? "border border-ochre"
                          : pagar(rad) || utfallston(rad) === "under"
                            ? "bg-ochre"
                            : "bg-moss"
                    )}
                  />
                  {text(statusText(rad))}
                </span>
              </Cell>
              <Cell className="text-ink-muted">
                {rad.error
                  ? rad.error
                  : vila
                    ? vila
                    : k?.klar
                    ? (k.sammanfattning
                        ? text({ sv: k.sammanfattning, en: k.sammanfattning_en || k.sammanfattning })
                        : SLUT_ETIKETT[k.slut_orsak ?? ""] ? text(SLUT_ETIKETT[k.slut_orsak ?? ""]) : text(T.klar))
                    : k
                      ? k.pagaende
                        ? text(T.researcharNasta)
                        : text(T.letarFler)
                      : rad.scope === "lista"
                        ? text(T.seListor)
                        : "–"}
              </Cell>
            </RadMedDetalj>
          );
        })}
      </Tabell>
      </div>
      {tak && rader.length > tak ? (
        <button
          type="button"
          onClick={() => setVisaAlla((v) => !v)}
          aria-expanded={visaAlla}
          className="focus-ring -mt-6 inline-flex items-center rounded-input text-[0.8125rem] font-medium text-ink-muted underline-offset-4 hover:text-ink hover:underline"
        >
          {visaAlla
            ? text({ sv: "Visa färre", en: "Show fewer" })
            : text({ sv: `Visa alla (${rader.length})`, en: `Show all (${rader.length})` })}
        </button>
      ) : null}
    </div>
  );
}

type Atgard = "pausa" | "aterupta" | "avbryt";

/** Bortvalda bolag i körningen: listan när den finns (demon, detaljen), annars antalet. */
function antalTratt(k: Korning | null | undefined): number {
  return k?.tratt?.length ?? k?.tratt_antal ?? 0;
}

function antalJobb(k: Korning | null | undefined): number {
  return k?.jobs?.length ?? k?.jobs_antal ?? 0;
}

/**
 * Körningens tratt för den utfällda raden. Listan bär bara antalet (2,8 MB
 * för 100 körningar blev några kB), så raden hämtar körningen när den
 * öppnas — och igen när körningen rört sig, så att en pågående körnings
 * bortvalda fylls på medan man tittar.
 */
function useTratt(rad: KorningsRad, oppen: boolean, styrbar: boolean): Tratt[] | null {
  const k = rad.korning;
  const [hamtad, setHamtad] = useState<Tratt[] | null>(null);
  const behovs = oppen && styrbar && !k?.tratt && antalTratt(k) > 0;
  useEffect(() => {
    if (!behovs) return;
    let aktiv = true;
    void (async () => {
      try {
        const response = await fetch(`/api/snajp-support/leads/korningar/${encodeURIComponent(rad.job_id)}`, {
          cache: "no-store"
        });
        if (!response.ok) return;
        const kropp = await readJsonBody<KorningsRad>(response);
        if (aktiv) setHamtad(kropp?.korning?.tratt ?? []);
      } catch {
        // Raden visar antalet; nästa öppning försöker igen.
      }
    })();
    return () => {
      aktiv = false;
    };
  }, [behovs, rad.job_id, rad.updated_at]);
  return k?.tratt ?? hamtad;
}

function Pagaende({
  rad,
  onStyrd,
  styrbar = true
}: Readonly<{ rad: KorningsRad; onStyrd: () => Promise<void>; styrbar?: boolean }>) {
  const { locale, text } = useLocale();
  const k = rad.korning;
  const [skickar, setSkickar] = useState<Atgard | null>(null);
  const [styrFel, setStyrFel] = useState<string | null>(null);
  // Avbrottet bekräftas på sidan, som varje annan åtgärd på Leads-ytan
  // (2026-10-09: webbläsarens confirm-ruta avvisades tyst i appens
  // webbläsarpanel, och knappen såg ut att inte göra något).
  const [bekraftar, setBekraftar] = useState(false);

  async function styr(atgard: Atgard, bekraftat = false) {
    if (atgard === "avbryt" && !bekraftat) {
      setBekraftar(true);
      return;
    }
    setBekraftar(false);
    setSkickar(atgard);
    setStyrFel(null);
    try {
      const response = await fetch(
        `/api/snajp-support/leads/korningar/${encodeURIComponent(rad.job_id)}/${atgard}`,
        { method: "POST" }
      );
      if (!response.ok) {
        const kropp = await readJsonBody<{ detail?: string }>(response);
        setStyrFel(kroppsbesked(kropp) ?? text(T.styrFel));
      }
      await onStyrd();
    } catch (cause) {
      setStyrFel(felmeddelande(cause));
    } finally {
      setSkickar(null);
    }
  }

  if (!k) {
    return (
      <p className="text-[15px] text-ink-muted" role="status">
        {text({
          sv: `En körning pågår sedan ${nar(rad.created_at, locale)}.`,
          en: `A run has been going since ${nar(rad.created_at, locale)}.`
        })}
      </p>
    );
  }
  return (
    <div role="status" aria-live="polite">
      <Nyckeltal
        poster={[
          { etikett: text(T.leadsKlara), varde: `${k.levererade} ${text(T.av)} ${k.mal}` },
          { etikett: text(T.bolagUndersokta), varde: k.undersokta, notis: k.tak ? `${text(T.tak)} ${k.tak}` : undefined },
          { etikett: text(T.bortvalda), varde: antalTratt(k) },
          {
            etikett: text(T.justNu),
            varde:
              k.styrning === "paus"
                ? text(T.pausad)
                : k.styrning === "avbruten"
                  ? text(T.avbryter)
                  : k.pagaende
                    ? <RoterandeStatus fraser={RESEARCH_FRASER} />
                    : <RoterandeStatus fraser={LETAR_FRASER} />,
            notis: k.pagaende ? `${k.pagaende} ${text(T.underResearch)}` : `${text(T.sokrunda)} ${(k.rundor ?? 0) + 1}`
          }
        ]}
      />
      <p className={cn(meta, "mt-3")}>
        {k.styrning === "paus"
          ? text(T.pausNotis)
          : k.styrning === "avbruten"
            ? text(T.avbrytNotis)
            : text(T.fortsatter)}
      </p>
      {/* Avbrott är slutgiltigt: då finns inget kvar att styra. */}
      {styrbar && k.styrning !== "avbruten" ? (
        <div role="group" aria-label={text(T.styrning)} className="mt-4 flex flex-wrap gap-2">
          {k.styrning === "paus" ? (
            <StyrKnapp atgard="aterupta" skickar={skickar} onClick={styr}>
              {text(T.aterupta)}
            </StyrKnapp>
          ) : (
            <StyrKnapp atgard="pausa" skickar={skickar} onClick={styr}>
              {text(T.pausa)}
            </StyrKnapp>
          )}
          <StyrKnapp atgard="avbryt" skickar={skickar} onClick={styr} className="!text-danger">
            {text(T.avbryt)}
          </StyrKnapp>
        </div>
      ) : null}
      {bekraftar ? (
        <div
          role="alertdialog"
          aria-modal="false"
          aria-label={text(T.avbryt)}
          tabIndex={-1}
          ref={(el) => el?.focus()}
          onKeyDown={(e) => {
            if (e.key === "Escape") setBekraftar(false);
          }}
          className="focus-ring mt-3 max-w-[60ch] rounded-input border border-ink/15 bg-paper2 px-4 py-3"
        >
          <p className="text-[0.9375rem] text-ink">{text(T.bekraftaAvbryt)}</p>
          <div className="mt-3 flex flex-wrap items-center gap-2">
            <button
              type="button"
              onClick={() => void styr("avbryt", true)}
              className={cn(btnSecondary, btnLiten, "border-danger/40 text-danger")}
            >
              {text(T.avbryt)}
            </button>
            <button type="button" onClick={() => setBekraftar(false)} className={cn(btnSecondary, btnLiten)}>
              {text({ sv: "Behåll körningen", en: "Keep the run" })}
            </button>
            <span className={meta}>{text({ sv: "Esc stänger", en: "Esc closes" })}</span>
          </div>
        </div>
      ) : null}
      {styrFel ? (
        <p role="alert" className="mt-3 text-[15px] text-danger">
          {styrFel}
        </p>
      ) : null}
    </div>
  );
}

/** En avslutad Iris-körning under målet som inte avbröts av kunden går att
 *  fortsätta (Sebbe 2026-11-08: "om man söker 200 ska 200 hittas"). Samma
 *  villkor som api/leads.py:_kan_fortsatta. */
export function kanFortsatta(rad: KorningsRad): boolean {
  const k = rad.korning;
  return (
    rad.scope === "batch" &&
    (rad.status === "completed" || rad.status === "failed") &&
    Boolean(k?.mal) &&
    (k?.levererade ?? 0) < (k?.mal ?? 0) &&
    k?.slut_orsak !== "avbruten"
  );
}

function Fortsatt({ rad, onStyrd }: Readonly<{ rad: KorningsRad; onStyrd: () => Promise<void> }>) {
  const { text } = useLocale();
  const [skickar, setSkickar] = useState(false);
  const [fel, setFel] = useState<string | null>(null);
  const k = rad.korning;
  const kvar = Math.max(0, (k?.mal ?? 0) - (k?.levererade ?? 0));

  async function fortsatt() {
    setSkickar(true);
    setFel(null);
    try {
      const response = await fetch(
        `/api/snajp-support/leads/korningar/${encodeURIComponent(rad.job_id)}/fortsatt`,
        { method: "POST" }
      );
      if (!response.ok) {
        const kropp = await readJsonBody<{ detail?: string }>(response);
        setFel(kroppsbesked(kropp) ?? text(T.fortsattFel));
      }
      await onStyrd();
    } catch (cause) {
      setFel(felmeddelande(cause));
    } finally {
      setSkickar(false);
    }
  }

  return (
    <div>
      <p className="max-w-[60ch] text-[0.9375rem] text-ink">
        {text({
          sv: `Körningen levererade ${k?.levererade ?? 0} av ${k?.mal ?? 0}. Fortsätt så letar Iris vidare efter de ${kvar} som återstår, utan att pröva samma bolag igen.`,
          en: `The run delivered ${k?.levererade ?? 0} of ${k?.mal ?? 0}. Continue and Iris keeps looking for the remaining ${kvar}, without trying the same companies again.`
        })}
      </p>
      <button
        type="button"
        className={cn(btnSecondary, btnLiten, "mt-3")}
        disabled={skickar}
        aria-busy={skickar}
        onClick={() => void fortsatt()}
      >
        {skickar ? <Loader2 aria-hidden className="h-4 w-4 animate-spin" /> : null}
        {text(T.fortsatt)}
      </button>
      {fel ? (
        <p role="alert" className="mt-3 text-[15px] text-danger">
          {fel}
        </p>
      ) : null}
    </div>
  );
}

function StyrKnapp({
  atgard,
  skickar,
  onClick,
  className,
  children
}: Readonly<{
  atgard: Atgard;
  skickar: Atgard | null;
  onClick: (atgard: Atgard) => Promise<void>;
  className?: string;
  children: React.ReactNode;
}>) {
  return (
    <button
      type="button"
      className={cn(btnSecondary, btnLiten, className)}
      disabled={skickar !== null}
      aria-busy={skickar === atgard}
      onClick={() => void onClick(atgard)}
    >
      {skickar === atgard ? <Loader2 aria-hidden className="h-4 w-4 animate-spin" /> : null}
      {children}
    </button>
  );
}

/** Vid 50+ rader läggs listan i en rullbar låda som går att dra ut i
 *  höjdled, i stället för att göra sidan kilometerlång (Sebbe 2026-10-18,
 *  samma gräns som KorningensUtkast). */
function rullbarLista(antal: number): string {
  return antal >= 50
    ? "max-h-[26rem] min-h-[14rem] resize-y overflow-y-auto overscroll-contain rounded-input border border-ink/15 px-3"
    : "border-y border-ink/15";
}

/**
 * En rad som fälls ut till sin detalj: undersökta bolag med länk, tratten rad
 * för rad, och felorsaken. Tangentbordet når en RIKTIG knapp i radhuvudet
 * (datumet), inte en fokuserbar `<tr>`: en tabellrad med tabIndex och
 * tangentlyssnare läses som "rad", aldrig som "knapp, hopfälld", och
 * skärmläsaren vet då inte att den går att öppna. Musen får dessutom
 * klicka var som helst på raden.
 */
function RadMedDetalj({
  rad,
  bas,
  oppen,
  onToggle,
  onStyrd,
  styrbar,
  children
}: Readonly<{
  rad: KorningsRad;
  bas: string;
  oppen: boolean;
  onToggle: () => void;
  onStyrd: () => Promise<void>;
  styrbar: boolean;
  children: React.ReactNode;
}>) {
  const { locale, text } = useLocale();
  const k = rad.korning;
  const kolumner = 6;
  const tratt = useTratt(rad, oppen, styrbar);
  return (
    <>
      <tr className={cn(tabellRad, "cursor-pointer")} onClick={onToggle}>
        <Cell titel>
          <button
            type="button"
            aria-expanded={oppen}
            aria-controls={`korning-${rad.job_id}`}
            onClick={(e) => {
              e.stopPropagation();
              onToggle();
            }}
            className="focus-ring -mx-1 inline-flex min-h-11 items-center rounded-input px-1 text-left"
          >
            <span className="num tabular-nums">{nar(rad.created_at, locale)}</span>
            {rad.is_test ? <span className={cn(meta, "ml-2")}>{text(T.test)}</span> : null}
            <span className="sr-only">{oppen ? text(T.doljDetaljer) : text(T.visaDetaljer)}</span>
          </button>
        </Cell>
        {children}
      </tr>
      {oppen ? (
        <tr id={`korning-${rad.job_id}`}>
          <td colSpan={kolumner} className="bg-paper2/60 p-0">
            {/* Detaljen följer den SYNLIGA bredden (2026-10-09): tabellen rullar i
                sidled under 720 px, och utan det här klipptes nyckeltalen och
                knapparna i högerkanten. 100cqw = tabellbehållarens bredd. */}
            <div className="sticky left-0 px-4 py-5" style={{ width: "100cqw", maxWidth: "100%" }}>
            {pagar(rad) ? (
              <div className="mb-8 border-b border-ink/15 pb-8">
                <Pagaende rad={rad} onStyrd={onStyrd} styrbar={styrbar} />
              </div>
            ) : styrbar && kanFortsatta(rad) ? (
              <div className="mb-8 border-b border-ink/15 pb-8">
                <Fortsatt rad={rad} onStyrd={onStyrd} />
              </div>
            ) : null}
            <div className="grid gap-8 md:grid-cols-2">
              <div>
                {/* Utkastpanelen ersätter namnlistan i den riktiga vyn: varje
                    lead med utkaststatus, och skriv/skicka för alla på en gång.
                    Demon (styrbar=false) har ingen backend och behåller listan. */}
                {styrbar && rad.scope === "batch" && antalJobb(k) > 0 ? (
                  <KorningensUtkast jobId={rad.job_id} />
                ) : (
                <>
                <h3 className="text-[1.0625rem] font-semibold">{text(T.undersoktaBolag)}</h3>
                {k?.jobs?.length ? (
                  <ul className={cn("mt-3 divide-y divide-ink/12", rullbarLista(k.jobs.length))}>
                    {k.jobs.map((j) => (
                      <li key={j.job_id} className="flex items-center justify-between gap-3 py-2.5">
                        <span className="min-w-0 truncate">{j.company_name ?? j.prospect_id ?? j.job_id}</span>
                        {/* Länken öppnar just det bolaget i Leads (?lead=), inte
                            bara listan: annars fick man leta upp raden själv. */}
                        {j.prospect_id ? (
                          <Link
                            href={`${bas}?lead=${encodeURIComponent(j.prospect_id)}`}
                            className="shrink-0 text-[13px] underline underline-offset-4"
                          >
                            {text(T.oppnaBolaget)}
                          </Link>
                        ) : null}
                      </li>
                    ))}
                  </ul>
                ) : (
                  <p className={cn(meta, "mt-3")}>
                    {rad.scope === "lista" ? text(T.raderUnderListor) : text(T.ingaUndersokta)}
                  </p>
                )}
                </>
                )}
                {rad.error ? (
                  <p className="mt-4 text-[15px] text-danger" role="alert">
                    {rad.error}
                  </p>
                ) : null}
                {k?.klar && k.slut_orsak ? (
                  <p className={cn(meta, "mt-4")}>
                    {SLUT_ETIKETT[k.slut_orsak] ? text(SLUT_ETIKETT[k.slut_orsak]) : k.slut_orsak}
                  </p>
                ) : null}
              </div>
              <div>
                <h3 className="text-[1.0625rem] font-semibold">
                  {text(T.bortvalda)} <span className={cn(meta, "font-normal")}>{antalTratt(k)}</span>
                </h3>
                {tratt?.length ? (
                  <ul className={cn("mt-3 divide-y divide-ink/12", rullbarLista(tratt.length))}>
                    {tratt.map((t, i) => (
                      <li key={`${t.namn}-${i}`} className="py-2.5">
                        <div className="flex items-baseline justify-between gap-3">
                          <span className="min-w-0 truncate font-medium">{t.namn}</span>
                          <span className={cn(meta, "shrink-0")}>{t.steg}</span>
                        </div>
                        <p className="mt-0.5 text-[0.9375rem] text-ink-muted">{t.skal}</p>
                        {t.belagg ? <p className={cn(meta, "mt-0.5")}>{t.belagg}</p> : null}
                      </li>
                    ))}
                  </ul>
                ) : tratt === null && antalTratt(k) > 0 ? (
                  <p className={cn(meta, "mt-3")} aria-busy="true">…</p>
                ) : (
                  <p className={cn(meta, "mt-3")}>{text(T.ingetBortvalt)}</p>
                )}
              </div>
            </div>
            <p className={cn(meta, "mt-5 font-mono text-[0.8125rem]")}>
              {rad.job_id} · {text(T.uppdaterad)} {nar(rad.updated_at, locale)}
            </p>
            </div>
          </td>
        </tr>
      ) : null}
    </>
  );
}
