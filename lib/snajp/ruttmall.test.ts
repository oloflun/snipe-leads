/**
 * Mallen som kundbesökets logg bär. Kör: node --test "lib/**\/*.test.ts"
 *
 * Loggen får aldrig bära ett id, en adress eller en frågesträng.
 */
import { test } from "node:test";
import assert from "node:assert/strict";
import { ruttmall } from "./ruttmall.ts";

test("ruttnamn står kvar och id:n blir {id}", () => {
  assert.equal(ruttmall("/api/leads/prospects"), "/api/leads/prospects");
  assert.equal(ruttmall("/api/leads/prospects/6f1c2a34-9b7e-4c1d-8a55-0d2e3f4a5b6c"), "/api/leads/prospects/{id}");
  assert.equal(ruttmall("/api/leads/listor/6f1c2a34-9b7e-4c1d-8a55-0d2e3f4a5b6c/items/42/prospekt"), "/api/leads/listor/{id}/items/{id}/prospekt");
  assert.equal(ruttmall("/api/inbox/12345"), "/api/inbox/{id}");
  assert.equal(ruttmall("/api/leads/queue/abc123def456abc123def456/skicka-nu"), "/api/leads/queue/{id}/skicka-nu");
});

test("frågesträngen och ankaret följer aldrig med", () => {
  assert.equal(ruttmall("/api/leads/prospects?sok=Byggarna%20Berggren&limit=50"), "/api/leads/prospects");
  assert.equal(ruttmall("/api/kb/search?q=hemligt#rad"), "/api/kb/search");
});

test("adresser, domäner och kodade värden blir {id}", () => {
  assert.equal(ruttmall("/api/leads/suppressions/kim@exempel.test"), "/api/leads/suppressions/{id}");
  assert.equal(ruttmall("/api/leads/suppressions/kim%40exempel.test"), "/api/leads/suppressions/{id}");
  assert.equal(ruttmall("/api/crm/bolag/exempel.test"), "/api/crm/bolag/{id}");
  assert.equal(ruttmall("/api/crm/bolag/Byggarna%20Berggren%20AB"), "/api/crm/bolag/{id}");
  assert.equal(ruttmall("/api/crm/bolag/5560360793"), "/api/crm/bolag/{id}");
  assert.equal(ruttmall("/api/crm/bolag/Exempelbolaget"), "/api/crm/bolag/{id}");
});

test("mallen är aldrig tom och aldrig längre än loggens fält", () => {
  assert.equal(ruttmall(""), "/");
  assert.equal(ruttmall("?a=b"), "/");
  const lang = `/${Array.from({ length: 40 }, () => "a".repeat(40)).join("/")}`;
  assert.ok(ruttmall(lang).length <= 300);
  // Högst tolv led, hur lång vägen än är.
  assert.equal(ruttmall(`/${Array.from({ length: 40 }, () => "led").join("/")}`), `/${Array.from({ length: 12 }, () => "led").join("/")}`);
});
