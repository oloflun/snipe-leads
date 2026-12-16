import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { test } from "node:test";
import { scrollagare } from "./mjukscroll.ts";

test("fönstret mjukas på startsidan och varje flik i menyn", () => {
  for (const sida of ["/", "/leads", "/support", "/boka-demo", "/faq", "/vart-team", "/integritetspolicy", "/login", "/ai-agenter", "/chattbot"]) {
    assert.equal(scrollagare(sida), "fonster", sida);
  }
});

test("i produkten rullar behållarna, aldrig Lenis", () => {
  for (const sida of ["/dashboard", "/dashboard/leads/alla", "/admin/kunder", "/demo/leads", "/onboarding", "/forhandsvisning/crm/bolag"]) {
    assert.equal(scrollagare(sida), "behallare", sida);
  }
});

test("kundernas inbäddade chattar rörs inte", () => {
  for (const sida of ["/embed/x", "/chat/snajp/1", null]) assert.equal(scrollagare(sida), "egen", String(sida));
});

// Spärren som lämnade över till webbläsaren mitt i besöket var orsaken till hacket 2026-12-14.
test("mjukscrollen stänger aldrig av sig själv", () => {
  const kod = readFileSync(new URL("../smooth-scroll.js", import.meta.url), "utf8");
  assert.doesNotMatch(kod, /sessionStorage|\.destroy\(/);
});
