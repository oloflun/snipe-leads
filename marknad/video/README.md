# Snajps Instagram-filmer

Fristående Remotion-projekt med tre filmer, var och en i två format: 9:16
(reel) och 4:5 (inlägg). Ingen del av appen; ingenting här byggs eller
deployas av Railway (`.dockerignore` och rotens `tsconfig.json` utesluter
mappen).

| Film | Komposition | Vad den visar |
|---|---|---|
| Iris: från körning till svar | `Iris-9x16`, `Iris-4x5` | Kör Iris, filter, 50 leads, utkast, ett klick, 30 svar. Mörk, hög fart. |
| Supportagenten | `Support-9x16`, `Support-4x5` | Natten då kontoret är stängt: svar på sekunder, två språk, chatt och mejl, överlämning till en människa, morgonrapporten. |
| Den rena leadsfilmen | `LeadsRen-9x16`, `LeadsRen-4x5` | Ljus och typografisk: hittar, läser på, skriver, du godkänner, svaren kommer. |

Research och principerna bakom tempot: [`docs/marknad/video-research.md`](../../docs/marknad/video-research.md).

## Köra

```bash
cd marknad/video
npm install
npm run ljud                    # syntetiserar public/ljud*.wav (numpy)
npm run studio                  # Remotion Studio, förhandsvisning i webbläsaren
npm run rendera                 # alla tre filmerna i båda formaten, till out/
node rendera.mjs Support        # bara en film
```

Renderade filer ligger i `out/` och är gitignorerade, liksom ljudfilerna
(de byggs om av skripten, deterministiskt).

## Formaten och den säkra ytan

Instagram beskär en film på flera sätt: inläggsverktyget föreslår en kvadrat
(1:1) om man inte trycker på förstoringspilarna, flödet visar högst 4:5,
profilrutnätet 3:4, och en reel visas i 9:16 med knappar över nedre och övre
kanten. Första versionen rymdes bara i 4:5-beskärningen, och rubrikerna föll
utanför bild när filmerna laddades upp som inlägg (2026-11-14).

Därför ritas allt läsbart i en scenyta som skalas ner och centreras så att
den ryms i bildens mittersta kvadrat med 48 px marginal (`ytaFor` i
`src/delar/Yta.tsx`). Det gäller alla tre filmerna och båda formaten: vilken
beskärning Instagram än väljer syns all text. Bakgrunden fyller resten av
bilden.

## Hur de är byggda

- `src/Root.tsx`: de sex kompositionerna.
- `src/Film.tsx` och `src/scener/`: den första filmen, en fil per scen.
- `src/filmer/Support.tsx`, `src/filmer/LeadsRen.tsx`: film två och tre, en
  fil per film med tidslinjen i bildrutor överst.
- `src/delar/`: pekaren, paneler, leadrader, rubrikrader (`Rader`), märken
  (`Chip`), slutbilden och scenytan (`Yta`).
- `src/tema.ts`: Snajps OKLCH-färger ur `app/globals.css`, Fraunces och
  Geist via `@remotion/google-fonts`, appens easing.
- `src/data.ts`: allt innehåll är påhittat (bolag med .example-domäner,
  bara förnamn, svar skrivna för filmerna).
- `ljud/synt.py` och ett skript per film: ljudet syntetiseras från grunden,
  låst till bildrutorna. Ingen annans musik.

Tempot sitter på ett 15-rutors slag (120 bpm vid 30 fps).

## Regler som gäller filmerna

- Allt är illustration. Raden "Illustration med påhittade exempel" ligger i
  bild där siffror, svar eller svarstider visas, och ingen text påstår en
  svarsfrekvens (marknadsföringslagen).
- Påståendena om agenterna följer det sajten säger (`lib/llms.ts`):
  supportagenten svarar på svenska och engelska i chatt och mejl ur kundens
  egen kunskapsbas och lämnar återbetalningar till en människa; Iris väljer
  bolag, läser deras egen webbplats och skriver mejl som en människa godkänner.
- Webbplatsbedömningen (webbrevision, webbnivå, betyg) visas aldrig.
- Inget är inspelat från development eller main.
- Remotions licens: fri för bolag med upp till tre anställda; större bolag
  behöver en företagslicens innan filmerna används kommersiellt.
