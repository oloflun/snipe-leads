/**
 * Den egna fotens text i förhandsvisningen (lib/crm/signaturfot.ts: byggEgenFot), samma
 * form som backendens utskicksfot.bygg_fot med `egen` (tests/leads/test_egen_fot.py).
 */
import assert from "node:assert/strict";
import { test } from "node:test";
import { fotrader } from "./iris/mejl.ts";
import { byggEgenFot, fotensRader, fotexempel, likaFot } from "./signaturfot.ts";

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

test("inmatning i olika format ger samma rader som backenden sparar", () => {
  // Windows-radbrytningar, tabbar, Words radavgränsare och fotens egen avgränsare som rad.
  const text = ["BUDDY" + " ".repeat(3) + "AB\r", "\r", "Stigbergstorget 1,\t41463 Göteborg\r", "--", " -- ", "---", `Rad två${String.fromCharCode(0x2028)}Rad tre${String.fromCharCode(0x85)}Rad fyra`].join("\n");
  assert.deepEqual(fotensRader(text), ["BUDDY AB", "Stigbergstorget 1, 41463 Göteborg", "Rad två", "Rad tre", "Rad fyra"]);
  assert.deepEqual(fotensRader(""), []);
});

test("länktexter med kolon, frågetecken och radbrytning håller ihop", () => {
  const fot = byggEgenFot(
    { text: "Buddy AB", policytext: " Policy:\tför personuppgifter:: ", avregistreringstext: "Avsluta: klicka här\r\nnu?" },
    { ...MED, sprak: "sv" }
  );
  assert.deepEqual(fotrader(fot).slice(1), [
    { text: "Policy: för personuppgifter", href: "https://exempelbolaget.se/integritet" },
    { text: "Avsluta: klicka här nu?", href: "https://snajp.se/a/prov", avregistrering: true }
  ]);
});

test("det kunden skriver blir aldrig kod eller en egen länk till avregistreringen", () => {
  const fot = byggEgenFot({ text: "Buddy AB <b>fet</b> & co\nLäs mer: https://buddy.se/om-oss", policytext: "Integritetspolicy", avregistreringstext: "Avregistrera" }, { ...MED, sprak: "sv" });
  const rader = fotrader(fot);
  assert.deepEqual(rader[0], { text: "Buddy AB <b>fet</b> & co" });
  assert.deepEqual(rader[1], { text: "Läs mer", href: "https://buddy.se/om-oss" });
  assert.equal(rader.filter((r) => r.avregistrering).length, 1);
});

test("exemplet med stycket till namngivna personer syns också hos en kund med den korta foten", () => {
  const hel = "--|Buddy AB|Du får mejlet därför att …|Policy|Avregistrera";
  const utanStycket = "--|Buddy AB|Policy|Avregistrera";
  // Snajps fot: till en namngiven person med stycket, till info@ utan.
  assert.equal(fotexempel(hel, utanStycket, hel), "tva");
  // Den korta foten: samma till alla. Den hela visas under, så att stycket går att se.
  assert.equal(fotexempel(utanStycket, utanStycket, hel), "kort");
  // Ett äldre svar utan den hela foten: ett exempel, som förut.
  assert.equal(fotexempel(utanStycket, utanStycket, ""), "en");
  assert.equal(fotexempel(hel, "", hel), "en");
});
