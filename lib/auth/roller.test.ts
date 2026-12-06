import assert from "node:assert/strict";
import test from "node:test";
import { far, LAGRAT_FOR, ROLLER, rollUr } from "./roller.ts";

test("rolltabellen: ägaren betalar, admin hanterar teamet, säljaren arbetar, läsaren skriver inget", () => {
  assert.equal(far("agare", "betalning"), true);
  assert.equal(far("admin", "betalning"), false);
  assert.equal(far("admin", "team"), true);
  assert.equal(far("saljare", "team"), false);
  assert.equal(far("saljare", "arbeta"), true);
  for (const h of ["betalning", "team", "mejl", "foretag", "produkter", "kora_iris", "arbeta", "ansvarig"] as const) {
    assert.equal(far("lasare", h, true), false, h);
  }
});

test("säljaren kör Iris bara med rätten", () => {
  assert.equal(far("saljare", "kora_iris"), false);
  assert.equal(far("saljare", "kora_iris", true), true);
});

test("lagrade värden blir roller, okänt är läsare, och varje roll har ett lagrat värde som läses tillbaka", () => {
  assert.equal(rollUr("owner"), "agare");
  assert.equal(rollUr("member"), "admin");
  assert.equal(rollUr("viewer"), "lasare");
  assert.equal(rollUr(null), "lasare");
  assert.equal(rollUr("root"), "lasare");
  for (const r of ROLLER) assert.equal(rollUr(LAGRAT_FOR[r]), r);
});
