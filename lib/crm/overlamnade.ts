/**
 * Överlämnade samtal i Kundtjänst (`/dashboard/support/overlamnade`, steg 5.9,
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

/**
 * En rad i samtalsutskriften (`overlamning.samtalsutskrift`). Backenden lämnar
 * bara customer, agent och human, men vyn litar inte på det: en okänd avsändare
 * ritas som ett systeminlägg (`avsandare` ger null), aldrig som kunden.
 */
export type Chattrad = {
  id: string;
  author: string;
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

/**
 * Listan läses om var 10:e sekund när fliken syns, som i portalen (SU-101). Det
 * öppna samtalet har egen takt: pollningen i `lib/crm/chatt.ts` (`samtalspollning`,
 * var 4:e sekund i två minuter, sedan var 10:e, i högst 30 minuter, inga varv
 * medan fliken är dold) så länge det är överlämnat, och en hämtning per läsning
 * av listan annars (SU-102, SU-211).
 */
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

const AVSANDARE: Record<"customer" | "agent" | "human", Text> = {
  customer: { sv: "Kunden", en: "The customer" },
  agent: { sv: "Supportagenten", en: "The support agent" },
  human: { sv: "Medarbetare", en: "Team member" }
};

/** Vem som skrev raden (SU-102), eller null för en avsändare vyn inte känner: den ritas som ett systeminlägg. */
export function avsandare(author: string | null | undefined): Text | null {
  return author && Object.prototype.hasOwnProperty.call(AVSANDARE, author) ? AVSANDARE[author as keyof typeof AVSANDARE] : null;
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
 * svarar 403 på varje POST, SU-200). Under ett kundbesök stoppar proxyn både
 * svaret och återlämningen (`UTSKICK_VAGAR` i app/api/snajp-support/_auth.ts,
 * 403 `impersonation_no_send`): `chattar.py` läser inte `is_test`, så ett svar
 * hade nått kundens riktiga slutkund. Vyn stänger knapparna också, så att ingen
 * trycker på något som ändå nekas. Ett samtal agenten äger (SU-211) har inget
 * att lämna tillbaka.
 */
export function ratt({ lasare, besok, lage }: { lasare: boolean; besok: boolean; lage: string | null | undefined }): { svara: boolean; aterlamna: boolean } {
  if (lasare || besok) return { svara: false, aterlamna: false };
  return { svara: true, aterlamna: lage === "overlamnad" };
}

/**
 * Vart ett medarbetarsvar tar vägen (`kanaler/leverans.py`): webbchatten hämtar
 * det själv (`chattfonster`, också utan kanal), WhatsApp, Messenger, Slack och
 * Teams får det skickat (`kanal`, de som har en adapter i `kanaler.ADAPTRAR`),
 * och för e-post och varje annan kanal utan adapter sparas det bara i samtalet
 * (`ingen`): backenden svarar då `levererat: null`, precis som för webbchatten.
 * `okand`: samtalets rad har aldrig synts (ett samtal agenten äger), så kanalen
 * är okänd och vyn lovar ingenting.
 */
export type Leveransvag = "chattfonster" | "kanal" | "ingen" | "okand";

const LEVERERANDE = new Set(["whatsapp", "messenger", "slack", "teams"]);

export function leveransvag(kanal: string | null | undefined, kand = true): Leveransvag {
  if (!kand) return "okand";
  if (!kanal || kanal === "web") return "chattfonster";
  return LEVERERANDE.has(kanal) ? "kanal" : "ingen";
}

/** Kanaladaptrarnas kända felmeningar (`kanaler/meta.py`, `slack.py`, `teams.py`), med sitt par. */
const LEVERANSFEL: Record<string, string> = {
  "Det har gått mer än 24 timmar sedan kundens senaste meddelande. WhatsApp tillåter då bara godkända mallmeddelanden, inte fritt svar.":
    "More than 24 hours have passed since the customer's latest message. WhatsApp then only allows approved template messages, not a free reply.",
  "Messenger tillåter inte svar så långt efter kundens senaste meddelande.": "Messenger does not allow a reply this long after the customer's latest message.",
  "Åtkomsttoken har gått ut eller dragits tillbaka. Skapa en ny i Meta-appen.": "The access token has expired or been revoked. Create a new one in the Meta app.",
  "Appen saknar behörighet för det här anropet.": "The app lacks permission for this call.",
  "Meddelandet gick inte att leverera till mottagaren.": "The message could not be delivered to the recipient.",
  "Mottagarens nummer finns inte på tillåtelselistan (testnummer).": "The recipient's number is not on the allow list (test number).",
  "Mottagaren kan inte ta emot meddelanden från sidan just nu.": "The recipient cannot receive messages from the page right now.",
  "Åtkomsttoken saknas för anslutningen.": "The connection has no access token.",
  "Bot-token är ogiltig.": "The bot token is invalid.",
  "Bot-token saknas.": "The bot token is missing.",
  "Bot-token saknas för anslutningen.": "The connection has no bot token.",
  "Bot-token hör till en app som tagits bort eller inaktiverats.": "The bot token belongs to an app that has been removed or deactivated.",
  "Bot-token har dragits tillbaka.": "The bot token has been revoked.",
  "Kanalen finns inte, eller så är boten inte medlem i den.": "The channel does not exist, or the bot is not a member of it.",
  "Boten är inte medlem i kanalen.": "The bot is not a member of the channel.",
  "Appen saknar behörighet (scope) för anropet.": "The app lacks permission (scope) for the call.",
  "Slack begränsar anropen just nu. Försök igen om en stund.": "Slack is limiting calls right now. Try again in a moment.",
  "Teams nekade boten att skriva i konversationen.": "Teams refused to let the bot write in the conversation.",
  "Kontakten saknar en giltig Teams-adress. Kunden behöver skriva till boten först.": "The contact has no valid Teams address. The customer needs to write to the bot first.",
  "Botens klienthemlighet saknas.": "The bot's client secret is missing."
};

/** Adaptrarnas meningar med ett värde i (`leverans.py`, `slack.py`, `meta.py`, `teams.py`). */
const LEVERANSFEL_MONSTER: [RegExp, (m: RegExpMatchArray) => string][] = [
  [/^Kunden har ingen aktiv (\S+)-anslutning att svara i\. Är kanalen avstängd eller borttagen\?$/, (m) => `The customer has no active ${m[1]} connection to reply in. Is the channel turned off or removed?`],
  [/^Slack avvisade anropet \((.+)\)\.$/, (m) => `Slack rejected the call (${m[1]}).`],
  [/^Slack svarade (\d+) utan läsbart svar\.$/, (m) => `Slack answered ${m[1]} without a readable reply.`],
  [/^Meta svarade (\d+): ([\s\S]*)$/, (m) => `Meta answered ${m[1]}: ${m[2]}`],
  [/^Teams svarade (\d+)\.$/, (m) => `Teams answered ${m[1]}.`],
  [/^(Meta|Slack|Teams) gick inte att nå \((.+)\)\.$/, (m) => `${m[1]} could not be reached (${m[2]}).`],
  [/^Kanalens nycklar gick inte att läsa: /, () => "The channel's keys could not be read."],
  [/^Microsoft gav ingen token för boten/, () => "Microsoft gave the bot no token."]
];

/**
 * Kanalens felmening (`leveransfel`, alltid svensk) på båda språken: den kända
 * engelskan, annars en engelsk mening som säger att kanalen avvisade svaret.
 */
export function leveransfelText(fel: string): Text {
  const t = fel.trim();
  const sv = utanTankstreck(t);
  if (Object.prototype.hasOwnProperty.call(LEVERANSFEL, t)) return { sv, en: LEVERANSFEL[t] };
  for (const [monster, en] of LEVERANSFEL_MONSTER) {
    const m = t.match(monster);
    if (m) return { sv, en: en(m) };
  }
  return { sv, en: "The channel turned the reply down." };
}

/** Beskedet efter ett svar: `ok` (det kom fram), `info` (sparat men inte skickat) eller `fel` (kanalen tog inte emot det). */
export type Leveransbesked = { ton: "ok" | "info" | "fel"; text: Text };

/**
 * Beskedet efter ett svar (SU-103), efter backendens `levererat` och samtalets
 * kanal. Webbchatten hämtar själv, en kanal med adapter säger om svaret kom
 * fram, och e-post (eller en annan kanal utan adapter) får svaret bara sparat:
 * beskedet säger det och var kunden ska få sitt svar i stället. Utfallet sparas
 * inte i backenden, så efter en omladdning syns det inte längre.
 */
export function leveransbesked(
  utfall: Pick<Svarsutfall, "levererat" | "leveransfel"> | null | undefined,
  kanal: string | null | undefined,
  kand = true
): Leveransbesked {
  const k = kanalnamn(kanal) ?? { sv: "kundens kanal", en: "the customer's channel" };
  if (utfall?.levererat === true) return { ton: "ok", text: { sv: `Skickat till kunden i ${k.sv}.`, en: `Sent to the customer in ${k.en}.` } };
  if (utfall?.levererat === false) {
    const fel = (utfall.leveransfel ?? "").trim();
    const orsak = fel ? leveransfelText(fel) : null;
    return {
      ton: "fel",
      text: {
        sv: `Svaret är sparat men nådde inte kunden i ${k.sv}.${orsak ? ` ${orsak.sv}` : ""}`,
        en: `The reply is saved but did not reach the customer in ${k.en}.${orsak ? ` ${orsak.en}` : ""}`
      }
    };
  }
  const vag = leveransvag(kanal, kand);
  if (vag === "chattfonster") return { ton: "ok", text: { sv: "Svaret står i kundens chattfönster.", en: "The reply shows in the customer's chat window." } };
  if (vag === "okand") {
    return {
      ton: "info",
      text: {
        sv: "Svaret är sparat i samtalet. Skrev kunden i webbchatten står det i chattfönstret, men e-post skickas inte härifrån.",
        en: "The reply is saved in the conversation. If the customer wrote in the web chat it shows in the chat window, but email is not sent from here."
      }
    };
  }
  return { ton: "info", text: utanLeverans(kanal) };
}

/** Beskedet för ett samtal vars svar inte skickas någonstans (e-post och kanaler utan adapter). */
export function utanLeverans(kanal: string | null | undefined): Text {
  return kanal === "email"
    ? {
        sv: "Svaret är sparat i samtalet men skickades inte till kunden. Svara kunden från er e-post.",
        en: "The reply is saved in the conversation but was not sent to the customer. Reply to the customer from your email."
      }
    : {
        sv: "Svaret är sparat i samtalet men skickades inte till kunden. Svara kunden i kanalen hen skrev i.",
        en: "The reply is saved in the conversation but was not sent to the customer. Reply to the customer in the channel they wrote in."
      };
}

/**
 * Raden vid fältet FÖRE sändningen, när svaret inte når kunden härifrån (e-post och
 * kanaler utan adapter). Platshållaren säger att svaret bara sparas; raden säger var
 * kunden ska få sitt svar.
 */
export function foreSandning(kanal: string | null | undefined): Text {
  return kanal === "email"
    ? { sv: "Kunden skrev med e-post: svara kunden från er e-post.", en: "The customer wrote by email: reply to the customer from your email." }
    : { sv: "Svara kunden i kanalen hen skrev i.", en: "Reply to the customer in the channel they wrote in." };
}

/** Backendens meningar från `chattar.py` och `overlamning.py`, med sitt par. */
const KANDA_FEL: Record<string, string> = {
  "Svaret är tomt.": "The reply is empty.",
  "Kunden har inget samtal att svara i.": "The customer has no conversation to reply in.",
  "Det överlämnade ärendet finns inte längre.": "The handed-over case no longer exists.",
  "Samtalet finns inte.": "The conversation does not exist.",
  // `kraev_uuid` i deps.py: ett id i adressen som inte är ett id ger 404 med den meningen.
  "Kunden finns inte.": "The customer does not exist."
};

/** En svensk mening från backenden på båda språken: den kända engelskan, annars en reserv. */
export function svarsfel(sv: string): Text {
  const t = sv.trim();
  if (Object.prototype.hasOwnProperty.call(KANDA_FEL, t)) return { sv: t, en: KANDA_FEL[t] };
  return { sv: utanTankstreck(t), en: "Something went wrong. Try again in a moment." };
}
