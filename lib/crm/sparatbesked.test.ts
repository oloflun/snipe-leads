/**
 * Nyckeln och det sparade beskedet för Lärande och Ärenden (granskningen av
 * steg 5.7 och 5.11). Kör: node --test lib/crm/sparatbesked.test.ts
 */
import { test } from "node:test";
import assert from "node:assert/strict";

import { BESKED_MS, arbetsytenyckel, lasBesked, sparaBesked, type Beskedslagring } from "./sparatbesked.ts";

function minne(): Beskedslagring & { data: Map<string, string> } {
  const data = new Map<string, string>();
  return {
    data,
    getItem: (k) => data.get(k) ?? null,
    setItem: (k, v) => void data.set(k, v),
    removeItem: (k) => void data.delete(k)
  };
}

test("nyckeln bär arbetsytans identitet och roten", () => {
  const a = arbetsytenyckel("snajp.crm.larande.besked", { identitet: "id-a", namn: "Exempelbolaget AB" }, "/dashboard");
  const b = arbetsytenyckel("snajp.crm.larande.besked", { identitet: "id-b", namn: "Exempelbolaget AB" }, "/dashboard");
  assert.equal(a, "snajp.crm.larande.besked:id-a@/dashboard");
  assert.notEqual(a, b, "två arbetsytor med samma namn skiljs åt");
});

test("samma arbetsyta under olika rötter får olika nycklar (förhandsvisningen, demon, appen)", () => {
  const yta = { identitet: null, slug: null, namn: "Exempelbolaget AB" };
  const nycklar = ["/dashboard", "/forhandsvisning/crm", "/demo"].map((bas) => arbetsytenyckel("snajp.crm.arenden.besked", yta, bas));
  assert.equal(new Set(nycklar).size, 3);
});

test("utan identitet: kundbesökets slug, sist namnet", () => {
  assert.equal(arbetsytenyckel("p", { identitet: null, slug: "kund-1", namn: "Exempelbolaget AB" }, "/dashboard"), "p:kund-1@/dashboard");
  assert.equal(arbetsytenyckel("p", { namn: "Exempelbolaget AB" }, "/dashboard"), "p:Exempelbolaget AB@/dashboard");
  assert.equal(arbetsytenyckel("p", {}, "/dashboard"), "p:@/dashboard");
});

test("utan rot är nyckeln provutfallens från steg 5.4, oförändrad", () => {
  assert.equal(arbetsytenyckel("snajp.crm.kanaler.prov", { identitet: "id-a", slug: "kund-1", namn: "X" }), "snajp.crm.kanaler.prov:id-a");
  assert.equal(arbetsytenyckel("snajp.crm.kanaler.prov", { slug: "kund-1", namn: "X" }), "snajp.crm.kanaler.prov:kund-1");
  assert.equal(arbetsytenyckel("snajp.crm.kanaler.prov", {}), "snajp.crm.kanaler.prov:");
});

test("ett besked sparas under sin nyckel och läses inte under en annan arbetsytas", () => {
  const l = minne();
  const a = arbetsytenyckel("snajp.crm.larande.besked", { identitet: "id-a" }, "/dashboard");
  const b = arbetsytenyckel("snajp.crm.larande.besked", { identitet: "id-b" }, "/dashboard");
  sparaBesked(l, a, { text: { sv: "Klart.", en: "Done." }, ton: "ok" }, 1000);
  assert.deepEqual(lasBesked(l, a, 2000), { text: { sv: "Klart.", en: "Done." }, ton: "ok" });
  assert.equal(lasBesked(l, b, 2000), null);
});

test("ett besked äldre än en kvart läses inte, och ett tomt tar bort det", () => {
  const l = minne();
  sparaBesked(l, "k", { ton: "ok" }, 0);
  assert.equal(lasBesked(l, "k", BESKED_MS), null);
  assert.deepEqual(lasBesked(l, "k", BESKED_MS - 1), { ton: "ok" });
  sparaBesked(l, "k", null);
  assert.equal(l.data.has("k"), false);
});

test("trasig eller saknad lagring ger inget besked och kastar inte", () => {
  const l = minne();
  l.data.set("k", "{inte json");
  assert.equal(lasBesked(l, "k"), null);
  l.data.set("k", JSON.stringify({ ton: "ok" }));
  assert.equal(lasBesked(l, "k"), null, "utan tid är det inget besked");
  assert.equal(lasBesked(null, "k"), null);
  assert.doesNotThrow(() => sparaBesked(null, "k", { ton: "ok" }));
});
