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

/**
 * Rollerna som de lagras (`profiles.role`, `workspace_invites.role`), med
 * rolltabellens innebörd (lib/auth/roller.ts, planen P11): ägare, admin,
 * säljare och läsare. Det äldre `member` visas som admin.
 */
export type Roll = "owner" | "admin" | "saljare" | "viewer";

/** Rollerna i valet vid inbjudan och rollbyte. Säljare är standard; ingen bjuds in som ägare. */
export const ROLLER: readonly Roll[] = ["saljare", "admin", "viewer"];

export const ROLLNAMN: Record<Roll, Text> = {
  owner: { sv: "Ägare", en: "Owner" },
  admin: { sv: "Admin", en: "Admin" },
  saljare: { sv: "Säljare", en: "Sales" },
  viewer: { sv: "Läsare", en: "Read only" }
};

/** Vad rollen får göra, som rolltabellen (backenden tvingar den). */
export const ROLLFORKLARING: Record<Roll, Text> = {
  owner: {
    sv: "Allt, också betalningen och kontot.",
    en: "Everything, including billing and the account."
  },
  admin: {
    sv: "Allt utom betalningen: teamet, inkorgen, företaget, produkterna och körningarna.",
    en: "Everything except billing: the team, the inbox, the company, the products and the runs."
  },
  saljare: {
    sv: "Arbetar med leadsen inom sin insyn: godkänner utkast, ringer, svarar och antecknar.",
    en: "Works the leads within their access: approves drafts, calls, replies and takes notes."
  },
  viewer: {
    sv: "Följer arbetet inom sin insyn men ändrar ingenting.",
    en: "Follows the work within their access but changes nothing."
  }
};

/**
 * Rollen som den visas. `member` är admin (rolltabellen); en saknad roll och
 * ett okänt värde är läsare, som i rolltabellen och backenden (andra
 * granskningen av P11).
 */
export function rollAv(varde: string | null | undefined): Roll {
  if (varde === "owner" || varde === "admin" || varde === "saljare" || varde === "viewer") return varde;
  if (varde === "member") return "admin";
  return "viewer";
}

/** Säljaren och läsaren har en insyn; ägaren och admin ser alltid allt. */
export const harInsyn = (roll: Roll) => roll === "saljare" || roll === "viewer";

/**
 * Insynen för en säljare eller läsare (tabellen `medlemsinsyn`, migration 196).
 * `produkter` null är alla produkter. `korIris` gäller bara säljaren.
 */
export type Teaminsyn = { produkter: string[] | null; tilldelade: boolean; korIris: boolean };

/** Insynen när ingen är vald: alla produkter, inte bara tilldelade, ingen körrätt (som utan rad). */
export const STANDARDINSYN: Teaminsyn = { produkter: null, tilldelade: false, korIris: false };

/**
 * En rad i teamet: `listTeam` i lib/actions/team.ts. `label` är namnet, eller
 * adressen för en inbjudan. `insyn` finns för säljare och läsare (null: ingen
 * rad, alltså ingen insyn). `sjalv` är den som tittar.
 */
export type Teammedlem = {
  id: string;
  label: string;
  role: string;
  status: "member" | "invited";
  insyn?: Teaminsyn | null;
  sjalv?: boolean;
  /** En inbjudan som inte går att lösa in: utgången efter 14 dagar, eller skickad före länkens token. */
  inbjudan?: "utgangen" | "utan_token" | null;
};
export type Teamresultat = { success: boolean; error?: string; message?: string; kod?: string };

/** En produkt att välja i insynen (`GET /api/leads/produkter`). */
export type Teamprodukt = { id: string; namn: string };

/** Var teamet läses och skrivs: server actions i appen, minnet i förhandsvisningen. */
export type Teamkalla = {
  lista: () => Promise<Teammedlem[]>;
  bjudIn: (epost: string, roll: string, insyn?: Teaminsyn) => Promise<Teamresultat>;
  taBort: (id: string) => Promise<Teamresultat>;
  /** Byter roll (bara en medlem) och insyn (medlem eller inbjudan). */
  andra?: (id: string, andring: { roll?: Roll; insyn?: Teaminsyn }) => Promise<Teamresultat>;
  /** Produkterna insynen väljs bland. Saknas källan går bara alla produkter att välja. */
  produkter?: () => Promise<Teamprodukt[]>;
  /** Skickar en utgången inbjudan, eller en utan länkens token, igen med en ny länk. */
  skickaIgen?: (id: string) => Promise<Teamresultat>;
};

/** Radens läge i Team: aktiv, inbjuden och väntande, eller en inbjudan som måste skickas igen. */
export function teamlage(m: Teammedlem): { text: Text; ton: "mossa" | "ockra" | "fara"; skickaIgen: boolean } {
  if (m.status === "member") return { text: { sv: "Aktiv", en: "Active" }, ton: "mossa", skickaIgen: false };
  if (m.inbjudan === "utgangen") {
    return { text: { sv: "Utgången, bjud in igen", en: "Expired, invite again" }, ton: "fara", skickaIgen: true };
  }
  if (m.inbjudan === "utan_token") {
    return { text: { sv: "Behöver skickas igen", en: "Needs to be sent again" }, ton: "fara", skickaIgen: true };
  }
  return { text: { sv: "Inbjuden, väntar", en: "Invited, waiting" }, ton: "ockra", skickaIgen: false };
}

/** Insynens fel. Valda produkter kräver minst en: en tom lista hade varit ingenting. */
export function provaInsyn(insyn: Teaminsyn): Text | null {
  if (Array.isArray(insyn.produkter) && insyn.produkter.length === 0) {
    return { sv: "Välj minst en produkt, eller alla produkter.", en: "Choose at least one product, or all products." };
  }
  return null;
}

/** Insynen i en rad, för listan: vilka produkter och vad som gäller utöver det. */
export function insynstext(roll: Roll, insyn: Teaminsyn | null | undefined, produkter: readonly Teamprodukt[] = []): Text {
  if (!harInsyn(roll)) return { sv: "Allt", en: "Everything" };
  // Utan rad ser personen ingenting (granskningen S1), inte alla produkter.
  if (!insyn || (Array.isArray(insyn.produkter) && insyn.produkter.length === 0)) return { sv: "Ingen insyn ännu", en: "No access yet" };
  const i = insyn;
  let delar: Text;
  if (i.produkter == null) delar = { sv: "Alla produkter", en: "All products" };
  else {
    const namn = i.produkter.map((id) => produkter.find((p) => p.id === id)?.namn).filter((n): n is string => Boolean(n));
    delar =
      namn.length === i.produkter.length && namn.length <= 2
        ? { sv: namn.join(", "), en: namn.join(", ") }
        : i.produkter.length === 1
          ? { sv: "1 produkt", en: "1 product" }
          : { sv: `${i.produkter.length} produkter`, en: `${i.produkter.length} products` };
  }
  const tillagg: Text[] = [];
  if (i.tilldelade) tillagg.push({ sv: "bara tilldelade", en: "assigned only" });
  if (roll === "saljare" && i.korIris) tillagg.push({ sv: "kör Iris", en: "runs Iris" });
  return {
    sv: [delar.sv, ...tillagg.map((t) => t.sv)].join(", "),
    en: [delar.en, ...tillagg.map((t) => t.en)].join(", ")
  };
}

/** Får raden ändras: en medlem som inte är ägaren och inte du själv, eller en säljares eller läsares inbjudan. */
export function kanAndras(m: Teammedlem): boolean {
  const roll = rollAv(m.role);
  if (m.status === "invited") return harInsyn(roll);
  return roll !== "owner" && !m.sjalv;
}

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
  /**
   * Rollen får hantera teamet (rolltabellens `team`: ägare och admin). Saknas
   * värdet är rollen okänd, och vyn lämnar beskedet till servern som förut.
   */
  hanterarTeam?: boolean;
  /** Plattformsadmin tittar som en kund (`impersonation`). */
  besok: boolean;
  /** Adminens demovy (`vy === "demo"`). */
  demovy: boolean;
  /** Den publika demon (/demo). */
  publikDemo: boolean;
};

/** Varför något är avstängt. Texten står i sektionen, som skälen i Kanaler. */
export type Kontoskal = "lasare" | "besok" | "demo" | "roll" | null;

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
  // Säljaren: teamet hanteras av ägare och admin (planen P11). Servern säger samma sak.
  if (l.hanterarTeam === false) return { far: false, skal: "roll", lasa: true };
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
    // Serverns mening säger "nästa gång de loggar in", men triggern on_auth_user_created
    // (db/migrations/006_auth_selfheal.sql) körs bara när ett konto SKAPAS, och någon länk finns inte.
    monster: /^(.+) läggs till i arbetsytan nästa gång de loggar in\./,
    ut: (m) => ({
      sv: `Inbjudan till ${m[1]} är skapad. Personen läggs till i arbetsytan när hen skapar sitt konto med adressen. Om hen redan har ett Snajp-konto läggs hen inte till av inbjudan: skriv då till kontakt@snajp.se. Vi mejlar inte inbjudan, så säg till personen själv.`,
      en: `The invite to ${m[1]} is created. The person is added to the workspace when they create their account with the address. If they already have a Snajp account, the invite does not add them: write to kontakt@snajp.se instead. We do not email the invite, so tell the person yourself.`
    })
  },
  {
    monster: /^(.+) är inbjuden och har fått ett mejl med länken\.$/,
    ut: (m) => ({
      sv: `${m[1]} är inbjuden och har fått ett mejl med länken. Personen läggs till i arbetsytan när hen skapar sitt konto genom länken i mejlet. Om hen redan har ett Snajp-konto läggs hen inte till av inbjudan: skriv då till kontakt@snajp.se.`,
      en: `${m[1]} is invited and has been emailed the link. The person is added to the workspace when they create their account through the link in the email. If they already have a Snajp account, the invite does not add them: write to kontakt@snajp.se instead.`
    })
  },
  {
    monster: /^(.+) är inbjuden, men mejlet gick inte iväg\. Ta bort inbjudan och bjud in igen\.$/,
    ut: (m) => ({
      sv: `${m[1]} är inbjuden, men mejlet gick inte iväg. Inbjudan går bara att lösa in med länken i mejlet: ta bort inbjudan och bjud in igen.`,
      en: `${m[1]} is invited, but the email was not sent. The invite can only be redeemed with the link in the email: remove the invite and invite again.`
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
  { sv: "Bara arbetsytans ägare och admin kan bjuda in nya medlemmar.", en: "Only the workspace owner and admins can invite new members." },
  { sv: "Bara arbetsytans ägare och admin kan ta bort inbjudningar.", en: "Only the workspace owner and admins can remove invites." },
  { sv: "Bara arbetsytans ägare och admin kan ändra roller och insyn.", en: "Only the workspace owner and admins can change roles and access." },
  { sv: "Ägarens roll går inte att byta.", en: "The owner's role cannot be changed." },
  { sv: "Du kan inte byta din egen roll.", en: "You cannot change your own role." },
  { sv: "Medlemmen finns inte i arbetsytan.", en: "The member is not in the workspace." },
  { sv: "Inbjudan finns inte.", en: "The invite does not exist." },
  { sv: "Välj minst en produkt, eller alla produkter.", en: "Choose at least one product, or all products." },
  { sv: "Ägare och admin ser alltid allt.", en: "Owners and admins always see everything." },
  { sv: "Rollen och insynen är sparade.", en: "The role and access are saved." },
  { sv: "En inbjudans roll går inte att byta. Ta bort inbjudan och bjud in igen.", en: "An invite's role cannot be changed. Remove the invite and invite again." },
  { sv: "Inbjudan borttagen.", en: "Invite removed." },
  { sv: "Kunde inte hämta teamet.", en: "Could not load the team." },
  { sv: "Kunde inte spara.", en: "Could not save." },
  {
    sv: "Arbetsytan har skickat 20 inbjudningar det senaste dygnet. Försök igen i morgon.",
    en: "The workspace has sent 20 invites in the last day. Try again tomorrow."
  }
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

/**
 * Produkternas namn för en plan som inte är ett av paketen (IN-091). `namn` är
 * paketens och tilläggets namn (lib/pricing.ts); en produkt utan namn där visas
 * med sin nyckel, som dagens sida visar alla.
 */
export function produktnamn(produkter: readonly string[], namn: Readonly<Record<string, Text>>): Text[] {
  return produkter.map((p) => namn[p] ?? { sv: p, en: p });
}

export function planlage(produkter: readonly string[]): { slag: "paket"; id: Paketid } | { slag: "manuell" } | { slag: "ingen" } {
  if (produkter.length === 0) return { slag: "ingen" };
  const id = PAKET_FOR_PRODUKTER[[...produkter].sort().join("+")];
  return id ? { slag: "paket", id } : { slag: "manuell" };
}

// ---------------------------------------------------------------------------
// Tillägg
// ---------------------------------------------------------------------------

/**
 * CRM-tilläggets läge i listan: ja (backenden svarade ja, eller tillägget står i
 * `addons`), nej, okänt (inget besked än, eller inget besked alls), eller
 * aktiveras (arbetsytan är inte kopplad till agenterna än).
 */
export type Crmlage = "ja" | "nej" | "okant" | "aktiveras";

/**
 * Skalets tillgång (components/crm/app/Tillagg.tsx: `Tillgang`). `utanbesked` är ett
 * svar som inte var ett besked (5xx, nätfel): skalet håller CRM:et öppet då, men
 * det är inget ja om tillägget.
 */
export type Skaltillgang = "okand" | "ja" | "saknas" | "aktiveras" | "utanbesked";

/**
 * Tilläggets läge ur skalets tillgång. Bara backendens ja blir ja (provperioden
 * räknas bara där); utan besked vet vi bara det som står i arbetsytans `addons`.
 */
export function crmbesked(tillgang: Skaltillgang, addons: readonly string[]): Crmlage {
  if (tillgang === "ja") return "ja";
  if (tillgang === "saknas") return "nej";
  if (tillgang === "aktiveras") return "aktiveras";
  return addons.includes("crm") ? "ja" : "okant";
}

/** Ingår (i arbetsytans `addons`), provperiod (bara CRM:et), tillval, kontrolleras (inget besked), eller aktiveras. */
export type Tillaggslage = "ingar" | "provperiod" | "tillval" | "kontrolleras" | "aktiveras";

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
    else if (spec.key === "crm") lage = crm === "ja" ? "provperiod" : crm === "okant" ? "kontrolleras" : crm === "aktiveras" ? "aktiveras" : "tillval";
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

export type Notishandelse = "lead" | "escalation" | "meeting" | "account_mail";
export type Notisval = { epost: boolean; handelser: Notishandelse[] };

const HANDELSER: readonly Notishandelse[] = ["lead", "escalation", "meeting", "account_mail"];

/** Standarden när personen aldrig svarat (lib/notiser.ts, migration 043 och 176). */
export const NOTIS_STANDARD: Notisval = { epost: true, handelser: ["lead", "escalation", "meeting", "account_mail"] };

/** Var notiserna läses och sparas: server actions i appen, minnet i förhandsvisningen. `null` = ingen session. */
export type Notiskalla = {
  hamta: () => Promise<Notisval | null>;
  spara: (val: Notisval) => Promise<{ success: boolean; error?: string }>;
};

/**
 * Hämtningen av personens val. `fel` bär inget val: vyn ritar då inga växlar som
 * ser ut att vara personens och stänger sparningen, så att standarden aldrig
 * sparas över det personen valt. `utanSession` (null) visar standarden men
 * sparar inte, som dagens sida.
 */
export type Notishamtning = { slag: "val"; val: Notisval } | { slag: "utanSession"; val: Notisval } | { slag: "fel"; besked: Text };

export async function hamtaNotisval(kalla: Notiskalla): Promise<Notishamtning> {
  try {
    const rad = await kalla.hamta();
    return rad === null ? { slag: "utanSession", val: NOTIS_STANDARD } : { slag: "val", val: rad };
  } catch (orsak) {
    // En känd mening får sitt par; en okänd (ramverkets eller databasens) ersätts av vår, på båda språken.
    const kand = orsak instanceof Error && orsak.message ? kontobesked(orsak.message) : null;
    return { slag: "fel", besked: kand && kand.sv !== kand.en ? kand : { sv: "Notiserna gick inte att hämta.", en: "The notifications could not be loaded." } };
  }
}

/** En händelse av eller på. Sista av slår av mejlen, som servern gör (ett "på utan något" finns inte). */
export function vaxlaHandelse(val: Notisval, nyckel: Notishandelse, pa: boolean): Notisval {
  const handelser = HANDELSER.filter((h) => (h === nyckel ? pa : val.handelser.includes(h)));
  return { epost: handelser.length > 0 && val.epost, handelser };
}

/** Mejlen av eller på. På utan vald händelse ger alla tillbaka; av behåller valen. */
export function vaxlaEpost(val: Notisval, pa: boolean): Notisval {
  return { epost: pa, handelser: pa && val.handelser.length === 0 ? [...NOTIS_STANDARD.handelser] : [...val.handelser] };
}

export function notiserAndrade(a: Notisval, b: Notisval): boolean {
  return a.epost !== b.epost || HANDELSER.some((h) => a.handelser.includes(h) !== b.handelser.includes(h));
}
