/**
 * Gamla adresser till det nya gränssnittet, och nödbromsen (steg 7,
 * docs/crm/bestallningar/steg-7-adresser.md § 2 punkt 5 och 6).
 *
 * Det nya gränssnittet står sedan steg 7 på `/dashboard` och `/admin` för alla, utan
 * flaggor per kund eller per admin (Antons beslut 2026-12-03). Den här modulen säger:
 *
 * 1. **Nödbromsen** (`GAMLA_GRANSSNITTET=1`, bara exakt `1`): proxy.ts skriver då om
 *    (rewrite, inte redirect) `/dashboard`, `/admin` och `/settings` till `/gamla/...`,
 *    där dagens app ligger kvar en release till. Utan bromsen svarar `/gamla/...` 404
 *    (app/gamla/layout.tsx). `/login`, `/auth/reset` och `/onboarding` skrivs inte om: de
 *    visar dagens sidor (components/auth/) med och utan bromsen, så att en ny kund inte
 *    möter två formspråk i samma flöde (Antons beslut om onboardingen 2026-12-03, steg 7 C).
 * 2. **Omdirigeringarna** (bromsen av): `/crm/...` till sin nya adress, `/settings/...`
 *    till rätt sektion under `/dashboard/installningar`, och varje gammal adress under
 *    `/dashboard` och `/admin` som inte längre är en sida till sin motsvarighet.
 *    `/crm` och `/settings` leds i proxyn (ren logik, ingen databas). De gamla
 *    adresserna under `/dashboard` och `/admin` leds av sidorna (fångande vägar och
 *    Leads-översikten), där den inloggades tillägg och roll är kända.
 *
 * Tabellen `OMDIRIGERINGAR` är facit: lib/crm/omdirigering.test.ts går igenom varje rad
 * och kontrollerar att målet finns som sida. Sökparametrar följer med (ett ärende, en
 * körning, en tråd), utom dagens Leads-styrning (`vy`, `del`, `flik`, `crm`), som
 * översätts till rätt vy.
 *
 * Ren logik utan beroenden, så att proxyn (Edge) och `node --test` kan läsa den.
 */
import { APPENS_BAS, STARTSIDA, adress, nyNyckel } from "./adress.ts";

// ---------------------------------------------------------------------------
// Nödbromsen
// ---------------------------------------------------------------------------

/** Miljövariabeln som visar det gamla gränssnittet på de vanliga adresserna. */
export const GAMLA_GRANSSNITTET = "GAMLA_GRANSSNITTET";

type Miljo = Readonly<Record<string, string | undefined>>;

/** Är nödbromsen dragen. Bara exakt `1` räknas. */
export function gamlaGranssnittet(miljo: Miljo = process.env): boolean {
  return miljo[GAMLA_GRANSSNITTET] === "1";
}

/** Där dagens app ligger sedan steg 7. */
export const GAMLA_ROT = "/gamla";

/** Adresserna nödbromsen skriver om till dagens app. */
export const GAMLA_PREFIX = ["/dashboard", "/admin", "/settings"] as const;

/** Vägen under `/gamla` för en adress, eller null när adressen inte hör till dagens app. */
export function gammalOmskrivning(pathname: string): string | null {
  const traff = GAMLA_PREFIX.some((p) => pathname === p || pathname.startsWith(`${p}/`));
  return traff ? `${GAMLA_ROT}${pathname}` : null;
}

// ---------------------------------------------------------------------------
// Omdirigeringarna
// ---------------------------------------------------------------------------

/** Det målet beror på utöver adressen. */
export type Malval = {
  /** Arbetsytan har tillägget Snajp CRM: Bolag och Personer finns då som mål. */
  crmTillagg: boolean;
  /**
   * Den som leds om är plattformsadmin. Avgör bara Kvitton: produkten är vilande och
   * når bara adminen (app/(app)/dashboard/kvitton/layout.tsx), så en kund leds till
   * översikten, dit dagens app också skickade den.
   */
  admin?: boolean;
};

/** Parametrar som dagens Leads-sida styrde flikarna med. De översätts och följer inte med. */
const LEADS_STYRNING = ["vy", "del", "flik", "crm"];

/** Nyckeln under appens bas, med den gamla adressens frågeparametrar kvar utom `bort`, och med `nya` satta. */
function med(nyckel: string, gamla: URLSearchParams, nya: Record<string, string> = {}, bort: readonly string[] = LEADS_STYRNING): string {
  const p = new URLSearchParams();
  for (const [k, v] of gamla) if (!bort.includes(k)) p.append(k, v);
  for (const [k, v] of Object.entries(nya)) p.set(k, v);
  const fraga = p.toString();
  const vag = adress(APPENS_BAS, nyckel);
  return fraga ? `${vag}?${fraga}` : vag;
}

/** Översikten, med frågeparametrarna. */
const STARTNYCKEL = STARTSIDA.slice(APPENS_BAS.length + 1);

/**
 * Bär adressen `/dashboard/leads` dagens flikstyrning (`?vy=`, `?del=`, `?flik=`,
 * `?crm=`, `?lead=`)? Då är det en gammal länk (ett mejl, en notis, ett bokmärke), och
 * Leads-översikten leder den till rätt vy (app/(app)/dashboard/leads/page.tsx).
 * Översikten själv läser inga parametrar.
 */
export function arGammalLeadslank(sok: URLSearchParams): boolean {
  // Ett tomt `?lead=` pekar inte ut något lead och är ingen gammal länk: räknades det, ledde
  // översikten `/dashboard/leads?lead=` till sig själv (granskningen av steg 7, fynd 1).
  return LEADS_STYRNING.some((k) => sok.has(k)) || Boolean(sok.get("lead"));
}

/** Frågeparametrarna utan ett tomt `lead`, som inte pekar ut något och inte ska följa med. */
function utanTomtLead(sok: URLSearchParams): URLSearchParams {
  if (!sok.has("lead") || sok.get("lead")) return sok;
  const ren = new URLSearchParams(sok);
  ren.delete("lead");
  return ren;
}

/** `/dashboard/leads` och dess flikar (`?vy=`, `?del=`, `?flik=`, `?lead=`), funktionslistans tabell. */
export function leadsMal(fraga: URLSearchParams): string {
  const sok = utanTomtLead(fraga);
  // Ett lead öppnas i Leads-listans panel, vilken flik länken än pekade på.
  if (sok.get("lead")) return med("leads/alla", sok);
  switch (sok.get("vy") ?? "") {
    case "bolag":
    case "tabell":
    case "pipeline":
    case "leads":
      return med("leads/alla", sok);
    case "utkast":
      return med("leads/utkast", sok);
    case "korningar": {
      // `&id=<körning>` (dagens länkar till en enskild körning) öppnar körningens egen sida.
      const id = sok.get("id");
      return id ? med(`leads/korningar/${encodeURIComponent(id)}`, sok, {}, [...LEADS_STYRNING, "id"]) : med("leads/korningar", sok);
    }
    case "konversationer":
      // `&trad=` följer med och öppnar tråden.
      return med("leads/konversationer", sok);
    case "uppfoljningar":
      return med("leads/uppfoljningar", sok);
    case "inkorg":
      return sok.get("flik") === "skickat" ? med("leads/utkast", sok, { vy: "skickat" }) : med("leads/konversationer", sok, { vy: "inkommande" });
    case "samtal":
      return med("leads/samtal", sok);
    case "listor": {
      const del = sok.get("del");
      if (del === "saljlista") return med("leads/listor", sok, { vy: "saljlista" });
      if (del === "kunder" || sok.get("crm") === "1") return med("leads/listor", sok, { vy: "kunder" });
      return med("leads/listor", sok);
    }
    // Erbjudandena står per produkt sedan planen P6 (Leads › Produkter, fliken Erbjudanden).
    case "erbjudanden":
      return med("leads/produkter", sok, { flik: "erbjudanden" });
    default:
      return med("leads", sok);
  }
}

/**
 * Inställningarnas gamla sluggar mot det nya registrets nycklar (lib/crm/installningar.ts).
 * En uttrycklig karta, inte ett mönster: namnen skiljer sig. `general` är den äldre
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
  // Inkorgar står på sidan Mejl sedan P2 (planen 2026-12-04).
  mailboxes: "mejl",
  team: "team",
  billing: "plan",
  addons: "tillagg",
  notiser: "notiser",
  tema: "tema",
  agentinstruktioner: "plattformen/instruktioner",
  tvafaktor: "plattformen/tvasteg"
};

/**
 * Inställningssektionen för en gammal slugg (`/settings/<slugg>` eller
 * `/admin/installningar/<slugg>`), eller null. Sidan i det nya grindar sektionen
 * (produkt, roll, demovy) som dagens gjorde.
 */
function installningsMal(slug: readonly string[], sok: URLSearchParams): string | null {
  if (slug.length > 1) return null;
  const nyckel = INSTALLNINGSSLUGGAR[slug[0] ?? ""];
  return nyckel ? med(`installningar/${nyckel}`, sok, {}, []) : null;
}

/** Adressen under `/dashboard` (utan `/dashboard`) som inte längre är en sida. */
function dashboardMal(slug: readonly string[], sok: URLSearchParams, val: Malval): string | null {
  if (slug.length > 2) return null;
  const [sektion, id] = slug;
  if (sektion === undefined) return med(STARTNYCKEL, sok, {}, []);
  switch (sektion) {
    // Aktivitet är översikten sedan 2026-10-07, och veckans utfall står i översikten.
    // Analytics och Assistent var exempelvyer och utgår (steg 7, Antons beslut 2026-12-03).
    case "aktivitet":
    case "analytics":
    case "assistant":
      return id ? null : med(STARTNYCKEL, sok, {}, []);
    case "emails":
      return id ? null : med("leads", sok, {}, []);
    case "inbox":
      return id ? null : med("leads/konversationer", sok, {}, []);
    // Den äldsta adressen (next.config.ts: workspaceSlugs); Kampanjer finns.
    case "campaigns":
      return id ? null : med("leads/kampanjer", sok, {}, []);
    case "leads":
      // `/dashboard/leads` är en sida (Leads-översikten); den leder dagens flikar själv.
      // Dagens två underled (WorkspaceSection.tsx: `gammal`) gäller också adminprefixet
      // (`/admin/leads/listor`); under `/dashboard` är `leads/listor` en sida i sig.
      if (id === "kontroll") return installningsMal(["leads"], sok);
      if (id === "listor") return med("leads/listor", sok, {}, []);
      return null;
    case "iris": {
      // Iris undersidor före Snajp Suite (WorkspaceSection.tsx), i ett steg.
      if (id === "installningar") return installningsMal(["leads"], sok);
      if (id === "inkorg") return med("leads/konversationer", sok, { vy: "inkommande" }, []);
      const iris: Record<string, string> = { "": "leads", pipeline: "leads/alla", korningar: "leads/korningar", granskning: "leads/utkast" };
      const mal = iris[id ?? ""];
      return mal ? med(mal, sok, {}, []) : null;
    }
    case "companies":
    case "contacts":
      // Id:t är prospektets (WorkspaceSection.tsx): leadet öppnas i Leads-listans panel.
      if (id) return med("leads/alla", sok, { lead: id }, []);
      if (!val.crmTillagg) return med("leads/alla", sok, {}, []);
      return med(sektion === "companies" ? "bolag" : "personer", sok, { segment: "iris" }, []);
    // `bokforing` är den äldre adressen till Kvitton (KV-190), i ett steg. Kvitton är vilande
    // och bara adminens: en kund landar på översikten, som i dagens app.
    case "bokforing":
      return id ? null : med(val.admin ? "kvitton" : STARTNYCKEL, sok, {}, []);
    default:
      return null;
  }
}

/**
 * Loggens vyer heter `?flik=` i det nya (lib/crm/adminlogg.ts), och händelsernas nivå
 * `?niva=` i stället för dagens `?level=`.
 */
const LOGGFLIK: Readonly<Record<string, string>> = {
  korningar: "korningar",
  handelser: "handelser",
  testkorningar: "testkorningar",
  agentanvandning: "kostnad",
  bokforingsanvandning: "kostnad"
};

/** Kundens sida: dagens undersidor är flikar i det nya (lib/crm/adminkunder.ts: FLIKAR). */
const KUNDFLIK: Readonly<Record<string, string>> = { data: "uppgifter", insyn: "underlag" };

/** Adressen under `/admin` (utan `/admin`) som inte längre är en sida. */
function adminMal(slug: readonly string[], sok: URLSearchParams, val: Malval): string | null {
  const [sektion, id, under] = slug;
  if (sektion === undefined) return null; // `/admin` är Admin-översikten.
  switch (sektion) {
    // Adminens egen arbetsyta är översikten.
    case "arbetsyta":
      return id ? null : med(STARTNYCKEL, sok, {}, []);
    case "kunder": {
      // `/admin/kunder` och `/admin/kunder/<id>` är sidor; deras undersidor är flikar.
      if (!id || under === undefined || slug.length > 3) return null;
      const flik = KUNDFLIK[under];
      return flik ? med(`admin/kunder/${id}`, sok, { flik }, []) : null;
    }
    case "korningar":
      if (slug.length > 2) return null;
      if (id) return med(`admin/logg/${id}`, sok, {}, []);
      return med("admin/logg", sok, {}, []);
    case "handelser": {
      if (id) return null;
      const level = sok.get("level");
      return med("admin/logg", sok, level ? { flik: "handelser", niva: level } : { flik: "handelser" }, ["level"]);
    }
    case "testkorningar":
    case "agentanvandning":
    case "bokforingsanvandning":
      return id ? null : med("admin/logg", sok, { flik: LOGGFLIK[sektion] }, []);
    case "installningar":
      return installningsMal(slug.slice(1), sok);
    // Adminprefixet för kundens vyer (`/admin/leads`, `/admin/support` …): samma mål
    // som under `/dashboard`, i adminens arbetsyta eller kundbesöket.
    case "leads":
      return id ? dashboardMal(slug, sok, val) : leadsMal(sok);
    case "support":
    case "att-gora":
    case "larande":
    case "kvitton":
      return id ? null : med(sektion, sok, {}, []);
    default:
      return dashboardMal(slug, sok, val);
  }
}

/** `/crm/...` till sin nya adress: samma vy, med de nya nycklarna. */
function crmMal(slug: readonly string[], sok: URLSearchParams): string {
  const nyckel = nyNyckel(slug.join("/")) || STARTNYCKEL;
  return med(nyckel, sok, {}, []);
}

/** Ett led i adressen, avkodat; ett trasigt led står kvar som det är. */
function avkoda(led: string): string {
  try {
    return decodeURIComponent(led);
  } catch {
    return led;
  }
}

/**
 * Den nya adressen för en gammal, eller null när adressen redan är en sida i det nya
 * (eller inte hör till tabellen alls). Täcker `/crm`, `/settings`, `/dashboard` och
 * `/admin`. `pathname` är hela vägen (`/dashboard/companies/p-1`).
 */
export function gammalAdress(pathname: string, sok: string | URLSearchParams, val: Malval): string | null {
  const fraga = typeof sok === "string" ? new URLSearchParams(sok) : sok;
  const mal = malFor(pathname, fraga, val);
  // Ett mål som är källan själv är en slinga, aldrig en omdirigering (granskningen av steg 7,
  // fynd 1). Tabellens test prövar dessutom att varje kedja tar slut.
  if (mal == null) return null;
  const kalla = fraga.toString() ? `${pathname}?${fraga.toString()}` : pathname;
  return mal === kalla ? null : mal;
}

function malFor(pathname: string, fraga: URLSearchParams, val: Malval): string | null {
  const delar = pathname.split("/").filter(Boolean).map(avkoda);
  const [rot, ...resten] = delar;
  if (rot === "crm") return crmMal(resten, fraga);
  if (rot === "settings") return installningsMal(resten, fraga);
  if (rot === "dashboard") {
    if (resten.length === 1 && resten[0] === "leads") return arGammalLeadslank(fraga) ? leadsMal(fraga) : null;
    return dashboardMal(resten, fraga, val);
  }
  if (rot === "admin") return adminMal(resten, fraga, { ...val, admin: true });
  return null;
}

/**
 * De adresser proxyn leder om utan att veta något om den inloggade: `/crm/...` och
 * `/settings/...`. Null för allt annat.
 */
export function proxyOmdirigering(pathname: string, sok: string | URLSearchParams): string | null {
  if (!/^\/(crm|settings)(\/|$)/.test(pathname)) return null;
  return gammalAdress(pathname, sok, { crmTillagg: false });
}

/**
 * Hela tabellen, som rader. `till: null` betyder att adressen är en sida i det nya (eller
 * inte har något mål) och står kvar. `crmTillagg` och `admin` gäller raden när målet beror
 * på dem. lib/crm/omdirigering.test.ts går igenom varje rad och kontrollerar att målet finns.
 */
export const OMDIRIGERINGAR: readonly { fran: string; till: string | null; crmTillagg?: boolean; admin?: boolean }[] = [
  // `/crm/...`, det nya gränssnittets adresser före steg 7.
  { fran: "/crm", till: "/dashboard/oversikt" },
  { fran: "/crm/oversikt", till: "/dashboard/oversikt" },
  { fran: "/crm/iris", till: "/dashboard/leads" },
  { fran: "/crm/iris/leads", till: "/dashboard/leads/alla" },
  { fran: "/crm/iris/leads?lead=p-1", till: "/dashboard/leads/alla?lead=p-1" },
  { fran: "/crm/iris/korningar", till: "/dashboard/leads/korningar" },
  { fran: "/crm/iris/korningar/k-1", till: "/dashboard/leads/korningar/k-1" },
  { fran: "/crm/iris/listor", till: "/dashboard/leads/listor" },
  { fran: "/crm/iris/listor/l-1", till: "/dashboard/leads/listor/l-1" },
  { fran: "/crm/iris/utkast", till: "/dashboard/leads/utkast" },
  { fran: "/crm/iris/samtal", till: "/dashboard/leads/samtal" },
  { fran: "/crm/iris/konversationer?trad=t-1", till: "/dashboard/leads/konversationer?trad=t-1" },
  { fran: "/crm/iris/uppfoljningar", till: "/dashboard/leads/uppfoljningar" },
  { fran: "/crm/iris/kampanjer", till: "/dashboard/leads/kampanjer" },
  { fran: "/crm/kundtjanst", till: "/dashboard/support" },
  { fran: "/crm/kundtjanst/arenden?arende=a-1", till: "/dashboard/support/arenden?arende=a-1" },
  { fran: "/crm/kundtjanst/testchatt", till: "/dashboard/support/testchatt" },
  { fran: "/crm/kundtjanst/overlamnade", till: "/dashboard/support/overlamnade" },
  { fran: "/crm/admin", till: "/admin" },
  { fran: "/crm/admin?felrapport=r-1", till: "/admin?felrapport=r-1" },
  { fran: "/crm/admin/kunder", till: "/admin/kunder" },
  { fran: "/crm/admin/kunder/t-1", till: "/admin/kunder/t-1" },
  { fran: "/crm/admin/paket", till: "/admin/paket" },
  { fran: "/crm/admin/logg", till: "/admin/logg" },
  { fran: "/crm/admin/logg/k-1", till: "/admin/logg/k-1" },
  { fran: "/crm/installningar", till: "/dashboard/installningar" },
  { fran: "/crm/installningar/iris", till: "/dashboard/installningar/iris" },
  { fran: "/crm/installningar/plattformen/tvasteg", till: "/dashboard/installningar/plattformen/tvasteg" },
  { fran: "/crm/bolag?bolag=b-1", till: "/dashboard/bolag?bolag=b-1" },
  { fran: "/crm/personer", till: "/dashboard/personer" },
  { fran: "/crm/affarer", till: "/dashboard/affarer" },
  { fran: "/crm/uppgifter", till: "/dashboard/uppgifter" },
  { fran: "/crm/att-gora", till: "/dashboard/att-gora" },
  { fran: "/crm/larande", till: "/dashboard/larande" },
  { fran: "/crm/kvitton", till: "/dashboard/kvitton" },
  { fran: "/crm/kvitton/underlag", till: "/dashboard/kvitton/underlag" },
  { fran: "/crm/kvitton/assistenten", till: "/dashboard/kvitton/assistenten" },
  { fran: "/crm/sparrar", till: "/dashboard/sparrar" },
  { fran: "/crm/synk", till: "/dashboard/synk" },
  { fran: "/crm/utvecklare", till: "/dashboard/utvecklare" },
  // `/settings/...`, dagens inställningar.
  { fran: "/settings", till: "/dashboard/installningar/foretaget" },
  { fran: "/settings/affarskontext", till: "/dashboard/installningar/vad-ni-saljer" },
  { fran: "/settings/general", till: "/dashboard/installningar/vad-ni-saljer" },
  { fran: "/settings/kunskapsbas", till: "/dashboard/installningar/kunskapsbas" },
  { fran: "/settings/kunskapsbas?flik=forslag", till: "/dashboard/installningar/kunskapsbas?flik=forslag" },
  { fran: "/settings/soul", till: "/dashboard/installningar/rost" },
  { fran: "/settings/leads", till: "/dashboard/installningar/iris" },
  { fran: "/settings/regler", till: "/dashboard/installningar/kundtjanst" },
  { fran: "/settings/mailboxes", till: "/dashboard/installningar/mejl" },
  { fran: "/settings/mailboxes?kod=ok", till: "/dashboard/installningar/mejl?kod=ok" },
  { fran: "/settings/team", till: "/dashboard/installningar/team" },
  { fran: "/settings/billing", till: "/dashboard/installningar/plan" },
  { fran: "/settings/addons", till: "/dashboard/installningar/tillagg" },
  { fran: "/settings/notiser", till: "/dashboard/installningar/notiser" },
  { fran: "/settings/tema", till: "/dashboard/installningar/tema" },
  { fran: "/settings/agentinstruktioner", till: "/dashboard/installningar/plattformen/instruktioner" },
  { fran: "/settings/tvafaktor", till: "/dashboard/installningar/plattformen/tvasteg" },
  { fran: "/settings/finnsinte", till: null },
  // `/dashboard/...`, dagens arbetsyta. Adresser som är sidor i det nya står kvar (`null`).
  { fran: "/dashboard", till: "/dashboard/oversikt" },
  { fran: "/dashboard/aktivitet", till: "/dashboard/oversikt" },
  { fran: "/dashboard/analytics", till: "/dashboard/oversikt" },
  { fran: "/dashboard/assistant", till: "/dashboard/oversikt" },
  { fran: "/dashboard/att-gora", till: null },
  { fran: "/dashboard/larande", till: null },
  { fran: "/dashboard/larande?forslag=f-1", till: null },
  { fran: "/dashboard/leads", till: null },
  { fran: "/dashboard/leads?vy=oversikt", till: "/dashboard/leads" },
  { fran: "/dashboard/leads?vy=pipeline", till: "/dashboard/leads/alla" },
  { fran: "/dashboard/leads?vy=tabell", till: "/dashboard/leads/alla" },
  { fran: "/dashboard/leads?vy=bolag", till: "/dashboard/leads/alla" },
  { fran: "/dashboard/leads?vy=utkast", till: "/dashboard/leads/utkast" },
  { fran: "/dashboard/leads?lead=p-1", till: "/dashboard/leads/alla?lead=p-1" },
  // Ett tomt lead pekar inte ut något (granskningen, fynd 1): översikten står kvar, eller leder
  // vidare utan det tomma ledet.
  { fran: "/dashboard/leads?lead=", till: null },
  { fran: "/dashboard/leads?vy=oversikt&lead=", till: "/dashboard/leads" },
  { fran: "/dashboard/leads?vy=korningar&lead=", till: "/dashboard/leads/korningar" },
  { fran: "/dashboard/leads?vy=okand", till: "/dashboard/leads" },
  { fran: "/dashboard/leads?vy=", till: "/dashboard/leads" },
  { fran: "/dashboard/leads?flik=okand", till: "/dashboard/leads" },
  { fran: "/dashboard/leads?vy=konversationer&lead=p-1", till: "/dashboard/leads/alla?lead=p-1" },
  { fran: "/dashboard/leads?vy=korningar", till: "/dashboard/leads/korningar" },
  { fran: "/dashboard/leads?vy=korningar&id=k-1", till: "/dashboard/leads/korningar/k-1" },
  { fran: "/dashboard/leads?vy=konversationer", till: "/dashboard/leads/konversationer" },
  { fran: "/dashboard/leads?vy=konversationer&trad=t-1", till: "/dashboard/leads/konversationer?trad=t-1" },
  { fran: "/dashboard/leads?vy=uppfoljningar", till: "/dashboard/leads/uppfoljningar" },
  { fran: "/dashboard/leads?vy=inkorg", till: "/dashboard/leads/konversationer?vy=inkommande" },
  { fran: "/dashboard/leads?vy=inkorg&flik=skickat", till: "/dashboard/leads/utkast?vy=skickat" },
  { fran: "/dashboard/leads?vy=samtal", till: "/dashboard/leads/samtal" },
  { fran: "/dashboard/leads?vy=listor", till: "/dashboard/leads/listor" },
  { fran: "/dashboard/leads?vy=listor&del=listor", till: "/dashboard/leads/listor" },
  { fran: "/dashboard/leads?vy=listor&del=saljlista", till: "/dashboard/leads/listor?vy=saljlista" },
  { fran: "/dashboard/leads?vy=listor&del=kunder", till: "/dashboard/leads/listor?vy=kunder" },
  { fran: "/dashboard/leads?vy=listor&crm=1", till: "/dashboard/leads/listor?vy=kunder" },
  { fran: "/dashboard/leads?vy=erbjudanden", till: "/dashboard/leads/produkter?flik=erbjudanden" },
  { fran: "/dashboard/leads?vy=korningar&utm_source=mejl", till: "/dashboard/leads/korningar?utm_source=mejl" },
  { fran: "/dashboard/leads/listor", till: null },
  { fran: "/dashboard/leads/kontroll", till: "/dashboard/installningar/iris" },
  { fran: "/dashboard/iris", till: "/dashboard/leads" },
  { fran: "/dashboard/iris/pipeline", till: "/dashboard/leads/alla" },
  { fran: "/dashboard/iris/korningar", till: "/dashboard/leads/korningar" },
  { fran: "/dashboard/iris/inkorg", till: "/dashboard/leads/konversationer?vy=inkommande" },
  { fran: "/dashboard/iris/granskning", till: "/dashboard/leads/utkast" },
  { fran: "/dashboard/iris/installningar", till: "/dashboard/installningar/iris" },
  { fran: "/dashboard/emails", till: "/dashboard/leads" },
  { fran: "/dashboard/inbox", till: "/dashboard/leads/konversationer" },
  { fran: "/dashboard/campaigns", till: "/dashboard/leads/kampanjer" },
  { fran: "/dashboard/companies", till: "/dashboard/leads/alla" },
  { fran: "/dashboard/companies", till: "/dashboard/bolag?segment=iris", crmTillagg: true },
  { fran: "/dashboard/contacts", till: "/dashboard/leads/alla" },
  { fran: "/dashboard/contacts", till: "/dashboard/personer?segment=iris", crmTillagg: true },
  { fran: "/dashboard/companies/p-1", till: "/dashboard/leads/alla?lead=p-1" },
  { fran: "/dashboard/contacts/p-1", till: "/dashboard/leads/alla?lead=p-1" },
  { fran: "/dashboard/support", till: null },
  { fran: "/dashboard/kvitton", till: null },
  { fran: "/dashboard/bokforing", till: "/dashboard/oversikt" },
  { fran: "/dashboard/bokforing", till: "/dashboard/kvitton", admin: true },
  { fran: "/dashboard/finnsinte", till: null },
  // `/admin/...`, dagens adminyta. Admin-översikten, Kunder och kundens sida, och Paket står kvar.
  { fran: "/admin", till: null },
  { fran: "/admin?felrapport=r-1", till: null },
  { fran: "/admin/arbetsyta", till: "/dashboard/oversikt" },
  { fran: "/admin/kunder", till: null },
  { fran: "/admin/kunder?arende=a-1", till: null },
  { fran: "/admin/kunder/t-1", till: null },
  { fran: "/admin/kunder/t-1/data", till: "/admin/kunder/t-1?flik=uppgifter" },
  { fran: "/admin/kunder/t-1/insyn", till: "/admin/kunder/t-1?flik=underlag" },
  { fran: "/admin/kunder/t-1/insyn?agent=support", till: "/admin/kunder/t-1?agent=support&flik=underlag" },
  { fran: "/admin/paket", till: null },
  { fran: "/admin/korningar", till: "/admin/logg" },
  { fran: "/admin/korningar?tenant_id=t-1&agent_type=leads", till: "/admin/logg?tenant_id=t-1&agent_type=leads" },
  { fran: "/admin/korningar/k-1", till: "/admin/logg/k-1" },
  { fran: "/admin/handelser", till: "/admin/logg?flik=handelser" },
  { fran: "/admin/handelser?level=error", till: "/admin/logg?flik=handelser&niva=error" },
  { fran: "/admin/testkorningar", till: "/admin/logg?flik=testkorningar" },
  { fran: "/admin/agentanvandning", till: "/admin/logg?flik=kostnad" },
  { fran: "/admin/bokforingsanvandning", till: "/admin/logg?flik=kostnad" },
  { fran: "/admin/installningar", till: "/dashboard/installningar/foretaget" },
  { fran: "/admin/installningar/leads", till: "/dashboard/installningar/iris" },
  { fran: "/admin/installningar/agentinstruktioner", till: "/dashboard/installningar/plattformen/instruktioner" },
  { fran: "/admin/installningar/tvafaktor", till: "/dashboard/installningar/plattformen/tvasteg" },
  { fran: "/admin/installningar/team", till: "/dashboard/installningar/team" },
  { fran: "/admin/leads", till: "/dashboard/leads" },
  { fran: "/admin/leads?vy=korningar", till: "/dashboard/leads/korningar" },
  { fran: "/admin/leads?lead=p-1", till: "/dashboard/leads/alla?lead=p-1" },
  { fran: "/admin/leads?lead=", till: "/dashboard/leads" },
  // Dagens adminprefix godtog också underleden (WorkspaceSection.tsx), granskningen fynd 2.
  { fran: "/admin/leads/listor", till: "/dashboard/leads/listor" },
  { fran: "/admin/leads/kontroll", till: "/dashboard/installningar/iris" },
  { fran: "/admin/leads/okand", till: null },
  { fran: "/admin/iris/korningar", till: "/dashboard/leads/korningar" },
  { fran: "/admin/emails", till: "/dashboard/leads" },
  { fran: "/admin/inbox", till: "/dashboard/leads/konversationer" },
  { fran: "/admin/contacts", till: "/dashboard/leads/alla" },
  { fran: "/admin/contacts/p-1", till: "/dashboard/leads/alla?lead=p-1" },
  { fran: "/admin/companies/p-1", till: "/dashboard/leads/alla?lead=p-1" },
  { fran: "/admin/support", till: "/dashboard/support" },
  { fran: "/admin/att-gora", till: "/dashboard/att-gora" },
  { fran: "/admin/larande", till: "/dashboard/larande" },
  { fran: "/admin/aktivitet", till: "/dashboard/oversikt" },
  { fran: "/admin/analytics", till: "/dashboard/oversikt" },
  { fran: "/admin/assistant", till: "/dashboard/oversikt" },
  { fran: "/admin/kvitton", till: "/dashboard/kvitton" },
  { fran: "/admin/bokforing", till: "/dashboard/kvitton" },
  { fran: "/admin/companies", till: "/dashboard/leads/alla" },
  { fran: "/admin/companies", till: "/dashboard/bolag?segment=iris", crmTillagg: true },
  { fran: "/admin/kunder/t-1/okand", till: null },
  { fran: "/admin/korningar/k-1/mer", till: null },
  { fran: "/admin/finnsinte", till: null }
];

/** Förhandsvisningens rot (app/forhandsvisning/crm). */
export const FORHANDSVISNINGENS_BAS = "/forhandsvisning/crm";

/**
 * Miljön `crm` hos Railway (proxy.ts, `CRM_FORHANDSVISNING=1`) har ingen databas: den
 * inloggade ytan leds till samma vy i förhandsvisningen. `/dashboard/<nyckel>` och
 * `/admin/<x>` till `<förhandsvisningen>/<nyckel>` och `<förhandsvisningen>/admin/<x>`, de
 * gamla `/crm/...` med de nya nycklarna, och allt annat (inloggningen, inställningarnas
 * gamla adresser, onboardingen) till förhandsvisningens översikt.
 */
export function forhandsvisningsvag(pathname: string): string {
  const delar = pathname.split("/").filter(Boolean);
  const [rot, ...resten] = delar;
  const under = (nyckel: string) => (nyckel ? `${FORHANDSVISNINGENS_BAS}/${nyckel}` : FORHANDSVISNINGENS_BAS);
  if (rot === "dashboard") return under(resten.join("/"));
  if (rot === "admin") return under(["admin", ...resten].join("/"));
  if (rot === "crm") return under(nyNyckel(resten.join("/")));
  return FORHANDSVISNINGENS_BAS;
}

// ---------------------------------------------------------------------------
// Den omvända vägen under nödbromsen (granskningen av steg 7, fynd 4)
// ---------------------------------------------------------------------------

/** Leads-vyerna i det nya mot `?vy=` på dagens Leads-sida. `alla` är listan, utan vy. */
const LEADSVY_IDAG: Readonly<Record<string, string>> = {
  korningar: "korningar",
  utkast: "utkast",
  konversationer: "konversationer",
  uppfoljningar: "uppfoljningar",
  samtal: "samtal",
  listor: "listor",
  kampanjer: "erbjudanden",
  // Planen P6: produkterna finns inte i dagens app; erbjudandena är det närmaste.
  produkter: "erbjudanden"
};

/** Dagens app har de här underleden under `/dashboard/leads` (WorkspaceSection.tsx: `gammal`). */
const LEADSLED_IDAG = new Set(["listor", "kontroll"]);

/** Dagens app har de här sidorna direkt under `/dashboard` (lib/routes.ts: appRoutes). */
const DASHBOARD_IDAG = new Set(["leads", "support", "att-gora", "larande", "kvitton", "companies", "contacts", "inbox", "analytics", "assistant", "iris", "emails", "aktivitet", "bokforing", "campaigns"]);

/** Dagens adminyta: de statiska sidorna (app/gamla/admin) och adminprefixet för arbetsytan. */
const ADMIN_IDAG = new Set(["kunder", "paket", "korningar", "handelser", "testkorningar", "agentanvandning", "bokforingsanvandning", "arbetsyta", "installningar", ...DASHBOARD_IDAG]);

/** Inställningssektionens nyckel i det nya mot dagens slugg (omvändningen av INSTALLNINGSSLUGGAR). */
function installningIdag(nyckel: string): string {
  for (const [slugg, ny] of Object.entries(INSTALLNINGSSLUGGAR)) {
    if (ny === nyckel && slugg !== "general") return slugg ? `/settings/${slugg}` : "/settings";
  }
  return "/settings";
}

/**
 * Med nödbromsen dragen (proxy.ts): en adress som bara det nya gränssnittet har leder till
 * närmaste sida i dagens app, i stället för 404. Liten med flit: det räcker att kunden hamnar
 * på rätt flik. Leads-vyerna till dagens Leads med `?vy=` (och `?lead=` kvar), Support till
 * dagens Kundtjänst, inställningarna till dagens `/settings/<slugg>`, loggen till dagens
 * körningar, och de gamla `/crm/...` likaså. Null för allt dagens app har själv.
 */
export function gammalReserv(pathname: string, sok: string | URLSearchParams = ""): string | null {
  const fraga = typeof sok === "string" ? new URLSearchParams(sok) : sok;
  const delar = pathname.split("/").filter(Boolean).map(avkoda);
  const [rot, ...resten] = delar;
  let nyckel: string;
  if (rot === "crm") nyckel = nyNyckel(resten.join("/"));
  else if (rot === "dashboard") nyckel = resten.join("/");
  else if (rot === "admin") nyckel = ["admin", ...resten].join("/");
  else return null;
  const [forsta = "", andra, tredje] = nyckel.split("/").filter(Boolean);
  const med = (vag: string, nya: Record<string, string> = {}) => {
    const p = new URLSearchParams(fraga);
    for (const [k, v] of Object.entries(nya)) p.set(k, v);
    const q = p.toString();
    return q ? `${vag}?${q}` : vag;
  };
  let mal: string;
  if (forsta === "admin") {
    if (andra === "logg") mal = tredje ? med(`/admin/korningar/${encodeURIComponent(tredje)}`) : med("/admin/korningar");
    else if (rot === "admin" && (andra === undefined || ADMIN_IDAG.has(andra))) return null;
    else mal = andra && ADMIN_IDAG.has(andra) ? med(`/admin/${nyckel.slice("admin/".length)}`) : med("/admin");
  } else if (forsta === "leads") {
    if (rot === "dashboard" && (andra === undefined || LEADSLED_IDAG.has(andra))) return null;
    const vy = andra ? LEADSVY_IDAG[andra] : undefined;
    mal = med("/dashboard/leads", vy ? { vy } : {});
  } else if (forsta === "support") {
    if (rot === "dashboard" && andra === undefined) return null;
    mal = med("/dashboard/support");
  } else if (forsta === "installningar") {
    mal = med(installningIdag(nyckel.slice("installningar/".length)));
  } else if (forsta === "kvitton") {
    if (rot === "dashboard" && andra === undefined) return null;
    mal = med("/dashboard/kvitton");
  } else if (forsta === "" || forsta === "oversikt") {
    if (rot === "dashboard" && forsta === "") return null;
    mal = med("/dashboard");
  } else if (DASHBOARD_IDAG.has(forsta)) {
    if (rot === "dashboard") return null;
    mal = med(`/dashboard/${nyckel}`);
  } else {
    // Kunder och Data (bolag, personer, affärer, uppgifter, synk, spärrar, utvecklare) och
    // allt annat det nya har men dagens app saknar: översikten.
    mal = med("/dashboard");
  }
  const kalla = fraga.toString() ? `${pathname}?${fraga.toString()}` : pathname;
  return mal === kalla ? null : mal;
}
