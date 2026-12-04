/**
 * Konversationen i Skickat. Kör: node --test "lib/leads/*.test.ts"
 */
import { test } from "node:test";
import assert from "node:assert/strict";
import { annanAvsandare, delaCitat, mottagareVid, senasteSvar, type KonversationsMejl } from "./konversation.ts";

test("svar utan citat är hela texten", () => {
  assert.deepEqual(delaCitat("Hej!\n\nLåter bra, ring mig.\n"), ["Hej!\n\nLåter bra, ring mig.", ""]);
});

test("Gmails svenska citatrad skiljer svaret från vårt mejl, även radbruten", () => {
  const body = "Ja tack.\n\nDen tors 22 okt. 2026 kl. 08:00 skrev Sebastian B <seb@snajp.se>:\n> Hej,\n> Hur säkerställer ni";
  assert.deepEqual(delaCitat(body), ["Ja tack.", "Den tors 22 okt. 2026 kl. 08:00 skrev Sebastian B <seb@snajp.se>:\n> Hej,\n> Hur säkerställer ni"]);
  const bruten = "Nej tack.\n\nOn Thu, Oct 22, 2026 at 8:00 AM Sebastian B <\nseb@snajp.se> wrote:\n\nHej,";
  assert.equal(delaCitat(bruten)[0], "Nej tack.");
});

test("citatrad utan Den först (Gmail i mobilen) räknas också, en vanlig kolonrad inte", () => {
  const body = "Toppen!\n\nHälsningar\nPer\n\n18 nov. 2026 kl. 12:56 skrev Kim Exempel <kim@exempel.test>:\n\n> Perfekt";
  assert.equal(delaCitat(body)[0], "Toppen!\n\nHälsningar\nPer");
  assert.equal(delaCitat("Hej,\n\nSå här skrev vi i avtalet:\nPunkt ett")[1], "");
});

test("Outlooks Från/Skickat-block och avdelaren räknas som citat", () => {
  assert.equal(delaCitat("Återkommer.\n\nFrån: Sebastian B\nSkickat: den 22 oktober 2026\nÄmne: Hej")[0], "Återkommer.");
  assert.equal(delaCitat("Tack!\n-----Ursprungligt meddelande-----\nHej,")[0], "Tack!");
});

test("ett svar som bara är citat visas helt, inte tomt", () => {
  assert.deepEqual(delaCitat("> Hej,\n> text"), ["> Hej,\n> text", ""]);
});

test("senaste svaret är det sista inkomna", () => {
  const k: KonversationsMejl[] = [
    { id: "1", direction: "outbound", subject: "Hej", body: "Hej!", sent_at: "2026-10-22T06:00:00Z" },
    { id: "2", direction: "inbound", subject: null, body: "Först", sent_at: "2026-10-22T09:00:00Z" },
    { id: "3", direction: "inbound", subject: null, body: "Sen", sent_at: "2026-10-23T09:00:00Z" }
  ];
  assert.equal(senasteSvar(k)?.id, "3");
  assert.equal(senasteSvar(undefined), null);
  assert.equal(senasteSvar([k[0]]), null);
});

test("ett svar från en annan person än kontakten visar avsändarens namn, annars adressen", () => {
  assert.equal(annanAvsandare({ avsandare_epost: "sara.prov@bolag.test", avsandare_namn: "Sara Prov" }, "info@bolag.test"), "Sara Prov");
  assert.equal(annanAvsandare({ avsandare_epost: "sara.prov@bolag.test", avsandare_namn: null }, "info@bolag.test"), "sara.prov@bolag.test");
  assert.equal(annanAvsandare({ avsandare_epost: "INFO@bolag.test", avsandare_namn: "Info" }, "info@bolag.test"), null);
  assert.equal(annanAvsandare({}, "info@bolag.test"), null);
});

test("vårt mejl visar den adress det gick till: svarsadressen efter att den sattes, annars kontakten", () => {
  const kontakt = "info@bolag.test";
  const handelser = [
    { typ: "svar", tid: "2026-12-01T10:00:00Z", detalj: {} },
    { typ: "svar", tid: "2026-12-02T10:00:00Z", detalj: { svarsadress: true, avsandare_epost: "sara@bolag.test" } },
    { typ: "svar", tid: "2026-12-03T10:00:00Z", detalj: { annan_adress: "funktionsadress", avsandare_epost: "ekonomi@bolag.test" } },
    { typ: "svar", tid: "2026-12-05T10:00:00Z", detalj: { svarsadress: true, avsandare_epost: "per@bolag.test" } }
  ];
  assert.equal(mottagareVid("2026-11-30T10:00:00Z", handelser, kontakt), kontakt);
  assert.equal(mottagareVid("2026-12-02T12:00:00Z", handelser, kontakt), "sara@bolag.test");
  assert.equal(mottagareVid("2026-12-04T12:00:00Z", handelser, kontakt), "sara@bolag.test");
  assert.equal(mottagareVid("2026-12-06T12:00:00Z", handelser, kontakt), "per@bolag.test");
  assert.equal(mottagareVid(null, handelser, kontakt), kontakt);
  assert.equal(mottagareVid("2026-12-06T12:00:00Z", [], null), null);
  // Ett svar som modellen sedan klassade som autosvar bytte aldrig adressen.
  const autosvar = [
    ...handelser,
    { typ: "svar", tid: "2026-12-07T10:00:00Z", detalj: { svarsadress: true, avsandare_epost: "borta@bolag.test" } },
    { typ: "klassad", tid: "2026-12-07T10:00:01Z", detalj: { klass: "autosvar" } }
  ];
  assert.equal(mottagareVid("2026-12-08T12:00:00Z", autosvar, kontakt), "per@bolag.test");
});
