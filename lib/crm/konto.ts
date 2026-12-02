/**
 * Kontot i inställningarna (steg 5.5): Team, Plan och fakturering, Tillägg och
 * Notiser. Ren logik utan `@/`-importer, så att nodens testkörare läser filen
 * som den är (konto.test.ts). Vägarna till servern bor i lib/crm/kontokalla.ts.
 *
 * Inget här räknar ut något åt servern. Reglerna är dagens (lib/actions/team.ts,
 * lib/actions/notiser.ts, components/settings/PlanSettings.tsx och
 * AddonSettings.tsx), upprepade bara för att ett fel ska kunna sägas vid fältet
 * och en knapp stängas av med skälet innan anropet faller.
 */

/** Text på båda språken (samma form som `Localized` i lib/i18n.tsx). */
export type Text = { sv: string; en: string };

// ---------------------------------------------------------------------------
// Team
// ---------------------------------------------------------------------------

export type Roll = "owner" | "member" | "viewer";

/** Rollerna i valet, i dagens ordning: Medlem är standard. */
export const ROLLER: readonly Roll[] = ["member", "owner", "viewer"];

export const ROLLNAMN: Record<Roll, Text> = {
  owner: { sv: "Ägare", en: "Owner" },
  member: { sv: "Medlem", en: "Member" },
  viewer: { sv: "Läsbehörighet", en: "Read only" }
};

/** Vad rollen får göra, så som servern och proxyn grindar i dag. */
export const ROLLFORKLARING: Record<Roll, Text> = {
  owner: { sv: "Arbetar i allt och bjuder in nya.", en: "Works in everything and invites new people." },
  member: { sv: "Arbetar i allt men bjuder inte in.", en: "Works in everything but does not invite." },
  viewer: { sv: "Följer allt men kan inte ändra något.", en: "Follows everything but cannot change anything." }
};

/** Rollen som den visas. Allt annat än ägare och läsbehörighet är medlem, som i dagens lista. */
export function rollAv(varde: string | null | undefined): Roll {
  return varde === "owner" || varde === "viewer" ? varde : "member";
}

/** En rad i teamet: `listTeam` i lib/actions/team.ts. `label` är namnet, eller adressen för en inbjudan. */
export type Teammedlem = { id: string; label: string; role: string; status: "member" | "invited" };
export type Teamresultat = { success: boolean; error?: string; message?: string };

/** Var teamet läses och skrivs: server actions i appen, minnet i förhandsvisningen. */
export type Teamkalla = {
  lista: () => Promise<Teammedlem[]>;
  bjudIn: (epost: string, roll: string) => Promise<Teamresultat>;
  taBort: (id: string) => Promise<Teamresultat>;
};

/** Adressen som servern sparar den. */
export const normaliseraEpost = (s: string) => s.trim().toLowerCase();

/** Inbjudans fel per fält. Servern kräver bara ett @; vyn kräver inte mer än servern. */
export function provaInbjudan(epost: string, roll: string): { epost?: Text; roll?: Text } {
  const fel: { epost?: Text; roll?: Text } = {};
  const e = normaliseraEpost(epost);
  if (!e) fel.epost = { sv: "Skriv personens e-postadress.", en: "Write the person's email address." };
  else if (!e.includes("@")) fel.epost = { sv: "Skriv en giltig e-postadress.", en: "Write a valid email address." };
  if (!(ROLLER as readonly string[]).includes(roll)) fel.roll = { sv: "Okänd roll.", en: "Unknown role." };
  return fel;
}

export function teamrakning(lista: readonly Teammedlem[]): { medlemmar: number; inbjudna: number } {
  const inbjudna = lista.filter((m) => m.status === "invited").length;
  return { medlemmar: lista.length - inbjudna, inbjudna };
}

// ---------------------------------------------------------------------------
// Vem som får göra vad
// ---------------------------------------------------------------------------

/** Det sektionerna vet om den som tittar (ur `useDashboard()` och adressens rot). */
export type Kontolage = {
  lasare: boolean;
  /** Plattformsadmin tittar som en kund (`impersonation`). */
  besok: boolean;
  /** Adminens demovy (`vy === "demo"`). */
  demovy: boolean;
  /** Den publika demon (/demo). */
  publikDemo: boolean;
};

/** Varför något är avstängt. Texten står i sektionen, som skälen i Kanaler. */
export type Kontoskal = "lasare" | "besok" | "demo" | null;

/** `far`: får skriva. `lasa`: får hämta (under ett kundbesök läser servern fel konto). */
export type Kontoratt = { far: boolean; skal: Kontoskal; lasa: boolean };

/**
 * Team. Under ett kundbesök och i demovyn läser `listTeam` och skriver
 * `inviteMember` adminens EGEN arbetsyta, och servern vägrar därför båda
 * (`aktivVy()`): vyn hämtar inget och säger varför. Läsrollen ser listan men
 * bjuder inte in (en läsare är aldrig ägare, och servern säger nej).
 */
export function teamratt(l: Kontolage): Kontoratt {
  if (l.besok || l.demovy) return { far: false, skal: "besok", lasa: false };
  if (l.publikDemo) return { far: false, skal: "demo", lasa: true };
  if (l.lasare) return { far: false, skal: "lasare", lasa: true };
  return { far: true, skal: null, lasa: true };
}

/**
 * Notiserna är personliga (IN-121): läsrollen får ändra sina egna. Under ett
 * kundbesök läser och sparar servern adminens EGNA val (sessionens användare),
 * inte kundens, och ingenting på servern stoppar det: vyn hämtar inget och
 * stänger av sparningen.
 */
export function notisratt(l: Kontolage): Kontoratt {
  if (l.besok || l.demovy) return { far: false, skal: "besok", lasa: false };
  if (l.publikDemo) return { far: false, skal: "demo", lasa: true };
  return { far: true, skal: null, lasa: true };
}

// ---------------------------------------------------------------------------
// Serverns meningar
// ---------------------------------------------------------------------------

const BESKED: { monster: RegExp; ut: (m: RegExpMatchArray) => Text }[] = [
  {
    monster: /^(.+) läggs till i arbetsytan nästa gång de loggar in\./,
    ut: (m) => ({
      sv: `${m[1]} läggs till i arbetsytan nästa gång de loggar in. Skicka länken till dem: vi mejlar inte inbjudan automatiskt än.`,
      en: `${m[1]} is added to the workspace the next time they sign in. Send them the link: we do not email the invite automatically yet.`
    })
  },
  {
    monster: /^(.+) har redan en inbjudan som väntar\.$/,
    ut: (m) => ({ sv: m[0], en: `${m[1]} already has an invite waiting.` })
  }
];

const FASTA: Text[] = [
  { sv: "Skriv en giltig e-postadress.", en: "Write a valid email address." },
  { sv: "Okänd roll.", en: "Unknown role." },
  { sv: "Du måste vara inloggad.", en: "You must be signed in." },
  { sv: "Går inte att bjuda in i demo- eller kundvy.", en: "Inviting is not possible in the demo or customer view." },
  { sv: "Går inte att ändra i demo- eller kundvy.", en: "Changes are not possible in the demo or customer view." },
  { sv: "Bara arbetsytans ägare kan bjuda in nya medlemmar.", en: "Only the workspace owner can invite new members." },
  { sv: "Bara arbetsytans ägare kan ta bort inbjudningar.", en: "Only the workspace owner can remove invites." },
  { sv: "Inbjudan borttagen.", en: "Invite removed." },
  { sv: "Kunde inte hämta teamet.", en: "Could not load the team." },
  { sv: "Kunde inte spara.", en: "Could not save." }
];

/** Serverns svenska mening med sitt engelska par. En okänd (databasens) visas som den står. */
export function kontobesked(sv: string): Text {
  for (const { monster, ut } of BESKED) {
    const m = sv.match(monster);
    if (m) return ut(m);
  }
  return FASTA.find((t) => t.sv === sv) ?? { sv, en: sv };
}

/** Serverns fel som hör till adressfältet i inbjudan, inte till dialogen. */
export const arEpostfel = (sv: string) => sv === "Skriv en giltig e-postadress." || / har redan en inbjudan som väntar\.$/.test(sv);

// ---------------------------------------------------------------------------
// Plan
// ---------------------------------------------------------------------------

export type Paketid = "support" | "leads" | "duo";

/**
 * Paketet ur arbetsytans produkter, som dagens sida: bara de tre paket som säljs.
 * En annan uppsättning är satt för hand, och då finns inget paketnamn att visa.
 */
const PAKET_FOR_PRODUKTER: Record<string, Paketid> = { leads: "leads", support: "support", "leads+support": "duo" };

export function planlage(produkter: readonly string[]): { slag: "paket"; id: Paketid } | { slag: "manuell" } | { slag: "ingen" } {
  if (produkter.length === 0) return { slag: "ingen" };
  const id = PAKET_FOR_PRODUKTER[[...produkter].sort().join("+")];
  return id ? { slag: "paket", id } : { slag: "manuell" };
}

// ---------------------------------------------------------------------------
// Tillägg
// ---------------------------------------------------------------------------

/** CRM-tilläggets läge ur skalets fråga (components/crm/app/Tillagg.tsx: `useCrmlage`). */
export type Crmlage = "ja" | "nej" | "okant";

/** Ingår (i arbetsytans `addons`), provperiod (bara CRM:et), tillval, eller kontrolleras (CRM:et innan svaret kommit). */
export type Tillaggslage = "ingar" | "provperiod" | "tillval" | "kontrolleras";

/**
 * Katalogen (lib/addons.ts) som en lista, med CRM-tillägget på samma rad som de
 * andra. Ett dolt tillägg (i dag bara CRM:et) syns för kunden bara när det
 * gäller arbetsytan, som i dagens katalog; plattformsadmin ser det alltid.
 * CRM-tilläggets läge är backendens besked, eftersom provperioden bara räknas där.
 */
export function tillaggsrader<T extends { key: string; dold?: boolean }>(
  katalog: readonly T[],
  addons: readonly string[],
  crm: Crmlage,
  admin: boolean
): { spec: T; lage: Tillaggslage }[] {
  const rader: { spec: T; lage: Tillaggslage }[] = [];
  for (const spec of katalog) {
    let lage: Tillaggslage;
    if (addons.includes(spec.key)) lage = "ingar";
    else if (spec.key === "crm") lage = crm === "ja" ? "provperiod" : crm === "okant" ? "kontrolleras" : "tillval";
    else lage = "tillval";
    const galler = lage === "ingar" || lage === "provperiod";
    if (spec.dold && !galler && !admin) continue;
    rader.push({ spec, lage });
  }
  return rader;
}

// ---------------------------------------------------------------------------
// Notiser
// ---------------------------------------------------------------------------

export type Notishandelse = "lead" | "escalation";
export type Notisval = { epost: boolean; handelser: Notishandelse[] };

const HANDELSER: readonly Notishandelse[] = ["lead", "escalation"];

/** Standarden när personen aldrig svarat (lib/notiser.ts, migration 043). */
export const NOTIS_STANDARD: Notisval = { epost: true, handelser: ["lead", "escalation"] };

/** Var notiserna läses och sparas: server actions i appen, minnet i förhandsvisningen. `null` = ingen session. */
export type Notiskalla = {
  hamta: () => Promise<Notisval | null>;
  spara: (val: Notisval) => Promise<{ success: boolean; error?: string }>;
};

/** En händelse av eller på. Sista av slår av mejlen, som servern gör (ett "på utan något" finns inte). */
export function vaxlaHandelse(val: Notisval, nyckel: Notishandelse, pa: boolean): Notisval {
  const handelser = HANDELSER.filter((h) => (h === nyckel ? pa : val.handelser.includes(h)));
  return { epost: handelser.length > 0 && val.epost, handelser };
}

/** Mejlen av eller på. På utan vald händelse ger båda tillbaka; av behåller valen. */
export function vaxlaEpost(val: Notisval, pa: boolean): Notisval {
  return { epost: pa, handelser: pa && val.handelser.length === 0 ? [...NOTIS_STANDARD.handelser] : [...val.handelser] };
}

export function notiserAndrade(a: Notisval, b: Notisval): boolean {
  return a.epost !== b.epost || HANDELSER.some((h) => a.handelser.includes(h) !== b.handelser.includes(h));
}
