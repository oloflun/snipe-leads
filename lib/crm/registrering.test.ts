/**
 * Registreringen med valet förifyllt (steg 7 C).
 * Kör: node --test lib/crm/registrering.test.ts
 */
import { test } from "node:test";
import assert from "node:assert/strict";

import { lasVag, medVag, registreringsadress } from "./registrering.ts";

test("registreringsadressen öppnar Skapa konto med valet i adressen", () => {
  assert.equal(registreringsadress("provperiod"), "/login?mode=signup&vag=provperiod");
  assert.equal(registreringsadress("testa"), "/login?mode=signup&vag=testa");
});

test("valet läses ur adressen; okänt och saknat ger null", () => {
  assert.equal(lasVag("testa"), "testa");
  assert.equal(lasVag("provperiod"), "provperiod");
  assert.equal(lasVag("annat"), null);
  assert.equal(lasVag(null), null);
  assert.equal(lasVag(undefined), null);
});

test("valet följer med till onboardingen, och bara dit", () => {
  assert.equal(medVag("/onboarding", "testa"), "/onboarding?vag=testa");
  assert.equal(medVag("/forhandsvisning/crm-konto/onboarding", "provperiod"), "/forhandsvisning/crm-konto/onboarding?vag=provperiod");
  assert.equal(medVag("/onboarding?x=1", "testa"), "/onboarding?x=1&vag=testa");
  assert.equal(medVag("/onboarding?vag=provperiod", "testa"), "/onboarding?vag=testa");
  assert.equal(medVag("/dashboard", "testa"), "/dashboard");
  assert.equal(medVag("/onboarding", null), "/onboarding");
});
