/**
 * Följningen av Gör till lead (P8): jobbens läge läses med fast intervall tills
 * vart och ett är klart, fallit eller försvunnit, oberoende av om läget ändrats
 * sedan förra varvet (granskningen av gränssnitten 2026-12-06, M1).
 *
 * Före rättningen var följningen en enda timeout i en effekt som bara startades
 * om när ett läge ändrades: ett jobb som stod kvar i `queued` eller `processing`
 * mellan två varv följdes inte längre, och raden stod på "väntar på sin tur" för
 * alltid. Ett nätfel avbryter inte följningen: nästa varv väntar längre
 * (backoff), och följningen fortsätter tills inget jobb är kvar att följa.
 *
 * Ren logik utan React och utan nät: `las` och `timer` sätts av anroparen, så att
 * följningen kan provas med en påhittad klocka (leadfoljning.test.ts).
 */

/** Ett jobb som följs: prospektet, jobbet och läget raden visar nu. */
export type Foljt = { pid: string; jobb: string; status: string | null };

export type Timer = {
  setTimeout: (fn: () => void, ms: number) => unknown;
  clearTimeout: (id: unknown) => void;
};

/** Lägena där jobbet fortfarande följs; allt annat (completed, failed, borta, redan) är ett slut. */
const PAGAR: ReadonlySet<string | null> = new Set([null, "queued", "processing"]);

export const foljsFortfarande = (status: string | null | undefined): boolean => PAGAR.has(status ?? null);

/** Intervallet: tätt de första varven (ett jobb köas på någon sekund), sedan var annan sekund. */
export const intervall = (varv: number): number => (varv < 5 ? 800 : 2000);

/** Väntan efter `fel` varv i rad som föll: 2, 4, 8, 16 och sedan högst 30 sekunder. */
export const backoff = (fel: number): number => Math.min(2000 * 2 ** Math.max(0, fel - 1), 30_000);

/**
 * Startar följningen. `aktuella` läses vid varje varv (de jobb som ska följas just
 * då); `andrad` anropas när ett jobbs läge ändrats, med `"borta"` när jobbet inte
 * finns längre (`las` gav null, 404). Följningen slutar av sig själv när
 * `aktuella` är tom, och när den returnerade funktionen anropas.
 */
export function startaLeadfoljning(opt: {
  las: (jobb: string) => Promise<{ status: string | null } | null>;
  aktuella: () => Foljt[];
  andrad: (pid: string, status: string) => void;
  timer?: Timer;
}): () => void {
  const timer: Timer = opt.timer ?? { setTimeout: (fn, ms) => globalThis.setTimeout(fn, ms), clearTimeout: (id) => globalThis.clearTimeout(id as ReturnType<typeof setTimeout>) };
  let stoppad = false;
  let varv = 0;
  let felIRad = 0;
  let id: unknown = null;

  const schemalagg = () => {
    if (stoppad) return;
    id = timer.setTimeout(() => void kor(), felIRad ? backoff(felIRad) : intervall(varv));
  };

  async function kor() {
    if (stoppad) return;
    const foljs = opt.aktuella().filter((f) => f.jobb && foljsFortfarande(f.status));
    if (!foljs.length) return;
    let foll = false;
    for (const f of foljs) {
      if (stoppad) return;
      try {
        const j = await opt.las(f.jobb);
        if (stoppad) return;
        const status = j ? (j.status ?? null) : "borta";
        if (status !== f.status && status != null) opt.andrad(f.pid, status);
      } catch {
        foll = true;
      }
    }
    varv += 1;
    felIRad = foll ? felIRad + 1 : 0;
    // Bara när något fortfarande ska följas: ett varv där sista jobbet blev klart schemalägger inget.
    if (opt.aktuella().some((f) => f.jobb && foljsFortfarande(f.status))) schemalagg();
  }

  schemalagg();
  return () => {
    stoppad = true;
    if (id != null) timer.clearTimeout(id);
  };
}

// ---- Minnet i webbläsaren -------------------------------------------------------------------------

/**
 * Ett bolag som blir lead, i localStorage (alla flikar ser det), så att förloppet
 * står kvar på raden efter en omladdning. Jobbet lever en timme hos backenden;
 * efter det säger raden att förloppet inte går att följa här. Posten tas bort när
 * någon stänger den, och efter ett dygn.
 *
 * Nyckeln bär ägaren (granskningen S1): den inloggades identitet (kund, användare
 * och vy, lib/snajp/tenant.ts:snajpIdentitet), eller `pahittad` i förhandsvisningen
 * och den publika demon. Utan ägare minns sidan ingenting: en annan kund eller en
 * annan användare i samma webbläsare ser aldrig någon annans bolag. Att minnet
 * inte följer med till en annan enhet är en fråga till Anton (docs/plan-buddy/p8.md).
 */
export type Leadminne = { jobb: string | null; namn: string; startad: string; status?: string | null };

/** Den gamla nyckeln utan ägare (före granskningen); poster under den tas bort vid läsning. */
const LEADMINNE = "snajp:crm:gortilllead:";
const LEADMINNE_V2 = `${LEADMINNE}v2:`;
/** Hur länge en post står kvar utan att någon stängt den. */
export const LEADMINNE_MS = 24 * 3600_000;

type Lagring = Pick<Storage, "length" | "key" | "getItem" | "setItem" | "removeItem">;

function lagringen(): Lagring | null {
  try {
    return typeof window === "undefined" ? null : window.localStorage;
  } catch {
    return null;
  }
}

/** Minnets ägare: `pahittad` på en påhittad yta, annars den inloggades identitet, annars ingen. */
export function leadminnesAgare(identitet: string | null | undefined, pahittadYta: boolean): string | null {
  if (pahittadYta) return "pahittad";
  return identitet ? identitet : null;
}

export function lasLeadminnen(agare: string | null, lagring: Lagring | null = lagringen(), nu: number = Date.now()): Record<string, Leadminne> {
  const ut: Record<string, Leadminne> = {};
  if (!lagring) return ut;
  try {
    const egen = agare ? `${LEADMINNE_V2}${agare}:` : null;
    const bort: string[] = [];
    for (let i = 0; i < lagring.length; i += 1) {
      const nyckel = lagring.key(i);
      if (!nyckel?.startsWith(LEADMINNE)) continue;
      if (!nyckel.startsWith(LEADMINNE_V2)) {
        bort.push(nyckel);
        continue;
      }
      if (!egen || !nyckel.startsWith(egen)) continue;
      const varde = JSON.parse(lagring.getItem(nyckel) ?? "null") as Leadminne | null;
      if (!varde || typeof varde !== "object" || !(nu - Date.parse(varde.startad) <= LEADMINNE_MS)) {
        bort.push(nyckel);
        continue;
      }
      ut[nyckel.slice(egen.length)] = varde;
    }
    for (const nyckel of bort) lagring.removeItem(nyckel);
  } catch {
    // Blockerad eller trasig lagring: inget minne.
  }
  return ut;
}

export function skrivLeadminne(agare: string | null, prospektId: string, minne: Leadminne | null, lagring: Lagring | null = lagringen()) {
  if (!agare || !lagring) return;
  try {
    const nyckel = `${LEADMINNE_V2}${agare}:${prospektId}`;
    if (minne) lagring.setItem(nyckel, JSON.stringify(minne));
    else lagring.removeItem(nyckel);
  } catch {
    // Blockerad lagring: förloppet syns ändå i den här fliken.
  }
}
