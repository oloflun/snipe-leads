import { excelDatum } from "./importfil.ts";

/**
 * Listimportens värdetolkning: en cell ur kundens fil blir ett värde som går
 * att använda, eller en anmärkning som säger varför det inte gick. Ett värde
 * som inte håller sparas aldrig halvt: fältet lämnas tomt och raden visas i
 * granskningen, så att en felskriven adress inte blir ett utskick som studsar.
 */

export type Anmarkningskod =
  /** Ingen giltig e-postadress i cellen. */
  | "epost"
  /** Inget telefonnummer (7–15 siffror) i cellen. */
  | "telefon"
  /** Tio siffror vars kontrollsiffra inte stämmer, eller inget org.nr alls. */
  | "orgnr"
  /** Ett personnummer (enskild firma). Sparas inte. */
  | "personnummer"
  /** Ingen webbadress (en e-postadress, en profil i sociala medier). */
  | "webb"
  /** Gick inte att läsa som datum. */
  | "datum"
  /** Excel har gjort om talet till 5,56E+09; siffrorna är borta. */
  | "excel";

export type Tolkat = { varde?: string; fel?: Anmarkningskod };

/**
 * Det folk skriver när uppgiften saknas. Räknas som tomt, inte som fel. Också
 * det program skriver: Excels felvärden (#SAKNAS!, #N/A, #REF!) i en cell vars
 * formel inte gick att räkna, och `nan` och `undefined` ur ett skript. Utan dem
 * kunde ett bolag heta `#SAKNAS!`. Samma lista som API:t
 * (snajp-support/app/crm/adaptrar.py: _PLATSHALLARE), utom `x`, som är ett
 * kryss i API:ts ja/nej-fält.
 */
export const TOMT =
  /^(-+|–|—|\?+|n\/?a|null|none|nil|nan|undefined|saknas|ingen|inget|okänd|okant|unknown|ej angivet|ej angiven|x|\(tom\)|\(blank\)|#n\/a|#saknas!?|#värdefel!|#value!|#ref!|#referens!|#namn\?|#name\?|#div\/0!|#division\/0!)$/i;
const VETENSKAPLIG = /^\d[.,]\d+e\+?\d+$/i;
/**
 * En kod som ett kalkylblad eller ett skript gjort till ett tal: `5560360793.0`
 * är `5560360793`. Utan det här blev nollan en siffra i numret, och
 * `701740605.0` sparades som telefonnumret 7017406050.
 */
const utanDecimalnolla = (v: string) => v.replace(/^(\d+)[.,]0+$/, "$1");

function ren(ra: string): string {
  const v = (ra ?? "").trim();
  return TOMT.test(v) ? "" : v;
}

/** Kontrollsiffran i org.nr och personnummer (modulus 10 över tio siffror). */
function luhn(siffror: string): boolean {
  let summa = 0;
  for (let i = 0; i < siffror.length; i++) {
    let n = Number(siffror[i]);
    if (i % 2 === 0) {
      n *= 2;
      if (n > 9) n -= 9;
    }
    summa += n;
  }
  return summa % 10 === 0;
}

/**
 * Svenskt org.nr som NNNNNN-NNNN. Sekelprefix (16…) och momsnummer (SE…01)
 * skalas av. Ett personnummer (tredje siffran 0 eller 1: enskild firma)
 * sparas inte, och inte heller tio siffror med fel kontrollsiffra: org.nr
 * avgör vilka bolag som är samma, så ett felskrivet nummer pekar ut fel bolag.
 * Åtta och nio siffror är utländska nummer (CVR, Y-tunnus, norskt org.nr)
 * och står kvar som de skrevs.
 */
export function tolkaOrgnr(ra: string): Tolkat {
  const v = utanDecimalnolla(ren(ra));
  if (!v) return {};
  if (VETENSKAPLIG.test(v)) return { fel: "excel" };
  let s = v.replace(/\D/g, "");
  if (/^se/i.test(v) && s.length === 12 && s.endsWith("01")) s = s.slice(0, 10);
  else if (s.length === 12 && /^(16|18|19|20)/.test(s)) s = s.slice(2);
  if (s.length === 8 || s.length === 9) return { varde: v.slice(0, 20) };
  if (s.length !== 10) return { fel: "orgnr" };
  if (s[2] < "2") return { fel: "personnummer" };
  if (!luhn(s)) return { fel: "orgnr" };
  return { varde: `${s.slice(0, 6)}-${s.slice(6)}` };
}

const EPOST = /^[^\s@<>()[\],;:"']+@[^\s@<>()[\],;:"']+\.[a-z0-9-]{2,}$/i;
/** Adresser ingen läser. Samma tanke som discovery._EJ_SALJADRESS. */
const ROBOT = /^(no-?reply|do-?not-?reply|mailer-daemon|postmaster|bounce[s]?)@/i;

/** Första giltiga adressen i cellen: "Eva Ek <eva@x.se>", "a@x.se; b@x.se". */
export function tolkaEpost(ra: string): Tolkat {
  const v = ren(ra);
  if (!v) return {};
  const traff = v
    .replace(/mailto:/gi, "")
    .split(/[\s,;<>()"'[\]|]+/)
    .map((d) => d.replace(/\.+$/, ""))
    .find((d) => EPOST.test(d) && !ROBOT.test(d));
  return traff ? { varde: traff } : { fel: "epost" };
}

/**
 * Första telefonnumret i cellen, utan etiketter ("mobil:", "(växel)").
 * Excel tappar nollan i ett mobilnummer (701740605): den läggs tillbaka.
 * 0046 och 46 framför ett svenskt nummer blir +46.
 */
export function tolkaTelefon(ra: string): Tolkat {
  let v = utanDecimalnolla(ren(ra).replace(/^'+/, ""));
  if (!v) return {};
  if (VETENSKAPLIG.test(v)) return { fel: "excel" };
  v = v.split(/\s*(?:[;,|\n]|\s\/\s|\/(?=\s*[+0])|\boch\b|\beller\b|\bor\b)\s*/)[0];
  // Anknytningen hör inte till numret: "08-123 45 67 ext. 12" sparades förut som
  // 08-123 45 67 12, ett annat nummer. Samma regel som API:t (falt.py: telefon).
  v = v.split(/\b(?:ankn\w*|anknytning|ext\w*|x)\b\.?\s*\d+/i)[0];
  v = v
    .replace(/\(0\)/, "")
    .replace(/[^\d+()\s-]/g, "")
    .replace(/\(\s*\)/g, "")
    .replace(/\s+/g, " ")
    .replace(/^[\s()-]+|[\s(-]+$/g, "");
  // "(08) 123 45 67" tappade sin första parentes ovan: den som blev kvar ensam hör inte till numret.
  if ((v.match(/\(/g) ?? []).length !== (v.match(/\)/g) ?? []).length) v = v.replace(/[()]/g, "").replace(/\s+/g, " ").trim();
  const plus = v.startsWith("+");
  const d = v.replace(/\D/g, "");
  if (d.length < 7 || d.length > 15) return { fel: "telefon" };
  if (!plus && d.startsWith("00")) return { varde: `+${d.slice(2)}` };
  if (!plus && d.startsWith("46") && d.length >= 10 && d[2] !== "0") return { varde: `+${d}` };
  if (!plus && d.length === 9 && d[0] === "7") return { varde: `0${d}` };
  return { varde: plus ? `+${v.slice(1).trim()}` : v };
}

const SOCIALA = /(^|\.)(linkedin|facebook|instagram|twitter|x|youtube|tiktok)\.com$/;

/** Värdnamnet utan schema, www och sökväg: "https://www.Bygg.se/om" → "bygg.se". */
export function tolkaWebb(ra: string): Tolkat {
  const v = ren(ra).split(/[\s,;|]+/)[0];
  if (!v) return {};
  if (v.includes("@")) return { fel: "webb" };
  const vard = v
    .replace(/^[a-z][a-z0-9+.-]*:\/\//i, "")
    .replace(/^www\./i, "")
    .split(/[/?#]/)[0]
    .replace(/:\d+$/, "")
    .replace(/\.$/, "")
    .toLowerCase();
  if (!/^[\p{L}\d-]+(\.[\p{L}\d-]+)+$/u.test(vard) || SOCIALA.test(vard)) return { fel: "webb" };
  return { varde: vard };
}

// --------------------------------------------------------------------- datum

/** Dag före månad (svenskt, europeiskt) eller månad före dag (amerikanskt). */
export type Datumordning = "dm" | "md";

const MANADER: Record<string, number> = {};
[
  ["jan", "januari", "january"],
  ["feb", "februari", "february"],
  ["mar", "mars", "march"],
  ["apr", "april"],
  ["maj", "may"],
  ["jun", "juni", "june"],
  ["jul", "juli", "july"],
  ["aug", "augusti", "august"],
  ["sep", "sept", "september"],
  ["okt", "oct", "oktober", "october"],
  ["nov", "november"],
  ["dec", "december"]
].forEach((namn, i) => namn.forEach((n) => (MANADER[n] = i + 1)));

const tva = (n: number) => String(n).padStart(2, "0");
const STOCKHOLMSDAG = new Intl.DateTimeFormat("sv-SE", { timeZone: "Europe/Stockholm", year: "numeric", month: "2-digit", day: "2-digit" });
const sistaDag = (y: number, m: number) => new Date(Date.UTC(y, m, 0)).getUTCDate();

/**
 * Ett tvåsiffrigt år: högst tjugo år framåt är detta sekel, annars det förra.
 * `27` är 2027 och `98` är 1998. Förut blev `31/3/98` den 31 mars 2098, ett
 * avtal som löper ut om sjuttio år. Samma regel som API:t
 * (snajp-support/app/crm/falt.py: _fyrsiffrigt).
 */
const fyrsiffrigt = (y: number) => (y <= (new Date().getFullYear() % 100) + 20 ? 2000 + y : 1900 + y);

function iso(y: number, m: number, d: number): string | null {
  const ar = y < 100 ? fyrsiffrigt(y) : y;
  if (ar < 1990 || ar > 2100 || m < 1 || m > 12 || d < 1 || d > sistaDag(ar, m)) return null;
  return `${ar}-${tva(m)}-${tva(d)}`;
}

/** Dagen i Sverige för en tidpunkt, som ÅÅÅÅ-MM-DD, eller null utanför åren importen tar. */
function stockholmsdag(tid: Date): string | null {
  const [y, m, d] = STOCKHOLMSDAG.format(tid).split("-").map(Number);
  return iso(y, m, d);
}

/** En månad utan dag ("2027-03", "mars 2027") är månadens sista dag: ett avtal
 *  som löper ut i mars gäller månaden ut. */
const manadsslut = (y: number, m: number) => (m >= 1 && m <= 12 ? iso(y, m, sistaDag(y, m)) : null);

/**
 * Datumet som ÅÅÅÅ-MM-DD. Läser ISO, 31/3/2027, 31.03.2027, 3/31/2027 (se
 * `ordning`), "31 mars 2027", "March 31, 2027", "31-Mar-27", månad utan dag
 * och Excels löpnummer. Klockslag efter datumet ignoreras.
 */
export function tolkaDatum(ra: string, ordning: Datumordning = "dm"): Tolkat {
  const v = ren(ra).toLowerCase();
  if (!v) return {};
  const ok = (d: string | null): Tolkat => (d ? { varde: d } : { fel: "datum" });
  let m: RegExpExecArray | null;

  // En tidpunkt i UTC är dagen i Sverige: ett svenskt system som skriver midnatt
  // som UTC ger 2026-12-31T23:00:00Z för den 1 januari. Samma regel som API:t
  // (snajp-support/app/crm/falt.py: _lokal_dag).
  // Också med blanksteg i stället för T, som databaser skriver (2026-12-31 23:00:00Z).
  if (/^\d{4}-\d{2}-\d{2}[t\s]\d{2}:\d{2}(:\d{2}(\.\d+)?)?(z|[+-]00:?00)$/.test(v)) {
    const tid = new Date(v.replace(/\s/, "t").replace(/([+-]00:?00)$/, "z").toUpperCase());
    if (!Number.isNaN(tid.getTime())) return ok(stockholmsdag(tid));
  }
  // Epoktid som text: tio siffror är sekunder, tretton millisekunder.
  if (/^\d{10,13}$/.test(v)) {
    const tid = new Date(+v > 1e11 ? +v : +v * 1000);
    return ok(Number.isNaN(tid.getTime()) ? null : stockholmsdag(tid));
  }
  if ((m = /^(\d{4})[-/.](\d{1,2})[-/.](\d{1,2})(?:[t\s].*)?$/.exec(v))) return ok(iso(+m[1], +m[2], +m[3]));
  if ((m = /^(\d{4})(\d{2})(\d{2})$/.exec(v))) return ok(iso(+m[1], +m[2], +m[3]));
  if ((m = /^(\d{4})[-/](\d{1,2})$/.exec(v))) return ok(manadsslut(+m[1], +m[2]));
  if ((m = /^(\d{1,2})[-/](\d{4})$/.exec(v))) return ok(manadsslut(+m[2], +m[1]));
  if ((m = /^(\d{1,2})[-/.\s](\d{1,2})[-/.\s](\d{4}|\d{2})(?:\s.*)?$/.exec(v))) {
    const [a, b, y] = [+m[1], +m[2], +m[3]];
    // Går datumet inte i den valda ordningen (månad 31) gäller den andra.
    return ok(ordning === "dm" ? (iso(y, b, a) ?? iso(y, a, b)) : (iso(y, a, b) ?? iso(y, b, a)));
  }
  if ((m = /^(\d{1,2})[.\s-]+([a-zåäö]+)[.,\s-]+(\d{4}|\d{2})$/.exec(v))) return ok(iso(+m[3], MANADER[m[2]] ?? 0, +m[1]));
  if ((m = /^([a-zåäö]+)\.?\s+(\d{1,2})(?:st|nd|rd|th)?,?\s+(\d{4})$/.exec(v))) return ok(iso(+m[3], MANADER[m[1]] ?? 0, +m[2]));
  if ((m = /^([a-zåäö]+)\.?[\s-]+(\d{4})$/.exec(v))) return ok(manadsslut(+m[2], MANADER[m[1]] ?? 0));
  // Excels löpnummer, också med den decimalnolla ett kalkylblad eller ett skript lägger till (45322.0).
  if ((m = /^(\d{5})(?:[.,]0+)?$/.exec(v)) && +m[1] >= 20000 && +m[1] <= 80000) {
    const [y, manad, d] = excelDatum(+m[1]).split("-").map(Number);
    return ok(iso(y, manad, d));
  }
  return { fel: "datum" };
}

/**
 * Kolumnens datumordning: ett första tal över 12 betyder dag först, ett andra
 * tal över 12 månad först. Säger inget värde något gäller dag först, som i
 * svenska filer.
 */
export function datumordning(varden: string[]): Datumordning {
  for (const v of varden) {
    const m = /^\s*(\d{1,2})[-/.\s](\d{1,2})[-/.\s]\d{2,4}/.exec(v ?? "");
    if (!m) continue;
    if (+m[1] > 12) return "dm";
    if (+m[2] > 12) return "md";
  }
  return "dm";
}
