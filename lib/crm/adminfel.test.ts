/**
 * Adminvyns felbesked ur ett felsvar. Kör: node --test lib/crm/adminfel.test.ts
 *
 * Granskningen av P10 2026-12-06 (fynd 1d): backenden nekar ett körningsspår med
 * `detail: { code: "supportatkomst_saknas", meddelande, message }`. Förut läste
 * adminvyn bara en sträng i `detail` och sa "fick inget svar från backenden (403)",
 * fast backenden sagt varför.
 */
import { test } from "node:test";
import assert from "node:assert/strict";
import { adminfelText } from "./adminfel.ts";

test("backendens besked på båda språken går fram", () => {
  const kropp = { detail: { code: "supportatkomst_saknas", meddelande: "Kunden har inte tillåtit supportåtkomst.", message: "The customer has not allowed support access." } };
  assert.deepEqual(adminfelText(kropp, 403), { sv: "Kunden har inte tillåtit supportåtkomst.", en: "The customer has not allowed support access." });
});

test("proxyns och backendens strängar går fram som förut", () => {
  assert.deepEqual(adminfelText({ error: "SNAJP_MASTER_API_KEY saknas." }, 503), {
    sv: "SNAJP_MASTER_API_KEY saknas.",
    en: "The admin view got no answer from the backend (503)."
  });
  assert.equal(adminfelText({ detail: "Körningen finns inte." }, 404).sv, "Körningen finns inte.");
});

test("utan besked: statusen", () => {
  assert.deepEqual(adminfelText(null, 502), {
    sv: "Adminvyn fick inget svar från backenden (502).",
    en: "The admin view got no answer from the backend (502)."
  });
});
