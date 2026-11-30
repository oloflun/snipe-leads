/**
 * Widgetens uppslag och domänlista. Kör: node --test "lib/tenants/*.test.ts"
 *
 * Två kontrakt som inte får glida:
 *  - den publika nyckeln är enda vägen in i /embed, och en okänd nyckel
 *    ger null (→ 404 och frame-ancestors 'none'),
 *  - allowlisten renderas som en giltig CSP-rad med 'self' först, så att
 *    vår egen testsida alltid kan bädda in widgeten.
 */
import { test } from "node:test";
import assert from "node:assert/strict";
import {
  absolutAdress,
  corsOrigin,
  frameAncestors,
  hittaTenantMedPublicKey,
  tolkaExtraOrigins,
  widgetKonfig
} from "./widget.ts";
import { livrustning } from "./livrustning.ts";

const alla = [livrustning];

function getTenantByPublicKey(nyckel: string | null | undefined) {
  return hittaTenantMedPublicKey(alla, nyckel);
}

test("Livrustnings publika nyckel löser till Livrustning", () => {
  const tenant = getTenantByPublicKey(livrustning.publicKey);
  assert.equal(tenant?.slug, "livrustning");
});

test("okänd, tom eller saknad nyckel ger null", () => {
  assert.equal(getTenantByPublicKey("pk_paahittad_000000"), null);
  assert.equal(getTenantByPublicKey(""), null);
  assert.equal(getTenantByPublicKey(null), null);
  assert.equal(getTenantByPublicKey(undefined), null);
});

test("en slug är INTE en nyckel — /embed ska inte gå att gissa via kundnamn", () => {
  assert.equal(getTenantByPublicKey("livrustning"), null);
});

test("frame-ancestors bär 'self' plus kundens domäner", () => {
  const rad = frameAncestors(livrustning);
  assert.ok(rad.startsWith("frame-ancestors 'self' "));
  assert.ok(rad.includes("https://livrustning.se"));
  assert.ok(rad.includes("https://www.livrustning.se"));
});

test("okänd tenant ger 'none' — sidan ska inte ens renderas i främmande ram", () => {
  assert.equal(frameAncestors(null), "frame-ancestors 'none'");
});

test("en tenant utan publicKey ger 'none' även om objektet finns", () => {
  const utanNyckel = { ...livrustning, publicKey: undefined };
  assert.equal(frameAncestors(utanNyckel), "frame-ancestors 'none'");
});

// -- Inställningarna till widget.js och domänlistan (2026-11-30) -------------

test("förhandssajten på vercel.app står i Livrustnings lista", () => {
  assert.ok(frameAncestors(livrustning).includes("https://livrustning.vercel.app"));
});

test("extra origins släpper bara igenom fullständiga http(s)-origins", () => {
  assert.deepEqual(
    tolkaExtraOrigins("http://localhost:3002, https://livrustning-widget.vercel.app"),
    ["http://localhost:3002", "https://livrustning-widget.vercel.app"]
  );
  // Sökväg, jokertecken, CSP-nyckelord och tomt får aldrig nå ett svarshuvud.
  assert.deepEqual(tolkaExtraOrigins("https://a.se/sida, https://*.vercel.app, 'unsafe-inline', *, ,"), []);
  assert.deepEqual(tolkaExtraOrigins(undefined), []);
  assert.deepEqual(tolkaExtraOrigins(""), []);
});

test("extra origins läggs efter kundens egna, och aldrig på en okänd nyckel", () => {
  const rad = frameAncestors(livrustning, ["http://localhost:3002"]);
  assert.ok(rad.startsWith("frame-ancestors 'self' https://livrustning.se"));
  assert.ok(rad.endsWith(" http://localhost:3002"));
  assert.equal(frameAncestors(null, ["http://localhost:3002"]), "frame-ancestors 'none'");
});

test("CORS: bara ett ursprung som står i listan får sitt eget namn tillbaka", () => {
  assert.equal(corsOrigin(livrustning, "https://livrustning.vercel.app"), "https://livrustning.vercel.app");
  assert.equal(corsOrigin(livrustning, "https://www.livrustning.se"), "https://www.livrustning.se");
  // Främmande sajt, snarlik domän, saknat ursprung och okänd kund.
  assert.equal(corsOrigin(livrustning, "https://elak.example"), null);
  assert.equal(corsOrigin(livrustning, "https://livrustning.se.elak.example"), null);
  assert.equal(corsOrigin(livrustning, null), null);
  assert.equal(corsOrigin(null, "https://livrustning.se"), null);
  // Utvecklingsursprung gäller bara när anroparen skickar med dem.
  assert.equal(corsOrigin(livrustning, "http://localhost:3002"), null);
  assert.equal(corsOrigin(livrustning, "http://localhost:3002", ["http://localhost:3002"]), "http://localhost:3002");
});

test("inställningarna bär färg, namn och kontaktvägar, men ingen nyckel och ingen slug", () => {
  const konfig = widgetKonfig(livrustning);
  assert.equal(konfig.namn, "Nice To Be Alive");
  assert.match(konfig.farg, /^oklch\(.+\)$/);
  assert.match(konfig.fargText, /^oklch\(.+\)$/);
  assert.equal(konfig.kontakt.epost, livrustning.company.email);
  assert.equal(konfig.kontakt.telefon, livrustning.company.phones[0]);
  assert.equal(konfig.kontakt.sida, "/kontakt");
  // Raden ovanför knappen är kundens egen, och Livrustning har ingen inbjudan.
  assert.equal(konfig.etikett, "Behöver du hjälp?");
  assert.equal(konfig.inbjudan, undefined);
  assert.equal(widgetKonfig({ ...livrustning, widgetEtikett: undefined }).etikett, undefined);
  const ra = JSON.stringify(konfig);
  assert.ok(!ra.includes(livrustning.supportKeyEnv), "namnet på nyckelvariabeln får inte följa med");
  assert.ok(!ra.includes(livrustning.publicKey ?? "saknas"), "nyckeln står redan i snippet:et, inte här");
  assert.ok(!ra.includes('"slug"'));
});

test("en sökväg räknas från sajten widgeten ligger på, en hel adress står kvar", () => {
  assert.equal(
    absolutAdress("/integritetspolicy", "https://livrustning.vercel.app"),
    "https://livrustning.vercel.app/integritetspolicy"
  );
  assert.equal(absolutAdress("https://kund.se/policy", "https://annan.se"), "https://kund.se/policy");
  assert.equal(absolutAdress("javascript:alert(1)", "https://kund.se"), undefined);
  assert.equal(absolutAdress(undefined, "https://kund.se"), undefined);
});
