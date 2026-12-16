"use client";

import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import { ArrowRight, CalendarCheck, ChevronDown, ChevronUp, Mail, Phone, Plus, RefreshCw, Undo2 } from "lucide-react";
import { Badge } from "@astryxdesign/core/Badge";
import { Banner } from "@astryxdesign/core/Banner";
import { Button } from "@astryxdesign/core/Button";
import type { ISODateString } from "@astryxdesign/core/Calendar";
import { DateInput } from "@astryxdesign/core/DateInput";
import { DateTimeInput, type ISODateTimeString } from "@astryxdesign/core/DateTimeInput";
import { Dialog, DialogHeader } from "@astryxdesign/core/Dialog";
import { EmptyState } from "@astryxdesign/core/EmptyState";
import { Icon } from "@astryxdesign/core/Icon";
import { Layout, LayoutContent, LayoutFooter } from "@astryxdesign/core/Layout";
import { SegmentedControl, SegmentedControlItem } from "@astryxdesign/core/SegmentedControl";
import { Selector } from "@astryxdesign/core/Selector";
import { Skeleton } from "@astryxdesign/core/Skeleton";
import { HStack } from "@astryxdesign/core/Stack";
import { Text } from "@astryxdesign/core/Text";
import { TextArea } from "@astryxdesign/core/TextArea";
import { Timestamp } from "@astryxdesign/core/Timestamp";
import { Lankpiller, Objektikon, Prick, useSkrivratt } from "@/components/crm/app/kit";
import { Kravlankar, useKravlank } from "@/components/crm/app/Kravlankar";
import { unikaKravlankar } from "@/lib/crm/beredskap";
import { Felruta } from "@/components/crm/app/Sida";
import { Meddelande, TIDSZON, Tradhuvud, Tradpanel, Tradtom } from "@/components/crm/app/Tradvy";
import { Mejlsvans, Utkastredigerare } from "@/components/crm/app/iris/Utkastredigerare";
import { Utkastforslag } from "@/components/crm/app/iris/Utkastforslag";
import { CrmFel } from "@/lib/crm/api";
import { meddelaLeadsUppdaterade } from "@/lib/crm/iris/anrop";
import {
  ATERKONTAKT_ONSKEMAL,
  GICK_UT,
  MED_DATUM,
  STEG,
  STEG_ETIKETT,
  STEGTON,
  handelseText,
  konversationsanrop,
  meddelaNotiser,
  tradnamn,
  type Steg,
  type Trad
} from "@/lib/crm/iris/konversation";
import { SAMTALSUTFALL } from "@/lib/crm/iris/lead";
import { delaMejl } from "@/lib/crm/iris/mejl";
import { overlamnadUtanUtkast } from "@/lib/crm/iris/svarsutkast";
import type { Besked } from "@/lib/crm/iris/utkast";
import { annanAvsandare, delaCitat, mottagareVid } from "@/lib/leads/konversation";
import { MOTES_FORM, MOTES_LAGE, TID_FORHANDLAS, moteTid, type Mote } from "@/lib/leads/mote";
import { useLocale, type Localized } from "@/lib/i18n";

/** Avsändaren när tråden ändrat något: listan hämtar om, tråden har redan läst om. */
export const TRADENS_KALLA = "crm-iris-konversation";
/** Medan Iris skriver läses tråden om så här ofta, som i dagens Leads (LU-017). */
const POLL_MS = 3000;

const feltext = (e: unknown): Localized => (e instanceof CrmFel ? e.text : { sv: "Något gick fel. Försök igen.", en: "Something went wrong. Try again." });
const datum = (v: string | null | undefined): ISODateString | undefined => (v && /^\d{4}-\d{2}-\d{2}/.test(v) ? (v.slice(0, 10) as ISODateString) : undefined);

type Post =
  | { slag: "mejl"; tid: string; m: Trad["meddelanden"][number] }
  | { slag: "extern"; tid: string; e: Trad["externa"][number] }
  | { slag: "samtal"; tid: string; s: Trad["samtal"][number] }
  | { slag: "mote"; tid: string; mote: Mote };

/** Etiketten "Tid förhandlas" (planen 2026-12-04, del E): ett läge systemet visar, inget steg att välja. */
export function TidForhandlas() {
  const { text } = useLocale();
  return <Badge variant="yellow" label={text(TID_FORHANDLAS)} icon={<Prick ton="ockra" />} />;
}

/** Mötet som kort i tråden (del E steg 13): tid, form och läge. Läget sätts av koden eller en människa, aldrig här. */
function Motekort({ mote }: Readonly<{ mote: Mote }>) {
  const { text, locale } = useLocale();
  const tid = moteTid(mote, locale === "en" ? "en" : "sv");
  return (
    <div className="flex items-start gap-3 px-1 py-1">
      <Objektikon ikon={CalendarCheck} ton="mossa" storlek={24} />
      <p className="min-w-0 flex-1 text-[0.875rem] text-ink">
        <span className="font-semibold">{text({ sv: "Möte", en: "Meeting" })}:</span>{" "}
        {tid ?? text({ sv: "ingen tid än", en: "no time yet" })}
        <span className="text-ink-muted">
          {" · "}
          {text(MOTES_FORM[mote.form] ?? MOTES_FORM.oklar)}
          {" · "}
          {text(MOTES_LAGE[mote.lage] ?? { sv: mote.lage, en: mote.lage })}
          {mote.deltagare_namn ? ` · ${mote.deltagare_namn}` : ""}
        </span>
      </p>
    </div>
  );
}

/** Stegets etikett: prick och namn, med datumet för Återkom och återkontakten efter ett nej (LU-001, LU-004). */
export function Stegetikett({ steg, datum: d, mote }: Readonly<{ steg: Steg; datum?: string | null; mote?: Mote | null }>) {
  const { text, locale } = useLocale();
  const ton = STEGTON[steg];
  const dag = d ? new Date(`${d.slice(0, 10)}T12:00:00`).toLocaleDateString(locale === "sv" ? "sv-SE" : "en-GB", { day: "numeric", month: "short" }) : null;
  const namn = text(STEG_ETIKETT[steg]);
  // Möte bokat med tid (del E steg 13): tiden står på etiketten i listan.
  const motestid = steg === "mote" && mote && !mote.tid_forhandlas ? moteTid(mote, locale === "en" ? "en" : "sv") : null;
  const label =
    motestid
      ? text({ sv: `${namn} ${motestid}`, en: `${namn} ${motestid}` })
      : dag && steg === "aterkom"
      ? text({ sv: `${namn} ${dag}`, en: `${namn} ${dag}` })
      : dag && steg === "ej_intresserad"
        ? text({ sv: `${namn}, återkontakt ${dag}`, en: `${namn}, recontact ${dag}` })
        : namn;
  return <Badge variant={ton.badge} label={label} icon={<Prick ton={ton.prick} />} />;
}

/**
 * En konversation (LU-005 till LU-021): huvudet med kontakten och steget, hela
 * tråden i tidsordning, händelseloggen och svarsrutan sist, där utkastet
 * granskas i utkastredigeraren (steg 4.3). Besluten står i trådens fot.
 *
 * Beteendet följer dagens `components/leads/KonversationsTrad.tsx`; formen är
 * tråd- och inkorgsvyns (Tradvy.tsx).
 */
export function Konversation({
  id,
  bas,
  tillbaka,
  andrad,
  fokusera = false
}: Readonly<{
  id: string;
  bas: string;
  tillbaka: (() => void) | null;
  andrad: () => void;
  /** Fokus till trådens rubrik när den hämtats: på telefon, och när raden valdes med tangentbordet. */
  fokusera?: boolean;
}>) {
  const { text, locale } = useLocale();
  // Konversationernas ändpunkter har inget testläge (kropparna tar inget is_test, och Kassera,
  // Återställ och Läst saknar kropp): allt skrivande här ändrar kundens riktiga tråd. Under ett
  // kundbesök är det därför stängt, med förklaringen vid knapparna, och läsrollen skriver inget.
  const skriv = useSkrivratt();
  const [trad, setTrad] = useState<Trad | null>(null);
  const [fel, setFel] = useState<unknown>(null);
  const [besked, setBesked] = useState<Besked | null>(null);
  // Kravet bakom ett stoppat svar (mejlvalet, företagsnamnet) blir en länk till fältet, eller beskedet att en admin behöver välja.
  const kravlankFor = useKravlank(bas);
  const [fot, setFot] = useState<HTMLElement | null>(null);
  const [extern, setExtern] = useState(false);
  const [logg, setLogg] = useState(false);
  // Snabbvalen i tråden (Markera Möte bokat, Låt Iris skriva en återkontakt) medan anropet pågår.
  const [snabb, setSnabb] = useState<"mote" | "aterkontakt" | null>(null);
  const fokuseraRef = useRef(fokusera);
  fokuseraRef.current = fokusera;
  const nr = useRef(0);
  const andradRef = useRef(andrad);
  andradRef.current = andrad;

  const hamta = useCallback(async () => {
    const mitt = ++nr.current;
    try {
      const t = await konversationsanrop.trad(id);
      if (mitt !== nr.current) return;
      setTrad(t);
      setFel(null);
    } catch (e) {
      if (mitt === nr.current) setFel(e);
    }
  }, [id]);

  useEffect(() => {
    setTrad(null);
    setFel(null);
    setBesked(null);
    setLogg(false);
    setSnabb(null);
    void hamta();
    // Att öppna tråden är att läsa dess notiser (LU-006). Ett fel här visas inte. Läst ändrar
    // kundens riktiga läge: inte under ett kundbesök och inte i läsrollen.
    if (skriv.far) {
      void konversationsanrop
        .last(id)
        .then(() => {
          meddelaNotiser();
          andradRef.current();
        })
        .catch(() => undefined);
    }
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [id]);

  // Iris skriver: tråden läses om tills loggen säger att det är klart. Läget är backendens och står kvar efter en omladdning.
  const pagar = trad?.generering.pagar ?? false;
  useEffect(() => {
    if (!pagar) return;
    const t = window.setInterval(() => {
      if (document.visibilityState === "visible") void hamta();
    }, POLL_MS);
    return () => window.clearInterval(t);
  }, [pagar, hamta]);

  /** Efter en ändring: tråden läses om, listan och resten av Leads får veta. */
  const efter = useCallback(async () => {
    await hamta();
    andradRef.current();
    meddelaLeadsUppdaterade(TRADENS_KALLA);
  }, [hamta]);

  const poster = useMemo<Post[]>(() => {
    if (!trad) return [];
    const ut: Post[] = [
      ...trad.meddelanden.filter((m) => m.typ !== "utkast").map((m) => ({ slag: "mejl" as const, tid: m.tid ?? "", m })),
      ...trad.externa.map((e) => ({ slag: "extern" as const, tid: e.tid, e })),
      ...trad.samtal.map((s) => ({ slag: "samtal" as const, tid: s.tid, s }))
    ];
    // Mötet står där det senast ändrades i loggen (förslag, bekräftelse, ombokning), annars sist.
    if (trad.mote) {
      const senast = [...trad.handelser].reverse().find((h) => h.typ === "mote" || h.typ === "mote_forslag" || h.typ === "mote_andrat");
      ut.push({ slag: "mote", tid: senast?.tid ?? new Date().toISOString(), mote: trad.mote });
    }
    return ut.sort((a, b) => new Date(a.tid).getTime() - new Date(b.tid).getTime());
  }, [trad]);

  // En öppnad tråd visar det senaste i tråden, med svarsrutan under: äldre mejl står ovanför och nås genom att rulla upp.
  const flode = useRef<HTMLOListElement>(null);
  const visadTrad = useRef<string | null>(null);
  const rubrikId = `trad-${id}`;
  useEffect(() => {
    if (!trad || visadTrad.current === id) return;
    visadTrad.current = id;
    const sista = flode.current?.lastElementChild as HTMLElement | null;
    if (sista && flode.current && flode.current.childElementCount > 1) sista.scrollIntoView({ block: "start" });
    // Den som öppnade tråden med tangentbordet, eller på telefon där tråden ersätter listan, står i trådens rubrik.
    if (fokuseraRef.current) document.getElementById(rubrikId)?.focus({ preventScroll: true });
  }, [trad, id, rubrikId]);

  const tillbakaKnapp = tillbaka ? { etikett: text({ sv: "Alla konversationer", en: "All conversations" }), gor: tillbaka } : null;

  if (!trad) {
    if (fel) {
      return (
        <Tradtom>
          <div className="w-full max-w-[520px]">
            {tillbaka ? (
              <div className="mb-3">
                <Button variant="ghost" size="sm" label={text({ sv: "Alla konversationer", en: "All conversations" })} onClick={tillbaka} />
              </div>
            ) : null}
            <Felruta fel={fel} igen={<Button size="sm" label={text({ sv: "Försök igen", en: "Try again" })} onClick={() => void hamta()} />} />
          </div>
        </Tradtom>
      );
    }
    return (
      <Tradtom>
        <div role="status" aria-busy="true" aria-label={text({ sv: "Hämtar konversationen", en: "Loading the conversation" })} className="flex w-full max-w-[560px] flex-col gap-4 self-start pt-4">
          <span className="flex items-center gap-3">
            <Skeleton width={40} height={40} radius={2} />
            <Skeleton width="40%" height={14} radius="rounded" />
          </span>
          {[0, 1, 2].map((i) => (
            <Skeleton key={i} width="100%" height={96} radius={3} index={i} />
          ))}
        </div>
      </Tradtom>
    );
  }

  const t = trad.trad;
  const bolag = tradnamn(t, text({ sv: "bolaget", en: "the company" }));
  const harSvar = trad.meddelanden.some((m) => m.typ === "svar");
  const utkast = trad.utkast;
  // Godkänt men inte skickat än: köposten väntar på sändfönstret (LU-015, utfallet requeued). Läget är backendens och står kvar efter en omladdning.
  const koad = utkast?.ko_status === "queued";
  // Kontakta inte: uppgifterna visas men går inte att klicka, som i leadets panel.
  const kontaktasInte = t.steg === "kontakta_inte";

  async function skrivNytt(instruktion: string | null): Promise<Besked | null> {
    await konversationsanrop.generera(id, instruktion);
    await efter();
    return null;
  }

  const huvud = (
    <Tradhuvud
      rubrikId={rubrikId}
      namn={bolag}
      tillbaka={tillbakaKnapp}
      under={
        <>
          {t.contact_name ? (
            <span className="text-[0.8125rem] text-ink2">
              {t.contact_name}
              {t.contact_role ? <span className="text-ink-muted">, {t.contact_role}</span> : null}
            </span>
          ) : null}
          {t.contact_email || t.contact_phone ? (
            <span className="flex flex-wrap items-center gap-1.5">
              {t.contact_email ? <Lankpiller slag="epost" varde={t.contact_email} passiv={kontaktasInte} /> : null}
              {t.contact_phone ? <Lankpiller slag="telefon" varde={t.contact_phone} passiv={kontaktasInte} /> : null}
            </span>
          ) : null}
          {trad.mote?.tid_forhandlas ? <TidForhandlas /> : null}
        </>
      }
      atgarder={<StegVal key={`${t.steg}-${t.aterkom_datum ?? ""}`} trad={trad} skriv={skriv} efter={efter} visa={setBesked} />}
    />
  );

  return (
    <Tradpanel
      rubrikId={rubrikId}
      huvud={huvud}
      fot={
        <div className="flex flex-col">
          {/* Trådens utfall (steg, återställning, utskick) sägs upp i foten, i en region som finns hela tiden: den syns var i tråden man än står. */}
          <div role="status" aria-live="polite">
            {besked ? (
              <div className="mb-3">
              <Banner
                status={besked.fel ? "error" : "success"}
                container="card"
                title={besked.text}
                description={
                  besked.orsaker?.length || besked.lankar?.length ? (
                    <>
                      {besked.orsaker?.length ? besked.orsaker.join(" ") : null}
                      <Kravlankar lankar={besked.lankar} />
                    </>
                  ) : undefined
                }
                endContent={<Button size="sm" variant="ghost" label={text({ sv: "Stäng", en: "Close" })} onClick={() => setBesked(null)} />}
              />
              </div>
            ) : null}
          </div>
          {koad && !pagar ? (
            <p className="mb-3 inline-flex items-center gap-2 text-[0.875rem] text-ink2">
              <Prick ton="ockra" />
              {text({ sv: "Godkänt, skickas när sändfönstret öppnar.", en: "Approved, sends when the sending window opens." })}
            </p>
          ) : null}
        <HStack gap={2} vAlign="end" justify="between" wrap="wrap">
          {/* Besluten och utfallet för utkastet: redigeraren ritar dem här (prop fot), som i utkastets panel. */}
          {utkast && !pagar ? <div ref={setFot} className="min-w-0 flex-1 basis-full sm:basis-0" /> : null}
          <Button label={text({ sv: "Öppna leadet", en: "Open the lead" })} variant="ghost" icon={<Icon icon={ArrowRight} size="sm" />} href={`${bas}/leads/alla?lead=${encodeURIComponent(t.prospect_id)}`} />
        </HStack>
        </div>
      }
    >
      <ol ref={flode} className="flex flex-col gap-3 [&>li]:scroll-mt-4" aria-label={text({ sv: "Konversationen, äldst först", en: "The conversation, oldest first" })}>
        {poster.map((p) => (
          <li key={p.slag === "mejl" ? p.m.id : p.slag === "extern" ? p.e.nyckel : p.slag === "mote" ? `mote-${p.mote.id}` : p.s.id}>
            {p.slag === "mote" ? (
              <Motekort mote={p.mote} />
            ) : p.slag === "mejl" ? (
              p.m.typ === "kasserat" ? (
                <Kasserat m={p.m} id={id} skriv={skriv} efter={efter} />
              ) : p.m.typ === "svar" ? (
                <Svar body={p.m.body} tid={p.m.tid} bolag={bolag} person={annanAvsandare(p.m, t.contact_email)} epost={p.m.avsandare_epost ?? null} />
              ) : (
                <Skickat m={p.m} till={mottagareVid(p.m.tid, trad.handelser, t.contact_email)} signatur={trad.signatur ?? null} />
              )
            ) : p.slag === "extern" ? (
              <Meddelande
                slag="utanfor"
                avsandare={
                  <>
                    {p.e.riktning === "outbound" ? text({ sv: "Skickat utanför Snajp", en: "Sent outside Snajp" }) : text({ sv: "Mottaget utanför Snajp", en: "Received outside Snajp" })}
                    {p.e.avsandare ? <span className="font-normal text-ink-muted"> · {p.e.avsandare}</span> : null}
                  </>
                }
                tid={p.e.tid_ur_citat || p.e.kalla === "manuell" ? p.e.tid : null}
                tidText={text({ sv: "tid okänd", en: "time unknown" })}
                under={
                  <>
                    <span className="text-ink-muted">{p.e.kalla === "citat" ? text({ sv: "Hittat i citatet i ett svar", en: "Found in the quote of a reply" }) : text({ sv: "Inlagt för hand", en: "Added by hand" })}</span>
                    {p.e.amne ? <span>{p.e.amne}</span> : null}
                  </>
                }
              >
                <p className="whitespace-pre-wrap break-words text-[0.9375rem] leading-7 text-ink">{p.e.text}</p>
              </Meddelande>
            ) : (
              <div className="flex items-start gap-3 px-1 py-1">
                <Objektikon ikon={Phone} ton="mineral" storlek={24} />
                <p className="min-w-0 flex-1 text-[0.875rem] text-ink">
                  <span className="font-semibold">{text({ sv: "Samtal", en: "Call" })}:</span> {SAMTALSUTFALL[p.s.utfall] ? text(SAMTALSUTFALL[p.s.utfall]) : p.s.utfall}
                  {p.s.anteckning ? <span className="text-ink-muted"> · {p.s.anteckning}</span> : null}
                </p>
                <Timestamp timezoneID={TIDSZON} value={p.s.tid} format="date_time" color="secondary" />
              </div>
            )}
          </li>
        ))}
      </ol>

      {/* LU-019: ett förslag, aldrig ett stegbyte. Står efter tråden, där den öppnade tråden visar det senaste. */}
      {trad.forslag_mote ? (
        <Banner
          status="warning"
          container="card"
          title={text({ sv: "Ett mejl i tråden säger att en inbjudan har skickats. Är mötet bokat?", en: "An email in the thread says an invitation was sent. Is the meeting booked?" })}
          endContent={
            <Button
              size="sm"
              variant="secondary"
              label={text({ sv: "Markera Möte bokat", en: "Mark Meeting booked" })}
              isLoading={snabb === "mote"}
              isDisabled={!skriv.far || snabb != null}
              tooltip={skriv.skal ?? undefined}
              onClick={() => {
                setSnabb("mote");
                void konversationsanrop
                  .steg(id, "mote", null)
                  .then(() => efter())
                  .then(() => setBesked({ text: text({ sv: "Steget är Möte bokat.", en: "The stage is Meeting booked." }), fel: false }))
                  .catch((e) => setBesked({ text: text(feltext(e)), fel: true }))
                  .finally(() => setSnabb(null));
              }}
            />
          }
        />
      ) : null}

      {/* LU-020: datumet för återkontakt har passerat. Inget skrivs eller skickas av sig självt. */}
      {trad.aterkom_forfallet && !utkast && !pagar ? (
        <Banner
          status="warning"
          container="card"
          title={text({ sv: "Dags att höra av sig igen. Datumet för återkontakt har passerat.", en: "Time to get back in touch. The recontact date has passed." })}
          endContent={
            harSvar ? (
              <Button
                size="sm"
                variant="secondary"
                label={text({ sv: "Låt Iris skriva en återkontakt", en: "Let Iris draft a recontact" })}
                isLoading={snabb === "aterkontakt"}
                isDisabled={!skriv.far || snabb != null}
                tooltip={skriv.skal ?? undefined}
                onClick={() => {
                  setSnabb("aterkontakt");
                  void skrivNytt(text(ATERKONTAKT_ONSKEMAL))
                    .catch((e) => setBesked({ text: text(feltext(e)), fel: true }))
                    .finally(() => setSnabb(null));
                }}
              />
            ) : undefined
          }
        />
      ) : null}

      <div className="flex flex-wrap items-center gap-2">
        <Button
          size="sm"
          variant="ghost"
          label={text({ sv: "Lägg in ett mejl skickat utanför Snajp", en: "Add an email sent outside Snajp" })}
          icon={<Icon icon={Plus} size="sm" />}
          isDisabled={!skriv.far}
          tooltip={skriv.skal ?? undefined}
          onClick={() => setExtern(true)}
        />
        {trad.handelser.length ? (
          <Button
            size="sm"
            variant="ghost"
            label={text({ sv: `Händelselogg ${trad.handelser.length}`, en: `Event log ${trad.handelser.length}` })}
            icon={<Icon icon={logg ? ChevronUp : ChevronDown} size="sm" />}
            aria-expanded={logg}
            onClick={() => setLogg((v) => !v)}
          />
        ) : null}
      </div>

      {/* LU-021: händelseloggen, nyast först. */}
      {logg ? (
        <ul className="crm-kallkort flex flex-col rounded-[16px] px-4 py-2" aria-label={text({ sv: "Händelselogg, nyast först", en: "Event log, newest first" })}>
          {[...trad.handelser].reverse().map((h) => (
            <li key={h.id} className="flex flex-wrap items-baseline justify-between gap-x-4 gap-y-0.5 border-b border-ink/[0.07] py-2 text-[0.8125rem] last:border-b-0">
              <span className="inline-flex min-w-0 items-center gap-2 text-ink">
                {h.olast ? (
                  <>
                    <Prick ton="ockra" />
                    <span className="sr-only">{text({ sv: "Oläst: ", en: "Unread: " })}</span>
                  </>
                ) : null}
                <span>
                  {handelseText(h, text, locale === "en" ? "en" : "sv")}
                  <span className="text-ink-muted"> · {h.kalla === "manuell" ? text({ sv: "människa", en: "person" }) : "Iris"}</span>
                </span>
              </span>
              <Timestamp timezoneID={TIDSZON} value={h.tid} format="date_time" color="secondary" />
            </li>
          ))}
        </ul>
      ) : null}

      {/* Svarsrutan sist i tråden (LU-013 till LU-018). */}
      <section aria-labelledby={`${rubrikId}-utkast`} className="flex flex-col gap-3 border-t border-ink/[0.08] pt-4">
        <div className="flex flex-wrap items-baseline justify-between gap-x-4 gap-y-1">
          <h3 id={`${rubrikId}-utkast`} className="font-sans text-[0.9375rem] font-semibold tracking-normal text-ink">
            {text({ sv: "Svarsutkast", en: "Reply draft" })}
          </h3>
          {utkast?.tid ? (
            <span className="text-[0.8125rem] text-ink-muted">
              {text({ sv: "Skrivet ", en: "Written " })}
              <Timestamp timezoneID={TIDSZON} value={utkast.tid} format="relative" />
            </span>
          ) : null}
        </div>
        {/* Förloppet och utfallet för Skriv om sägs i en region som finns hela tiden och bara byter text
            (LU-017). Med ett utkast i rutan säger redigeraren själv att Iris skriver. */}
        <div role="status" aria-live="polite" className="flex flex-col gap-3 empty:-mt-3">
          {trad.generering.fel && !pagar ? <Banner status="error" container="card" title={trad.generering.fel} /> : null}
          {pagar && !utkast ? (
            <div className="crm-kallkort flex flex-col gap-3 rounded-[16px] p-4">
              <span className="inline-flex items-center gap-2 text-[0.875rem] text-ink2">
                <Prick ton="ockra" pulserar />
                {text({ sv: "Iris skriver ett nytt utkast. Det brukar ta under en minut, och du kan lämna sidan under tiden.", en: "Iris is writing a new draft. It usually takes under a minute, and you can leave the page meanwhile." })}
              </span>
              <Skeleton width="100%" height={10} radius="rounded" />
              <Skeleton width="80%" height={10} radius="rounded" />
            </div>
          ) : null}
        </div>
        {utkast ? (
          <Utkastredigerare
            key={utkast.message_id}
            nyckel={utkast.message_id}
            amne={utkast.subject}
            brodtext={utkast.brodtext}
            svans={utkast.svans}
            signatur={trad.signatur ?? null}
            mottagare={t.svarsadress || t.contact_email}
            redigerbar
            skrivs={pagar}
            handlingar={utkast.handlingar}
            verktyg={koad ? undefined : (v) => <Utkastforslag tradId={id} utkast={utkast} verktyg={v} efter={efter} />}
            spara={async (a, b) => {
              await konversationsanrop.sparaUtkast(id, a, b);
              await efter();
            }}
            godkann={{
              stangt: koad ? text({ sv: "Utkastet är redan godkänt och skickas när sändfönstret öppnar.", en: "The draft is already approved and sends when the sending window opens." }) : null,
              gor: async (bekraftat) => {
                // Utfallet står i trådens region: utkastet lämnar rutan när det gått ut.
                const s = await konversationsanrop.skicka(id, bekraftat);
                await efter();
                // Backenden har redan satt skälet i beskedet ("besked: skäl") för de flesta utfall: det sägs en gång.
                const skal = s.skal && !s.besked.includes(s.skal) ? [s.skal] : undefined;
                setBesked({ text: s.besked, fel: !GICK_UT.has(s.utfall), orsaker: skal, lankar: unikaKravlankar([kravlankFor(s.krav)]) });
                return null;
              }
            }}
            avvisa={{
              etikett: text({ sv: "Kassera", en: "Discard" }),
              titel: text({ sv: "Kassera utkastet?", en: "Discard the draft?" }),
              fraga: { sv: "Det står kvar i tråden och går att återställa.", en: "It stays in the thread and can be restored." },
              gor: async () => {
                await konversationsanrop.kassera(id);
                await efter();
                setBesked({ text: text({ sv: "Utkastet är kasserat. Det står kvar i tråden och går att återställa.", en: "The draft is discarded. It stays in the thread and can be restored." }), fel: false });
                return null;
              }
            }}
            skrivOm={{ onskemal: true, struktur: false, gor: (onskemal) => skrivNytt(onskemal) }}
            skriv={skriv}
            fot={fot}
          />
        ) : pagar ? null : (
          <IngetUtkast harSvar={harSvar} skal={overlamnadUtanUtkast(trad)} skriv={skriv} skrivNytt={skrivNytt} />
        )}
      </section>

      <ExternDialog oppen={extern} stang={() => setExtern(false)} id={id} efter={efter} visa={setBesked} />
    </Tradpanel>
  );
}

/** Deras svar: det de skrev, och citatet hopfällt (LU-008). Har någon annan än kontakten svarat
 *  står personens namn först och adressen under (fel 4, migration 175). */
function Svar({ body, tid, bolag, person, epost }: Readonly<{ body: string; tid: string | null; bolag: string; person: string | null; epost: string | null }>) {
  const { text } = useLocale();
  const [visa, setVisa] = useState(false);
  const [svar, citat] = delaCitat(body);
  return (
    <Meddelande
      slag="in"
      avsandare={person ? text({ sv: `Svar från ${person}, ${bolag}`, en: `Reply from ${person}, ${bolag}` }) : text({ sv: `Svar från ${bolag}`, en: `Reply from ${bolag}` })}
      tid={tid}
      under={person && epost && person !== epost ? <span>{epost}</span> : undefined}
    >
      <p className="whitespace-pre-wrap break-words text-[0.9375rem] leading-7 text-ink">{svar || text({ sv: "Svaret har ingen text.", en: "The reply has no text." })}</p>
      {citat ? (
        <>
          <div>
            <Button size="sm" variant="ghost" label={visa ? text({ sv: "Dölj citerad text", en: "Hide quoted text" }) : text({ sv: "Visa citerad text", en: "Show quoted text" })} aria-expanded={visa} onClick={() => setVisa((v) => !v)} />
          </div>
          {visa ? <p className="whitespace-pre-wrap break-words border-l-2 border-ink/15 pl-3 text-[0.8125rem] leading-6 text-ink-muted">{citat}</p> : null}
        </>
      ) : null}
    </Meddelande>
  );
}

/** Vårt mejl: brödtexten, och signaturen och foten hopfällda (de står likadant under varje mejl). */
function Skickat({ m, till, signatur }: Readonly<{ m: Trad["meddelanden"][number]; till: string | null; signatur: Trad["signatur"] | null }>) {
  const { text } = useLocale();
  const [visa, setVisa] = useState(false);
  const [brod, svans] = delaMejl(m.body, signatur ?? null);
  return (
    <Meddelande
      slag="ut"
      avsandare={till ? text({ sv: `Vårt mejl till ${till}`, en: `Our email to ${till}` }) : text({ sv: "Vårt mejl", en: "Our email" })}
      tid={m.tid}
      under={m.subject ? <span>{m.subject}</span> : undefined}
    >
      <p className="whitespace-pre-wrap break-words text-[0.9375rem] leading-7 text-ink">{brod}</p>
      {svans ? (
        <>
          <div>
            <Button size="sm" variant="ghost" label={visa ? text({ sv: "Dölj signatur och fot", en: "Hide signature and footer" }) : text({ sv: "Visa signatur och fot", en: "Show signature and footer" })} aria-expanded={visa} onClick={() => setVisa((v) => !v)} />
          </div>
          {visa ? <Mejlsvans signatur={signatur ?? null} svans={svans} /> : null}
        </>
      ) : null}
    </Meddelande>
  );
}

/** Ett kasserat utkast: synligt, hopfällt och möjligt att återställa (LU-012). */
function Kasserat({ m, id, skriv, efter }: Readonly<{ m: Trad["meddelanden"][number]; id: string; skriv: { far: boolean; skal: string | null }; efter: () => Promise<void> }>) {
  const { text } = useLocale();
  const [visa, setVisa] = useState(false);
  const [arbetar, setArbetar] = useState(false);
  const [fel, setFel] = useState<string | null>(null);
  return (
    <article className="flex flex-col gap-2 rounded-[16px] border border-dashed border-ink/20 px-4 py-3">
      <div className="flex flex-wrap items-baseline justify-between gap-x-4 gap-y-0.5">
        <span className="min-w-0 break-words text-[0.875rem] text-ink-muted">
          <span className="font-semibold text-ink">{text({ sv: "Kasserat utkast", en: "Discarded draft" })}</span>
          {m.subject ? ` · ${m.subject}` : ""}
        </span>
        <Timestamp timezoneID={TIDSZON} value={m.kasserad_at ?? m.tid ?? ""} format="date_time" color="secondary" />
      </div>
      {visa ? <p className="whitespace-pre-wrap break-words text-[0.875rem] leading-6 text-ink-muted">{m.body}</p> : null}
      <div className="flex flex-wrap items-center gap-2">
        <Button size="sm" variant="ghost" label={visa ? text({ sv: "Dölj texten", en: "Hide the text" }) : text({ sv: "Visa texten", en: "Show the text" })} aria-expanded={visa} onClick={() => setVisa((v) => !v)} />
        <Button
          size="sm"
          variant="secondary"
          label={text({ sv: "Återställ", en: "Restore" })}
          icon={<Icon icon={Undo2} size="sm" />}
          isLoading={arbetar}
          isDisabled={!skriv.far}
          tooltip={skriv.skal ?? text({ sv: "Utkastet blir det som väntar på granskning. Ett väntande utkast kasseras.", en: "The draft becomes the one awaiting review. A waiting draft is discarded." })}
          onClick={async () => {
            setArbetar(true);
            setFel(null);
            try {
              await konversationsanrop.aterstall(id, m.id);
              await efter();
            } catch (e) {
              setFel(text(feltext(e)));
            } finally {
              setArbetar(false);
            }
          }}
        />
      </div>
      <div role="status">{fel ? <p className="text-[0.8125rem] text-danger">{fel}</p> : null}</div>
    </article>
  );
}

/** Inget utkast väntar (LU-018): svara från egen mejl, eller låt Iris skriva ett utkast på det senaste svaret. */
function IngetUtkast({ harSvar, skal, skriv, skrivNytt }: Readonly<{ harSvar: boolean; skal: Localized | null; skriv: { far: boolean; skal: string | null }; skrivNytt: (i: string | null) => Promise<Besked | null> }>) {
  const { text } = useLocale();
  const [oppen, setOppen] = useState(false);
  const [onskemal, setOnskemal] = useState("");
  const [arbetar, setArbetar] = useState(false);
  const [fel, setFel] = useState<string | null>(null);
  return (
    <div className="flex flex-col gap-3">
      <EmptyState
        isCompact
        icon={<Icon icon={Mail} size="lg" color="secondary" />}
        title={skal ? text({ sv: "Det här svaret är ditt", en: "This reply is yours" }) : text({ sv: "Inget utkast väntar", en: "No draft is waiting" })}
        description={skal ? text(skal) : text({ sv: "Svara från din egen mejl, eller låt Iris skriva ett utkast på det senaste svaret.", en: "Reply from your own email, or let Iris draft a reply to the latest one." })}
        actions={
          harSvar && !oppen ? (
            <Button label={text({ sv: "Skriv ett nytt utkast", en: "Write a new draft" })} variant="secondary" icon={<Icon icon={RefreshCw} size="sm" />} isDisabled={!skriv.far} tooltip={skriv.skal ?? undefined} onClick={() => setOppen(true)} />
          ) : undefined
        }
      />
      {oppen ? (
        <div className="crm-skrivyta flex flex-col gap-3 rounded-[16px] p-4">
          <TextArea
            label={text({ sv: "Önskemål till Iris", en: "Request to Iris" })}
            isOptional
            placeholder={text({ sv: "Håll det kort och föreslå torsdag", en: "Keep it short and suggest Thursday" })}
            value={onskemal}
            onChange={setOnskemal}
            rows={2}
            maxLength={1000}
            width="100%"
          />
          <div role="status">{fel ? <p className="text-[0.8125rem] text-danger">{fel}</p> : null}</div>
          <HStack gap={2} justify="end">
            <Button size="sm" variant="ghost" label={text({ sv: "Avbryt", en: "Cancel" })} isDisabled={arbetar} onClick={() => setOppen(false)} />
            <Button
              size="sm"
              variant="primary"
              label={text({ sv: "Skriv nytt utkast", en: "Write a new draft" })}
              icon={<Icon icon={RefreshCw} size="sm" />}
              isLoading={arbetar}
              isDisabled={!skriv.far}
              tooltip={skriv.skal ?? undefined}
              onClick={async () => {
                setArbetar(true);
                setFel(null);
                try {
                  await skrivNytt(onskemal.trim() || null);
                  setOppen(false);
                } catch (e) {
                  setFel(text(feltext(e)));
                } finally {
                  setArbetar(false);
                }
              }}
            />
          </HStack>
        </div>
      ) : null}
    </div>
  );
}

/**
 * Steget i trådens huvud (LU-009): väljaren, datumet där steget tar ett, och
 * Spara steg när något ändrats. Återkom kräver ett datum; Ej intresserad får
 * Snajps om fältet lämnas tomt.
 */
function StegVal({
  trad,
  skriv,
  efter,
  visa
}: Readonly<{ trad: Trad; skriv: { far: boolean; skal: string | null }; efter: () => Promise<void>; visa: (b: Besked | null) => void }>) {
  const { text } = useLocale();
  const t = trad.trad;
  const [steg, setSteg] = useState<Steg>(t.steg);
  const [dag, setDag] = useState<string>(t.aterkom_datum?.slice(0, 10) ?? "");
  // Möte bokat för hand (del E steg 12): tiden är frivillig. Utan tid får mötet läget Utan tid.
  const [moteTidVal, setMoteTidVal] = useState<ISODateTimeString | undefined>(undefined);
  const [arbetar, setArbetar] = useState(false);
  const [fel, setFel] = useState<string | null>(null);
  const medDatum = MED_DATUM.has(steg);
  const andrat = steg !== t.steg || (medDatum && dag !== (t.aterkom_datum?.slice(0, 10) ?? ""));
  const saknarDatum = steg === "aterkom" && !dag;

  async function spara() {
    setArbetar(true);
    setFel(null);
    try {
      const svar = await konversationsanrop.steg(t.id, steg, medDatum ? dag || null : null, steg === "mote" ? (moteTidVal ?? null) : null);
      await efter();
      const namn = text(STEG_ETIKETT[steg]);
      visa({
        text: svar?.kasserat
          ? text({ sv: `Steget är ${namn}. Det väntande utkastet kasserades och går att återställa i tråden.`, en: `The stage is ${namn}. The waiting draft was discarded and can be restored in the thread.` })
          : text({ sv: `Steget är ${namn}.`, en: `The stage is ${namn}.` }),
        fel: false
      });
    } catch (e) {
      setFel(text(feltext(e)));
    } finally {
      setArbetar(false);
    }
  }

  return (
    <div className="flex flex-col items-start gap-1 sm:items-end">
      <div className="flex flex-wrap items-end gap-2">
        <div className="w-[176px]">
          <Selector
            label={text({ sv: "Steg", en: "Stage" })}
            value={steg}
            onChange={(v) => {
              if (!v) return;
              setSteg(v as Steg);
              setFel(null);
            }}
            options={STEG.map((s) => ({ value: s, label: text(STEG_ETIKETT[s]), icon: <Prick ton={STEGTON[s].prick} /> }))}
            isDisabled={!skriv.far || arbetar}
            disabledMessage={skriv.skal ?? undefined}
            width="100%"
          />
        </div>
        {medDatum ? (
          <div className="w-[176px]">
            <DateInput
              label={steg === "aterkom" ? text({ sv: "Återkom datum", en: "Follow-up date" }) : text({ sv: "Återkontakt", en: "Recontact" })}
              value={datum(dag)}
              onChange={(x) => setDag(x ?? "")}
              weekStartsOn="mon"
              format="date"
              hasClear={steg !== "aterkom"}
              isOptional={steg !== "aterkom"}
              isDisabled={!skriv.far || arbetar}
              width="100%"
              status={saknarDatum && andrat ? { type: "error", message: text({ sv: "Återkom kräver ett datum.", en: "Follow up later needs a date." }) } : undefined}
            />
          </div>
        ) : null}
        {steg === "mote" && andrat ? (
          <div className="w-[220px]">
            <DateTimeInput
              label={text({ sv: "Mötestid", en: "Meeting time" })}
              description={text({ sv: "Frivillig. Tiden är svensk tid.", en: "Optional. The time is Swedish time." })}
              value={moteTidVal}
              onChange={setMoteTidVal}
              hourFormat="24h"
              timeIncrement={15}
              isOptional
              isDisabled={!skriv.far || arbetar}
              width="100%"
            />
          </div>
        ) : null}
        {andrat ? <Button label={text({ sv: "Spara steg", en: "Save stage" })} variant="primary" isLoading={arbetar} isDisabled={!skriv.far || saknarDatum} tooltip={skriv.skal ?? undefined} onClick={() => void spara()} /> : null}
      </div>
      {steg === "ej_intresserad" && andrat && !dag ? (
        <Text type="supporting" color="secondary">
          {text({ sv: "Utan datum sätter Snajp en återkontakt efter kundens inställning, sex månader om inget annat valts.", en: "Without a date, Snajp sets a recontact from your setting, six months unless chosen otherwise." })}
        </Text>
      ) : null}
      <div role="status">{fel ? <p className="text-[0.8125rem] text-danger">{fel}</p> : null}</div>
    </div>
  );
}

/** Lägg in ett mejl skickat eller mottaget utanför Snajp (LU-011). Blir ingen rad i utskicken och räknas aldrig som ett utskick. */
function ExternDialog({
  oppen,
  stang,
  id,
  efter,
  visa
}: Readonly<{ oppen: boolean; stang: () => void; id: string; efter: () => Promise<void>; visa: (b: Besked | null) => void }>) {
  const { text } = useLocale();
  const [riktning, setRiktning] = useState<"outbound" | "inbound">("outbound");
  const [innehall, setInnehall] = useState("");
  const [nar, setNar] = useState<ISODateTimeString | undefined>(undefined);
  const [arbetar, setArbetar] = useState(false);
  const [fel, setFel] = useState<{ text?: string; allmant?: string }>({});

  useEffect(() => {
    if (oppen) {
      setRiktning("outbound");
      setInnehall("");
      setNar(undefined);
      setFel({});
    }
  }, [oppen]);

  async function lagg() {
    if (!innehall.trim()) {
      setFel({ text: text({ sv: "Skriv mejlets text.", en: "Write the email's text." }) });
      return;
    }
    setArbetar(true);
    setFel({});
    try {
      // Utan tidszon: backenden läser tiden som svensk tid (leads_konversationer.py, extern), som
      // fältet säger. Att räkna om i webbläsaren skulle ge fel tid för den som sitter i en annan zon.
      await konversationsanrop.extern(id, riktning, innehall.trim(), nar ?? null);
      await efter();
      visa({ text: text({ sv: "Mejlet är inlagt i tråden.", en: "The email is added to the thread." }), fel: false });
      stang();
    } catch (e) {
      const m = text(feltext(e));
      setFel(e instanceof CrmFel && e.status === 422 ? { text: m } : { allmant: m });
    } finally {
      setArbetar(false);
    }
  }

  return (
    <Dialog isOpen={oppen} onOpenChange={(o) => !o && !arbetar && stang()} purpose="form" width={520}>
      <Layout
        header={<DialogHeader title={text({ sv: "Lägg in ett mejl utanför Snajp", en: "Add an email from outside Snajp" })} onOpenChange={(o) => !o && !arbetar && stang()} />}
        content={
          <LayoutContent>
            <form
              id="extern-mejl"
              onSubmit={(e) => {
                e.preventDefault();
                void lagg();
              }}
              className="flex flex-col gap-4"
            >
              <div className="flex flex-col gap-1.5">
                <span className="text-[0.875rem] font-medium text-ink">{text({ sv: "Riktning", en: "Direction" })}</span>
                <SegmentedControl value={riktning} onChange={(v) => setRiktning(v as "outbound" | "inbound")} label={text({ sv: "Riktning", en: "Direction" })} size="md">
                  <SegmentedControlItem value="outbound" label={text({ sv: "Från oss", en: "From us" })} />
                  <SegmentedControlItem value="inbound" label={text({ sv: "Från dem", en: "From them" })} />
                </SegmentedControl>
              </div>
              <DateTimeInput
                label={text({ sv: "När", en: "When" })}
                description={text({ sv: "Tomt betyder nu. Tiden är svensk tid.", en: "Empty means now. The time is Swedish time." })}
                value={nar}
                onChange={setNar}
                hourFormat="24h"
                timeIncrement={15}
                isOptional
                width="100%"
              />
              <TextArea
                label={text({ sv: "Text", en: "Text" })}
                value={innehall}
                onChange={(v) => {
                  setInnehall(v);
                  if (fel.text) setFel((f) => ({ ...f, text: undefined }));
                }}
                rows={6}
                maxLength={8000}
                width="100%"
                status={fel.text ? { type: "error", message: fel.text } : undefined}
              />
              <Text type="supporting" color="secondary">
                {text({ sv: "Mejlet står i tråden men räknas aldrig som ett utskick.", en: "The email shows in the thread but never counts as a send." })}
              </Text>
              <div role="status">{fel.allmant ? <Banner status="error" container="card" title={fel.allmant} /> : null}</div>
            </form>
          </LayoutContent>
        }
        footer={
          <LayoutFooter>
            <HStack justify="end" gap={2}>
              <Button label={text({ sv: "Avbryt", en: "Cancel" })} variant="ghost" isDisabled={arbetar} onClick={stang} />
              <Button label={text({ sv: "Lägg in", en: "Add" })} variant="primary" type="submit" form="extern-mejl" isLoading={arbetar} />
            </HStack>
          </LayoutFooter>
        }
      />
    </Dialog>
  );
}
