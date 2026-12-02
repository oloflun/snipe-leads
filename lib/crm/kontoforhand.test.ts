/**
 * Kontots förhandssidor (/forhandsvisning/crm-konto, steg 5.17) efter granskningen:
 * de syns inte i produktionen, inget anrop därifrån når en riktig ändpunkt, och
 * de är märkta som förhandsvisning utan att lösenordshanteraren bjuds in.
 * Kör: node --test lib/crm/kontoforhand.test.ts
 */
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { dirname, join } from "node:path";
import { test } from "node:test";
import { fileURLToPath } from "node:url";
import { FORHANDSVISNING_FANGAR_INTE, forhandssidornaSyns, sparraAnrop } from "./forhandsvisning.ts";

const ROT = join(dirname(fileURLToPath(import.meta.url)), "..", "..");
const las = (vag: string) => readFileSync(join(ROT, vag), "utf8");
const ORIGIN = "https://snajp.test";

test("förhandssidorna syns överallt utom i produktionen, och där bara med CRM_FORHANDSVISNING=1", () => {
  assert.equal(forhandssidornaSyns({ produktion: false }), true);
  assert.equal(forhandssidornaSyns({ produktion: false, flagga: undefined }), true);
  assert.equal(forhandssidornaSyns({ produktion: true }), false);
  assert.equal(forhandssidornaSyns({ produktion: true, flagga: "" }), false);
  assert.equal(forhandssidornaSyns({ produktion: true, flagga: "0" }), false);
  assert.equal(forhandssidornaSyns({ produktion: true, flagga: "true" }), false);
  assert.equal(forhandssidornaSyns({ produktion: true, flagga: "1" }), true);
});

test("layouten avgör det på servern med arProduktion() och flaggan, och svarar notFound()", () => {
  const layout = las("app/forhandsvisning/crm-konto/layout.tsx");
  assert.ok(!layout.includes('"use client"'));
  assert.match(layout, /import \{ arProduktion \} from "@\/lib\/miljo";/);
  assert.match(layout, /if \(!forhandssidornaSyns\(\{ produktion: arProduktion\(\), flagga: process\.env\.CRM_FORHANDSVISNING \}\)\) notFound\(\);/);
  assert.match(layout, /export const dynamic = "force-dynamic";/);
});

function hamtare() {
  const anrop: string[] = [];
  const riktig = (async (in_: RequestInfo | URL) => {
    anrop.push(String(in_ instanceof URL ? in_.href : typeof in_ === "string" ? in_ : in_.url));
    return new Response("ok");
  }) as typeof fetch;
  return { anrop, riktig };
}

test("spärren på kontots förhandssidor: API och server actions stoppas, inget når den riktiga fetch", async () => {
  const { anrop, riktig } = hamtare();
  const f = sparraAnrop(riktig, () => ({ pathname: "/forhandsvisning/crm-konto/inloggning", origin: ORIGIN }));
  for (const vag of ["/api/auth/session", "/api/snajp-support/crm/v1/me", "/api/health", `${ORIGIN}/api/felrapport`]) {
    const svar = await f(vag);
    assert.equal(svar.status, 404, vag);
    assert.equal(JSON.parse(await svar.text()).kod, FORHANDSVISNING_FANGAR_INTE);
  }
  const action = await f("/forhandsvisning/crm-konto/inloggning", { method: "POST", headers: { "Next-Action": "abc" } });
  assert.equal(action.status, 404);
  const somRequest = await f(new Request(`${ORIGIN}/forhandsvisning/crm-konto/onboarding`, { method: "POST", headers: { "next-action": "abc" } }));
  assert.equal(somRequest.status, 404);
  assert.deepEqual(anrop, []);
});

test("spärren släpper sidbyten och statiska filer, och gäller inte när sidan lämnat förhandsvisningen", async () => {
  const { anrop, riktig } = hamtare();
  let pathname = "/forhandsvisning/crm-konto/onboarding";
  const f = sparraAnrop(riktig, () => ({ pathname, origin: ORIGIN }));
  await f("/forhandsvisning/crm/oversikt?_rsc=1");
  await f("/offline.html");
  await f("https://fonts.example.test/geist.woff2");
  assert.equal(anrop.length, 3);
  pathname = "/login";
  await f("/api/auth/session");
  assert.equal(anrop.length, 4);
});

test("konto-förhandssidorna installerar spärren, märkningen och stänger av lösenordshanteraren", () => {
  const vyn = las("app/forhandsvisning/crm-konto/Forhandsvisning.tsx");
  assert.match(vyn, /sparraAnrop\(window\.fetch\.bind\(window\), \(\) => window\.location\)/);
  // Varje förhandssida bär märkningen och stänger av lösenordshanteraren.
  for (const komponent of ["<Inloggning", "<Aterstallning", "<Onboarding"]) {
    const start = vyn.indexOf(komponent);
    assert.ok(start > 0, komponent);
    const del = vyn.slice(start, vyn.indexOf("/>", start));
    assert.match(del, /forhandsvisning\b/, komponent);
  }
});

test("komponenterna har de riktiga autocomplete-värdena som förval och byter dem bara i förhandsvisningen", () => {
  const delar = las("components/crm/app/konto/delar.tsx");
  assert.match(delar, /autoComplete=\{utanLosenordshanterare \? "off" : autoComplete\}/);
  const inloggning = las("components/crm/app/konto/Inloggning.tsx");
  assert.match(inloggning, /lage === "signup" \? "new-password" : "current-password"/);
  assert.match(inloggning, /utanHanterare \? "off" : "username"/);
  const aterstallning = las("components/crm/app/konto/Aterstallning.tsx");
  assert.match(aterstallning, /autoComplete="new-password"/);
  // Ramen visar märkningen bara när förhandsvisningen sätter propen.
  const ram = las("components/crm/app/konto/Kontoram.tsx");
  assert.match(ram, /\{forhandsvisning \? \(/);
  assert.match(ram, /href="\/login"/);
});
