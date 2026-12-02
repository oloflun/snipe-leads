/**
 * Överlämnade samtal i Kundtjänst (`/crm/kundtjanst/overlamnade`, steg 5.9,
 * SU-101 till SU-104 och SU-211): logiken utan gränssnitt, prövad i
 * overlamnade.test.ts. Inga `@/`-importer, så att rotens testkörare kan läsa filen.
 *
 * Beteendet är supportportalens `support-webb/components/vyer/ChattarVy.tsx`;
 * svarens form är backendens (`snajp-support/app/api/chattar.py`, som läser
 * `storage.list_chat_handovers` och `agent/overlamning.py`). Inget här avgör
 * något backenden avgör: vilka samtal som är överlämnade, om ett samtal är
 * vilande (`aktiv`) och vad ett svar gör med samtalet står i svaret.
 */

/** Text på båda språken (samma form som `Localized` i lib/i18n.tsx). */
export type Text = { sv: string; en: string };

/** En rad ur `GET /api/chattar` (`list_chat_handovers` med `orsak_text` och `aktiv`). */
export type Chatt = {
  customer_id: string;
  customer_name?: string | null;
  subject?: string | null;
  category?: string | null;
  /** web, email, whatsapp, messenger, slack eller teams. */
  channel?: string | null;
  is_test?: boolean | null;
  overlamnad_orsak?: string | null;
  orsak_text?: string | null;
  overlamnad_at?: string | null;
  updated_at?: string | null;
  /** `overlamnad` i listan; `agent` för ett samtal agenten äger (SU-211). */
  lage?: string | null;
  /** Falskt när samtalet legat stilla längre än giltighetstiden: då svarar agenten igen. */
  aktiv?: boolean;
};

/** En rad i samtalsutskriften (`overlamning.samtalsutskrift`). */
export type Chattrad = {
  id: string;
  author: "customer" | "agent" | "human";
  content: string;
  created_at?: string | null;
  ticket_id?: string | null;
};

/** `GET /api/chattar/{customer_id}`. */
export type Chattdetalj = { samtal: Chatt; meddelanden: Chattrad[] };

/** `POST /api/chattar/{customer_id}/svar` (201). */
export type Svarsutfall = {
  message?: Partial<Chattrad> & { id?: string; content?: string; created_at?: string | null; author?: string | null };
  ticket_id?: string;
  /** null: webbchatten (hämtar själv). true: skickat i kanalen. false: sparat men inte levererat. */
  levererat?: boolean | null;
  leveransfel?: string | null;
};

/** Listan och det öppna samtalet läses om var 10:e sekund, som i portalen (SU-101, SU-102). */
export const UPPDATERA_MS = 10_000;

/** Backendens gräns för ett medarbetarsvar (`schemas.MedarbetarsvarRequest`). */
export const MAX_SVAR = 4000;

// ---------------------------------------------------------------------------
// Raden: kanal, namn, orsak, läge
// ---------------------------------------------------------------------------

const KANALER: Record<string, Text> = {
  whatsapp: { sv: "WhatsApp", en: "WhatsApp" },
  messenger: { sv: "Messenger", en: "Messenger" },
  slack: { sv: "Slack", en: "Slack" },
  teams: { sv: "Teams", en: "Teams" },
  email: { sv: "E-post", en: "Email" }
};

/**
 * Kanalens namn, eller null för webbchatten (som hämtar svaret själv och inte
 * får någon etikett i portalen) och för en kanal vyn inte känner.
 */
export function kanalnamn(kanal: string | null | undefined): Text | null {
  return kanal && Object.prototype.hasOwnProperty.call(KANALER, kanal) ? KANALER[kanal] : null;
}

const BESOKARE: Text = { sv: "Webbesökare", en: "Web visitor" };

/** Namnen chattfönstret själv sätter (components/snajp/SupportChat.tsx), med sitt par. */
const FONSTRETS_NAMN: Record<string, Text> = {
  Webbesökare: BESOKARE,
  Testchatt: { sv: "Testchatt", en: "Test chat" }
};

/** Chattens sessionsadress (`<session>@session.snajp.se`): en hemlighet, visas aldrig. */
const SESSIONSADRESS = /@session\.snajp\.se\s*$/i;

/**
 * Kundens namn i listan och i samtalets huvud. Utan namn, med chattfönstrets
 * platshållare eller med en sessionsadress är kunden en webbesökare: den som
 * känner sessionsadressen kan läsa samtalet, så den står aldrig i vyn.
 */
export function kundnamn(namn: string | null | undefined): Text {
  const t = (namn ?? "").trim();
  if (!t || SESSIONSADRESS.test(t)) return BESOKARE;
  if (Object.prototype.hasOwnProperty.call(FONSTRETS_NAMN, t)) return FONSTRETS_NAMN[t];
  return { sv: t, en: t };
}

/** Orsakerna i klartext (`agent/support_regler.ORSAKER`), med sitt par. */
const ORSAKER: Record<string, Text> = {
  kund_bad_om_manniska: { sv: "Kunden bad om att få prata med en människa.", en: "The customer asked to talk to a person." },
  utanfor_amnesomradet: {
    sv: "Frågan ligger utanför det agenten är inställd att hjälpa till med.",
    en: "The question is outside what the agent is set up to help with."
  },
  utanfor_kunskapsbasen: { sv: "Kunskapsbasen saknar svar på en tydlig fråga.", en: "The knowledge base has no answer to a clear question." },
  fortydligandetak: { sv: "Agenten fick inte ihop ett svar trots förtydliganden.", en: "The agent could not put an answer together despite clarifications." },
  sakerhet: {
    sv: "Känsligt ärende: pengar, juridik, personuppgifter eller missnöje.",
    en: "Sensitive case: money, legal matters, personal data or dissatisfaction."
  },
  pahopp: { sv: "Samtalet avbröts efter hot eller påhopp.", en: "The conversation was stopped after threats or abuse." },
  modellbedomning: { sv: "Eskaleringsbedömningen krävde en människa.", en: "The escalation assessment called for a person." },
  medarbetare_tog_over: { sv: "En medarbetare tog över samtalet.", en: "A team member took over the conversation." }
};

/** Inga tankstreck i gränssnittets text (INV-UI-001): ett tankstreck mellan två led blir ett kommatecken. */
const utanTankstreck = (s: string) => s.replace(/\s+—\s+/g, ", ");

/**
 * Överlämningens orsak: den kända koden på båda språken, annars backendens
 * text (`orsak_text`) med en engelsk reserv. Null utan både kod och text.
 */
export function orsakstext(kod: string | null | undefined, text: string | null | undefined): Text | null {
  if (kod && Object.prototype.hasOwnProperty.call(ORSAKER, kod)) return ORSAKER[kod];
  const t = (text ?? "").trim();
  return t ? { sv: utanTankstreck(t), en: "Handed over to a person." } : null;
}

/** Väntar kunden på en människa? Backendens `aktiv`; utan fältet väntar den, som backenden räknar ett läge utan tid. */
export function vantar(c: Pick<Chatt, "aktiv">): boolean {
  return c.aktiv !== false;
}

/** Antalet samtal där kunden väntar (räknaren på menyposten). */
export function antalVantar(lista: readonly Pick<Chatt, "aktiv">[]): number {
  return lista.filter(vantar).length;
}

const tidMs = (iso: string | null | undefined): number | null => {
  if (!iso) return null;
  const t = new Date(iso).getTime();
  return Number.isFinite(t) ? t : null;
};

/**
 * Listans ordning: de som väntar först, sedan de vilande; inom varje grupp
 * senast uppdaterade först (backendens ordning). Ett samtal utan tid står sist
 * i sin grupp. Portalen visar bara backendens ordning; här står de som väntar
 * överst, så att de inte göms under vilande samtal.
 */
export function sorterade<T extends Pick<Chatt, "aktiv" | "updated_at">>(lista: readonly T[]): T[] {
  return lista
    .map((c, i) => ({ c, i }))
    .sort((a, b) => {
      const va = vantar(a.c) ? 0 : 1;
      const vb = vantar(b.c) ? 0 : 1;
      if (va !== vb) return va - vb;
      const ta = tidMs(a.c.updated_at);
      const tb = tidMs(b.c.updated_at);
      if (ta !== tb) return (tb ?? -Infinity) - (ta ?? -Infinity);
      return a.i - b.i;
    })
    .map((x) => x.c);
}

// ---------------------------------------------------------------------------
// Samtalet
// ---------------------------------------------------------------------------

const AVSANDARE: Record<Chattrad["author"], Text> = {
  customer: { sv: "Kunden", en: "The customer" },
  agent: { sv: "Supportagenten", en: "The support agent" },
  human: { sv: "Medarbetare", en: "Team member" }
};

/** Vem som skrev raden (SU-102). */
export function avsandare(author: Chattrad["author"]): Text {
  return AVSANDARE[author] ?? AVSANDARE.customer;
}

/**
 * Raderna som redan står, med de hämtade: en rad per id (den hämtade vinner),
 * i tidsordning. En rad utan tid står sist; lika tider behåller sin ordning.
 * Så läggs medarbetarens eget svar (ur POST-svaret) och pollningens nästa
 * hämtning ihop utan att något står två gånger.
 */
export function sammanfogaRader(nu: readonly Chattrad[], hamtade: readonly Chattrad[]): Chattrad[] {
  const perId = new Map<string, Chattrad>();
  const ordning: string[] = [];
  for (const r of [...nu, ...hamtade]) {
    if (!perId.has(r.id)) ordning.push(r.id);
    perId.set(r.id, r);
  }
  return ordning
    .map((id, i) => ({ r: perId.get(id) as Chattrad, i }))
    .sort((a, b) => {
      const ta = tidMs(a.r.created_at) ?? Infinity;
      const tb = tidMs(b.r.created_at) ?? Infinity;
      return ta === tb ? a.i - b.i : ta - tb;
    })
    .map((x) => x.r);
}

/** Ett inlägg i samtalets flöde: en rad, eller markeringen där samtalet lämnades över. */
export type Flodesinlagg = { slag: "rad"; rad: Chattrad } | { slag: "overlamning" };

/**
 * Samtalet med överlämningen på sin plats (SU-102): markeringen står före den
 * första raden som skrevs efter `overlamnad_at`. Bara i ett överlämnat samtal
 * med känd tidpunkt; aldrig på en gissad plats.
 */
export function flode(rader: readonly Chattrad[], samtal: Pick<Chatt, "lage" | "overlamnad_at">): Flodesinlagg[] {
  const ut: Flodesinlagg[] = rader.map((rad) => ({ slag: "rad", rad }));
  const nar = samtal.lage === "overlamnad" ? tidMs(samtal.overlamnad_at) : null;
  if (nar == null) return ut;
  const index = rader.findIndex((r) => (tidMs(r.created_at) ?? Infinity) > nar);
  ut.splice(index < 0 ? ut.length : index, 0, { slag: "overlamning" });
  return ut;
}

/**
 * Samtalet i den form pollningen i `lib/crm/chatt.ts` (`samtalspollning`) läser:
 * överlämnat så länge backenden säger det. Ett samtal som lämnats tillbaka
 * någon annanstans stoppar pollningen.
 */
export function samtalssvar(d: Chattdetalj | null): { overlamnad: boolean; meddelanden: Chattrad[] } | null {
  if (!d) return null;
  return { overlamnad: (d.samtal?.lage ?? "overlamnad") === "overlamnad", meddelanden: Array.isArray(d.meddelanden) ? d.meddelanden : [] };
}

// ---------------------------------------------------------------------------
// Svaret och vad som får göras
// ---------------------------------------------------------------------------

/** Varför svaret inte kan skickas som det står. */
export function svarHinder(text: string): "tom" | "for_lang" | null {
  const t = text.trim();
  if (!t) return "tom";
  return t.length > MAX_SVAR ? "for_lang" : null;
}

/**
 * Vad den som tittar får göra i ett samtal. Läsrollen skriver ingenting (proxyn
 * svarar 403 på varje POST, SU-200). Under ett kundbesök märker proxyn
 * skrivningen som test, men `chattar.py` läser inte `is_test`: svaret hade
 * sparats i kundens riktiga samtal och nått slutkunden (webbchatten hämtar det,
 * en kanal får det skickat), och en återlämning hade lämnat det riktiga samtalet
 * till agenten. Båda är därför stängda under besöket. Ett samtal agenten
 * äger (SU-211) har inget att lämna tillbaka.
 */
export function ratt({ lasare, besok, lage }: { lasare: boolean; besok: boolean; lage: string | null | undefined }): { svara: boolean; aterlamna: boolean } {
  if (lasare || besok) return { svara: false, aterlamna: false };
  return { svara: true, aterlamna: lage === "overlamnad" };
}

/**
 * Beskedet efter ett svar (SU-103). Webbchatten hämtar själv och får inget
 * besked; en kanal säger om svaret kom fram. Leveransfelet är kanalens egen
 * svenska mening och står bara i den svenska texten.
 */
export function leveransbesked(utfall: Pick<Svarsutfall, "levererat" | "leveransfel"> | null | undefined, kanal: string | null | undefined): { ok: boolean; text: Text } | null {
  const k = kanalnamn(kanal) ?? { sv: "kundens kanal", en: "the customer's channel" };
  if (utfall?.levererat === true) return { ok: true, text: { sv: `Skickat till kunden i ${k.sv}.`, en: `Sent to the customer in ${k.en}.` } };
  if (utfall?.levererat === false) {
    const fel = (utfall.leveransfel ?? "").trim();
    return {
      ok: false,
      text: {
        sv: `Svaret är sparat men nådde inte kunden i ${k.sv}.${fel ? ` ${utanTankstreck(fel)}` : ""}`,
        en: `The reply is saved but did not reach the customer in ${k.en}.`
      }
    };
  }
  return null;
}

/** Backendens meningar från `chattar.py` och `overlamning.py`, med sitt par. */
const KANDA_FEL: Record<string, string> = {
  "Svaret är tomt.": "The reply is empty.",
  "Kunden har inget samtal att svara i.": "The customer has no conversation to reply in.",
  "Det överlämnade ärendet finns inte längre.": "The handed-over case no longer exists.",
  "Samtalet finns inte.": "The conversation does not exist."
};

/** En svensk mening från backenden på båda språken: den kända engelskan, annars en reserv. */
export function svarsfel(sv: string): Text {
  const t = sv.trim();
  if (Object.prototype.hasOwnProperty.call(KANDA_FEL, t)) return { sv: t, en: KANDA_FEL[t] };
  return { sv: utanTankstreck(t), en: "Something went wrong. Try again in a moment." };
}
