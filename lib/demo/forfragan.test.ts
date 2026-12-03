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
import { FORFRAGAN_VAG, felkropp, forfraganskropp, meddelaSnajp, type Forfragan } from "./forfragan.ts";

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

test("utan master-nyckel anropas ingenting, och det syns i loggen", async () => {
  const { anrop, rader, d } = beroenden(async () => new Response("{}"));
  assert.equal(await meddelaSnajp(F, { ...d, nyckel: undefined }), "utan_nyckel");
  assert.equal(anrop.length, 0);
  assert.equal(rader.length, 1);
});

test("bokningen sparar först och meddelar Snajp efter svaret, och honungsfällan meddelar ingen", () => {
  const kod = readFileSync(join(ROT, "lib", "actions", "demo.ts"), "utf8");
  const fallan = kod.indexOf('form.get("webbplats")');
  const insert = kod.indexOf("insert into public.demo_requests");
  const meddela = kod.indexOf("meddelaSnajp(");
  assert.ok(fallan > 0 && insert > fallan && meddela > insert, "ordningen: honungsfällan, sparandet, notisen");
  assert.match(kod, /after\(/);
});
