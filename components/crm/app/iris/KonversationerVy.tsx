"use client";

import { useCallback, useDeferredValue, useEffect, useMemo, useRef, useState } from "react";
import { useSearchParams } from "next/navigation";
import { ArrowRight, CheckCircle2, Inbox, ListFilter, MailX, MessagesSquare, Paperclip, SearchX } from "lucide-react";
import { Badge } from "@astryxdesign/core/Badge";
import { Button } from "@astryxdesign/core/Button";
import { EmptyState } from "@astryxdesign/core/EmptyState";
import { HStack } from "@astryxdesign/core/Stack";
import { Icon } from "@astryxdesign/core/Icon";
import { Selector } from "@astryxdesign/core/Selector";
import { TextInput } from "@astryxdesign/core/TextInput";
import { Lankpiller, Prick, Vyval, useSkrivratt, useSmal } from "@/components/crm/app/kit";
import { Felruta, Sida } from "@/components/crm/app/Sida";
import { Flikrad } from "@/components/crm/app/Flikrad";
import { Meddelande, Tradhuvud, Tradlista, Tradpanel, Tradrad, Tradskelett, Tradtom, Tradvy, useEnspalt } from "@/components/crm/app/Tradvy";
import { Konversation, Stegetikett, TidForhandlas } from "@/components/crm/app/iris/Konversation";
import { CrmFel } from "@/lib/crm/api";
import { LEADS_UPPDATERADE } from "@/lib/crm/iris/anrop";
import {
  NOTISER_UPPDATERADE,
  STEGFILTER,
  konversationsanrop,
  passar,
  tradnamn,
  type Inkorgsmejl,
  type Konversationslista,
  type Konversationsvy,
  type Stegfilter
} from "@/lib/crm/iris/konversation";
import { delaCitat } from "@/lib/leads/konversation";
import { useLocale, type Localized } from "@/lib/i18n";

const VYNAMN: Record<Konversationsvy, Localized> = {
  att_gora: { sv: "Att göra", en: "To do" },
  alla: { sv: "Alla", en: "All" },
  inkommande: { sv: "Inkommande", en: "Incoming" }
};

/** Sökningen i inkorgen går till servern (q), som i dagens inkorg: så här länge efter sista tangenten. */
const SOK_MS = 300;

/** Sätter eller tar bort en parameter i adressen utan att ladda om (samma sätt som leadets panel, LR-008). */
function sattParam(nyckel: string, varde: string | null, ta_bort: string[] = []) {
  const q = new URLSearchParams(window.location.search);
  if (varde) q.set(nyckel, varde);
  else q.delete(nyckel);
  for (const k of ta_bort) q.delete(k);
  const s = q.toString();
  window.history.replaceState(window.history.state, "", `${window.location.pathname}${s ? `?${s}` : ""}`);
}

/** Bilagornas antal, med ental och flertal på båda språken. */
function Bilagor({ antal }: Readonly<{ antal: number }>) {
  const { text } = useLocale();
  return (
    <span className="inline-flex items-center gap-1 text-[0.75rem] text-ink-muted">
      <Icon icon={Paperclip} size="xsm" color="secondary" />
      {antal === 1 ? text({ sv: "1 bilaga", en: "1 attachment" }) : text({ sv: `${antal} bilagor`, en: `${antal} attachments` })}
    </span>
  );
}

/**
 * Iris konversationer (steg 4.6, `/dashboard/leads/konversationer`): bolagen som svarat,
 * i tråd- och inkorgsvyn (Tradvy.tsx). Listan till vänster, den öppna tråden till
 * höger och i adressen (`?trad=<id>`), så att notiserna, översikten och bolagets
 * historik kan länka hit och en omladdning landar rätt (LU-005).
 *
 * - **Att göra** och **Alla** (LU-001 till LU-004): konversationerna, senast aktiva
 *   först, hämtade hela och filtrerade här som i dagens Leads. Filtret Steg tar
 *   Utkast väntar och stegen, räknade inom den valda vyn, och visar bara val som
 *   har något (LU-002).
 * - **Inkommande** (LU-081): inkorgens mejl som klassningen lagt på leads, med
 *   vägen till konversationen när avsändaren har en (`?mejl=<id>`), avbockningen
 *   Markera som hanterat, Bara ohanterade och sökning i brödtexten på servern.
 *
 * Beteendet följer dagens `components/leads/Konversationer.tsx`, `IrisInkorg.tsx`
 * och inkorgen i `components/snajp/Dashboard.tsx` (leadsläget); formen är
 * verktygslådans och Twentys.
 */
export function KonversationerVy({ bas = "/dashboard" }: Readonly<{ bas?: string }>) {
  const { text, locale } = useLocale();
  const smal = useSmal();
  // Under lg står listan och tråden var för sig: tillbakaknappen och vyraden följer det.
  const enspalt = useEnspalt();
  const params = useSearchParams();
  const tal = useCallback((n: number) => n.toLocaleString(locale === "sv" ? "sv-SE" : "en-GB"), [locale]);

  // ---- Adressen styr den öppna tråden och det öppna mejlet -------------------------
  const adressensTrad = params?.get("trad") ?? null;
  const adressensMejl = params?.get("mejl") ?? null;
  const [trad, setTrad] = useState<string | null>(adressensTrad);
  const [mejl, setMejl] = useState<string | null>(adressensMejl);
  // `?vy=` och `?steg=` låter en länk öppna ett urval, till exempel översiktens Svar och Möten.
  const adressensVy = params?.get("vy") ?? null;
  const adressensSteg = params?.get("steg") ?? null;
  const [vy, setVyState] = useState<Konversationsvy>(
    adressensMejl ? "inkommande" : adressensVy === "alla" || adressensVy === "inkommande" ? adressensVy : "att_gora",
  );
  const valdVy = useRef(Boolean(adressensTrad || adressensMejl || adressensVy));
  useEffect(() => {
    setTrad(adressensTrad);
    if (adressensTrad) setVyState((v) => (v === "inkommande" ? "alla" : v));
  }, [adressensTrad]);
  useEffect(() => {
    setMejl(adressensMejl);
    if (adressensMejl) setVyState("inkommande");
  }, [adressensMejl]);

  // Fokus: till den öppnade trådens rubrik när raden valdes med tangentbordet eller under lg,
  // och tillbaka till raden när man går tillbaka till listan.
  const [fokus, setFokus] = useState(false);
  const atervand = useRef<string | null>(null);

  const sattTrad = useCallback((id: string | null) => {
    setTrad(id);
    sattParam("trad", id, ["mejl"]);
  }, []);
  const sattMejl = useCallback((id: string | null) => {
    setMejl(id);
    sattParam("mejl", id, ["trad"]);
  }, []);
  const setVy = (v: Konversationsvy) => {
    valdVy.current = true;
    setFokus(false);
    setVyState(v);
    if (v === "inkommande") sattTrad(null);
    else if (mejl) sattMejl(null);
  };

  useEffect(() => {
    const id = atervand.current;
    if (!id || trad || mejl) return;
    atervand.current = null;
    // Listan var dold (inert) medan tråden stod ensam: fokus lämnas tillbaka när den syns igen.
    window.requestAnimationFrame(() => document.getElementById(id)?.focus());
  }, [trad, mejl]);

  // ---- Konversationerna --------------------------------------------------------------
  const [lista, setLista] = useState<Konversationslista | null>(null);
  const [fel, setFel] = useState<unknown>(null);
  const nr = useRef(0);
  const hamta = useCallback(async () => {
    const mitt = ++nr.current;
    try {
      const l = await konversationsanrop.lista();
      if (mitt !== nr.current) return;
      setLista(l);
      setFel(null);
    } catch (e) {
      if (mitt === nr.current) setFel(e);
    }
  }, []);
  useEffect(() => {
    void hamta();
    // Något i Leads ändrades (ett utskick, ett svar, en notis lästes): listan hämtas om.
    const om = () => void hamta();
    window.addEventListener(LEADS_UPPDATERADE, om);
    window.addEventListener(NOTISER_UPPDATERADE, om);
    return () => {
      window.removeEventListener(LEADS_UPPDATERADE, om);
      window.removeEventListener(NOTISER_UPPDATERADE, om);
    };
  }, [hamta]);

  // Första gången: finns inget att göra men konversationer finns visas Alla, inte en tom lista (LU-002).
  useEffect(() => {
    if (!lista || valdVy.current) return;
    valdVy.current = true;
    if (!lista.antal.att_gora && lista.antal.alla) setVyState("alla");
  }, [lista]);

  // En länk (?trad=) till en tråd som inte hör till Att göra öppnar vyn Alla, där raden står.
  // Prövas en gång per adress: en tråd som lämnar Att göra när den lästs flyttar inte vyn.
  const provadTrad = useRef<string | null>(null);
  useEffect(() => {
    if (!lista || !adressensTrad || provadTrad.current === adressensTrad) return;
    provadTrad.current = adressensTrad;
    const rad = lista.konversationer.find((k) => k.thread_id === adressensTrad);
    if (rad && !rad.att_gora) setVyState((v) => (v === "att_gora" ? "alla" : v));
  }, [lista, adressensTrad]);

  // ---- Filter och sök ----------------------------------------------------------------
  const [filter, setFilter] = useState<Stegfilter>(() =>
    STEGFILTER.some((f) => f.v === adressensSteg) ? (adressensSteg as Stegfilter) : "alla",
  );
  const [sok, setSok] = useState("");
  const sokord = useDeferredValue(sok.trim().toLowerCase());
  const [baraOhanterade, setBaraOhanterade] = useState(false);

  // ---- Inkorgen (Inkommande): hämtas när vyn öppnas och när sökningen ändras ---------
  const [inkorg, setInkorg] = useState<Inkorgsmejl[] | null>(null);
  const [inkorgFel, setInkorgFel] = useState<unknown>(null);
  const [inkorgSok, setInkorgSok] = useState("");
  // Mejlet som valdes: står kvar i läsrutan även när en sökning tar det ur listan.
  const [sparatMejl, setSparatMejl] = useState<Inkorgsmejl | null>(null);
  const inkorgNr = useRef(0);
  const hamtaInkorg = useCallback(async (q: string) => {
    const mitt = ++inkorgNr.current;
    try {
      const s = await konversationsanrop.inkorg(q);
      if (mitt !== inkorgNr.current) return;
      setInkorg(s?.emails ?? []);
      setInkorgFel(null);
    } catch (e) {
      if (mitt === inkorgNr.current) setInkorgFel(e);
    }
  }, []);
  useEffect(() => {
    if (vy !== "inkommande") return;
    const t = window.setTimeout(() => setInkorgSok(sok.trim()), SOK_MS);
    return () => window.clearTimeout(t);
  }, [sok, vy]);
  useEffect(() => {
    if (vy === "inkommande") void hamtaInkorg(inkorgSok);
  }, [vy, inkorgSok, hamtaInkorg]);

  const rader = useMemo(() => {
    const alla = lista?.konversationer ?? [];
    return alla.filter(
      (r) =>
        vy !== "inkommande" &&
        passar(r, vy, filter) &&
        (!sokord || [r.company_name, r.contact_name, r.contact_email, r.senaste_svar?.utdrag].some((f) => f?.toLowerCase().includes(sokord)))
    );
  }, [lista, vy, filter, sokord]);

  // Sökningen har servern gjort (ämne, brödtext, avsändarens adress); här filtreras bara avbockningen.
  const mejlrader = useMemo(() => (inkorg ?? []).filter((m) => !baraOhanterade || !m.hanterad_at), [inkorg, baraOhanterade]);

  /**
   * Konversationen ett mejl i inkorgen hör till: avsändaren är leadets kontaktmejl. Bara en länk,
   * ingen regel. `undefined` medan konversationerna inte är hämtade (eller föll): då sägs ingenting.
   */
  const tradFor = useCallback(
    (adress: string): string | null | undefined =>
      lista ? (lista.konversationer.find((k) => k.contact_email && k.contact_email.toLowerCase() === adress.toLowerCase())?.thread_id ?? null) : undefined,
    [lista]
  );

  const antal = lista?.antal ?? {};
  // Stegfiltrets tal räknas inom den valda vyn (Att göra eller Alla), inte över alla konversationer.
  const stegantal = useMemo(() => {
    const n: Partial<Record<Stegfilter, number>> = {};
    if (vy === "inkommande") return n;
    for (const r of lista?.konversationer ?? []) {
      if (!passar(r, vy, "alla")) continue;
      for (const f of STEGFILTER) if (f.v !== "alla" && passar(r, vy, f.v)) n[f.v] = (n[f.v] ?? 0) + 1;
    }
    return n;
  }, [lista, vy]);
  const okant = text({ sv: "Okänt bolag", en: "Unknown company" });
  const stegval = STEGFILTER.filter((f) => f.v === "alla" || (stegantal[f.v] ?? 0) > 0 || filter === f.v);
  const vyantal = (v: Konversationsvy) => (v === "inkommande" ? (inkorg ? tal(inkorg.length) : undefined) : lista ? tal(antal[v] ?? 0) : undefined);
  const vyer: Konversationsvy[] = ["att_gora", "alla", "inkommande"];

  // ---- Listans innehåll ----------------------------------------------------------------
  const tomFilter = (
    <EmptyState
      isCompact
      icon={<Icon icon={SearchX} size="lg" color="secondary" />}
      title={sokord ? text({ sv: "Inget matchar sökningen", en: "Nothing matches the search" }) : vy === "att_gora" && filter === "alla" ? text({ sv: "Inget att göra just nu", en: "Nothing to do right now" }) : text({ sv: "Inget i det här urvalet", en: "Nothing in this selection" })}
      description={vy === "att_gora" && filter === "alla" && !sokord ? text({ sv: "Nya svar, utkast som väntar och datum för återkontakt hamnar här.", en: "New replies, waiting drafts and recontact dates land here." }) : undefined}
      actions={
        <Button
          size="sm"
          variant="secondary"
          label={text({ sv: "Visa alla konversationer", en: "Show all conversations" })}
          onClick={() => {
            setSok("");
            setFilter("alla");
            setVy("alla");
          }}
        />
      }
    />
  );

  const tomInkorg = (
    <EmptyState
      isCompact
      icon={<Icon icon={SearchX} size="lg" color="secondary" />}
      title={inkorgSok ? text({ sv: "Inget matchar sökningen", en: "Nothing matches the search" }) : text({ sv: "Inget ohanterat just nu", en: "Nothing unhandled right now" })}
      actions={
        <Button
          size="sm"
          variant="secondary"
          label={text({ sv: "Visa alla mejl", en: "Show all emails" })}
          onClick={() => {
            setSok("");
            setInkorgSok("");
            setBaraOhanterade(false);
          }}
        />
      }
    />
  );

  const valjTrad = (id: string, tangent: boolean) => {
    setFokus(enspalt || tangent);
    sattTrad(id);
  };
  const valjMejl = (m: Inkorgsmejl, tangent: boolean) => {
    setFokus(enspalt || tangent);
    setSparatMejl(m);
    sattMejl(m.id);
  };

  const konversationslista =
    fel && !lista ? (
      <div className="p-4">
        <Felruta fel={fel} igen={<Button size="sm" label={text({ sv: "Försök igen", en: "Try again" })} onClick={() => void hamta()} />} />
      </div>
    ) : !lista ? (
      <Tradskelett label={text({ sv: "Hämtar konversationerna", en: "Loading the conversations" })} />
    ) : lista.konversationer.length === 0 ? (
      <div className="px-3 py-10">
        <EmptyState
          isCompact
          icon={<Icon icon={MessagesSquare} size="lg" color="secondary" />}
          title={text({ sv: "Inga konversationer än", en: "No conversations yet" })}
          description={text({ sv: "När ett bolag svarar på ett mejl från Iris hamnar svaret här, med ett utkast till svar.", en: "When a company replies to an email from Iris, the reply lands here with a draft answer." })}
        />
      </div>
    ) : rader.length === 0 ? (
      <div className="px-3 py-10">{tomFilter}</div>
    ) : (
      <ul className="flex flex-col gap-0.5" aria-label={text({ sv: "Konversationer, senast aktiva först", en: "Conversations, most recently active first" })}>
        {rader.map((r) => (
          <Tradrad
            key={r.thread_id}
            id={`trad-rad-${r.thread_id}`}
            namn={tradnamn(r, okant)}
            tid={r.senast}
            utdrag={r.senaste_svar?.utdrag}
            olast={r.olasta > 0}
            vald={trad === r.thread_id}
            onValj={(tangent) => valjTrad(r.thread_id, tangent)}
            etiketter={
              <>
                <Stegetikett steg={r.steg} datum={r.steg === "aterkom" || r.steg === "ej_intresserad" ? r.aterkom_datum : null} mote={r.mote} />
                {r.mote?.tid_forhandlas && r.steg !== "mote" ? <TidForhandlas /> : null}
                {r.utkast ? (
                  <span className="text-[0.75rem] font-medium text-warning">
                    {r.utkast.flaggat ? text({ sv: "Utkast väntar, kontrollera", en: "Draft waiting, check it" }) : text({ sv: "Utkast väntar", en: "Draft waiting" })}
                  </span>
                ) : null}
                {r.aterkom_forfallet ? <span className="text-[0.75rem] font-medium text-warning">{text({ sv: "Dags att återkomma", en: "Time to follow up" })}</span> : null}
              </>
            }
          />
        ))}
      </ul>
    );

  const inkorgslista =
    inkorgFel && !inkorg ? (
      <div className="p-4">
        <Felruta fel={inkorgFel} igen={<Button size="sm" label={text({ sv: "Försök igen", en: "Try again" })} onClick={() => void hamtaInkorg(inkorgSok)} />} />
      </div>
    ) : !inkorg ? (
      <Tradskelett label={text({ sv: "Hämtar inkorgen", en: "Loading the inbox" })} />
    ) : inkorg.length === 0 && !inkorgSok ? (
      <div className="px-3 py-10">
        <EmptyState
          isCompact
          icon={<Icon icon={Inbox} size="lg" color="secondary" />}
          title={text({ sv: "Inga inkommande mejl om leads", en: "No incoming lead emails" })}
          description={text({ sv: "Svar från leads och nya leads som skriver till er brevlåda hamnar här, när en brevlåda är kopplad.", en: "Replies from leads and new leads writing to your mailbox land here, once a mailbox is connected." })}
        />
      </div>
    ) : mejlrader.length === 0 ? (
      <div className="px-3 py-10">{tomInkorg}</div>
    ) : (
      <ul className="flex flex-col gap-0.5" aria-label={text({ sv: "Inkommande mejl, nyast först", en: "Incoming emails, newest first" })}>
        {mejlrader.map((m) => {
          const harTrad = tradFor(m.from_email);
          const bilagor = m.attachment_count ?? 0;
          return (
            <Tradrad
              key={m.id}
              id={`mejl-rad-${m.id}`}
              namn={m.from_name || m.from_email}
              form="rund"
              tid={m.received_at}
              utdrag={m.subject || text({ sv: "Utan ämnesrad", en: "No subject line" })}
              vald={mejl === m.id}
              onValj={(tangent) => valjMejl(m, tangent)}
              etiketter={
                m.hanterad_at || harTrad || bilagor > 0 ? (
                  <>
                    {m.hanterad_at ? <Badge variant="green" label={text({ sv: "Hanterat", en: "Handled" })} icon={<Icon icon={CheckCircle2} size="xsm" color="inherit" />} /> : null}
                    {harTrad ? <Badge variant="neutral" label={text({ sv: "Har en konversation", en: "Has a conversation" })} icon={<Icon icon={MessagesSquare} size="xsm" color="inherit" />} /> : null}
                    {bilagor > 0 ? <Bilagor antal={bilagor} /> : null}
                  </>
                ) : undefined
              }
            />
          );
        })}
      </ul>
    );

  const visade = vy === "inkommande" ? mejlrader.length : rader.length;
  const totalt = vy === "inkommande" ? (inkorg?.length ?? 0) : (antal[vy] ?? 0);
  const fot =
    (vy === "inkommande" ? inkorg : lista) && totalt > 0 ? (
      <div className="crm-raknefot" role="status">
        <span>
          <span className="crm-raknefot-etikett">{text({ sv: "Visar", en: "Showing" })}</span> <span className="crm-raknefot-tal">{tal(visade)}</span>{" "}
          <span className="crm-raknefot-etikett">{text({ sv: "av", en: "of" })}</span> <span className="crm-raknefot-tal">{tal(totalt)}</span>
        </span>
        {vy !== "inkommande" && lista?.sammanfattning.nya_svar ? (
          <span className="inline-flex items-center gap-1.5">
            <Prick ton="ockra" />
            <span className="crm-raknefot-etikett">{text({ sv: "Nya svar", en: "New replies" })}</span> <span className="crm-raknefot-tal">{tal(lista.sammanfattning.nya_svar)}</span>
          </span>
        ) : null}
      </div>
    ) : undefined;

  // ---- Höger: tråden eller mejlet -------------------------------------------------------
  const oppetMejl = vy === "inkommande" && mejl ? (inkorg?.find((m) => m.id === mejl) ?? (sparatMejl?.id === mejl ? sparatMejl : null)) : null;
  // Ett mejl i adressen som inte finns bland de hämtade (utan sökning): det har lämnat inkorgen.
  const mejlSaknas = vy === "inkommande" && mejl != null && inkorg != null && oppetMejl == null && !inkorgSok;
  const tradOppen = vy === "inkommande" ? oppetMejl != null || mejlSaknas : trad != null;
  const tillbakaTillTrad = () => {
    if (trad) atervand.current = `trad-rad-${trad}`;
    sattTrad(null);
  };
  const tillbakaTillMejl = () => {
    if (mejl) atervand.current = `mejl-rad-${mejl}`;
    sattMejl(null);
  };
  const hoger =
    vy !== "inkommande" && trad ? (
      <Konversation key={trad} id={trad} bas={bas} tillbaka={enspalt ? tillbakaTillTrad : null} andrad={() => void hamta()} fokusera={fokus} />
    ) : oppetMejl ? (
      <Inkorgsmejlet
        key={oppetMejl.id}
        mejl={oppetMejl}
        bas={bas}
        konversation={tradFor(oppetMejl.from_email)}
        tillbaka={enspalt ? tillbakaTillMejl : null}
        fokusera={fokus}
        oppna={(id) => {
          setVyState("alla");
          setFokus(enspalt);
          sattTrad(id);
        }}
        vaxla={async (m) => {
          const s = await konversationsanrop.hanterad(m.id, !m.hanterad_at);
          setSparatMejl({ ...m, hanterad_at: s?.hanterad_at ?? null });
          // Inkorgen läses om efter handlingen, så att listan och räknefoten visar läget.
          await hamtaInkorg(inkorgSok);
        }}
      />
    ) : (
      <Tradtom>
        <div className="flex w-full max-w-[520px] flex-col items-center gap-3">
          {mejlSaknas && enspalt ? (
            <div className="self-start">
              <Button variant="ghost" size="sm" label={text({ sv: "Inkommande", en: "Incoming" })} onClick={tillbakaTillMejl} />
            </div>
          ) : null}
          <EmptyState
            icon={<Icon icon={mejlSaknas ? MailX : vy === "inkommande" ? Inbox : MessagesSquare} size="lg" color="secondary" />}
            title={
              mejlSaknas
                ? text({ sv: "Mejlet finns inte längre i inkorgen", en: "The email is no longer in the inbox" })
                : vy === "inkommande"
                  ? text({ sv: "Välj ett mejl i listan", en: "Pick an email in the list" })
                  : text({ sv: "Välj en konversation i listan", en: "Pick a conversation in the list" })
            }
            description={
              mejlSaknas
                ? text({ sv: "Det kan ha flyttats till kundtjänsten eller tagits bort. Välj ett annat mejl i listan.", en: "It may have been moved to customer service or removed. Pick another email in the list." })
                : vy === "inkommande"
                  ? text({ sv: "Mejlet visas här, med vägen till konversationen när avsändaren har en.", en: "The email shows here, with the way to the conversation when the sender has one." })
                  : text({ sv: "Hela tråden visas här, med Iris utkast till svar sist.", en: "The whole thread shows here, with Iris's draft reply last." })
            }
          />
        </div>
      </Tradtom>
    );

  // Under lg står den öppna tråden ensam: vyerna och sökningen hör till listan.
  const listansRad = !(enspalt && tradOppen);

  return (
    <Sida
      objekt="konversationer"
      rubrik={text({ sv: "Konversationer", en: "Conversations" })}
      antal={lista ? tal(antal.alla ?? 0) : undefined}
      flikar={<Flikrad nyckel="leads/konversationer" bas={bas} />}
      utfyllnad="tavla"
      vyrad={
        !listansRad ? undefined : smal ? (
          <Selector
            label={text({ sv: "Vy", en: "View" })}
            isLabelHidden
            variant="secondary"
            size="md"
            value={vy}
            onChange={(v) => v && setVy(v as Konversationsvy)}
            options={vyer.map((v) => ({ value: v, label: vyantal(v) ? `${text(VYNAMN[v])}  ${vyantal(v)}` : text(VYNAMN[v]) }))}
          />
        ) : (
          <Vyval value={vy} onChange={setVy} label={text({ sv: "Vy", en: "View" })} val={vyer.map((v) => ({ v, namn: text(VYNAMN[v]), antal: vyantal(v) }))} />
        )
      }
      vyradHoger={
        !listansRad ? undefined : (
        <div className="flex w-full flex-wrap items-center gap-2 sm:w-auto sm:flex-nowrap">
          <div className="min-w-0 flex-1 sm:w-[220px] sm:flex-none">
            <TextInput
              type="search"
              label={vy === "inkommande" ? text({ sv: "Sök i inkorgen", en: "Search the inbox" }) : text({ sv: "Sök konversationer", en: "Search conversations" })}
              isLabelHidden
              placeholder={vy === "inkommande" ? text({ sv: "Avsändare, ämne eller text", en: "Sender, subject or text" }) : text({ sv: "Bolag eller kontakt", en: "Company or contact" })}
              startIcon="search"
              hasClear
              value={sok}
              onChange={setSok}
              width="100%"
              controlClassName="crm-sokfalt"
            />
          </div>
          {vy !== "inkommande" ? (
            <Selector
              label={text({ sv: "Filtrera på steg", en: "Filter by stage" })}
              isLabelHidden
              variant={filter === "alla" ? "ghost" : "secondary"}
              size="md"
              startIcon={ListFilter}
              value={filter}
              onChange={(v) => v && setFilter(v as Stegfilter)}
              options={stegval.map((f) => ({
                value: f.v,
                label: f.v === "alla" ? text(f.namn) : `${text(f.namn)}  ${tal(stegantal[f.v] ?? 0)}`
              }))}
            />
          ) : (
            <Selector
              label={text({ sv: "Filtrera på hanterat", en: "Filter by handled" })}
              isLabelHidden
              variant={baraOhanterade ? "secondary" : "ghost"}
              size="md"
              startIcon={ListFilter}
              value={baraOhanterade ? "ohanterade" : "alla"}
              onChange={(v) => v && setBaraOhanterade(v === "ohanterade")}
              options={[
                { value: "alla", label: text({ sv: "Alla mejl", en: "All emails" }) },
                { value: "ohanterade", label: text({ sv: "Bara ohanterade", en: "Unhandled only" }) }
              ]}
            />
          )}
        </div>
        )
      }
    >
      <Tradvy
        oppen={tradOppen}
        lista={
          <Tradlista etikett={vy === "inkommande" ? text({ sv: "Inkommande mejl", en: "Incoming emails" }) : text({ sv: "Konversationer", en: "Conversations" })} fot={fot}>
            {/* Ett fel när listan redan finns: listan står kvar, felet står över den. */}
            {vy !== "inkommande" && fel && lista ? (
              <div className="px-2 pb-2">
                <Felruta fel={fel} igen={<Button size="sm" label={text({ sv: "Försök igen", en: "Try again" })} onClick={() => void hamta()} />} />
              </div>
            ) : null}
            {vy === "inkommande" && inkorgFel && inkorg ? (
              <div className="px-2 pb-2">
                <Felruta fel={inkorgFel} igen={<Button size="sm" label={text({ sv: "Försök igen", en: "Try again" })} onClick={() => void hamtaInkorg(inkorgSok)} />} />
              </div>
            ) : null}
            {vy === "inkommande" ? inkorgslista : konversationslista}
          </Tradlista>
        }
        trad={hoger}
      />
    </Sida>
  );
}

/**
 * Ett mejl ur inkorgen (Inkommande, LU-081): avsändaren, ämnet och texten med
 * citatet hopfällt, bilagornas antal, vägen till konversationen när avsändaren
 * har en, och avbockningen (Markera som hanterat) i foten. Inget supportutkast
 * skrivs för ett mejl om leads.
 */
function Inkorgsmejlet({
  mejl,
  bas,
  konversation,
  tillbaka,
  fokusera,
  oppna,
  vaxla
}: Readonly<{
  mejl: Inkorgsmejl;
  bas: string;
  /** Tråden avsändaren har; null när den inte har någon, undefined medan konversationerna inte är hämtade. */
  konversation: string | null | undefined;
  tillbaka: (() => void) | null;
  fokusera: boolean;
  oppna: (id: string) => void;
  vaxla: (m: Inkorgsmejl) => Promise<void>;
}>) {
  const { text } = useLocale();
  // Avbockningen ändrar kundens riktiga inkorg: stängd under ett kundbesök och i läsrollen.
  const skriv = useSkrivratt();
  const [visa, setVisa] = useState(false);
  const [arbetar, setArbetar] = useState(false);
  const [utfall, setUtfall] = useState<{ text: string; fel: boolean } | null>(null);
  const [svar, citat] = delaCitat(mejl.body_text ?? "");
  const rubrikId = `mejl-${mejl.id}`;
  const bilagor = mejl.attachment_count ?? 0;

  useEffect(() => {
    if (fokusera) document.getElementById(rubrikId)?.focus({ preventScroll: true });
    // Bara när mejlet öppnas (vyn ger varje mejl en egen nyckel).
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  async function bocka() {
    setArbetar(true);
    setUtfall(null);
    const nu = !mejl.hanterad_at;
    try {
      await vaxla(mejl);
      setUtfall({ text: nu ? text({ sv: "Mejlet är markerat som hanterat.", en: "The email is marked as handled." }) : text({ sv: "Mejlet är markerat som ohanterat.", en: "The email is marked as unhandled." }), fel: false });
    } catch (e) {
      setUtfall({ text: e instanceof CrmFel ? text(e.text) : text({ sv: "Något gick fel. Försök igen.", en: "Something went wrong. Try again." }), fel: true });
    } finally {
      setArbetar(false);
    }
  }

  return (
    <Tradpanel
      rubrikId={rubrikId}
      huvud={
        <Tradhuvud
          rubrikId={rubrikId}
          namn={mejl.from_name || mejl.from_email}
          tillbaka={tillbaka ? { etikett: text({ sv: "Inkommande", en: "Incoming" }), gor: tillbaka } : null}
          under={
            <span className="flex flex-wrap items-center gap-1.5">
              <Lankpiller slag="epost" varde={mejl.from_email} />
              {mejl.hanterad_at ? <Badge variant="green" label={text({ sv: "Hanterat", en: "Handled" })} icon={<Icon icon={CheckCircle2} size="xsm" color="inherit" />} /> : null}
            </span>
          }
          atgarder={
            konversation ? (
              <Button label={text({ sv: "Öppna konversationen", en: "Open the conversation" })} variant="secondary" icon={<Icon icon={ArrowRight} size="sm" />} onClick={() => oppna(konversation)} />
            ) : undefined
          }
        />
      }
      fot={
        <div className="flex flex-col gap-3">
          {/* Utfallet av avbockningen sägs i en region som finns hela tiden. */}
          <div role="status" aria-live="polite" className={utfall ? undefined : "sr-only"}>
            {utfall ? <p className={utfall.fel ? "text-[0.8125rem] text-danger" : "text-[0.8125rem] text-ink2"}>{utfall.text}</p> : null}
          </div>
          <HStack gap={2} wrap="wrap">
            <Button
              label={mejl.hanterad_at ? text({ sv: "Markera som ohanterat", en: "Mark as unhandled" }) : text({ sv: "Markera som hanterat", en: "Mark as handled" })}
              variant="secondary"
              icon={<Icon icon={CheckCircle2} size="sm" />}
              isLoading={arbetar}
              isDisabled={!skriv.far || arbetar}
              tooltip={skriv.skal ?? undefined}
              onClick={() => void bocka()}
            />
          </HStack>
        </div>
      }
    >
      <Meddelande
        slag="in"
        avsandare={mejl.subject || text({ sv: "Utan ämnesrad", en: "No subject line" })}
        tid={mejl.received_at}
        under={bilagor > 0 ? <Bilagor antal={bilagor} /> : undefined}
      >
        <p className="whitespace-pre-wrap break-words text-[0.9375rem] leading-7 text-ink">{svar || text({ sv: "Mejlet har ingen text.", en: "The email has no text." })}</p>
        {citat ? (
          <>
            <div>
              <Button size="sm" variant="ghost" label={visa ? text({ sv: "Dölj citerad text", en: "Hide quoted text" }) : text({ sv: "Visa citerad text", en: "Show quoted text" })} aria-expanded={visa} onClick={() => setVisa((v) => !v)} />
            </div>
            {visa ? <p className="whitespace-pre-wrap break-words border-l-2 border-ink/15 pl-3 text-[0.8125rem] leading-6 text-ink-muted">{citat}</p> : null}
          </>
        ) : null}
      </Meddelande>
      {/* Bara när konversationerna är hämtade: medan de laddas, eller om de föll, sägs ingenting. */}
      {konversation === null ? (
        <div className="flex flex-wrap items-center gap-x-3 gap-y-1">
          <p className="text-[0.8125rem] text-ink-muted">{text({ sv: "Ingen konversation på just den adressen.", en: "No conversation at that exact address." })}</p>
          <Button size="sm" variant="ghost" label={text({ sv: "Öppna Leads", en: "Open Leads" })} icon={<Icon icon={ArrowRight} size="sm" />} href={`${bas}/leads/alla`} />
        </div>
      ) : null}
    </Tradpanel>
  );
}
