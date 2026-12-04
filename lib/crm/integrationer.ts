/**
 * Integrationerna i inställningarna (`/dashboard/installningar/integrationer`, steg 5.4,
 * SU-107, SU-213, IN-160 till IN-165): kundens egna system som supportagenten får
 * som verktyg, HTTP-förfrågningar och MCP-servrar. IN-166 (agenten använder
 * integrationerna under ett ärende) är backend och byggs inte här: ytan ställer
 * bara in det agenten sedan använder. Logiken utan gränssnitt, prövad
 * i integrationer.test.ts. Inga `@/`-importer, så att rotens testkörare kan läsa filen.
 *
 * Beteendet är supportportalens `support-webb/components/integrationer/System.tsx`;
 * svarens form och reglerna backendens (`snajp-support/app/api/integrationer.py`,
 * `app/integrationer/modell.py`). Formuläret prövar det backenden prövar, så att
 * felet står vid fältet innan något skickas; backenden prövar ändå igen (nätvakten
 * och JMESPath bara där), och dess besked visas som det står.
 *
 * Hemligheterna skickas en gång och lämnas aldrig ut: `GET /integrationer` bär
 * namnen med värdet `[hemlighet]` (`lagring.offentlig`).
 */

/** Text på båda språken (samma form som `Localized` i lib/i18n.tsx). */
export type Text = { sv: string; en: string };

export type Integrationstyp = "http" | "mcp";

/** En integration ur `GET /integrationer` (`lagring.offentlig`). */
export type Integration = {
  id: string;
  typ: Integrationstyp;
  namn: string;
  beskrivning: string;
  konfig: Record<string, unknown>;
  /** Namn till `[hemlighet]`. Värdet lämnar aldrig backenden. */
  hemligheter: Record<string, string>;
  aktiv: boolean;
  created_at?: string | null;
  updated_at?: string | null;
};

export type Integrationssvar = {
  integrationer: Integration[];
  /** `modell.KONTEXTNAMN`: det koden fyller i ur ärendet. */
  kontextvarden: string[];
  /** `modell.HANDELSER`: händelse till de `handelse.*`-värden koden fyller i. */
  handelser: Record<string, string[]>;
};

export type Schemaegenskap = { type?: string; description?: string; enum?: unknown[]; default?: unknown };
export type Argumentschema = { type?: string; properties?: Record<string, Schemaegenskap>; required?: string[] };

/** Ett verktyg ur `GET /integrationer/{id}/verktyg`. */
export type Verktyg = {
  namn: string;
  /** HTTP: förfrågans `name`. */
  forfragan?: string;
  beskrivning: string;
  argument: Argumentschema;
  skrivande: boolean;
  handelse?: string | null;
  synligt_for_agenten: boolean;
};

/** `Verktygsresultat.for_modellen()`. */
export type Provresultat = { verktyg: string; data?: string; status?: number; fel?: string; simulerat?: boolean; besked?: string };
/** `Verktygsresultat.for_logg()`: vad som hände, aldrig svarsdatan. */
export type Provlogg = { verktyg?: string; ok?: boolean; status?: number | null; fel?: string | null; simulerad?: boolean; skrivande?: boolean; latens_ms?: number; tecken?: number };
/** `POST /integrationer/{id}/prova`: ett resultat, eller för MCP utan verktyg bara anslutningen. */
export type Provsvar = { resultat?: Provresultat; logg?: Provlogg; ansluten?: boolean; verktyg?: string[] };

export const METODER = ["GET", "POST", "PUT", "PATCH", "DELETE"] as const;
export type Metod = (typeof METODER)[number];
export const TYPER = ["string", "number", "integer", "boolean", "object", "array"] as const;
export type Typ = (typeof TYPER)[number];

/** `modell.KONTEXTNAMN`, som reserv om svaret inte bär listan. */
export const KONTEXTNAMN = ["kund.email", "kund.namn", "kund.telefon", "kund.id", "arende.id", "arende.kategori", "kanal", "tenant.namn"];

/** Backendens gränser (Pydantic-fälten i `NyIntegration`, `HttpForfragan`, `Platshallare`, `HttpKonfig`, `McpKonfig`). */
export const GRANSER = {
  namn: 80,
  beskrivning: 500,
  forfraganNamn: 60,
  forfraganBeskrivning: 800,
  urlMin: 8,
  url: 2000,
  svarsvag: 300,
  parameterNyckel: 40,
  parameterBeskrivning: 400,
  forfragningar: 25,
  mcpVerktyg: 100,
  authRubrik: 80
} as const;

const HEMLIGHETSNAMN = /^[A-Za-z_][A-Za-z0-9_]{0,39}$/;
const RUBRIKNAMN = /^[A-Za-z0-9!#$%&'*+.^_`|~-]+$/;
const PARAMETERNYCKEL = /^[A-Za-z_][A-Za-z0-9_]*$/;
const PLATSHALLARE = /\{\{\s*([A-Za-z_][A-Za-z0-9_]*(?:\.[A-Za-z_][A-Za-z0-9_]*)?)\s*\}\}/g;
const HEMLIGHET_PREFIX = "hemlighet.";

// ---------------------------------------------------------------------------
// Platshållarna
// ---------------------------------------------------------------------------

/** Varje platshållarnamn i en sträng eller JSON-struktur, även i nycklar (`modell.platshallare_i`). Sorterade. */
export function platshallareI(varde: unknown): string[] {
  const hittade = new Set<string>();
  const ga = (v: unknown) => {
    if (typeof v === "string") {
      for (const m of v.matchAll(PLATSHALLARE)) hittade.add(m[1]);
    } else if (Array.isArray(v)) {
      v.forEach(ga);
    } else if (v && typeof v === "object") {
      for (const [k, x] of Object.entries(v)) {
        ga(k);
        ga(x);
      }
    }
  };
  ga(varde);
  return [...hittade].sort();
}

export type Platshallarslag = "hemlighet" | "kontext" | "handelse" | "argument";

/**
 * Vem som fyller i platshållaren: koden ur nycklarna (`{{hemlighet.x}}`, eller ett
 * bart namn som är en sparad hemlighet), koden ur ärendet (kontextvärdena), koden
 * vid händelsen (`handelse.*`), eller agenten (allt annat).
 */
export function slag(namn: string, hemlighetsnamn: readonly string[] = [], kontext: readonly string[] = KONTEXTNAMN): Platshallarslag {
  if (namn.startsWith(HEMLIGHET_PREFIX)) return "hemlighet";
  if (namn.startsWith("handelse.")) return "handelse";
  if (kontext.includes(namn)) return "kontext";
  if (!namn.includes(".") && hemlighetsnamn.includes(namn)) return "hemlighet";
  return "argument";
}

/** `modell.slug`: "Sök order (v2)" blir "sok_order_v2". */
export function slug(text: string, max = 48): string {
  const ascii = text.normalize("NFKD").replace(/[^\x00-\x7f]/g, "");
  const ren = ascii.toLowerCase().replace(/[^a-z0-9]+/g, "_").replace(/^_+|_+$/g, "");
  return (ren || "verktyg").slice(0, max).replace(/_+$/, "");
}

/** Verktygets namn för agenten (`HttpForfragan.verktygsnamn`). */
export const verktygsnamn = (name: string) => `request_${slug(name)}`;

/** `HttpForfragan.ar_skrivande`: allt utom GET skriver, om inte `skrivande` säger annat. */
export function arSkrivande(method: string, skrivande?: boolean | null): boolean {
  return skrivande == null ? method.toUpperCase() !== "GET" : skrivande;
}

// ---------------------------------------------------------------------------
// Formulärets modell: förfrågningar och MCP-server
// ---------------------------------------------------------------------------

export type Rubrikrad = { namn: string; varde: string };
export type Parameterrad = {
  key: string;
  type: Typ;
  description: string;
  /** Tomt: agenten måste fylla i den, om inte `tomStandard` säger att standardvärdet är tom text. */
  standard: string;
  /**
   * Den sparade parametern har ett standardvärde som är tom text (`"default": ""`).
   * Backenden räknar bara en parameter UTAN `default` som krävd, så skillnaden
   * mellan "inget standardvärde" och "tom text" måste bäras genom formuläret.
   * Fältet släpper flaggan så fort någon skriver i det.
   */
  tomStandard?: boolean;
  enum?: unknown[];
};
export type Forfraganutkast = {
  name: string;
  description: string;
  method: Metod;
  url: string;
  headers: Rubrikrad[];
  /** JSON (börjar med { eller [) eller fri text. Tomt: ingen kropp. */
  body: string;
  placeholders: Parameterrad[];
  responsePath: string;
  /** `auto` följer metoden (allt utom GET skriver). */
  skrivande: "auto" | "ja" | "nej";
  /** Händelsen förfrågan är bunden till, eller tomt. */
  handelse: string;
};

export function tomForfragan(): Forfraganutkast {
  return { name: "", description: "", method: "GET", url: "https://", headers: [], body: "", placeholders: [], responsePath: "", skrivande: "auto", handelse: "" };
}

const strang = (v: unknown) => (typeof v === "string" ? v : v == null ? "" : String(v));
const somText = (v: unknown) => (v == null ? "" : typeof v === "string" ? v : JSON.stringify(v));
const arTyp = (t: unknown): t is Typ => (TYPER as readonly string[]).includes(String(t));
const arMetod = (m: string): m is Metod => (METODER as readonly string[]).includes(m);

/** Ett tomt objekt, som värde eller som JSON-text. Backenden godtar `{}` som kropp för GET (modell.py). */
function arTomtObjekt(v: unknown): boolean {
  if (typeof v === "string") return /^\s*\{\s*\}\s*$/.test(v);
  return v != null && typeof v === "object" && !Array.isArray(v) && Object.keys(v).length === 0;
}

/** Kroppen räknas som tom: ingen text, eller för GET ett tomt objekt (`"body": {}` som backenden godtar). */
function utanKropp(method: string, body: string): boolean {
  return body.trim() === "" || (method === "GET" && arTomtObjekt(body));
}

/** Den sparade konfigen som formulärets förfrågningar. */
export function forfragningarUrKonfig(konfig: Record<string, unknown> | null | undefined): Forfraganutkast[] {
  const requests = Array.isArray(konfig?.requests) ? (konfig.requests as Record<string, unknown>[]) : [];
  const handelser = (konfig?.handelser && typeof konfig.handelser === "object" ? konfig.handelser : {}) as Record<string, unknown>;
  return requests.map((r) => {
    const name = strang(r.name);
    const metod = strang(r.method || "GET").toUpperCase();
    const headers = r.headers && typeof r.headers === "object" ? Object.entries(r.headers as Record<string, unknown>).map(([namn, varde]) => ({ namn, varde: strang(varde) })) : [];
    const body = r.body == null || r.body === "" || (metod === "GET" && arTomtObjekt(r.body)) ? "" : typeof r.body === "string" ? r.body : JSON.stringify(r.body, null, 2);
    const placeholders = Array.isArray(r.placeholders)
      ? (r.placeholders as Record<string, unknown>[]).map((p) => ({
          key: strang(p.key),
          type: arTyp(p.type) ? p.type : ("string" as Typ),
          description: strang(p.description),
          standard: somText(p.default),
          ...(typeof p.default === "string" && p.default.trim() === "" ? { tomStandard: true } : {}),
          ...(Array.isArray(p.enum) ? { enum: p.enum } : {})
        }))
      : [];
    const handelse = Object.entries(handelser).find(([, n]) => n === name)?.[0] ?? "";
    return {
      name,
      description: strang(r.description),
      method: arMetod(metod) ? metod : "GET",
      url: strang(r.url),
      headers,
      body,
      placeholders,
      responsePath: strang(r.responsePath),
      skrivande: r.skrivande === true ? "ja" : r.skrivande === false ? "nej" : "auto",
      handelse
    };
  });
}

/** Ett standardvärde tolkat efter typen. `undefined` när texten är tom, `null` när den inte går att tolka. */
function tolka(typ: Typ, text: string): unknown {
  const t = text.trim();
  if (t === "") return undefined;
  if (typ === "string") return text;
  if (typ === "number") return Number.isFinite(Number(t)) ? Number(t) : null;
  if (typ === "integer") return Number.isInteger(Number(t)) ? Number(t) : null;
  if (typ === "boolean") return t === "true" ? true : t === "false" ? false : null;
  try {
    const v: unknown = JSON.parse(t);
    if (typ === "array" ? Array.isArray(v) : v != null && typeof v === "object" && !Array.isArray(v)) return v;
  } catch {
    // faller till null
  }
  return null;
}

const arJsonText = (t: string) => /^\s*[{[]/.test(t);

/** Formulärets förfrågningar som konfigen backenden tar emot (Ebbots `http_request` plus `skrivande` och `handelser`). */
export function konfigUrForfragningar(fs: readonly Forfraganutkast[]): { konfig: Record<string, unknown> } {
  const handelser: Record<string, string> = {};
  const requests = fs.map((f) => {
    const name = f.name.trim();
    if (f.handelse) handelser[f.handelse] = name;
    const headers = Object.fromEntries(f.headers.filter((h) => h.namn.trim() !== "").map((h) => [h.namn.trim(), h.varde]));
    const ut: Record<string, unknown> = { name, description: f.description.trim(), method: f.method, url: f.url.trim(), headers };
    if (!utanKropp(f.method, f.body)) {
      let body: unknown = f.body;
      if (arJsonText(f.body)) {
        try {
          body = JSON.parse(f.body);
        } catch {
          body = f.body;
        }
      }
      ut.body = body;
    }
    ut.placeholders = f.placeholders
      .filter((p) => p.key.trim() !== "")
      .map((p) => {
        const rad: Record<string, unknown> = { key: p.key.trim(), type: p.type, description: p.description.trim() };
        const standard = tolka(p.type, p.standard);
        if (standard !== undefined && standard !== null) rad.default = standard;
        else if (standard === null) rad.default = p.standard;
        // Ett standardvärde som är tom text står kvar: utan `default` blir parametern krävd (modell.py).
        else if (p.tomStandard) rad.default = p.standard;
        if (p.enum) rad.enum = p.enum;
        return rad;
      });
    if (f.responsePath.trim()) ut.responsePath = f.responsePath.trim();
    if (f.skrivande !== "auto") ut.skrivande = f.skrivande === "ja";
    return ut;
  });
  return { konfig: { requests, handelser } };
}

export type Mcputkast = { url: string; transport: "streamable_http" | "sse"; authRubrik: string; headers: Rubrikrad[]; tillatna: string; skrivande: string };

export const listaUrText = (t: string) =>
  t
    .split(/[,\n]/)
    .map((s) => s.trim())
    .filter(Boolean);

export function mcpUrKonfig(konfig: Record<string, unknown> | null | undefined): Mcputkast {
  const k = konfig ?? {};
  const lista = (v: unknown) => (Array.isArray(v) ? v.map(strang).join(", ") : "");
  return {
    url: strang(k.url),
    transport: k.transport === "sse" ? "sse" : "streamable_http",
    authRubrik: strang(k.auth_header_name) || "Authorization",
    headers: k.headers && typeof k.headers === "object" ? Object.entries(k.headers as Record<string, unknown>).map(([namn, varde]) => ({ namn, varde: strang(varde) })) : [],
    tillatna: lista(k.tillatna_verktyg),
    skrivande: lista(k.skrivande_verktyg)
  };
}

export function konfigUrMcp(u: Mcputkast): Record<string, unknown> {
  return {
    url: u.url.trim(),
    transport: u.transport,
    auth_header_name: u.authRubrik.trim() || "Authorization",
    headers: Object.fromEntries(u.headers.filter((h) => h.namn.trim() !== "").map((h) => [h.namn.trim(), h.varde])),
    tillatna_verktyg: listaUrText(u.tillatna),
    skrivande_verktyg: listaUrText(u.skrivande)
  };
}

// ---------------------------------------------------------------------------
// Prövningen (samma regler som backenden, felet vid fältet)
// ---------------------------------------------------------------------------

/** Fältfel per fält: `namn`, `url`, `headers.0.namn`, `placeholders.1.key` och så vidare. */
export type Faltfel = Record<string, Text>;

export function provaSystemet(u: { namn: string; beskrivning: string }, andraNamn: readonly string[]): Faltfel {
  const fel: Faltfel = {};
  const namn = u.namn.trim();
  if (!namn) fel.namn = { sv: "Ge systemet ett namn.", en: "Give the system a name." };
  else if (namn.length > GRANSER.namn) fel.namn = { sv: `Namnet får vara högst ${GRANSER.namn} tecken.`, en: `The name can be at most ${GRANSER.namn} characters.` };
  else if (andraNamn.some((n) => n.toLocaleLowerCase("sv-SE") === namn.toLocaleLowerCase("sv-SE")))
    fel.namn = { sv: `Det finns redan en integration som heter ${namn}.`, en: `There is already an integration called ${namn}.` };
  if (u.beskrivning.trim().length > GRANSER.beskrivning)
    fel.beskrivning = { sv: `Beskrivningen får vara högst ${GRANSER.beskrivning} tecken.`, en: `The description can be at most ${GRANSER.beskrivning} characters.` };
  return fel;
}

function provaRubriker(rader: readonly Rubrikrad[], fel: Faltfel) {
  rader.forEach((h, i) => {
    const namn = h.namn.trim();
    if (!namn && !h.varde) return;
    if (!namn) fel[`headers.${i}.namn`] = { sv: "Ge rubriken ett namn.", en: "Give the header a name." };
    else if (!RUBRIKNAMN.test(namn)) fel[`headers.${i}.namn`] = { sv: "Rubrikens namn får inte ha mellanslag eller å, ä, ö.", en: "The header name cannot have spaces or special letters." };
    if (/[\r\n]/.test(h.varde)) fel[`headers.${i}.varde`] = { sv: "Värdet får inte ha radbrytningar.", en: "The value cannot have line breaks." };
  });
}

/** `natvakt._FORBJUDNA_SUFFIX` och `_FORBJUDNA_VARDAR`. */
const FORBJUDNA_SUFFIX = [".local", ".localhost", ".internal", ".home.arpa", ".lan", ".intranet", ".corp"];
const FORBJUDNA_VARDAR = new Set(["localhost", "metadata", "metadata.google.internal"]);

/** IPv4-nät som inte är globalt routbara (Pythons `is_global` och multicast), som [nät, prefixlängd]. */
const ICKE_GLOBALA_V4: [number, number][] = [
  [0x00000000, 8], // 0.0.0.0/8
  [0x0a000000, 8], // 10/8
  [0x64400000, 10], // 100.64/10 (CGNAT)
  [0x7f000000, 8], // 127/8
  [0xa9fe0000, 16], // 169.254/16 (länklokalt, metadatatjänsten)
  [0xac100000, 12], // 172.16/12
  [0xc0000000, 24], // 192.0.0/24
  [0xc0000200, 24], // 192.0.2/24
  [0xc0a80000, 16], // 192.168/16
  [0xc6120000, 15], // 198.18/15
  [0xc6336400, 24], // 198.51.100/24
  [0xcb007100, 24], // 203.0.113/24
  [0xe0000000, 4], // 224/4 (multicast)
  [0xf0000000, 4] // 240/4 och 255.255.255.255
];

function ipv4Tal(text: string): number | null {
  const m = text.match(/^(\d{1,3})\.(\d{1,3})\.(\d{1,3})\.(\d{1,3})$/);
  if (!m) return null;
  const delar = m.slice(1).map(Number);
  if (delar.some((d, i) => d > 255 || (m[i + 1].length > 1 && m[i + 1].startsWith("0")))) return null;
  return ((delar[0] << 24) >>> 0) + (delar[1] << 16) + (delar[2] << 8) + delar[3];
}

const ipv4Globalt = (tal: number) => !ICKE_GLOBALA_V4.some(([nat, langd]) => (tal >>> (32 - langd)) === (nat >>> (32 - langd)));

/**
 * En IP-literal som värd: `true` när den är tillåten, `false` när nätvakten fäller
 * den, `null` när värden inte är en IP-adress. IPv6 prövas grovt: globala
 * unicastadresser (2000::/3, utom dokumentationsnätet) släpps fram, liksom en
 * IPv4-mappad adress som prövas som sin IPv4; allt annat (::1, fc00::/7, fe80::/10,
 * multicast) fälls. Det backenden avgör finare (`is_global`) avgör den ändå.
 */
function ipTillaten(vard: string): boolean | null {
  const v4 = ipv4Tal(vard);
  if (v4 != null) return ipv4Globalt(v4);
  if (!vard.includes(":") || !/^[0-9a-f:.]+$/.test(vard)) return null;
  const mappad = vard.match(/^::ffff:(\d+\.\d+\.\d+\.\d+)$/);
  if (mappad) {
    const tal = ipv4Tal(mappad[1]);
    return tal != null && ipv4Globalt(tal);
  }
  const forsta = vard.startsWith("::") ? 0 : parseInt(vard.split(":")[0] || "0", 16);
  if (Number.isNaN(forsta)) return null;
  if (vard.startsWith("2001:db8:") || vard === "2001:db8::") return false;
  return forsta >= 0x2000 && forsta <= 0x3fff;
}

/**
 * Värden som `natvakt.kontrollera_url` prövar den utan namnuppslag: en IP-literal
 * måste vara globalt routbar, interna namn (localhost, metadata, .local,
 * .internal, .lan och de andra) fälls, och namnet behöver en punkt. Att namnet
 * pekar på en publik adress kan bara backenden pröva (DNS), och dess besked gäller.
 */
export function provaVard(vardel: string): Text | null {
  let vard = vardel.trim().toLowerCase();
  if (vard.startsWith("[")) {
    const slut = vard.indexOf("]");
    vard = slut > 0 ? vard.slice(1, slut) : vard.slice(1);
  } else {
    vard = vard.split(":")[0];
  }
  vard = vard.replace(/\.+$/, "");
  if (!vard) return { sv: "Adressen saknar värdnamn.", en: "The address has no host name." };
  const ip = ipTillaten(vard);
  if (ip === false) return { sv: "Adressen pekar på ett internt eller reserverat nät.", en: "The address points to an internal or reserved network." };
  if (ip === true) return null;
  if (FORBJUDNA_VARDAR.has(vard) || FORBJUDNA_SUFFIX.some((s) => vard.endsWith(s)))
    return { sv: `Värden ${vard} är en intern adress. Snajp når bara adresser på internet.`, en: `The host ${vard} is an internal address. Snajp only reaches addresses on the internet.` };
  if (!vard.includes(".")) return { sv: "Adressen behöver ett fullständigt domännamn.", en: "The address needs a full domain name." };
  return null;
}

/**
 * Adressen, som `natvakt.kontrollera_url` utan nätet: https, inga
 * inloggningsuppgifter, och värden prövad med `provaVard`. Står en platshållare i
 * värddelen hoppar backenden över nätvakten (modell.py, `_url_och_platshallare`),
 * och då gör formuläret det också.
 */
function provaAdress(url: string, platshallareTillatna: boolean): Text | null {
  if (url.length < GRANSER.urlMin) return { sv: "Fyll i adressen.", en: "Fill in the address." };
  if (url.length > GRANSER.url) return { sv: `Adressen får vara högst ${GRANSER.url} tecken.`, en: `The address can be at most ${GRANSER.url} characters.` };
  if (!url.toLowerCase().startsWith("https://")) return { sv: "Bara https-adresser är tillåtna.", en: "Only https addresses are allowed." };
  if (!platshallareTillatna && platshallareI(url).length > 0) return { sv: "Adressen får inte innehålla platshållare.", en: "The address cannot contain placeholders." };
  const vardel = url.slice("https://".length).split("/")[0].split("?")[0].split("#")[0];
  if (vardel.includes("@")) return { sv: "Adressen får inte innehålla inloggningsuppgifter.", en: "The address cannot contain sign-in details." };
  if (platshallareI(vardel).length > 0) return null;
  return provaVard(vardel);
}

/**
 * Förfrågningarna, prövade som `HttpForfragan` och `HttpKonfig`: namnet, metoden,
 * adressen (bara https, och i värdnamnet bara hemligheter och kontext), rubrikerna,
 * kroppen (ingen för GET), parametrarna (giltiga och unika nycklar, standardvärdet
 * efter typen), svarssökvägen, unika verktygsnamn, och en händelse binds till en
 * förfrågan vars alla platshållare koden kan fylla i.
 */
export function provaForfragningar(
  fs: readonly Forfraganutkast[],
  hemlighetsnamn: readonly string[],
  handelser: Record<string, readonly string[]>,
  kontext: readonly string[] = KONTEXTNAMN
): { per: Faltfel[]; allmant: Text | null } {
  let allmant: Text | null = null;
  if (fs.length === 0) allmant = { sv: "Lägg till minst en förfrågan.", en: "Add at least one request." };
  else if (fs.length > GRANSER.forfragningar) allmant = { sv: `Högst ${GRANSER.forfragningar} förfrågningar per system.`, en: `At most ${GRANSER.forfragningar} requests per system.` };
  const sedda = new Set<string>();
  const bundna = new Set<string>();
  const per = fs.map((f) => {
    const fel: Faltfel = {};
    const name = f.name.trim();
    if (!name) fel.name = { sv: "Ge förfrågan ett namn.", en: "Give the request a name." };
    else if (name.length > GRANSER.forfraganNamn) fel.name = { sv: `Namnet får vara högst ${GRANSER.forfraganNamn} tecken.`, en: `The name can be at most ${GRANSER.forfraganNamn} characters.` };
    else {
      const v = verktygsnamn(name);
      if (sedda.has(v)) fel.name = { sv: `En annan förfrågan får redan verktygsnamnet ${v}. Byt namn på den ena.`, en: `Another request already gets the tool name ${v}. Rename one of them.` };
      sedda.add(v);
    }
    if (f.description.trim().length > GRANSER.forfraganBeskrivning)
      fel.description = { sv: `Beskrivningen får vara högst ${GRANSER.forfraganBeskrivning} tecken.`, en: `The description can be at most ${GRANSER.forfraganBeskrivning} characters.` };
    if (!arMetod(f.method)) fel.method = { sv: "Välj en metod.", en: "Choose a method." };

    const url = f.url.trim();
    const adressfel = provaAdress(url, true);
    if (adressfel) fel.url = adressfel;
    else {
      const vardel = url.slice("https://".length).split("/")[0].split("?")[0];
      const fel_i_vard = platshallareI(vardel).find((n) => !(n.startsWith(HEMLIGHET_PREFIX) || slag(n, [], kontext) === "kontext" || n.startsWith("handelse.")));
      if (fel_i_vard)
        fel.url = {
          sv: `{{${fel_i_vard}}} står i värdnamnet. Där får bara {{hemlighet.namn}} och kontextvärden stå; agentens argument hör hemma i sökvägen.`,
          en: `{{${fel_i_vard}}} is in the host name. Only {{hemlighet.name}} and context values may go there; the agent's arguments belong in the path.`
        };
    }

    provaRubriker(f.headers, fel);

    if (!utanKropp(f.method, f.body)) {
      if (f.method === "GET") fel.body = { sv: "En GET-förfrågan kan inte ha en kropp.", en: "A GET request cannot have a body." };
      else if (arJsonText(f.body)) {
        try {
          JSON.parse(f.body);
        } catch {
          fel.body = { sv: "Kroppen börjar som JSON men går inte att läsa som JSON.", en: "The body starts as JSON but cannot be read as JSON." };
        }
      }
    }

    const nycklar = new Set<string>();
    f.placeholders.forEach((p, i) => {
      const key = p.key.trim();
      if (!key) fel[`placeholders.${i}.key`] = { sv: "Ge parametern ett namn.", en: "Give the parameter a name." };
      else if (key.length > GRANSER.parameterNyckel || !PARAMETERNYCKEL.test(key))
        fel[`placeholders.${i}.key`] = { sv: "Bara bokstäver a till z, siffror och _, och inte en siffra först.", en: "Only letters a to z, digits and _, and not a digit first." };
      else if (nycklar.has(key)) fel[`placeholders.${i}.key`] = { sv: "Två parametrar har samma namn.", en: "Two parameters have the same name." };
      nycklar.add(key);
      if (p.description.trim().length > GRANSER.parameterBeskrivning)
        fel[`placeholders.${i}.description`] = { sv: `Högst ${GRANSER.parameterBeskrivning} tecken.`, en: `At most ${GRANSER.parameterBeskrivning} characters.` };
      if (tolka(p.type, p.standard) === null) fel[`placeholders.${i}.standard`] = { sv: "Standardvärdet passar inte typen.", en: "The default value does not fit the type." };
    });

    if (f.responsePath.trim().length > GRANSER.svarsvag) fel.responsePath = { sv: `Högst ${GRANSER.svarsvag} tecken.`, en: `At most ${GRANSER.svarsvag} characters.` };

    if (f.handelse) {
      const varden = handelser[f.handelse];
      if (!varden) fel.handelse = { sv: "Okänd händelse.", en: "Unknown event." };
      else if (bundna.has(f.handelse)) fel.handelse = { sv: "Händelsen är redan bunden till en annan förfrågan.", en: "The event is already bound to another request." };
      else {
        const tillatna = new Set([...kontext, ...varden]);
        const anvanda = platshallareI([f.url, Object.fromEntries(f.headers.map((h) => [h.namn, h.varde])), f.body]);
        const fri = anvanda.find((n) => {
          if (n.startsWith(HEMLIGHET_PREFIX) || tillatna.has(n)) return false;
          const p = f.placeholders.find((x) => x.key.trim() === n);
          return !p || (p.standard.trim() === "" && !p.tomStandard);
        });
        if (fri)
          fel.handelse = {
            sv: `{{${fri}}} kan inte fyllas i vid händelsen: där väljer ingen agent argument. Använd händelsens värden, eller ge parametern ett standardvärde.`,
            en: `{{${fri}}} cannot be filled in at the event: no agent picks arguments there. Use the event's values, or give the parameter a default value.`
          };
      }
      bundna.add(f.handelse);
    }
    return fel;
  });
  void hemlighetsnamn;
  return { per, allmant };
}

export function provaMcp(u: Mcputkast): Faltfel {
  const fel: Faltfel = {};
  const adressfel = provaAdress(u.url.trim(), false);
  if (adressfel) fel.url = adressfel;
  const rubrik = u.authRubrik.trim();
  if (rubrik && (rubrik.length > GRANSER.authRubrik || !RUBRIKNAMN.test(rubrik)))
    fel.authRubrik = { sv: "Rubrikens namn får inte ha mellanslag eller å, ä, ö.", en: "The header name cannot have spaces or special letters." };
  provaRubriker(u.headers, fel);
  if (listaUrText(u.tillatna).length > GRANSER.mcpVerktyg) fel.tillatna = { sv: `Högst ${GRANSER.mcpVerktyg} verktyg.`, en: `At most ${GRANSER.mcpVerktyg} tools.` };
  if (listaUrText(u.skrivande).length > GRANSER.mcpVerktyg) fel.skrivande = { sv: `Högst ${GRANSER.mcpVerktyg} verktyg.`, en: `At most ${GRANSER.mcpVerktyg} tools.` };
  return fel;
}

/** Ett nytt hemlighetsnamn: samma mönster som backenden, och inte ett som redan finns. */
export function provaHemlighetsnamn(namn: string, finns: readonly string[]): Text | null {
  const n = namn.trim();
  if (!HEMLIGHETSNAMN.test(n)) return { sv: "Bara bokstäver a till z, siffror och _, högst 40 tecken, och inte en siffra först.", en: "Only letters a to z, digits and _, at most 40 characters, and not a digit first." };
  if (finns.includes(n)) return { sv: "Nyckeln finns redan.", en: "The key already exists." };
  return null;
}

/**
 * Hemligheterna konfigurationen använder men som inte finns bland `hemlighetsnamn`
 * (`modell.saknade_hemligheter`). Backenden svarar 422 med samma lista.
 */
export function saknadeHemligheter(typ: Integrationstyp, konfig: Record<string, unknown>, hemlighetsnamn: readonly string[]): string[] {
  const behovs = new Set<string>();
  if (typ === "http") {
    const requests = Array.isArray(konfig.requests) ? (konfig.requests as Record<string, unknown>[]) : [];
    for (const r of requests) {
      for (const n of platshallareI([r.url, r.headers, r.body])) {
        if (n.startsWith(HEMLIGHET_PREFIX)) behovs.add(n.slice(HEMLIGHET_PREFIX.length));
      }
    }
  } else {
    for (const n of platshallareI(konfig.headers)) {
      if (n.startsWith(HEMLIGHET_PREFIX)) behovs.add(n.slice(HEMLIGHET_PREFIX.length));
    }
    behovs.delete("auth");
  }
  return [...behovs].filter((n) => !hemlighetsnamn.includes(n)).sort();
}

// ---------------------------------------------------------------------------
// Nycklar i klartext
// ---------------------------------------------------------------------------

/** Rubriker som bär en nyckel: Authorization, X-Api-Key och andra namn med key, token, secret eller auth. */
const NYCKELRUBRIK = /key|token|secret|auth/i;
const HEMLIGHET_I_TEXT = /\{\{\s*hemlighet\.[A-Za-z_][A-Za-z0-9_]*\s*\}\}/;

/** En rubrik vars värde ser ut att vara en nyckel i klartext. */
export type Klartextnyckel = { forfragan: number; rubrik: number; namn: string };

/** Rubriken bär sannolikt en nyckel i klartext: namnet säger nyckel och värdet saknar `{{hemlighet.…}}`. */
export function arKlartextnyckel(h: Rubrikrad): boolean {
  return NYCKELRUBRIK.test(h.namn) && h.varde.trim() !== "" && !HEMLIGHET_I_TEXT.test(h.varde);
}

/**
 * Rubrikerna i förfrågningarna som bär en nyckel i klartext. En inklistrad
 * konfiguration med `"Authorization": "Bearer <nyckel>"` hade annars sparats i
 * konfigen, som visas i listan och i `GET /integrationer`; nycklarna hör hemma
 * bland nycklarna, krypterade och aldrig visade.
 */
export function klartextnycklar(fs: readonly Forfraganutkast[]): Klartextnyckel[] {
  return fs.flatMap((f, i) => f.headers.flatMap((h, j) => (arKlartextnyckel(h) ? [{ forfragan: i, rubrik: j, namn: h.namn.trim() }] : [])));
}

/**
 * Varningen när en inklistrad konfiguration bär nycklar i klartext, med rubrikerna
 * uppräknade: ental för en ("Rubriken X bär"), flertal för flera ("Rubrikerna X och
 * Y bär"), på båda språken. Samma namn räknas en gång.
 */
export function klartextvarning(namn: readonly string[]): Text {
  const unika = [...new Set(namn)];
  const lista = (och: string) => (unika.length <= 1 ? (unika[0] ?? "") : `${unika.slice(0, -1).join(", ")} ${och} ${unika[unika.length - 1]}`);
  const sv = lista("och");
  const en = lista("and");
  if (unika.length > 1) {
    return {
      sv: `Rubrikerna ${sv} bär värden utan {{hemlighet.namn}}. Som det står sparas de i konfigurationen och syns för alla som kan öppna inställningarna. Flytta dem till nycklarna, så sparas de krypterade och visas aldrig.`,
      en: `The headers ${en} have values without {{hemlighet.name}}. As it stands they are saved in the configuration and visible to anyone who can open the settings. Move them to the keys, and they are stored encrypted and never shown.`
    };
  }
  return {
    sv: `Rubriken ${sv} bär ett värde utan {{hemlighet.namn}}. Som det står sparas det i konfigurationen och syns för alla som kan öppna inställningarna. Flytta det till nycklarna, så sparas det krypterat och visas aldrig.`,
    en: `The header ${en} has a value without {{hemlighet.name}}. As it stands it is saved in the configuration and visible to anyone who can open the settings. Move it to the keys, and it is stored encrypted and never shown.`
  };
}

/** Ett ledigt nyckelnamn för rubriken: `token` för Authorization, annars rubrikens namn som slug. */
export function nyckelnamnFor(rubrik: string, upptagna: readonly string[]): string {
  const bas = /^authorization$/i.test(rubrik.trim()) ? "token" : slug(rubrik, 36).replace(/^(\d)/, "n$1") || "nyckel";
  if (!upptagna.includes(bas)) return bas;
  for (let n = 2; ; n += 1) {
    const forslag = `${bas}_${n}`;
    if (!upptagna.includes(forslag)) return forslag;
  }
}

/**
 * Flyttar klartextnycklarna till nycklarna: värdet läggs under ett nyckelnamn och
 * ersätts i rubriken med `{{hemlighet.namn}}`. Ett schema först i värdet (Bearer,
 * Basic, Token) står kvar i rubriken, så att bara själva nyckeln flyttas. Samma
 * värde i flera rubriker får samma nyckel.
 */
export function flyttaKlartextnycklar(
  fs: readonly Forfraganutkast[],
  upptagna: readonly string[]
): { forfragningar: Forfraganutkast[]; nycklar: Record<string, string> } {
  const nycklar: Record<string, string> = {};
  const perVarde = new Map<string, string>();
  const tagna = [...upptagna];
  const forfragningar = fs.map((f) => ({
    ...f,
    headers: f.headers.map((h) => {
      if (!arKlartextnyckel(h)) return h;
      const m = h.varde.trim().match(/^(Bearer|Basic|Token)\s+(\S[\s\S]*)$/i);
      const schema = m ? `${m[1]} ` : "";
      const varde = m ? m[2].trim() : h.varde.trim();
      let namn = perVarde.get(varde);
      if (!namn) {
        namn = nyckelnamnFor(h.namn, tagna);
        tagna.push(namn);
        perVarde.set(varde, namn);
        nycklar[namn] = varde;
      }
      return { ...h, varde: `${schema}{{hemlighet.${namn}}}` };
    })
  }));
  return { forfragningar, nycklar };
}

// ---------------------------------------------------------------------------
// Provet
// ---------------------------------------------------------------------------

/** Fältens startvärden ur verktygets argumentschema: standardvärdet, annars tomt. */
export function exempelvarden(schema: Argumentschema | null | undefined): Record<string, string> {
  return Object.fromEntries(Object.entries(schema?.properties ?? {}).map(([k, s]) => [k, s.default == null ? "" : somText(s.default)]));
}

/** Fälten som argument efter schemats typer. Ett tomt valfritt fält skickas inte; ett tomt krävt är ett fel. */
export function argumentUrFalt(schema: Argumentschema | null | undefined, falt: Record<string, string>): { argument: Record<string, unknown>; fel: Faltfel } {
  const argument: Record<string, unknown> = {};
  const fel: Faltfel = {};
  const kravda = new Set(schema?.required ?? []);
  for (const [k, s] of Object.entries(schema?.properties ?? {})) {
    const text = falt[k] ?? "";
    const typ: Typ = arTyp(s.type) ? s.type : "string";
    const v = tolka(typ, text);
    if (v === undefined) {
      if (kravda.has(k)) fel[k] = { sv: `Fyll i ${k}.`, en: `Fill in ${k}.` };
      continue;
    }
    if (v === null) {
      fel[k] = { sv: "Värdet passar inte typen.", en: "The value does not fit the type." };
      continue;
    }
    argument[k] = v;
  }
  return { argument, fel };
}

/**
 * Kontextvärdena förfrågan använder, som provet behöver exempel för. `tenant.namn`
 * fyller backenden i själv, och `handelse.*` får exempelvärden där.
 */
export function kontextFor(i: Pick<Integration, "typ" | "konfig">, forfragan: string, kontext: readonly string[] = KONTEXTNAMN): string[] {
  if (i.typ !== "http") return [];
  const r = (Array.isArray(i.konfig.requests) ? (i.konfig.requests as Record<string, unknown>[]) : []).find((x) => x.name === forfragan);
  if (!r) return [];
  return platshallareI([r.url, r.headers, r.body]).filter((n) => kontext.includes(n) && n !== "tenant.namn");
}

/** Provets utfall att visa. Datan visas som agenten får den (tvättad från hemligheter av backenden). */
export function provutfall(svar: Provsvar): { ton: "ok" | "fel"; text: Text; data: string | null } {
  if (svar.ansluten) {
    const n = svar.verktyg?.length ?? 0;
    return { ton: "ok", text: { sv: `Ansluten. Servern erbjuder ${n} verktyg.`, en: n === 1 ? "Connected. The server offers 1 tool." : `Connected. The server offers ${n} tools.` }, data: null };
  }
  const r = svar.resultat;
  if (!r) return { ton: "fel", text: { sv: "Provet gav inget svar.", en: "The test gave no answer." }, data: null };
  if (r.simulerat) return { ton: "ok", text: { sv: "Anropet simulerades och skickades inte.", en: "The call was simulated and not sent." }, data: null };
  if (r.fel) return { ton: "fel", text: { sv: r.fel, en: `The call failed: ${r.fel}` }, data: r.data ?? null };
  const status = typeof r.status === "number" ? ` ${r.status}` : "";
  return { ton: "ok", text: { sv: `Svar${status}: så här ser agenten uppgifterna.`, en: `Response${status}: this is how the agent sees the data.` }, data: r.data ?? null };
}

/** 409 när provet skulle ändra data och `tillat_skrivning` inte skickades (SU-213). */
export function skrivvagran(status: number, detalj: string): boolean {
  return status === 409 && /^(Förfrågan|Verktyget) ändrar data/.test(detalj.trim());
}

const UTAN_NYCKEL: Text = {
  sv: "Nycklar kan inte sparas i den här miljön just nu. Skriv till oss, så rättar vi det.",
  en: "Keys cannot be saved in this environment right now. Write to us and we will fix it."
};
const OLASBAR: Text = {
  sv: "De sparade nycklarna går inte att läsa längre. Ta bort integrationen och lägg till den igen.",
  en: "The saved keys can no longer be read. Remove the integration and add it again."
};

const MONSTER: [RegExp, (m: RegExpMatchArray) => Text][] = [
  [/^Integrationen finns inte\.$/, () => ({ sv: "Integrationen finns inte.", en: "The integration does not exist." })],
  // Pythons repr citerar med dubbla citattecken när namnet självt bär en apostrof.
  [/^Det finns redan en integration som heter (['"])(.+)\1\.$/, (m) => ({ sv: `Det finns redan en integration som heter ${m[2]}.`, en: `There is already an integration called ${m[2]}.` })],
  [
    /^Konfigurationen använder hemligheter som inte är sparade: (.+)\. Lägg till dem under hemligheter\.$/,
    (m) => ({ sv: `Konfigurationen använder hemligheter som inte är sparade: ${m[1]}. Lägg till dem under nycklarna.`, en: `The configuration uses secrets that are not saved: ${m[1]}. Add them under the keys.` })
  ],
  [/^Förfrågan '(.+)' finns inte i integrationen\.$/, (m) => ({ sv: `Förfrågan ${m[1]} finns inte i integrationen.`, en: `The request ${m[1]} does not exist in the integration.` })],
  [/^Servern har inget verktyg som heter (.+)\.$/, (m) => ({ sv: `Servern har inget verktyg som heter ${m[1]}.`, en: `The server has no tool called ${m[1]}.` })],
  [
    /^(Förfrågan|Verktyget) ändrar data/,
    () => ({ sv: "Provet ändrar data i ert system och kördes inte. Bekräfta först att det ska göras.", en: "The test changes data in your system and was not run. Confirm first that it should be done." })
  ],
  [/^Hemlighetsnamnet (.+) får bara innehålla/, (m) => ({ sv: `Hemlighetsnamnet ${m[1]} får bara innehålla bokstäver, siffror och _.`, en: `The secret name ${m[1]} can only contain letters, digits and _.` })]
];

const utanTankstreck = (s: string) => s.replace(/\s+—\s+/g, ", ");

/** Backendens svenska fel från `integrationer.py` på båda språken (SU-213, IN-161 till IN-165). */
export function integrationsfel(sv: string, status?: number): Text {
  const t = sv.trim();
  if (status === 503 || /^INTEGRATION_NYCKEL saknas/.test(t)) return UTAN_NYCKEL;
  if (/INTEGRATION_NYCKEL/.test(t)) return OLASBAR;
  for (const [monster, ut] of MONSTER) {
    const m = t.match(monster);
    if (m) return ut(m);
  }
  const ren = utanTankstreck(t);
  if (status === 422 && ren) return { sv: `Konfigurationen godtogs inte: ${ren}`, en: `The configuration was not accepted: ${ren}` };
  if (status === 502 && ren) return { sv: `Servern svarade inte som väntat: ${ren}`, en: `The server did not answer as expected: ${ren}` };
  return { sv: ren || "Något gick fel.", en: "Something went wrong. Try again in a moment." };
}

// ---------------------------------------------------------------------------
// Rätten
// ---------------------------------------------------------------------------

export type Skal = "lasare" | "besok" | "demo";

/**
 * Vad den som tittar får göra. Läsrollen skriver och provar ingenting (proxyn
 * svarar 403 på varje POST, också provet). Under ett kundbesök märker proxyn
 * skrivningar som test, men `integrationer.py` läser inte `is_test`: att lägga
 * till, ändra, slå av och ta bort ändrar kundens riktiga integrationer, provet gör
 * ett riktigt anrop mot kundens system, och en MCP-servers verktygslista
 * (`GET /verktyg`) frågar kundens server live. Allt det är avstängt då. I demon
 * ändras ingenting.
 */
export function ratt({ lasare, besok, demo }: { lasare: boolean; besok: boolean; demo: boolean }): { skriva: boolean; prova: boolean; fragaServern: boolean; skal: Skal | null } {
  const skal: Skal | null = lasare ? "lasare" : besok ? "besok" : demo ? "demo" : null;
  return { skriva: skal == null, prova: skal == null, fragaServern: !besok, skal };
}
