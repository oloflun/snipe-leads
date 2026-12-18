import assert from "node:assert/strict";
import { test } from "node:test";
import { chattknappPaSidan } from "./chattknapp.ts";

test("chattknappen står på marknadssidorna och inloggningen", () => {
  for (const sida of ["/", "/support", "/faq", "/b2b-leads", "/login", "/integritetspolicy", "/demo", "/dashboardinfo"]) {
    assert.equal(chattknappPaSidan(sida), true, sida);
  }
});

test("chattknappen står inte där chatten redan är sidan eller där CrmRam bär sin egen", () => {
  for (const sida of ["/embed/pk_x", "/chat/snajp", "/chat/snajp/abc", "/dashboard", "/dashboard/leads", "/admin", "/forhandsvisning/crm/oversikt", "/forhandsvisning/startchatt"]) {
    assert.equal(chattknappPaSidan(sida), false, sida);
  }
});
