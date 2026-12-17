/**
 * Överlämningskortet i adminens Felrapporter (planen 2026-12-13, uppgift 2.9): det panelen
 * räknar ut, utan gränssnitt, så att `node --test` kan pröva det.
 * Kör: node --test lib/crm/overlamning.test.ts
 *
 * Kortet kommer ur backenden (`overlamning` på ärendet i `GET /api/admin/plattformsarenden`,
 * snajp-support/app/ka/overlamning.py) och står därför kvar efter en omladdning. Där är allt
 * koder; här blir varje nästa steg en klickväg. Klickvägen läses ur navigationens register
 * (lib/crm/vyregister.ts, som lib/crm/navigering.ts klär på) och ur panelens egna ord
 * (lib/admin/sprak.ts), aldrig ur minnet: byter en post eller en knapp namn byts vägen med.
 * Orden för stegen, frågorna och reglerna står i lib/admin/sprak.ts (`frOv…`).
 */
import { ADMIN } from "../admin/sprak.ts";
import type { Localized } from "../i18n.tsx";
import { KORTET_FEL } from "./adminfelrapporter.ts";
import { ADMINOVERSIKT, KATEGORIDATA, NAVDATA } from "./vyregister.ts";

/** Stegen en människa kan ta (snajp-support/app/ka/overlamning.py: STEG). */
export const OV_STEG = [
  "ta_rattningen",
  "los_konflikten",
  "fraga_kunden",
  "las_kundens_svar",
  "svara_kunden",
  "valj_spar",
  "las_sjalv",
  "miljon",
  "data",
  "beslut",
  "systemarendet"
] as const;
export type OvSteg = (typeof OV_STEG)[number];

/** Frågorna till Anton (overlamning.py: FRAGOR). */
export const OV_FRAGOR = ["fraga_miljo", "fraga_data", "fraga_beslut"] as const;
/** Kravets grund (overlamning.py: GRUNDER). */
export const OV_GRUNDER = ["lag", "snajps_val", "lag_och_snajps_val"] as const;
/** Kraven bakom en spärr som kortet bedömer (overlamning.py: REGLER, beredskap.py: SPARR_KRAV). */
export const OV_KRAV = ["foretagsnamn", "fot", "policylank", "mejlval", "avsandare", "svarsvag", "testlage"] as const;

/** Kortet så som backenden skickar det. Bara koder, tal, sant eller falskt och granskarens egen bild. */
export type Overlamning = {
  varv: number;
  skal: string | null;
  steg: string;
  fraga: string | null;
  rapport: {
    utfall: "rapport" | "overlamning";
    skal: string | null;
    bilder: string[];
    konsolfel: number;
    sidfel: number;
    created_at: string | null;
    kategori: string | null;
    slag: string | null;
    visshet: string | null;
    stammer_med_kunden: string | null;
    besked_utan_nasta_steg: boolean | null;
    ror: string[];
    granskaren_sag: string | null;
  } | null;
  rapport_kunde_inte_lasas: boolean;
  bedomning: {
    spar: string[];
    skal: string | null;
    manniska: boolean;
    arende_till_snajp: boolean;
    arendeslag: string | null;
    las_forst: string[];
    delas_av: number;
    systemarende: string | null;
    lage: Record<string, unknown>;
  } | null;
  provat: {
    varv: number;
    kodningar: number;
    grind: "godkand" | "fallen" | null;
    granskare: "ja" | "nej" | null;
    granskarens_skal: string[];
    granskarvarv: number;
    bilder: number;
    hos_kunden: number;
    granskning: "rapport" | "overlamning" | null;
  };
  lagen: { byggt_i_development: boolean; slappt_i_main: boolean; sett_i_kundens_vy: boolean };
  regler: { krav: string; grund: string }[];
  systemarende: string | null;
  /** Kontrollen i main (uppgift 8.2b): vilka villkor som höll. Null utan kontroll; saknas i äldre svar. */
  kontroll_main?: OvKontrollMain | null;
};

/** Kontrollens villkor i den ordning kortet visar dem (snajp-support/app/ka/kontroll_main.py: VILLKOR). */
export const OV_MAIN_VILLKOR = ["driftsatt", "sett", "las", "andra_kunder", "svaret", "kunskapen"] as const;
export type OvMainVillkor = (typeof OV_MAIN_VILLKOR)[number];
/** Kontrollens utfall på kortet: varje villkor sant eller falskt, hur många kunder som delar läget, och utfallet. */
export type OvKontrollMain = Record<OvMainVillkor, boolean> & { delas_av: number; utfall: "ja" | "nej" };

/** Kontrollen i main på kortet, eller null när den saknas eller har fel form (ett äldre svar ritar ingen). */
export function kontrollenIMain(kort: Pick<Overlamning, "kontroll_main"> | null | undefined): OvKontrollMain | null {
  const k = kort?.kontroll_main;
  if (!k || typeof k !== "object" || (k.utfall !== "ja" && k.utfall !== "nej")) return null;
  if (!OV_MAIN_VILLKOR.every((v) => typeof k[v] === "boolean")) return null;
  return { ...k, delas_av: Number.isInteger(k.delas_av) && k.delas_av >= 0 ? k.delas_av : 0 };
}

/** Är svaret ett kort? Ett äldre svar utan fältet, eller ett i fel form, ritar inget kort. */
export function arOverlamning(x: unknown): x is Overlamning {
  if (!x || typeof x !== "object") return false;
  const k = x as Record<string, unknown>;
  return (
    typeof k.steg === "string" &&
    typeof k.varv === "number" &&
    !!k.provat &&
    typeof k.provat === "object" &&
    !!k.lagen &&
    typeof k.lagen === "object" &&
    Array.isArray(k.regler)
  );
}

/**
 * En del av klickvägen. `post` är en post i navigationens register: dess kategori (om den har
 * en) och dess namn i sidofältet. `admin` är ett av panelens egna ord. `arende`, `kund` och
 * `systemarende` är värden ur ärendet.
 */
export type Vagdel =
  | { post: string }
  | { kort: "fel" }
  | { admin: string }
  | { arende: true }
  | { kund: true }
  | { systemarende: true };

/** Vägen till ärendet i Felrapporter, från sidofältet: Översikt › Fel och eskaleringar › Felrapporter › ärendet. */
const TILL_ARENDET: Vagdel[] = [{ post: ADMINOVERSIKT }, { kort: "fel" }, { admin: "frRubrik" }, { arende: true }];
/** Vägen till kunden, från sidofältet: Plattform › Kunder › kunden. */
const TILL_KUNDEN: Vagdel[] = [{ post: "admin/kunder" }, { kund: true }];

/** Klickvägen för varje steg. Varje steg i backenden har en (overlamning.test.ts prövar det). */
export const KLICKVAGAR: Record<OvSteg, Vagdel[]> = {
  ta_rattningen: [...TILL_ARENDET, { admin: "frBytLage" }, { admin: "frAtgard_rattning" }],
  los_konflikten: [...TILL_ARENDET, { admin: "frBytLage" }, { admin: "frAtgard_rattning" }],
  fraga_kunden: [...TILL_ARENDET, { admin: "frBytLage" }, { admin: "frAtgard_fraga" }],
  las_kundens_svar: [...TILL_ARENDET, { admin: "frHandelser" }],
  svara_kunden: [...TILL_ARENDET, { admin: "frBytLage" }, { admin: "frAtgard_stang" }],
  valj_spar: [...TILL_ARENDET, { admin: "frBytLage" }],
  las_sjalv: [...TILL_ARENDET, { admin: "frBytLage" }, { admin: "frAtgard_undersok" }],
  miljon: TILL_KUNDEN,
  data: TILL_KUNDEN,
  beslut: [...TILL_ARENDET, { admin: "frBytLage" }],
  systemarendet: [{ post: ADMINOVERSIKT }, { kort: "fel" }, { admin: "frRubrik" }, { systemarende: true }]
};

const ordagrant = (s: string): Localized => ({ sv: s, en: s });

/** Ett steg kortet inte känner: samma väg som när spåret ska väljas, aldrig en gissning. */
const OKAND_VAG: Vagdel[] = KLICKVAGAR.valj_spar;

/**
 * Klickvägen för ett steg, del för del på båda språken, med ärendets nummer, kundens
 * arbetsyta och systemärendets nummer insatta. Ett värde som saknas står som ett streck.
 */
export function klickvag(steg: string, varden: { nummer: string; slug: string; systemarende: string | null }): Localized[] {
  const vag = (KLICKVAGAR as Record<string, Vagdel[]>)[steg] ?? OKAND_VAG;
  const ut: Localized[] = [];
  for (const del of vag) {
    if ("post" in del) {
      const post = NAVDATA.find((p) => p.nyckel === del.post);
      if (!post) throw new Error(`Klickvägen pekar på en post som inte finns: ${del.post}`);
      const kategori = post.kategori ? KATEGORIDATA.find((k) => k.nyckel === post.kategori) : undefined;
      if (kategori) ut.push(kategori.namn);
      ut.push(post.kortnamn ?? post.namn);
    } else if ("kort" in del) {
      ut.push(KORTET_FEL);
    } else if ("admin" in del) {
      const ord = ADMIN[del.admin];
      if (!ord) throw new Error(`Klickvägen pekar på ett ord som inte finns: ${del.admin}`);
      ut.push(ord);
    } else if ("arende" in del) {
      ut.push(ordagrant(varden.nummer || "–"));
    } else if ("kund" in del) {
      ut.push(ordagrant(varden.slug || "–"));
    } else {
      ut.push(ordagrant(varden.systemarende || "–"));
    }
  }
  return ut;
}

/** De tre lägena i den ordning de nås: byggt i development, släppt i main, sett i kundens vy. */
export const OV_LAGEN = ["byggt_i_development", "slappt_i_main", "sett_i_kundens_vy"] as const;
