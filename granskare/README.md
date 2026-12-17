# Fångsten

Granskarens ögon (planen för den autonoma supportagenten, uppgift 2.2). En liten tjänst som öppnar en sida
på den inställda värden i Chromium och lämnar två bilder (bred 1440 och telefon 390), sidans text,
konsolfel och de svar sidan fick. Rapporten skrivs av ett annat steg (uppgift 2.3).

**Avstängd som standard.** Utan `GRANSKARE_PA`, `GRANSKARE_VARD` och `GRANSKARE_NYCKEL` vägras varje fångst.

## Anropet

```
POST /fanga
Authorization: Bearer <GRANSKARE_NYCKEL>
x-granskare-biljett: <biljetten från granskarsessionen>
Content-Type: application/json

{"adress": "https://<värden>/<sida>"}
```

Svaret är `{"adress", "bilder": {"bred", "telefon"}, "text", "status", "konsolfel", "svar", "nekade"}`.
Varje bild är `{"bredd", "hojd", "kapad", "png"}` med PNG:en som base64. Ett fel är `{"fel": "<kod>"}`:
`avstangd`, `vard_saknas`, `nyckel_saknas` (503), `nyckel` (401), `adress_saknas`, `fel_vard`,
`biljett_saknas`, `biljett_ogiltig`, `biljett_i_adressen`, `trasig_kropp` (400), `for_stor` (413),
`upptagen` (429), `biljett_nekad`, `navigering_nekad` och `fel_sida` (422), `inlosning_misslyckad` och
`inlosning_natfel` (502), `tidsgrans` (504) och `internt` (500).

`GET /halsa` svarar `{"ok": true, "pa": <brytaren>}`.

## Gränserna

- Bara exakt den inställda värden nås (schema, värd och port). Varje annat anrop nekas, också
  omdirigeringar (varje steg prövas för sig) och anrop sidan själv gör. Webbsocketar och service workers
  nekas alltid, och Chromium kan inte slå upp något annat namn än värdens. WebRTC, som inte syns för
  route, har ingen väg ut: Chromium går via en proxy som inte finns och WebRTC får bara gå genom den.
- Bara läsningar: allt utom GET och HEAD nekas och står bland `nekade`.
- Bara den begärda sidan: leder en omdirigering på värden till en annan sökväg (till exempel
  inloggningen) ger fångsten `fel_sida` och ingen bild. Frågan i adressen och ett avslutande snedstreck
  räknas inte.
- Biljetten löses in EN gång per fångst, av Node och före webbläsaren, mot värdens
  `POST /api/granskare/session` med biljetten som `Authorization: Bearer` (`src/inlosning.js`). Värden
  svarar med sessionskakan `snajp.granskare`, som läggs i båda vyernas kontext, bunden till värden. Sidans
  anrop bär bara kakan, aldrig biljetten, och en omdirigering från inlösningen följs inte. En biljett som
  värden nekar ger `biljett_nekad` och startar ingen Chromium. Biljetten och kakan står aldrig i en
  adress, ett fel, ett utfall eller en logg. En adress som bär biljetten vägras. Kakor som värden sätter i
  den breda vyn följer med till telefonvyn i minnet.
- Ingenting sparas på disk av tjänstens kod, och loggen bär bara metod, väg, status, tid och antal.
- En fångst åt gången.

## Prov

```
cd granskare
npm ci
node --test
```

Proven i webbläsaren kräver Playwrights Chromium för den låsta versionen och hoppas annars över med
skälet utskrivet.
