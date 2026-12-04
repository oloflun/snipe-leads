/**
 * Demoförfrågan når Snajp (lib/demo/forfragan.ts, Antons beslut 2026-12-03):
 * förfrågan går till backendens notis och mejl, och faller det når felet oss
 * genom felrapporten utan att besökarens uppgifter följer med.
 */
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { dirname, join } from "node:path";
import { test } from "node:test";
import { fileURLToPath } from "node:url";
import { BOKNINGSTAK, FORFRAGAN_VAG, felkropp, forfraganskropp, kandKalla, meddelaSnajp, putsaFalt, type Forfragan } from "./forfragan.ts";

const ROT = join(dirname(fileURLToPath(import.meta.url)), "..", "..");
const F: Forfragan = {
  namn: "Kim Exempel",
  foretag: "",
  epost: "kim@exempelbolaget.test",
  onskad_tid: "",
  meddelande: "Vi vill se Iris.",
  kalla: "/boka-demo"
};

function beroenden(svar: () => Promise<Response>) {
  const anrop: { url: string; init: RequestInit }[] = [];
  const rapporter: Record<string, string | number>[] = [];
  const rader: string[] = [];
  return {
    anrop,
    rapporter,
    rader,
    d: {
      fetch: (async (url: string, init: RequestInit) => {
        anrop.push({ url, init });
        return svar();
      }) as unknown as typeof fetch,
      bas: "https://backend.test",
      nyckel: "nyckel",
      rapportera: async (k: Record<string, string | number>) => {
        rapporter.push(k);
      },
      logga: (r: string) => rader.push(r)
    }
  };
}

test("förfrågan går till backendens väg med master-nyckeln, och tomma fält som null", async () => {
  const { anrop, rapporter, d } = beroenden(async () => new Response("{}", { status: 200 }));
  assert.equal(await meddelaSnajp(F, d), "skickad");
  assert.equal(anrop[0].url, `https://backend.test${FORFRAGAN_VAG}`);
  assert.equal(anrop[0].init.method, "POST");
  assert.equal(new Headers(anrop[0].init.headers).get("X-API-Key"), "nyckel");
  assert.deepEqual(JSON.parse(String(anrop[0].init.body)), { ...forfraganskropp(F), foretag: null, onskad_tid: null });
  assert.equal(rapporter.length, 0);
});

test("ett felsvar blir en felrapport med koden, utan besökarens uppgifter", async () => {
  const { rapporter, d } = beroenden(async () => new Response("{}", { status: 503 }));
  assert.equal(await meddelaSnajp(F, d), "rapporterad");
  assert.deepEqual(rapporter, [{ kalla: "webbserver", vag: FORFRAGAN_VAG, metod: "POST", feltyp: "demoforfragan", kod: 503 }]);
  assert.ok(!JSON.stringify(rapporter).includes("exempelbolaget"));
});

test("ett nätfel blir en felrapport utan kod, och ingenting kastas", async () => {
  const { rapporter, d } = beroenden(async () => {
    throw new TypeError("fetch failed");
  });
  assert.equal(await meddelaSnajp(F, d), "rapporterad");
  assert.deepEqual(rapporter, [felkropp(null)]);
  assert.equal("kod" in rapporter[0], false);
});

test("faller även felrapporten skrivs en rad, och ingenting kastas", async () => {
  const { rader, d } = beroenden(async () => new Response("", { status: 500 }));
  d.rapportera = async () => {
    throw new Error("nere");
  };
  assert.equal(await meddelaSnajp(F, d), "rapporterad");
  assert.equal(rader.length, 1);
});

test("utan master-nyckel anropas inte backenden, felrapporten prövas och det syns i loggen", async () => {
  const { anrop, rader, rapporter, d } = beroenden(async () => new Response("{}"));
  assert.equal(await meddelaSnajp(F, { ...d, nyckel: undefined }), "utan_nyckel");
  assert.equal(anrop.length, 0);
  assert.equal(rader.length, 1);
  assert.deepEqual(rapporter, [felkropp(null)]);
});

test("bara kända sidor följer med som källa; annat blir tomt", () => {
  assert.equal(kandKalla("/boka-demo"), "/boka-demo");
  for (const v of ["", "/boka-demo?x=1", "Ring mig på 070-174 06 99", "/admin", "/boka-demo/x"]) assert.equal(kandKalla(v), "", v);
  assert.equal(forfraganskropp({ ...F, kalla: "" }).kalla, null);
});

test("fälten klipps på hela tecken: en emoji vid gränsen lämnar inget ensamt surrogat", () => {
  const text = "a".repeat(1999) + "😀" + "b";
  const klippt = putsaFalt(text, 2000);
  assert.equal(Array.from(klippt).length, 2000);
  assert.ok(klippt.endsWith("😀"));
  assert.equal(putsaFalt("x".repeat(1999) + "😀", 1999), "x".repeat(1999));
  assert.equal(putsaFalt("ab\uD83D", 10), "ab");
  assert.equal(putsaFalt(null, 10), "");
});

test("hastighetsgränsen per besökare släpper fem i tio minuter", () => {
  const nu = 1_000_000;
  const ip = "198.51.100.7";
  for (let i = 0; i < 5; i++) assert.equal(BOKNINGSTAK.prova(ip, nu + i).tillaten, true);
  assert.equal(BOKNINGSTAK.prova(ip, nu + 10).tillaten, false);
  assert.equal(BOKNINGSTAK.prova("198.51.100.8", nu + 10).tillaten, true);
  assert.equal(BOKNINGSTAK.prova(ip, nu + 10 * 60_000 + 1).tillaten, true);
});

test("bokningen använder hastighetsgränsen och listan över kända sidor", () => {
  const kod = readFileSync(join(ROT, "lib", "actions", "demo.ts"), "utf8");
  assert.match(kod, /BOKNINGSTAK\.prova\(ip\)/);
  assert.match(kod, /kandKalla\(/);
  const py = readFileSync(join(ROT, "snajp-support", "app", "demoforfragan.py"), "utf8");
  assert.match(py, /KANDA_KALLOR = \("\/boka-demo",\)/);
});

test("bokningen sparar först och meddelar Snajp efter svaret, och honungsfällan meddelar ingen", () => {
  const kod = readFileSync(join(ROT, "lib", "actions", "demo.ts"), "utf8");
  const fallan = kod.indexOf('form.get("webbplats")');
  const insert = kod.indexOf("insert into public.demo_requests");
  const meddela = kod.indexOf("meddelaSnajp(");
  assert.ok(fallan > 0 && insert > fallan && meddela > insert, "ordningen: honungsfällan, sparandet, notisen");
  assert.match(kod, /after\(/);
});
