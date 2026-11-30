import type { Tenant } from "./types.ts";

/**
 * Widgetens rena funktioner — utbrutna ur index.ts så att de går att köra i
 * `node --test`, som inte löser extensionslösa imports genom hela registret.
 * index.ts binder dem till registret och är den import resten av appen ska
 * använda.
 */

/**
 * Publik nyckel → tenant, ur en given lista. Nyckeln ÄR publik (den står i
 * kundens HTML), så uppslaget är inte en autentisering utan en adressbok —
 * men bara tenants med ett satt `publicKey` deltar, och jämförelsen är exakt.
 */
export function hittaTenantMedPublicKey(
  alla: Tenant[],
  publicKey: string | null | undefined
): Tenant | null {
  if (!publicKey) {
    return null;
  }
  return alla.find((tenant) => tenant.publicKey === publicKey) ?? null;
}

/**
 * Extra origins för utveckling och förhandsvisning, ur miljövariabeln
 * WIDGET_DEV_ORIGINS (kommaseparerad). Bara fullständiga http(s)-origins
 * släpps igenom: ett värde med sökväg, jokertecken eller citattecken hade
 * annars hamnat rakt i ett CSP-huvud. Anroparen ansvarar för att aldrig
 * skicka in variabeln i produktion (proxy.ts, app/api/widget).
 */
export function tolkaExtraOrigins(varde: string | null | undefined): string[] {
  if (!varde) {
    return [];
  }
  return varde
    .split(",")
    .map((del) => del.trim())
    .filter((del) => /^https?:\/\/[a-z0-9.-]+(:\d{1,5})?$/i.test(del));
}

/** Kundens tillåtna origins plus eventuella extra, utan dubbletter. */
export function tillatnaOrigins(tenant: Tenant | null, extra: string[] = []): string[] {
  if (!tenant || !tenant.publicKey) {
    return [];
  }
  return [...new Set([...(tenant.embedOrigins ?? []).filter(Boolean), ...extra])];
}

/**
 * CSP-värdet för /embed/<nyckel> (sätts i proxy.ts). 'self' står alltid med
 * så att en testsida på vår egen domän kan bädda in widgeten; en okänd
 * nyckel ger 'none' — sidan 404:ar ändå, men webbläsaren ska inte ens
 * rendera den i en främmande ram.
 */
export function frameAncestors(tenant: Tenant | null, extra: string[] = []): string {
  if (!tenant || !tenant.publicKey) {
    return "frame-ancestors 'none'";
  }
  const origins = tillatnaOrigins(tenant, extra);
  return `frame-ancestors 'self'${origins.length ? " " + origins.join(" ") : ""}`;
}

/**
 * CORS för /api/widget/<nyckel>: värdet för Access-Control-Allow-Origin, eller
 * null när ursprunget inte står i kundens lista. Exakt jämförelse, aldrig
 * "*": inställningarna är inte hemliga, men bara kundens egen sajt har
 * anledning att läsa dem.
 */
export function corsOrigin(
  tenant: Tenant | null,
  origin: string | null | undefined,
  extra: string[] = []
): string | null {
  if (!origin) {
    return null;
  }
  return tillatnaOrigins(tenant, extra).includes(origin) ? origin : null;
}

/** En sökväg räknas från `bas`; en hel http(s)-adress används som den är. */
export function absolutAdress(varde: string | undefined, bas: string): string | undefined {
  if (!varde) {
    return undefined;
  }
  try {
    const url = new URL(varde, bas);
    return url.protocol === "https:" || url.protocol === "http:" ? url.toString() : undefined;
  } catch {
    return undefined;
  }
}

/**
 * Det widget.js får veta om kunden: färger, namn, inbjudan och kontaktvägar.
 *
 * Allt här är redan offentligt (det står på kundens sajt eller syns i
 * chatten). Ingen nyckel, ingen slug till backenden, inget som ger åtkomst.
 * Kontaktvägarna finns med för reservläget: går chatten inte att ladda ska
 * besökaren ändå ha en väg fram till kunden.
 */
export type WidgetKonfig = {
  v: 1;
  namn: string;
  farg: string;
  fargText: string;
  yta: string;
  topp: string;
  toppText: string;
  text: string;
  inbjudan?: { rubrik: string; text: string };
  etikett?: string;
  kontakt: { epost?: string; telefon?: string; sida?: string };
};

export function widgetKonfig(tenant: Tenant): WidgetKonfig {
  const morkTopp = tenant.logo.background === "dark";
  return {
    v: 1,
    namn: tenant.visningsnamn ?? tenant.name,
    farg: `oklch(${tenant.palette.ochre})`,
    fargText: `oklch(${tenant.accentText ?? "1 0 0"})`,
    yta: `oklch(${tenant.palette.paper})`,
    // Sidhuvudet i chatten är mörkt när logotypen är gjord för mörk botten
    // (EmbedYta). Panelens laddläge bär samma färg, så att bytet inte blinkar.
    topp: `oklch(${morkTopp ? tenant.palette.ink : tenant.palette.paper})`,
    toppText: `oklch(${morkTopp ? tenant.palette.paper : tenant.palette.ink})`,
    text: `oklch(${tenant.palette.ink})`,
    ...(tenant.widgetInbjudan ? { inbjudan: tenant.widgetInbjudan } : {}),
    ...(tenant.widgetEtikett ? { etikett: tenant.widgetEtikett } : {}),
    kontakt: {
      epost: tenant.company.email || undefined,
      telefon: tenant.company.phones[0] || undefined,
      // Skickas som den är: en sökväg räknas från sidan widget.js ligger på.
      sida: tenant.kontaktsida || undefined
    }
  };
}
