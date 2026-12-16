/**
 * Förhandsvisningen av signaturen visar Snajps nya logotyp, utan att något annat i
 * signaturen ändras (Anton 2026-12-14, lib/crm/signaturlogga.ts).
 */
import assert from "node:assert/strict";
import { test } from "node:test";
import { LOGGA_V2_SRC, medNyLogga } from "./signaturlogga.ts";

test("den gamla loggan byts mot den nya, oavsett värd", () => {
  for (const src of ["https://www.snajp.se/epost/snajp-logga.png", "https://web-development-6c85.up.railway.app/epost/snajp-logga.png", "/epost/snajp-logga.png"]) {
    const html = `<div><b>Anton</b></div><div><img src="${src}" alt="Snajp" width="120"></div>`;
    assert.equal(medNyLogga(html), `<div><b>Anton</b></div><div><img src="${LOGGA_V2_SRC}" alt="Snajp" width="120"></div>`);
  }
});

test("andra bilder och text står kvar", () => {
  const html = '<p>Se /epost/snajp-logga.png i texten</p><img src="https://kund.se/logga.png"><img src="https://x.se/epost/snajp-logga.png.bak">';
  assert.equal(medNyLogga(html), html);
});
