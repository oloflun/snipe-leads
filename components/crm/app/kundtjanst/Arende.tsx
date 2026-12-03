"use client";

import { useCallback, useEffect, useRef, useState } from "react";
import { ArrowRightLeft, CheckCircle2, ChevronDown, ChevronUp, EyeOff, Inbox, Mail, Paperclip, PenLine, RefreshCw, Send, ShieldAlert, Sparkles, TriangleAlert, UserRound, X } from "lucide-react";
import { AlertDialog } from "@astryxdesign/core/AlertDialog";
import { Badge } from "@astryxdesign/core/Badge";
import { Banner } from "@astryxdesign/core/Banner";
import { Button } from "@astryxdesign/core/Button";
import { Icon } from "@astryxdesign/core/Icon";
import { Skeleton } from "@astryxdesign/core/Skeleton";
import { HStack } from "@astryxdesign/core/Stack";
import { Timestamp } from "@astryxdesign/core/Timestamp";
import { Lankpiller, Objektikon, Prick, useSkrivratt } from "@/components/crm/app/kit";
import { Felruta } from "@/components/crm/app/Sida";
import { Meddelande, TIDSZON, Tradhuvud, Tradpanel, Tradtom } from "@/components/crm/app/Tradvy";
import { Utkastredigerare } from "@/components/crm/app/iris/Utkastredigerare";
import { Statusetikett, arendeAnrop } from "@/components/crm/app/kundtjanst/delar";
import { CrmFel } from "@/lib/crm/api";
import { useTestlage } from "@/components/crm/app/testlage/kalla";
import {
  RIKTNINGAR,
  beslutsdetalj,
  fackNamn,
  godkannKropp,
  handelse,
  handelseTon,
  handlingar,
  konfidensTon,
  lasesNu,
  omkorningsutfall,
  sentimentTon,
  utkastrubrik,
  type Arendedetalj,
  type Arendevy
} from "@/lib/crm/arenden";
import type { Besked } from "@/lib/crm/iris/utkast";
import { delaCitat } from "@/lib/leads/konversation";
import { useLocale, type Localized } from "@/lib/i18n";

const feltext = (e: unknown, reserv: Localized): Localized => (e instanceof CrmFel ? e.text : reserv);
const NAGOT_FEL: Localized = { sv: "Något gick fel. Försök igen.", en: "Something went wrong. Try again." };

/** Säkerheten som en smal stapel i tonens färg, med procenten bredvid (SU-020, SU-021). */
function Sakerhet({ varde, etikett }: Readonly<{ varde: number; etikett: string }>) {
  const procent = Math.round(varde * 100);
  const ton = konfidensTon(varde);
  const farg = ton === "fara" ? "oklch(var(--danger))" : ton === "mossa" ? "oklch(var(--moss))" : "oklch(var(--ochre))";
  return (
    <span className="inline-flex items-center gap-2" title={`${etikett} ${procent} %`}>
      <span className="sr-only">{etikett}</span>
      <span aria-hidden className="h-1.5 w-16 overflow-hidden rounded-full bg-ink/10">
        <span className="block h-full rounded-full" style={{ width: `${procent}%`, backgroundColor: farg }} />
      </span>
      <span className="text-[0.75rem] tabular-nums text-ink-muted">{procent} %</span>
    </span>
  );
}

/**
 * Ett ärende i Kundtjänst (steg 5.7, SU-017 till SU-039): mejlet med bilderna,
 * brevlådans läge, agentens bedömning, svarsutkastet i utkastredigeraren och
 * beslutsloggen. Besluten (Godkänn och skicka, Avvisa, Ta över, Dölj, Försök
 * igen, Markera som hanterat, Flytta) står i trådens fot. Vilka som visas följer
 * mejlet (`handlingar`), aldrig den valda vyn.
 *
 * Beteendet följer detaljpanelen i dagens `components/snajp/Dashboard.tsx`;
 * formen är tråd- och inkorgsvyns (Tradvy.tsx), som ett Iris-mejl i Inkommande.
 */
export function Arende({
  id,
  vy,
  version,
  grupp = null,
  oppnaSenaste,
  bearbetar,
  tillbaka,
  fokusera,
  andrad,
  lamnat
}: Readonly<{
  id: string;
  vy: Arendevy;
  /**
   * Att hantera (SU-042): gruppen av larm med samma ämne som det öppnade hör till
   * (`larmgrupp` i lib/crm/arenden.ts), när den är större än ett. Det öppnade kan
   * vara ett äldre larm i gruppen (`?arende=` i adressen).
   */
  grupp?: { antal: number; senaste: string; arSenaste: boolean } | null;
  /** Öppnar gruppens senaste larm, när ett äldre står öppet. */
  oppnaSenaste?: (id: string) => void;
  /** Listans hämtning: ärendet läser om sig när listan gjort det. */
  version: number;
  /** Listan läses om efter testmail eller synk: bara då läser agenten ett nytt mejl. */
  bearbetar: boolean;
  tillbaka: (() => void) | null;
  fokusera: boolean;
  /** Något ändrades: listan läser om. */
  andrad: () => void;
  /** Mejlet lämnade vyn (flyttat, dolt, sorterat bort): listan tar över med beskedet. */
  lamnat: (besked: Localized, ton?: "ok" | "varning") => void;
}>) {
  const { text } = useLocale();
  // Inkorgens ändpunkter har inget testläge: allt som ändrar ärendet är stängt under ett kundbesök och i läsrollen.
  const skriv = useSkrivratt("stangt");
  // Testläget: backenden svarar 403 `testlage` på Godkänn och skicka (sett i genomgången 2026-12-03).
  // Knappen säger det i förväg, med samma ord som leadsutkastet (iris/UtkastPanel.tsx).
  const { lasOm, last: testlaget, agare } = useTestlage();
  const ejSkickas = !testlaget
    ? null
    : agare
      ? text({ sv: "Testläge: svaren skickas inte. Starta provperioden för att skicka.", en: "Test mode: the replies are not sent. Start the trial to send." })
      : text({ sv: "Testläge: svaren skickas inte. Arbetsytans ägare kan starta provperioden.", en: "Test mode: the replies are not sent. The owner of the workspace can start the trial." });
  const [m, setM] = useState<Arendedetalj | null>(null);
  const [fel, setFel] = useState<unknown>(null);
  const [besked, setBesked] = useState<{ text: string; fel: boolean; varning?: boolean } | null>(null);
  const [arbetar, setArbetar] = useState<Arbete | null>(null);
  const [taOver, setTaOver] = useState(false);
  const [dolj, setDolj] = useState(false);
  const [logg, setLogg] = useState(false);
  const [citat, setCitat] = useState(false);
  const [fot, setFot] = useState<HTMLElement | null>(null);
  const nr = useRef(0);
  const rubrikId = `arende-${id}`;

  const hamta = useCallback(async () => {
    const mitt = ++nr.current;
    try {
      const d = await arendeAnrop<Arendedetalj>(`/inbox/${encodeURIComponent(id)}`);
      if (mitt !== nr.current) return;
      setM(d);
      setFel(null);
    } catch (e) {
      if (mitt === nr.current) setFel(e);
    }
  }, [id]);

  useEffect(() => {
    void hamta();
  }, [hamta, version]);

  // Agenten läser mejlet (SU-036): medan listan läses om efter testmail eller synk (ärendet läser om sig
  // med listan, genom `version`), och medan Försök igen väntar på backenden. Annars är ett nytt mejl Ny.
  const omkors = arbetar === "omkor";
  const lases = omkors || (m ? lasesNu(m, bearbetar) : false);

  // Fokus till rubriken när ärendet hämtats: på telefon, och när raden valdes med tangentbordet.
  const fokuserat = useRef(false);
  useEffect(() => {
    if (!m || fokuserat.current) return;
    fokuserat.current = true;
    if (fokusera) document.getElementById(rubrikId)?.focus({ preventScroll: true });
  }, [m, fokusera, rubrikId]);

  const efter = useCallback(async () => {
    await hamta();
    andrad();
  }, [hamta, andrad]);

  const tillbakaKnapp = tillbaka ? { etikett: text({ sv: "Alla ärenden", en: "All cases" }), gor: tillbaka } : null;

  if (!m) {
    return (
      <Tradtom>
        {fel ? (
          <div className="w-full max-w-[520px]">
            {tillbaka ? (
              <div className="mb-3">
                <Button variant="ghost" size="sm" label={text({ sv: "Alla ärenden", en: "All cases" })} onClick={tillbaka} />
              </div>
            ) : null}
            {/* SU-041: "Kunde inte öppna mejlet", med backendens text när den finns. */}
            <Felruta fel={fel} igen={<Button size="sm" label={text({ sv: "Försök igen", en: "Try again" })} onClick={() => void hamta()} />} />
          </div>
        ) : (
          <div role="status" aria-busy="true" aria-label={text({ sv: "Hämtar ärendet", en: "Loading the case" })} className="flex w-full max-w-[560px] flex-col gap-4 self-start pt-4">
            <span className="flex items-center gap-3">
              <Skeleton width={40} height={40} radius={2} />
              <Skeleton width="40%" height={14} radius="rounded" />
            </span>
            {[0, 1, 2].map((i) => (
              <Skeleton key={i} width="100%" height={96} radius={3} index={i} />
            ))}
          </div>
        )}
      </Tradtom>
    );
  }

  const h = handlingar(m);
  const c = m.classification;
  const d = m.draft;
  const bilder = (m.attachments ?? []).filter((a) => a.is_image && a.data_url);
  const [brod, citerat] = delaCitat(m.body_text ?? "");
  const beslut = m.decisions ?? [];
  const besvarat = m.status === "sent" || m.status === "auto_sent";

  async function gor(vad: Arbete, fn: () => Promise<void>) {
    if (arbetar || !skriv.far) return;
    setArbetar(vad);
    setBesked(null);
    try {
      await fn();
    } catch (e) {
      setBesked({ text: text(feltext(e, NAGOT_FEL)), fel: true });
    } finally {
      setArbetar(null);
    }
  }

  const vaxlaHanterad = () =>
    gor("hanterad", async () => {
      const nu = !m.hanterad_at;
      await arendeAnrop(`/inbox/${encodeURIComponent(id)}/hanterad`, { method: "POST", body: JSON.stringify({ hanterad: nu }) });
      await efter();
      setBesked({ text: nu ? text({ sv: "Ärendet är markerat som hanterat.", en: "The case is marked as handled." }) : text({ sv: "Ärendet är markerat som ohanterat.", en: "The case is marked as unhandled." }), fel: false });
    });

  const befordra = () =>
    gor("befordra", async () => {
      await arendeAnrop(`/inbox/${encodeURIComponent(id)}/befordra`, { method: "POST" });
      const b: Localized = { sv: "Testmejlet är flyttat till skarpa ärenden.", en: "The test email is moved to live cases." };
      // I fliken Testmail lämnar mejlet listan; bland Ärenden (testkonton) står det kvar, utan märket Test.
      if (vy === "testmail") lamnat(b);
      else {
        await efter();
        setBesked({ text: text(b), fel: false });
      }
    });

  // SU-028. Backenden sätter klass support och status `new`, men kör inte mejlet: `processa-om` efteråt
  // klassar om det med reglerna och sorterar bort det igen (klassningen bortser från den manuella klassen).
  // Därför lovas ingen bearbetning, bara var mejlet ligger.
  const tillKundtjanst = () =>
    gor("tillbaka", async () => {
      await arendeAnrop(`/inbox/${encodeURIComponent(id)}/klassa`, { method: "POST", body: JSON.stringify({ klass: "support" }) });
      lamnat({ sv: "Mejlet ligger nu i Ärenden, som Ny.", en: "The email is now in Cases, as New." });
    });

  // SU-029: ett supportärende döljs (klass ej relaterat). Backenden avvisar ett väntande utkast och stänger ärendet.
  const doljNu = () =>
    gor("dolj", async () => {
      try {
        await arendeAnrop(`/inbox/${encodeURIComponent(id)}/klassa`, { method: "POST", body: JSON.stringify({ klass: "ej_relaterat" }) });
        lamnat({ sv: "Mejlet är dolt och ligger i Dolda. Där kan du flytta tillbaka det.", en: "The email is hidden and is in Hidden. You can move it back from there." });
      } finally {
        setDolj(false);
      }
    });

  // SU-043: ett mejl i Fel körs igen. Backenden kör hela kedjan medan anropet väntar och svarar med utfallet.
  const forsokIgen = () =>
    gor("omkor", async () => {
      // Testläget (TESTLAGE.md § 1.4): en körning av supportagenten kan vara ett nytt ärende och räknas mot
      // meddelandena i ärendet (429 `testlage_dagstak`/`testlage_meddelanden` med felkoder.ts egna texter).
      // Läget läses om efteråt, lyckat eller inte; utanför testläget gör det inget.
      const s = await arendeAnrop<{ action?: string; error?: string | null }>(`/inbox/${encodeURIComponent(id)}/processa-om`, { method: "POST" }).finally(lasOm);
      const u = omkorningsutfall(s);
      if (u.lamnar) {
        lamnat(u.text, "varning");
        return;
      }
      await efter();
      setBesked({ text: text(u.text), fel: u.ton === "fel", varning: u.ton === "varning" });
    });

  const taOverNu = () =>
    gor("taover", async () => {
      try {
        await arendeAnrop(`/inbox/${encodeURIComponent(id)}/takeover`, { method: "POST" });
        await efter();
        setBesked({
          text: text({ sv: "Ärendet är ditt. Svara kunden från er egen brevlåda; utkastet skickas aldrig.", en: "The case is yours. Reply to the customer from your own mailbox; the draft is never sent." }),
          fel: false
        });
      } finally {
        setTaOver(false);
      }
    });

  const huvud = (
    <Tradhuvud
      rubrikId={rubrikId}
      namn={m.from_name || m.from_email}
      tillbaka={tillbakaKnapp}
      under={
        <span className="flex flex-wrap items-center gap-1.5">
          <Lankpiller slag="epost" varde={m.from_email} />
          <Statusetikett status={m.status} lases={lases} />
          {m.hanterad_at ? <Badge variant="green" label={text({ sv: "Hanterat", en: "Handled" })} icon={<Icon icon={CheckCircle2} size="xsm" color="inherit" />} /> : null}
          {m.is_test ? <Badge variant="neutral" label={text({ sv: "Test", en: "Test" })} /> : null}
        </span>
      }
    />
  );

  const knappar = (
    <div className="flex flex-wrap items-center gap-2">
      {h.taOver ? (
        <Button
          label={text({ sv: "Ta över ärendet", en: "Take over the case" })}
          variant="secondary"
          icon={<Icon icon={UserRound} size="sm" />}
          isLoading={arbetar === "taover"}
          isDisabled={!skriv.far || (arbetar != null && arbetar !== "taover")}
          tooltip={skriv.skal ?? text({ sv: "Utkastet avvisas och du svarar själv, utanför Snajp.", en: "The draft is rejected and you reply yourself, outside Snajp." })}
          onClick={() => setTaOver(true)}
        />
      ) : null}
      {h.forsokIgen ? (
        <Button
          label={text({ sv: "Försök igen", en: "Try again" })}
          variant="primary"
          icon={<Icon icon={RefreshCw} size="sm" />}
          isLoading={arbetar === "omkor"}
          isDisabled={!skriv.far || (arbetar != null && arbetar !== "omkor")}
          tooltip={skriv.skal ?? text({ sv: "Agenten läser mejlet igen från början.", en: "The agent reads the email again from the start." })}
          onClick={() => void forsokIgen()}
        />
      ) : null}
      {h.tillbaka ? (
        <Button
          label={text({ sv: "Flytta till kundtjänst", en: "Move to customer service" })}
          variant="primary"
          icon={<Icon icon={ArrowRightLeft} size="sm" />}
          isLoading={arbetar === "tillbaka"}
          isDisabled={!skriv.far || (arbetar != null && arbetar !== "tillbaka")}
          tooltip={skriv.skal ?? text({ sv: "Mejlet flyttas till Ärenden och står där som Ny.", en: "The email moves to Cases and shows there as New." })}
          onClick={() => void tillKundtjanst()}
        />
      ) : null}
      {h.befordra ? (
        <Button
          label={text({ sv: "Flytta till ärenden", en: "Move to cases" })}
          variant="secondary"
          icon={<Icon icon={ArrowRightLeft} size="sm" />}
          isLoading={arbetar === "befordra"}
          isDisabled={!skriv.far || (arbetar != null && arbetar !== "befordra")}
          tooltip={skriv.skal ?? text({ sv: "Testmejlet blir ett skarpt ärende. Samma mejl, inget kopieras.", en: "The test email becomes a live case. The same email, nothing is copied." })}
          onClick={() => void befordra()}
        />
      ) : null}
      {h.dolj ? (
        <Button
          label={text({ sv: "Dölj", en: "Hide" })}
          variant="ghost"
          icon={<Icon icon={EyeOff} size="sm" />}
          isLoading={arbetar === "dolj"}
          isDisabled={!skriv.far || (arbetar != null && arbetar !== "dolj")}
          tooltip={skriv.skal ?? text({ sv: "Mejlet hör inte till kundtjänsten: det flyttas till Dolda.", en: "The email does not belong to customer service: it moves to Hidden." })}
          onClick={() => setDolj(true)}
        />
      ) : null}
      <Button
        label={m.hanterad_at ? text({ sv: "Markera som ohanterat", en: "Mark as unhandled" }) : text({ sv: "Markera som hanterat", en: "Mark as handled" })}
        variant="ghost"
        icon={<Icon icon={CheckCircle2} size="sm" />}
        isLoading={arbetar === "hanterad"}
        isDisabled={!skriv.far || (arbetar != null && arbetar !== "hanterad")}
        tooltip={skriv.skal ?? text({ sv: "Skilt från status: ett ärende som lösts i telefon kan bockas av utan att agentens spår ändras.", en: "Separate from status: a case solved by phone can be ticked off without changing the agent's trail." })}
        onClick={() => void vaxlaHanterad()}
      />
    </div>
  );

  return (
    <Tradpanel
      rubrikId={rubrikId}
      huvud={huvud}
      fot={
        <div className="flex flex-col gap-3">
          {/* Ärendets utfall sägs i en region som finns hela tiden. */}
          <div role="status" aria-live="polite" className="empty:hidden">
            {besked ? (
              <Banner
                status={besked.fel ? "error" : besked.varning ? "warning" : "success"}
                container="card"
                title={besked.text}
                endContent={<Button size="sm" variant="ghost" label={text({ sv: "Stäng", en: "Close" })} onClick={() => setBesked(null)} />}
              />
            ) : null}
          </div>
          <HStack gap={2} vAlign="end" justify="between" wrap="wrap">
            {/* Utkastets beslut (Godkänn och skicka, Avvisa) och deras utfall: redigeraren ritar dem här. */}
            {h.granska ? <div ref={setFot} className="min-w-0" /> : null}
            {knappar}
          </HStack>
        </div>
      }
    >
      {/* SU-018: brevlådans läge när mejlet hämtades. */}
      {m.besvarat_i_brevladan || m.last_i_brevladan ? (
        <Banner
          status="warning"
          container="card"
          title={m.besvarat_i_brevladan ? text({ sv: "Besvarat i brevlådan", en: "Answered in the mailbox" }) : text({ sv: "Öppnat i brevlådan, obesvarat", en: "Opened in the mailbox, unanswered" })}
          description={
            m.besvarat_i_brevladan
              ? text({
                  sv: "Mejlet var redan besvarat från brevlådan när Snajp hämtade det. Agenten skriver inget utkast ovanpå ett svar som redan gått, och mejlet står här som hanterat.",
                  en: "This email was already answered from the mailbox when Snajp fetched it. The agent writes no draft on top of a reply that has gone out, and the email is listed here as handled."
                })
              : text({
                  sv: "Mejlet låg öppnat men obesvarat i brevlådan när Snajp hämtade det. Agenten behandlar det som vanligt, så att det inte glöms, men svaret skickas aldrig av sig självt: det väntar på ditt ja.",
                  en: "This email was opened but unanswered in the mailbox when Snajp fetched it. The agent handles it as usual so it is not forgotten, but the reply is never sent on its own: it waits for your yes."
                })
          }
        />
      ) : null}

      {grupp && grupp.antal > 1 ? (
        <Banner
          status="info"
          container="card"
          title={text({ sv: `Ett av ${grupp.antal} larm med samma ämne`, en: `One of ${grupp.antal} alerts with the same subject` })}
          description={
            grupp.arSenaste
              ? text({
                  sv: "Listan visar dem som en rad, och det här är det senaste. De äldre står kvar i Att hantera.",
                  en: "The list shows them as one row, and this is the latest. The older ones stay in To handle."
                })
              : text({
                  sv: "Det här är ett äldre larm. Listan visar gruppen som en rad, med det senaste larmet.",
                  en: "This is an older alert. The list shows the group as one row, with the latest alert."
                })
          }
          endContent={
            !grupp.arSenaste && oppnaSenaste ? (
              <Button size="sm" variant="secondary" label={text({ sv: "Öppna det senaste", en: "Open the latest" })} onClick={() => oppnaSenaste(grupp.senaste)} />
            ) : undefined
          }
        />
      ) : null}

      <Meddelande
        slag="in"
        avsandare={m.subject || text({ sv: "(utan ämne)", en: "(no subject)" })}
        tid={m.received_at}
        under={
          (m.attachment_count ?? 0) > 0 ? (
            <span className="inline-flex items-center gap-1 text-[0.75rem] text-ink-muted">
              <Icon icon={Paperclip} size="xsm" color="secondary" />
              {m.attachment_count === 1 ? text({ sv: "1 bilaga", en: "1 attachment" }) : text({ sv: `${m.attachment_count} bilagor`, en: `${m.attachment_count} attachments` })}
            </span>
          ) : undefined
        }
      >
        <p className="whitespace-pre-wrap break-words text-[0.9375rem] leading-7 text-ink">{brod || text({ sv: "Mejlet har ingen text.", en: "The email has no text." })}</p>
        {citerat ? (
          <>
            <div>
              <Button size="sm" variant="ghost" label={citat ? text({ sv: "Dölj citerad text", en: "Hide quoted text" }) : text({ sv: "Visa citerad text", en: "Show quoted text" })} aria-expanded={citat} onClick={() => setCitat((x) => !x)} />
            </div>
            {citat ? <p className="whitespace-pre-wrap break-words border-l-2 border-ink/15 pl-3 text-[0.8125rem] leading-6 text-ink-muted">{citerat}</p> : null}
          </>
        ) : null}
        {/* Bildbilagorna som miniatyrer (SU-017). Andra bilagor visas inte, som i dag. */}
        {bilder.length ? (
          <ul className="flex flex-wrap gap-2 pt-1" aria-label={text({ sv: "Bifogade bilder", en: "Attached images" })}>
            {bilder.map((b) => (
              <li key={b.id}>
                <a href={b.data_url ?? undefined} target="_blank" rel="noreferrer" className="block rounded-[10px] focus-visible:outline-2" title={b.filename}>
                  {/* eslint-disable-next-line @next/next/no-img-element -- bilagan kommer som data-URL ur backenden */}
                  <img src={b.data_url ?? ""} alt={b.filename} className="h-20 max-w-40 rounded-[10px] border border-ink/10 object-cover" />
                </a>
              </li>
            ))}
          </ul>
        ) : null}
      </Meddelande>

      {/* SU-020: agentens bedömning, eller förloppet medan agenten läser. */}
      {lases ? (
        <div className="crm-kallkort flex flex-col gap-3 rounded-[16px] p-4" role="status">
          <span className="inline-flex items-center gap-2 text-[0.875rem] text-ink2">
            <Prick ton="ockra" pulserar />
            {omkors
              ? text({ sv: "Agenten läser mejlet igen. Utfallet visas här när det är klart.", en: "The agent is reading the email again. The outcome shows here when done." })
              : text({ sv: "Agenten läser mejlet och skriver ett utkast. Det visas här när det är klart, och du kan lämna sidan under tiden.", en: "The agent is reading the email and writing a draft. It shows here when done, and you can leave the page meanwhile." })}
          </span>
          <Skeleton width="100%" height={10} radius="rounded" />
          <Skeleton width="70%" height={10} radius="rounded" />
        </div>
      ) : c ? (
        <section aria-labelledby={`${rubrikId}-bedomning`} className="crm-kallkort flex flex-col gap-3 rounded-[16px] p-4">
          <div className="flex flex-wrap items-center justify-between gap-x-4 gap-y-2">
            <h3 id={`${rubrikId}-bedomning`} className="font-sans text-[0.9375rem] font-semibold tracking-normal text-ink">
              {text({ sv: "Agentens bedömning", en: "The agent's assessment" })}
            </h3>
            <Sakerhet varde={c.confidence} etikett={text({ sv: "Säkerhet", en: "Confidence" })} />
          </div>
          <div className="flex flex-wrap items-center gap-1.5">
            <Badge variant="neutral" label={text(fackNamn(c.category))} />
            {c.offertforfragan ? <Badge variant="yellow" label={text({ sv: "Offertförfrågan", en: "Quote request" })} /> : null}
            {c.utbildningsintresse ? <Badge variant="green" label={text({ sv: "Utbildningsintresse", en: "Training interest" })} /> : null}
            {typeof c.sentiment === "number" ? (
              <Badge
                variant={sentimentTon(c.sentiment) === "fara" ? "red" : sentimentTon(c.sentiment) === "mossa" ? "green" : "yellow"}
                label={text({ sv: `Känsloläge ${c.sentiment.toFixed(1).replace(".", ",")}`, en: `Sentiment ${c.sentiment.toFixed(1)}` })}
              />
            ) : null}
            {c.escalate ? <Badge variant="red" label={text({ sv: "Eskalerat", en: "Escalated" })} icon={<Icon icon={ShieldAlert} size="xsm" color="inherit" />} /> : null}
          </div>
          {c.reasoning ? <p className="text-[0.8125rem] leading-6 text-ink2">{c.reasoning}</p> : null}
          {c.escalation_reason ? <p className="text-[0.8125rem] leading-6 text-danger">{c.escalation_reason}</p> : null}
          {c.kb_sources?.length ? (
            <p className="text-[0.8125rem] text-ink-muted">
              {text({ sv: "Källor: ", en: "Sources: " })}
              {c.kb_sources.map((s) => s.title).join(" · ")}
            </p>
          ) : null}
        </section>
      ) : null}

      {/* SU-021 till SU-025: svaret. Ett väntande utkast granskas i utkastredigeraren; ett hanterat visas som det gick. */}
      {d ? (
        <section aria-labelledby={`${rubrikId}-utkast`} className="flex flex-col gap-3 border-t border-ink/[0.08] pt-4">
          <div className="flex flex-wrap items-center justify-between gap-x-4 gap-y-1">
            <h3 id={`${rubrikId}-utkast`} className="font-sans text-[0.9375rem] font-semibold tracking-normal text-ink">
              {text(utkastrubrik(d.status))}
            </h3>
            <Sakerhet varde={d.confidence} etikett={text({ sv: "Utkastets säkerhet", en: "Draft confidence" })} />
          </div>
          <Utkastredigerare
            key={d.id}
            nyckel={d.id}
            amne={m.subject}
            brodtext={d.content}
            svans={null}
            signatur={null}
            mottagare={m.from_email}
            redigerbar={h.granska}
            utanAmne
            textBeskrivning={ejSkickas ?? text({ sv: "Det som står här skickas till kunden när du godkänner.", en: "What is written here is sent to the customer when you approve." })}
            skriv={skriv}
            fot={h.granska ? fot : null}
            godkann={
              h.granska
                ? {
                    stangt: ejSkickas,
                    gor: async (_bekraftat, falt) => {
                      // Backenden skickar FÖRST: faller sändningen står utkastet kvar och felet sägs (SU-022).
                      await arendeAnrop(`/drafts/${encodeURIComponent(d.id)}/approve`, {
                        method: "POST",
                        body: JSON.stringify(godkannKropp(falt.text, d.content))
                      });
                      await efter();
                      setBesked({ text: text({ sv: "Svaret är skickat. Ärendet är besvarat och stängt i CRM:et.", en: "The reply is sent. The case is answered and closed in the CRM." }), fel: false });
                      return null;
                    }
                  }
                : undefined
            }
            avvisa={
              h.granska
                ? {
                    fraga: { sv: "Utkastet skickas aldrig, och ärendet står som Utkast avvisat.", en: "The draft is never sent, and the case shows as Draft rejected." },
                    gor: async (): Promise<Besked | null> => {
                      await arendeAnrop(`/drafts/${encodeURIComponent(d.id)}/reject`, { method: "POST", body: "{}" });
                      await efter();
                      setBesked({ text: text({ sv: "Utkastet är avvisat. Inget skickades.", en: "The draft is rejected. Nothing was sent." }), fel: false });
                      return null;
                    }
                  }
                : undefined
            }
            riktningar={
              h.granska
                ? {
                    val: RIKTNINGAR,
                    skribent: { sv: "Agenten", en: "The agent" },
                    gor: async (riktning, innehall) => {
                      try {
                        const s = await arendeAnrop<{ content?: string }>(`/drafts/${encodeURIComponent(d.id)}/omformulera`, {
                          method: "POST",
                          body: JSON.stringify({ lage: riktning, content: innehall })
                        });
                        return s?.content ?? innehall;
                      } catch (e) {
                        // Backendens text när den finns (429 när dygnsbudgeten är slut), annars SU-025:s.
                        throw e instanceof CrmFel ? e : new CrmFel({ sv: "Kunde inte skriva om utkastet.", en: "Could not rewrite the draft." }, 0, null);
                      }
                    }
                  }
                : undefined
            }
          />
        </section>
      ) : !lases && (m.status === "escalated" || m.status === "failed") ? (
        <p className="border-t border-ink/[0.08] pt-4 text-[0.875rem] text-ink2">
          {m.status === "failed"
            ? text({ sv: "Inget utkast: bearbetningen föll. Försök igen, eller svara kunden från er egen brevlåda och bocka av ärendet här.", en: "No draft: processing failed. Try again, or reply to the customer from your own mailbox and tick off the case here." })
            : text({ sv: "Inget utkast: agenten lämnade ärendet till en människa. Svara från er egen brevlåda, och bocka av ärendet här.", en: "No draft: the agent handed the case to a person. Reply from your own mailbox, and tick off the case here." })}
        </p>
      ) : null}

      {besvarat ? (
        <p className="inline-flex items-center gap-2 text-[0.8125rem] text-ink2">
          <Icon icon={CheckCircle2} size="sm" color="inherit" />
          {text({ sv: "Ärendet är besvarat och stängt i CRM:et.", en: "The case is answered and closed in the CRM." })}
        </p>
      ) : null}

      {/* SU-039: beslutsloggen, i ordning. */}
      {beslut.length ? (
        <div className="flex flex-col gap-3">
          <div>
            <Button
              size="sm"
              variant="ghost"
              label={text({ sv: `Beslutslogg ${beslut.length}`, en: `Decision log ${beslut.length}` })}
              icon={<Icon icon={logg ? ChevronUp : ChevronDown} size="sm" />}
              aria-expanded={logg}
              onClick={() => setLogg((x) => !x)}
            />
          </div>
          {logg ? (
            <ol className="crm-tidslinje" aria-label={text({ sv: "Beslutslogg, äldst först", en: "Decision log, oldest first" })}>
              {beslut.map((b, i) => {
                const detaljer = beslutsdetalj(b.detail);
                const ton = handelseTon(b.event);
                return (
                  <li key={`${b.event}-${i}`} className="crm-tidslinje-rad">
                    <span className="crm-tidslinje-ikon">
                      <Objektikon ikon={handelseIkon(b.event)} ton={ton === "fara" ? "ockra" : ton} storlek={24} />
                    </span>
                    <span className="flex min-w-0 flex-1 flex-col gap-0.5 pb-4">
                      <span className={ton === "fara" ? "text-[0.875rem] text-danger" : "text-[0.875rem] text-ink"}>{text(handelse(b.event))}</span>
                      {detaljer.length ? <span className="crm-tidslinje-text">{detaljer.join(" ")}</span> : null}
                      <span className="text-[0.8125rem] text-ink-muted">
                        <Timestamp timezoneID={TIDSZON} value={b.created_at} format="date_time" color="secondary" />
                      </span>
                    </span>
                  </li>
                );
              })}
            </ol>
          ) : null}
        </div>
      ) : null}

      <AlertDialog
        isOpen={taOver}
        onOpenChange={(o) => !o && arbetar !== "taover" && setTaOver(false)}
        title={text({ sv: "Ta över ärendet?", en: "Take over the case?" })}
        description={text({
          sv: "Utkastet avvisas och skickas aldrig. Du svarar kunden själv från er egen brevlåda, och ärendet står som Manuellt övertaget.",
          en: "The draft is rejected and never sent. You reply to the customer yourself from your own mailbox, and the case shows as Taken over manually."
        })}
        actionLabel={text({ sv: "Ta över", en: "Take over" })}
        cancelLabel={text({ sv: "Avbryt", en: "Cancel" })}
        isActionLoading={arbetar === "taover"}
        onAction={() => void taOverNu()}
      />
      <AlertDialog
        isOpen={dolj}
        onOpenChange={(o) => !o && arbetar !== "dolj" && setDolj(false)}
        title={text({ sv: "Dölja ärendet?", en: "Hide the case?" })}
        description={
          d?.status === "pending"
            ? text({
                sv: "Det väntande utkastet avvisas och skickas aldrig, och ärendet stängs. Mejlet hamnar i Dolda, och därifrån går det att flytta tillbaka till Ärenden.",
                en: "The pending draft is rejected and never sent, and the case is closed. The email moves to Hidden, and from there it can be moved back to Cases."
              })
            : text({
                sv: "Ärendet stängs och mejlet hamnar i Dolda. Därifrån går det att flytta tillbaka till Ärenden.",
                en: "The case is closed and the email moves to Hidden. From there it can be moved back to Cases."
              })
        }
        actionLabel={text({ sv: "Dölj", en: "Hide" })}
        cancelLabel={text({ sv: "Avbryt", en: "Cancel" })}
        isActionLoading={arbetar === "dolj"}
        onAction={() => void doljNu()}
      />
    </Tradpanel>
  );
}

/** Det som pågår i ärendets fot. `omkor`: Försök igen väntar på backenden. */
type Arbete = "hanterad" | "befordra" | "tillbaka" | "taover" | "dolj" | "omkor";

/** Händelsens ikon i loggen. */
function handelseIkon(event: string) {
  switch (event) {
    case "received":
      return Inbox;
    case "approved_and_sent":
    case "auto_sent":
      return Send;
    case "draft_created":
      return PenLine;
    case "draft_omformulerad":
      return Sparkles;
    case "draft_rejected":
      return X;
    case "escalated":
    case "failed":
      return TriangleAlert;
    case "taken_over":
      return UserRound;
    case "befordrad":
    case "omklassning":
    case "klassning":
      return ArrowRightLeft;
    case "hanterad":
    case "ohanterad":
      return CheckCircle2;
    case "reprocessed":
      return RefreshCw;
    case "last_i_brevladan":
    case "besvarat_i_brevladan":
      return Mail;
    default:
      return Mail;
  }
}
