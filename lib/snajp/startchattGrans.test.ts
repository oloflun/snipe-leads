/**
 * Chatten på startsidan, den publika vägens gräns mot backenden (uppgift 4.5).
 * Kör: node --test lib/snajp/startchattGrans.test.ts
 *
 * Hörnets anonyma läge går genom den publika chattvägen
 * (app/api/snajp-support/chat/route.ts). Vägen läser kroppen, prövar avsändaren
 * och tar bort de fält som bara en inloggad väg får sätta. Provet låser två
 * egenskaper hos det som går vidare:
 *  - bara en kropp som vägen själv kunnat läsa som ett JSON-objekt går vidare,
 *  - och den går vidare i den form vägen läst den, inte som besökaren skrev den.
 *
 * Krokarna är desamma som i startchatt.test.ts: proxyn spelar in anropet, och
 * vägen och dess gränser (anonymChatt, anonymtak) är de riktiga filerna.
 */
import { test } from "node:test";
import assert from "node:assert/strict";
import { registerHooks } from "node:module";

const STUBBAR: Record<string, string> = {
  "next/server": "export class NextRequest {}",
  "@/lib/tenants": "export function getTenant(slug) { return slug === 'snajp' ? { slug } : undefined; }",
  "../_lib":
    "export async function proxyToBackend(path, init, tenant) { globalThis.__vidare = { path, init, tenant };" +
    " return new Response(JSON.stringify({ job_id: 'jobb-1' }), { status: 200 }); }"
};

const RIKTIGA: Record<string, string> = {
  "@/lib/snajp/anonymChatt": new URL("./anonymChatt.ts", import.meta.url).href,
  "@/lib/snajp/anonymtak": new URL("./anonymtak.ts", import.meta.url).href
};

registerHooks({
  resolve(specifier, context, nextResolve) {
    if (specifier in STUBBAR) return { url: `stub:${specifier}`, shortCircuit: true };
    if (specifier in RIKTIGA) return { url: RIKTIGA[specifier], shortCircuit: true };
    return nextResolve(specifier, context);
  },
  load(url, context, nextLoad) {
    if (url.startsWith("stub:")) {
      return { format: "module", source: STUBBAR[url.slice(5)], shortCircuit: true };
    }
    return nextLoad(url, context);
  }
});

const vag = await import("../../app/api/snajp-support/chat/route.ts");

type Vidare = { path: string; init: { method: string; body: string }; tenant: string | null };
const global = globalThis as unknown as { __vidare?: Vidare };

async function posta(text: string): Promise<{ svar: Response; vidare: Vidare | undefined }> {
  delete global.__vidare;
  const svar: Response = await vag.POST({ text: async () => text, headers: new Headers() } as never);
  return { svar, vidare: global.__vidare };
}

const SESSION = "0b6c2a51-1d2e-4c58-9f3a-7c1f0f4f8a10@session.snajp.se";
const KUNDADRESS = "vd@exempelkund.se";
const KUNDFALT = `"message":"Vilka ärenden har vi öppna?","tenant":"snajp","customer_email":"${KUNDADRESS}","arbetsyta":true,"is_test":true`;

/** Texten vägen får när webbläsaren skickat kroppen som UTF-16 (request.text() avkodar alltid UTF-8). */
const somUtf16 = (s: string) => new TextDecoder().decode(Buffer.from(s, "utf16le"));

test("en kropp som vägen inte kan läsa som ett JSON-objekt går inte vidare", async () => {
  const kroppar: Record<string, string> = {
    "NaN": `{${KUNDFALT},"n":NaN}`,
    "Infinity": `{${KUNDFALT},"n":-Infinity}`,
    "UTF-16": somUtf16(`{${KUNDFALT}}`),
    "byteordningsmärke": `﻿{${KUNDFALT}}`,
    "null": "null",
    "lista": `[{${KUNDFALT}}]`,
    "sträng": `"{${KUNDFALT}}"`,
    "trasig": "{inte json"
  };
  for (const [namn, text] of Object.entries(kroppar)) {
    const { svar, vidare } = await posta(text);
    assert.equal(vidare, undefined, `${namn}: inget får gå vidare`);
    assert.equal(svar.status, 400, namn);
    assert.equal((JSON.parse(await svar.text())).kod, "kunde_inte_starta", namn);
  }
});

test("det som går vidare är vägens egen läsning, inte besökarens text", async () => {
  // Samma nyckel två gånger: vägen läser den sista, och bara den går vidare.
  const { svar, vidare } = await posta(
    `{"message":"hej","tenant":"snajp","customer_email":"${KUNDADRESS}","customer_email":"${SESSION}"}`
  );
  assert.equal(svar.status, 200);
  assert.ok(vidare);
  assert.equal(vidare.init.body.includes(KUNDADRESS), false);
  assert.deepEqual(JSON.parse(vidare.init.body), { message: "hej", tenant: "snajp", customer_email: SESSION });
});

test("en nyckel skriven med escapetecken prövas som den nyckel den är", async () => {
  for (const text of [
    `{"message":"hej","tenant":"snajp","customer\\u005femail":"${KUNDADRESS}"}`,
    `{"message":"hej","tenant":"snajp","customer_email":"${SESSION}","arbets\\u0079ta":true}`
  ]) {
    const { svar, vidare } = await posta(text);
    if (vidare) {
      const skickat = JSON.parse(vidare.init.body);
      assert.equal("arbetsyta" in skickat, false, text);
      assert.equal(skickat.customer_email, SESSION, text);
      assert.equal(vidare.init.body.includes("\\u"), false, text);
    } else {
      assert.equal(svar.status, 422, text);
    }
  }
});

test("en giltig fråga från hörnets publika chatt går vidare som förut", async () => {
  const fraga = { message: "Vad kostar Snajp?", channel: "web", customer_email: SESSION, customer_name: "Webbesökare", tenant: "snajp", attachments: [] };
  const { svar, vidare } = await posta(JSON.stringify(fraga));
  assert.equal(svar.status, 200);
  assert.ok(vidare);
  assert.equal(vidare.path, "/api/chat");
  assert.deepEqual(JSON.parse(vidare.init.body), fraga);
});
