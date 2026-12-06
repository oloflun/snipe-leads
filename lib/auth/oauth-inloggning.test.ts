/**
 * Inloggning med Google och Microsoft (`signInWithOAuth` i lib/actions/auth.ts).
 *
 * Felet som verifieringen 2026-12-03 hittade (docs/crm/KOPPLINGAR-VERIFIERING-2026-12-03.md):
 * åtgärden svarade med `/api/auth/signin/<provider>?callbackUrl=…`, och klienten
 * öppnade den med `window.location.assign`, alltså GET. Auth.js 5 tar inte emot en
 * leverantörsinloggning med GET: den kastar UnknownAction och leder till
 * `/login?error=Configuration`. Knapparna Fortsätt med Google och Fortsätt med
 * Microsoft kom därför aldrig fram till leverantören.
 *
 * Testet kör Auth.js egen kärna med en påhittad OAuth-leverantör på en .test-adress,
 * så att inget anrop lämnar maskinen, och prövar sedan att åtgärden går den väg som
 * fungerar (`signIn(…, { redirect: false })`, som gör POST internt).
 */
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { test } from "node:test";
import { Auth } from "@auth/core";

const LEVERANTOR = {
  id: "lev",
  name: "Leverantör",
  type: "oauth" as const,
  clientId: "klient",
  clientSecret: "hemlighet",
  checks: ["pkce", "state"] as ("pkce" | "state")[],
  authorization: { url: "https://idp.exempel.test/auth", params: { scope: "openid" } },
  token: "https://idp.exempel.test/token",
  userinfo: "https://idp.exempel.test/me",
  profile: (p: Record<string, string>) => ({ id: p.sub })
};

const KONFIG = {
  providers: [LEVERANTOR],
  // Samma sidor som lib/auth.ts.
  pages: { signIn: "/login", error: "/login" },
  trustHost: true,
  secret: "x".repeat(32),
  basePath: "/api/auth",
  logger: { error() {}, warn() {}, debug() {} }
};

test("Auth.js leder en leverantörsinloggning med GET till felsidan, inte till leverantören", async () => {
  const svar = await Auth(new Request("http://localhost:3000/api/auth/signin/lev?callbackUrl=%2Fdashboard"), KONFIG);
  const mal = svar.headers.get("location") ?? "";
  assert.match(mal, /\/login\?error=Configuration$/);
  assert.doesNotMatch(mal, /idp\.exempel\.test/);
});

test("med POST och CSRF-token går samma inloggning till leverantören med state och PKCE", async () => {
  const csrf = await Auth(new Request("http://localhost:3000/api/auth/csrf"), KONFIG);
  // `.catch()` direkt efter `.json()`: INV-API-001 (ett svar kan sakna kropp). Testet faller då på tokenen nedan.
  const { csrfToken } = (await csrf.json().catch(() => ({ csrfToken: "" }))) as { csrfToken: string };
  assert.ok(csrfToken, "Auth.js gav ingen CSRF-token");
  const kakor = csrf.headers.getSetCookie().map((k) => k.split(";")[0]).join("; ");
  const svar = await Auth(
    new Request("http://localhost:3000/api/auth/signin/lev", {
      method: "POST",
      headers: { "content-type": "application/x-www-form-urlencoded", cookie: kakor },
      body: new URLSearchParams({ csrfToken, callbackUrl: "/dashboard" })
    }),
    KONFIG
  );
  const mal = new URL(svar.headers.get("location") ?? "http://saknas.test");
  assert.equal(mal.origin, "https://idp.exempel.test");
  assert.equal(mal.searchParams.get("redirect_uri"), "http://localhost:3000/api/auth/callback/lev");
  assert.ok(mal.searchParams.get("state"));
  assert.ok(mal.searchParams.get("code_challenge"));
});

test("signInWithOAuth låter Auth.js räkna ut adressen i stället för att svara med en GET-adress", () => {
  const kalla = readFileSync(new URL("../actions/auth.ts", import.meta.url), "utf8");
  const start = kalla.indexOf("export async function signInWithOAuth(");
  assert.ok(start >= 0, "signInWithOAuth finns inte längre i lib/actions/auth.ts");
  const slut = kalla.indexOf("\n}\n", start);
  const kropp = kalla.slice(start, slut);
  assert.doesNotMatch(kropp, /url:\s*`\/api\/auth\/signin\//, "åtgärden bygger en GET-adress till /api/auth/signin igen");
  assert.match(kropp, /signIn\(providerId, \{[^}]*redirect: false[^}]*\}\)/);
  assert.match(kropp, /redirectTo: sakerNasta\(nextPath\)/);
});

test("inloggning med leverantör tömmer inbjudans kaka, också för ett konto som redan finns (andra granskningen av P11)", () => {
  const kalla = readFileSync(new URL("../auth.ts", import.meta.url), "utf8");
  const las = kalla.slice(kalla.indexOf("async function inbjudanUrKakan"), kalla.indexOf("async function upsertOAuthUser"));
  assert.match(las, /\.delete\(INBJUDNINGSKAKA\)/, "kakan ligger kvar efter inloggningen");
  const upsert = kalla.slice(kalla.indexOf("async function upsertOAuthUser"));
  const lasning = upsert.indexOf("await inbjudanUrKakan()");
  assert.ok(lasning > 0, "upsertOAuthUser läser inte kakan");
  assert.ok(lasning < upsert.indexOf("findUserByEmail("), "kakan töms först när kontot är nytt");
});
