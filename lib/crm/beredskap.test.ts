/**
 * Redo att skicka (P1): beredskapens logik. Kör: node --test "lib/**\/*.test.ts"
 *
 * Buddy (2026-12-04) fastnade på en spärr som ingen yta nämnde. Kraven kommer
 * från backenden; här prövas vart de leder och vad som stänger Godkänn.
 */
import { test } from "node:test";
import assert from "node:assert/strict";

import { komIgangKrav, kravHref, kundenHarKravKvar, stangerGodkann, stopparAlla, stopparPersonliga, type Beredskap, type Krav } from "./beredskap.ts";

const L = (sv: string) => ({ sv, en: `${sv} (en)` });

function krav(nyckel: string, mer: Partial<Krav> = {}): Krav {
  return {
    nyckel,
    slag: "krav",
    uppfyllt: false,
    stoppar: null,
    galler: null,
    rubrik: L(nyckel),
    lage: L(nyckel),
    atgard: null,
    atgardas_av: "kund",
    falt: null,
    ...mer
  };
}

const policy = krav("policylank", {
  stoppar: "personlig",
  atgard: { etikett: L("Fyll i"), sektion: "foretaget", flik: null, ankare: "kund-policy" },
  falt: "policy_url"
});

test("åtgärden leder till sektionen, fliken och fältet", () => {
  assert.equal(kravHref(policy, "/dashboard", ["leads"]), "/dashboard/installningar/foretaget#kund-policy");
  const signatur = krav("signatur", { atgard: { etikett: L("x"), sektion: "iris", flik: "utskick", ankare: "iris-signatur" } });
  assert.equal(kravHref(signatur, "/forhandsvisning/crm", ["leads"]), "/forhandsvisning/crm/installningar/iris?flik=utskick#iris-signatur");
});

test("en sektion arbetsytan inte har ger ingen länk, och Snajps krav ingen åtgärd", () => {
  const regler = krav("regler", { atgard: { etikett: L("Öppna"), sektion: "kundtjanst", flik: null, ankare: null } });
  assert.equal(kravHref(regler, "/dashboard", ["leads"]), null);
  assert.equal(kravHref(regler, "/dashboard", ["leads", "support"]), "/dashboard/installningar/kundtjanst");
  // P2: svarsvägen åtgärdas på sidan Mejl, som finns med Leads eller Support.
  const svarsvag = krav("svarsvag", { atgardas_av: "agare", atgard: { etikett: L("Ange"), sektion: "mejl", flik: null, ankare: "mejl-svar" } });
  assert.equal(kravHref(svarsvag, "/dashboard", ["leads"]), "/dashboard/installningar/mejl#mejl-svar");
  assert.equal(kravHref(krav("fot", { atgardas_av: "snajp" }), "/dashboard", ["leads"]), null);
});

test("stopparAlla och stopparPersonliga skiljer namnet från policylänken", () => {
  const b: Beredskap = { redo: false, krav: [krav("foretagsnamn", { stoppar: "alla" }), policy, krav("autopilot", { slag: "info" })] };
  assert.deepEqual(stopparAlla(b).map((k) => k.nyckel), ["foretagsnamn"]);
  assert.deepEqual(stopparPersonliga(b).map((k) => k.nyckel), ["policylank"]);
  assert.deepEqual(stopparAlla(null), []);
});

test("Godkänn stängs bara av krav som gäller utkastets mottagare, aldrig av testläget", () => {
  const b: Beredskap = {
    redo: false,
    krav: [{ ...policy, galler: true }, krav("testlage", { stoppar: "alla", galler: true }), krav("signatur", { galler: false })]
  };
  assert.deepEqual(stangerGodkann(b).map((k) => k.nyckel), ["policylank"]);
  assert.deepEqual(stangerGodkann({ redo: true, krav: [{ ...policy, galler: false }] }), []);
});

test("Kom igång visar namnet och policylänken och står kvar tills båda är ifyllda", () => {
  const namn = krav("foretagsnamn", { uppfyllt: true });
  const b: Beredskap = { redo: true, krav: [namn, policy, krav("signatur"), krav("testlage", { stoppar: "alla" })] };
  assert.deepEqual(komIgangKrav(b).map((k) => k.nyckel), ["foretagsnamn", "policylank"]);
  assert.equal(kundenHarKravKvar(b), true);
  assert.equal(kundenHarKravKvar({ redo: true, krav: [namn, { ...policy, uppfyllt: true, stoppar: null }] }), false);
  // Ett platshållarnamn stoppar inte men är inte ifyllt.
  assert.equal(kundenHarKravKvar({ redo: true, krav: [krav("foretagsnamn"), { ...policy, uppfyllt: true }] }), true);
  assert.equal(kundenHarKravKvar(null), false);
});
