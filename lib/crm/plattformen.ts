/**
 * Plattformens inställningar (steg 5.6): de globala agentinstruktionerna (IN-135
 * till IN-137, AD-110 till AD-115) och tvåstegsverifieringen (IN-130 till IN-134,
 * AD-116, SK-048). Ren logik utan `@/`-importer, så att nodens testkörare läser
 * filen som den är (plattformen.test.ts). Vägarna till servern bor i
 * lib/crm/plattformkalla.ts.
 *
 * Inget här räknar ut något åt servern. Reglerna är dagens
 * (components/admin/Agentinstruktioner.tsx, components/settings/Tvafaktor.tsx och
 * deras server actions), upprepade bara för att en knapp ska kunna stängas av med
 * skälet innan anropet faller.
 */
import type { Andring, Dokumentlage, Version } from "./onskemal.ts";

/** Text på båda språken (samma form som `Localized` i lib/i18n.tsx). */
export type Text = { sv: string; en: string };

// ---------------------------------------------------------------------------
// Vem som får se gruppen
// ---------------------------------------------------------------------------

/**
 * Plattformens sektioner gäller adminens egen vy: aldrig ett kundbesök, adminens
 * demovy eller en läsroll. Plattformsadmin avgörs på annat håll (servern frågar
 * `getPlatformAdmin()`); det här är villkoret på vyn, som sidan på servern och
 * registret i klienten båda ställer.
 */
export function plattformsvy(l: { vy: string; impersonation?: unknown; arLasare?: boolean }): boolean {
  return l.vy === "admin" && !l.impersonation && !l.arLasare;
}

// ---------------------------------------------------------------------------
// Agentinstruktionerna
// ---------------------------------------------------------------------------

export type Agentlager = "alla" | "support" | "leads";

/** Backendens svar (`GET /api/admin/instruktioner`, lib/actions/agentinstruktioner.ts: `Instruktionslage`). */
export type Instruktionslage = {
  agent: Agentlager;
  ravtext: string;
  feedback: string;
  strukturerad_md: string;
  kalla: string;
  uppdaterad: string | null;
  aktiv_text: string;
  fran_fil: boolean;
  hash: string;
  tak: number;
  historik: {
    id: string;
    kalla: string;
    aktiv: boolean;
    created_at: string;
    ravtext_tecken: number;
    strukturerad_tecken: number;
    strukturerad_md?: string;
    feedback?: string;
  }[];
};

/** Förhandsgranskningen (`POST /api/admin/instruktioner/forhandsgranska`, app/agentcore/baka_in.py). */
export type Instruktionsbakning = {
  dokument: string;
  andringar: Andring[];
  ej_tillampade: (Partial<Andring> & { fel: string })[];
  kalla: string;
  sammanfattning: string;
  anmarkning: string;
  borttaget_tecken: number;
  varning: string;
};

export type Instruktionssparning = { success: boolean; error?: string; anmarkning?: string; dokument?: string };

/** Var instruktionerna läses och skrivs: server actions i appen, minnet i förhandsvisningen. Samma form som actions. */
export type Instruktionskalla = {
  hamta: (agent: Agentlager) => Promise<{ lage?: Instruktionslage; error?: string }>;
  forhandsgranska: (agent: Agentlager, feedback: string) => Promise<{ bakning?: Instruktionsbakning; error?: string }>;
  spara: (input: { agent: Agentlager; feedback: string; dokument?: string }) => Promise<Instruktionssparning>;
  aterstall: (id: string) => Promise<Instruktionssparning>;
};

/** Lagren, i dagens ordning, med filen agenten läser när ingen version är sparad. */
export const AGENTLAGER: readonly { id: Agentlager; namn: Text; om: Text; fil: string }[] = [
  {
    id: "alla",
    namn: { sv: "Gemensamt", en: "Shared" },
    om: { sv: "Sanningsreglerna som gäller alla agenter, i varje steg.", en: "The truth rules that apply to every agent, in every step." },
    fil: "agent-core/AGENTS.md"
  },
  {
    id: "support",
    namn: { sv: "Supportagenten", en: "Support agent" },
    om: { sv: "Supportagentens grundprompt. Gäller chatten, mejlinkorgen och omskrivningar.", en: "The support agent's base prompt. Applies to chat, the email inbox and rewrites." },
    fil: "agent-core/prompts/support-systemprompt.md"
  },
  {
    id: "leads",
    namn: { sv: "Iris", en: "Iris" },
    om: { sv: "Iris grundprompt. Gäller research och utkast.", en: "Iris's base prompt. Applies to research and drafts." },
    fil: "agent-core/prompts/leads-systemprompt.md"
  }
];

/** Feedbackfältets tak (dagens `maxLength`). */
export const FEEDBACK_MAX = 20_000;
/** Dokumentets tak när backenden inte svarat med något (IN-136). */
export const TAK_RESERV = 12_000;

/** Taket för dokumentet: backendens (`lage.tak`: 12 000 för Gemensamt, 40 000 för grundprompterna). */
export function takFor(lage: Pick<Instruktionslage, "tak"> | null | undefined): number {
  return lage?.tak && lage.tak > 0 ? lage.tak : TAK_RESERV;
}

const KALLOR: Record<string, Text> = {
  ai: { sv: "Strukturerad", en: "Structured" },
  manuell: { sv: "Manuell", en: "Manual" },
  bakad: { sv: "Inbakad feedback", en: "Feedback added" },
  aterstalld: { sv: "Återställd", en: "Restored" }
};

/** Källans namn. En okänd källa heter Manuell, som i dagens tabell. */
export const kallanamn = (kalla: string): Text => KALLOR[kalla] ?? KALLOR.manuell;

const tusental = (n: number, sep: string) => String(n).replace(/\B(?=(\d{3})+(?!\d))/g, sep);

/** Lägets form för `Forhandsgranskning`: det agenten läser, taket och versionerna med källa och längd. */
export function tillDokumentlage(l: Instruktionslage): Dokumentlage {
  const historik: Version[] = (l.historik ?? []).map((v) => {
    const k = kallanamn(v.kalla);
    const n = v.strukturerad_tecken ?? 0;
    return {
      id: v.id,
      created_at: v.created_at ?? null,
      content: v.strukturerad_md ?? "",
      feedback: v.feedback ?? "",
      aktiv: Boolean(v.aktiv),
      etikett: {
        sv: `${k.sv}, ${tusental(n, " ")} tecken`,
        en: `${k.en}, ${tusental(n, ",")} ${n === 1 ? "character" : "characters"}`
      }
    };
  });
  return { dokument: l.aktiv_text ?? "", max_tecken: takFor(l), historik };
}

/** Raden om vad agenten läser: den incheckade filen, eller den sparade versionen med tid, källa och hash. */
export type LasesNu =
  | { typ: "fil"; fil: string; hash: string | null }
  | { typ: "sparad"; uppdaterad: string | null; kalla: Text; hash: string | null };

export function lasesNu(l: Instruktionslage, fil: string): LasesNu {
  const hash = l.hash ? l.hash : null;
  if (l.fran_fil) return { typ: "fil", fil, hash };
  return { typ: "sparad", uppdaterad: l.uppdaterad, kalla: kallanamn(l.kalla), hash };
}

/**
 * Får det förhandsgranskade dokumentet sparas: inte tomt, inom taket, och vid en
 * varning om stora borttagningar först när kryssrutan är ikryssad (dagens `kanSpara`).
 */
export function sparbarGranskning(g: { dokument: string; tak: number; varning?: string; lastBorttagning: boolean }): { far: boolean; skal: Text | null } {
  if (!g.dokument.trim()) return { far: false, skal: { sv: "Dokumentet är tomt.", en: "The document is empty." } };
  if (g.dokument.length > g.tak) {
    return { far: false, skal: { sv: `Dokumentet är för långt. Korta det till högst ${g.tak} tecken.`, en: `The document is too long. Shorten it to at most ${g.tak} characters.` } };
  }
  if (g.varning && !g.lastBorttagning) {
    return { far: false, skal: { sv: "Kryssa i att du har läst borttagningarna först.", en: "First tick that you have read the removals." } };
  }
  return { far: true, skal: null };
}

/** Är dokumentet ändrat för hand efter förhandsgranskningen. */
export const andradForHand = (granskat: string, dokument: string) => granskat !== dokument;

/**
 * Serverns felmeningar (lib/actions/agentinstruktioner.ts och backendens `detail`)
 * på båda språken. Okända visas ordagrant på båda, som i dag (`ordagrant`).
 */
export function instruktionsfel(fel: string | null | undefined): Text {
  const m = (fel ?? "").trim();
  if (!m) return { sv: "Det gick inte. Försök igen.", en: "It did not work. Try again." };
  if (m === "Kräver plattformsadmin.") return { sv: m, en: "Requires platform admin." };
  if (m.startsWith("SNAJP_MASTER_API_KEY är inte satt")) {
    return { sv: m, en: "SNAJP_MASTER_API_KEY is not set in this environment. The instructions cannot reach the backend until it is." };
  }
  if (m === "Versionen finns inte.") return { sv: m, en: "The version does not exist." };
  const svarade = /^Backenden svarade (\d+)\.$/.exec(m);
  if (svarade) return { sv: m, en: `The backend answered ${svarade[1]}.` };
  const okand = /^Okänd agent: (.*)\. Giltiga: (.*)\.$/.exec(m);
  if (okand) return { sv: m, en: `Unknown agent: ${okand[1]}. Valid: ${okand[2]}.` };
  return { sv: m, en: m };
}

// ---------------------------------------------------------------------------
// Tvåstegsverifieringen
// ---------------------------------------------------------------------------

/** Samma koder som lib/actions/tvafaktor.ts (`TvafaktorFelkod`). */
export type TvastegFelkod = "ej_admin" | "fel_kod" | "fel_losenord" | "for_manga_forsok" | "redan_aktiv" | "ingen_inrullning" | "kraver_losenord" | "fel";

export type TvastegStatus = { ok: true; aktiv: boolean; paborjad: boolean; koderKvar: number; kravs: boolean } | { ok: false; fel: TvastegFelkod };
export type TvastegInrullning = { ok: true; hemlighet: string; otpauth: string; qr: boolean[][] } | { ok: false; fel: TvastegFelkod };
export type TvastegAktivering = { ok: true; koder: string[] } | { ok: false; fel: TvastegFelkod };
export type TvastegSvar = { ok: true } | { ok: false; fel: TvastegFelkod };

/** Var tvåstegsverifieringen läses och skrivs: dagens server actions i appen, minnet i förhandsvisningen. */
export type Tvastegskalla = {
  status: () => Promise<TvastegStatus>;
  paborja: (losenord: string) => Promise<TvastegInrullning>;
  bekrafta: (kod: string) => Promise<TvastegAktivering>;
  avbryt: () => Promise<TvastegSvar>;
  avaktivera: (kod: string) => Promise<TvastegSvar>;
};

/** Felkodernas text: komponenten skriver beskedet (lib/actions/tvafaktor.ts svarar med koder). Samma ord som i dag. */
export const TVASTEG_FEL: Record<TvastegFelkod, Text> = {
  ej_admin: { sv: "Bara plattformsadmin kan ändra det här.", en: "Only platform admins can change this." },
  fel_kod: { sv: "Koden stämmer inte. Kontrollera klockan i telefonen och försök igen.", en: "The code is not correct. Check the clock on your phone and try again." },
  for_manga_forsok: { sv: "För många försök. Vänta några minuter och försök igen.", en: "Too many attempts. Wait a few minutes and try again." },
  redan_aktiv: { sv: "Tvåstegsverifieringen är redan på.", en: "Two-step verification is already on." },
  fel_losenord: { sv: "Lösenordet stämmer inte.", en: "The password is not correct." },
  ingen_inrullning: { sv: "Inrullningen hittades inte eller är äldre än femton minuter. Börja om.", en: "The setup was not found or is older than fifteen minutes. Start over." },
  kraver_losenord: {
    sv: "Kontot loggar in med Google eller Microsoft och har inget lösenord. Med tvåstegsverifiering på loggar du in med lösenord och kod, så sätt ett lösenord först via ”Glömt lösenordet?” på inloggningssidan.",
    en: "This account signs in with Google or Microsoft and has no password. With two-step verification on, you sign in with a password and a code, so set a password first via “Forgot your password?” on the sign-in page."
  },
  fel: { sv: "Något gick fel. Försök igen.", en: "Something went wrong. Try again." }
};

/**
 * Flödets lägen, som dagens komponent: laddar, fel, av (eventuellt med en påbörjad
 * inrullning), inrullning (hemligheten och QR-koden), koder (återställningskoderna,
 * en gång) och på. Hemligheten och koderna finns bara i det här läget, i minnet.
 */
export type Tvasteglage =
  | { typ: "laddar" }
  | { typ: "fel"; fel: TvastegFelkod }
  | { typ: "av"; paborjad: boolean; kravs: boolean }
  | { typ: "inrullning"; hemlighet: string; qr: boolean[][]; kravs: boolean }
  | { typ: "koder"; koder: string[] }
  | { typ: "pa"; koderKvar: number; kravs: boolean };

export function lageUrStatus(s: TvastegStatus): Tvasteglage {
  if (!s.ok) return { typ: "fel", fel: s.fel };
  return s.aktiv ? { typ: "pa", koderKvar: s.koderKvar, kravs: s.kravs } : { typ: "av", paborjad: s.paborjad, kravs: s.kravs };
}

export type Tvasteghandling = "borja" | "bekrafta" | "avbryt" | "kopiera" | "klar" | "stangAv";

const HANDLINGAR: Record<Tvasteglage["typ"], readonly Tvasteghandling[]> = {
  laddar: [],
  fel: [],
  av: ["borja"],
  inrullning: ["bekrafta", "avbryt"],
  koder: ["kopiera", "klar"],
  pa: ["stangAv"]
};

/** Får handlingen göras i läget. */
export const far = (l: Tvasteglage, h: Tvasteghandling) => HANDLINGAR[l.typ].includes(h);

/** Knappen för koden går att trycka på från sex tecken (dagens regel, `kod.trim().length < 6`). */
export const kodRedo = (kod: string) => kod.trim().length >= 6;

/** Fältets längd som i dag: sju tecken för koden ur appen, tolv för en återställningskod. */
export const rensaKod = (varde: string, numerisk: boolean) => varde.slice(0, numerisk ? 7 : 12);

/** Hemligheten i grupper om fyra, för inmatning för hand. */
export const grupperaHemlighet = (h: string) => h.replace(/(.{4})/g, "$1 ").trim();
