"use client";

import "@/components/crm/app/crm-vyer.css";
import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import { useSearchParams } from "next/navigation";
import { CornerUpLeft, HandHelping, RefreshCw, SearchX } from "lucide-react";
import { AlertDialog } from "@astryxdesign/core/AlertDialog";
import { Badge } from "@astryxdesign/core/Badge";
import { Banner } from "@astryxdesign/core/Banner";
import { Button } from "@astryxdesign/core/Button";
import { EmptyState } from "@astryxdesign/core/EmptyState";
import { Icon } from "@astryxdesign/core/Icon";
import { Selector } from "@astryxdesign/core/Selector";
import { Timestamp } from "@astryxdesign/core/Timestamp";
import { Chattvy, type Chattinlagg } from "@/components/crm/app/Chattvy";
import { Prick, Vyval, grannfokus, useSkrivratt, useSmal } from "@/components/crm/app/kit";
import { ArbetsytanAktiveras, Felruta, Sida, arEjAktiverad } from "@/components/crm/app/Sida";
import { TIDSZON, Tradhuvud, Tradlista, Tradrad, Tradskelett, Tradtom, Tradvy, useEnspalt } from "@/components/crm/app/Tradvy";
import { arendeAnrop } from "@/components/crm/app/kundtjanst/delar";
import { meddelaOverlamnade, meddelaOverlamnadeLista, vynMonterad } from "@/components/crm/app/kundtjanst/overlamnadeRaknare";
import { useDashboard } from "@/components/dashboard/DashboardContext";
import { CrmFel } from "@/lib/crm/api";
import { samtalspollning } from "@/lib/crm/chatt";
import {
  MAX_SVAR,
  UPPDATERA_MS,
  antalVantar,
  avsandare,
  flode,
  foreSandning,
  kanalnamn,
  kundnamn,
  leveransbesked,
  leveransvag,
  orsakstext,
  ratt,
  sammanfogaRader,
  samtalssvar,
  sorterade,
  svarHinder,
  svarsfel,
  vantar,
  type Chatt,
  type Chattdetalj,
  type Chattrad,
  type Leveransbesked,
  type Svarsutfall
} from "@/lib/crm/overlamnade";
import { useLocale, type Localized } from "@/lib/i18n";

type Urval = "alla" | "vantar" | "vilande";

const URVAL: Record<Urval, Localized> = {
  alla: { sv: "Alla", en: "All" },
  vantar: { sv: "Väntar", en: "Waiting" },
  vilande: { sv: "Vilande", en: "Dormant" }
};

const LASROLL_TEXT: Localized = { sv: "Du har läsbehörighet. Du kan följa allt, men inte ändra något.", en: "You have read access. You can follow everything, but not change anything." };
const BESOK_TEXT: Localized = {
  sv: "Du tittar som kunden. Ett svar här hade nått kundens riktiga slutkund, så under ett kundbesök går det inte att svara eller lämna tillbaka samtalet.",
  en: "You are viewing as the customer. A reply here would reach the customer's real end customer, so during a customer visit you cannot reply or hand the conversation back."
};
/** Raden under svarsfältet (SU-103): backendens gräns är 4000 tecken (`MAX_SVAR`). På telefon finns ingen Ctrl: sändknappen skickar. */
const TIPS: Localized = { sv: "Ctrl+Enter skickar. Högst 4 000 tecken.", en: "Ctrl+Enter sends. At most 4,000 characters." };
const TIPS_SMAL: Localized = { sv: "Högst 4 000 tecken.", en: "At most 4,000 characters." };
/** Proxyns kundbesöksstopp (403 `impersonation_no_send`), om det ändå når hit. */
const BESOK_STOPP: Localized = {
  sv: "Du tittar som kunden, och då skickas ingenting: svaret och återlämningen gick inte iväg. Avsluta kundbesöket för att svara.",
  en: "You are viewing as the customer, and nothing is sent in that mode: the reply and the hand-back did not go through. End the customer visit to reply."
};
/** Pydantics 422 (`MedarbetarsvarRequest`: 1 till 4000 tecken), som fältets gräns normalt hindrar. */
const OGILTIGT_SVAR: Localized = {
  sv: "Svaret gick inte att skicka: det får inte vara tomt och högst vara 4 000 tecken.",
  en: "The reply could not be sent: it must not be empty and can be at most 4,000 characters."
};
const ALLMANT_FEL: Localized = { sv: "Något gick fel. Försök igen om en stund.", en: "Something went wrong. Try again in a moment." };

/** Sätter eller tar bort en parameter i adressen utan att ladda om (samma sätt som ärendena). */
function sattParam(nyckel: string, varde: string | null) {
  const q = new URLSearchParams(window.location.search);
  if (varde) q.set(nyckel, varde);
  else q.delete(nyckel);
  const s = q.toString();
  window.history.replaceState(window.history.state, "", `${window.location.pathname}${s ? `?${s}` : ""}`);
}

const radId = (id: string) => `samtal-rad-${id}`;

/** Ett fel som mening: backendens kända meningar på båda språken, proxyns koder som `CrmFel` redan bär dem. */
function felText(e: unknown): Localized {
  if (!(e instanceof CrmFel)) return ALLMANT_FEL;
  if (e.kod === "lasroll") return LASROLL_TEXT;
  if (e.kod === "impersonation_no_send") return BESOK_STOPP;
  if (e.status === 422) return OGILTIGT_SVAR;
  if (e.status === 409 || e.status === 404) return svarsfel(e.text.sv);
  return e.text;
}

/** Väntar eller Vilande, som etikett med prick (SU-101). */
function Lageetikett({ chatt }: Readonly<{ chatt: Pick<Chatt, "aktiv"> }>) {
  const { text } = useLocale();
  return vantar(chatt) ? (
    <Badge variant="yellow" label={text({ sv: "Väntar", en: "Waiting" })} icon={<Prick ton="ockra" />} />
  ) : (
    <Badge variant="neutral" label={text({ sv: "Vilande", en: "Dormant" })} />
  );
}

/**
 * Kundtjänstens överlämnade samtal (steg 5.9, `/dashboard/support/overlamnade`, SU-101
 * till SU-104 och SU-211): samtalen supportagenten lämnat över till en människa,
 * i tråd- och inkorgsvyn (Tradvy.tsx). Listan till vänster, det öppna samtalet
 * till höger och i adressen (`?samtal=<kundens id>`), med hela samtalet i
 * chattvyns bubblor (Chattvy.tsx) och svarsfältet i bladets nederkant.
 *
 * - Listan läses om var 10:e sekund när fliken syns, som i portalen. Det öppna
 *   samtalet läses med testchattens pollning (`samtalspollning`: var 4:e sekund i
 *   två minuter, sedan var 10:e, i högst 30 minuter, inga varv medan fliken är
 *   dold) så länge det är överlämnat, och en gång per läsning av listan annars
 *   (ett samtal agenten äger, eller ett som en kollega lämnat tillbaka).
 * - Svaret går som medarbetare (högst 4000 tecken, Ctrl+Enter skickar). Webbchatten
 *   hämtar det, WhatsApp, Messenger, Slack och Teams får det skickat, och för
 *   e-post sparas det bara i samtalet: vyn säger det före och efter sändningen.
 * - Lämna tillbaka (efter en bekräftelse) ger samtalet till supportagenten igen,
 *   och det lämnar listan.
 * - Ett samtal agenten fortfarande äger (`?samtal=` på en kund utan överlämning)
 *   går att svara i: svaret tar över det (SU-211).
 *
 * Läsrollen ser allt men svarar inte och lämnar inte tillbaka. Under ett kundbesök
 * stoppar proxyn båda (403 `impersonation_no_send`, `UTSKICK_VAGAR` i _auth.ts),
 * eftersom `chattar.py` inte läser `is_test` och ett svar hade nått kundens riktiga
 * slutkund; vyn stänger knapparna också och säger proxyns besked om det ändå kommer.
 * Beteendet följer portalens `support-webb/components/vyer/ChattarVy.tsx`;
 * logiken står i `lib/crm/overlamnade.ts`.
 */
export function OverlamnadeVy() {
  const { text, locale } = useLocale();
  const smal = useSmal();
  const enspalt = useEnspalt();
  const params = useSearchParams();
  const tal = useCallback((n: number) => n.toLocaleString(locale === "sv" ? "sv-SE" : "en-GB"), [locale]);

  // ---- Adressen: det öppna samtalet ---------------------------------------------------------
  const adressens = params?.get("samtal") ?? null;
  const [valt, setValt] = useState<string | null>(adressens);
  useEffect(() => setValt(adressens), [adressens]);
  // Det öppna samtalet just nu, för svar som kommer tillbaka efter att ett annat öppnats.
  const valtNu = useRef(valt);
  useEffect(() => {
    valtNu.current = valt;
  }, [valt]);
  const sattValt = useCallback((id: string | null) => {
    valtNu.current = id;
    setValt(id);
    sattParam("samtal", id);
  }, []);
  const [fokus, setFokus] = useState(false);
  const atervand = useRef<string | null>(null);
  useEffect(() => {
    const id = atervand.current;
    if (!id || valt) return;
    atervand.current = null;
    window.requestAnimationFrame(() => document.getElementById(id)?.focus());
  }, [valt]);

  // ---- Listan, läst om var 10:e sekund (SU-101) ----------------------------------------------
  const [chattar, setChattar] = useState<Chatt[] | null>(null);
  const [fel, setFel] = useState<unknown>(null);
  // Ökar vid varje hämtning: det öppna samtalet håller sin pollning igång så länge listan läses.
  const [puls, setPuls] = useState(0);
  const nr = useRef(0);
  const hamta = useCallback(async () => {
    const mitt = ++nr.current;
    try {
      const s = await arendeAnrop<{ chattar?: Chatt[] }>("/chattar");
      if (mitt !== nr.current) return;
      const lista = Array.isArray(s?.chattar) ? s.chattar : [];
      setChattar(lista);
      setFel(null);
      setPuls((n) => n + 1);
      meddelaOverlamnade(antalVantar(lista));
      // Rutan Pågår läser samma lista: räknaren hämtar inte själv medan vyn är öppen.
      meddelaOverlamnadeLista(lista);
    } catch (e) {
      if (mitt === nr.current) setFel(e);
    }
  }, []);
  useEffect(() => {
    const avmontera = vynMonterad();
    void hamta();
    const id = window.setInterval(() => {
      if (document.visibilityState === "visible") void hamta();
    }, UPPDATERA_MS);
    return () => {
      window.clearInterval(id);
      avmontera();
    };
  }, [hamta]);

  // ---- Urvalet --------------------------------------------------------------------------
  const [urval, setUrval] = useState<Urval>("alla");
  const alla = useMemo(() => sorterade(chattar ?? []), [chattar]);
  const antal: Record<Urval, number> = { alla: alla.length, vantar: antalVantar(alla), vilande: alla.length - antalVantar(alla) };
  const synliga = alla.filter((c) => urval === "alla" || (urval === "vantar") === vantar(c));

  // ---- Besked i listans huvud (återlämnat) ------------------------------------------------
  const [besked, setBesked] = useState<Localized | null>(null);

  const valj = (id: string, tangent: boolean) => {
    setFokus(enspalt || tangent);
    setBesked(null);
    sattValt(id);
  };

  const rad = (c: Chatt) => {
    const kanal = kanalnamn(c.channel);
    const orsak = orsakstext(c.overlamnad_orsak, c.orsak_text);
    return (
      <Tradrad
        key={c.customer_id}
        id={radId(c.customer_id)}
        namn={text(kundnamn(c.customer_name))}
        form="rund"
        tid={c.updated_at}
        utdrag={c.subject || text({ sv: "Utan ämne", en: "No subject" })}
        halvfet={vantar(c)}
        vald={valt === c.customer_id}
        onValj={(tangent) => valj(c.customer_id, tangent)}
        etiketter={
          <>
            <Lageetikett chatt={c} />
            {c.is_test ? <Badge variant="neutral" label={text({ sv: "Test", en: "Test" })} /> : null}
            {kanal ? <span className="text-[0.75rem] font-medium text-ink2">{text(kanal)}</span> : null}
            {orsak ? <span className="w-full truncate text-[0.75rem] text-ink-muted">{text(orsak)}</span> : null}
          </>
        }
      />
    );
  };

  const tomt = (
    <EmptyState
      isCompact
      icon={<Icon icon={HandHelping} size="lg" color="secondary" />}
      title={text({ sv: "Inga överlämnade samtal", en: "No handed-over conversations" })}
      description={text({
        sv: "När supportagenten lämnar över ett samtal till en människa hamnar det här, och du svarar kunden i samma chatt.",
        en: "When the support agent hands a conversation over to a person it lands here, and you reply to the customer in the same chat."
      })}
    />
  );

  const lista =
    fel && !chattar ? (
      <div className="p-4">
        <Felruta fel={fel} igen={<Button size="sm" label={text({ sv: "Försök igen", en: "Try again" })} onClick={() => void hamta()} />} />
      </div>
    ) : !chattar ? (
      <Tradskelett label={text({ sv: "Hämtar samtalen", en: "Loading the conversations" })} />
    ) : alla.length === 0 ? (
      <div className="px-3 py-10">{tomt}</div>
    ) : synliga.length === 0 ? (
      <div className="px-3 py-10">
        <EmptyState
          isCompact
          icon={<Icon icon={SearchX} size="lg" color="secondary" />}
          title={text({ sv: "Inget samtal i det här urvalet", en: "No conversation in this selection" })}
          actions={<Button size="sm" variant="secondary" label={text({ sv: "Visa alla samtal", en: "Show all conversations" })} onClick={() => setUrval("alla")} />}
        />
      </div>
    ) : (
      <ul className="flex flex-col gap-0.5" aria-label={text({ sv: "Överlämnade samtal, de som väntar först", en: "Handed-over conversations, waiting first" })}>
        {synliga.map(rad)}
      </ul>
    );

  const fot =
    chattar && alla.length > 0 ? (
      <div className="crm-raknefot flex-wrap" role="status">
        <span className="inline-flex shrink-0 items-center gap-1.5">
          <Prick ton="mossa" pulserar />
          <span className="crm-raknefot-etikett">{text({ sv: "Uppdateras live", en: "Updating live" })}</span>
        </span>
        <span>
          <span className="crm-raknefot-tal">{tal(antal.vantar)}</span>{" "}
          <span className="crm-raknefot-etikett">{text({ sv: "väntar på svar", en: "waiting for a reply" })}</span>
          {antal.vilande > 0 ? (
            <>
              <span className="crm-raknefot-etikett"> · </span>
              <span className="crm-raknefot-tal">{tal(antal.vilande)}</span> <span className="crm-raknefot-etikett">{text({ sv: "vilande", en: "dormant" })}</span>
            </>
          ) : null}
        </span>
      </div>
    ) : undefined;

  const huvud = (
    <div className="flex flex-col gap-2 px-2 pt-2 empty:hidden">
      <div role="status" aria-live="polite" className="empty:hidden">
        {besked ? (
          <Banner
            status="success"
            container="card"
            title={text(besked)}
            endContent={<Button size="sm" variant="ghost" label={text({ sv: "Stäng", en: "Close" })} onClick={() => setBesked(null)} />}
          />
        ) : null}
      </div>
      {fel && chattar ? <Felruta fel={fel} igen={<Button size="sm" label={text({ sv: "Försök igen", en: "Try again" })} onClick={() => void hamta()} />} /> : null}
    </div>
  );

  // ---- Höger: det öppna samtalet ---------------------------------------------------------
  const tillbaka = () => {
    if (valt) atervand.current = radId(valt);
    sattValt(null);
  };
  const valdRad = alla.find((c) => c.customer_id === valt) ?? null;
  const hoger = valt ? (
    <Samtal
      key={valt}
      id={valt}
      rad={valdRad}
      puls={puls}
      fokusera={fokus}
      tillbaka={enspalt ? tillbaka : null}
      stang={tillbaka}
      tips={text(smal ? TIPS_SMAL : TIPS)}
      andrad={() => void hamta()}
      aterlamnat={(id) => {
        // Beskedet står alltid i listans huvud. Samtalet stängs bara om det fortfarande är det öppna:
        // har ett annat öppnats medan svaret var på väg, får det stå kvar.
        setBesked({ sv: "Samtalet är tillbaka hos supportagenten. Den svarar kunden från nästa meddelande.", en: "The conversation is back with the support agent. It answers the customer from the next message." });
        if (valtNu.current !== id) {
          void hamta();
          return;
        }
        // Raden lämnar listan: fokus till grannen.
        const tillGrannen = grannfokus(document.getElementById(radId(id)), "button.crm-tradrad", ".crm-tradlista button.crm-tradrad");
        sattValt(null);
        void hamta().then(tillGrannen);
      }}
    />
  ) : (
    <Tradtom>
      <EmptyState
        icon={<Icon icon={HandHelping} size="lg" color="secondary" />}
        title={text({ sv: "Välj ett samtal i listan", en: "Pick a conversation in the list" })}
        description={text({
          sv: "Hela samtalet visas här, och du svarar kunden i samma chatt som hen sitter i.",
          en: "The whole conversation shows here, and you reply to the customer in the same chat they are in."
        })}
      />
    </Tradtom>
  );

  const ejAktiverad = arEjAktiverad(fel) && !chattar;
  const listansRad = !(enspalt && valt) && !ejAktiverad && Boolean(chattar?.length);
  const urvalen: Urval[] = ["alla", "vantar", "vilande"];

  return (
    <Sida
      objekt="overlamnade"
      rubrik={text({ sv: "Överlämnade", en: "Handed over" })}
      antal={chattar ? tal(alla.length) : undefined}
      atgarder={
        ejAktiverad ? undefined : (
          <Button
            variant="ghost"
            label={text({ sv: "Uppdatera", en: "Refresh" })}
            icon={<Icon icon={RefreshCw} size="sm" />}
            isIconOnly={smal || enspalt}
            tooltip={text({ sv: "Läser om listan", en: "Reloads the list" })}
            onClick={() => void hamta()}
          />
        )
      }
      utfyllnad="tavla"
      vyrad={
        !listansRad ? undefined : smal ? (
          <Selector
            label={text({ sv: "Urval", en: "Selection" })}
            isLabelHidden
            variant="secondary"
            size="md"
            value={urval}
            onChange={(x) => x && setUrval(x as Urval)}
            options={urvalen.map((u) => ({ value: u, label: `${text(URVAL[u])}  ${tal(antal[u])}` }))}
          />
        ) : (
          <Vyval value={urval} onChange={setUrval} label={text({ sv: "Urval", en: "Selection" })} val={urvalen.map((u) => ({ v: u, namn: text(URVAL[u]), antal: tal(antal[u]) }))} />
        )
      }
    >
      {ejAktiverad ? (
        <div className="p-4 sm:p-6">
          <ArbetsytanAktiveras yta={text({ sv: "Kundtjänst", en: "Customer service" })} />
        </div>
      ) : (
        <Tradvy
          oppen={valt != null}
          lista={
            <Tradlista etikett={text({ sv: "Överlämnade samtal", en: "Handed-over conversations" })} huvud={huvud} fot={fot}>
              {lista}
            </Tradlista>
          }
          trad={hoger}
        />
      )}
    </Sida>
  );
}

/**
 * Det öppna samtalet: huvudet med kunden, ämnet, kanalen och orsaken, hela
 * samtalet i chattvyns bubblor, och svarsfältet i nederkanten (SU-102, SU-103).
 *
 * Läsningen: medan samtalet är överlämnat går testchattens pollning
 * (`samtalspollning`, inga varv medan fliken är dold); annars, och när den
 * stannat efter 30 minuter, läses samtalet om en gång per läsning av listan
 * (`puls`, var 10:e sekund när fliken syns). Så syns ett nytt meddelande också
 * i ett samtal agenten äger (SU-211), och ett samtal som en kollega lämnar
 * tillbaka medan det står öppet säger det, med namn, ämne och kanal kvar från
 * listans senast kända rad.
 */
function Samtal({
  id,
  rad,
  puls,
  fokusera,
  tillbaka,
  stang,
  tips,
  andrad,
  aterlamnat
}: Readonly<{
  id: string;
  /** Listans rad: namnet, ämnet och kanalen, som samtalets eget svar inte bär. Null för ett samtal agenten äger. */
  rad: Chatt | null;
  puls: number;
  fokusera: boolean;
  tillbaka: (() => void) | null;
  /** Stänger samtalet och går till listan (ett samtal som inte finns). */
  stang: () => void;
  tips: string;
  andrad: () => void;
  aterlamnat: (id: string) => void;
}>) {
  const { text } = useLocale();
  const { arLasare, impersonation } = useDashboard();
  const lasratt = useSkrivratt("test");
  const rubrikId = `samtal-rubrik-${id}`;

  // Listans senast kända rad: står kvar när samtalet lämnar listan (en kollega lämnade tillbaka det).
  const [kandRad, setKandRad] = useState<Chatt | null>(rad);
  if (rad && rad !== kandRad) setKandRad(rad);
  const r = rad ?? kandRad;

  const [samtal, setSamtal] = useState<Chatt | null>(null);
  const [rader, setRader] = useState<Chattrad[]>([]);
  const [fel, setFel] = useState<unknown>(null);
  const [svar, setSvar] = useState("");
  const [pagar, setPagar] = useState<"svar" | "aterlamna" | null>(null);
  const [besked, setBesked] = useState<Leveransbesked | null>(null);
  const [fragaAterlamna, setFragaAterlamna] = useState(false);
  // Samtalet har varit överlämnat i den här vyn och står nu hos agenten: någon annan lämnade tillbaka det.
  const [tillbakalamnat, setTillbakalamnat] = useState(false);
  const sagsOverlamnat = useRef(false);
  // Listan läses om direkt när samtalet lämnats tillbaka någon annanstans, så att raden lämnar den med beskedet.
  const andradNu = useRef(andrad);
  useEffect(() => {
    andradNu.current = andrad;
  });
  useEffect(() => {
    if (tillbakalamnat) andradNu.current();
  }, [tillbakalamnat]);
  const levande = useRef(true);
  useEffect(() => {
    levande.current = true;
    return () => {
      levande.current = false;
    };
  }, []);

  const hamta = useCallback(async (): Promise<Chattdetalj | null> => {
    try {
      const d = await arendeAnrop<Chattdetalj>(`/chattar/${encodeURIComponent(id)}`);
      if (!levande.current) return null;
      const lageNu = d?.samtal?.lage ?? null;
      if (lageNu === "overlamnad") {
        sagsOverlamnat.current = true;
        setTillbakalamnat(false);
      } else if (lageNu && sagsOverlamnat.current) {
        setTillbakalamnat(true);
      }
      setSamtal(d?.samtal ?? null);
      setRader((nu) => sammanfogaRader(nu, Array.isArray(d?.meddelanden) ? d.meddelanden : []));
      setFel(null);
      return d;
    } catch (e) {
      if (levande.current) setFel(e);
      return null;
    }
  }, [id]);

  // Pollningen: en kedja, städad när samtalet stängs. Raderna läggs ihop i `hamta`. Inga varv medan fliken är dold.
  const pollning = useRef<ReturnType<typeof samtalspollning> | null>(null);
  useEffect(() => {
    const p = samtalspollning({
      // Pollningen läser bara om samtalet är överlämnat; raderna läggs ihop i `hamta`.
      hamta: async () => {
        const sv = samtalssvar(await hamta());
        return sv ? { overlamnad: sv.overlamnad } : null;
      },
      paSvar: () => {},
      klocka: { nu: () => Date.now(), satt: (gor, ms) => window.setTimeout(gor, ms), rensa: (t) => window.clearTimeout(t as number) },
      synlig: () => document.visibilityState === "visible"
    });
    pollning.current = p;
    return () => {
      p.stoppa();
      pollning.current = null;
    };
  }, [hamta]);

  // Första hämtningen; pollningen startar när samtalet är överlämnat.
  const [laddat, setLaddat] = useState(false);
  useEffect(() => {
    void hamta().then((d) => {
      if (!levande.current) return;
      setLaddat(true);
      if (samtalssvar(d)?.overlamnad) pollning.current?.starta();
    });
  }, [hamta]);
  // Listan har lästs om (var 10:e sekund när fliken syns): står pollningen stilla läses samtalet om en gång,
  // och blir det överlämnat startar pollningen. Ett överlämnat samtal vars pollning stannat startar den igen.
  const sistaPuls = useRef(puls);
  const lage0 = samtal?.lage ?? null;
  useEffect(() => {
    if (sistaPuls.current === puls) return;
    sistaPuls.current = puls;
    const p = pollning.current;
    if (!p || p.igang || !laddat) return;
    if (lage0 === "overlamnad") {
      p.starta();
      return;
    }
    void hamta().then((d) => {
      if (levande.current && samtalssvar(d)?.overlamnad) pollning.current?.starta();
    });
  }, [puls, lage0, laddat, hamta]);

  // Fokus till rubriken när samtalet öppnats med tangentbordet eller på telefon.
  useEffect(() => {
    if (fokusera && laddat) window.requestAnimationFrame(() => document.getElementById(rubrikId)?.focus());
  }, [fokusera, laddat, rubrikId]);

  const lage = samtal?.lage ?? r?.lage ?? "overlamnad";
  const far = ratt({ lasare: arLasare, besok: Boolean(impersonation), lage });
  const skal = arLasare ? (lasratt.skal ?? text(LASROLL_TEXT)) : impersonation ? text(BESOK_TEXT) : null;
  const kanalKod = r?.channel ?? null;
  const kanal = kanalnamn(kanalKod);
  const vag = leveransvag(kanalKod, r != null);

  async function skicka(t: string) {
    if (!far.svara || pagar || svarHinder(t)) return;
    const trimmad = t.trim();
    setPagar("svar");
    setBesked(null);
    try {
      const u = await arendeAnrop<Svarsutfall>(`/chattar/${encodeURIComponent(id)}/svar`, { method: "POST", body: JSON.stringify({ text: trimmad }) });
      if (!levande.current) return;
      const m = u?.message;
      if (m?.id) {
        setRader((nu) => sammanfogaRader(nu, [{ id: String(m.id), author: "human", content: m.content ?? trimmad, created_at: m.created_at ?? new Date().toISOString() }]));
      }
      // Fältet töms bara om det fortfarande står det som skickades: det som skrivits under tiden står kvar.
      setSvar((nu) => (nu === t ? "" : nu));
      setBesked(leveransbesked(u, kanalKod, r != null));
      andrad();
      const d = await hamta();
      if (samtalssvar(d)?.overlamnad) pollning.current?.starta();
    } catch (e) {
      // Texten står kvar i fältet, så att inget skrivet går förlorat.
      if (levande.current) setBesked({ ton: "fel", text: felText(e) });
    } finally {
      if (levande.current) setPagar(null);
    }
  }

  async function aterlamna() {
    if (!far.aterlamna || pagar) return;
    setPagar("aterlamna");
    setBesked(null);
    try {
      await arendeAnrop(`/chattar/${encodeURIComponent(id)}/aterlamna`, { method: "POST" });
      pollning.current?.stoppa();
      if (levande.current) {
        setFragaAterlamna(false);
        setPagar(null);
      }
      // Med samtalets id: föräldern stänger det bara om det fortfarande är det öppna.
      aterlamnat(id);
    } catch (e) {
      if (levande.current) {
        setFragaAterlamna(false);
        setBesked({ ton: "fel", text: felText(e) });
        setPagar(null);
      }
    }
  }

  const tillbakaKnapp = tillbaka ? { etikett: text({ sv: "Alla samtal", en: "All conversations" }), gor: tillbaka } : null;

  if (!laddat && !fel) {
    return (
      <Tradtom>
        <span className="text-[0.875rem] text-ink-muted" role="status">
          {text({ sv: "Hämtar samtalet", en: "Loading the conversation" })}
        </span>
      </Tradtom>
    );
  }
  if (!samtal) {
    // 404 är bestående (kunden eller samtalet finns inte): ingen omförsöksknapp, bara vägen tillbaka till listan.
    const finnsInte = fel instanceof CrmFel && fel.status === 404;
    return (
      <section aria-labelledby={rubrikId} className="absolute inset-0 flex flex-col">
        {tillbakaKnapp ? (
          <div className="px-4 pt-3 sm:px-5">
            <Button variant="ghost" size="sm" label={tillbakaKnapp.etikett} onClick={tillbakaKnapp.gor} />
          </div>
        ) : null}
        <div className="flex flex-1 items-center justify-center p-6">
          <div className="flex w-full max-w-lg flex-col gap-3">
            <h2 id={rubrikId} tabIndex={-1} className="sr-only">
              {text({ sv: "Samtalet", en: "The conversation" })}
            </h2>
            <Banner
              status="error"
              container="card"
              title={finnsInte ? text({ sv: "Samtalet finns inte.", en: "The conversation does not exist." }) : text({ sv: "Samtalet gick inte att hämta.", en: "The conversation could not be loaded." })}
              description={
                finnsInte
                  ? text({
                      sv: `${felText(fel).sv} Länken kan vara fel, eller så har samtalet tagits bort.`,
                      en: `${felText(fel).en} The link may be wrong, or the conversation has been removed.`
                    })
                  : fel
                    ? text(felText(fel))
                    : undefined
              }
              endContent={
                finnsInte ? (
                  tillbakaKnapp ? undefined : (
                    <Button size="sm" variant="secondary" label={text({ sv: "Till listan", en: "To the list" })} onClick={stang} />
                  )
                ) : (
                  <Button size="sm" label={text({ sv: "Försök igen", en: "Try again" })} onClick={() => void hamta()} />
                )
              }
            />
          </div>
        </div>
      </section>
    );
  }

  const overlamnad = samtal.lage === "overlamnad";
  const orsak = overlamnad ? orsakstext(samtal.overlamnad_orsak, samtal.orsak_text) : null;
  const namn = r ? text(kundnamn(r.customer_name)) : text({ sv: "Kunden", en: "The customer" });

  const inlagg: Chattinlagg[] = flode(rader, samtal).map((i, n): Chattinlagg => {
    if (i.slag === "overlamning") {
      return { id: `overlamning-${n}`, slag: "system", text: text({ sv: "Här lämnade supportagenten över samtalet till en människa.", en: "Here the support agent handed the conversation over to a person." }) };
    }
    const rr = i.rad;
    const vem = avsandare(rr.author);
    // En avsändare vyn inte känner är ett systeminlägg utan avsändare, aldrig kunden.
    if (!vem) return { id: rr.id, slag: "system", text: rr.content };
    const tid = rr.created_at ? <Timestamp timezoneID={TIDSZON} value={rr.created_at} format="date_time" color="secondary" size="xsm" /> : null;
    if (rr.author === "human") return { id: rr.id, slag: "medarbetare", text: rr.content, meta: tid };
    // Bubblan säger redan vem som skrev till skärmläsaren ("Kunden skrev:"), så namnet här läses inte upp en gång till.
    const meta = (
      <span className="inline-flex flex-wrap items-baseline gap-x-1.5">
        <span aria-hidden="true" className="font-medium text-ink2">
          {text(vem)}
        </span>
        {tid}
      </span>
    );
    return rr.author === "agent" ? { id: rr.id, slag: "agent", text: rr.content, meta } : { id: rr.id, slag: "kund", text: rr.content, meta };
  });

  const huvud = (
    <div className="border-b border-ink/[0.08]">
      <Tradhuvud
        rubrikId={rubrikId}
        namn={namn}
        tillbaka={tillbakaKnapp}
        under={
          <span className="flex flex-wrap items-center gap-x-2 gap-y-1 text-[0.8125rem] text-ink2">
            <span className="min-w-0 break-words">{r?.subject || text({ sv: "Utan ämne", en: "No subject" })}</span>
            {overlamnad ? <Lageetikett chatt={samtal} /> : <Badge variant="neutral" label={text({ sv: "Agenten svarar", en: "The agent is answering" })} />}
            {r?.is_test ? <Badge variant="neutral" label={text({ sv: "Test", en: "Test" })} /> : null}
            {kanal ? <span>{text({ sv: `Kanal: ${kanal.sv}`, en: `Channel: ${kanal.en}` })}</span> : null}
          </span>
        }
        atgarder={
          overlamnad ? (
            <Button
              variant="secondary"
              size="sm"
              label={text({ sv: "Lämna tillbaka till agenten", en: "Hand back to the agent" })}
              icon={<Icon icon={CornerUpLeft} size="sm" />}
              isLoading={pagar === "aterlamna"}
              isDisabled={!far.aterlamna || pagar != null}
              tooltip={skal ?? text({ sv: "Supportagenten svarar kunden igen från nästa meddelande.", en: "The support agent answers the customer again from the next message." })}
              onClick={() => setFragaAterlamna(true)}
            />
          ) : undefined
        }
      />
      <div className="flex flex-col gap-2 px-4 pb-3 sm:px-5 empty:hidden">
        {orsak ? (
          <p className="text-[0.8125rem] leading-5 text-ink2">
            <span className="font-medium text-ink">{text({ sv: "Överlämnat:", en: "Handed over:" })}</span> {text(orsak)}
          </p>
        ) : null}
        {overlamnad && !vantar(samtal) ? (
          <p className="text-[0.8125rem] leading-5 text-ink-muted">
            {/* Backenden (support_agent.ar_overlamnat): efter 24 timmar utan rörelse äger ingen människa samtalet
                längre, och agenten svarar på nästa meddelande. Portalens rad sade tvärtom. */}
            {text({
              sv: "Vilande: samtalet har legat stilla i mer än 24 timmar. Skriver kunden igen svarar supportagenten.",
              en: "Dormant: the conversation has been idle for more than 24 hours. If the customer writes again, the support agent answers."
            })}
          </p>
        ) : null}
        {!overlamnad ? (
          tillbakalamnat ? (
            <Banner
              status="info"
              container="card"
              title={text({ sv: "Samtalet har lämnats tillbaka till supportagenten", en: "The conversation has been handed back to the support agent" })}
              description={text({
                sv: "Någon annan lämnade tillbaka det medan du hade det öppet, och det har lämnat listan. Supportagenten svarar kunden från nästa meddelande. Svarar du här tar du över samtalet igen.",
                en: "Someone else handed it back while you had it open, and it has left the list. The support agent answers the customer from the next message. If you reply here you take over the conversation again."
              })}
            />
          ) : (
            <Banner
              status="info"
              container="card"
              title={text({ sv: "Supportagenten svarar i det här samtalet", en: "The support agent is answering this conversation" })}
              description={text({
                sv: "Svarar du tar du över samtalet, och det står som överlämnat i 24 timmar från ditt senaste svar.",
                en: "If you reply you take over the conversation, and it stays handed over for 24 hours from your latest reply."
              })}
            />
          )
        ) : null}
        <div role="status" aria-live="polite" className="empty:hidden">
          {besked ? (
            <Banner
              status={besked.ton === "ok" ? "success" : besked.ton === "info" ? "info" : "error"}
              container="card"
              title={text(besked.text)}
              endContent={<Button size="sm" variant="ghost" label={text({ sv: "Stäng", en: "Close" })} onClick={() => setBesked(null)} />}
            />
          ) : null}
        </div>
        {fel ? <Felruta fel={fel} igen={<Button size="sm" label={text({ sv: "Försök igen", en: "Try again" })} onClick={() => void hamta()} />} /> : null}
      </div>
    </div>
  );

  // Platshållaren och raden vid fältet säger vart svaret tar vägen, före sändningen.
  const platshallare =
    vag === "kanal" && kanal
      ? text({ sv: `Svaret skickas till kunden i ${kanal.sv}.`, en: `The reply is sent to the customer in ${kanal.en}.` })
      : vag === "chattfonster"
        ? text({ sv: "Svaret visas i kundens chattfönster.", en: "The reply shows in the customer's chat window." })
        : vag === "ingen"
          ? text({ sv: "Svaret sparas i samtalet men skickas inte till kunden.", en: "The reply is saved in the conversation but not sent to the customer." })
          : text({ sv: "Skriv ditt svar till kunden.", en: "Write your reply to the customer." });
  const radVidFaltet = vag === "ingen" ? `${text(foreSandning(kanalKod))} ${tips}` : tips;

  return (
    <section aria-labelledby={rubrikId} className="absolute inset-0 flex flex-col">
      <Chattvy
        etikett={text({ sv: `Samtalet med ${namn}`, en: `The conversation with ${namn}` })}
        ovanfor={huvud}
        inlagg={inlagg}
        vantar={null}
        tomt={<p className="m-auto text-[0.875rem] text-ink-muted">{text({ sv: "Samtalet har inga meddelanden.", en: "The conversation has no messages." })}</p>}
        varde={svar}
        onVarde={setSvar}
        onSkicka={(t) => void skicka(t)}
        upptagen={pagar != null}
        avstangd={far.svara ? null : skal}
        maxLangd={MAX_SVAR}
        faltEtikett={text({ sv: "Ditt svar", en: "Your reply" })}
        platshallare={platshallare}
        skickaMed="ctrl"
        rader={3}
        tips={radVidFaltet}
      />
      <AlertDialog
        isOpen={fragaAterlamna}
        onOpenChange={(o) => !o && pagar !== "aterlamna" && setFragaAterlamna(false)}
        title={text({ sv: "Lämna tillbaka samtalet till supportagenten?", en: "Hand the conversation back to the support agent?" })}
        description={text({
          sv: "Supportagenten svarar kunden igen från nästa meddelande, och det överlämnade ärendet markeras som löst. Samtalet lämnar listan Överlämnade.",
          en: "The support agent answers the customer again from the next message, and the handed-over case is marked as resolved. The conversation leaves the Handed over list."
        })}
        actionLabel={text({ sv: "Lämna tillbaka", en: "Hand back" })}
        cancelLabel={text({ sv: "Avbryt", en: "Cancel" })}
        isActionLoading={pagar === "aterlamna"}
        onAction={() => void aterlamna()}
      />
    </section>
  );
}
