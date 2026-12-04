/**
 * Senaste provet per rad för Kanaler och Integrationer (steg 5.4), det som sparas
 * i webbläsaren. Backenden sparar inte provets utfall, så Provutfall.tsx lägger
 * det i `localStorage` per arbetsyta, och det står kvar efter en omladdning.
 *
 * Det som sparas är BARA det fasta: lyckat eller inte, tiden och för en
 * integration statusklassen (2xx, 4xx …). Aldrig provets besked: för en
 * MCP-server bär backendens fel de första 300 tecknen av verktygets svar
 * (`mcp_klient.py`, "Verktyget svarade med ett fel: …"), en HTTP-förfrågans fel
 * kan bära svarsdata, och en kanals besked bär sidans eller arbetsytans namn och
 * numret ("Ansluten till … (+46 …)"). Allt det är kunddata ur kundens system, och
 * webbläsarens lagring delas av alla som använder datorn. Beskedet visas bara i
 * minnet medan sidan står öppen.
 *
 * Inga `@/`-importer, så att rotens testkörare kan läsa filen.
 */

/** Text på båda språken (samma form som `Localized` i lib/i18n.tsx). */
export type Text = { sv: string; en: string };

export type Statusklass = "2xx" | "3xx" | "4xx" | "5xx";

/** Det som sparas om ett prov. */
export type Sparatprov = { ok: boolean; tid: string; klass?: Statusklass };

/** Ett provs utfall i minnet. `text` är provets eget besked och sparas aldrig. */
export type Provutfall = Sparatprov & { text?: Text | null };

/** Minsta delen av `Storage` som behövs, så att testerna kan ge en egen. */
export type Lagring = Pick<Storage, "getItem" | "setItem">;

const KLASSER: readonly Statusklass[] = ["2xx", "3xx", "4xx", "5xx"];

/** Statuskodens klass, eller ingenting för en kod utanför 200 till 599. */
export function statusklass(status: number | null | undefined): Statusklass | undefined {
  if (typeof status !== "number" || !Number.isFinite(status) || status < 200 || status > 599) return undefined;
  return `${Math.floor(status / 100)}xx` as Statusklass;
}

/** Bara de fasta fälten, prövade: allt annat (texten, okända fält) lämnas kvar utanför. */
export function sparbart(p: { ok?: unknown; tid?: unknown; klass?: unknown }): Sparatprov | null {
  if (typeof p.ok !== "boolean" || typeof p.tid !== "string" || Number.isNaN(Date.parse(p.tid))) return null;
  const ut: Sparatprov = { ok: p.ok, tid: p.tid };
  if (typeof p.klass === "string" && (KLASSER as readonly string[]).includes(p.klass)) ut.klass = p.klass as Statusklass;
  return ut;
}

/** Den fasta meningen om ett sparat prov. */
export function fastText(p: Sparatprov): Text {
  if (p.ok) return p.klass ? { sv: `Provet lyckades, svar ${p.klass}.`, en: `The test worked, response ${p.klass}.` } : { sv: "Provet lyckades.", en: "The test worked." };
  return p.klass ? { sv: `Provet föll, svar ${p.klass}.`, en: `The test failed, response ${p.klass}.` } : { sv: "Provet föll.", en: "The test failed." };
}

/**
 * De sparade proven under `nyckel`. En äldre post som bar provets besked läses
 * utan det, och `skrivProv`/`behallProv` skriver tillbaka den utan det.
 */
export function lasProv(lagring: Lagring | null, nyckel: string): Record<string, Sparatprov> {
  try {
    const ra = lagring?.getItem(nyckel);
    const v = ra ? (JSON.parse(ra) as unknown) : null;
    if (!v || typeof v !== "object" || Array.isArray(v)) return {};
    const ut: Record<string, Sparatprov> = {};
    for (const [id, p] of Object.entries(v as Record<string, unknown>)) {
      const s = p && typeof p === "object" ? sparbart(p as Record<string, unknown>) : null;
      if (s) ut[id] = s;
    }
    return ut;
  } catch {
    return {};
  }
}

function skriv(lagring: Lagring | null, nyckel: string, prov: Record<string, Sparatprov>) {
  try {
    lagring?.setItem(nyckel, JSON.stringify(prov));
  } catch {
    // Utan lagring står utfallet kvar tills sidan laddas om.
  }
}

/** Sparar ett prov för raden `id`: bara de fasta fälten. */
export function skrivProv(lagring: Lagring | null, nyckel: string, id: string, prov: Provutfall): void {
  const s = sparbart(prov);
  if (!s) return;
  skriv(lagring, nyckel, { ...lasProv(lagring, nyckel), [id]: s });
}

/** Glömmer raden `id`. */
export function glomProv(lagring: Lagring | null, nyckel: string, id: string): void {
  const sparat = lasProv(lagring, nyckel);
  if (!(id in sparat)) return;
  delete sparat[id];
  skriv(lagring, nyckel, sparat);
}

/** Behåller bara proven för raderna som finns i listan, och skriver om lagringen utan äldre besked. Ger det som står kvar. */
export function behallProv(lagring: Lagring | null, nyckel: string, ids: readonly string[]): Record<string, Sparatprov> {
  const kvar = Object.fromEntries(Object.entries(lasProv(lagring, nyckel)).filter(([id]) => ids.includes(id)));
  let ra: string | null = null;
  try {
    ra = lagring?.getItem(nyckel) ?? null;
  } catch {
    ra = null;
  }
  if (ra != null && ra !== JSON.stringify(kvar)) skriv(lagring, nyckel, kvar);
  return kvar;
}
