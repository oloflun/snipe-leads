/**
 * Förhandsvisningens svar för de överlämnade samtalen (steg 5.9), i backendens form
 * (snajp-support/app/api/chattar.py, agent/overlamning.py, storage `list_chat_handovers`
 * och `get_chat_state`) och proxyns (app/api/snajp-support/_auth.ts):
 *
 * - `GET /chattar` → `{ chattar: [...] }`: samtalsläget (`ss_chat_state`) med kundens namn och det
 *   överlämnade ärendets ämne, kategori, kanal och `is_test`, plus `orsak_text` och `aktiv`. Bara
 *   läget `overlamnad`, senast uppdaterade först.
 * - `GET /chattar/{kund}` → `{ samtal, meddelanden }`. `samtal` är samtalsläget utan namn, ämne och
 *   kanal (som `get_chat_state`), med `orsak_text` och `aktiv`. 404 `{ detail: "Samtalet finns inte." }`.
 * - `POST /chattar/{kund}/svar` `{ text }` → 201 `{ message, ticket_id, levererat, leveransfel }`.
 *   Ett samtal agenten äger tas över (orsaken "en medarbetare tog över"). 409 `{ detail }`.
 * - `POST /chattar/{kund}/aterlamna` → `{ samtal }`: läget `agent`, samtalet lämnar listan.
 * - Läsrollen: proxyns 403 `{ error, kod: "lasroll" }` på varje POST.
 *
 * Kim Exempels samtal får ett nytt meddelande från kunden några sekunder efter att det öppnats,
 * så att pollningen syns. `?samtal=k-2001` öppnar ett samtal agenten fortfarande äger (SU-211).
 *
 * Lägen i adressen, för bilderna: `?overlamnade=tom` (inga samtal), `?overlamnade=fel` (listan går
 * inte att hämta, proxyns offline), `?overlamnade=detaljfel` (samtalet går inte att hämta) och
 * `?overlamnade=leveransfel` (WhatsApp tar inte emot svaret).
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
    if (!k || !k.rader.length) return vanta(() => json({ detail: "Samtalet finns inte." }, 404));
    nyttFranKunden(id, k);
    return vanta(() => json({ samtal: medOrsak(k.lage), meddelanden: [...k.rader] }));
  }

  if (metod !== "POST" || delar.length !== 2) return null;
  if (lasare) return vanta(() => json(LASROLL, 403));

  if (handling === "svar") {
    let text = "";
    try {
      text = String((JSON.parse(String(init?.body ?? "{}")) as { text?: unknown }).text ?? "").trim();
    } catch {
      text = "";
    }
    if (!text || text.length > 4000) return vanta(() => json({ error: "Uppgifterna gick inte att läsa. Kontrollera det du fyllt i och försök igen." }, 422));
    if (!k || !k.rader.length) return vanta(() => json({ detail: "Kunden har inget samtal att svara i." }, 409));
    // Ett samtal agenten äger tas över av svaret (overlamning.medarbetarsvar).
    if (k.lage.lage !== "overlamnad") {
      k.lage = { ...k.lage, lage: "overlamnad", overlamnad_orsak: "medarbetare_tog_over", overlamnad_ticket_id: k.rader[k.rader.length - 1].ticket_id, overlamnad_at: new Date().toISOString() };
    }
    const nu = new Date().toISOString();
    const message = { id: `${id}-m${k.rader.length + 1}`, conversation_id: `c-${k.lage.overlamnad_ticket_id}`, direction: "outbound", content: text, sentiment: null, has_image: false, author: "human", created_at: nu };
    k.rader.push({ id: message.id, author: "human", content: text, created_at: nu, ticket_id: k.lage.overlamnad_ticket_id ?? "" });
    k.lage = { ...k.lage, misslyckade_i_rad: 0, updated_at: nu };
    const kanal = k.kanal === "web" ? null : k.kanal;
    const fel = lageVal === "leveransfel" && kanal === "whatsapp";
    return vanta(
      () =>
        json(
          {
            message,
            ticket_id: k.lage.overlamnad_ticket_id,
            levererat: kanal ? !fel : null,
            leveransfel: fel ? "Meddelandet skickades inte: kunden har inte skrivit på 24 timmar, och WhatsApp tar då bara emot mallmeddelanden." : null
          },
          201
        ),
      450
    );
  }

  if (handling === "aterlamna") {
    if (!k) return vanta(() => json({ samtal: medOrsak(lageFor(id, null, null, null, 0)) }));
    k.lage = { ...k.lage, lage: "agent", misslyckade_i_rad: 0, erbjod_manniska: false, overlamnad_orsak: null, overlamnad_ticket_id: null, overlamnad_at: null, updated_at: new Date().toISOString() };
    return vanta(() => json({ samtal: medOrsak(k.lage) }), 350);
  }
  return null;
}
