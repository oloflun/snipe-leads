/**
 * Den skyddade uteslutningslistan (migration 200): bolagets nycklar och
 * kontrollsummor, räknade i webbläsaren.
 *
 * Reglerna är serverns (`snajp-support/app/leads/upptagna.py`: `nyckel`,
 * `orgnr_nyckel`, `_vard`, `summanycklar`, `radsummor`), och båda sidor prövas
 * mot samma vektorer (`tests/fixtures/uteslutning_vektorer.json`). En ändring
 * här utan samma ändring där gör att Iris inte känner igen kundens kunder.
 *
 * Ingenting annat än summorna lämnar `summor`: varken namn, organisationsnummer
 * eller domän skickas till servern för en skyddad lista.
 */

const BOLAGSFORMER = new Set([
  "ab", "aktiebolag", "aktiebolaget", "publ", "hb", "handelsbolag", "kb", "kommanditbolag",
  "ek", "för", "ekonomisk", "förening", "ef", "enskild", "firma", "i", "likvidation"
]);

/** Pythons `casefold` för de tecken som skiljer den från gemener i ett bolagsnamn. */
const gemener = (s: string) => s.toLowerCase().replace(/ß/g, "ss").replace(/ς/g, "σ").replace(/ſ/g, "s");

/** "A.B." och "A. B." som bolagsform, men inte initialer ("Café A. Berg"). */
const AB_MED_PUNKTER = /(?<![\p{L}\p{N}_])a\s*\.\s*b(?![\p{L}\p{N}_])\.?/gu;

/** Bolagsnamnet jämförbart: gemener, skiljetecken bort, bolagsform bort ("AB", "Aktiebolaget", "A.B."). */
export function namnnyckel(namn: string | null | undefined): string {
  const text = gemener((namn ?? "").normalize("NFKC")).replace(/&/g, " och ");
  const ord = text.replace(AB_MED_PUNKTER, " ab ").replace(/[^\p{L}\p{N}_]+/gu, " ").split(/\s+/).filter(Boolean);
  while (ord.length && BOLAGSFORMER.has(ord[ord.length - 1])) ord.pop();
  while (ord.length && (ord[0] === "ab" || ord[0] === "aktiebolag" || ord[0] === "aktiebolaget")) ord.shift();
  return ord.join(" ") || text.trim();
}

/**
 * Numret jämförbart, hur det än är skrivet: med streck, med sekel, som
 * momsnummer (`SE556036079301`, `SE16556036079301`), med helbreddssiffror eller
 * som ett tal ur ett kalkylblad (`5560360793.0`). `null` när det inte blir tio siffror.
 */
export function orgnrNyckel(orgnr: string | number | null | undefined): string | null {
  // NFKC gör helbreddssiffror (５５６…) till vanliga, som på servern.
  const ra = String(orgnr ?? "").normalize("NFKC").trim().toUpperCase().replace(/^([0-9]+)[.,]0+$/, "$1");
  let siffror = ra.replace(/[^0-9]/g, "");
  // Momsnumret med sekelprefix: SE, 16, tio siffror och 01.
  if (siffror.length === 14 && ra.startsWith("SE") && siffror.startsWith("16") && siffror.endsWith("01")) siffror = siffror.slice(2, 12);
  else if (siffror.length === 12) siffror = ra.startsWith("SE") && siffror.endsWith("01") ? siffror.slice(0, 10) : siffror.slice(2);
  return siffror.length === 10 ? `orgnr:${siffror}` : null;
}

const VARDNAMN = /^[a-z0-9]([a-z0-9-]*[a-z0-9])?(\.[a-z0-9]([a-z0-9-]*[a-z0-9])?)+$/;

/**
 * Suffix där varje bolag har en domän UNDER suffixet (landsdomäner i två nivåer,
 * plattformar med en underdomän per kund). Aldrig en kunds domän, aldrig en
 * överordnad domän att pröva. Samma lista som `FLERNIVASUFFIX` i
 * snajp-support/app/leads/upptagna.py (test_skyddad_lista.py jämför dem).
 */
const FLERNIVASUFFIX = new Set([
  "ac.jp", "ac.uk", "azurewebsites.net", "co.at", "co.id", "co.il", "co.in", "co.jp", "co.kr", "co.nz",
  "co.th", "co.uk", "co.za", "com.ar", "com.au", "com.br", "com.cn", "com.co", "com.cy", "com.es", "com.gr",
  "com.hk", "com.mx", "com.my", "com.pl", "com.pt", "com.ru", "com.sg", "com.tr", "com.tw", "com.ua",
  "edu.au", "firebaseapp.com", "github.io", "gitlab.io", "gov.au", "gov.uk", "herokuapp.com", "ltd.uk",
  "me.uk", "myshopify.com", "ne.jp", "net.au", "net.cn", "net.in", "net.nz", "net.uk", "netlify.app",
  "or.at", "or.jp", "org.au", "org.cn", "org.in", "org.nz", "org.uk", "org.za", "pages.dev", "plc.uk",
  "vercel.app", "web.app"
]);

/** Högst så många domäner prövas för en adress: den egna och de närmast roten. */
const MAX_KANDIDATER = 6;

/** Ett värdnamn med andra tecken än ASCII som punycode (`åkeri.se` → `xn--keri-poa.se`). */
function punycode(vard: string): string | null {
  if (/^[\x00-\x7f]*$/.test(vard)) return vard;
  try {
    return new URL(`http://${vard}`).hostname;
  } catch {
    return null;
  }
}

/**
 * Värdnamnet ur en webbadress eller en mejladress: gemener, punycode, utan
 * schema, sökväg, port och `www.`. `null` när det inte är ett värdnamn.
 */
export function vardnamn(varde: string | null | undefined): string | null {
  const ra = (varde ?? "").trim().toLowerCase();
  if (!ra || ra.includes(" ")) return null;
  let vard: string;
  if (ra.includes("@") && !ra.includes("/")) {
    vard = ra.slice(ra.lastIndexOf("@") + 1);
  } else {
    vard = ra.replace(/^(?:[a-z][a-z0-9+.-]*:)?\/\//, "").split("/", 1)[0].split("?", 1)[0].split("#", 1)[0];
    vard = vard.slice(vard.lastIndexOf("@") + 1).split(":", 1)[0];
  }
  const ascii = punycode(vard.replace(/^\.+|\.+$/g, ""));
  if (!ascii) return null;
  vard = ascii.startsWith("www.") ? ascii.slice(4) : ascii;
  vard = vard.replace(/^\.+|\.+$/g, "");
  return VARDNAMN.test(vard) ? vard : null;
}

/**
 * Domänerna en adress prövas som: värdnamnet och, med `foraldrar`, varje
 * överordnad domän med minst två etiketter som inte är ett flernivåsuffix,
 * närmast först (högst sex: värdnamnet och de närmast roten). Utan `foraldrar`
 * (en rad i kundens lista) bara värdnamnet, och ingenting för ett suffix.
 */
export function domankandidater(vard: string | null | undefined, foraldrar = true): string[] {
  if (!vard || FLERNIVASUFFIX.has(vard)) return [];
  if (!foraldrar) return [vard];
  const delar = vard.split(".");
  let ut: string[] = [];
  for (let i = 0; i < delar.length - 1; i++) {
    const d = delar.slice(i).join(".");
    if (FLERNIVASUFFIX.has(d)) break;
    ut.push(d);
  }
  if (ut.length > MAX_KANDIDATER) ut = [ut[0], ...ut.slice(-(MAX_KANDIDATER - 1))];
  return ut;
}

export type Uteslutningsrad = {
  namn?: string | null;
  orgnr?: string | number | null;
  webbplats?: string | null;
  epost?: string | null;
  /** En fråga i rutan "Står bolaget på listan?": domänerna över värdnamnet prövas också. */
  foraldrar?: boolean;
};

/** Det som räknas om till summor för ett bolag, i fast ordning: numret, namnet och domänerna. */
export function summanycklar(rad: Uteslutningsrad): string[] {
  const ut: string[] = [];
  const o = orgnrNyckel(rad.orgnr);
  if (o) ut.push(o);
  const n = rad.namn && rad.namn.trim() ? namnnyckel(rad.namn) : "";
  if (n) ut.push(`namn:${n}`);
  for (const varde of [rad.webbplats, rad.epost]) {
    for (const d of domankandidater(varde ? vardnamn(varde) : null, rad.foraldrar ?? false)) {
      if (!ut.includes(`doman:${d}`)) ut.push(`doman:${d}`);
    }
  }
  return ut;
}

const hex = (b: ArrayBuffer) => Array.from(new Uint8Array(b), (x) => x.toString(16).padStart(2, "0")).join("");

/** Kundens salt (64 hextecken) som nyckel för HMAC-SHA256. Importeras en gång per lista. */
export async function saltnyckel(salt: string): Promise<CryptoKey> {
  if (!/^[0-9a-f]{64}$/.test(salt)) throw new Error("ogiltigt salt");
  const bytes = new Uint8Array(32);
  for (let i = 0; i < 32; i++) bytes[i] = parseInt(salt.slice(i * 2, i * 2 + 2), 16);
  return crypto.subtle.importKey("raw", bytes, { name: "HMAC", hash: "SHA-256" }, false, ["sign"]);
}

/** Bolagets kontrollsummor. Det enda av raden som skickas till servern. */
export async function summor(nyckel: CryptoKey, rad: Uteslutningsrad): Promise<string[]> {
  const kodare = new TextEncoder();
  const ut: string[] = [];
  for (const k of summanycklar(rad)) ut.push(hex(await crypto.subtle.sign("HMAC", nyckel, kodare.encode(k))));
  return ut;
}

/**
 * Det användaren skriver i rutan "Står bolaget på listan?": ett
 * organisationsnummer, en webbadress, en mejladress eller ett namn. Värdet
 * prövas som allt det kan vara, så att "5560360793" också prövas som namn.
 * En adress prövas också mot domänerna över den: står kund.se på listan är
 * shop.kund.se samma bolag.
 */
export function fragerad(varde: string): Uteslutningsrad {
  const v = varde.trim();
  return { namn: v, orgnr: v, webbplats: v, epost: v.includes("@") ? v : null, foraldrar: true };
}
