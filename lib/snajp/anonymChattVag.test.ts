/**
 * Den publika chattvägen, körd som den är. Kör: node --test lib/snajp/anonymChattVag.test.ts
 *
 * anonymChatt.test.ts prövar listan och rensningen. Det här testet kör själva
 * vägen (app/api/snajp-support/chat/route.ts) och läser vad den skickar
 * vidare: det är där en besökares begäran möter backenden, och där
 * `is_test` gick igenom orörd fram till 2026-12-01.
 *
 * Vägen importerar "next/server", "@/…" och "../_lib", som nodens testkörare
 * inte löser. Krokarna pekar proxyn på en stubbe som spelar in anropet;
 * rensningen är den riktiga filen.
 */
import { test } from "node:test";
import assert from "node:assert/strict";
import { registerHooks } from "node:module";

const STUBBAR: Record<string, string> = {
  "next/server": "export class NextRequest {}",
  // Kundregistret: en känd slug är en registrerad kund, allt annat är demochatten.
  "@/lib/tenants": "export function getTenant(slug) { return slug === 'livrustning' || slug === 'snajp' ? { slug } : undefined; }",
  "../_lib":
    "export async function proxyToBackend(path, init, tenant) { globalThis.__vidare = { path, init, tenant };" +
    " return new Response(JSON.stringify({ job_id: 'jobb-1' }), { status: 200 }); }"
};

const RIKTIGA: Record<string, string> = {
  "@/lib/snajp/anonymChatt": new URL("./anonymChatt.ts", import.meta.url).href,
  // Vägens egna skydd före backenden (ursprung, skurspärr, storlekstak): de riktiga, inga stubbar.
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

/** Anropar vägen med en kropp och svarar med svaret och det som gick vidare (om något gjorde det). */
async function posta(kropp: string, huvuden: Record<string, string> = {}): Promise<{ svar: Response; vidare: Vidare | undefined }> {
  delete global.__vidare;
  const svar: Response = await vag.POST({ text: async () => kropp, headers: new Headers(huvuden) } as never);
  return { svar, vidare: global.__vidare };
}

const SESSION = "0b6c2a51-1d2e-4c58-9f3a-7c1f0f4f8a10";
/** Det chattfönstret skickar för en besökare (components/snajp/SupportChat.tsx). */
const BESOKARE = {
  message: "Vad kostar Snajp?",
  channel: "web",
  customer_email: `${SESSION}@session.snajp.se`,
  customer_name: "Webbesökare",
  session_key: SESSION,
  tenant: "snajp",
  attachments: [],
  klient_id: "3f1c9a52-7b0e-4d11-8a6f-2e5d7c9b1a04",
  is_test: false
};

test("det en besökare inte får sätta når aldrig backenden", async () => {
  const { svar, vidare } = await posta(
    JSON.stringify({ ...BESOKARE, is_test: true, arbetsyta: true, sida: "/dashboard/leads/alla" })
  );
  assert.equal(svar.status, 200);
  assert.ok(vidare, "begäran ska gå vidare till backenden");
  assert.equal(vidare.path, "/api/chat");
  assert.equal(vidare.init.method, "POST");
  assert.equal(vidare.tenant, "snajp");
  const skickat = JSON.parse(vidare.init.body);
  for (const falt of ["is_test", "arbetsyta", "sida"]) {
    assert.equal(falt in skickat, false, `${falt} ska inte gå vidare`);
  }
  const { is_test: _bort, ...resten } = BESOKARE;
  assert.deepEqual(skickat, resten);
});

test("chattfönstrets vanliga fråga går vidare med allt utom märkningen", async () => {
  const { vidare } = await posta(JSON.stringify(BESOKARE));
  assert.ok(vidare);
  const skickat = JSON.parse(vidare.init.body);
  assert.equal("is_test" in skickat, false);
  assert.equal(skickat.message, BESOKARE.message);
  assert.equal(skickat.customer_email, BESOKARE.customer_email);
  assert.deepEqual(skickat.attachments, []);
});

test("en begäran utan fälten skickas vidare som den kom", async () => {
  const kropp = JSON.stringify({ message: "hej", tenant: "demo" });
  const { vidare } = await posta(kropp);
  assert.ok(vidare);
  assert.equal(vidare.init.body, kropp);
  assert.equal(vidare.tenant, "demo");
});

test("en riktig mejladress avvisas innan något går vidare", async () => {
  const { svar, vidare } = await posta(
    JSON.stringify({ ...BESOKARE, customer_email: "kund@exempel.se", is_test: true })
  );
  assert.equal(svar.status, 422);
  assert.equal(vidare, undefined);
});

test("ogiltig JSON avvisas i vägen och går aldrig vidare (startchattGrans.test.ts prövar fler former)", async () => {
  const { svar, vidare } = await posta("{inte json");
  assert.equal(svar.status, 400);
  assert.equal(vidare, undefined);
});

test("en främmande sida får inte ställa frågor genom besökarens webbläsare", async () => {
  const { svar, vidare } = await posta(JSON.stringify(BESOKARE), { origin: "https://annan-sajt.example", host: "www.snajp.se" });
  assert.equal(svar.status, 403);
  assert.equal(vidare, undefined);
});

test("chattfönstrets id per meddelande går vidare, så att ett omförsök inte svaras två gånger", async () => {
  const { vidare } = await posta(JSON.stringify(BESOKARE), { origin: "https://www.snajp.se", host: "www.snajp.se" });
  assert.ok(vidare);
  assert.equal(JSON.parse(vidare.init.body).klient_id, BESOKARE.klient_id);
});

test("varje fråga som går vidare bär den anonyma vägens märke, också utan klientadress", async () => {
  // Backenden (snajp-support/app/api/chat.py) prövar själv adressen och fälten för
  // frågor med märket. Utan kantproxyns adress och för en registrerad kund fanns annars inget.
  for (const huvuden of [{}, { "x-real-ip": "203.0.113.7" }] as Record<string, string>[]) {
    const { vidare } = await posta(JSON.stringify(BESOKARE), huvuden);
    assert.ok(vidare, "begäran ska gå vidare till backenden");
    const skickade = new Headers((vidare.init as RequestInit).headers);
    assert.equal(skickade.get("x-snajp-anonym"), "1");
    assert.equal(skickade.get("x-snajp-user"), null);
  }
});
