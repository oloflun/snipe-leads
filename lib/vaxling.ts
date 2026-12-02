/**
 * Växlingen från dagens arbetsyta till Snajp CRM, bakom flaggor (steg 6.1,
 * docs/crm/VAXLINGEN-TILL-MAIN.md § 2 etapp E och § 0 L2).
 *
 * Två flaggor, och allt annat läser dem härifrån:
 *
 * 1. `CRM_FOR_KUNDER` (miljövariabel, av som standard). Utan `1` händer ingenting:
 *    `/crm` är bara plattformsadminens, inga omdirigeringar, startsidan är
 *    `/dashboard`. Så kan main bära koden stängd.
 * 2. Läget per arbetsyta, `workspaces.settings.yta` (`crm` eller `klassisk`, migration
 *    169, punkt X-13). Bara en arbetsyta med `crm` flyttas, så att en kund går att
 *    flytta fram och tillbaka utan deploy och utan att andra påverkas. Saknas
 *    värdet är arbetsytan `klassisk`.
 *
 * Plattformsadmin växlas aldrig här: adminen når `/crm` och `/admin` som i dag, och
 * adminytan finns inte i det nya gränssnittet än (UI-10).
 *
 * Filen är ren logik utan beroenden, så att `node --test` kan läsa den
 * (lib/vaxling.test.ts). Det som frågar databasen bor i lib/vaxling-server.ts.
 */

/** Miljövariabeln som släpper in kunderna i det nya gränssnittet. */
export const CRM_FOR_KUNDER = "CRM_FOR_KUNDER";

type Miljo = Readonly<Record<string, string | undefined>>;

/** Är kundgrinden påslagen i den här miljön. Bara exakt `1` räknas. */
export function crmForKunder(miljo: Miljo = process.env): boolean {
  return miljo[CRM_FOR_KUNDER] === "1";
}

/**
 * Miljövariabeln som låter onboardingen starta en ny kund i Snajp CRM (Antons beslut
 * 2026-11-29, migration 170). Gäller bara tillsammans med `CRM_FOR_KUNDER`.
 */
export const CRM_NYA_KUNDER = "CRM_NYA_KUNDER";

/** Startar en ny kund i det nya gränssnittet efter onboardingen. Båda flaggorna, exakt `1`. */
export function nyaKunderTillCrm(miljo: Miljo = process.env): boolean {
  return crmForKunder(miljo) && miljo[CRM_NYA_KUNDER] === "1";
}

/** Vilket gränssnitt arbetsytan använder. */
export type Yta = "crm" | "klassisk";

export const YTOR: readonly Yta[] = ["crm", "klassisk"];

export function arYta(varde: unknown): varde is Yta {
  return typeof varde === "string" && (YTOR as readonly string[]).includes(varde);
}

/** Läget ur `workspaces.settings`. Allt utom exakt `crm` är `klassisk` (fail closed). */
export function ytaUr(settings: unknown): Yta {
  if (settings && typeof settings === "object" && (settings as { yta?: unknown }).yta === "crm") return "crm";
  return "klassisk";
}

/** Den inloggade, så långt växlingen behöver veta. */
export type Vem = {
  /** Arbetsytans läge (`ytaUr`). */
  yta: Yta;
  /** Plattformsadmin växlas inte (se filens början). */
  plattformsadmin: boolean;
};

/**
 * Funktionen allt annat läser: ska den inloggade mötas av det nya gränssnittet.
 * Sant bara när flaggan är på, arbetsytan har läget `crm` och den inloggade är en kund.
 */
export function anvanderCrm(vem: Vem | null | undefined, miljo: Miljo = process.env): boolean {
  return crmForKunder(miljo) && vem != null && !vem.plattformsadmin && vem.yta === "crm";
}

/** Får den inloggade öppna `/crm`: plattformsadmin som i dag, och kunder som växlats. */
export function narCrm(vem: Vem | null | undefined, miljo: Miljo = process.env): boolean {
  return Boolean(vem?.plattformsadmin) || anvanderCrm(vem, miljo);
}

/** Dagens startsida. Allt som skickar en kund "hem" utgår från den när flaggorna är av. */
export const STARTSIDA_KLASSISK = "/dashboard";
/** Det nya gränssnittets startsida. `/crm` leder hit, så att `/dashboard` inte blir två omdirigeringar (UI-23). */
export const STARTSIDA_CRM = "/crm/oversikt";

/** Startsidan efter inloggning, onboarding, en 404 och adminytans grind (UI-17, UI-18, UI-36). */
export function startsida(vem: Vem | null | undefined, miljo: Miljo = process.env): string {
  return anvanderCrm(vem, miljo) ? STARTSIDA_CRM : STARTSIDA_KLASSISK;
}

/**
 * Startsidan, med den inloggade hämtad först när flaggan är på
 * (lib/vaxling-server.ts: 404-sidan, inloggningen, onboardingen, adminytans grind).
 * Med flaggan av svarar den dagens startsida utan att anropa `hamta`, så att ingen
 * databasfråga ställs och ingenting kan ändras med flaggan av (lib/vaxling.test.ts).
 */
export async function startsidaFor(hamta: () => Promise<Vem | null>, miljo: Miljo = process.env): Promise<string> {
  if (!crmForKunder(miljo)) return STARTSIDA_KLASSISK;
  return startsida(await hamta(), miljo);
}

// ---------------------------------------------------------------------------
// Omdirigeringarna (UI-20 till UI-24)
// ---------------------------------------------------------------------------

/** Det målet beror på utöver adressen. */
export type Malval = {
  /** Arbetsytan har tillägget Snajp CRM: Bolag och Personer finns då som mål. */
  crmTillagg: boolean;
  /** Är inställningssektionen byggd i det nya (lib/crm/installningar.ts: `byggd`). */
  sektionByggd: (nyckel: string) => boolean;
};

/** Parametrar som dagens Leads-sida styr flikarna med. De översätts och följer inte med. */
const LEADS_STYRNING = ["vy", "del", "flik", "crm"];

/** Målet med den gamla adressens frågeparametrar kvar, utom `bort`, och med `nya` satta. */
function med(vag: string, gamla: URLSearchParams, nya: Record<string, string> = {}, bort: readonly string[] = LEADS_STYRNING): string {
  const p = new URLSearchParams();
  for (const [k, v] of gamla) if (!bort.includes(k)) p.append(k, v);
  for (const [k, v] of Object.entries(nya)) p.set(k, v);
  const fraga = p.toString();
  return fraga ? `${vag}?${fraga}` : vag;
}

/** `/dashboard/leads` och dess flikar (`?vy=`, `?del=`, `?flik=`, `?lead=`), funktionslistans tabell. */
function leadsMal(sok: URLSearchParams): string {
  // Ett lead öppnas i Leads-listans panel, vilken flik länken än pekade på.
  if (sok.get("lead")) return med("/crm/iris/leads", sok);
  switch (sok.get("vy") ?? "") {
    case "bolag":
    case "tabell":
    case "pipeline":
    case "leads":
      return med("/crm/iris/leads", sok);
    case "utkast":
      return med("/crm/iris/utkast", sok);
    case "korningar": {
      // `&id=<körning>` (dagens länkar till en enskild körning) öppnar körningens egen sida.
      const id = sok.get("id");
      return id ? med(`/crm/iris/korningar/${encodeURIComponent(id)}`, sok, {}, [...LEADS_STYRNING, "id"]) : med("/crm/iris/korningar", sok);
    }
    case "konversationer":
      // `&trad=` följer med och öppnar tråden.
      return med("/crm/iris/konversationer", sok);
    case "uppfoljningar":
      return med("/crm/iris/uppfoljningar", sok);
    case "inkorg":
      return sok.get("flik") === "skickat"
        ? med("/crm/iris/utkast", sok, { vy: "skickat" })
        : med("/crm/iris/konversationer", sok, { vy: "inkommande" });
    case "samtal":
      return med("/crm/iris/samtal", sok);
    case "listor": {
      const del = sok.get("del");
      if (del === "saljlista") return med("/crm/iris/listor", sok, { vy: "saljlista" });
      if (del === "kunder" || sok.get("crm") === "1") return med("/crm/iris/listor", sok, { vy: "kunder" });
      return med("/crm/iris/listor", sok);
    }
    case "erbjudanden":
      return med("/crm/iris/kampanjer", sok);
    default:
      return med("/crm/iris", sok);
  }
}

/**
 * Inställningarnas gamla sluggar mot det nya registrets nycklar (UI-22). En
 * uttrycklig karta, inte ett mönster: namnen skiljer sig. `general` är den äldre
 * adressen till Vad ni säljer (next.config.ts), så att den når fram i ett steg.
 */
export const INSTALLNINGSSLUGGAR: Readonly<Record<string, string>> = {
  "": "foretaget",
  general: "vad-ni-saljer",
  affarskontext: "vad-ni-saljer",
  kunskapsbas: "kunskapsbas",
  soul: "rost",
  leads: "iris",
  regler: "kundtjanst",
  mailboxes: "inkorgar",
  team: "team",
  billing: "plan",
  addons: "tillagg",
  notiser: "notiser",
  tema: "tema",
  agentinstruktioner: "plattformen/instruktioner",
  tvafaktor: "plattformen/tvasteg"
};

/** Den gamla inställningsadressen för en sektion i det nya registret, om den har en (steg 6.1 punkt 6). */
export function gammalInstallningsvag(nyckel: string): string | null {
  for (const [slug, ny] of Object.entries(INSTALLNINGSSLUGGAR)) {
    if (ny !== nyckel || slug === "general") continue;
    if (ny.startsWith("plattformen/")) return `/admin/installningar/${slug}`;
    return slug ? `/settings/${slug}` : "/settings";
  }
  return null;
}

function installningsMal(slug: readonly string[], sok: URLSearchParams, val: Malval): string | null {
  if (slug.length > 1) return null;
  const nyckel = INSTALLNINGSSLUGGAR[slug[0] ?? ""];
  // Bara mål som finns (UI-24): en sektion som inte är byggd stannar i dagens inställningar.
  if (!nyckel || !val.sektionByggd(nyckel)) return null;
  return med(`/crm/installningar/${nyckel}`, sok, {}, []);
}

function dashboardMal(slug: readonly string[], sok: URLSearchParams, val: Malval): string | null {
  if (slug.length > 2) return null;
  const [sektion, id] = slug;
  if (sektion === undefined) return med(STARTSIDA_CRM, sok, {}, []);
  switch (sektion) {
    // Aktivitet är översikten sedan 2026-10-07, och veckans utfall står i översikten.
    case "aktivitet":
    case "analytics":
      return id ? null : med(STARTSIDA_CRM, sok, {}, []);
    case "emails":
      return id ? null : med("/crm/iris", sok, {}, []);
    case "inbox":
      return id ? null : med("/crm/iris/konversationer", sok, {}, []);
    // Den äldsta adressen (next.config.ts: workspaceSlugs) gav 404 i dag; Kampanjer finns nu.
    case "campaigns":
      return id ? null : med("/crm/iris/kampanjer", sok, {}, []);
    case "leads":
      if (id === "listor") return med("/crm/iris/listor", sok, {}, []);
      if (id === "kontroll") return installningsMal(["leads"], sok, val);
      return id ? null : leadsMal(sok);
    case "iris": {
      // Iris undersidor före Snajp Suite (WorkspaceSection.tsx), i ett steg.
      if (id === "installningar") return installningsMal(["leads"], sok, val);
      const iris: Record<string, string> = {
        "": "/crm/iris",
        pipeline: "/crm/iris/leads",
        korningar: "/crm/iris/korningar",
        granskning: "/crm/iris/utkast"
      };
      if (id === "inkorg") return med("/crm/iris/konversationer", sok, { vy: "inkommande" }, []);
      const mal = iris[id ?? ""];
      return mal ? med(mal, sok, {}, []) : null;
    }
    case "companies":
    case "contacts":
      // Id:t är prospektets (WorkspaceSection.tsx): leadet öppnas i Leads-listans panel.
      if (id) return med("/crm/iris/leads", sok, { lead: id }, []);
      if (!val.crmTillagg) return med("/crm/iris/leads", sok, {}, []);
      return med(sektion === "companies" ? "/crm/bolag" : "/crm/personer", sok, { segment: "iris" }, []);
    // Kundtjänst och Lärande finns i det nya sedan 2026-12-02 (stegen 5.7 till 5.9 och 5.11).
    // Dagens Kundtjänst håller sin flik i minnet, inte i adressen, så alla landar på översikten.
    case "support":
      return id ? null : med("/crm/kundtjanst", sok, {}, []);
    case "larande":
      return id ? null : med("/crm/larande", sok, {}, []);
    // Att göra finns i det nya sedan steg 5.10 (`/crm/att-gora`). Dagens sida bär inga parametrar som kön läser.
    case "att-gora":
      return id ? null : med("/crm/att-gora", sok, {}, []);
    default:
      // Kvitton och exempelvyn Assistent har inget mål än (UI-24).
      return null;
  }
}

/**
 * Den nya adressen för en gammal, eller null när den gamla ska stå kvar (målet
 * finns inte än, eller adressen hör inte till tabellen). Bara `/dashboard` och
 * `/settings`: adminytan växlas inte här, och backendens länkar till `/admin`
 * fungerar därför som i dag (UI-25).
 */
export function crmAdress(pathname: string, sok: string | URLSearchParams, val: Malval): string | null {
  const fraga = typeof sok === "string" ? new URLSearchParams(sok) : sok;
  const delar = pathname.split("/").filter(Boolean);
  if (delar[0] === "dashboard") return dashboardMal(delar.slice(1), fraga, val);
  if (delar[0] === "settings") return installningsMal(delar.slice(1), fraga, val);
  return null;
}

/** Omdirigeringen för den inloggade, eller null. Med flaggorna av alltid null. */
export function omdirigering(vem: Vem | null | undefined, pathname: string, sok: string | URLSearchParams, val: Malval, miljo: Miljo = process.env): string | null {
  return anvanderCrm(vem, miljo) ? crmAdress(pathname, sok, val) : null;
}

/**
 * Hela tabellen (funktionslistans "Var varje gammal adress hamnar", rättad mot
 * UI-21 till UI-23), som rader. `till: null` betyder att målet inte finns än och att
 * den gamla adressen står kvar. `crmTillagg` gäller raden när målet beror på
 * tillägget. lib/vaxling.test.ts går igenom varje rad och kontrollerar att målet
 * finns; slår ett steg på en ny sektion eller vy, ändras raden här i samma ändring.
 */
export const OMDIRIGERINGAR: readonly { fran: string; till: string | null; crmTillagg?: boolean }[] = [
  { fran: "/dashboard", till: "/crm/oversikt" },
  { fran: "/dashboard/aktivitet", till: "/crm/oversikt" },
  { fran: "/dashboard/analytics", till: "/crm/oversikt" },
  { fran: "/dashboard/att-gora", till: "/crm/att-gora" },
  { fran: "/dashboard/larande", till: "/crm/larande" },
  { fran: "/dashboard/larande?forslag=f-1", till: "/crm/larande?forslag=f-1" },
  { fran: "/dashboard/leads", till: "/crm/iris" },
  { fran: "/dashboard/leads?vy=oversikt", till: "/crm/iris" },
  { fran: "/dashboard/leads?vy=pipeline", till: "/crm/iris/leads" },
  { fran: "/dashboard/leads?vy=tabell", till: "/crm/iris/leads" },
  { fran: "/dashboard/leads?vy=bolag", till: "/crm/iris/leads" },
  { fran: "/dashboard/leads?vy=utkast", till: "/crm/iris/utkast" },
  { fran: "/dashboard/leads?lead=p-1", till: "/crm/iris/leads?lead=p-1" },
  { fran: "/dashboard/leads?vy=konversationer&lead=p-1", till: "/crm/iris/leads?lead=p-1" },
  { fran: "/dashboard/leads?vy=korningar", till: "/crm/iris/korningar" },
  { fran: "/dashboard/leads?vy=konversationer", till: "/crm/iris/konversationer" },
  { fran: "/dashboard/leads?vy=konversationer&trad=t-1", till: "/crm/iris/konversationer?trad=t-1" },
  { fran: "/dashboard/leads?vy=uppfoljningar", till: "/crm/iris/uppfoljningar" },
  { fran: "/dashboard/leads?vy=inkorg", till: "/crm/iris/konversationer?vy=inkommande" },
  { fran: "/dashboard/leads?vy=inkorg&flik=skickat", till: "/crm/iris/utkast?vy=skickat" },
  { fran: "/dashboard/leads?vy=samtal", till: "/crm/iris/samtal" },
  { fran: "/dashboard/leads?vy=listor", till: "/crm/iris/listor" },
  { fran: "/dashboard/leads?vy=listor&del=listor", till: "/crm/iris/listor" },
  { fran: "/dashboard/leads?vy=listor&del=saljlista", till: "/crm/iris/listor?vy=saljlista" },
  { fran: "/dashboard/leads?vy=listor&del=kunder", till: "/crm/iris/listor?vy=kunder" },
  { fran: "/dashboard/leads?vy=listor&crm=1", till: "/crm/iris/listor?vy=kunder" },
  { fran: "/dashboard/leads?vy=erbjudanden", till: "/crm/iris/kampanjer" },
  { fran: "/dashboard/leads?vy=korningar&utm_source=mejl", till: "/crm/iris/korningar?utm_source=mejl" },
  { fran: "/dashboard/leads/listor", till: "/crm/iris/listor" },
  { fran: "/dashboard/leads/kontroll", till: "/crm/installningar/iris" },
  { fran: "/dashboard/iris", till: "/crm/iris" },
  { fran: "/dashboard/iris/pipeline", till: "/crm/iris/leads" },
  { fran: "/dashboard/iris/korningar", till: "/crm/iris/korningar" },
  { fran: "/dashboard/iris/inkorg", till: "/crm/iris/konversationer?vy=inkommande" },
  { fran: "/dashboard/iris/granskning", till: "/crm/iris/utkast" },
  { fran: "/dashboard/iris/installningar", till: "/crm/installningar/iris" },
  { fran: "/dashboard/emails", till: "/crm/iris" },
  { fran: "/dashboard/inbox", till: "/crm/iris/konversationer" },
  { fran: "/dashboard/campaigns", till: "/crm/iris/kampanjer" },
  { fran: "/dashboard/companies", till: "/crm/iris/leads" },
  { fran: "/dashboard/companies", till: "/crm/bolag?segment=iris", crmTillagg: true },
  { fran: "/dashboard/contacts", till: "/crm/iris/leads" },
  { fran: "/dashboard/contacts", till: "/crm/personer?segment=iris", crmTillagg: true },
  { fran: "/dashboard/companies/p-1", till: "/crm/iris/leads?lead=p-1" },
  { fran: "/dashboard/contacts/p-1", till: "/crm/iris/leads?lead=p-1" },
  { fran: "/dashboard/assistant", till: null },
  { fran: "/dashboard/support", till: "/crm/kundtjanst" },
  { fran: "/dashboard/support?utm_source=mejl", till: "/crm/kundtjanst?utm_source=mejl" },
  { fran: "/dashboard/kvitton", till: null },
  { fran: "/dashboard/bokforing", till: null },
  { fran: "/settings", till: "/crm/installningar/foretaget" },
  { fran: "/settings/affarskontext", till: "/crm/installningar/vad-ni-saljer" },
  { fran: "/settings/general", till: "/crm/installningar/vad-ni-saljer" },
  { fran: "/settings/kunskapsbas", till: "/crm/installningar/kunskapsbas" },
  { fran: "/settings/soul", till: "/crm/installningar/rost" },
  { fran: "/settings/leads", till: "/crm/installningar/iris" },
  { fran: "/settings/regler", till: "/crm/installningar/kundtjanst" },
  { fran: "/settings/mailboxes", till: "/crm/installningar/inkorgar" },
  { fran: "/settings/mailboxes?kod=ok", till: "/crm/installningar/inkorgar?kod=ok" },
  { fran: "/settings/team", till: "/crm/installningar/team" },
  { fran: "/settings/billing", till: "/crm/installningar/plan" },
  { fran: "/settings/addons", till: "/crm/installningar/tillagg" },
  { fran: "/settings/notiser", till: "/crm/installningar/notiser" },
  { fran: "/settings/tema", till: "/crm/installningar/tema" },
  { fran: "/settings/agentinstruktioner", till: "/crm/installningar/plattformen/instruktioner" },
  { fran: "/settings/tvafaktor", till: "/crm/installningar/plattformen/tvasteg" },
  { fran: "/admin", till: null },
  { fran: "/admin/kunder?arende=a-1", till: null }
];
