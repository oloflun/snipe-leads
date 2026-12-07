/**
 * Supportportalens kundsession ur biljetten (granskningen av P10 2026-12-06, fynd 1b).
 * Kör: node --test lib/supportwebb-kundsession.test.ts
 *
 * En biljett från ett kundbesök ger en session märkt som besök, och kakan lever
 * högst till besökets slut (supportåtkomstens). Utan slut ingen session.
 */
import { test } from "node:test";
import assert from "node:assert/strict";
import { KUNDSESSION_MAX_MS, sessionUrBiljett } from "../support-webb/lib/kundsession.ts";

const NU = 1_800_000_000_000;
const grund = { k: "sk_kund", b: "https://api.example", s: "kund-a", n: "Kund A", exp: NU + 30_000 };

test("en vanlig biljett ger en session på tolv timmar utan besöksmärke", () => {
  const ut = sessionUrBiljett(grund, "https://api.example", NU);
  assert.ok(ut);
  assert.equal(ut.maxAgeS, KUNDSESSION_MAX_MS / 1000);
  assert.equal(ut.session.besok, undefined);
  assert.equal(ut.session.till, undefined);
});

test("en besöksbiljett ger en besökssession som lever till besökets slut", () => {
  const ut = sessionUrBiljett({ ...grund, v: true, t: NU + 2 * 60 * 60 * 1000 }, "https://api.example", NU);
  assert.ok(ut);
  assert.equal(ut.session.besok, true);
  assert.equal(ut.session.till, NU + 2 * 60 * 60 * 1000);
  assert.equal(ut.maxAgeS, 2 * 60 * 60);
});

test("en besöksbiljett utan slut, eller med ett passerat, ger ingen session", () => {
  assert.equal(sessionUrBiljett({ ...grund, v: true }, "https://api.example", NU), null);
  assert.equal(sessionUrBiljett({ ...grund, v: true, t: NU - 1 }, "https://api.example", NU), null);
  assert.equal(sessionUrBiljett({ ...grund, v: true, t: "imorgon" as unknown as number }, "https://api.example", NU), null);
});

test("ett besöks slut bortom tolv timmar kortas till tolv", () => {
  const ut = sessionUrBiljett({ ...grund, v: true, t: NU + 30 * 24 * 60 * 60 * 1000 }, "https://api.example", NU);
  assert.ok(ut);
  assert.equal(ut.session.till, NU + KUNDSESSION_MAX_MS);
  assert.equal(ut.maxAgeS, KUNDSESSION_MAX_MS / 1000);
});
