/**
 * Hjälpens lägesbild (planen docs/crm/plan-2026-12-04/PLAN-STORA-DELAR.md, del J1).
 *
 * Hjälpagenten ska veta var kunden står och vad som gäller för kunden: paketet,
 * tilläggen, rollen, om kontot är ett testkonto, vyn och vad som är valt på sidan.
 * Allt byggs på servern (lib/snajp/hjalp.ts: hjalpLage) och bär bara värden ur de
 * fasta listorna nedan och sant eller falskt. Inget namn, ingen adress, inget id.
 *
 * Ur sidans söksträng behålls bara parametrar vars värde står i SIDVAL. En parameter
 * som bär ett id (PANELER) blir bara uppgiften att en panel av den sorten är öppen.
 * Allt annat i söksträngen tappas utan spår.
 *
 * Backenden har samma listor i snajp-support/app/api/schemas.py (HjalpLage), och
 * snajp-support/tests/test_hjalp_lage.py fäller när de glider isär.
 *
 * Ren modul utan beroenden till Next, så att nodens testkörare prövar den som den är.
 */
import { addonKeys, type AddonKey } from "../addons.ts";

/** Sidans val som får följa med: parametern och dess tillåtna värden, ur vyerna i components/crm/app. */
export const SIDVAL = {
  flik: [
    "profil", "saljer", "automation", "overlamning", "utskick", "onskemal", "regler", "artiklar", "forslag",
    "oversikt", "personer", "affarer", "moten", "mejl", "historik", "filer", "kalla", "leads", "bortvalda",
    "agentprofil", "uppgifter", "underlag", "flytt", "korningar", "handelser", "testkorningar", "kostnad"
  ],
  vy: [
    "kampanjer", "erbjudanden", "alla", "inkommande", "att_gora", "listor", "saljlista", "kunder", "vantar",
    "nasta", "skickade", "granska", "snart", "skickat", "historik", "domar", "oversikt", "leads", "bortvalda"
  ],
  steg: ["alla", "utkast", "svarat", "mote", "aterkom", "ej_intresserad", "kontakta_inte"],
  lager: ["alla", "support", "leads"],
  lista: ["aterkoppling", "ring"],
  niva: ["error", "warning", "info"],
  urval: ["alla", "granska", "klara"]
} as const;

export type Sidparameter = keyof typeof SIDVAL;

/** Parametrar som bär ett id. Värdet följer aldrig med, bara att en panel av sorten är öppen. */
export const PANELER = [
  "lead", "bolag", "person", "affar", "uppgift", "trad", "mejl", "utkast", "korning", "samtal", "arende",
  "kampanj", "erbjudande", "artikel", "forslag", "kanal", "integration", "webhook", "kvitto", "kund", "felrapport"
] as const;

export type Panel = (typeof PANELER)[number];

/** Agenterna kunden har (`products`). */
export const PRODUKTER = ["leads", "support", "bookkeeping"] as const;
/** Rollen: profilens roll, eller plattformsadmin. */
export const ROLLER = ["agare", "medlem", "lasare", "plattformsadmin"] as const;
/** Vyn: kundens egen, plattformsadminens demovy eller ett besök hos en kund. */
export const VYER = ["kund", "demo", "besok"] as const;
export const SPRAK = ["sv", "en"] as const;

export type HjalpLage = {
  produkter: (typeof PRODUKTER)[number][];
  tillagg: AddonKey[];
  roll: (typeof ROLLER)[number];
  /** Arbetsytan skapades som testkonto (sluggen `testkund` eller `testkund-…`). */
  testkonto: boolean;
  vy: (typeof VYER)[number];
  sprak: (typeof SPRAK)[number];
  sidan: Partial<Record<Sidparameter, string>>;
  paneler: Panel[];
};

/** Söksträngens längsta tillåtna längd. Det som står efter klipps. */
export const SOK_MAX = 1000;

const ar = <T extends string>(lista: readonly T[], varde: unknown): varde is T =>
  typeof varde === "string" && (lista as readonly string[]).includes(varde);

/**
 * Sidans val ur söksträngen: bara kända parametrar med kända värden, och de öppna
 * panelernas sorter. Ett okänt värde och en okänd parameter tappas.
 */
export function sidvalUrSok(sok: unknown): { sidan: Partial<Record<Sidparameter, string>>; paneler: Panel[] } {
  const sidan: Partial<Record<Sidparameter, string>> = {};
  const paneler = new Set<Panel>();
  if (typeof sok !== "string") return { sidan, paneler: [] };
  let rad = sok.trim().slice(0, SOK_MAX);
  if (rad.startsWith("?")) rad = rad.slice(1);
  let parametrar: URLSearchParams;
  try {
    parametrar = new URLSearchParams(rad);
  } catch {
    return { sidan, paneler: [] };
  }
  for (const [nyckel, varde] of parametrar) {
    // Object.hasOwn och inte `in`: `toString` och `constructor` står i varje objekts prototyp.
    if (Object.hasOwn(SIDVAL, nyckel)) {
      const param = nyckel as Sidparameter;
      if (sidan[param] === undefined && ar(SIDVAL[param], varde)) sidan[param] = varde;
    } else if (ar(PANELER, nyckel) && varde.trim() !== "") {
      paneler.add(nyckel);
    }
  }
  return { sidan, paneler: PANELER.filter((p) => paneler.has(p)) };
}

/** Det servern vet ur sessionen, innan det rensas. */
export type Sessionslage = {
  products: readonly string[];
  addons: readonly string[];
  /** profiles.role: owner, member eller viewer. */
  profilroll: string;
  plattformsadmin: boolean;
  /** HjalpIdentitet.vy: "egen", "admin", "demo" eller "kund" (adminbesök). */
  vy: string;
  besokAvAdmin: boolean;
  tenantSlug: string;
};

const ROLL_FOR_PROFIL: Record<string, HjalpLage["roll"]> = { owner: "agare", member: "medlem", viewer: "lasare" };

/** Arbetsytan skapades som testkund: samma regel som lib/snajp/testlage.ts (arTestkundSlug). */
const arTestkonto = (slug: string) => slug === "testkund" || slug.startsWith("testkund-");

/** Lägesbilden: sessionens del ur servern, sidans val ur söksträngen och språket ur en fast lista. */
export function byggLage(sok: unknown, sprak: unknown, session: Sessionslage): HjalpLage {
  const { sidan, paneler } = sidvalUrSok(sok);
  return {
    produkter: PRODUKTER.filter((p) => session.products.includes(p)),
    tillagg: addonKeys.filter((t) => session.addons.includes(t)),
    roll: session.plattformsadmin ? "plattformsadmin" : (ROLL_FOR_PROFIL[session.profilroll] ?? "medlem"),
    testkonto: arTestkonto(session.tenantSlug),
    vy: session.besokAvAdmin ? "besok" : session.vy === "demo" ? "demo" : "kund",
    sprak: ar(SPRAK, sprak) ? sprak : "sv",
    sidan,
    paneler
  };
}
