"use client";

import { useCallback, useDeferredValue, useEffect, useMemo, useRef, useState } from "react";
import { useSearchParams } from "next/navigation";
import { ArrowRight, Inbox, ListFilter, MessagesSquare, SearchX } from "lucide-react";
import { Badge } from "@astryxdesign/core/Badge";
import { Button } from "@astryxdesign/core/Button";
import { EmptyState } from "@astryxdesign/core/EmptyState";
import { Icon } from "@astryxdesign/core/Icon";
import { Selector } from "@astryxdesign/core/Selector";
import { TextInput } from "@astryxdesign/core/TextInput";
import { Lankpiller, Prick, Vyval, useSmal } from "@/components/crm/app/kit";
import { Felruta, Sida } from "@/components/crm/app/Sida";
import { Meddelande, Tradhuvud, Tradlista, Tradpanel, Tradrad, Tradskelett, Tradtom, Tradvy } from "@/components/crm/app/Tradvy";
import { Konversation, Stegetikett } from "@/components/crm/app/iris/Konversation";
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

/** Sätter eller tar bort en parameter i adressen utan att ladda om (samma sätt som leadets panel, LR-008). */
function sattParam(nyckel: string, varde: string | null, ta_bort: string[] = []) {
  const q = new URLSearchParams(window.location.search);
  if (varde) q.set(nyckel, varde);
  else q.delete(nyckel);
  for (const k of ta_bort) q.delete(k);
  const s = q.toString();
  window.history.replaceState(window.history.state, "", `${window.location.pathname}${s ? `?${s}` : ""}`);
}

/**
 * Iris konversationer (steg 4.6, `/crm/iris/konversationer`): bolagen som svarat,
 * i tråd- och inkorgsvyn (Tradvy.tsx). Listan till vänster, den öppna tråden till
 * höger och i adressen (`?trad=<id>`), så att notiserna, översikten och bolagets
 * historik kan länka hit och en omladdning landar rätt (LU-005).
 *
 * - **Att göra** och **Alla** (LU-001 till LU-004): konversationerna, senast aktiva
 *   först, hämtade hela och filtrerade här som i dagens Leads. Filtret Steg tar
 *   Utkast väntar och stegen, och visar bara val som har något (LU-002).
 * - **Inkommande** (LU-081): inkorgens mejl som klassningen lagt på leads, med
 *   vägen till konversationen när avsändaren har en (`?mejl=<id>`).
 *
 * Beteendet följer dagens `components/leads/Konversationer.tsx` och
 * `IrisInkorg.tsx`; formen är verktygslådans och Twentys.
 */
export function KonversationerVy({ bas = "/crm" }: Readonly<{ bas?: string }>) {
  const { text, locale } = useLocale();
  const smal = useSmal();
  const params = useSearchParams();
  const tal = useCallback((n: number) => n.toLocaleString(locale === "sv" ? "sv-SE" : "en-GB"), [locale]);

  // ---- Adressen styr den öppna tråden och det öppna mejlet -------------------------
  const adressensTrad = params?.get("trad") ?? null;
  const adressensMejl = params?.get("mejl") ?? null;
  const [trad, setTrad] = useState<string | null>(adressensTrad);
  const [mejl, setMejl] = useState<string | null>(adressensMejl);
  const [vy, setVyState] = useState<Konversationsvy>(adressensMejl ? "inkommande" : "att_gora");
  const valdVy = useRef(Boolean(adressensTrad || adressensMejl));
  useEffect(() => {
    setTrad(adressensTrad);
    if (adressensTrad) setVyState((v) => (v === "inkommande" ? "alla" : v));
  }, [adressensTrad]);
  useEffect(() => {
    setMejl(adressensMejl);
    if (adressensMejl) setVyState("inkommande");
  }, [adressensMejl]);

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
    setVyState(v);
    if (v === "inkommande") sattTrad(null);
    else if (mejl) sattMejl(null);
  };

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

  // ---- Inkorgen (Inkommande), hämtad första gången vyn öppnas ------------------------
  const [inkorg, setInkorg] = useState<Inkorgsmejl[] | null>(null);
  const [inkorgFel, setInkorgFel] = useState<unknown>(null);
  const hamtaInkorg = useCallback(async () => {
    setInkorgFel(null);
    try {
      const s = await konversationsanrop.inkorg();
      setInkorg(s?.emails ?? []);
    } catch (e) {
      setInkorgFel(e);
    }
  }, []);
  useEffect(() => {
    if (vy === "inkommande" && inkorg === null && !inkorgFel) void hamtaInkorg();
  }, [vy, inkorg, inkorgFel, hamtaInkorg]);

  // ---- Filter och sök ----------------------------------------------------------------
  const [filter, setFilter] = useState<Stegfilter>("alla");
  const [sok, setSok] = useState("");
  const sokord = useDeferredValue(sok.trim().toLowerCase());

  const rader = useMemo(() => {
    const alla = lista?.konversationer ?? [];
    return alla.filter(
      (r) =>
        vy !== "inkommande" &&
        passar(r, vy, filter) &&
        (!sokord || [r.company_name, r.contact_name, r.contact_email, r.senaste_svar?.utdrag].some((f) => f?.toLowerCase().includes(sokord)))
    );
  }, [lista, vy, filter, sokord]);

  const mejlrader = useMemo(
    () => (inkorg ?? []).filter((m) => !sokord || [m.from_name, m.from_email, m.subject].some((f) => f?.toLowerCase().includes(sokord))),
    [inkorg, sokord]
  );

  /** Konversationen ett mejl i inkorgen hör till: avsändaren är leadets kontaktmejl. Bara en länk, ingen regel. */
  const tradFor = useCallback(
    (adress: string) => (lista?.konversationer ?? []).find((k) => k.contact_email && k.contact_email.toLowerCase() === adress.toLowerCase()) ?? null,
    [lista]
  );

  const antal = lista?.antal ?? {};
  const okant = text({ sv: "Okänt bolag", en: "Unknown company" });
  const stegval = STEGFILTER.filter((f) => f.v === "alla" || (antal[f.v] ?? 0) > 0 || filter === f.v);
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
            onValj={() => sattTrad(r.thread_id)}
            etiketter={
              <>
                <Stegetikett steg={r.steg} datum={r.steg === "aterkom" || r.steg === "ej_intresserad" ? r.aterkom_datum : null} />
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
        <Felruta fel={inkorgFel} igen={<Button size="sm" label={text({ sv: "Försök igen", en: "Try again" })} onClick={() => void hamtaInkorg()} />} />
      </div>
    ) : !inkorg ? (
      <Tradskelett label={text({ sv: "Hämtar inkorgen", en: "Loading the inbox" })} />
    ) : inkorg.length === 0 ? (
      <div className="px-3 py-10">
        <EmptyState
          isCompact
          icon={<Icon icon={Inbox} size="lg" color="secondary" />}
          title={text({ sv: "Inga inkommande mejl om leads", en: "No incoming lead emails" })}
          description={text({ sv: "Svar från leads och nya leads som skriver till er brevlåda hamnar här, när en brevlåda är kopplad.", en: "Replies from leads and new leads writing to your mailbox land here, once a mailbox is connected." })}
        />
      </div>
    ) : mejlrader.length === 0 ? (
      <div className="px-3 py-10">{tomFilter}</div>
    ) : (
      <ul className="flex flex-col gap-0.5" aria-label={text({ sv: "Inkommande mejl, nyast först", en: "Incoming emails, newest first" })}>
        {mejlrader.map((m) => (
          <Tradrad
            key={m.id}
            id={`mejl-rad-${m.id}`}
            namn={m.from_name || m.from_email}
            form="rund"
            tid={m.received_at}
            utdrag={m.subject || text({ sv: "Utan ämnesrad", en: "No subject line" })}
            vald={mejl === m.id}
            onValj={() => sattMejl(m.id)}
            etiketter={tradFor(m.from_email) ? <Badge variant="neutral" label={text({ sv: "Har en konversation", en: "Has a conversation" })} icon={<Icon icon={MessagesSquare} size="xsm" color="inherit" />} /> : undefined}
          />
        ))}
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
  const oppetMejl = vy === "inkommande" && mejl ? (inkorg?.find((m) => m.id === mejl) ?? null) : null;
  const hoger =
    vy !== "inkommande" && trad ? (
      <Konversation key={trad} id={trad} bas={bas} tillbaka={smal ? () => sattTrad(null) : null} andrad={() => void hamta()} />
    ) : oppetMejl ? (
      <Inkorgsmejlet
        mejl={oppetMejl}
        konversation={tradFor(oppetMejl.from_email)?.thread_id ?? null}
        tillbaka={smal ? () => sattMejl(null) : null}
        oppna={(id) => {
          setVyState("alla");
          sattTrad(id);
        }}
      />
    ) : (
      <Tradtom>
        <EmptyState
          icon={<Icon icon={vy === "inkommande" ? Inbox : MessagesSquare} size="lg" color="secondary" />}
          title={vy === "inkommande" ? text({ sv: "Välj ett mejl i listan", en: "Pick an email in the list" }) : text({ sv: "Välj en konversation i listan", en: "Pick a conversation in the list" })}
          description={
            vy === "inkommande"
              ? text({ sv: "Mejlet visas här, med vägen till konversationen när avsändaren har en.", en: "The email shows here, with the way to the conversation when the sender has one." })
              : text({ sv: "Hela tråden visas här, med Iris utkast till svar sist.", en: "The whole thread shows here, with Iris's draft reply last." })
          }
        />
      </Tradtom>
    );

  return (
    <Sida
      objekt="konversationer"
      rubrik={text({ sv: "Konversationer", en: "Conversations" })}
      antal={lista ? tal(antal.alla ?? 0) : undefined}
      utfyllnad="tavla"
      vyrad={
        // På telefon står den öppna tråden ensam: vyerna och sökningen hör till listan.
        smal && (vy === "inkommande" ? oppetMejl != null : trad != null) ? undefined : smal ? (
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
        smal && (vy === "inkommande" ? oppetMejl != null : trad != null) ? undefined : (
        <div className="flex w-full flex-wrap items-center gap-2 sm:w-auto sm:flex-nowrap">
          <div className="min-w-0 flex-1 sm:w-[220px] sm:flex-none">
            <TextInput
              type="search"
              label={vy === "inkommande" ? text({ sv: "Sök i inkorgen", en: "Search the inbox" }) : text({ sv: "Sök konversationer", en: "Search conversations" })}
              isLabelHidden
              placeholder={vy === "inkommande" ? text({ sv: "Avsändare eller ämne", en: "Sender or subject" }) : text({ sv: "Bolag eller kontakt", en: "Company or contact" })}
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
                label: f.v === "alla" ? text(f.namn) : `${text(f.namn)}  ${tal(antal[f.v] ?? 0)}`
              }))}
            />
          ) : null}
        </div>
        )
      }
    >
      <Tradvy
        oppen={vy === "inkommande" ? oppetMejl != null : trad != null}
        lista={
          <Tradlista etikett={vy === "inkommande" ? text({ sv: "Inkommande mejl", en: "Incoming emails" }) : text({ sv: "Konversationer", en: "Conversations" })} fot={fot}>
            {/* Ett fel när listan redan finns: listan står kvar, felet står över den. */}
            {vy !== "inkommande" && fel && lista ? (
              <div className="px-2 pb-2">
                <Felruta fel={fel} igen={<Button size="sm" label={text({ sv: "Försök igen", en: "Try again" })} onClick={() => void hamta()} />} />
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
 * citatet hopfällt, och vägen till konversationen när avsändaren har en. Läses
 * bara: inget supportutkast skrivs för ett mejl om leads.
 */
function Inkorgsmejlet({
  mejl,
  konversation,
  tillbaka,
  oppna
}: Readonly<{ mejl: Inkorgsmejl; konversation: string | null; tillbaka: (() => void) | null; oppna: (id: string) => void }>) {
  const { text } = useLocale();
  const [visa, setVisa] = useState(false);
  const [svar, citat] = delaCitat(mejl.body_text ?? "");
  const rubrikId = `mejl-${mejl.id}`;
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
            </span>
          }
          atgarder={
            konversation ? (
              <Button label={text({ sv: "Öppna konversationen", en: "Open the conversation" })} variant="secondary" icon={<Icon icon={ArrowRight} size="sm" />} onClick={() => oppna(konversation)} />
            ) : undefined
          }
        />
      }
    >
      <Meddelande slag="in" avsandare={mejl.subject || text({ sv: "Utan ämnesrad", en: "No subject line" })} tid={mejl.received_at}>
        <p className="whitespace-pre-wrap break-words text-[0.9375rem] leading-7 text-ink">{svar || text({ sv: "Mejlet har ingen text.", en: "The email has no text." })}</p>
        {citat ? (
          <>
            <div>
              <Button size="sm" variant="ghost" label={visa ? text({ sv: "Dölj citerad text", en: "Hide quoted text" }) : text({ sv: "Visa citerad text", en: "Show quoted text" })} onClick={() => setVisa((v) => !v)} />
            </div>
            {visa ? <p className="whitespace-pre-wrap break-words border-l-2 border-ink/15 pl-3 text-[0.8125rem] leading-6 text-ink-muted">{citat}</p> : null}
          </>
        ) : null}
      </Meddelande>
      {!konversation ? (
        <p className="text-[0.8125rem] text-ink-muted">
          {text({ sv: "Avsändaren har ingen konversation med Iris. Ett nytt lead som skrivit till er står i Leads.", en: "The sender has no conversation with Iris. A new lead that wrote to you is in Leads." })}
        </p>
      ) : null}
    </Tradpanel>
  );
}

