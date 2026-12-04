/**
 * Kanalerna i inställningarna (`/dashboard/installningar/kanaler`, steg 5.4, SU-105
 * och SU-212): logiken utan gränssnitt, prövad i kanaler.test.ts. Inga
 * `@/`-importer, så att rotens testkörare kan läsa filen. SU-106 (ta emot
 * meddelandena från kanalerna) är backendens webhookändpunkt och byggs inte här.
 *
 * Beteendet är supportportalens `support-webb/components/integrationer/Kanaler.tsx`
 * och `Hemligheter.tsx`; svarens form och reglerna backendens
 * (`snajp-support/app/api/kanaler.py`, `app/kanaler/*.py`). Inget här avgör något
 * backenden avgör: läget, de saknade nycklarna och webhookadressen står i svaret.
 *
 * Hemligheterna (token, apphemlighet, signeringshemlighet, klienthemlighet)
 * skickas en gång och lämnas aldrig ut igen: `GET /kanaler` bär bara namnen med
 * värdet `[hemlighet]` (`lagring.offentlig`, `hemligheter.maskera_namn`).
 */

/** Text på båda språken (samma form som `Localized` i lib/i18n.tsx). */
export type Text = { sv: string; en: string };

export type Kanalnamn = "whatsapp" | "messenger" | "slack" | "teams";

/** `kanaler.ADAPTRAR`, i portalens ordning. */
export const KANALER: readonly Kanalnamn[] = ["whatsapp", "messenger", "slack", "teams"];

export const arKanal = (k: string): k is Kanalnamn => (KANALER as readonly string[]).includes(k);

/** En anslutning ur `GET /kanaler` (`lagring.offentlig` + `_med_webhook`). */
export type Anslutning = {
  id: string;
  kanal: string;
  namn: string;
  extern_id: string;
  /** `graph_version` (Meta) eller `app_tenant_id` (Teams). */
  konfig: Record<string, unknown>;
  /** Namn till `[hemlighet]`. Värdet lämnar aldrig backenden. */
  hemligheter: Record<string, string>;
  aktiv: boolean;
  created_at?: string | null;
  updated_at?: string | null;
  /** Null när miljön saknar en publik API-adress (SU-212). */
  webhook_url: string | null;
  saknade_hemligheter: string[];
};

/** Kanalens krav i svaret: hemligheternas namn och vad anslutningens id betyder (svensk mening). */
export type Kanalkrav = { hemligheter: string[]; extern_id: string };

export type Kanalsvar = { anslutningar: Anslutning[]; kanaler: Record<string, Kanalkrav>; webhook_bas: string | null };

/** `POST /kanaler/{id}/prova`: alltid 200 med `ok` och kanalens besked, utom 404 och 409. */
export type Kanalprov = { ok: boolean; besked: string; webhook_url?: string | null };

/** `NyAnslutning.namn` och `AndraAnslutning.namn`. */
export const NAMN_MAX = 80;
/** `NyAnslutning.extern_id`. */
export const EXTERN_ID_MAX = 200;
/** `_kontrollera_konfig`: varje värde är en sträng av högst 100 tecken ur `[A-Za-z0-9._-]`. */
export const KONFIG_MAX = 100;
const KONFIGVARDE = /^[A-Za-z0-9._-]*$/;

/** Adaptrarnas `hemligheter_kravs`, som reserv om svaret inte bär kanalens krav. */
const KRAV_STANDARD: Record<Kanalnamn, string[]> = {
  whatsapp: ["access_token", "app_secret", "verify_token"],
  messenger: ["access_token", "app_secret", "verify_token"],
  slack: ["bot_token", "signing_secret"],
  teams: ["app_password"]
};

export function kravFor(kanal: Kanalnamn, kanaler?: Record<string, Kanalkrav>): string[] {
  const ur = kanaler?.[kanal]?.hemligheter;
  return Array.isArray(ur) && ur.length > 0 ? ur : KRAV_STANDARD[kanal];
}

const NAMN: Record<Kanalnamn, Text> = {
  whatsapp: { sv: "WhatsApp", en: "WhatsApp" },
  messenger: { sv: "Messenger", en: "Messenger" },
  slack: { sv: "Slack", en: "Slack" },
  teams: { sv: "Microsoft Teams", en: "Microsoft Teams" }
};

/** Kanalens namn; en kanal vyn inte känner visas som den står. */
export function kanalnamn(kanal: string): Text {
  return arKanal(kanal) ? NAMN[kanal] : { sv: kanal, en: kanal };
}

const HEMLIGHETER: Record<string, { etikett: Text; hjalp?: Text }> = {
  access_token: { etikett: { sv: "Åtkomsttoken", en: "Access token" } },
  app_secret: {
    etikett: { sv: "Apphemlighet", en: "App secret" },
    hjalp: { sv: "Meta-appen, Appinställningar, Grundläggande, Apphemlighet.", en: "The Meta app, App settings, Basic, App secret." }
  },
  verify_token: {
    etikett: { sv: "Verifieringstoken", en: "Verify token" },
    hjalp: {
      sv: "En valfri sträng ni hittar på. Klistras in hos Meta tillsammans med webhookadressen.",
      en: "Any string you make up. Pasted at Meta together with the webhook address."
    }
  },
  bot_token: {
    etikett: { sv: "Bot-token", en: "Bot token" },
    hjalp: { sv: "Börjar med xoxb-. Finns under OAuth & Permissions.", en: "Starts with xoxb-. Found under OAuth & Permissions." }
  },
  signing_secret: {
    etikett: { sv: "Signing Secret", en: "Signing secret" },
    hjalp: { sv: "Finns under Basic Information, App Credentials.", en: "Found under Basic Information, App Credentials." }
  },
  app_password: {
    etikett: { sv: "Klienthemlighet", en: "Client secret" },
    hjalp: {
      sv: "Skapas under appregistreringens Certifikat och hemligheter i Microsoft Entra.",
      en: "Created under the app registration's Certificates and secrets in Microsoft Entra."
    }
  }
};

/** Hjälp som skiljer sig per kanal trots samma nyckelnamn. */
const KANALHJALP: Partial<Record<Kanalnamn, Record<string, Text>>> = {
  whatsapp: {
    access_token: { sv: "En systemanvändartoken med behörigheten whatsapp_business_messaging.", en: "A system user token with the permission whatsapp_business_messaging." }
  },
  messenger: { access_token: { sv: "Sidans åtkomsttoken, med behörigheten pages_messaging.", en: "The page's access token, with the permission pages_messaging." } }
};

export function hemlighet(kanal: string, namn: string): { etikett: Text; hjalp: Text | null } {
  const bas = HEMLIGHETER[namn];
  if (!bas) return { etikett: { sv: namn, en: namn }, hjalp: null };
  const egen = arKanal(kanal) ? KANALHJALP[kanal]?.[namn] : undefined;
  return { etikett: bas.etikett, hjalp: egen ?? bas.hjalp ?? null };
}

const EXTERN_ID: Record<Kanalnamn, { etikett: Text; hjalp: Text }> = {
  whatsapp: {
    etikett: { sv: "Numrets phone_number_id", en: "The number's phone_number_id" },
    hjalp: { sv: "Står i WhatsApp Manager under API-inställningar.", en: "Shown in WhatsApp Manager under API settings." }
  },
  messenger: {
    etikett: { sv: "Facebook-sidans id", en: "The Facebook page id" },
    hjalp: { sv: "Står under sidans Om, eller i Meta-appens Messenger-inställningar.", en: "Shown under the page's About, or in the Meta app's Messenger settings." }
  },
  slack: {
    etikett: { sv: "Arbetsytans team_id", en: "The workspace team_id" },
    hjalp: { sv: "Börjar med T. Står i arbetsytans adress och i appens Basic Information.", en: "Starts with T. Shown in the workspace address and in the app's Basic Information." }
  },
  teams: {
    etikett: { sv: "Botens Microsoft App ID", en: "The bot's Microsoft App ID" },
    hjalp: { sv: "Står under Konfiguration i Azure Bot.", en: "Shown under Configuration in Azure Bot." }
  }
};

export function externId(kanal: Kanalnamn): { etikett: Text; hjalp: Text } {
  return EXTERN_ID[kanal];
}

/** Portalens instruktion per kanal (`STEG` i Kanaler.tsx), steg för steg. */
const INSTRUKTION: Record<Kanalnamn, Text[]> = {
  whatsapp: [
    {
      sv: "I Meta-appen: WhatsApp, Konfiguration, Webhook. Där klistrar ni in webhookadressen och er verifieringstoken när anslutningen är sparad.",
      en: "In the Meta app: WhatsApp, Configuration, Webhook. Paste the webhook address and your verify token there once the connection is saved."
    },
    { sv: "Prenumerera på fältet messages.", en: "Subscribe to the field messages." },
    { sv: "Anslutningens id är numrets phone_number_id, under WhatsApp, API-inställningar.", en: "The connection id is the number's phone_number_id, under WhatsApp, API settings." }
  ],
  messenger: [
    {
      sv: "I Meta-appen: Messenger, Inställningar, Webhooks. Där klistrar ni in webhookadressen och er verifieringstoken när anslutningen är sparad.",
      en: "In the Meta app: Messenger, Settings, Webhooks. Paste the webhook address and your verify token there once the connection is saved."
    },
    { sv: "Prenumerera sidan på messages och messaging_postbacks.", en: "Subscribe the page to messages and messaging_postbacks." },
    { sv: "Anslutningens id är Facebook-sidans id.", en: "The connection id is the Facebook page id." }
  ],
  slack: [
    {
      sv: "På api.slack.com/apps: Event Subscriptions, Request URL är webhookadressen när anslutningen är sparad.",
      en: "At api.slack.com/apps: Event Subscriptions, the Request URL is the webhook address once the connection is saved."
    },
    { sv: "Bot events: message.im och app_mention.", en: "Bot events: message.im and app_mention." },
    {
      sv: "OAuth-scopes: chat:write, im:history och app_mentions:read, gärna också users:read och users:read.email.",
      en: "OAuth scopes: chat:write, im:history and app_mentions:read, preferably also users:read and users:read.email."
    },
    { sv: "Anslutningens id är arbetsytans team_id (börjar med T).", en: "The connection id is the workspace team_id (starts with T)." }
  ],
  teams: [
    {
      sv: "I Azure Bot: Konfiguration, Messaging endpoint är webhookadressen när anslutningen är sparad.",
      en: "In Azure Bot: Configuration, the Messaging endpoint is the webhook address once the connection is saved."
    },
    { sv: "Under Kanaler: lägg till Microsoft Teams.", en: "Under Channels: add Microsoft Teams." },
    {
      sv: "Anslutningens id är botens Microsoft App ID. För en single-tenant-bot anger ni också Entra-tenantens id.",
      en: "The connection id is the bot's Microsoft App ID. For a single-tenant bot you also enter the Entra tenant id."
    }
  ]
};

export function instruktion(kanal: Kanalnamn): Text[] {
  return INSTRUKTION[kanal];
}

// ---------------------------------------------------------------------------
// Formuläret: ny anslutning och ändring
// ---------------------------------------------------------------------------

export type Kanalutkast = {
  kanal: Kanalnamn;
  namn: string;
  externId: string;
  /** Bara Teams: `konfig.app_tenant_id`. */
  entraTenant: string;
  /** Namn till det skrivna värdet. Ett tomt värde är inte ifyllt. */
  hemligheter: Record<string, string>;
};

/** Fältfel per fält: `namn`, `externId`, `entraTenant` och `hemlighet.<namn>`. */
export type Kanalfaltfel = Record<string, Text>;

function provaNamn(namn: string, fel: Kanalfaltfel) {
  if (namn.trim().length > NAMN_MAX) fel.namn = { sv: `Namnet får vara högst ${NAMN_MAX} tecken.`, en: `The name can be at most ${NAMN_MAX} characters.` };
}

function provaEntra(kanal: string, varde: string, fel: Kanalfaltfel) {
  if (kanal !== "teams") return;
  const v = varde.trim();
  if (v.length > KONFIG_MAX) fel.entraTenant = { sv: `Id:t får vara högst ${KONFIG_MAX} tecken.`, en: `The id can be at most ${KONFIG_MAX} characters.` };
  else if (!KONFIGVARDE.test(v)) fel.entraTenant = { sv: "Id:t får bara innehålla bokstäver a till z, siffror, punkt, bindestreck och _.", en: "The id can only contain letters a to z, digits, dot, hyphen and _." };
}

/**
 * Prövar en ny anslutning som backenden prövar den: id:t krävs (1 till 200),
 * namnet högst 80, Teams-id:t som `_kontrollera_konfig`, och varje nyckel
 * kanalen kräver ifylld (portalen släpper inte Anslut förrän de är det).
 * `steg` prövar bara stegets fält i guiden.
 */
export function provaUtkast(u: Kanalutkast, krav: readonly string[], steg: "uppgifter" | "nycklar" | "alla" = "alla"): Kanalfaltfel {
  const fel: Kanalfaltfel = {};
  if (steg !== "nycklar") {
    provaNamn(u.namn, fel);
    const id = u.externId.trim();
    if (!id) fel.externId = { sv: "Fyll i anslutningens id.", en: "Fill in the connection id." };
    else if (id.length > EXTERN_ID_MAX) fel.externId = { sv: `Id:t får vara högst ${EXTERN_ID_MAX} tecken.`, en: `The id can be at most ${EXTERN_ID_MAX} characters.` };
    provaEntra(u.kanal, u.entraTenant, fel);
  }
  if (steg !== "uppgifter") {
    for (const namn of krav) {
      if (!(u.hemligheter[namn] ?? "")) {
        const e = hemlighet(u.kanal, namn).etikett;
        fel[`hemlighet.${namn}`] = { sv: `Fyll i ${e.sv.toLocaleLowerCase("sv-SE")}.`, en: `Fill in the ${e.en.toLocaleLowerCase("en-GB")}.` };
      }
    }
  }
  return fel;
}

const ifyllda = (h: Record<string, string>) => Object.fromEntries(Object.entries(h).filter(([, v]) => typeof v === "string" && v !== ""));

/** Kroppen till `POST /kanaler` (`NyAnslutning`). */
export function nyKropp(u: Kanalutkast): { kanal: Kanalnamn; namn: string; extern_id: string; konfig: Record<string, string>; hemligheter: Record<string, string> } {
  const entra = u.entraTenant.trim();
  return {
    kanal: u.kanal,
    namn: u.namn.trim(),
    extern_id: u.externId.trim(),
    konfig: u.kanal === "teams" && entra ? { app_tenant_id: entra } : {},
    hemligheter: ifyllda(u.hemligheter)
  };
}

export type Kanalandring = { namn: string; entraTenant: string; hemligheter: Record<string, string> };

export function provaAndring(a: Pick<Anslutning, "kanal">, u: Kanalandring): Kanalfaltfel {
  const fel: Kanalfaltfel = {};
  provaNamn(u.namn, fel);
  provaEntra(a.kanal, u.entraTenant, fel);
  return fel;
}

/**
 * Kroppen till `PATCH /kanaler/{id}` (`AndraAnslutning`): bara det som ändrats,
 * och en nyckel bara när ett nytt värde skrivits (backenden slår ihop dem med de
 * sparade, `sla_ihop_hemligheter`). Null när ingenting ändrats.
 */
export function andringsKropp(
  a: Pick<Anslutning, "kanal" | "namn" | "konfig">,
  u: Kanalandring
): { namn?: string; konfig?: Record<string, string>; hemligheter?: Record<string, string> } | null {
  const ut: { namn?: string; konfig?: Record<string, string>; hemligheter?: Record<string, string> } = {};
  const namn = u.namn.trim();
  if (namn !== (a.namn ?? "")) ut.namn = namn;
  if (a.kanal === "teams") {
    const nu = typeof a.konfig?.app_tenant_id === "string" ? a.konfig.app_tenant_id : "";
    const nytt = u.entraTenant.trim();
    if (nytt !== nu) ut.konfig = nytt ? { app_tenant_id: nytt } : {};
  }
  const nya = ifyllda(u.hemligheter);
  if (Object.keys(nya).length > 0) ut.hemligheter = nya;
  return Object.keys(ut).length > 0 ? ut : null;
}

// ---------------------------------------------------------------------------
// Läget, provet och felen
// ---------------------------------------------------------------------------

export type Kanallage = "aktiv" | "avstangd" | "saknar_nycklar";

/** Avstängd först (agenten svarar inte alls), sedan saknade nycklar (`saknade_hemligheter`). */
export function lage(a: Pick<Anslutning, "aktiv" | "saknade_hemligheter">): Kanallage {
  if (!a.aktiv) return "avstangd";
  return (a.saknade_hemligheter ?? []).length > 0 ? "saknar_nycklar" : "aktiv";
}

const utanTankstreck = (s: string) => s.replace(/\s+—\s+/g, ", ");

/** Adaptrarnas meningar (`kontrollera` och `KanalFel`), med sitt par. */
const KANDA: Record<string, string> = {
  "Botens app-ID och klienthemlighet godkändes av Microsoft Entra.": "Microsoft Entra accepted the bot's app ID and client secret.",
  "Åtkomsttoken har gått ut eller dragits tillbaka. Skapa en ny i Meta-appen.": "The access token has expired or been revoked. Create a new one in the Meta app.",
  "Appen saknar behörighet för det här anropet.": "The app lacks permission for this call.",
  "Åtkomsttoken saknas för anslutningen.": "The connection has no access token.",
  "Bot-token är ogiltig.": "The bot token is invalid.",
  "Bot-token saknas.": "The bot token is missing.",
  "Bot-token saknas för anslutningen.": "The connection has no bot token.",
  "Bot-token hör till en app som tagits bort eller inaktiverats.": "The bot token belongs to an app that has been removed or deactivated.",
  "Bot-token har dragits tillbaka.": "The bot token has been revoked.",
  "Appen saknar behörighet (scope) för anropet.": "The app lacks permission (scope) for the call.",
  "Slack begränsar anropen just nu. Försök igen om en stund.": "Slack is limiting calls right now. Try again in a moment.",
  "Botens klienthemlighet saknas.": "The bot's client secret is missing.",
  "Anslutningen finns inte.": "The connection does not exist."
};

const MONSTER: [RegExp, (m: RegExpMatchArray) => string][] = [
  [/^Ansluten till sidan (.+)\.$/, (m) => `Connected to the page ${m[1]}.`],
  [/^Ansluten till (.+) som (.+)\.$/, (m) => `Connected to ${m[1]} as ${m[2]}.`],
  [/^Ansluten till (.+)\.$/, (m) => `Connected to ${m[1]}.`],
  [/^Token hör till arbetsytan (.+), inte (.+)\.$/, (m) => `The token belongs to the workspace ${m[1]}, not ${m[2]}.`],
  [/^Token hör till (.+), inte sidan (.+)\.$/, (m) => `The token belongs to ${m[1]}, not the page ${m[2]}.`],
  [/^Saknar hemligheter: (.+)\.$/, (m) => `Missing secrets: ${m[1]}.`],
  [/^Meta svarade (\d+): ([\s\S]*)$/, (m) => `Meta answered ${m[1]}: ${m[2]}`],
  [/^Slack avvisade anropet \((.+)\)\.$/, (m) => `Slack rejected the call (${m[1]}).`],
  [/^Slack svarade (\d+) utan läsbart svar\.$/, (m) => `Slack answered ${m[1]} without a readable reply.`],
  [/^(Meta|Slack|Teams) gick inte att nå \((.+)\)\.$/, (m) => `${m[1]} could not be reached (${m[2]}).`],
  [/^Microsoft svarade (\d+)/, (m) => `Microsoft answered ${m[1]}.`],
  [/^Microsoft gav ingen token för boten/, () => "Microsoft gave the bot no token. Check the app ID, the client secret and the Entra tenant id."],
  [/^Okända inställningar för (\S+): (.+)\.$/, (m) => `Unknown settings for ${m[1]}: ${m[2]}.`],
  [/^Okänd kanal\. Tillåtna: (.+)\.$/, (m) => `Unknown channel. Allowed: ${m[1]}.`],
  [/^(\S+) har ett ogiltigt värde\.$/, (m) => `${m[1]} has an invalid value.`],
  [/^Hemlighetsnamnet (.+) är ogiltigt\.$/, (m) => `The secret name ${m[1]} is invalid.`]
];

function oversatt(t: string): string | null {
  if (Object.prototype.hasOwnProperty.call(KANDA, t)) return KANDA[t];
  for (const [monster, en] of MONSTER) {
    const m = t.match(monster);
    if (m) return en(m);
  }
  return null;
}

/** Provets besked på båda språken. Microsofts sista mening med Microsofts egen text kortas inte: den säger vad som är fel. */
export function provbesked(svar: Kanalprov): { ok: boolean; text: Text } {
  const t = (svar.besked ?? "").trim();
  const en = oversatt(t);
  return { ok: svar.ok === true, text: { sv: utanTankstreck(t), en: en ?? (svar.ok ? "The channel accepted the keys." : "The channel did not accept the test.") } };
}

/** En nyckelmening som nämner miljövariabeln: aldrig ordagrant till kunden (app-08, Oklarhet 10). */
const UTAN_NYCKEL: Text = {
  sv: "Nycklar kan inte sparas i den här miljön just nu. Skriv till oss, så rättar vi det.",
  en: "Keys cannot be saved in this environment right now. Write to us and we will fix it."
};
const OLASBAR: Text = {
  sv: "De sparade nycklarna går inte att läsa längre. Ta bort anslutningen och anslut kanalen igen.",
  en: "The saved keys can no longer be read. Remove the connection and connect the channel again."
};

/** Backendens svenska fel från `kanaler.py` på båda språken (SU-212). */
export function kanalfel(sv: string, status?: number): Text {
  const t = sv.trim();
  if (status === 503 || /^INTEGRATION_NYCKEL saknas/.test(t)) return UTAN_NYCKEL;
  if (/INTEGRATION_NYCKEL/.test(t)) return OLASBAR;
  const dubblett = t.match(/^(\S+) med id (.+) är redan ansluten \(här eller hos en annan kund\)\.$/);
  if (dubblett) {
    const k = kanalnamn(dubblett[1]);
    return { sv: `${k.sv} med id ${dubblett[2]} är redan ansluten, här eller hos en annan kund.`, en: `${k.en} with id ${dubblett[2]} is already connected, here or for another customer.` };
  }
  const en = oversatt(t);
  return { sv: utanTankstreck(t), en: en ?? "Something went wrong. Try again in a moment." };
}

// ---------------------------------------------------------------------------
// Rätten
// ---------------------------------------------------------------------------

export type Skal = "lasare" | "besok" | "demo";

/**
 * Vad den som tittar får göra. Läsrollen skriver ingenting (proxyn svarar 403).
 * Under ett kundbesök märker proxyn skrivningar som test, men `kanaler.py` läser
 * inte `is_test`: att ansluta, ändra, slå av och ta bort ändrar kundens riktiga
 * kanaler, och provet anropar Meta, Slack eller Microsoft med kundens nycklar.
 * Allt det är avstängt då, med skälet. I demon ändras ingenting.
 */
export function ratt({ lasare, besok, demo }: { lasare: boolean; besok: boolean; demo: boolean }): { skriva: boolean; prova: boolean; skal: Skal | null } {
  const skal: Skal | null = lasare ? "lasare" : besok ? "besok" : demo ? "demo" : null;
  return { skriva: skal == null, prova: skal == null, skal };
}
