/**
 * Den egna fotens text i förhandsvisningen (lib/crm/signaturfot.ts: byggEgenFot), samma
 * form som backendens utskicksfot.bygg_fot med `egen` (tests/leads/test_egen_fot.py).
 */
import assert from "node:assert/strict";
import { test } from "node:test";
import { fotrader } from "./iris/mejl.ts";
import { byggEgenFot, likaFot } from "./signaturfot.ts";

// Luften runt raden byggs utan dubbla mellanslag i källtexten (scripts/granska_ui_texter.py).
const LUFT = " ".repeat(2);
const DELAR = { text: `Exempelbolaget AB, org.nr 556000-0000\n\n${LUFT}Vi skriver bara till företag.${LUFT}`, policytext: "Så hanterar vi personuppgifter:", avregistreringstext: "Slipp fler mejl" };
const MED = { policyUrl: "https://exempelbolaget.se/integritet", provlank: "https://snajp.se/a/prov" };

test("raderna först, sedan de två länkarna med kundens text", () => {
  assert.equal(
    byggEgenFot(DELAR, { ...MED, sprak: "sv" }),
    ["--", "Exempelbolaget AB, org.nr 556000-0000", "Vi skriver bara till företag.", "Så hanterar vi personuppgifter: https://exempelbolaget.se/integritet", "Slipp fler mejl: https://snajp.se/a/prov"].join("\n")
  );
  assert.ok(byggEgenFot(DELAR, { ...MED, sprak: "en" }).endsWith("https://snajp.se/a/prov?l=en"));
});

test("förhandsvisningen visar länktexterna, aldrig adresserna", () => {
  const rader = fotrader(byggEgenFot(DELAR, { ...MED, sprak: "sv" }));
  assert.deepEqual(rader.slice(2), [
    { text: "Så hanterar vi personuppgifter", href: "https://exempelbolaget.se/integritet" },
    { text: "Slipp fler mejl", href: "https://snajp.se/a/prov", avregistrering: true }
  ]);
});

test("blanksteg och tomma rader är ingen ändring", () => {
  assert.equal(likaFot(DELAR, { text: "Exempelbolaget AB, org.nr 556000-0000\nVi skriver bara till företag.", policytext: " Så hanterar vi personuppgifter:", avregistreringstext: "Slipp fler mejl " }), true);
  assert.equal(likaFot(DELAR, { ...DELAR, avregistreringstext: "Avregistrera" }), false);
});
