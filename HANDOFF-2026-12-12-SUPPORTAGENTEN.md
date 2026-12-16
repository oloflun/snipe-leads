# Handoff 2026-12-12: veckan med kundproblemen, och underlaget för supportagentens vidareutveckling

Från: Claude (Antons session 6–12 december). Till: nästa agent, som ska vidareutveckla Snajps supportagent,
alltså hjälpagenten i Hjälprutan som svarar inloggade kunder om Snajp.

**Läs detta först:** repot är publikt på GitHub. Den här filen bär därför bara läget och arbetet. Själva
underlaget, med kundens ord, Antons ord och genomgången av varje problem, ligger lokalt på Antons dator och
ska inte committas:

```
C:\Users\Anton L\snipe-leads\docs\supportagent-lokalt\UNDERLAG-KUNDPROBLEM-2026-12-12.md
```

Mappen står i `.git/info/exclude` i den arbetskopian. Börja där. Den här handoffen räcker inte ensam.

## 1. Läget just nu, verifierat 2026-12-12

| Vad | Läge | Kontrollerat mot |
|---|---|---|
| `main` | `16a2988e`, merge av release-PR 146, mergad av Anton 2026-12-12 08:27 UTC | `gh pr view 146`, `git log origin/main` |
| `development` | `00d76b9b` plus avslutets commit. Ingen kod skiljer mot `main` | `git log origin/development` |
| Produktionens tjänster (web, api, support, synk) | Alla kör `16a2988e`, utrullningen lyckades | Railways API |
| Verify på `main` | Grön på `16a2988e` | `gh run list --branch main` |
| Öppna PR:er | Inga | `gh pr list` |
| Migrationer | Senaste är 210 (signaturfiler). Releasen bar inga nya | `db/migrations/` |
| `LEADS_AUTOPILOT` på `api` | Satt i main, saknas i development | Railways variabler, bara namnen lästa |
| `SNAJP_EGEN_AVSANDARE` | Satt i main och development | samma |
| `SNAJP_AVSANDARDOMAN` | Saknas i main och development | samma |
| `HJALP_LAGESBILD_NYCKEL` på `api` | **Saknas i main och development** | samma |
| `SNAJP_KEY_SNAJP_HJALP` på `web` | Satt i main, saknas i development (med flit) | samma |
| Fotens form per kund i main | Ingen kund har den korta foten eller en egen fot | databasen, `agent_configs` |
| Fotens form i development | En kund har den korta foten kvar efter mitt prov. Synken från main skriver över det | samma |

Två arbetskopior finns på maskinen. `D:\snajp-push` (grenen `anton/buddy-fynd`, följer `origin/development`) är
den jag arbetat i och pushat från med `git push origin HEAD:development`. `C:\Users\Anton L\snipe-leads` ligger
829 commits efter `origin/development` och har Antons ocommittade filer. Jag har inte rört dem. Hämta grenen där
innan du läser kod (regeln i `CLAUDE.md`), och stanna om sammanslagningen krockar med de ocommittade filerna.

Maskinen: C: har omkring 1 GB ledigt och ont om virtuellt minne. Starta en lokal server i taget.

## 2. Vad som byggdes under sessionen

Allt nedan ligger i `main`. Skälen står i `docs/BESLUT.md`, nyast överst.

| Område | Vad | Viktigaste commits |
|---|---|---|
| Kopplad inkorg | Gmail och Outlook kopplas med inloggning hos leverantören, och guiden leder inte längre till app-lösenord. En inkorg som tar emot men inte kan skicka säger det och har en knapp för inloggningen. Avsnittet "Fungerar det inte? Vanliga problem". En inkorg går att koppla ur fast mejl hämtats (migration 209). Återadressen efter inloggningen är appens publika adress | `e6336b01`, `09cf427a`, `dda772f4`, `22588ca9` |
| Konton i Admin | Kundens konton syns under Plattform › Kunder › Uppgifter och kontakter › Inloggning (migration 207) | se `docs/BESLUT.md` 2026-12-08 |
| Larm | Kontomejl ger ett larm per kund och dygn och en påminnelse dagen efter. Spärren ligger i databasen | `e2e329f1` |
| Synk och spegel | Development speglar mains kunder, arbetsytor och nycklar. Läsrollen har rätt till alla tabeller (migration 206, 208) | `5a57417b` |
| Snajps egna utskick | Går från Snajps egen adress med företagets signatur, oavsett vem som godkänner. Kunder kan inte använda den domänen | se `docs/BESLUT.md` 2026-12-10 |
| Signatur | En sparad signatur byts i alla utkast som inte gått iväg. Förhandsvisningen visar hela mejlet. Testmejlet bär foten | `aabd8f86` |
| Foten | "mig" eller "oss" per kund, hela frågan som länk. Kort fot som kundval (inte påslagen för någon). Kunden kan skriva sin egen fot med länkarna kvar. Fotkortet visar Snajps fot som exempel med kundens uppgifter, har policylänken i eget fält och texten "Varför behövs det här?" med lagrum | `67dc034e`, `97e6cbe0`, `69e7e11f`, `55745ae6`, `ba5c4ee9`, `e82d74e4`, `05ba07b2` |
| Inkommande mejl | Mejl med bara en HTML-del läses ut som text | se `docs/BESLUT.md` 2026-12-11 |
| Kunskapsbasen | Uttaget tappar inte sidor (taket följer antalet sidor). Fliken Säljfakta är borta. Lägg till sida finns under Ny artikel | `85727d1e` |

Senaste beslutet (Anton 2026-12-12): Snajps fot är standard, och den korta foten slås inte på för någon kund i
produktion.

## 3. Vad som återstår, i ordning

**Nästa agents uppgift: vidareutveckla supportagenten.** Underlaget föreslår fem delar. Inget av dem är
beslutat av Anton.

1. **Lägesbilden slås på och växer.** Hjälpagenten ser i dag ingenting om kundens läge i produktion, eftersom
   `HJALP_LAGESBILD_NYCKEL` saknas. Att sätta nyckeln är Antons steg (`DEPLOY.md`, avsnittet "Hjälpens tal ur
   kundens data"). Därefter behöver bilden bära mer: mejlvalet, avsändarens hinder, hur inkorgen är kopplad och
   om den kan skicka, köns stoppskäl och varför autopiloten står still. Koden:
   `snajp-support/app/hjalp_lagesbild.py`. INV-HJALP-004 gäller: bara uppräkningar, heltal och tider.
2. **Artiklarna skrivs ikapp.** `snajp-support/app/tenants/snajp_hjalp.py` (17 artiklar) och
   `snajp_hjalp_crm.py` (35). Det som saknas helt: varningen hos Google vid koppling, beskedet "Avsändare
   saknas", urkoppling, sändfönster och dagstak, fotkortet, signaturbytet i osända utkast och kontomejl.
   `Fotkort.tsx` står inte bland signaturartikelns källor.
3. **Ett facit ur veckans ärenden**, så att det går att mäta om agenten blir bättre. `scripts/hjalp_sokprov.py`
   finns att bygga vidare på.
4. **Samma fel hos två kunder blir en felrapport till Snajp.**
5. **Åtkomstloggen**, när Anton har bestämt hur den ska se ut för kunden.

Reglerna i `CLAUDE.md`, avsnittet "Hjälprutan och felrapporter", står fast. Planen är
`docs/PLAN-HJALPRUTAN-2026-11-25.md` och `docs/crm/plan-2026-12-04/underlag-4-hjalpagenten-och-kodgrafen.md`.
`GOALS.md` har inget eget delmål för hjälpagenten. Det är en lucka som bör fyllas innan arbetet börjar.

**Öppet från sessionen, väntar på Anton:**

- Mejl som ligger sparade som kod i kundtjänstens inkorg hos fyra kunder (210 enligt räkningen 11 december, 252
  med ett bredare mönster i dag). `scripts/laga_htmlsvar.py` torrkör som standard. Lagningen ändrar kunders data
  i produktion och kräver Antons ja.
- Åtkomstloggen under Inställningar › Säkerhet: Anton har två gånger bett om en mindre detaljerad form. Ett
  förslag finns (en rad per besök för kunden, allt kvar internt), men inget beslut och inget bygge.
- Provet med den skyddade kundlistan (planen P10 i `docs/plan-buddy/`) är inte gjort.
- Googles app för inkorgskopplingen är publicerad men inte granskad. Taket är 100 konton under projektets
  livstid, och två var använda 2026-12-10.
- Snajp saknar org.nr och postadress i kundregistret, så Snajps egen fot visar bara namnet.
- Frågan om repot ska vara publikt. Den står sedan 2026-12-04 i `STATUS.md`.
- Fler öppna punkter, som rör säkerhet och enskilda kunder, står i det lokala underlaget, avsnitt 7.

**Öppet för agenten:**

- Studsar från mejl som går genom kundens egen Gmail räknas inte i leveransstoppet.
- Sändfönstret anges som 08–16 på ett ställe och 08–17 på ett annat (`SENAST_TIMME = 17` i
  `snajp-support/app/leads/send_guard.py`). Reda ut vilket som gäller innan det skrivs i en artikel.
- Rättningen av "org.nr" som blå länk är bara provad i en webbläsare, inte i ett mejlprogram.

## 4. Fällor

- **Repot är publikt.** Kundens ord, namn, adresser och säkerhetsdetaljer hör inte hemma i en committad fil.
- **Development är en spegel av produktionen** och skrivs över inom omkring två dygn. Det du ställer in där för
  ett prov försvinner. Det du glömmer kvar visar ett läge som inte gäller hos kunden.
- **Ett kundbesök från Admin är skrivskyddat.** En ändring som kund måste provas inloggad som kund.
- **Hjälprutan går inte att prova i development** förrän hjälpens nyckel finns där.
- **Lita inte på en handoff om miljön, inte heller den här.** Läs variablerna och databasen. En tidigare handoff
  sa att en variabel var satt. Den var inte det, och utskicken stod stilla i sex dagar.
- **"Klart" gäller först i den vy och den miljö kunden använder, i kundens eget läge.** Veckans vanligaste fel
  var att kontrollera databasen i stället för sidan, development i stället för main, och standardläget i
  stället för kundens läge.
- **Vägar i gränssnittet tas ur koden**, inte ur minnet. Adminens kundlista ligger under Plattform, och två
  olika saker heter "Kunder" i samma sidofält.
- **Verktygen:** en heredoc i Bash förstör escape-koder, så skriv ändringsskript till en fil. Lämna aldrig ett
  kommando som väntar på inmatning. Webbläsarrutan ritar inte när Antons fönster ligger i bakgrunden, och då
  går det att ta bilder med Playwright mot förhandsvisningen. `next-env.d.ts` ska inte committas.
- **Juridiska hänvisningar i kundtext läses i källan** (EUR-Lex, riksdagen.se), aldrig ur minnet.

## 5. Antons instruktioner

Alla Antons meddelanden i sessionen står ordagrant i det lokala underlaget
(`docs/supportagent-lokalt/bilagor/anton-ordagrant.md`). Här står de som styr arbetet framåt.

Beställningen av underlaget, 2026-12-12:

> Perfekt, allt är mergat, kör /conclude - Jag vill även att du går igenom alla problem som uppstått med
> tjänsten, vad kunden kommunicerat och beskrivit, din initiala tolkning av det mot min tolkning och feedback
> och mina instruktioner. Var noga och gå igenom så långt bak i sessionen som möjligt och läs din reasoning för
> varje problem som presenterats. Detta är till grund för en vidareutveckling av supportagenten som kommer bli
> nästa agents uppgift.

Om foten, 2026-12-11 och 2026-12-12:

> Se till att den delen av foten också kan anpassas, så länge den innehåller länkarna som behövs.

> Standardfoten ska även visas som den ser ut i mailen som exempel, anpassat för kunden.

> Behåll nej som standard, är allt klart för att merga?

Om arbetssättet, 2026-12-11:

> Skicka exempelbilder som tidigare och var mer nogrann, det gick för snabbt

Om signaturen, 2026-12-10:

> Om [kunden] updaterar signaturen innan utkasten gått iväg, även om de är schemalagda, måste den bytas ut i alla.
> Det gäller alla kunder, även oss, och våra ändringar ska appliceras på våra alla utkast automatiskt också

Om larmen, 2026-12-09:

> det räcker med Ett mail, sedan En påminnelse nästa dag

Om tydlighet, 2026-12-08:

> Första gången du nämner Plattform, mer tydlighet framåt.
