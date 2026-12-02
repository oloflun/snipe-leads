/**
 * Inloggningen och återställningen i CRM:ets form (steg 5.17).
 * Kör: node --test lib/crm/inloggning.test.ts
 */
import { test } from "node:test";
import assert from "node:assert/strict";

import { SPARRKOD, TVAFAKTOR_FEL, TVAFAKTOR_KRAVS } from "../auth/sparrkod.ts";
import {
  KONTOTEXT,
  adressbesked,
  arEpost,
  forstaFel,
  kraverKod,
  lageUrAdress,
  ordagrant,
  svarsfel,
  valideraInloggning,
  valideraKod,
  valideraNyttLosenord
} from "./inloggning.ts";

test("alla fel visas på en gång, i fältens ordning", () => {
  const fel = valideraInloggning("signup", { namn: " ", epost: "inte-en-adress", losenord: "kort" });
  assert.deepEqual(Object.keys(fel), ["namn", "epost", "losenord"]);
  assert.equal(fel.losenord, KONTOTEXT.felLosenordKort);
  assert.equal(forstaFel(fel, ["namn", "epost", "losenord", "kod"]), "namn");
});

test("inloggningen kräver inget namn och ingen längd, bara ett lösenord", () => {
  assert.deepEqual(valideraInloggning("login", { namn: "", epost: "kim@exempel.test", losenord: "x" }), {});
  assert.equal(valideraInloggning("login", { namn: "", epost: "kim@exempel.test", losenord: "" }).losenord, KONTOTEXT.felLosenordTomt);
});

test("återställningen prövar bara adressen", () => {
  assert.deepEqual(valideraInloggning("reset", { namn: "", epost: "kim@exempel.test", losenord: "" }), {});
  assert.equal(valideraInloggning("reset", { namn: "", epost: "", losenord: "" }).epost, KONTOTEXT.felEpost);
});

test("adressens form är dagens: x@y.z, utan blanksteg", () => {
  assert.ok(arEpost(" kim@exempel.test "));
  assert.ok(!arEpost("kim@exempel"));
  assert.ok(!arEpost("kim exempel@bolag.test"));
});

test("spärren och tvåstegskoden skrivs på sidans språk, annat ordagrant", () => {
  assert.equal(svarsfel({ kod: SPARRKOD }, KONTOTEXT.inloggningFel), KONTOTEXT.forMangaForsok);
  assert.equal(svarsfel({ kod: TVAFAKTOR_FEL }, KONTOTEXT.inloggningFel), KONTOTEXT.tvaFel);
  assert.deepEqual(svarsfel({ error: "Fel e-postadress eller lösenord." }, KONTOTEXT.inloggningFel), {
    sv: "Fel e-postadress eller lösenord.",
    en: "Fel e-postadress eller lösenord."
  });
  assert.equal(svarsfel({}, KONTOTEXT.inloggningFel), KONTOTEXT.inloggningFel);
  assert.equal(ordagrant(undefined, KONTOTEXT.bytt), KONTOTEXT.bytt);
  assert.ok(kraverKod({ kod: TVAFAKTOR_KRAVS }));
  assert.ok(!kraverKod({ kod: SPARRKOD }));
});

test("adressfältets besked och läge", () => {
  assert.equal(adressbesked("auth_callback_failed", null), KONTOTEXT.lankFel);
  assert.equal(adressbesked(null, SPARRKOD), KONTOTEXT.forMangaForsok);
  assert.equal(adressbesked(null, null), null);
  assert.equal(lageUrAdress("signup"), "signup");
  assert.equal(lageUrAdress("reset"), "login");
  assert.equal(lageUrAdress(null), "login");
});

test("kodsteget och det nya lösenordet", () => {
  assert.equal(valideraKod("  ").kod, KONTOTEXT.felKodTom);
  assert.deepEqual(valideraKod("123456"), {});
  assert.equal(valideraNyttLosenord("kort", "kort").losenord, KONTOTEXT.felLosenordKort);
  assert.equal(valideraNyttLosenord("tillrackligt", "annat-ord").upprepa, KONTOTEXT.felOlika);
  assert.deepEqual(valideraNyttLosenord("tillrackligt", "tillrackligt"), {});
});
