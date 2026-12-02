/**
 * Förhandsvisningens svar för de överlämnade samtalen (steg 5.9), i backendens form
 * (snajp-support/app/api/chattar.py, agent/overlamning.py, storage `list_chat_handovers`
 * och `get_chat_state`) och proxyns (app/api/snajp-support/_auth.ts):
 *
 * - `GET /chattar` → `{ chattar: [...] }`: samtalsläget (`ss_chat_state`) med kundens namn och det
 *   överlämnade ärendets ämne, kategori, kanal och `is_test`, plus `orsak_text` och `aktiv`. Bara
 *   läget `overlamnad`, senast uppdaterade först.
 * - `GET /chattar/{kund}` → `{ samtal, meddelanden }`. `samtal` är samtalsläget utan namn, ämne och
 *   kanal (som `get_chat_state`), med `orsak_text` och `aktiv`. 404 `{ detail: "Samtalet finns inte." }`
 *   för ett id utan samtal, och 404 `{ detail: "Kunden finns inte." }` för ett id som inte är ett id
 *   (`kraev_uuid` i deps.py). Påhittade korta id:n (`k-1001`) räknas här som riktiga.
 * - `POST /chattar/{kund}/svar` `{ text }` → 201 `{ message, ticket_id, levererat, leveransfel }`.
 *   Kroppen prövas först (Pydantic: 1 till 4000 tecken, annars 422 med listan i `detail`, och proxyns
 *   `error`), sedan id:t (404) och sist texten trimmad (409 "Svaret är tomt."). Ett samtal agenten
 *   äger tas över (orsaken "en medarbetare tog över"). `levererat` som `kanaler/leverans.py`: true för
 *   WhatsApp, Messenger, Slack och Teams, null för webbchatten OCH e-posten (ingen adapter).
 * - `POST /chattar/{kund}/aterlamna` → `{ samtal }`: läget `agent`, samtalet lämnar listan.
 * - Läsrollen: proxyns 403 `{ error, kod: "lasroll" }` på varje POST.
 *
 * Kim Exempels samtal får ett nytt meddelande från kunden några sekunder efter att det öppnats,
 * så att pollningen syns. `?samtal=k-2001` öppnar ett samtal agenten fortfarande äger (SU-211).
 *
 * Lägen i adressen, för bilderna: `?overlamnade=tom` (inga samtal), `?overlamnade=fel` (listan går
 * inte att hämta, proxyns offline), `?overlamnade=detaljfel` (samtalet går inte att hämta) och
 * `?overlamnade=leveransfel` (WhatsApp tar inte emot svaret) och `?overlamnade=aterlamnas` (en kollega
 * lämnar tillbaka Kim Exempels samtal några sekunder efter att det öppnats). `?samtal=finns-inte` ger 404.
 *
 * Allt är påhittat (Kim Exempel, domänen .test), märkt som exempel här och bara här.
 */
import { arPublikDemo } from "@/lib/crm/forhandsvisning";

type Rad = { id: string; author: "customer" | "agent" | "human"; content: string; created_at: string; ticket_id: string };
type Lage = {
  customer_id: string;
  lage: "overlamnad" | "agent";
  misslyckade_i_rad: number;
  erbjod_manniska: boolean;
  overlamnad_orsak: string | null;
  overlamnad_ticket_id: string | null;
  overlamnad_at: string | null;
  sprak: string | null;
  updated_at: string;
};
type Kund = { namn: string | null; amne: string | null; kategori: string | null; kanal: string; test: boolean; lage: Lage; rader: Rad[]; nyttKommer: boolean };

const json = (kropp: unknown, status = 200) => new Response(JSON.stringify(kropp), { status, headers: { "Content-Type": "application/json" } });
const vanta = (svar: () => Response, ms = 200) => new Promise<Response>((r) => setTimeout(() => r(svar()), ms));
/** Testlägena i adressen. Aldrig i den publika demon (/demo): där visas bara exempeldatan. */
const lage = (nyckel: string) =>
  typeof window === "undefined" || arPublikDemo(window.location.pathname) ? null : new URLSearchParams(window.location.search).get(nyckel);

/** `kanaler.ADAPTRAR`: de kanaler där ett medarbetarsvar skickas. Webbchatten och e-posten har ingen. */
const LEVERERANDE = new Set(["whatsapp", "messenger", "slack", "teams"]);
const UUID = /^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$/i;
/** Ett id backenden skulle slå upp: ett uuid, eller ett av förhandsvisningens korta påhittade. */
const giltigtId = (id: string | undefined) => Boolean(id && (UUID.test(id) || Object.prototype.hasOwnProperty.call(data(), id)));
const KUNDEN_FINNS_INTE = { detail: "Kunden finns inte." };
const PROXYNS_422 = "Uppgifterna gick inte att läsa. Kontrollera det du fyllt i och försök igen.";

/** Pydantics prövning av `MedarbetarsvarRequest` (text: 1 till 4000 tecken), i FastAPI:s 422-form med proxyns `error`. */
function pydanticFel(kropp: unknown): Record<string, unknown>[] | null {
  const t = kropp && typeof kropp === "object" ? (kropp as { text?: unknown }).text : undefined;
  const loc = ["body", "text"];
  if (t === undefined) return [{ type: "missing", loc, msg: "Field required", input: kropp ?? null }];
  if (typeof t !== "string") return [{ type: "string_type", loc, msg: "Input should be a valid string", input: t }];
  if (t.length < 1) return [{ type: "string_too_short", loc, msg: "String should have at least 1 character", input: t, ctx: { min_length: 1 } }];
  if (t.length > 4000) return [{ type: "string_too_long", loc, msg: "String should have at most 4000 characters", input: t, ctx: { max_length: 4000 } }];
  return null;
}

const LASROLL = { error: "Ditt konto har läsbehörighet — du kan följa allt, men inte ändra något.", kod: "lasroll" };
const OFFLINE = {
  offline: true,
  error: "Assistenten har svårt att nå sin motor just nu — den brukar vara tillbaka inom en minut. Vänta en liten stund och skicka gärna frågan igen."
};

/** `agent/support_regler.ORSAKER`, som backenden svarar. */
const ORSAKER: Record<string, string> = {
  kund_bad_om_manniska: "Kunden bad om att få prata med en människa.",
  utanfor_kunskapsbasen: "Kunskapsbasen saknar svar på en tydlig fråga.",
  fortydligandetak: "Agenten fick inte ihop ett svar trots förtydliganden.",
  sakerhet: "Känsligt ärende: pengar, juridik, personuppgifter eller missnöje.",
  medarbetare_tog_over: "En medarbetare tog över samtalet."
};

/** `OVERLAMNING_GILTIG_TIMMAR`: ett samtal som legat stilla längre är vilande. */
const GILTIG_MS = 24 * 3600_000;

const sedan = (min: number) => new Date(Date.now() - min * 60_000).toISOString();

function rader(kund: string, ticket: string, lista: [Rad["author"], string, number][]): Rad[] {
  return lista.map(([author, content, min], i) => ({ id: `${kund}-m${i + 1}`, author, content, created_at: sedan(min), ticket_id: ticket }));
}

function lageFor(kund: string, orsak: string | null, ticket: string | null, overlamnadMin: number | null, uppdateradMin: number): Lage {
  return {
    customer_id: kund,
    lage: orsak ? "overlamnad" : "agent",
    misslyckade_i_rad: 0,
    erbjod_manniska: false,
    overlamnad_orsak: orsak,
    overlamnad_ticket_id: ticket,
    overlamnad_at: overlamnadMin == null ? null : sedan(overlamnadMin),
    sprak: "sv",
    updated_at: sedan(uppdateradMin)
  };
}

function borja(): Record<string, Kund> {
  return {
    "k-1001": {
      namn: "Kim Exempel",
      amne: "Leveransen har inte kommit",
      kategori: "leverans",
      kanal: "web",
      test: false,
      nyttKommer: true,
      lage: lageFor("k-1001", "kund_bad_om_manniska", "t-1001", 6, 6),
      rader: rader("k-1001", "t-1001", [
        ["customer", "Hej! Jag beställde en lampa för en vecka sedan men den har inte kommit.", 12],
        ["agent", "Tråkigt att höra. Leveranstiden är normalt 3 till 5 arbetsdagar. Har du fått ett spårningsnummer i bekräftelsemejlet?", 11],
        ["customer", "Nej, inget mejl alls. Kan jag prata med en människa?", 7],
        ["agent", "Självklart. Jag lämnar över till en kollega som tittar på din beställning. Du kan stanna kvar här i chatten.", 6]
      ])
    },
    "k-1002": {
      namn: "Alex Exempelsson",
      amne: "Retur av trasig vara",
      kategori: "retur",
      kanal: "whatsapp",
      test: false,
      nyttKommer: false,
      lage: lageFor("k-1002", "sakerhet", "t-1002", 40, 40),
      rader: rader("k-1002", "t-1002", [
        ["customer", "Stolen jag fick är trasig och jag vill ha pengarna tillbaka direkt.", 44],
        ["agent", "Jag förstår. En återbetalning behöver en kollega titta på, så jag lämnar över till en människa.", 40],
        ["customer", "Ok, jag har bilder om ni vill se.", 38]
      ])
    },
    "k-1003": {
      namn: null,
      amne: null,
      kategori: "ovrigt",
      kanal: "web",
      test: true,
      nyttKommer: false,
      lage: lageFor("k-1003", "utanfor_kunskapsbasen", "t-1003", 95, 95),
      rader: rader("k-1003", "t-1003", [
        ["customer", "Går det att hämta ut en order i butiken i stället?", 97],
        ["agent", "Det hittar jag inget om. Jag lämnar över till en kollega som vet säkert.", 95]
      ])
    },
    "k-1004": {
      namn: "Robin Provare",
      amne: "Fakturan stämmer inte",
      kategori: "faktura",
      kanal: "messenger",
      test: false,
      nyttKommer: false,
      lage: lageFor("k-1004", "medarbetare_tog_over", "t-1004", 3000, 2900),
      rader: rader("k-1004", "t-1004", [
        ["customer", "Fakturan har fel belopp, 1 250 kr i stället för 1 025 kr.", 3010],
        ["agent", "Jag kan inte ändra fakturor, men jag kan ta med frågan till en kollega.", 3005],
        ["human", "Hej Robin! Jag har skickat en rättad faktura till din e-post.", 2900]
      ])
    },
    "k-1005": {
      namn: "Webbesökare",
      amne: "Öppettider i jul",
      kategori: "oppettider",
      kanal: "email",
      test: false,
      nyttKommer: false,
      lage: lageFor("k-1005", "fortydligandetak", "t-1005", 4400, 4400),
      rader: rader("k-1005", "t-1005", [
        ["customer", "Har ni öppet mellan jul och nyår?", 4410],
        ["agent", "Menar du butiken eller kundtjänsten?", 4405],
        ["customer", "Båda typ", 4402]
      ])
    },
    // Ett äldre vilande samtal (sex veckor), så att Support-översiktens "de senaste 28 dygnen" inte är alla.
    "k-1006": {
      namn: "Sam Exempelström",
      amne: "Mängdrabatt på kontorsstolar",
      kategori: "ovrigt",
      kanal: "web",
      test: false,
      nyttKommer: false,
      lage: lageFor("k-1006", "kund_bad_om_manniska", "t-1006", 60480, 60470),
      rader: rader("k-1006", "t-1006", [
        ["customer", "Vi behöver tolv stolar till kontoret. Ger ni mängdrabatt?", 60490],
        ["agent", "Rabatter kan jag inte lova, men en kollega kan ta fram en offert. Jag lämnar över.", 60480],
        ["human", "Hej Sam! Offerten är skickad till din e-post.", 60470]
      ])
    },
    // Ett samtal agenten fortfarande äger (SU-211): inte i listan, bara via `?samtal=k-2001`.
    "k-2001": {
      namn: "Kim Exempel",
      amne: "Byte av storlek",
      kategori: "retur",
      kanal: "web",
      test: false,
      nyttKommer: false,
      lage: lageFor("k-2001", null, null, null, 30),
      rader: rader("k-2001", "t-2001", [
        ["customer", "Kan jag byta tröjan mot en större storlek?", 31],
        ["agent", "Ja, byten är gratis inom 30 dagar. Skicka tillbaka tröjan med returlappen så skickar vi den nya storleken.", 30]
      ])
    }
  };
}

let kunder: Record<string, Kund> | null = null;
const data = () => (kunder ??= borja());

function medOrsak(l: Lage) {
  const aktiv = l.lage === "overlamnad" && Date.now() - new Date(l.updated_at).getTime() < GILTIG_MS;
  return { ...l, tenant_id: "exempel", orsak_text: l.overlamnad_orsak ? (ORSAKER[l.overlamnad_orsak] ?? null) : null, aktiv };
}

function listrad(k: Kund) {
  return { ...medOrsak(k.lage), customer_name: k.namn, subject: k.amne, category: k.kategori, channel: k.kanal, is_test: k.test };
}

/** Kim Exempels nya meddelande: några sekunder efter att samtalet öppnats, en gång. */
function nyttFranKunden(id: string, k: Kund) {
  if (!k.nyttKommer) return;
  k.nyttKommer = false;
  setTimeout(() => {
    k.rader.push({ id: `${id}-m${k.rader.length + 1}`, author: "customer", content: "Ordernumret är 1042, om det hjälper.", created_at: new Date().toISOString(), ticket_id: k.lage.overlamnad_ticket_id ?? "" });
  }, 6000);
}

/** `?overlamnade=aterlamnas`: en kollega lämnar tillbaka samtalet några sekunder efter att det öppnats, en gång. */
let aterlamnatAvKollega = false;
function aterlamnasAvKollega(k: Kund) {
  if (aterlamnatAvKollega || k.lage.lage !== "overlamnad") return;
  aterlamnatAvKollega = true;
  setTimeout(() => {
    k.lage = { ...k.lage, lage: "agent", misslyckade_i_rad: 0, erbjod_manniska: false, overlamnad_orsak: null, overlamnad_ticket_id: null, overlamnad_at: null, updated_at: new Date().toISOString() };
  }, 7000);
}

export function svaraOverlamnade(url: URL, init?: RequestInit): Promise<Response> | null {
  const bas = "/api/snajp-support/chattar";
  if (url.pathname !== bas && !url.pathname.startsWith(`${bas}/`)) return null;
  const metod = (init?.method ?? "GET").toUpperCase();
  const delar = url.pathname.slice(bas.length).split("/").filter(Boolean).map(decodeURIComponent);
  const lasare = lage("roll") === "lasare";
  const lageVal = lage("overlamnade");

  if (metod === "GET" && delar.length === 0) {
    if (lageVal === "fel") return vanta(() => json(OFFLINE, 503));
    const lista =
      lageVal === "tom"
        ? []
        : Object.values(data())
            .filter((k) => k.lage.lage === "overlamnad")
            .sort((a, b) => b.lage.updated_at.localeCompare(a.lage.updated_at))
            .slice(0, 100)
            .map(listrad);
    return vanta(() => json({ chattar: lista }));
  }

  const [id, handling] = delar;
  const k = data()[id];

  if (metod === "GET" && delar.length === 1) {
    if (lageVal === "detaljfel") return vanta(() => json(OFFLINE, 503));
    if (!giltigtId(id)) return vanta(() => json(KUNDEN_FINNS_INTE, 404));
    if (!k || !k.rader.length) return vanta(() => json({ detail: "Samtalet finns inte." }, 404));
    nyttFranKunden(id, k);
    if (lageVal === "aterlamnas") aterlamnasAvKollega(k);
    return vanta(() => json({ samtal: medOrsak(k.lage), meddelanden: [...k.rader] }));
  }

  if (metod !== "POST" || delar.length !== 2) return null;
  if (lasare) return vanta(() => json(LASROLL, 403));

  if (handling === "svar") {
    let kropp: unknown = null;
    try {
      kropp = JSON.parse(String(init?.body ?? ""));
    } catch {
      kropp = null;
    }
    const valideringsfel = pydanticFel(kropp);
    if (valideringsfel) return vanta(() => json({ detail: valideringsfel, error: PROXYNS_422 }, 422));
    if (!giltigtId(id)) return vanta(() => json(KUNDEN_FINNS_INTE, 404));
    const text = String((kropp as { text: string }).text).trim();
    if (!text) return vanta(() => json({ detail: "Svaret är tomt." }, 409));
    if (!k || !k.rader.length) return vanta(() => json({ detail: "Kunden har inget samtal att svara i." }, 409));
    // Ett samtal agenten äger tas över av svaret (overlamning.medarbetarsvar).
    if (k.lage.lage !== "overlamnad") {
      k.lage = { ...k.lage, lage: "overlamnad", overlamnad_orsak: "medarbetare_tog_over", overlamnad_ticket_id: k.rader[k.rader.length - 1].ticket_id, overlamnad_at: new Date().toISOString() };
    }
    const nu = new Date().toISOString();
    const message = { id: `${id}-m${k.rader.length + 1}`, conversation_id: `c-${k.lage.overlamnad_ticket_id}`, direction: "outbound", content: text, sentiment: null, has_image: false, author: "human", created_at: nu };
    k.rader.push({ id: message.id, author: "human", content: text, created_at: nu, ticket_id: k.lage.overlamnad_ticket_id ?? "" });
    k.lage = { ...k.lage, misslyckade_i_rad: 0, updated_at: nu };
    // leverans.leverera: bara kanalerna med adapter skickas; webbchatten och e-posten ger null.
    const kanal = LEVERERANDE.has(k.kanal) ? k.kanal : null;
    const fel = lageVal === "leveransfel" && kanal === "whatsapp";
    return vanta(
      () =>
        json(
          {
            message,
            ticket_id: k.lage.overlamnad_ticket_id,
            levererat: kanal ? !fel : null,
            // `kanaler/meta.py`, felkod 131047, ordagrant.
            leveransfel: fel ? "Det har gått mer än 24 timmar sedan kundens senaste meddelande. WhatsApp tillåter då bara godkända mallmeddelanden, inte fritt svar." : null
          },
          201
        ),
      450
    );
  }

  if (handling === "aterlamna") {
    if (!giltigtId(id)) return vanta(() => json(KUNDEN_FINNS_INTE, 404));
    if (!k) return vanta(() => json({ samtal: medOrsak(lageFor(id, null, null, null, 0)) }));
    k.lage = { ...k.lage, lage: "agent", misslyckade_i_rad: 0, erbjod_manniska: false, overlamnad_orsak: null, overlamnad_ticket_id: null, overlamnad_at: null, updated_at: new Date().toISOString() };
    return vanta(() => json({ samtal: medOrsak(k.lage) }), 350);
  }
  return null;
}
