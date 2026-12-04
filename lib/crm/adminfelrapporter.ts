/**
 * Felrapporterna, demoförfrågningarna och de eskalerade ärendena på Admin-översikten
 * (`/admin`, Fel och eskaleringar): det listorna räknar ut, utan gränssnitt, så att
 * `node --test` kan pröva det. Kör: node --test "lib/**\/*.test.ts"
 *
 * Beteendet är dagens (components/admin/Felrapporter.tsx och FelOchEskaleringar.tsx på
 * `/admin/kunder` i dagens app): samma lista (`GET /api/admin/plattformsarenden` genom
 * adminproxyn), samma lägen, filter och ordning (lib/admin/plattformsarenden.ts, som
 * importeras och inte kopieras), och samma lägesbyte
 * (`POST /api/admin/plattformsarenden/{id}/status`).
 *
 * Nytt här, för att mejlens länkar ska nå fram (snajp-support/app/notifications/
 * prioriterat_mejl.py): `?felrapport=<id>` öppnar rapporten på översikten, och
 * `?arende=<id>` leder till listan över eskalerade ärenden. Ett eskalerat ärende går
 * inte att öppna utan kunden: backenden har ingen adminväg som hämtar ett ärende
 * över alla kunder, bara antalet per kund (`GET /api/admin/tenants`, `escalated`).
 */
import { passarFilter, sorteraArenden, type Arendestatus, type Filter } from "../admin/plattformsarenden.ts";

/** Parametern i mejlet om en ny felrapport eller demoförfrågan: `/admin?felrapport=<id>`. */
export const FELRAPPORT_PARAM = "felrapport";

/** Parametern i mejlet om ett eskalerat ärende: `/admin/kunder?arende=<id>`. */
export const ARENDE_PARAM = "arende";

/** Ankarna på översikten som talen leder till. */
export const ANKARE = { felrapporter: "felrapporter", demo: "demoforfragningar", eskalerade: "eskalerade" } as const;

/** Så många rader står i varje lista innan "Visa alla". Kortet står bredvid frågerutan och ska inte bli en hel sida. */
export const VISA_FORST = 5;

type Arendedel = { id: string; status: Arendestatus; created_at: string; updated_at: string; demoforfragan?: boolean };

/**
 * Felrapporterna och demoförfrågningarna ligger i samma lista i backenden
 * (plattformsärenden), men är två saker: en demoförfrågan har ingen kund som läser ett
 * meddelande och räknas för sig (`demoforfragan`, snajp-support/app/demoforfragan.py).
 */
export function delaArenden<T extends { demoforfragan?: boolean }>(arenden: readonly T[]): { felrapporter: T[]; demo: T[] } {
  const felrapporter: T[] = [];
  const demo: T[] = [];
  for (const x of arenden) (x.demoforfragan === true ? demo : felrapporter).push(x);
  return { felrapporter, demo };
}

/**
 * Filtret som visar ett ärende som öppnats ur adressen. Står ärendet utanför det valda
 * filtret (en stängd rapport under Öppna) blir det Alla, så att raden går att se och
 * markeras där listan står.
 */
export function filterSomVisar(status: Arendestatus, filter: Filter): Filter {
  return passarFilter(status, filter) ? filter : "alla";
}

/**
 * De rader en lista visar: de första `VISA_FORST`, eller alla. Ett valt ärende (öppnat ur
 * adressen eller panelen) står alltid med, så att markeringen syns utan att man fäller ut.
 */
export function forstaRader<T extends { id: string }>(rader: readonly T[], alla: boolean, valdId: string | null, antal = VISA_FORST): T[] {
  if (alla || rader.length <= antal) return [...rader];
  const forsta = rader.slice(0, antal);
  if (!valdId || forsta.some((r) => r.id === valdId)) return forsta;
  const vald = rader.find((r) => r.id === valdId);
  return vald ? [...forsta, vald] : forsta;
}

/** Demoförfrågningarna: öppna först, senast ändrad överst (samma ordning som felrapporterna). */
export function ordnaDemo<T extends Arendedel>(demo: readonly T[]): T[] {
  return sorteraArenden(demo);
}

/** Det formuläret på /boka-demo lämnade, ur ärendets `hande` (demoforfragan.py:_hande). */
export type Demofalt = { namn: string | null; foretag: string | null; epost: string | null; tid: string | null };

const DEMORAD: Record<keyof Demofalt, string> = { namn: "Namn: ", foretag: "Företag: ", epost: "E-post: ", tid: "Tid som passar: " };

/**
 * Raderna backenden skriver överst i en demoförfrågan. Bara de första raderna läses, och
 * bara en rad som BÖRJAR med fältets namn: meddelandet är indraget två steg i backenden,
 * så att ingen rad i det kan se ut som ett fält. "(inte angivet)" blir null.
 */
export function demofalt(hande: string): Demofalt {
  const ut: Demofalt = { namn: null, foretag: null, epost: null, tid: null };
  const rader = hande.split("\n");
  for (const rad of rader.slice(0, 6)) {
    for (const nyckel of Object.keys(DEMORAD) as (keyof Demofalt)[]) {
      if (ut[nyckel] === null && rad.startsWith(DEMORAD[nyckel])) {
        const varde = rad.slice(DEMORAD[nyckel].length).trim();
        ut[nyckel] = varde && !/^\(.*\)$/.test(varde) ? varde : null;
      }
    }
  }
  return ut;
}

/** Prickens ton per läge: ockra när Snajp har nästa drag, blått när kunden har det, mossa när det är ute, mineral när det är stängt. */
export function lageston(status: Arendestatus): "ockra" | "bla" | "mossa" | "mineral" {
  if (status === "i_main") return "mossa";
  if (status === "stangd") return "mineral";
  if (status === "behover_mer" || status === "redo_att_testa") return "bla";
  return "ockra";
}

/** En kund med eskalerade ärenden: raden i listan Eskalerade ärenden. */
export type Eskaleradkund = { id: string; namn: string; slug: string | null; antal: number };

/**
 * Kunderna med eskalerade ärenden, flest först. Samma tal som Eskalerade ärenden i
 * kortet (summan över alla kunder, `escalated` per kund ur `GET /api/admin/tenants`),
 * så att listan och talet aldrig säger olika saker. Ingen kund räknas bort, som i dagens.
 */
export function eskaleradePerKund(tenants: readonly { id: string; name: string; slug: string | null; escalated?: number }[]): Eskaleradkund[] {
  return tenants
    .filter((t) => (t.escalated ?? 0) > 0)
    .map((t) => ({ id: t.id, namn: t.name, slug: t.slug, antal: t.escalated ?? 0 }))
    .sort((x, y) => y.antal - x.antal || x.namn.localeCompare(y.namn, "sv"));
}

/** Summan i listan, som ska vara talet i kortet. */
export function summaEskalerade(kunder: readonly Eskaleradkund[]): number {
  return kunder.reduce((s, k) => s + k.antal, 0);
}

/** Ärendets id ur mejlets länk, eller null. Ett id är aldrig längre än en uuid med marginal, och aldrig tomt. */
export function arendeUrAdress(varde: string | null | undefined): string | null {
  const ren = (varde ?? "").trim();
  return ren && ren.length <= 64 && /^[A-Za-z0-9-]+$/.test(ren) ? ren : null;
}
