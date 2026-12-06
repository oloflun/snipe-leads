/**
 * Inbjudan som mejl (planen P11 steg 7). Kör: node --test lib/inbjudan.test.ts
 *
 * Inget mejl lämnar testet: sändaren är en stubbe som sparar det den fått.
 */
import assert from "node:assert/strict";
import test from "node:test";

import { inbjudningsmejl, skickaInbjudan, type Inbjudningsuppgifter } from "./inbjudan.ts";

const UPPGIFTER: Inbjudningsuppgifter = {
  arbetsyta: "Exempelbolaget AB",
  inbjudare: "Kim Exempel",
  roll: "saljare",
  bas: "https://app.exempelbolaget.test/"
};

test("mejlet säger vem, vart och som vad, på båda språken", () => {
  const m = inbjudningsmejl(UPPGIFTER);
  assert.equal(m.amne, "Inbjudan till Exempelbolaget AB i Snajp / Invitation to Exempelbolaget AB on Snajp");
  assert.match(m.brodtext, /Kim Exempel har bjudit in dig till arbetsytan Exempelbolaget AB i Snajp, som säljare\./);
  assert.match(m.brodtext, /Kim Exempel has invited you to the workspace Exempelbolaget AB on Snajp, as sales\./);
  assert.equal(m.lank, "https://app.exempelbolaget.test/login?mode=signup");
  assert.equal(m.brodtext.split(m.lank).length - 1, 2, "länken står i båda språkens stycke");
});

test("länken bär ingen adress och ingen token", () => {
  const m = inbjudningsmejl(UPPGIFTER);
  assert.doesNotMatch(m.lank, /@|token|email/);
});

test("utan namn på den som bjuder in sägs bara arbetsytan, och namn kan inte bryta raden", () => {
  const utan = inbjudningsmejl({ ...UPPGIFTER, inbjudare: null, roll: "viewer" });
  assert.match(utan.brodtext, /Du är inbjuden till arbetsytan Exempelbolaget AB i Snajp, som läsare\./);
  assert.match(utan.brodtext, /You are invited to the workspace Exempelbolaget AB on Snajp, as read only\./);
  const brutet = inbjudningsmejl({ ...UPPGIFTER, arbetsyta: "Exempel\r\nBcc: x@exempelbolaget.test", inbjudare: "Kim\nExempel" });
  assert.doesNotMatch(brutet.amne, /[\r\n]/);
  assert.match(brutet.brodtext, /Kim Exempel har bjudit in dig till arbetsytan Exempel Bcc: x@exempelbolaget\.test/);
});

test("ingen text har tankstreck", () => {
  for (const roll of ["admin", "saljare", "viewer"] as const) {
    const m = inbjudningsmejl({ ...UPPGIFTER, roll });
    assert.doesNotMatch(`${m.amne}\n${m.brodtext}`, /[–—]/);
  }
});

test("sändningen går genom stubben och säger utfallet utan att kasta", async () => {
  const skickat: { till: string; amne: string; brodtext: string }[] = [];
  const stubbe = async (m: { till: string; amne: string; brodtext: string }) => {
    skickat.push(m);
  };
  assert.equal(await skickaInbjudan("robin@exempelbolaget.test", UPPGIFTER, stubbe), "skickad");
  assert.equal(skickat.length, 1);
  assert.equal(skickat[0].till, "robin@exempelbolaget.test");
  assert.equal(skickat[0].amne, inbjudningsmejl(UPPGIFTER).amne);

  assert.equal(await skickaInbjudan("robin@exempelbolaget.test", UPPGIFTER, null), "utan_mailvag");
  const fel = async () => {
    throw new Error("nere");
  };
  assert.equal(await skickaInbjudan("robin@exempelbolaget.test", UPPGIFTER, fel), "fel");
  assert.equal(skickat.length, 1);
});
