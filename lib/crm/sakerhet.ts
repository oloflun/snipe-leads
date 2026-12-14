/**
 * Inställningar › Säkerhet (planen P10, steg 7): supportåtkomsten och kundens
 * åtkomstlogg. Ren logik utan `@/`-importer, så att nodens testkörare läser
 * filen direkt (lib/crm/sakerhet.test.ts).
 *
 * Fälten är backendens, ordagrant (snajp-support/app/api/sakerhet.py):
 *
 * - `GET /api/sakerhet/supportatkomst` → `{ kravs, aktiv, tillaten_till, satt_at }`
 * - `PUT /api/sakerhet/supportatkomst` `{ dagar: 0 | 1 | 7 | 30 }` → samma
 * - `GET /api/sakerhet/atkomstlogg?limit=` → `{ rader: [{ nar, kanal, atgard, resurs, aktor }] }`
 *
 * Granskarens besök (den autonoma supportagenten, planen 2026-12-13, uppgift 2.6, migration
 * 216) står som en rad per ärende: kanalen `granskare`, åtgärden `granska`, aktören `agent` och
 * resursen `arende:<nummer>`.
 */

export type Text = { sv: string; en: string };

export type Supportatkomst = {
  /** Flaggan SUPPORTATKOMST_KRAVS: styr valet något i dag, eller är det förberett? */
  kravs: boolean;
  aktiv: boolean;
  /** Till när åtkomsten gäller. Står kvar efter att den gått ut. */
  tillaten_till: string | null;
  satt_at: string | null;
};

export type Atkomstrad = {
  nar: string | null;
  /**
   * `kundbesok`: någon hos Snajp i arbetsytan. `master`: adminytan, med masternyckeln.
   * `kund`: kundens egen fråga mot den skyddade listan. `granskare`: supportagentens besök
   * för ett ärende, bara läsning (uppgift 2.6).
   */
  kanal: string | null;
  /** `oppna`, `las`, `andra`, `fraga` eller `granska`. */
  atgard: string | null;
  /** Ruttens mall, aldrig ett id eller en frågesträng (lib/snajp/ruttmall.ts). */
  resurs: string | null;
  /** `support`, `system`, `kund` eller `agent`. Aldrig vem. */
  aktor: string | null;
};

export type Dagar = 0 | 1 | 7 | 30;
export const PERIODER: { dagar: Exclude<Dagar, 0>; namn: Text }[] = [
  { dagar: 1, namn: { sv: "1 dag", en: "1 day" } },
  { dagar: 7, namn: { sv: "7 dagar", en: "7 days" } },
  { dagar: 30, namn: { sv: "30 dagar", en: "30 days" } }
];

// ---------------------------------------------------------------------------
// Vem som får ändra
// ---------------------------------------------------------------------------

/** Samma läge som Kontots sektioner (lib/crm/konto.ts: Kontolage). */
export type Sakerhetslage = { lasare: boolean; besok: boolean; demovy: boolean; publikDemo: boolean };
export type Sakerhetsskal = "besok" | "lasare" | "demo" | null;

/**
 * Bara kunden själv ändrar supportåtkomsten. Under ett kundbesök läser vyn
 * kundens läge (proxyn går med kundens nyckel) men knapparna står avstängda:
 * servern nekar ändå (`is_test`), och Snajp ska inte kunna ge sig själv åtkomst.
 * Läsrollen ser läget och loggen. Demokontot har ingen åtkomst att ställa in.
 */
export function sakerhetsratt(l: Sakerhetslage): { far: boolean; skal: Sakerhetsskal } {
  if (l.besok) return { far: false, skal: "besok" };
  if (l.demovy || l.publikDemo) return { far: false, skal: "demo" };
  if (l.lasare) return { far: false, skal: "lasare" };
  return { far: true, skal: null };
}

export const SKAL: Record<Exclude<Sakerhetsskal, null>, Text> = {
  besok: {
    sv: "Du tittar som kunden. Supportåtkomsten ändras bara av kunden själv.",
    en: "You are viewing as the customer. Only the customer changes the support access."
  },
  lasare: {
    sv: "Du har läsbehörighet. Du ser läget men kan inte ändra det.",
    en: "You have read access. You can see the status but not change it."
  },
  demo: { sv: "I demon ändras ingenting.", en: "Nothing is changed in the demo." }
};

// ---------------------------------------------------------------------------
// Läget i ord
// ---------------------------------------------------------------------------

const TIDSZON = "Europe/Stockholm";

function tolka(iso: string | null | undefined): Date | null {
  if (!iso) return null;
  const d = new Date(iso);
  return Number.isNaN(d.getTime()) ? null : d;
}

/** "12 dec. 14:30" i Stockholm, med årtalet när det inte är i år. */
export function tidText(iso: string | null | undefined, sprak: "sv" | "en", nu = new Date()): string {
  const d = tolka(iso);
  if (!d) return "";
  const arNu = Number(nu.toLocaleDateString("sv-SE", { year: "numeric", timeZone: TIDSZON }));
  const ar = Number(d.toLocaleDateString("sv-SE", { year: "numeric", timeZone: TIDSZON }));
  return d.toLocaleString(sprak === "en" ? "en-GB" : "sv-SE", {
    day: "numeric",
    month: "short",
    ...(ar !== arNu ? { year: "numeric" } : {}),
    hour: "2-digit",
    minute: "2-digit",
    timeZone: TIDSZON
  });
}

/** Ärendets nummer ur granskarens rad (`arende:F-7KMN`). Ett nummer i annan form skrivs aldrig ut. */
const ARENDE = /^arende:([A-Z]{1,3}-[0-9A-Z]{1,12})$/;

/** Vad raden gjorde, i en mening: "Läste: Leads". Öppnandet står för sig självt. */
export function vadText(r: Atkomstrad): Text {
  if (r.atgard === "granska") {
    const nummer = ARENDE.exec(r.resurs ?? "")?.[1];
    return nummer
      ? { sv: `Tittade på er sida för ärende ${nummer}`, en: `Looked at your page for ticket ${nummer}` }
      : { sv: "Tittade på er sida för ert ärende", en: "Looked at your page for your ticket" };
  }
  const a = atgardText(r);
  if (r.atgard === "oppna" || r.atgard === "fraga") return a;
  const o = omradeText(r);
  return { sv: `${a.sv}: ${o.sv}`, en: `${a.en}: ${o.en}` };
}

export type Atkomstlage = "oppen" | "utgangen" | "stangd";

/** Öppen, gick ut (en passerad tid står kvar) eller stängd. */
export function atkomstlage(s: Supportatkomst): Atkomstlage {
  if (s.aktiv) return "oppen";
  return tolka(s.tillaten_till) ? "utgangen" : "stangd";
}

/** Rubrikraden: läget och till när. */
export function lageText(s: Supportatkomst, sprak: "sv" | "en", nu = new Date()): Text {
  const till = tidText(s.tillaten_till, sprak, nu);
  switch (atkomstlage(s)) {
    case "oppen":
      return { sv: `Öppen till ${till}`, en: `Open until ${till}` };
    case "utgangen":
      return { sv: `Stängd, gick ut ${till}`, en: `Closed, expired ${till}` };
    default:
      return { sv: "Stängd", en: "Closed" };
  }
}

/**
 * Vad läget betyder i dag. Flaggan av: ingenting nekas, och texten säger det
 * rakt ut (INV-SEC-018). Flaggan på: öppen eller stängd styr om Snajps
 * personal kan öppna arbetsytan.
 */
export function betydelse(s: Supportatkomst): Text {
  if (!s.kravs) {
    return {
      sv: "Ert tillstånd krävs inte ännu. Snajps support kan öppna arbetsytan för att hjälpa er, och varje gång står i loggen nedan. Valet här sparas, men styr ingenting förrän tillståndet krävs.",
      en: "Your permission is not required yet. Snajp support can open the workspace to help you, and every visit is listed in the log below. The choice here is saved, but controls nothing until permission is required."
    };
  }
  if (s.aktiv) {
    return {
      sv: "Snajps support kan öppna arbetsytan för att hjälpa er, fram till tiden ovan. Det de läser och ändrar i arbetsytan står i loggen nedan. Ni kan stänga när som helst.",
      en: "Snajp support can open the workspace to help you, until the time above. What they read and change in the workspace is listed in the log below. You can close it at any time."
    };
  }
  return {
    sv: "Snajps support kan inte öppna arbetsytan. Behöver ni hjälp med något i den, öppna åtkomsten för en tid.",
    en: "Snajp support cannot open the workspace. If you need help with something in it, open the access for a while."
  };
}

// ---------------------------------------------------------------------------
// Loggens rader i ord
// ---------------------------------------------------------------------------

export function atgardText(r: Atkomstrad): Text {
  if (r.atgard === "oppna") return { sv: "Öppnade arbetsytan", en: "Opened the workspace" };
  if (r.atgard === "fraga") {
    return { sv: "Frågade om ett bolag står på den skyddade listan", en: "Asked whether a company is on the protected list" };
  }
  if (r.atgard === "andra") return { sv: "Ändrade", en: "Changed" };
  return { sv: "Läste", en: "Read" };
}

export function aktorText(r: Atkomstrad): Text {
  if (r.aktor === "kund") return { sv: "Ert konto", en: "Your account" };
  if (r.aktor === "agent") return { sv: "Snajps supportagent", en: "Snajp's support agent" };
  if (r.aktor === "support") return { sv: "Snajp support", en: "Snajp support" };
  // Ett kundbesök öppnas alltid av en person hos Snajp. Saknar raden personen (en
  // admin som inte längre står i platform_admins) är det ändå Snajp, inte systemet.
  if (r.atgard === "oppna") return { sv: "Snajp", en: "Snajp" };
  return { sv: "Snajps system", en: "Snajp's system" };
}

export function kanalText(r: Atkomstrad): Text {
  if (r.kanal === "kund") return { sv: "Med er inloggning", en: "With your login" };
  // Granskarens biljett gäller ett ärende i tio minuter och släpper bara igenom läsningar (migration 213).
  if (r.kanal === "granskare") return { sv: "Bara läsning", en: "Read only" };
  return r.kanal === "kundbesok" ? { sv: "I arbetsytan", en: "In the workspace" } : { sv: "Genom adminytan", en: "Through the admin area" };
}

/** Ruttens mall → ett område kunden känner igen. Okänt: Arbetsytan. */
const OMRADEN: [RegExp, Text][] = [
  // Adminytans vägar till kundens innehåll (snajp-support/app/api/admin.py: KUNDINNEHALL).
  [/^\/api\/admin\/.*\/(kedja|leads-underlag)$/, { sv: "Leads", en: "Leads" }],
  [/^\/api\/admin\/.*\/inbox$/, { sv: "Inkorgen", en: "Inbox" }],
  [/^\/api\/admin\/.*\/drafts$/, { sv: "Utkast", en: "Drafts" }],
  [/^\/api\/admin\/.*\/kb-prov$/, { sv: "Kunskapsbasen", en: "Knowledge base" }],
  [/^\/api\/admin\/(runs|tenants\/[^/]+\/runs)/, { sv: "Agentens körningar", en: "Agent runs" }],
  [/^\/api\/admin\/.*\/insyn$/, { sv: "Agentens inställningar och kunskap", en: "The agent's settings and knowledge" }],
  // Granskarens bilder av kundens sida, på adminens begäran (uppgift 2.6).
  [/^\/api\/admin\/plattformsarenden\//, { sv: "Ert supportärende", en: "Your support ticket" }],
  [/^\/agentsajt\//, { sv: "Agentsajten", en: "Agent site" }],
  [/^\/api\/leads\/(listor|import|uteslutning)/, { sv: "Listor", en: "Lists" }],
  [/^\/api\/leads\/(queue|drafts|korningar\/[^/]+\/utkast)/, { sv: "Utkast", en: "Drafts" }],
  [/^\/api\/leads/, { sv: "Leads", en: "Leads" }],
  [/^\/api\/(inbox|emails|mejl)/, { sv: "Inkorgen", en: "Inbox" }],
  [/^\/api\/drafts/, { sv: "Utkast", en: "Drafts" }],
  [/^\/api\/(kb|kunskapsbas)/, { sv: "Kunskapsbasen", en: "Knowledge base" }],
  [/^\/api\/crm/, { sv: "Snajp CRM", en: "Snajp CRM" }],
  [/^\/api\/(kvitton|bookkeeping)/, { sv: "Bokföring och kvitton", en: "Accounting and receipts" }],
  [/^\/api\/(chattar|chat|testchatt)/, { sv: "Chatten", en: "Chat" }],
  [/^\/api\/sakerhet/, { sv: "Säkerhet", en: "Security" }],
  [/^\/api\/admin/, { sv: "Adminytan", en: "Admin area" }]
];

export function omradeText(r: Atkomstrad): Text {
  const resurs = r.resurs ?? "";
  for (const [monster, namn] of OMRADEN) if (monster.test(resurs)) return namn;
  return { sv: "Arbetsytan", en: "Workspace" };
}
