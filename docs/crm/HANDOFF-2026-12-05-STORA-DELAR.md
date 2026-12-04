# Handoff 2026-12-05: de större delarna är byggda och ligger i development

**Från:** Antons session (Claude), 2026-12-04 till 12-05.
**Till:** nästa agent, Anton och Sebbe.
**Läs i den här ordningen:**
1. Den här filen.
2. `docs/crm/plan-2026-12-04/PLAN-STORA-DELAR.md` (planen: del A till L, avsnitt 5 har 21 beslut).
3. `docs/BESLUT.md`, posterna 2026-12-04 och framåt (en per del, med vad som är agentens antagande).
4. `docs/crm/plan-2026-12-04/FORSLAG-CI-OCH-GRENSKYDD.md` (det Anton behöver göra i `.github/` och på GitHub).
5. `docs/kalender/verifiering/` (underlaget för Google och Microsoft).
6. `CLAUDE.md` i repots rot: projektreglerna går före allt i den här filen.

---

## 1. Läget, verifierat 2026-12-05

| Vad | Läge |
|---|---|
| `development` | `f04082e9` plus den här filen. Innehåller planens del A till L så långt de byggts (37 commits), sammanslagna med den andra agentens arbete (`192ad101`) |
| PR | **PR 135** (`development` till `main`) bär allt. Anton mergar själv. Agenten mergar aldrig |
| Arbetsträd | `D:\snajp-stora` (gren `stora-delar`) är byggträdet. `D:\snajp-push` (gren `stora-push`) är kopian som slogs ihop med `development` och pushades. Båda har en riktig kopia av `node_modules` |
| Inte pushat | Fyra commits på `stora-delar` efter `f67a5e46`, och en byggare som fortfarande arbetade när sessionen avslutades (se avsnitt 3) |
| Migrationer | Nio nya, 175 till 183. Jobbet `migrera` startade mot `development` vid pushen: **utfallet är inte avläst**. Ingen är körd mot `main` |
| Kontroller på det pushade | Backenden 6 661 gröna, rotens tester 1 685, `npm test` 1 132, typkontrollen bara de 19 kända felen (typfiler för `next-auth` och `ai` saknas i den lokala beroendemappen, i filer grenen inte rört) |
| Sett i bild | Varje synlig yta i del A, B, C, E, F, H, I, J och L, bred skärm och telefon, i förhandsvisningen. Ingenting är sett inloggat i `development` |

## 2. Vad som finns, per del

| Del | Byggt | Avstängt eller väntar |
|---|---|---|
| A | Den som svarar på ett utskick sparas, syns i tråden, får Iris svar och spärras vid avregistrering (migration 175, INV-SVAR-001) | — |
| B | Notismejl till kundens användare efter egen inställning, valen Bokat möte och Mejl om ert konto (176) | Slack som notiskanal är inte byggt |
| C | Maskinskickade mejl om kundens konto går till Att hantera utan utkast, med notis (177). Grundprompten 6.3 ändrad | En sparad grundprompt i en miljö går före filen: kontrollera `agent_global_instructions` per miljö |
| D | Mejlsvar följer kundens språk. Modellkorrekturen körs bara på svensk text på mejlvägen | Språket avgörs av en ordkontroll: ett engelskt mejl med å, ä, ö i signaturen kan få svenskt svar |
| E | Mötet som post (178, 179), kodens tolk av tidsuttryck, "Tid förhandlas", kalenderfil i bekräftelsen, prospektets kalenderinbjudan (INV-MOTE-002) | Skriptet för äldre leads räknar bara |
| F0, F | Kalenderkoppling per användare mot en påhittad leverantör (181, 182), inbjudan bakom spärrarna (INV-MOTE-001), mötesinställningar, policyavsnitt, sidan `/kalender-for-it`, underlaget | Inget prövat mot Microsoft eller Google. Kräver Antons konton och appar |
| G | Iris skickar möteslogistiken själv på nivån Till bokat möte | Bakom brytaren `moten.iris_bokar_sjalv`, av som standard |
| H | Kalendervyn (Lista och Månad), mötesrader på Översikten | Veckoläget ligger opushat (avsnitt 3) |
| I | Lead blir bolag vid bekräftat möte, bolaget som helsida med Mejl och Möten, webhooken `meeting.booked`, synken också vid automatiskt Möte | "Senast hos kunderna" ligger opushat |
| J | Hjälpagentens lägesbild, funktionsgrafen, spärren INV-HJALP-003, kontrolltal per artikel (180) | Artikeln om plattformsadminens sidor har bara skelettet |
| K | Signerad lägesbild med tal ur kundens data (INV-HJALP-004) | Skickas inte förrän `HJALP_LAGESBILD_NYCKEL` är satt på tjänsten `api` |
| L | Grinden `scripts/ka_grind.py`, varven (183), tillståndsmaskinen, underlagssteget, dirigenten mot påhittade motparter, ytorna | `KA_PA` är av, dirigenten är inte inkopplad i uppstarten. Rutinerna hos Claude, granskaren och förhandsvisningen i en ram är inte driftsatta |

## 3. Opushat arbete i `D:\snajp-stora`

En byggare arbetade med åtta rester när sessionen avslutades. På grenen `stora-delar`, efter `f67a5e46`:

| Commit | Innehåll | Sett i bild |
|---|---|---|
| `612587b1` | Veckoläget i Kalender | Nej |
| `56a8336a` | Senast hos kunderna på Översikten | Nej |
| `aabee622` | Bokade möten på körningens rad | Nej |
| `60e33cd8` | Knappen Det blev sämre i hjälprutans ärende | Nej |
| ocommittat | Förhandsvisningen för kunden i en ram (`components/snajp/KaForhandsram.tsx`, `lib/crm/forhandsram.ts`) | Nej |

Kvar på byggarens lista: de riktiga anropen mot Claude, GitHub och Railway (skrivna mot dokumentationen, avstängda), och texten om kalenderkopplingen för startsidan som färdig text i `docs/kalender/verifiering/`.

**Så tar du över:** `git -C D:\snajp-stora status` och `git log --oneline f67a5e46..HEAD`. Slå ihop `origin/development` i `stora-delar` (konflikterna från förra gången är redan lösta i `development`: navigeringsregistret bor i `lib/crm/vyregister.ts`). Kör hela sviterna, se varje ny yta i bild, pusha till `development`.

## 4. Öppna punkter

### Kräver Anton
1. **De 21 besluten i planens avsnitt 5.** Byggarna följde agentens förslag, och varje post i `docs/BESLUT.md` säger att Anton inte tagit ställning.
2. **CI och grenskydd** (`FORSLAG-CI-OCH-GRENSKYDD.md`): jobbet `granska` i `migrera.yml`, `verify.yml` som kan starta `synk.yml` med produktionens lösenord, repohemligheter som inte är bundna till en gren, och att `development` saknar skydd. Ska göras innan en agent får skrivrätt.
3. **Repot är publikt.** Koden och `docs/compliance/` kan läsas av vem som helst.
4. **Bolagsformen** (enskild firma eller AB), organisationsnummer, postadress och dataskyddsadress i `lib/bolag.ts`. Längsta ledtiden för kalenderkopplingen.
5. **Konton och appar hos Google och Microsoft**, enligt checklistorna i `docs/kalender/verifiering/`. Miljövariablerna: `KALENDER_MICROSOFT_KLIENT_ID`, `KALENDER_MICROSOFT_KLIENTHEMLIGHET`, `KALENDER_GOOGLE_KLIENT_ID`, `KALENDER_GOOGLE_KLIENTHEMLIGHET`.
6. **Policyns kalenderavsnitt är inte juristgranskat**, och leverantörsraderna har luckor märkta [FYLL].
7. **`SEND_QUEUE_POLL_SECONDS`** är osatt i båda miljöerna: inget skickas av sig självt.
8. **Landningssidans mening** "Hon bokar aldrig en tid utan bekräftelse" blir osann för en arbetsyta där brytaren för del G slås på.
9. **Release till `main`** kräver Antons ord, och migrationerna 175 till 183 körs då av `migrera.yml`.

### Kräver en miljö (nästa agent)
10. **Läs av jobbet `migrera`** för `f04082e9` och att `development` deployade.
11. **Evalsviterna, före och efter** (PR-mallens AI-fråga är inte besvarad med en mätning):
    - mejlvägen: `python -m evals.kor kor --env development --agent mejl --etikett efter`
    - svarsklassningen: `python -m evals.kor kor --env development --agent svarsklass --etikett efter`. "Före" måste mätas på en build före `ce80bc01`.
    - Grinden för del G: noll falskt bekräftade och minst 98 procent rätt tid, innan brytaren slås på för någon.
12. **Kontrollera per miljö** om en sparad grundprompt ligger i `agent_global_instructions` (del C).
13. **Postgres-vägarna** för de nya tabellerna är inte körda lokalt: databastesterna hoppas över utan databas.
14. **`scripts/hjalp_sokprov.py`** mot en riktig databas, och vad hjälpagenten faktiskt svarar med lägesbilden.

### Kända brister i det byggda
15. Bekräftelsen med kalenderinbjudan är prövad fram till kön, inte genom kalendern vid själva utskicket.
16. Testfilen för INV-HJALP-002 ändrades: adminvägen som stoppar den kodande agenten lades till i testets lista. Kravet på huvudnyckeln är oförändrat.
17. Kalenderinbjudan har en egen kö (`kalender_utskick`), inte en post i sändkön. Spärrarna är desamma.
18. Brytaren för del G gäller bara nivån `meeting`, inte `auto_send`, och nivåtexten från backenden finns bara på svenska.
19. Skriptet `scripts/rakna_svarsavsandare.py` och `scripts/rakna_moten_utan_tid.py` räknar bara. Om något ska fyllas i bakåt är Antons beslut.

## 5. Verktyg som fungerade

- **Arbetsträd på D:** C: har cirka 4 GB ledigt. Beroendena måste vara en riktig kopia: en länk fäller Turbopack.
- **Förhandsvisningen från D:** en tillfällig post i `.claude/launch.json` med `"runtimeExecutable": "cmd"` och `"runtimeArgs": ["/c", "cd /d D:\\snajp-stora && npm run dev -- -p 3007"]`, utan `cwd`. Ta bort den efteråt.
- **Bilder:** ett Playwright-skript (Python) mot `localhost:3007`, 1440x900 och 390x844, som döljer `nextjs-portal` och avbryter om Geist saknas. Hämta sidan en gång med curl först, annars visar första bilden bara skelett. Webbläsarrutan i appen slutar rita när fönstret är skymt.
- **Byggare:** en Opus-byggare per del, i tur och ordning i samma arbetsträd. Minnet (cirka 3 GB ledigt) tål inte två. Byggarna räknade fel på förhandsvisningens id två gånger: be dem läsa id:n ur svarsfilerna.
- **Hela typkontrollen** går med `NODE_OPTIONS=--max-old-space-size=2600`.

## 6. Fällor

- **Kontrolltalen i hjälpartiklarna** (del J) fäller ett test när en vy i registret ändras. Det är avsikten: läs om artikeln mot vyn, rätta texten, för in det nya talet. Det hände vid sammanslagningen (Utvecklare flyttade in i Synk).
- **`scripts/granska_ui_texter.py`** fäller dubbla mellanslag i text under `app/`, också i kommentarer.
- **Ett nytt fält i chatten** måste in på tre ställen i `snajp-support/app/api/chat.py`, annars försvinner det i drift men inte lokalt.
- **`lib/crm/register.ts` finns redan** (SCB-registrets typer). Det nya navigeringsregistret heter `lib/crm/vyregister.ts`.
- **En länk `.claude/worktrees/stora`** i huvudkatalogen pekar på `D:\snajp-stora`. Den gick inte att ta bort och är ofarlig.
