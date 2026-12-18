/**
 * Chatten på startsidan, inkopplingen (uppgift 4.5). Kör: node --test lib/snajp/startchattYta.test.ts
 *
 * startchatt.test.ts prövar brytaren, valet och vägarna. Det här provet läser att
 * layouten tar hörnets läge ur serverns session och bara när brytaren är på, och att
 * hörnets anonyma panel är den publika chatten som aldrig öppnar hjälprutan.
 */
import { test } from "node:test";
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";

const las = (fil: string) => readFileSync(new URL(`../../${fil}`, import.meta.url), "utf8");

test("layouten tar hörnets läge ur serverns session och bara när brytaren är på", () => {
  const layout = las("app/layout.tsx");
  assert.match(layout, /const startlage = tenant \? null : await startchattForBesokaren\(\);/);
  assert.match(layout, /<ChattKnappPaSidan lage=\{startlage\.lage\} lasare=\{startlage\.lasare\} \/>/);
  const server = las("lib/snajp/startchattServer.ts");
  assert.match(server, /import "server-only";/);
  // Utan brytaren läses ingen session alls: sidan blir exakt som förut.
  assert.match(server, /if \(!chattHjalpPa\(\)\) return SOM_I_DAG;/);
  // Ett fel i uppslaget ger den publika chatten, aldrig hjälprutan.
  assert.match(server, /catch \{\s*return \{ lage: "anonym", lasare: false \};/);
});

test("hörnets anonyma panel är den publika chatten mot Snajp och öppnar aldrig hjälprutan", () => {
  const knapp = las("components/snajp/ChattKnapp.tsx");
  assert.match(knapp, /<SupportChat tenant="snajp" session=\{session\} layout="fyll" \/>/);
  // Hjälprutan monteras bara i läget hjalp, som layouten satt ur sessionen.
  assert.match(knapp, /if \(lage !== "hjalp"\) return <ChattKnapp inloggningslank=\{lage === "anonym"\} \/>;/);
  assert.match(knapp, /lage === "hjalp" && hjalpOppen \? <HjalpRuta plats="horn"/);
  // Länken till inloggningen syns bara i läget anonym, aldrig när brytaren är av.
  assert.match(knapp, /\{inloggningslank \? \(/);
});
