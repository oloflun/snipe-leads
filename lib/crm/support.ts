/**
 * Supportagentens inställningar (steg 5.3): När agenten får svara själv och
 * Inkorgar. Samma vägar som dagens inställningar, genom proxyn
 * (`installningsAnrop`, med skrivvakten före varje skrivning):
 *
 * - Regler per fack: `GET`/`PUT /rules` `{category, mode}` (snajp-support/app/api/rules.py).
 * - Ton, språk, faktakontroll och överlämning: `GET`/`PUT /support/config`
 *   (api/support_config.py), som slår ihop fältvis och svarar med allt.
 * - Önskemålen: `onskemalAnrop("support")` i lib/crm/onskemal.ts.
 * - Inkorgarna: `GET /inbox/mailboxes`, `GET /inbox/mailboxes/upptack?adress=`,
 *   `POST /inbox/mailboxes`, `DELETE /inbox/mailboxes/{id}` och `POST /inbox/sync`
 *   (api/inbox.py). Svaret bär aldrig ett lösenord, och inget här sparar ett.
 *
 * Gränserna nedan är backendens egna (schemas.SupportConfigRequest,
 * KopplaInkorgRequest), så att ett fel kan sägas vid fältet innan anropet faller.
 */
import { installningsAnrop } from "@/lib/crm/iris/installningar";
import type { Localized } from "@/lib/i18n";

// ---------------------------------------------------------------------------
// Regler per fack
// ---------------------------------------------------------------------------

export type Lage = "auto" | "draft" | "escalate";

/** En regel som `GET /rules` lämnar den: facket, dess svenska namn ur backenden och läget (standard `draft`). */
export type Regel = { category: string; label: string; mode: Lage };

export const LAGEN: { varde: Lage; etikett: Localized; forklaring: Localized }[] = [
  { varde: "draft", etikett: { sv: "Utkast", en: "Draft" }, forklaring: { sv: "Du godkänner innan det skickas.", en: "You approve before it is sent." } },
  { varde: "auto", etikett: { sv: "Auto", en: "Auto" }, forklaring: { sv: "Agenten väljer själv.", en: "The agent decides." } },
  { varde: "escalate", etikett: { sv: "Eskalera", en: "Escalate" }, forklaring: { sv: "Går alltid till en människa.", en: "Always goes to a person." } }
];

export const regler = {
  lista: () => installningsAnrop<{ rules?: Regel[] }>("/rules").then((s) => s?.rules ?? []),
  satt: (category: string, mode: Lage) => installningsAnrop<{ category: string; mode: Lage }>("/rules", { method: "PUT", body: JSON.stringify({ category, mode }) })
};

// ---------------------------------------------------------------------------
// Ton, språk, faktakontroll och överlämning
// ---------------------------------------------------------------------------

export type Tonlage = "standard" | "formell" | "personlig" | "kortfattad";
export type Faktakontroll = "tillatande" | "forsiktig" | "strikt" | "ordagrant";
export type Sprak = "kundens" | "svenska";
export type UtanforAmnet = "erbjud" | "eskalera";

export type Eskalering = {
  max_misslyckade: number;
  sentimentgrans: number;
  utanfor_amnet: UtanforAmnet;
  frustration_raknas: boolean;
};

/** Svaret från `/support/config`: värdena, och valen att välja mellan. */
export type Supportkonfig = {
  eskalering: Eskalering;
  tonlage: Tonlage;
  faktakontroll: Faktakontroll;
  amnesomrade: string;
  sprak: Sprak;
  options?: { amnesomrade_tak?: number; max_misslyckade_tak?: number };
};

/** Det PUT tar emot: bara de fält som ändras, eskaleringen fältvis. */
export type Supportandring = Partial<Omit<Supportkonfig, "eskalering" | "options">> & { eskalering?: Partial<Eskalering> };

export const supportkonfig = {
  hamta: () => installningsAnrop<Supportkonfig>("/support/config"),
  spara: (andring: Supportandring) => installningsAnrop<Supportkonfig>("/support/config", { method: "PUT", body: JSON.stringify(andring) })
};

export const TONLAGEN: { varde: Tonlage; etikett: Localized; forklaring: Localized }[] = [
  { varde: "standard", etikett: { sv: "Standard", en: "Standard" }, forklaring: { sv: "Kanalens ton, eller den ni gett agenten.", en: "The channel's tone, or the one you have given the agent." } },
  // Förklaringarna sammanfattar backendens fasta meningar (agent/support_regler.py: TONLAGEN).
  { varde: "formell", etikett: { sv: "Formell", en: "Formal" }, forklaring: { sv: "Sakligt och korrekt, utan vardagliga uttryck och utropstecken.", en: "Matter of fact and correct, without casual phrases and exclamation marks." } },
  { varde: "personlig", etikett: { sv: "Personlig", en: "Personal" }, forklaring: { sv: "Varmt, som en kunnig kollega som visar att den förstått.", en: "Warm, like a knowledgeable colleague who shows it has understood." } },
  { varde: "kortfattad", etikett: { sv: "Kortfattad", en: "Brief" }, forklaring: { sv: "Kärnan i svaret först, inga inledande artighetsfraser.", en: "The core of the answer first, no opening pleasantries." } }
];

export const SPRAKEN: { varde: Sprak; etikett: Localized; forklaring: Localized }[] = [
  {
    varde: "kundens",
    etikett: { sv: "Kundens språk", en: "The customer's language" },
    forklaring: { sv: "Svenska eller engelska, efter kundens meddelande.", en: "Swedish or English, after the customer's message." }
  },
  { varde: "svenska", etikett: { sv: "Alltid svenska", en: "Always Swedish" }, forklaring: { sv: "Också när kunden skriver på engelska.", en: "Also when the customer writes in English." } }
];

export const FAKTAKONTROLLER: { varde: Faktakontroll; etikett: Localized; forklaring: Localized }[] = [
  {
    varde: "tillatande",
    etikett: { sv: "Tillåtande", en: "Lenient" },
    forklaring: { sv: "Telefonnummer, mejladresser och länkar måste finnas i kunskapsbasen.", en: "Phone numbers, email addresses and links must be in the knowledge base." }
  },
  {
    varde: "forsiktig",
    etikett: { sv: "Försiktig", en: "Careful" },
    forklaring: {
      sv: "Dessutom siffror: priser, frister och leveranstider. Kunden kan inte själv föra in dem i svaret.",
      en: "Also figures: prices, deadlines and delivery times. The customer cannot plant them in the answer."
    }
  },
  {
    varde: "strikt",
    etikett: { sv: "Strikt", en: "Strict" },
    forklaring: {
      sv: "Dessutom löften som gratis, återbetalning eller garanti, och en mening får inte blanda uppgifter ur två artiklar.",
      en: "Also promises such as free, refund or warranty, and a sentence may not mix facts from two articles."
    }
  },
  {
    varde: "ordagrant",
    etikett: { sv: "Ordagrant", en: "Verbatim" },
    forklaring: {
      sv: "Svaret består av meningar ordagrant ur kunskapsbasen. Finns ingen mening som svarar säger agenten det och erbjuder en kollega. Gäller svar på svenska.",
      en: "The answer consists of sentences taken word for word from the knowledge base. If no sentence answers, the agent says so and offers a colleague. Applies to answers in Swedish."
    }
  }
];

export const UTANFOR_AMNET: { varde: UtanforAmnet; etikett: Localized }[] = [
  { varde: "erbjud", etikett: { sv: "Erbjud en människa", en: "Offer a person" } },
  { varde: "eskalera", etikett: { sv: "Lämna över direkt", en: "Hand over right away" } }
];

/** Missnöjesgränsens steg i vyn. Ett sparat värde utanför stegen visas ändå (backenden tar 0 till 100). */
export const SENTIMENTGRANSER = [0, 10, 20, 30, 40, 50, 60];
export const MAX_MISSLYCKADE = 5;
export const AMNESOMRADE_TAK = 600;

// ---------------------------------------------------------------------------
// Inkorgar
// ---------------------------------------------------------------------------

/** En inkorg som `GET /inbox/mailboxes` lämnar den. Lösenordet följer aldrig med. */
export type Inkorg = {
  id: string | null;
  address: string | null;
  provider: string | null;
  status: string | null;
  host: string | null;
  last_sync_at: string | null;
  last_error: string | null;
  kan_synka: boolean;
  /** Mejlservern nekade den senaste hämtningen (lib/crm/inkorgslage.ts). Saknas hos en äldre backend. */
  behover_kopplas_om?: boolean;
  /** Kopplad med inloggningen hos Google eller Microsoft (inkorg_oauth.py), annars null. Saknas hos en äldre backend. */
  inloggning?: "google" | "microsoft" | null;
  /** Utskicken går från inkorgens egen adress (inkorg_sandning.py). */
  skickar_fran?: boolean;
  /**
   * Kan inte skicka, men kan loggas in hos den här leverantören i stället för app-lösenordet
   * (inkorg_oauth.inloggning_for_inkorg). Då är det steget som saknas. Saknas hos en äldre backend.
   */
  kan_logga_in?: "google" | "microsoft" | null;
  /** Vad inkorgen används till. Följer med när den loggas in på nytt. */
  syfte?: Syfte | null;
};

export type Guide = "google" | "microsoft" | "apple" | "annan";
export type Upptackt = {
  provider: string | null;
  host: string | null;
  leverantor: string | null;
  guide: Guide;
  /** Inloggningen hos Google eller Microsoft som gäller adressen, när den är uppsatt (null annars). */
  inloggning?: "google" | "microsoft" | null;
  /** Går adressen att koppla med app-lösenord? Falskt för Outlook och Microsoft 365. */
  app_losenord?: boolean;
};
export type Syfte = "support" | "leads" | "bada";
/** `POST /inbox/sync`: hur många som hämtades, och felet när hämtningen inte gick igenom. */
export type Synksvar = { fetched?: number; processed?: number; connected?: boolean; processing?: boolean; error?: string | null };

export const EPOST = /^[^@\s]+@[^@\s]+\.[^@\s]+$/;
export const LOSENORD_MIN = 6;

export const SYFTEN: { varde: Syfte; etikett: Localized; forklaring: Localized }[] = [
  { varde: "support", etikett: { sv: "Kundtjänst", en: "Customer service" }, forklaring: { sv: "Kundernas frågor blir ärenden.", en: "Customers' questions become cases." } },
  { varde: "leads", etikett: { sv: "Leads", en: "Leads" }, forklaring: { sv: "Svar från prospekt och nya leads.", en: "Replies from prospects and new leads." } },
  { varde: "bada", etikett: { sv: "Både kundtjänst och leads", en: "Both customer service and leads" }, forklaring: { sv: "Varje mejl sorteras till rätt håll.", en: "Each email is sorted the right way." } }
];

export const inkorgar = {
  lista: () => installningsAnrop<{ mailboxes?: Inkorg[]; kan_synka?: boolean }>("/inbox/mailboxes").then((s) => s?.mailboxes ?? []),
  upptack: (adress: string) => installningsAnrop<Upptackt>(`/inbox/mailboxes/upptack?adress=${encodeURIComponent(adress)}`),
  koppla: (kropp: { address: string; app_losenord: string; syfte: Syfte; imap_host?: string }) =>
    installningsAnrop<{ connected?: boolean; mailbox?: { id: string | null; address: string | null } }>("/inbox/mailboxes", { method: "POST", body: JSON.stringify(kropp) }),
  kopplaUr: (id: string) => installningsAnrop<{ deleted?: boolean }>(`/inbox/mailboxes/${encodeURIComponent(id)}`, { method: "DELETE" }),
  hamtaNu: () => installningsAnrop<Synksvar>("/inbox/sync", { method: "POST" }),
  /** Adressen hos Google eller Microsoft. Tillbaka kommer kunden via /api/inkorg/aterkomst (lib/crm/inkorgkoppling.ts). */
  startaInloggning: (leverantor: "google" | "microsoft", kropp: { syfte: Syfte; adress?: string }) =>
    installningsAnrop<{ adress: string }>(`/inbox/oauth/${leverantor}/start`, { method: "POST", body: JSON.stringify(kropp) })
};

/** Var app-lösenordet skapas, per leverantör: sidan kunden faktiskt behöver (samma som dagens guide). */
export const LOSENORDSGUIDE: Record<Guide, { lank?: { href: string; text: Localized }; steg: Localized[]; not?: Localized }> = {
  google: {
    lank: { href: "https://myaccount.google.com/apppasswords", text: { sv: "Google-kontot", en: "Google Account" } },
    steg: [
      { sv: "Logga in med kontot som tar emot kundmailen.", en: "Sign in with the account that receives customer email." },
      { sv: "Skriv Snajp som namn och tryck Skapa.", en: "Enter Snajp as the name and press Create." },
      { sv: "Kopiera koden på 16 tecken.", en: "Copy the 16-character code." }
    ],
    not: {
      sv: "Syns inte sidan måste tvåstegsverifiering slås på i Google-kontot först.",
      en: "If the page does not show, turn on 2-Step Verification in the Google Account first."
    }
  },
  apple: {
    lank: { href: "https://account.apple.com/account/manage", text: { sv: "Apple-kontot", en: "Apple Account" } },
    steg: [
      { sv: "Välj Inloggning och säkerhet, sedan Appspecifika lösenord.", en: "Choose Sign-In and Security, then App-Specific Passwords." },
      { sv: "Skapa ett lösenord med namnet Snajp.", en: "Create a password named Snajp." },
      { sv: "Kopiera lösenordet.", en: "Copy the password." }
    ]
  },
  microsoft: {
    lank: { href: "https://account.microsoft.com/security", text: { sv: "Microsoft-kontot", en: "Microsoft account" } },
    steg: [
      {
        sv: "Välj Avancerade säkerhetsalternativ, sedan Applösenord (kräver tvåstegsverifiering).",
        en: "Choose Advanced security options, then App passwords (requires two-step verification)."
      },
      { sv: "Skapa ett applösenord och kopiera det.", en: "Create an app password and copy it." }
    ],
    not: {
      sv: "Outlook och Microsoft 365 går oftast inte att koppla på det här sättet än: Microsoft har stängt inloggning med app-lösenord för de flesta konton. Hör av er till Snajp, så hjälper vi er.",
      en: "Outlook and Microsoft 365 usually cannot be connected this way yet: Microsoft has turned off sign-in with app passwords for most accounts. Get in touch with Snajp and we will help you."
    }
  },
  annan: {
    steg: [
      { sv: "Logga in hos er mejlleverantör.", en: "Sign in to your email provider." },
      {
        sv: "Skapa ett app-lösenord för IMAP (heter ibland applösenord eller e-postlösenord), eller använd kontots vanliga lösenord om leverantören tillåter det.",
        en: "Create an app password for IMAP (sometimes called application password or email password), or use the account's regular password if the provider allows it."
      }
    ]
  }
};

/**
 * Utfallet av den första hämtningen efter en koppling (IN-075), eller av Hämta nu.
 *
 * Backenden hämtar ur alla kundens kopplade inkorgar och sätter `error` om bara
 * en av dem felar, medan `fetched` räknar mejlen ur de andra. Hämtades något
 * sägs därför antalet först och felet sedan: att säga att inget hämtades vore fel.
 */
export function hamtningsutfall(svar: Synksvar | null, efterKoppling: boolean): { text: Localized; fel: boolean } {
  const hamtade = svar?.fetched ?? 0;
  if (svar?.error && hamtade > 0) {
    const fel = svar.error;
    if (efterKoppling) {
      return hamtade === 1
        ? {
            text: {
              sv: `Inkorgen är kopplad och 1 oläst mail är hämtat. En inkorg gick inte att läsa: ${fel}`,
              en: `The mailbox is connected and 1 unread email is fetched. One mailbox could not be read: ${fel}`
            },
            fel: true
          }
        : {
            text: {
              sv: `Inkorgen är kopplad och ${hamtade} olästa mail är hämtade. En inkorg gick inte att läsa: ${fel}`,
              en: `The mailbox is connected and ${hamtade} unread emails are fetched. One mailbox could not be read: ${fel}`
            },
            fel: true
          };
    }
    return hamtade === 1
      ? { text: { sv: `1 nytt mail är hämtat. En inkorg gick inte att läsa: ${fel}`, en: `1 new email is fetched. One mailbox could not be read: ${fel}` }, fel: true }
      : {
          text: { sv: `${hamtade} nya mail är hämtade. En inkorg gick inte att läsa: ${fel}`, en: `${hamtade} new emails are fetched. One mailbox could not be read: ${fel}` },
          fel: true
        };
  }
  if (!svar || svar.error) {
    return efterKoppling
      ? {
          text: {
            sv: "Inkorgen är kopplad. Första hämtningen gick inte igenom just nu, men nya mail hämtas automatiskt.",
            en: "The mailbox is connected. The first fetch did not go through right now, but new email is fetched automatically."
          },
          fel: false
        }
      : {
          text: svar?.error ? { sv: `Hämtningen gick inte igenom: ${svar.error}`, en: `The fetch did not go through: ${svar.error}` } : { sv: "Hämtningen gick inte igenom.", en: "The fetch did not go through." },
          fel: true
        };
  }
  const n = hamtade;
  if (efterKoppling) {
    if (n === 0) return { text: { sv: "Inkorgen är kopplad. Inga olästa mail just nu. Nya mail hämtas automatiskt.", en: "The mailbox is connected. No unread email right now. New email is fetched automatically." }, fel: false };
    if (n === 1)
      return {
        text: { sv: "Inkorgen är kopplad och 1 oläst mail är hämtat. Agenten sorterar det nu, och nya mail hämtas automatiskt.", en: "The mailbox is connected and 1 unread email is fetched. The agent is sorting it now, and new email is fetched automatically." },
        fel: false
      };
    return {
      text: {
        sv: `Inkorgen är kopplad och ${n} olästa mail är hämtade. Agenten sorterar dem nu, och nya mail hämtas automatiskt.`,
        en: `The mailbox is connected and ${n} unread emails are fetched. The agent is sorting them now, and new email is fetched automatically.`
      },
      fel: false
    };
  }
  if (n === 0) return { text: { sv: "Inga nya mail just nu.", en: "No new email right now." }, fel: false };
  if (n === 1) return { text: { sv: "1 nytt mail är hämtat. Agenten sorterar det nu.", en: "1 new email is fetched. The agent is sorting it now." }, fel: false };
  return { text: { sv: `${n} nya mail är hämtade. Agenten sorterar dem nu.`, en: `${n} new emails are fetched. The agent is sorting them now.` }, fel: false };
}
