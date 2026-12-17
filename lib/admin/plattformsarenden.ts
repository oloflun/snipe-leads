/**
 * Felrapporterna i adminytan: den rena logiken bakom listan i
 * `components/admin/Felrapporter.tsx` (planens del 5, PLAN-HJALPRUTAN-2026-11-25).
 *
 * Här bor bara det som går att testa utan React och utan nätet: lägena, i
 * vilken ordning ärendena står, vilka byten som finns på en öppnad rad och
 * vad varje byte kräver innan det får skickas. Texterna bor i
 * `lib/admin/sprak.ts`; den här filen bär bara nycklar.
 *
 * Kontraktet är backendens `GET /api/admin/plattformsarenden` och
 * `POST /api/admin/plattformsarenden/{id}/status`. Typerna nedan speglar det.
 *
 * Kör: node --test "lib/**\/*.test.ts"
 */

import type { Granskning } from "../crm/granskning.ts";
import type { Overlamning } from "../crm/overlamning.ts";

export const STATUSAR = [
  "mottagen",
  "undersoks",
  "rattning_pagar",
  "redo_att_testa",
  "kund_godkand",
  "i_development",
  "i_main",
  "behover_mer",
  "stangd"
] as const;

export type Arendestatus = (typeof STATUSAR)[number];

export type AdminHandelse = {
  tid: string;
  typ: string;
  status: string | null;
  meddelande: string | null;
  synlig_for_kund: boolean;
  aktor: string | null;
};

export type AdminArende = {
  id: string;
  nummer: string;
  status: Arendestatus;
  sida: string;
  gjorde: string;
  created_at: string;
  updated_at: string;
  vantar_pa_kund: boolean;
  testversion_url: string | null;
  rapportor_user_id: string;
  rapportor_namn: string | null;
  kund_workspace_id: string;
  kund_tenant_slug: string;
  vy: string;
  roll: string;
  besok_av_admin: boolean;
  hande: string;
  vantade: string;
  har_bild: boolean;
  /** En demoförfrågan från /boka-demo, inte en felrapport (backendens `adminvy`). */
  demoforfragan?: boolean;
  /** Systemets anmälan att en kunds utskick stoppades av ett krav (P4), inte en felrapport. */
  stoppat_utskick?: boolean;
  /** Ett stoppat utskick: kravet med beredskapens rubrik och räknarna (backendens `adminvy`, `stopp`). */
  stopp?: Stoppvy | null;
  /** Vem som skapade ärendet (migration 183): kunden i hjälprutan, eller systemet. */
  kalla?: "kund" | "system";
  /** Den kodande agentens varv, äldst först (planen 2026-12-04 del L4). */
  ka_varv?: KaVarv[];
  /**
   * Överlämningskortet (planen 2026-12-13, uppgift 2.9): bara när ärendet lämnats till en
   * människa och GRANSKARE_PA är på. Saknas i äldre svar.
   */
  overlamning?: Overlamning | null;
  /**
   * Granskarens senaste rapport på ärendet (planen 2026-12-13, uppgift 2.6, lib/crm/granskning.ts):
   * utan kundens ord och utan bilderna. Bara med GRANSKARE_PA på. Saknas i äldre svar.
   */
  granskning?: Granskning | null;
  /** Granskningarna gick inte att läsa just nu: det sägs, och resten av ärendet står kvar. */
  granskning_kunde_inte_lasas?: boolean;
  handelser: AdminHandelse[];
};

/**
 * Ett stoppat utskick i adminens lista (snajp-support/app/leads/stoppat_utskick.py: stoppvy).
 * Ett öppet ärende per kund och krav, som räknar stoppen och dygnen (granskningen 2026-12-06).
 */
export type Stoppvy = {
  krav: string | null;
  rubrik: { sv: string; en: string } | null;
  antal: number;
  dygn: number;
  forst: string | null;
  senast: string | null;
};

/** Varvens lägen, samma lista som snajp-support/app/ka/tillstand.py och migration 211. */
export const KA_LAGEN = [
  "underlag",
  "kodar",
  "grind",
  "granskas",
  "publiceras",
  "forhandsvisning",
  "merge",
  "vantar_manniska",
  "slutkontroll",
  "hos_kunden",
  "vantar_main",
  "kontroll_main",
  "lost",
  "nytt_varv",
  "aterstalls",
  "aterstalld",
  "eskalerad",
  "stoppad",
  "utgangen",
  "skuggad"
] as const;
export type KaLage = (typeof KA_LAGEN)[number];
export const KA_SLUTLAGEN: readonly KaLage[] = [
  "lost",
  "nytt_varv",
  "aterstalls",
  "aterstalld",
  "eskalerad",
  "stoppad",
  "utgangen",
  "skuggad"
];

/** Eskaleringens koder (tillstand.ESKALERINGSSKAL). */
export const KA_ESKALERINGAR = [
  "underlaget_bar_personuppgifter",
  "kodningen_foll",
  "grinden_fallde",
  "granskartaket",
  "forhandsvisningen_foll",
  "mergen_foll",
  "kundtaket",
  "aterstalld",
  "alltid_eskaleras",
  "kraver_backenden",
  "tidsgransen",
  "taket",
  "utanfor_uppdraget",
  "kunde_inte_aterskapa",
  "styrforsok",
  "publiceringen_foll",
  "spar_sakerhet",
  "spar_data",
  "spar_miljo",
  "spar_beslut",
  "spar_oklart",
  "spar_svar",
  "samma_lage",
  "andringsbegaran_stangd",
  "vantade_for_lange",
  "main_stangd",
  "main_vantade_for_lange",
  "kontroll_main_foll",
  "main_publicering_foll",
  "slutkontrollen_foll",
  "slutkontrollen_hollt_inte",
  "starten_avvisad",
  "granskningen_foll"
] as const;

export type KaVarv = {
  varv: number;
  slag: "rattning" | "aterstallning" | null;
  lage: KaLage;
  granskarvarv: number;
  gren: string | null;
  andringsbegaran: number | null;
  /** Länken till ändringsbegäran, byggd av backenden ur KA_GITHUB_REPO (uppgift 5.3). Saknas i äldre svar. */
  andringsbegaran_url?: string | null;
  version: string | null;
  grind: { godkand: boolean; version?: string; brister: { regel: string; var: string }[] } | null;
  granskare: { beslut: string; version?: string | null; vyer?: string[]; skal?: string[] } | null;
  bilder: number;
  har_underlag: boolean;
  forhandsvisning_url: string | null;
  /** Kunskapsfilen (uppgift 5.5): läget och dess egen ändringsbegäran. Null utan kunskapsfil; saknas i äldre svar. */
  kunskap?: KaKunskap | null;
  eskalering: string | null;
  /** Skuggläget (uppgift 6.1): varvet publicerades aldrig och syns inte för kunden. Saknas i äldre svar. */
  skugga?: boolean;
  /** Det som skulle ha publicerats, eller hur ett skuggat varv slutade: bara koder och tal. Saknas i äldre svar. */
  skuggans_utfall?: Record<string, string | number | boolean | string[] | null> | null;
  /** Varvets körningar i öre; en död körning räknas med hela taket (uppgift 1.9). Saknas i äldre svar. */
  kostnad_ore?: number;
  /** Nya starter efter en körning som dog (uppgift 1.3). Saknas i äldre svar. */
  forsok?: number;
  created_at: string;
  updated_at: string;
};

/** Kunskapsfilens lägen (snajp-support/app/storage/base.py, KA_KUNSKAPSLAGEN). */
export const KA_KUNSKAPSLAGEN = [
  "falld",
  "godkand",
  "publiceras",
  "vantar_manniska",
  "ihopslagen",
  "stangd",
  "publicering_fel",
  "avbruten"
] as const;
export type KaKunskapslage = (typeof KA_KUNSKAPSLAGEN)[number];

/** Kunskapsfilen på varvets rad, som backenden ger den (`plattformsarenden._kunskapens_vy`). */
export type KaKunskap = { lage: KaKunskapslage; andringsbegaran: number | null; andringsbegaran_url: string | null };

/** Ärendets senaste varv, eller null. */
export function kaAktuellt(varv: readonly KaVarv[] | undefined): KaVarv | null {
  if (!varv || varv.length === 0) return null;
  return varv.reduce((x, y) => (y.varv > x.varv ? y : x));
}

/**
 * Får plattformsadmin stoppa den kodande agenten här? Bara ett ärende som kunden skapat,
 * som inte är en demoförfrågan, inte redan stoppat och inte stängt. Också innan dirigenten
 * tagit det: då tas det aldrig.
 */
export function kaKanStoppas(arende: Pick<AdminArende, "kalla" | "demoforfragan" | "status" | "ka_varv">): boolean {
  if (arende.kalla !== "kund" || arende.demoforfragan || arende.status === "stangd") return false;
  return !(arende.ka_varv ?? []).some((v) => v.lage === "stoppad");
}

/** En länk till en ändringsbegäran hos GitHub, och inget annat (https, rätt värd, `/ägare/namn/pull/nr`). */
const ANDRINGSBEGARAN = /^https:\/\/github\.com\/[A-Za-z0-9][A-Za-z0-9-]{0,38}\/[A-Za-z0-9._-]{1,100}\/pull\/[1-9][0-9]{0,9}$/;

/**
 * Raden "väntar på dig" (planen 2026-12-13, uppgift 5.3): det senaste varvet väntar på att en
 * människa slår ihop ändringsbegäran eller stänger den. Länken visas bara när backenden byggt en
 * adress till en ändringsbegäran hos GitHub; annars står numret ensamt. Null när inget väntar.
 */
export function kaVantarPaDig(
  varv: readonly Pick<KaVarv, "varv" | "lage" | "andringsbegaran" | "andringsbegaran_url">[] | undefined
): { varv: number; andringsbegaran: number | null; url: string | null } | null {
  if (!varv || varv.length === 0) return null;
  const v = varv.reduce((x, y) => (y.varv > x.varv ? y : x));
  if (v.lage !== "vantar_manniska") return null;
  const url = typeof v.andringsbegaran_url === "string" && ANDRINGSBEGARAN.test(v.andringsbegaran_url) ? v.andringsbegaran_url : null;
  return { varv: v.varv, andringsbegaran: v.andringsbegaran ?? null, url };
}

/**
 * Kunskapsfilen på ett varvs rad (uppgift 5.5): läget, ändringsbegärans nummer, och länken bara
 * när den är en ändringsbegäran hos GitHub. Null utan kunskapsfil eller med ett okänt läge.
 * `vantar` är sant när kunskapsfilen väntar på att en människa slår ihop den.
 */
export function kaKunskapen(
  v: Pick<KaVarv, "kunskap"> | undefined
): { lage: KaKunskapslage; andringsbegaran: number | null; url: string | null; vantar: boolean } | null {
  const k = v?.kunskap;
  if (!k || !(KA_KUNSKAPSLAGEN as readonly string[]).includes(k.lage)) return null;
  const nummer = Number.isInteger(k.andringsbegaran) && (k.andringsbegaran as number) > 0 ? (k.andringsbegaran as number) : null;
  const url = nummer && typeof k.andringsbegaran_url === "string" && ANDRINGSBEGARAN.test(k.andringsbegaran_url) ? k.andringsbegaran_url : null;
  return { lage: k.lage, andringsbegaran: nummer, url, vantar: k.lage === "vantar_manniska" };
}

/** Den kodande agentens rad i listan: varvet och läget, eller null när agenten inte rört ärendet. */
export function kaRad(varv: readonly KaVarv[] | undefined): { varv: number; lage: KaLage } | null {
  const v = kaAktuellt(varv);
  return v ? { varv: v.varv, lage: v.lage } : null;
}

export function arStatus(varde: unknown): varde is Arendestatus {
  return typeof varde === "string" && (STATUSAR as readonly string[]).includes(varde);
}

/** Klara ärenden: rättningen är ute, eller ärendet är stängt med en förklaring. */
export function arAvslutat(status: Arendestatus): boolean {
  return status === "i_main" || status === "stangd";
}

/** Samma regel som backendens `vantar_pa_kund`: kunden har nästa drag. */
export function vantarPaKund(status: Arendestatus): boolean {
  return status === "behover_mer" || status === "redo_att_testa";
}

/**
 * Var ärendet står i arbetet, för filterchipen och sorteringen.
 *
 * hos_oss: Snajp har nästa drag (det som väntar på oss står överst).
 * hos_kunden: kunden ska svara eller testa.
 * klara: ute i Snajp eller stängda, alltid sist.
 */
export type Grupp = "hos_oss" | "hos_kunden" | "klara";

export function grupp(status: Arendestatus): Grupp {
  if (arAvslutat(status)) return "klara";
  return vantarPaKund(status) ? "hos_kunden" : "hos_oss";
}

const GRUPPORDNING: Record<Grupp, number> = { hos_oss: 0, hos_kunden: 1, klara: 2 };

/**
 * Öppna ärenden först och stängda sist. Inom en grupp står det senast
 * ändrade överst: ett ärende som just fått ett svar från kunden ska synas.
 * Ger en ny lista; indata rörs inte.
 */
export function sorteraArenden<T extends Pick<AdminArende, "status" | "updated_at" | "created_at">>(
  arenden: readonly T[]
): T[] {
  return [...arenden].sort((x, y) => {
    const g = GRUPPORDNING[grupp(x.status)] - GRUPPORDNING[grupp(y.status)];
    if (g !== 0) return g;
    const tid = (y.updated_at || y.created_at).localeCompare(x.updated_at || x.created_at);
    return tid !== 0 ? tid : y.created_at.localeCompare(x.created_at);
  });
}

export type Filter = "oppna" | Grupp | "alla";
export const FILTER: readonly Filter[] = ["oppna", "hos_oss", "hos_kunden", "klara", "alla"];

export function passarFilter(status: Arendestatus, filter: Filter): boolean {
  if (filter === "alla") return true;
  if (filter === "oppna") return !arAvslutat(status);
  return grupp(status) === filter;
}

/**
 * Raderna listan visar under ett filter. Ett ärende som admin just bytt läge
 * på (`kvar`) står kvar fast det nya läget inte passar filtret, så att bytet
 * syns med sitt nya läge och sin händelse i stället för att raden försvinner.
 * Komponenten tömmer `kvar` när filtret byts; en omladdning tömmer det också.
 */
export function synligaArenden<T extends Pick<AdminArende, "id" | "status" | "updated_at" | "created_at">>(
  arenden: readonly T[],
  filter: Filter,
  kvar: ReadonlySet<string>
): T[] {
  return sorteraArenden(arenden.filter((x) => passarFilter(x.status, filter) || kvar.has(x.id)));
}

/**
 * Nyckeln aktören slås upp på i `sprak.ts` (`frAktor_<nyckel>`). Backenden
 * skriver en namngiven admin som `admin:<uuid>`; id:t säger plattformsadmin
 * inget, så det blir "Plattformsadmin" som en anonym.
 */
export function aktorNyckel(aktor: string): string {
  return aktor.startsWith("admin:") ? "admin" : aktor;
}

/** Antalet öppna ärenden: talet i panelens rad nyckeltal. */
export function antalOppna(arenden: readonly (Pick<AdminArende, "status"> & { demoforfragan?: boolean; stoppat_utskick?: boolean })[]): number {
  // Demoförfrågningarna (snajp-support/app/demoforfragan.py) och de stoppade utskicken (P4) är inga felrapporter.
  return arenden.filter((a) => !a.demoforfragan && !a.stoppat_utskick && !arAvslutat(a.status)).length;
}

/* ------------------------------------------------------------ Åtgärderna */

export type AtgardId =
  | "undersok"
  | "rattning"
  | "redo"
  | "fraga"
  | "stang"
  | "development"
  | "ute";

export type Atgard = {
  id: AtgardId;
  status: Arendestatus;
  /** Bytet går inte att skicka utan ett meddelande till kunden. */
  kraverMeddelande: boolean;
  /** Bytet går inte att skicka utan adressen till testversionen. */
  kraverAdress: boolean;
};

/**
 * I arbetets ordning. "Fråga kunden" och "Stäng med förklaring" kräver ett
 * meddelande (backenden avvisar behover_mer och stangd utan det), och "Redo
 * att testa" kräver adressen kunden ska öppna.
 */
export const ATGARDER: readonly Atgard[] = [
  { id: "undersok", status: "undersoks", kraverMeddelande: false, kraverAdress: false },
  { id: "rattning", status: "rattning_pagar", kraverMeddelande: false, kraverAdress: false },
  { id: "redo", status: "redo_att_testa", kraverMeddelande: false, kraverAdress: true },
  { id: "fraga", status: "behover_mer", kraverMeddelande: true, kraverAdress: false },
  { id: "stang", status: "stangd", kraverMeddelande: true, kraverAdress: false },
  { id: "development", status: "i_development", kraverMeddelande: false, kraverAdress: false },
  { id: "ute", status: "i_main", kraverMeddelande: false, kraverAdress: false }
];

export function atgard(id: AtgardId): Atgard {
  const hittad = ATGARDER.find((x) => x.id === id);
  if (!hittad) throw new Error(`okänd åtgärd: ${id}`);
  return hittad;
}

/**
 * Bytena på en öppnad rad: alla utom det läge ärendet redan står i. En demoförfrågan
 * (`demoforfragan`, snajp-support/app/demoforfragan.py) har ingen kund som läser ett
 * meddelande och ingen rättning: bara Undersöks och Stäng, utan krav på meddelande.
 * Besökaren kontaktas på adressen i ärendet, från Snajps inkorg.
 */
export function atgarderFor(status: Arendestatus, demoforfragan = false): Atgard[] {
  if (demoforfragan) {
    return ATGARDER.filter((x) => (x.id === "undersok" || x.id === "stang") && x.status !== status).map((x) => ({ ...x, kraverMeddelande: false }));
  }
  return ATGARDER.filter((x) => x.status !== status);
}

/**
 * Bara en https-adress: kunden loggar in i testversionen, och en länk som
 * går över http eller `javascript:` ska aldrig nå kundens ruta.
 */
export function arTestadress(varde: string): boolean {
  try {
    const url = new URL(varde.trim());
    return url.protocol === "https:";
  } catch {
    return false;
  }
}

export type Valideringsfel = "meddelandeKravs" | "adressKravs" | "adressOgiltig";

/** Varför bytet inte får skickas ännu, eller null när det får det. */
export function validera(x: Atgard, meddelande: string, adress: string): Valideringsfel | null {
  if (x.kraverMeddelande && !meddelande.trim()) return "meddelandeKravs";
  if (x.kraverAdress) {
    if (!adress.trim()) return "adressKravs";
    if (!arTestadress(adress)) return "adressOgiltig";
  }
  return null;
}

export type Statuskropp = {
  status: Arendestatus;
  meddelande_till_kund: string | null;
  testversion_url: string | null;
};

/**
 * Kroppen till `POST /api/admin/plattformsarenden/{id}/status`. Tomt
 * meddelande blir null, så att ett byte utan ord inte blir en tom
 * kundsynlig händelse. Adressen följer bara med "Redo att testa".
 */
export function statuskropp(x: Atgard, meddelande: string, adress: string): Statuskropp {
  const text = meddelande.trim();
  return {
    status: x.status,
    meddelande_till_kund: text ? text : null,
    testversion_url: x.kraverAdress ? adress.trim() : null
  };
}

/* ---------------------------------------------------------------- Bilden */

/**
 * Kundens bild hämtas ett ärende i taget, när admin ber om den, från
 * `GET /api/admin/plattformsarenden/{id}/bild`. Listan bär bara `har_bild`.
 */
export function bildadress(id: string): string {
  return `/api/admin/plattformsarenden/${encodeURIComponent(id)}/bild`;
}

/** Samma fyra format som inlämningen (lib/snajp/hjalp.ts) och backenden släpper igenom. */
const BILD = /^data:image\/(?:png|jpeg|webp|gif);base64,[A-Za-z0-9+/=]+$/;

/** Bilden ur svaret som data-URL, eller null när svaret inte bär en bild i ett tillåtet format. */
export function lasBild(kropp: unknown): string | null {
  if (!kropp || typeof kropp !== "object") return null;
  const bild = (kropp as { bild?: unknown }).bild;
  return typeof bild === "string" && BILD.test(bild) ? bild : null;
}

/** Ersätter ärendet med samma id; resten av listan står kvar. */
export function ersatt<T extends { id: string }>(arenden: readonly T[], nytt: T): T[] {
  return arenden.map((x) => (x.id === nytt.id ? nytt : x));
}
