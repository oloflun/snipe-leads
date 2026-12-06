/**
 * Kontaktens källa i leadpanelen (P12, migration 203; lib/crm/iris/kontaktkalla.ts).
 */
import assert from "node:assert/strict";
import { test } from "node:test";
import { kontaktkalla } from "./kontaktkalla.ts";

test("utan källa säger panelen ingenting nytt", () => {
  assert.equal(kontaktkalla({}), null);
  assert.equal(kontaktkalla({ kontakt_kalla: null }), null);
  assert.equal(kontaktkalla({ kontakt_kalla: "" }), null);
});

test("Kaspr sägs vid namn med datum och profil, på båda språken", () => {
  const k = kontaktkalla({
    kontakt_kalla: "kaspr",
    kontakt_hamtad_at: "2026-12-06T09:15:00Z",
    kontakt_profil_url: "https://www.linkedin.com/in/kim-exempel",
  });
  assert.ok(k);
  assert.equal(k.namn, "Kaspr");
  assert.equal(k.hamtad, "2026-12-06T09:15:00Z");
  assert.equal(k.profil, "https://www.linkedin.com/in/kim-exempel");
  assert.match(k.forklaring.sv, /Kaspr/);
  assert.match(k.forklaring.en, /Kaspr/);
  assert.match(k.fot.en, /provider of professional contact details/);
  // Samma ord som mejlets fot, så att det kunden ser är det mottagaren läser.
  assert.match(k.fot.sv, /hämtad ur Kaspr, en leverantör av yrkesmässiga kontaktuppgifter/);
});

test("en okänd källa visas som den är, aldrig som Kaspr", () => {
  const k = kontaktkalla({ kontakt_kalla: "annan" });
  assert.ok(k);
  assert.equal(k.namn, "annan");
  assert.doesNotMatch(k.forklaring.sv, /Kaspr/);
  // Foten (utskicksfot.fotkalla) säger då den vanliga källan; panelen säger detsamma
  // (granskningen 2026-12-06), inte den okända.
  assert.match(k.fot.sv, /hämtad ur offentliga företagsuppgifter/);
  assert.match(k.fot.en, /public company information/);
  assert.doesNotMatch(k.fot.sv, /hämtad ur annan/);
  assert.equal(k.hamtad, null);
  assert.equal(k.profil, null);
});
