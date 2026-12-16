/**
 * Iris konversationer i CRM:et (steg 4.6): typerna, stegens färger och anropen.
 *
 * Kontraktet är dagens (snajp-support/app/api/leads_konversationer.py), och
 * typerna och klartexterna importeras ur dagens Leads (lib/leads/konversationer.ts)
 * i stället för att skrivas om: samma backend, samma ord. Här står bara det
 * CRM:et lägger till: stegens toner i verktygslådans färger, vyernas filter och
 * inkorgens rad (`GET /api/inbox?klass=lead`, LU-081).
 */
import type { Ton } from "@/components/crm/app/kit";
import type { Kravsvar } from "@/lib/crm/beredskap";
import type { Localized } from "@/lib/i18n";
import { STEG, STEG_ETIKETT, type Konversationslista, type Konversationsrad, type Steg, type Trad } from "@/lib/leads/konversationer";
import { irisAnrop } from "@/lib/crm/iris/anrop";

export { STEG, STEG_ETIKETT, handelseText, klassText, meddelaNotiser, NOTISER_UPPDATERADE } from "@/lib/leads/konversationer";
export type { Konversationslista, Konversationsrad, Steg, Trad, TradHandelse, TradMeddelande, ExterntMejl } from "@/lib/leads/konversationer";

/**
 * Stegets färg (LU-004): Svarat blått, Möte bokat mossa, Återkom ockra, Ej
 * intresserad och Kontakta inte i farans färg. Samma färger som dagens Leads,
 * ur verktygslådans toner.
 */
export const STEGTON: Record<Steg, { badge: "blue" | "green" | "yellow" | "red"; prick: Ton | "fara" }> = {
  svarat: { badge: "blue", prick: "bla" },
  mote: { badge: "green", prick: "mossa" },
  aterkom: { badge: "yellow", prick: "ockra" },
  ej_intresserad: { badge: "red", prick: "fara" },
  kontakta_inte: { badge: "red", prick: "fara" }
};

/** Steg som tar ett datum: Återkom kräver ett, Ej intresserad får Snajps (LU-009). */
export const MED_DATUM: ReadonlySet<Steg> = new Set(["aterkom", "ej_intresserad"]);

/** Vyraden (LU-002): Att göra och Alla ur konversationerna, Inkommande ur inkorgen (LU-081). */
export type Konversationsvy = "att_gora" | "alla" | "inkommande";

/** Filtret under vyerna: Utkast väntar och stegen. Visas bara när det har något, eller är valt (LU-002). */
export type Stegfilter = "alla" | "utkast" | Steg;

export const STEGFILTER: { v: Stegfilter; namn: Localized }[] = [
  { v: "alla", namn: { sv: "Alla steg", en: "All stages" } },
  { v: "utkast", namn: { sv: "Utkast väntar", en: "Drafts waiting" } },
  ...STEG.map((s) => ({ v: s as Stegfilter, namn: STEG_ETIKETT[s] }))
];

/** Passar raden vyn och filtret. Listan hämtas hel och filtreras i vyn, som i dagens Leads. */
export function passar(r: Konversationsrad, vy: Konversationsvy, filter: Stegfilter): boolean {
  if (vy === "att_gora" && !r.att_gora) return false;
  if (filter === "alla") return true;
  if (filter === "utkast") return r.utkast !== null;
  return r.steg === filter;
}

/** Namnet på tråden: bolaget, annars kontaktmejlen (LU-001, LU-007). */
export function tradnamn(r: { company_name: string | null; contact_email: string | null }, okant: string): string {
  return r.company_name || r.contact_email || okant;
}

/** Ett mejl i inkorgen som klassningen lagt på leads (`ss_emails`, klass `lead`). */
export type Inkorgsmejl = {
  id: string;
  subject: string | null;
  from_name: string | null;
  from_email: string;
  body_text: string | null;
  received_at: string;
  status: string;
  klass?: string | null;
  attachment_count?: number | null;
  /** Människans avbockning (migration 071), skild från pipelinens status. Null: ohanterat. */
  hanterad_at?: string | null;
};

const vag = (id: string) => `/leads/konversationer/${encodeURIComponent(id)}`;

/** Anropen, i dagens ordning och form. Felen kommer som `IrisFel` (lib/crm/iris/anrop.ts). */
export const konversationsanrop = {
  lista: () => irisAnrop<Konversationslista>("/leads/konversationer"),
  trad: (id: string) => irisAnrop<Trad>(vag(id)),
  /** Att öppna tråden är att läsa dess notiser (LU-006). */
  last: (id: string) => irisAnrop<{ lasta: number; olasta: number }>(`${vag(id)}/last`, { method: "POST" }),
  /** `moteStart` är den frivilliga tiden för Möte bokat (ISO med tidszon, del E steg 12). */
  steg: (id: string, steg: Steg, aterkomDatum: string | null, moteStart: string | null = null) =>
    irisAnrop<{ steg: Steg; kasserat: string | null }>(`${vag(id)}/steg`, {
      method: "POST",
      body: JSON.stringify({ steg, aterkom_datum: aterkomDatum, ...(moteStart ? { mote_start: moteStart } : {}) })
    }),
  sparaUtkast: (id: string, subject: string, brodtext: string) =>
    irisAnrop<{ message_id: string; handlingar?: string[] }>(`${vag(id)}/utkast`, { method: "PUT", body: JSON.stringify({ subject, brodtext }) }),
  /** Byter utkastets text mot ett av Iris andra förslag. */
  valj: (id: string, vinkel: string) => irisAnrop<{ message_id: string }>(`${vag(id)}/utkast/valj`, { method: "POST", body: JSON.stringify({ vinkel }) }),
  /** Lägger in en tid som du valt i utkastet. `start` utan zon: arbetsytans tid. */
  tid: (id: string, start: string) => irisAnrop<{ message_id: string; brodtext: string }>(`${vag(id)}/utkast/tid`, { method: "POST", body: JSON.stringify({ start }) }),
  skicka: (id: string, bekraftat: boolean) =>
    irisAnrop<{ utfall: string; besked: string; skal?: string | null; krav?: Kravsvar | null }>(`${vag(id)}/utkast/skicka`, { method: "POST", body: JSON.stringify({ bekraftat_handlingar: bekraftat }) }),
  kassera: (id: string) => irisAnrop<{ kasserat: string }>(`${vag(id)}/utkast/kassera`, { method: "POST" }),
  aterstall: (id: string, meddelande: string) => irisAnrop<{ aterstallt: string }>(`${vag(id)}/utkast/${encodeURIComponent(meddelande)}/aterstall`, { method: "POST" }),
  generera: (id: string, instruktion: string | null) =>
    irisAnrop<{ job_id?: string; pagar: boolean }>(`${vag(id)}/utkast/generera`, { method: "POST", body: JSON.stringify({ instruktion }) }),
  extern: (id: string, riktning: "outbound" | "inbound", text: string, tid: string | null) =>
    irisAnrop<{ ok: boolean }>(`${vag(id)}/extern`, { method: "POST", body: JSON.stringify({ riktning, text, tid }) }),
  /** Inkorgens leadsmejl. `q` söker på servern i ämne, brödtext och avsändarens adress, som dagens inkorg. */
  inkorg: (q: string) => irisAnrop<{ emails?: Inkorgsmejl[] }>(`/inbox?klass=lead&limit=200${q ? `&q=${encodeURIComponent(q)}` : ""}`),
  /** Bocka av ett mejl, eller ångra avbockningen (`POST /inbox/{id}/hanterad`, LU-081). */
  hanterad: (id: string, hanterad: boolean) =>
    irisAnrop<{ email_id: string; hanterad_at: string | null }>(`/inbox/${encodeURIComponent(id)}/hanterad`, { method: "POST", body: JSON.stringify({ hanterad }) })
};

/**
 * Önskemålet till Iris när återkontakten skrivs (LU-020). Samma väg som Skriv om,
 * med dagens fasta önskemål.
 */
export const ATERKONTAKT_ONSKEMAL: Localized = {
  sv: "Det här är en återkontakt lång tid efter deras svar. Skriv kort. Knyt an till att de bad oss återkomma eller tackade nej då, ge en ny och konkret anledning ur kontextpaketet till att höra av sig nu, och fråga om läget har ändrats. Ingen press, och upprepa inte det förra erbjudandet ordagrant.",
  en: "This is a recontact long after their reply. Keep it short. Refer to them asking us to come back or declining then, give one new, concrete reason from the context pack to get in touch now, and ask whether things have changed. No pressure, and do not repeat the previous offer word for word."
};

/** Utfallen ur `skicka` som betyder att svaret går ut (nu eller i sändfönstret). */
export const GICK_UT: ReadonlySet<string> = new Set(["sent", "requeued"]);
