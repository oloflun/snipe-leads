"use client";

import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import { usePathname, useRouter, useSearchParams } from "next/navigation";
import { Inbox } from "lucide-react";
import { Button } from "@astryxdesign/core/Button";
import { Icon } from "@astryxdesign/core/Icon";
import { Selector } from "@astryxdesign/core/Selector";
import { Skeleton } from "@astryxdesign/core/Skeleton";
import { Spinner } from "@astryxdesign/core/Spinner";
import { Text } from "@astryxdesign/core/Text";
import { TextArea } from "@astryxdesign/core/TextArea";
import { Forhandsgranskning } from "@/components/crm/app/Forhandsgranskning";
import { Panelkort, Vyval, useSkrivratt, useSmal, type Skrivratt } from "@/components/crm/app/kit";
import { Felruta } from "@/components/crm/app/Sida";
import { Sektion } from "@/components/crm/app/installningar/Installningsskal";
import { OsparatSkydd, useLamna, useOsparat } from "@/components/crm/app/installningar/Osparat";
import { Utfallsrad, Vaxelrad, useKortsparning } from "@/components/crm/app/installningar/iris/delar";
import { KATEGORI } from "@/components/settings/WebbplatsForslag";
import { useDashboard } from "@/components/dashboard/DashboardContext";
import { onskemalAnrop } from "@/lib/crm/onskemal";
import {
  AMNESOMRADE_TAK,
  FAKTAKONTROLLER,
  LAGEN,
  MAX_MISSLYCKADE,
  SENTIMENTGRANSER,
  SPRAKEN,
  TONLAGEN,
  UTANFOR_AMNET,
  regler as reglerAnrop,
  supportkonfig,
  type Eskalering,
  type Lage,
  type Regel,
  type Supportandring,
  type Supportkonfig
} from "@/lib/crm/support";
import { useLocale, type Localized } from "@/lib/i18n";
// .crm-vaxelrad (iris/delar.tsx) och de andra CRM-vyernas klasser, också när sidan öppnas direkt.
import "@/components/crm/app/crm-vyer.css";

/**
 * När agenten får svara själv (steg 5.3, `/dashboard/installningar/kundtjanst`):
 * supportagentens regler, i inställningsskalet under gruppen Support. Facit för
 * beteendet: components/settings/SupportRegler.tsx, SupportEskalering.tsx och
 * AgentOnskemal.tsx med `agent="support"` (IN-050 till IN-063, SU-141 till SU-151, SU-216).
 *
 * Två flikar (`?flik=`), som Iris inställningar:
 * - Regler: korten två i bredd. Svar per fack (`/rules`, ett val per fack som
 *   sparas direkt) och Vad agenten ska hjälpa till med till vänster; Ton, språk
 *   och faktakontroll och När en människa tar över till höger (`/support/config`,
 *   fältvis). Varje kort säger utfallet i sin statusrad; ett val visas direkt och
 *   tas tillbaka om sparningen faller. Korten mot `/support/config` står still
 *   medan något av dem sparar, så att två sparningar aldrig skriver över varandra.
 * - Önskemål: `Forhandsgranskning` mot `/agent/onskemal/support`.
 *
 * Läsrollen och kundbesöket stänger av valen med skälet; i demon ändras ingenting.
 */

type Flik = "regler" | "onskemal";

export function KundtjanstSektion({ bas = "/dashboard" }: Readonly<{ bas?: string }>) {
  return (
    <OsparatSkydd>
      <Innehall bas={bas} />
    </OsparatSkydd>
  );
}

function Innehall({ bas }: Readonly<{ bas: string }>) {
  const { text } = useLocale();
  const { vy } = useDashboard();
  const router = useRouter();
  const vag = usePathname();
  const params = useSearchParams();
  const smal = useSmal();
  const lamna = useLamna();
  // Bara adminens demovy: en testarbetsyta (isDemo) är ett konto som ändrar sina egna regler, som i
  // dagens app (components/settings har ingen isDemo-låsning; jfr LeadslistorView.tsx vid hamtaListor).
  const demo = vy === "demo";
  const skrivratt = useSkrivratt("stangt");
  const skriv = useMemo<Skrivratt>(
    () => (demo ? { far: false, skal: text({ sv: "I demon ändras ingenting.", en: "Nothing is changed in the demo." }) } : skrivratt),
    [demo, skrivratt.far, skrivratt.skal, text] // eslint-disable-line react-hooks/exhaustive-deps
  );

  const flikar: { v: Flik; namn: string }[] = [
    { v: "regler", namn: text({ sv: "Regler", en: "Rules" }) },
    { v: "onskemal", namn: text({ sv: "Önskemål", en: "Instructions" }) }
  ];
  const flik: Flik = params?.get("flik") === "onskemal" ? "onskemal" : "regler";
  const byt = (ny: Flik) => {
    if (ny === flik) return;
    lamna(() => {
      const fraga = new URLSearchParams(params?.toString() ?? "");
      if (ny === "regler") fraga.delete("flik");
      else fraga.set("flik", ny);
      const q = fraga.toString();
      router.replace(q ? `${vag}?${q}` : (vag ?? ""), { scroll: false });
    });
  };

  const vyrad = smal ? (
    <Selector
      label={text({ sv: "Avsnitt", en: "Section" })}
      isLabelHidden
      variant="secondary"
      size="md"
      value={flik}
      onChange={(v) => v && byt(v as Flik)}
      options={flikar.map((f) => ({ value: f.v, label: f.namn }))}
    />
  ) : (
    <Vyval value={flik} onChange={byt} label={text({ sv: "Avsnitt", en: "Section" })} val={flikar} />
  );

  return (
    <Sektion
      atgarder={<Button variant="secondary" label={text({ sv: "Inkorgar", en: "Mailboxes" })} icon={<Icon icon={Inbox} size="sm" />} href={`${bas}/installningar/mejl#mejl-inkorgar`} />}
      vyrad={vyrad}
    >
      {flik === "regler" ? <Regler skriv={skriv} /> : <Onskemal skriv={skriv} />}
    </Sektion>
  );
}

// ---------------------------------------------------------------------------
// Önskemålen (IN-061 till IN-063, SU-151, SU-216)
// ---------------------------------------------------------------------------

function Onskemal({ skriv }: Readonly<{ skriv: Skrivratt }>) {
  const { text } = useLocale();
  const anrop = useMemo(() => onskemalAnrop("support"), []);
  return (
    <div className="pt-2">
      <Forhandsgranskning
        anrop={anrop}
        id="support-onskemal"
        titel={text({ sv: "Era önskemål till supportagenten", en: "Your instructions to the support agent" })}
        om={text({
          sv: "Skriv vad supportagenten ska göra annorlunda. Önskemålen styr ton och fokus, inte reglerna för vad agenten får påstå. Högst tio ändringar per dygn.",
          en: "Write what the support agent should do differently. Your instructions steer tone and focus, not the rules on what the agent may claim. At most ten changes a day."
        })}
        nuEtikett={text({ sv: "Det agenten läser nu", en: "What the agent reads now" })}
        osparatNamn={{ sv: "önskemålen till supportagenten", en: "the instructions to the support agent" }}
        skrivratt={skriv}
      />
    </div>
  );
}

// ---------------------------------------------------------------------------
// Reglerna: facken, tonen och överlämningen
// ---------------------------------------------------------------------------

type Konfiglage = {
  konfig: Supportkonfig;
  spara: (andring: Supportandring, optimistiskt: Partial<Supportkonfig>) => Promise<void>;
  skriv: Skrivratt;
  /** Något av de tre korten sparar till `/support/config`: alla tre står still tills det är klart. */
  upptagen: boolean;
};

function Regler({ skriv }: Readonly<{ skriv: Skrivratt }>) {
  const { text } = useLocale();
  const [konfig, setKonfig] = useState<Supportkonfig | null>(null);
  const [fel, setFel] = useState<unknown>(null);
  const konfigRef = useRef(konfig);
  konfigRef.current = konfig;

  const hamta = useCallback(async () => {
    setFel(null);
    try {
      setKonfig(await supportkonfig.hamta());
    } catch (orsak) {
      setFel(orsak);
    }
  }, []);

  useEffect(() => {
    void hamta();
  }, [hamta]);

  // De tre korten skriver till samma `/support/config`, och backenden läser hela
  // inställningen, slår ihop och skriver tillbaka allt utan lås. Två PUT samtidigt
  // skulle därför skriva över varandra. Som i dagens SupportEskalering spärras alla
  // tre korten medan något sparas (`upptagen`), och sparningarna köas ändå, så
  // att bara en PUT går åt gången.
  const [pagar, setPagar] = useState(0);
  const ko = useRef<Promise<unknown>>(Promise.resolve());

  // Optimistiskt: valet visas direkt och tas tillbaka om sparningen faller (IN-052), bara de nycklar ändringen rör.
  const spara = useCallback((andring: Supportandring, optimistiskt: Partial<Supportkonfig>) => {
    const fore = konfigRef.current;
    setKonfig((k) => (k ? { ...k, ...optimistiskt } : k));
    setPagar((n) => n + 1);
    const kor = async () => {
      try {
        const svar = await supportkonfig.spara(andring);
        if (svar) setKonfig(svar);
      } catch (orsak) {
        if (fore) {
          setKonfig((k) => {
            if (!k) return k;
            const tillbaka: Partial<Supportkonfig> = {};
            for (const n of Object.keys(optimistiskt) as (keyof Supportkonfig)[]) if (k[n] === optimistiskt[n]) Object.assign(tillbaka, { [n]: fore[n] });
            return { ...k, ...tillbaka };
          });
        }
        throw orsak;
      } finally {
        setPagar((n) => n - 1);
      }
    };
    const nasta = ko.current.then(kor, kor);
    ko.current = nasta.catch(() => undefined);
    return nasta;
  }, []);

  const lage = konfig ? { konfig, spara, skriv, upptagen: pagar > 0 } : null;
  const konfigfel = fel && !konfig ? (
    // IN-060: utan hämtade inställningar visas inga val, så att standardvärden aldrig skriver över kundens.
    <Felruta fel={fel} igen={<Button size="sm" label={text({ sv: "Försök igen", en: "Try again" })} onClick={() => void hamta()} />} />
  ) : null;

  return (
    <div className="grid grid-cols-1 items-start gap-4 pt-2 lg:grid-cols-2">
      <div className="flex flex-col gap-4">
        <FackKort skriv={skriv} />
        {konfigfel ?? (lage ? <AmneKort {...lage} /> : <Kortskelett titel={text({ sv: "Vad agenten ska hjälpa till med", en: "What the agent should help with" })} rader={2} />)}
      </div>
      <div className="flex flex-col gap-4">
        {konfigfel ? null : lage ? (
          <>
            <TonKort {...lage} />
            <OverlamningKort {...lage} />
          </>
        ) : (
          <>
            <Kortskelett titel={text({ sv: "Ton, språk och faktakontroll", en: "Tone, language and fact check" })} rader={3} />
            <Kortskelett titel={text({ sv: "När en människa tar över", en: "When a person takes over" })} rader={4} />
          </>
        )}
      </div>
    </div>
  );
}

/** Ett kort som hämtar: titeln och fältens skelett. */
function Kortskelett({ titel, rader }: Readonly<{ titel: string; rader: number }>) {
  return (
    <div role="status" aria-busy="true">
      <Panelkort titel={titel}>
        <div className="flex flex-col gap-4">
          {Array.from({ length: rader }, (_, i) => (
            <Skeleton key={i} width="100%" height={36} radius={2} index={i} />
          ))}
        </div>
      </Panelkort>
    </div>
  );
}

/** Ett val på en rad: etiketten (och förklaringen) till vänster, väljaren till höger. Raderna har en hårlinje emellan. */
function Valrad({ etikett, forklaring, children }: Readonly<{ etikett: string; forklaring?: string; children: React.ReactNode }>) {
  return (
    <li className="grid grid-cols-1 items-center gap-x-4 gap-y-2 border-b border-ink/[0.07] py-3 last:border-b-0 sm:grid-cols-[minmax(0,1fr)_11rem]">
      <span className="flex min-w-0 flex-col gap-0.5">
        <span className="text-[0.875rem] font-semibold text-ink">{etikett}</span>
        {forklaring ? <span className="text-[0.8125rem] leading-5 text-ink-muted">{forklaring}</span> : null}
      </span>
      {children}
    </li>
  );
}

// ---------------------------------------------------------------------------
// Svar per fack (IN-050, SU-141)
// ---------------------------------------------------------------------------

function FackKort({ skriv }: Readonly<{ skriv: Skrivratt }>) {
  const { text } = useLocale();
  const [lista, setLista] = useState<Regel[] | null>(null);
  const [laddfel, setLaddfel] = useState<unknown>(null);
  const [sparas, setSparas] = useState<string | null>(null);
  const { utfall, kor } = useKortsparning();

  const hamta = useCallback(async () => {
    setLaddfel(null);
    try {
      setLista(await reglerAnrop.lista());
    } catch (orsak) {
      setLaddfel(orsak);
    }
  }, []);

  useEffect(() => {
    void hamta();
  }, [hamta]);

  async function satt(regel: Regel, mode: Lage) {
    if (mode === regel.mode) return;
    setSparas(regel.category);
    // Valet visas direkt och tas tillbaka om sparningen faller.
    setLista((l) => l?.map((r) => (r.category === regel.category ? { ...r, mode } : r)) ?? l);
    const ok = await kor(async () => {
      await reglerAnrop.satt(regel.category, mode);
    });
    if (!ok) setLista((l) => l?.map((r) => (r.category === regel.category && r.mode === mode ? { ...r, mode: regel.mode } : r)) ?? l);
    setSparas(null);
  }

  // Fackens namn kommer från backenden på svenska; de kända får sitt engelska par ur kunskapsbasens kategorier.
  const namn = (r: Regel): Localized => ({ sv: r.label, en: KATEGORI[r.category]?.en ?? r.label });

  return (
    <Panelkort id="support-fack" titel={text({ sv: "Svar per fack", en: "Replies per category" })}>
      <div className="flex flex-col gap-3">
        <Text type="supporting" color="secondary">
          {text({
            sv: "Agenten sorterar varje mejl i ett fack. Här väljer ni vad som händer med svaret i varje fack.",
            en: "The agent sorts every email into a category. Here you choose what happens to the reply in each category."
          })}
        </Text>
        <dl className="crm-kallkort grid grid-cols-1 gap-3 rounded-[12px] px-3.5 py-3 sm:grid-cols-3">
          {LAGEN.map((l) => (
            <div key={l.varde} className="flex min-w-0 flex-col gap-0.5">
              <dt className="text-[0.8125rem] font-semibold text-ink">{text(l.etikett)}</dt>
              <dd className="text-[0.8125rem] leading-5 text-ink-muted">{text(l.forklaring)}</dd>
            </div>
          ))}
        </dl>
        {laddfel && !lista ? (
          <Felruta fel={laddfel} igen={<Button size="sm" label={text({ sv: "Försök igen", en: "Try again" })} onClick={() => void hamta()} />} />
        ) : !lista ? (
          <div role="status" aria-busy="true" aria-label={text({ sv: "Hämtar reglerna", en: "Loading the rules" })} className="flex flex-col gap-3 py-1">
            {Array.from({ length: 6 }, (_, i) => (
              <Skeleton key={i} width="100%" height={36} radius={2} index={i} />
            ))}
          </div>
        ) : (
          <ul className="flex flex-col" aria-label={text({ sv: "Regler per fack", en: "Rules per category" })}>
            {lista.map((r) => {
              const facknamn = namn(r);
              const svNamn = facknamn.sv;
              const enNamn = facknamn.en;
              return (
              <li key={r.category} className="grid grid-cols-[minmax(0,1fr)_auto] items-center gap-x-4 border-b border-ink/[0.07] py-2 last:border-b-0">
                <div className="flex min-w-0 items-center gap-2">
                  <span className="min-w-0 break-words text-[0.875rem] font-semibold text-ink">{text(facknamn)}</span>
                  {sparas === r.category ? <Spinner size="sm" label={text({ sv: "Sparar", en: "Saving" })} /> : null}
                </div>
                <Selector
                  label={text({ sv: `Hantering av ${svNamn}`, en: `Handling of ${enNamn}` })}
                  isLabelHidden
                  size="md"
                  value={r.mode}
                  onChange={(v) => v && void satt(r, v as Lage)}
                  options={LAGEN.map((l) => ({ value: l.varde, label: text(l.etikett), description: text(l.forklaring) }))}
                  width={152}
                  isDisabled={!skriv.far || sparas !== null}
                  disabledMessage={skriv.skal ?? undefined}
                />
              </li>
              );
            })}
          </ul>
        )}
        <Utfallsrad utfall={utfall} />
      </div>
    </Panelkort>
  );
}

// ---------------------------------------------------------------------------
// Ton, språk och faktakontroll (IN-052 till IN-054, SU-142 till SU-144)
// ---------------------------------------------------------------------------

function TonKort({ konfig, spara, skriv, upptagen }: Readonly<Konfiglage>) {
  const { text } = useLocale();
  const { sparar, utfall, kor } = useKortsparning();
  const andra = (andring: Partial<Pick<Supportkonfig, "tonlage" | "sprak" | "faktakontroll">>) => void kor(() => spara(andring, andring));
  const av = !skriv.far || sparar || upptagen;
  const forklaring = <T extends string>(lista: { varde: T; forklaring: Localized }[], v: T) => {
    const f = lista.find((x) => x.varde === v)?.forklaring;
    return f ? text(f) : undefined;
  };
  return (
    <Panelkort id="support-ton" titel={text({ sv: "Ton, språk och faktakontroll", en: "Tone, language and fact check" })}>
      <div className="flex flex-col gap-3">
        <ul className="flex flex-col">
          <Valrad etikett={text({ sv: "Tonläge", en: "Tone" })} forklaring={forklaring(TONLAGEN, konfig.tonlage)}>
            <Selector
              label={text({ sv: "Tonläge", en: "Tone" })}
              isLabelHidden
              value={konfig.tonlage}
              onChange={(v) => v && v !== konfig.tonlage && andra({ tonlage: v as Supportkonfig["tonlage"] })}
              options={TONLAGEN.map((t) => ({ value: t.varde, label: text(t.etikett) }))}
              width="100%"
              isDisabled={av}
              disabledMessage={skriv.skal ?? undefined}
            />
          </Valrad>
          <Valrad etikett={text({ sv: "Svarsspråk", en: "Reply language" })} forklaring={forklaring(SPRAKEN, konfig.sprak)}>
            <Selector
              label={text({ sv: "Svarsspråk", en: "Reply language" })}
              isLabelHidden
              value={konfig.sprak}
              onChange={(v) => v && v !== konfig.sprak && andra({ sprak: v as Supportkonfig["sprak"] })}
              options={SPRAKEN.map((s) => ({ value: s.varde, label: text(s.etikett) }))}
              width="100%"
              isDisabled={av}
              disabledMessage={skriv.skal ?? undefined}
            />
          </Valrad>
          <Valrad etikett={text({ sv: "Faktakontroll", en: "Fact check" })} forklaring={forklaring(FAKTAKONTROLLER, konfig.faktakontroll)}>
            <Selector
              label={text({ sv: "Faktakontroll", en: "Fact check" })}
              isLabelHidden
              value={konfig.faktakontroll}
              onChange={(v) => v && v !== konfig.faktakontroll && andra({ faktakontroll: v as Supportkonfig["faktakontroll"] })}
              options={FAKTAKONTROLLER.map((f) => ({ value: f.varde, label: text(f.etikett) }))}
              width="100%"
              isDisabled={av}
              disabledMessage={skriv.skal ?? undefined}
            />
          </Valrad>
        </ul>
        <Utfallsrad utfall={utfall} />
      </div>
    </Panelkort>
  );
}

// ---------------------------------------------------------------------------
// När en människa tar över (IN-055 till IN-058, SU-145 till SU-148)
// ---------------------------------------------------------------------------

function OverlamningKort({ konfig, spara, skriv, upptagen }: Readonly<Konfiglage>) {
  const { text, locale } = useLocale();
  const { sparar, utfall, kor } = useKortsparning();
  const esk = konfig.eskalering;
  const andra = (andring: Partial<Eskalering>) => void kor(() => spara({ eskalering: andring }, { eskalering: { ...esk, ...andring } }));
  const av = !skriv.far || sparar || upptagen;
  const tak = konfig.options?.max_misslyckade_tak ?? MAX_MISSLYCKADE;
  // Ett sparat värde utanför stegen visas ändå (IN-056).
  const granser = Array.from(new Set([...SENTIMENTGRANSER, esk.sentimentgrans])).sort((a, b) => a - b);
  const procent = (n: number) => (locale === "sv" ? `${n} %` : `${n}%`);
  return (
    <Panelkort id="support-overlamning" titel={text({ sv: "När en människa tar över", en: "When a person takes over" })}>
      <div className="flex flex-col gap-3">
        <ul className="flex flex-col">
          <Valrad
            etikett={text({ sv: "Misslyckade försök innan överlämning", en: "Failed attempts before handover" })}
            forklaring={text({ sv: "Motfrågor i följd, eller gånger kunden säger att svaret missade.", en: "Follow-up questions in a row, or times the customer says the answer missed." })}
          >
            <Selector
              label={text({ sv: "Misslyckade försök innan överlämning", en: "Failed attempts before handover" })}
              isLabelHidden
              value={String(esk.max_misslyckade)}
              onChange={(v) => v != null && Number(v) !== esk.max_misslyckade && andra({ max_misslyckade: Number(v) })}
              options={Array.from({ length: tak + 1 }, (_, n) => ({ value: String(n), label: String(n) }))}
              width="100%"
              isDisabled={av}
              disabledMessage={skriv.skal ?? undefined}
            />
          </Valrad>
          <Valrad
            etikett={text({ sv: "Lämna över vid missnöje under", en: "Hand over when satisfaction drops below" })}
            forklaring={text({ sv: "Hur negativ kundens ton får vara.", en: "How negative the customer's tone may get." })}
          >
            <Selector
              label={text({ sv: "Gräns för missnöje", en: "Dissatisfaction threshold" })}
              isLabelHidden
              value={String(esk.sentimentgrans)}
              onChange={(v) => v != null && Number(v) !== esk.sentimentgrans && andra({ sentimentgrans: Number(v) })}
              options={granser.map((n) => ({ value: String(n), label: procent(n) }))}
              width="100%"
              isDisabled={av}
              disabledMessage={skriv.skal ?? undefined}
            />
          </Valrad>
          <Valrad etikett={text({ sv: "Frågor utanför ämnesområdet", en: "Questions outside the scope" })}>
            <Selector
              label={text({ sv: "Frågor utanför ämnesområdet", en: "Questions outside the scope" })}
              isLabelHidden
              value={esk.utanfor_amnet}
              onChange={(v) => v && v !== esk.utanfor_amnet && andra({ utanfor_amnet: v as Eskalering["utanfor_amnet"] })}
              options={UTANFOR_AMNET.map((u) => ({ value: u.varde, label: text(u.etikett) }))}
              width="100%"
              isDisabled={av}
              disabledMessage={skriv.skal ?? undefined}
            />
          </Valrad>
        </ul>
        <Vaxelrad
          etikett={text({ sv: "Räkna frustration som ett misslyckat försök", en: "Count frustration as a failed attempt" })}
          beskrivning={text({ sv: "Till exempel när kunden skriver fattar du inte.", en: "For example when the customer writes don't you get it." })}
          varde={esk.frustration_raknas}
          onByt={(frustration_raknas) => andra({ frustration_raknas })}
          upptagen={sparar || upptagen}
          skriv={skriv}
        />
        <Utfallsrad utfall={utfall} />
      </div>
    </Panelkort>
  );
}

// ---------------------------------------------------------------------------
// Vad agenten ska hjälpa till med (IN-059, SU-149)
// ---------------------------------------------------------------------------

function AmneKort({ konfig, spara, skriv, upptagen }: Readonly<Konfiglage>) {
  const { text } = useLocale();
  const { sparar, utfall, setUtfall, kor } = useKortsparning();
  const sparat = konfig.amnesomrade ?? "";
  const [amne, setAmne] = useState(sparat);
  const tak = konfig.options?.amnesomrade_tak ?? AMNESOMRADE_TAK;
  const andrat = amne !== sparat;
  useOsparat("support-amnesomrade", { sv: "vad agenten ska hjälpa till med", en: "what the agent should help with" }, andrat);

  async function sparaAmne() {
    // Sparas trimmad, som i dagens inställningar; fältet visar sedan det som sparades.
    const ok = await kor(() => spara({ amnesomrade: amne }, { amnesomrade: amne.trim() }));
    if (ok) setAmne(amne.trim());
  }

  return (
    <Panelkort id="support-amne" titel={text({ sv: "Vad agenten ska hjälpa till med", en: "What the agent should help with" })}>
      <div className="flex flex-col gap-3">
        <TextArea
          label={text({ sv: "Ämnesområde", en: "Scope" })}
          description={text({ sv: "Tomt: agenten utgår från kunskapsbasen. Frågor utanför området hanteras som valt under När en människa tar över.", en: "Empty: the agent works from the knowledge base. Questions outside the scope are handled as chosen under When a person takes over." })}
          value={amne}
          onChange={(v) => {
            setAmne(v.slice(0, tak));
            if (utfall) setUtfall(null);
          }}
          rows={3}
          maxLength={tak}
          width="100%"
          isDisabled={!skriv.far || sparar || upptagen}
          disabledMessage={skriv.skal ?? undefined}
        />
        <Utfallsrad utfall={utfall}>
          {andrat ? <Button variant="ghost" label={text({ sv: "Ångra", en: "Undo" })} onClick={() => setAmne(sparat)} isDisabled={sparar || upptagen} /> : null}
          <Button
            variant="primary"
            label={text({ sv: "Spara", en: "Save" })}
            onClick={() => void sparaAmne()}
            isLoading={sparar}
            isDisabled={!skriv.far || !andrat || upptagen}
            tooltip={skriv.skal ?? undefined}
          />
        </Utfallsrad>
      </div>
    </Panelkort>
  );
}
