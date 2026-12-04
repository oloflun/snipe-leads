# Handoff 2026-12-04: de större delarna är byggda och ligger i development

**Från:** Antons session (Claude), 2026-12-04.
**Till:** nästa agent, Anton och Sebbe.
**Läs i den här ordningen:**
1. Den här filen.
2. `docs/crm/plan-2026-12-04/PLAN-STORA-DELAR.md` (planen: del A till L, avsnitt 5 har 21 beslut).
3. `docs/BESLUT.md`, posterna 2026-12-04 och framåt (en per del, med vad som är agentens antagande).
4. `docs/crm/plan-2026-12-04/FORSLAG-CI-OCH-GRENSKYDD.md` (det Anton behöver göra i `.github/` och på GitHub).
5. `docs/kalender/verifiering/` (underlaget för Google och Microsoft).
6. `CLAUDE.md` i repots rot: projektreglerna går före allt i den här filen.

---

## 1. Läget, verifierat 2026-12-04

| Vad | Läge |
|---|---|
| `development` | `f04082e9` plus den här filen. Innehåller planens del A till L så långt de byggts (37 commits), sammanslagna med den andra agentens arbete (`192ad101`) |
| PR | **PR 135** (`development` till `main`) bär allt. Anton mergar själv. Agenten mergar aldrig |
| Arbetsträd | `D:\snajp-stora` (gren `stora-delar`) är byggträdet. `D:\snajp-push` (gren `stora-push`) är kopian som slogs ihop med `development` och pushades. Båda har en riktig kopia av `node_modules` |
| Inte pushat | Ingenting. Resterna pushades senare samma dag (avsnitt 3) |
| Migrationer | Nio nya, 175 till 183. Jobbet `migrera` blev grönt mot `development` för `f04082e9`. Ingen är körd mot `main` |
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
| H | Kalendervyn (Lista, Vecka och Månad), mötesrader på Översikten | — |
| I | Lead blir bolag vid bekräftat möte, bolaget som helsida med Mejl och Möten, webhooken `meeting.booked`, synken också vid automatiskt Möte | — |
| J | Hjälpagentens lägesbild, funktionsgrafen, spärren INV-HJALP-003, kontrolltal per artikel (180) | Artikeln om plattformsadminens sidor har bara skelettet |
| K | Signerad lägesbild med tal ur kundens data (INV-HJALP-004) | Skickas inte förrän `HJALP_LAGESBILD_NYCKEL` är satt på tjänsten `api` |
| L | Grinden `scripts/ka_grind.py`, varven (183), tillståndsmaskinen, underlagssteget, dirigenten mot påhittade motparter, ytorna | `KA_PA` är av, dirigenten är inte inkopplad i uppstarten. Rutinerna hos Claude, granskaren och förhandsvisningen i en ram är inte driftsatta |

## 3. Resterna, pushade senare samma dag

Byggaren som arbetade när den första pushen gjordes blev klar. Allt nedan är sett i bild (bred skärm och telefon), sammanslaget med `development` och pushat. `D:\snajp-stora` har inget opushat kvar utom krokens ändring i `next-env.d.ts`.

| Commit | Innehåll |
|---|---|
| `f67a5e46` | Prospektets kalenderinbjudan blir en exakt tid, och vårt ja bekräftar mötet |
| `612587b1` | Veckoläget i Kalender, en dag i taget på telefon |
| `56a8336a` | Senast hos kunderna i Översiktens panel |
| `aabee622` | Bokade möten på körningens rad |
| `60e33cd8` | Knappen Det blev sämre i hjälprutans ärende |
| `53db7908`, `c7fb617f` | Förhandsvisningen för kunden i en ram som läser genom appen, bakom `KA_PA` |
| `60f99624` | De riktiga anropen mot Claude, GitHub och Railway, skrivna mot dokumentationen och aldrig körda mot tjänsterna |
| `5b3808c1` | Texten om kalenderkopplingen för startsidan, som färdig text i `docs/kalender/verifiering/startsidans-text.md`. Inget är inlagt på marknadssidan |

Nya inställningar, ingen satt i någon miljö: på `api` `KA_CLAUDE_KODARE_URL`, `KA_CLAUDE_KODARE_NYCKEL`, `KA_CLAUDE_GRANSKARE_URL`, `KA_CLAUDE_GRANSKARE_NYCKEL`, `KA_CLAUDE_BETA`, `KA_GITHUB_REPO`, `KA_GITHUB_NYCKEL`, `KA_GRANSKARE_GITHUB_LOGIN`, `KA_RAILWAY_PROJEKT`, `KA_RAILWAY_NYCKEL`, `KA_APPENS_URSPRUNG`; på `web` `NEXT_PUBLIC_KA_PA`, `NEXT_PUBLIC_KA_FORHANDS_MONSTER`.

Inte verifierat i resterna: svaret på en inbjudan mot riktig Outlook eller Google Kalender, formen på anropet som startar en rutin (skriven ur minnet av dokumentationen), och var granskarens bilder ska lagras (inte byggt). Mellanservern för ramen finns som inställningsfil, inte driftsatt. Byggarens commits i den här omgången bär raden `Co-Authored-By: Claude Opus 5.5`.

**Känd skörhet:** `snajp-support/tests/api/test_batch_discovery.py::test_batch_returnerar_innan_sokningen_ar_klar` föll en gång i en helkörning och gick igenom tre gånger av tre ensamt. Testet är tidsberoende.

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
10. **Kontrollera att `development` deployade** `f04082e9` hos Railway och att sidorna svarar (jobbet `migrera` blev grönt).
11. **Evalsviterna är mätta "efter" i `development`, inte "före".** Resultaten ligger i `docs/stabilitet-2026-11/eval/` (`efter-mejl.json`, `efter-svarsklass.json`, `efter2-svarsklass.json`, `efter3-svarsklass.json`).
    - Mejlvägen: 37 av 37.
    - Svarsklassningen, tredje mätningen på `99113778`: 30 av 35. Grinden för del G är klarad: inget falskt bekräftat möte, och 13 av 13 godtagna tider rätt. Den första mätningen gav 26 av 35 och visade att tidsfönster inte lästes ut och att ombokningar klassades som återkom. Den andra gav en falskt godtagen tid ("Tisdag eller onsdag kl 10"), rättad i `ba482885`: ett svar med fler än en möjlig dag eller tid ger ingen tid.
    - De fem som fortfarande faller beror på modellen och varierar mellan körningarna: `sv-ring-nasta-vecka`, `sv-tvetydig-kanske` och `en-tentative-not-this-week` (klassen återkom i stället för positivt), `en-window-friday-afternoon` (modellen väljer dagens fredag fast fönstret passerat, koden godtar då ingen tid), och `en-cancel` i den tredje körningen.
    - "Före" är inte mätt: det kräver en build före `ce80bc01`, och `development` kör redan den nya koden. PR-mallens AI-fråga kan alltså besvaras med ett utfall, inte med en jämförelse.
    - En följd av rättningen att känna till: ett svar som nämner ett tidigare möte ("Tack för samtalet i måndags. Onsdag kl 10 passar.") ger ingen tid, eftersom två dagar nämns.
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

## 7. Antons instruktioner i sessionen, ordagrant

1. "Hämta den senaste handoffen och arbeta vidare på planen för alla större delar (en annan agent tar de snabba mindre delarna) tills den är noga genomarbetad med tydliga och utförliga steg för varje del."
2. Om stycket i planen om ledtiderna hos Google och Microsoft: "Skapa en plan för att bygga detta och underlaget som krävs."
3. Målet för sessionen: "Implementera planen, en Opus-byggagent för varje del, granska allt visuellt med dina egna ögon"
4. "Pusha grenen till development och lägg i samma PR som den öppna. Håll koll på exakt vad som återstår och berätta vad jag kan testa på egen hand och hur jag ska göra det, lämna även en handoff med alla öppna punkter till nästa agent."

Anton har inte svarat på något av de 21 besluten i planens avsnitt 5. Pushen till `development` är hans ord (punkt 4). En release till `main` är det inte.

## 8. Vad Anton kan pröva själv i development

Adressen är `https://web-development-6c85.up.railway.app`. Databasen speglar produktionen: inga skärmbilder med kunddata.

| Vad | Hur | Vad du ska se |
|---|---|---|
| Notisvalen | Inställningar, Notiser | Fyra val, bland dem Bokat möte och Mejl om ert konto |
| Kalendern | Kunder, Kalender (kräver Leads eller tillägget Snajp CRM) | Lista och Månad med uppgifter, återkomdatum och möten |
| Mötesrader på Översikten | Arbetsytans översikt, panelen Väntar på dig | Möten som har en tid, och "Ange tid" för möten utan |
| Bolaget som helsida | Kunder, Bolag, öppna ett bolag, Öppna som sida (kräver tillägget) | Flikarna Översikt, Personer, Affärer, Möten, Mejl, Historik, Filer, Källa |
| Kalenderkopplingen | Inställningar, Kalender | Sidan och upplysningen. Knapparna Koppla ger ett fel tills apparna hos Microsoft och Google finns |
| Mötesinställningarna | Inställningar, Målgrupp och automation, Överlämning | Vem som håller mötena, längd, tider, förvald form |
| Lägesraden i felrapporten | Menyn, Hjälp och fel, Något är fel | Raden Läget under "Det här skickas med". Kräver att hjälpens nyckel finns i miljön, annars svarar rutan 503 |
| Vem som svarade | Leads, Konversationer, en tråd där någon annan än kontakten svarat EFTER deployen | Namnet över svaret, och raden Svarade senast i leadets panel. Äldre svar har ingen avsändare sparad |
| Kontomejl | Skicka ett mejl från en no-reply-adress med "faktura" eller "provperiod" i ämnet till en testinkorg som Snajp läser | Mejlet i Ärenden, Att hantera, utan utkast, och ett notismejl |
| Engelskt mejl | Skicka ett engelskt mejl utan å, ä, ö till samma testinkorg | Ett utkast på engelska med engelsk hälsning och avslutning |
| Tid i ett svar | Svara på ett Iris-mejl från en testadress med "Imorgon förmiddag funkar mellan 09:30 och 12:00" | Tråden står kvar i Svarat med "Tid förhandlas", och ett utkast med en tid väntar på ditt ja |

Det här går INTE att pröva än: kalenderkopplingen mot ett riktigt konto, att Iris bokar själv (brytaren är av och schemaläggaren är avstängd), talen ur kundens data i hjälpen (nyckeln saknas), och den kodande agenten (avstängd).
