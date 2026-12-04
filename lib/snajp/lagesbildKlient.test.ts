/** Kör: node --test lib/snajp/lagesbildKlient.test.ts */
import { test } from "node:test";
import assert from "node:assert/strict";
import { glomLagesbild, hamtaLagesbild, LAGESBILD_GILTIG_MS, LAGESBILD_VAG } from "./lagesbildKlient.ts";

type Anrop = { url: string };

function stubba(svar: () => Response): Anrop[] {
  const anrop: Anrop[] = [];
  globalThis.fetch = (async (url: string) => {
    anrop.push({ url });
    return svar();
  }) as typeof fetch;
  return anrop;
}

test("kuvertet hämtas på kundens väg och återanvänds inom fyra minuter", async () => {
  glomLagesbild();
  const kuvert = { v: 1, bild: { kb_artiklar: 3 } };
  const anrop = stubba(() => new Response(JSON.stringify({ lagesbild: kuvert }), { status: 200 }));
  assert.deepEqual(await hamtaLagesbild(1_000), kuvert);
  assert.deepEqual(await hamtaLagesbild(1_000 + LAGESBILD_GILTIG_MS - 1), kuvert);
  assert.equal(anrop.length, 1);
  assert.equal(anrop[0].url, LAGESBILD_VAG);
  assert.equal(LAGESBILD_VAG.includes("/hjalp"), false, "talen hämtas aldrig på hjälpens väg");
  await hamtaLagesbild(1_000 + LAGESBILD_GILTIG_MS);
  assert.equal(anrop.length, 2);
});

test("fel, null och skräp ger null och fäller aldrig frågan", async () => {
  for (const svar of [
    () => new Response("nere", { status: 503 }),
    () => new Response(JSON.stringify({ lagesbild: null }), { status: 200 }),
    () => new Response(JSON.stringify({ lagesbild: ["x"] }), { status: 200 }),
    () => new Response("inte json", { status: 200 }),
    () => {
      throw new Error("nätet");
    }
  ]) {
    glomLagesbild();
    stubba(svar);
    assert.equal(await hamtaLagesbild(5_000), null);
  }
});
