/**
 * Den spårade länken hela vägen (docs/crm/SPARAD-LANK.md, Antons beställning 2026-12-03):
 * omledningen behåller token, demosidan räknar besöket bara vid en riktig interaktion och tar
 * bort token ur adressen, och skriptet på kundens sajt gör samma sak utan kakor och lagring.
 */
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { dirname, join } from "node:path";
import { test } from "node:test";
import { fileURLToPath } from "node:url";
import vm from "node:vm";
import { TOKEN, handelsetyp, malMedBesok, originsVard, varden } from "./provalank.ts";

const ROT = join(dirname(fileURLToPath(import.meta.url)), "..", "..");
const las = (vag: string) => readFileSync(join(ROT, vag), "utf8");
const EGNA = new Set(["snajp.se", "web-development-6c85.up.railway.app"]);

test("demoklicket leder till vår egen demo med token, aldrig med token till en främmande domän", () => {
  assert.equal(malMedBesok("/demo/leads", "https://www.snajp.se", EGNA, "abcDEF12345")?.href, "https://www.snajp.se/demo/leads?besok=abcDEF12345");
  // Med och utan www är samma sajt.
  assert.equal(malMedBesok("https://snajp.se/demo", "https://www.snajp.se", EGNA, "abcDEF12345")?.searchParams.get("besok"), "abcDEF12345");
  // En kunds egen demolänk på en annan domän: klicket loggas, men token följer inte med dit.
  assert.equal(malMedBesok("https://acme.test/demo", "https://www.snajp.se", EGNA, "abcDEF12345")?.href, "https://acme.test/demo");
  assert.equal(malMedBesok("javascript:alert(1)", "https://www.snajp.se", EGNA, "abcDEF12345"), null);
});

test("hjälpfunktionerna: värd, origin, händelsetyp och token", () => {
  assert.equal(originsVard("ftp://acme.test"), "");
  assert.equal(varden("WWW.Snajp.se:443"), "snajp.se");
  assert.equal(handelsetyp("besok"), "besok");
  assert.equal(handelsetyp("visa"), null);
  assert.ok(TOKEN.test("abcDEF12345") && !TOKEN.test("a/b") && !TOKEN.test("kort"));
});

test("routen svarar alltid 204 utan innehåll på POST och skickar origin till databasens prövning", () => {
  const route = las("app/prova/[token]/route.ts");
  assert.match(route, /new NextResponse\(null, \{ status: 204/);
  // Granskningen 2026-12-03, fynd 8: slaget avgörs av tokenen i databasen, inte av Origin.
  assert.match(route, /lank_handelse\(\$1, \$2, \$3, \$4\)/);
  assert.doesNotMatch(route, /besoksslag/);
  // Ingen väg skickar tillbaka något om tokenen eller mottagaren.
  assert.doesNotMatch(route, /NextResponse\.json/);
});

test("demon monterar besöksräknaren, och token följer med genom /duo-demo och de gamla adresserna", () => {
  const sida = las("app/demo/[[...slug]]/page.tsx");
  assert.match(sida, /<DemoBesok \/>/);
  assert.match(sida, /redirect\(medBesok\(gammal\)\)/);
  assert.match(sida, /redirect\(medBesok\(utanProdukt\)\)/);
  const duo = las("app/duo-demo/page.tsx");
  assert.match(duo, /redirect\(`\$\{DEMO_BAS\}\?besok=\$\{encodeURIComponent\(besok\)\}`\)/);
});

test("besöket räknas bara på en hand: ingen scroll, bara betrodda händelser", () => {
  const demo = las("components/demo/DemoBesok.tsx");
  assert.match(demo, /HANDELSER = \["pointerdown", "keydown", "wheel", "touchstart"\] as const/);
  assert.match(demo, /!handelse\.isTrusted/);
  assert.match(demo, /searchParams\.delete\("besok"\)/);
});

// -- Skriptet på kundens sajt, kört i en låtsad webbläsare ----------------------------------------

type Anrop = { url: string; init?: { method?: string; mode?: string; credentials?: string; referrerPolicy?: string } };

function korSkript(adress: string) {
  const lyssnare = new Map<string, (e: { isTrusted: boolean }) => void>();
  const anrop: Anrop[] = [];
  const lagring: string[] = [];
  let historik = adress;
  const fonster: Record<string, unknown> = {
    location: (() => {
      const u = new URL(adress);
      return { href: adress, pathname: u.pathname, search: u.search, hash: u.hash };
    })(),
    history: { state: null, replaceState: (_s: unknown, _t: string, ny: string) => (historik = ny) },
    addEventListener: (namn: string, fn: (e: { isTrusted: boolean }) => void) => lyssnare.set(namn, fn),
    removeEventListener: (namn: string) => lyssnare.delete(namn),
    get localStorage() {
      lagring.push("localStorage");
      return {};
    },
    get sessionStorage() {
      lagring.push("sessionStorage");
      return {};
    }
  };
  const dokument = {
    currentScript: { src: "https://www.snajp.se/besok.js" },
    get cookie() {
      lagring.push("cookie");
      return "";
    },
    set cookie(_v: string) {
      lagring.push("cookie");
    }
  };
  const kontext = vm.createContext({
    window: fonster,
    document: dokument,
    navigator: {},
    URL,
    fetch: (url: string, init: Anrop["init"]) => {
      anrop.push({ url, init });
      return Promise.resolve({});
    }
  });
  vm.runInContext(las("public/besok.js"), kontext);
  return { lyssnare, anrop, lagring, historik: () => historik };
}

test("skriptet gör ingenting utan token i adressen", () => {
  const k = korSkript("https://acme.test/tjanster?utm=x");
  assert.equal(k.anrop.length, 0);
  assert.equal(k.lyssnare.size, 0);
  assert.equal(k.historik(), "https://acme.test/tjanster?utm=x");
});

test("skriptet tar bort token, loggar klicket och besöket en gång vid en betrodd interaktion, utan lagring", async () => {
  const k = korSkript("https://acme.test/tjanster?utm=x&snajp_besok=abcDEF12345#kontakt");
  assert.equal(k.historik(), "/tjanster?utm=x#kontakt");
  // Fynd 5: bara sajtens origin följer med, aldrig sidans hela adress.
  assert.equal(k.anrop[0].init?.referrerPolicy, "strict-origin");
  assert.deepEqual(
    k.anrop.map((a) => a.url),
    ["https://www.snajp.se/prova/abcDEF12345?typ=klick"]
  );
  assert.equal(k.anrop[0].init?.mode, "no-cors");
  assert.equal(k.anrop[0].init?.credentials, "omit");
  // Ett syntetiskt klick från sidans eget skript räknas inte.
  k.lyssnare.get("pointerdown")?.({ isTrusted: false });
  await new Promise((r) => setTimeout(r, 0));
  assert.equal(k.anrop.length, 1);
  k.lyssnare.get("pointerdown")?.({ isTrusted: true });
  await new Promise((r) => setTimeout(r, 0));
  assert.deepEqual(
    k.anrop.map((a) => a.url),
    ["https://www.snajp.se/prova/abcDEF12345?typ=klick", "https://www.snajp.se/prova/abcDEF12345?typ=besok"]
  );
  // En gång: lyssnarna är borta efter besöket.
  assert.equal(k.lyssnare.size, 0);
  assert.deepEqual(k.lagring, []);
});

test("fynd 2: kundens egen `besok` rörs inte, och resten av frågan står kvar tecken för tecken", () => {
  const egen = korSkript("https://acme.test/?besok=nybesok");
  assert.equal(egen.anrop.length, 0);
  assert.equal(egen.historik(), "https://acme.test/?besok=nybesok");
  const k = korSkript("https://acme.test/a?ref&x=a%2Fb&snajp_besok=abcDEF12345&y=1#h");
  assert.equal(k.historik(), "/a?ref&x=a%2Fb&y=1#h");
  const ensam = korSkript("https://acme.test/a?snajp_besok=abcDEF12345");
  assert.equal(ensam.historik(), "/a");
  const widget = las("public/widget.js");
  assert.match(widget, /\[\?&\]snajp_besok=/);
  assert.doesNotMatch(widget, /\[\?&\]besok=/);
});

test("skriptet och widgeten rör varken kakor eller webbläsarens lagring i källan", () => {
  const skript = las("public/besok.js").replace(/\/\*[\s\S]*?\*\//g, "").replace(/\/\/.*$/gm, "");
  assert.doesNotMatch(skript, /localStorage|sessionStorage|indexedDB|document\.cookie/);
  assert.doesNotMatch(skript, /"scroll"/);
  const widget = las("public/widget.js");
  assert.match(widget, /besok\.src = origin \+ "\/besok\.js"/);
});
