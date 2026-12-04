# Status: hela Snajp i det nya gränssnittet

Uppdateras efter varje arbetspass. Planen: [`PLAN-MIGRERING.md`](PLAN-MIGRERING.md).
Senast uppdaterad: 2026-12-03.

**Läs fas 7 först.** Den 2026-12-03 flyttade det nya gränssnittet från `/crm` till `/dashboard` och `/admin`,
och växlingen per kund (fas 6) ersattes av att alla byter samtidigt. Adresserna i faserna nedan står kvar som
de skrevs: `/crm/iris/...` är nu `/dashboard/leads/...`, `/crm/kundtjanst/...` är `/dashboard/support/...` och
`/crm/admin/...` är `/admin/...`. Läget inför main, sak för sak: [`STATUSRAPPORT-INFOR-MAIN.md`](STATUSRAPPORT-INFOR-MAIN.md).

Lägen: **klart** (byggt och verifierat), **pågår**, **väntar** (på kvot eller på Anton),
**inte påbörjat**.

## Fas 0: referensen och Antons ändringar

| Del | Läge | Not |
|---|---|---|
| Version 2 låst som referens | klart | `DESIGN-CRM.md`, minnesanteckning, bilder i `docs/crm/bilder/app/` |
| Antons tretton svar som beslut | klart | `docs/BESLUT.md` 2026-11-26 |
| Sidofältet marinblått i båda lägena | klart | Byggt och granskat i bild 2026-11-26. Väntar på Antons dom |
| Snajps logga i sidofältet | klart | Överst, leder till översikten. Väntar på Antons dom |
| Ockra som accent | klart | Markör och ikon för vald menypost. Väntar på Antons dom |
| Sökikon i mobilens toppfält | klart | Tillbaka i toppfältet (commit `bd1b5b81`) |

## Fas 1: kartläggning av den nuvarande appen

| Område | Läst | Kompletterat | Not |
|---|---|---|---|
| 1 Skal, inloggning, onboarding | klart | klart | `underlag/app-01`, 121 rader (SK). Kompletterat i "Tillägg vid kontrolläsningen" |
| 2 Översikt, Att göra, Lärande | klart | klart | `underlag/app-02`, 85 rader (OV). "Rättat vid kontroll" och stickprov |
| 3 Leads: översikt, pipeline, bolag | klart | klart | `underlag/app-03`, 104 rader (LR) |
| 4 Leads: körningar, listor, källor | klart | klart | `underlag/app-04`, 132 rader (LK) |
| 5 Leads: utkast, konversationer, samtal | klart | klart | `underlag/app-05`, 129 rader (LU). Kompletteringar i avsnitt K |
| 6 Support | klart | klart | `underlag/app-06`, 176 rader (SU). Kompletteringar i avsnitt M. `support-webb` delvis läst |
| 7 Kvitton | klart | klart | `underlag/app-07`, 141 rader (KV). Tillägg 2026-11-26 |
| 8 Inställningar | klart | klart | `underlag/app-08`, 109 rader (IN) |
| 9 Adminytan | klart | klart | `underlag/app-09`, 116 rader (AD) |
| 10 API:t under ytorna | klart | klart | `underlag/app-10`, 179 rader (AP) och 14 sidrader. 266 backendrutter |
| Luckgranskning | klart | | `underlag/app-99`: alla sidor, rutter, ändpunkter, komponenter och menyposter prickade; 14 rader för luckorna (LX), tio motsägelser (E1–E10) |
| Funktionslistan | klart | | `MIGRERING-FUNKTIONSLISTA.md`: 1 306 rader med plats, fas, backend och läge; 23 i fas 3, 480 i fas 4, 803 i fas 5. Navigering, nya mönster, ordningen och sekretessen |

Grinden för fas 1 (varje rutt under `app/` och varje ändpunkt i minst en rad) håller
enligt `app-99`. Kvar att avgöra av Anton: oklarheterna i funktionslistans sista avsnitt,
främst om webbplatsbedömningen grindas per roll eller per arbetsyta (E1). Läckan i
`signal_detalj` (LR-128) och driftdatan i supportöversiktens svar (E3) ska rättas före
fas 4 respektive fas 5.

## Fas 2: Twenty-inventeringen

| Del | Läge | Not |
|---|---|---|
| Områdena 1 till 13 | klart | Lästa och kontrollästa mot källan, 3 666 funktionsrader. Område 13 är handboken som facit (commit `7b9f7b14`) |
| Luckgranskning | klart | Tre granskare (front, server, facit). Fem verkliga luckor, fyllda med egna rader |
| Paritetslistan `PARITET.md` | pågår | Tio av sexton delar har läge (2 581 rader: 83 verifierade, 50 byggda, 480 delvis, 1 856 inte gjorda, 112 avstår). Bara område 12 är kontrollerat. Stoppat av veckogränsen för Opus, som nollställs 2 december |
| rea | klart | 484 operationer ur webbklienten. Servern gav inget |
| craft-anything | klart | Hoppas över enligt Antons svar. Skäl i `docs/BESLUT.md` |

## Fas 3: CRM-kärnan

| Del | Läge | Not |
|---|---|---|
| Kundsynken in som API | klart | `/api/crm/v1`. 181 tester i minnet och 16 mot Postgres |
| Migrationerna 160 till 168 mot Postgres | klart lokalt | Körda två gånger var mot PGlite (Postgres 17) genom psycopg2, och lagrets frågor prövade där. Inte körda mot Railway. Migration 168 lägger också ett partiellt index på leadsflödets tabell `prospects` (kundens spärrade leads), utan `concurrently`: skrivningar låses kort medan det byggs |
| Databasvägen i drift (asyncpg) | väntar | Hur asyncpg tolkar parametrarna är bara prövat i ett CI-jobb som inte körts, eftersom inget är pushat |
| Körning med inloggning mot den lokala stacken | inte påbörjat | Kräver Docker med Postgres och hela migrationskedjan. Vyerna är bara sedda i förhandsvisningen |
| Gränssnitt: översikt, bolag, personer, synk, utvecklare | klart | Version 2, godkänd |
| Tidigare kunder fria för Iris, uteslutning på nummer | klart | Bara backend, ingen yta behövs. `tests/crm/test_beslut.py` |
| Privatpersoner hoppas över som standard | klart | Migration 161 och växeln på anslutningen. Bilder i `docs/crm/bilder/fas3/` |
| Kontakta inte i CRM:et stoppar utskick | klart | Gäller också kampanjutskick och personerna hos ett märkt bolag |
| Tillägget som grind, fritt under provperiod | klart | `app/crm/tillgang.py`. Helsideläget när tillägget saknas är byggt. Ingen väg förbi för admin |
| Händelselogg, ändringsflöde och historik i postpanelen | klart | Migration 162. Bär fältens namn, aldrig värdena |
| Webhooks ut | klart | Backend och vyn under Utvecklare. Inte kört mot en riktig mottagare |
| Sortering nyast först, papperskorg, krockens id, namn på felrader | klart | Backend och vyer |
| Synkens två nivåer och supportärende | klart | Migration 163 och vyn. En körning med fel blir nu ett plattformsärende av sig själv, med systemet som rapportör, och numret står på körningen (`1a80affb`, `7c7e9907`). Provat mot minneslagret och PGlite, inte mot en riktig databas. Mejlet till Snajp om ett nytt ärende är inte provat mot en riktig mejltjänst |
| Affärer med steg och tavla | klart | Migration 164 (`2fa09eb3`) och vyn Affärer (`7fc9da8b`): tavla med dra och släpp, affärens panel, formulär, papperskorg. Sedd i förhandsvisningen, 1440 ljust och mörkt samt 390. Egna steg (namn, ordning, sannolikhet, typ, nya och borttagna) ändras under Anpassa stegen (`1b51e2e5`) |
| Uppgifter, anteckningar, aktiviteter | klart | Skrivs i historikfliken på bolag, person och affär (`e0a7cd21`), och ändras och tas bort där (`b7e93ea3`). Vyn Uppgifter samlar alla uppgifter, med ansvarig och beskrivning (`0d5257f9`). I den samlade listan väljs bara bolag för en ny uppgift |
| Bilagor | klart | Bilagor i databasen, 10 MB per fil och 500 MB per kund (Antons ja 2026-11-27). Fliken Filer i bolagets och affärens panel och i personens, med en binärsäker väg genom proxyn (`6fbd9c5d`). Proxyvägen är typkontrollerad men inte körd mot backenden |
| Tidslinje mot leads, mejl, samtal och ärenden | klart | `tidslinje.py`, nu också med CRM:ets anteckningar, aktiviteter, uppgifter och affärer, och en tidslinje för affären (`35672915`). Historikfliken i de tre panelerna läser den (`e0a7cd21`). Raderna från Iris leder till leadet och konversationen i Leads (`7509e4c9`). Supportärenden har ingen adress att länka till än |
| Utfall speglas åt båda håll | klart | `utfall.py`. Sätts i historikens skrivyta på ett bolag som är ett lead hos Iris, och läget hos Iris står i bolagets översikt. Ett lead som bett att slippa kontakt spärrar bolagets snabbval. Sett i förhandsvisningen, inte kört mot leadsflödet. Anteckningen sparas nu också vid Vunnen och utan lead, som en aktivitet (`dd0cb8db`) |
| Samlad kundlista, Iris och Egna | klart | `kundlista.py`, `GET /customers`, och väljaren Ursprung i vyn Kund (`b7e93ea3`). Ett vunnet lead för ett bolag märkt Ej aktuell visas inte (väntar på Antons bekräftelse) |
| Svensk standard i koden | pågår | Klart: organisationsnummer, moms, telefon, postnummer, bolagsform, SNI, privatperson, relationen Ej aktuell, förlustorsak ur lista, personens källa och insamlingsdag, spärrlista med NIX-uppladdning. Inte gjort: SEK-format i hela ytan |
| Bolagsuppgifter ur SCB:s företagsregister | klart, utan nyckel | `scb.py`, `/v1/lookup/companies` och `/v1/companies/{id}/enrich`, migration 167 (`05c16340`, `d8a29aaf`), och rutan i fliken Källa samt Hämta ur registret i Nytt bolag (`a0b35b45`). Bara bolagsnivå. **Inte prövat mot SCB:** `SCB_API_NYCKEL` finns inte, och utan den svarar uppslagen 503. Se beslutsloggen om nyckelns villkor |
| Gemensam spärrlista för alla kanaler | klart | Migration 166, `sparr.py`, `/v1/suppressions` (`69b8537e`, `a4e2c742`) och vyn Spärrar (`04badf37`, `b5173b30`). Sändspärren och ringlistorna i leadsflödet läser listan, och kontrollen läser också leadets telefonnummer. 359 tester gröna för CRM, utskick, ringlistor och ärenden. Sedd i förhandsvisningen |
| Tunna webhooks för personer och enskilda firmor | klart | Id, objekt, typ, tid och fältnamn, aldrig posten (`69b8537e`) |
| Hjälprutan i CRM:et | klart | Samma komponent som i arbetsytan, från sidofältets fot (`80db6b8c`). Sedd mot förhandsvisningens svar, inte mot hjälpens backend |
| Sammanställning: vad som ändras mot Twenty och varför | klart | `docs/crm/SVENSK-STANDARD.md`, 81 rader och tio frågor till Anton |
| Bildgranskning av de svenska CRM-systemen | inte påbörjat | Texten finns i `svensk-03` |
| Oberoende granskning av gränssnittet | gjord en gång | Tre granskare på Opus (kod, användbarhet, tillgänglighet) gav 36 fynd på affärstavlan, historiken och filerna, och de som gällde gränssnittet är rättade (`b7e93ea3`). En andra omgång på Spärrar, Uppgifter, stegdialogen och registret gav 40 fynd, rättade i `494eaea4` och i backendbygge 5 (`d005b36f`, `83ed8c57`, migration 168). Inte rättat: kryssrutans tryckyta på telefon, en logg över uppladdningar i API:t, och namnen direkt i svaret från `/tasks` |
| Ett jobb som tömmer papperskorgen | klart | `stadning.py` (`9967d7f1`): ett varv efter uppstart och ett per dygn, en kund i taget, av med `CRM_STADJOBB=0`. Raderar för gott efter 30 dagar, som utlovat i gränssnittet |
| Bolagets affärer i bolagets panel | klart | Raden Affärer i bolagets översikt, med länk till tavlan och Ny affär (`b7e93ea3`) |
| Bild på varje vy i Twentys hostade app | pågår | 17 bilder, mobilvyn gick inte att fånga |
| Testkonton i källsystemen | väntar | Kräver Antons ja per konto |
| Buddy | väntar | Inget avtalsdatum. Körs mot testkonto |

### Var supportsystemet kopplar in

CRM:et lämnar ifrån sig en rapport för varje synkkörning som slutar med fel. Sessionen som
bygger supportärendena läser den här och svarar med ärendets nummer:

- `GET /api/admin/crm/supportrapporter?utan_arende=true` (huvudnyckeln): rapporter som inget
  ärende tagit emot än, hos alla kunder, nyast först.
- `GET /api/admin/crm/supportrapporter/{kund}/{körning}`: hela rapporten. Räknare,
  anslutningens inställningar och gällande mappning, antal per felkod och varje felrad
  med kod. Felaktiga värden står med sin form (`99 99 99 9`), aldrig med innehållet.
- `POST /api/admin/crm/supportrapporter/{kund}/{körning}/arende` med `{"nummer": "F-7KQ2"}`:
  numret visas sedan för kunden på körningen.

Sedan 2026-11-27 skapar CRM:et ärendet själv (`supportrapport.py`): systemet är rapportör,
ärendet är internt, och samma anslutning som faller igen lägger en händelse på det öppna
ärendet. De tre vägarna ovan står kvar för de fall där inget ärende gick att skapa (kunden
saknar arbetsyta, eller flaggan `CRM_SUPPORTARENDEN` är av).
Kod: `snajp-support/app/crm/supportrapport.py`, `snajp-support/app/api/admin_crm.py`.

### Disken på C: (2026-11-26)

C: var full (0 MB) när affärstavlan skulle committas, och committen föll. Sessionen tog
bort sin egen byggcache (`.next` i det här worktreet, 846 MB) och lade därefter cachen på
D: genom en länk: `.next` pekar på `D:\snajp-crm-next\cache`, och `D:\snajp-crm-next\node_modules`
pekar tillbaka på worktreets paket så att byggstegen hittar dem. C: har omkring 0,8 GB
ledigt (1,6 GB den 27 november), vilket inte räcker för en full `tsc` eller en `next dev` i ett annat worktree.
Två andra byggcachar ligger kvar orörda och går att återskapa: `snipe-leads\.next`
(0,52 GB) och `.claude\worktrees\sharp-hermann-8c9577\.next` (0,5 GB). Mappen
`D:\snajp-crm-next-cache` (255 MB) är en överbliven första variant som gick inte att ta
bort härifrån.

### Det Anton behöver veta om tillägget

Också plattformsadmin möts av "tillägget saknas" i CRM:et för en kund vars provperiod är
slut. Slå på tillägget Snajp CRM på kunden under Admin, kunden, Tillägg. Det slår igenom
inom en minut. Kunderna ser inte tillägget i sin lista förrän CRM:et öppnas för dem.

## Fas 4: Leads i CRM-miljön

Påbörjad 2026-11-27 på Antons ord. Byggs i samma worktree och gren som CRM-kärnan (disken rymmer inte
ett andra worktree med egna paket). Beställningarna för varje steg ligger i `docs/crm/bestallningar/`
(`ui-gemensamt.md`, `ui-steg-4-*.md`), och arbetsflödet är `docs/crm/bestallningar/crm-ui-steg.workflow.js`.

En rad per vy, i byggordningen ur funktionslistans avsnitt "Ordningen" (där steg 4.7 här är delat i två och bolagssöket står som eget steg). Raderna i
funktionslistan som hör till vyn står i noten.

| Steg | Vy | Läge | Not |
|---|---|---|---|
| 4.1 | Skalets förutsättningar: gruppen Iris, banderollen, notisräknaren, läsroll och kundbesök i `app/crm/layout.tsx` | byggt och granskat, inte kört inloggat | `6c8e0242`, `15968282`. SK-038–SK-045, SK-064, SK-067–SK-079, SK-155–SK-157, AD-005, AD-008–AD-011. Navigeringen är ett register (`lib/crm/navigering.ts`), banderollen bär kundbesök, läsroll, vybyte och demo, klockan öppnar notislistan. SK-039 är halvt: se "Öppet efter 4.1 och 4.2" |
| 4.2 | `/crm/iris/leads` med panelen `?lead=` | byggt och granskat, inte kört inloggat | `07f34196`, `6a017538`, `3b93e04c`. LR-001–LR-075, LR-090–LR-114 utom de som hör till 4.3, 4.9, 4.11 och 4.12. Webbgrinden sitter i `lib/crm/iris/webb.ts`: ytan visar bedömningen bara när svaret bär fälten. `signal_detalj` behövde ingen rättning (se beslutsloggen) |
| 4.3 | Utkastredigeraren och `/crm/iris/utkast` (Att granska, Skickas snart, Skickat) | byggt och granskat, inte kört inloggat | `fb8003e9`, `bf669477`, `c8985e14`. LU-030–LU-070, LU-080–LU-088, LU-150–LU-159, LU-172–LU-183, AP15. Redigeraren (`iris/Utkastredigerare.tsx`) används av utkastvyn, leadets panel och körningens sida. LU-032 och LU-174 hör till Iris-översikten, LU-081 till konversationerna, LU-158 till listorna, LU-179 till inställningarna |
| 4.4 | `/crm/iris/korningar` och `/crm/iris/korningar/[id]`, dialogen Kör Iris | byggt och granskat, inte kört inloggat | `4455670d`, `a92d9d3b`, `c8985e14`. LK-001–LK-057, LK-135–LK-138, OV-031, OV-032, OV-037. Demons exempelkörning (LK-015, LK-130–LK-133) väntar på steg 5.22, adminens testkörningar (LK-016, LK-134) hör till admin-loggen, diagrammen (OV-033–OV-036) till Iris-översikten |
| 4.5 | `/crm/installningar/iris` | byggt, granskat och rättat, sett i bild av orkestratören, inte kört inloggat | `0f379836`, `f9bb8e2c`. LK-060–LK-073, IN-100–IN-108, IN-110–IN-112, IN-144 (avsändare, schema och spärrlista bara som text: ingen kundändpunkt), LU-159, LU-179, LK-137, LK-138. Nytt mönster `Forhandsgranskning.tsx`. IN-109 hör till Synk. Allt skrivande är stängt under kundbesök (LeadsConfigRequest tar inte is_test) |
| 4.6 | Tråd- och inkorgsvyn och `/crm/iris/konversationer` | byggt, granskat och rättat, sett i bild av orkestratören, inte kört inloggat | `aca59cfb`, `37afd665`. LU-001–LU-024, LU-081 (med Hanterat och sökning i brödtext). Nytt mönster `Tradvy.tsx`. LU-089 och OV-105 avstådda (samma svar finns i Inkommande och trådarna). LU-110–LU-122 är backend och syns i tråden, händelseloggen och notiserna. Skrivandet är stängt under kundbesök |
| 4.7 | `/crm/iris/uppfoljningar` | byggt, granskat och rättat, sett i bild av orkestratören, inte kört inloggat | `eee49a35`, `d473cf87`. LU-100–LU-105, LU-107. LU-106 (sveppet på begäran) inte byggt: dagens app har ingen knapp |
| 4.8 | `/crm/iris/samtal` | byggt, granskat och rättat, sett i bild av orkestratören, inte kört inloggat | `eee49a35`, `d473cf87`. LU-130–LU-138, LU-170, LU-171. Ingen Ångra på ett samtalsutfall (backenden kan inte ändra ett samtal). Räknaren "ring i dag" på posten |
| 4.9 | `/crm/iris/listor` med import och säljlista | byggt, granskat och rättat, sett i bild av orkestratören, inte kört inloggat | `d62ee378`, `1bfba4c8`. LR-120–LR-135, LK-100–LK-106, LK-110 (gränssnittet), LK-113–LK-115, LK-117, LK-118, LK-143–LK-151. Nya mönster `Importguide.tsx` och `Cellfalt.tsx`. LR-133 och LK-147 byggda som vyn Befintliga kunder i Listor (ingen backendväg till /crm/bolag). LK-116 anropas inte av någon vy. Kopiera till kund döljs för kundlistor och webbpoollistor |
| 4.10 | `/crm/iris/kampanjer` | byggt, granskat och rättat, sett i bild av orkestratören, inte kört inloggat | `a3a84531`. LU-160–LU-162, Erbjudanden med A/B, LU-174 (demobesöken). Utskicket följs per kampanj och står kvar efter omladdning |
| 4.11 | `/crm/iris` Leads-översikten | byggt 2026-11-28 på Antons ord, sett i bild, inte granskat av en oberoende granskare, inte kört inloggat | `66c586d0`. LR-020–LR-027, LU-024, LU-032. LU-174 och OV-033–OV-036 (diagrammen över körningarna) byggda i `a3a84531` (se 4.12) |
| 4.12 | Bolagssöket i kommandopaletten | byggt, granskat och rättat, sett i bild av orkestratören, inte kört inloggat | `a3a84531`. LR-080–LR-082. Gruppen Leads ur `GET /leads/sok`. I samma commit: OV-033 (beställt och levererat per vecka), OV-034–OV-036 som ringar i Leads-översikten, kontaktvägen inlagd i det befintliga statuskortet, och kortet Listor (LR-026) |

### Antons första genomgång (2026-11-28)

Anton klickade igenom förhandsvisningen på Railway och gav åtta punkter och en ny navigering. Orden
står i `docs/BESLUT.md` 2026-11-28, formen i `DESIGN-CRM.md`. Byggt av huvudagenten själv (inget
arbetsflöde), sett i bild i 1440 ljust och mörkt och i 390, och med läsroll för uppgiftens panel.

| Punkt | Läge | Commit |
|---|---|---|
| Navigeringen i huvudkategorier | byggt, sett i bild | `ad8d2487` |
| 1 Texten bakom diagrammet | rättat: tipset överst, mittetiketten tonas bort, i alla ringar | `66c586d0` |
| 2 Menyn flyter ut | rättat: 232 px, ryms i sidofältet (mätt) | `ad8d2487` |
| 3 Synkkortet döljer menyposter | rättat av kategorierna (listan är kort). Kortet togs först bort och står tillbaka sedan Antons dom samma dag | `ad8d2487`, återställningen |
| 4 Jev | rättat: Förbedömning i gränssnittet, `jev` kvar i API:t | `c9a5a7ce` |
| 5 Skriv om bara A eller B | rättat: Email Studios åtta val och nytt utkast i samma kort | `c9a5a7ce` |
| 6 Tavlan i sidled | rättat: hjul, dra i tom yta, kanter, pilar, lista längst ned; ett drag öppnar inget kort (mätt) | `c9a5a7ce` |
| 7 Tooltip i hopfällt sidofält | rättat: ljus text på mörk platta (mätt) | `ad8d2487` |
| 8 Översikterna | total, Leads och Support byggda. Den totala fick tillbaka sina fyra paneler ur version 2 efter Antons dom | `66c586d0`, återställningen |
| 8 Uppgiftens panel | byggd, `?uppgift=<id>` | `66c586d0` |

Typkontrollen (CRM-mapparna) 0 fel, invarianterna 778 gröna och 91 överhoppade.

**Antons dom på första omgången (samma dag):** ytan hade blivit plattare. Bilderna var tagna utan
typsnitt (reservtypsnitt i alla 23), och synkkortet och översiktens fyra paneler var borttagna utan
att han bett om det. Återställt och omtaget, se `docs/BESLUT.md` 2026-11-28 (översta posten). Före-
och efterbilder ur samma server: nio blad oförändrade, och skillnaden som står kvar är det han
beställde. Före-bilden av översikten ligger som `bilder/genomgang1/fore-oversikt-1440.png`.

**Inte gjort och inte verifierat:** ingen oberoende granskare har läst de tre commitsen. Inget är kört
inloggat mot en riktig backend: översikternas svar i förhandsvisningen är skrivna efter backendkoden
(`svar/oversikt.ts`). Läsroll och kundbesök är sedda för uppgiftens panel, inte för översikterna.
Rullningen på tavlan är prövad med mus i Chromium, inte med styrplatta eller pekskärm. Anton har inte
sett något av det.

### Öppet efter 4.1 och 4.2

Det här är byggt i kod och sett i förhandsvisningen (påhittad data, anropen besvaras i webbläsaren).
Inget av det är kört inloggat mot en riktig backend.

1. **Läsroll och kundbesök i de äldre vyerna (SK-039).** Hjälparen `useSkrivratt()` finns i `kit.tsx` och
   används av skalet och Iris leads. Bolag, Personer, Affärer, Uppgifter, Synk, Spärrar och Utvecklare
   stänger inte av sina skrivande knappar än: proxyn stoppar skrivningen, men knappen ser tryckbar ut.
   Det är ett eget steg, efter fas 4.
2. **Demoläget med påhittade leads** (LR-009, LR-010, LR-052, LR-095) är inte byggt. Det hör ihop med
   steg 5.22, som väntar på Antons beslut om demon.
3. **Radanimationen när ett lead byter status** (LR-059) är inte byggd.
4. **Notiserna under ett kundbesök.** `POST /leads/notiser/last` skulle svara 422, eftersom proxyn lägger
   till `is_test` och modellen inte tar emot okända fält. Knappen Markera alla som lästa är därför
   avstängd under ett besök, med förklaring.
5. **Ifyllnaden vid Flytta till Iris.** Backenden svarar med meningar i `saknas`, inte med fältnamn, så
   gränssnittet kopplar meningen till fältet efter hur den börjar. Ändras formuleringen i
   `befordran.py:saknade_falt` hamnar meningen i en lista ovanför fälten. En fältnyckel i svaret vore
   säkrare.
6. **Texterna Kontakt och Dataskydd i arbetsytemenyn** är chattens formuleringar och kan behöva egna ord.
7. **Skicka på testytan:** innan rutan är ikryssad står knappen avstängd med texten "Skicka 0 mejl".
   Formuleringen bör bedömas.
8. **Inte sett i bild:** vybytets förlopp i banderollen, felrutan i panelens flikar när ett lead inte går
   att hämta, och fokusflytten efter statusbyte med tangentbordet. Lästa i koden.

### Öppet efter 4.3 och 4.4

1. **Styrningen av en vilande körning är byggarens val, inte Antons.** Pausa visas inte för en körning
   som vilar (letar vidare en gång per dygn), eftersom Återuppta väcker motorn direkt, utanför vilans
   takt. Avbryt står kvar. Dagens app visar Pausa även då. Anton bör bekräfta.
2. **Logik som är kopierad.** `delaMejl` och `forstaMening` ligger som kopior i `lib/crm/iris/mejl.ts`,
   eftersom dagens komponenter inte får röras och originalen ligger i `components/leads/`. Vid växlingen
   (fas 6) ska en av dem bort.
3. **Uppföljningarnas förlopp minns webbläsaren.** Det finns ingen ändpunkt som listar pågående
   uppföljningsjobb, så vyn sparar i `localStorage` vilka leads den följer och läser läget per lead. På
   en annan enhet syns förloppet först när uppföljningen står under Att granska.
4. **Inte sett i bild:** loggan i signaturen, mörkt läge på telefon, Tillbaka till Iris och en lyckad
   Ändra tid, och utkastet för ett lead utanför köns 200 nyaste på körningens sida. Läsroll och
   kundbesök är sedda av orkestratorn i 1440 för Utkast och Körningar.
5. **Kapplöpningarna** (byte av post medan AI:n svarar, två svar i fel ordning) är rättade i koden och
   lästa, men inte framkallade med fördröjda svar i webbläsaren.

### Saknas i backenden (samlat under fas 4, inget är byggt runt)

Gränssnittet visar det backenden svarar. Det här är ställen där ett fält eller en ändpunkt hade gjort
ytan bättre. Inget av det stoppar bygget, och inget är ändrat i `snajp-support/`.

| Vad | Följden i gränssnittet i dag |
|---|---|
| `befordra` svarar med meningar i `saknas`, inte med fältnamn | meningen kopplas till fältet efter hur den börjar |
| `processa-om` tar inget önskemål (bara konversationens `/utkast/generera` gör det) | fältet för önskemål visas bara där ytan tar emot det |
| Handlingskontrollen (`handlingar`) finns bara för konversationens svarsutkast | kön och leadets utkast har ingen kontroll av påståenden |
| Email Studio saknar åtgärden "längre" som AP15 nämner | åtta åtgärder, inte nio |
| Kön listar bara utkast som väntar på granskning | ett stoppat utkast syns med sitt skäl i leadets panel, inte i Att granska |
| Ingen ändpunkt listar pågående uppföljningsjobb | förloppet minns webbläsaren (punkt 3 ovan) |
| Ingen `GET /leads/queue/{id}` | utkastet på körningens sida byggs ur körningens svar, och AI-hjälpen saknar bolagets bakgrund för utkast utanför köns 200 nyaste |
| `GET /leads/korningar/{id}/utkast` bär inte `pafylld` och `pafylld_skal` | hela leadslistan hämtas för att märka påfyllda leads |
| En körning med egna bolag har inget motortillstånd i liggaren | körningens sida kan inte lista bolagen och hänvisar till Leads |
| Sammanfattningen och trattens steg och skäl är bara på svenska | de visas som de står även på engelska |
| `POST /leads/notiser/last` tar inte `is_test` | Markera alla som lästa är avstängd under kundbesök |
| Inget utskick har testläge (`queue/*/approve`, `skicka-nu`, `schemalagg`, `konversationer/*/utkast/skicka`, `korningar/*/utkast/skicka*`, `listor/*/koa`, `kampanjer/*/skicka*`), och proxyn stoppar dem inte | CRM:et stänger alla skickande knappar under kundbesök (`useSkrivratt("skicka")`). **Dagens app kan fortfarande skicka riktiga mejl under kundbesök.** Antons beslut: spärr i proxyn? |
| `webbpool.dolj` tar bara bort `webbniva` och `webbrevision`: `lan`, `signal_detalj` och `source_name="webbpool"` går ut till kunder som inte får se bedömningen | CRM:et visar dem inte, men svaret bär dem (gäller dagens app också). Rättas i backenden, Antons beslut |
| Konversationerna, Iris inställningar (`LeadsConfigRequest`), önskemål, samtal, import, kombinera, kampanjer och erbjudanden saknar testläge | skrivandet är stängt under kundbesök. Dagens app tillåter flera av dem |
| Överlämningens tilldelning och 30-minutersmål (LU-114) finns bara i `route_handoff` | en överlämning blir ingen uppgift |
| "I dag" i samtalslistorna räknas på UTC-datum | mellan 00 och 01/02 svensk tid saknar dagens rader märket |
| `GET /leads/korningar` stannar vid 100 rader utan datumfilter | veckografen över beställt och levererat säger när veckorna inte räcker |

## Fas 5: resten av appen

| Steg | Vy | Läge | Not |
|---|---|---|---|
| 5.1 | Inställningsskalet `/crm/installningar` | byggt, granskat och rättat, sett i bild av orkestratören, inte kört inloggat | `7bbd1b75`, `5aeb1df0`. IN-001–IN-018. Inte byggt: IN-013 (hör till Tema, 5.5), IN-018 (ett skal, frågan försvinner). Serverns 404-grind för sektionerna bara typkontrollerad (kräver inloggning) |
| 5.2 | Inställningar: Företaget, Vad ni säljer, Kunskapsbas, Så ska agenten låta | byggt, granskat och rättat, sett i bild av orkestratören, inte kört inloggat | `6c543796`, `e6ee0ba2`. IN-012, IN-020–IN-042, SU-120–SU-133. Inte byggt: IN-146 (ingen ändpunkt), IN-033 och SU-126 (översiktens kort, 5.12), IN-025, SU-131, SU-132. Saknas i backenden: ändra en artikel (`PUT /kb/<built-in function id>`), ändra bolagsuppgifter, röstens egen versionslista. Under kundbesök är sektionerna stängda (avviker från dagens app, Antons beslut) |
| 5.3 | Inställningar: När agenten får svara själv, Inkorgar | byggt, granskat och rättat, sett i bild av orkestratören, inte kört inloggat | `bfef46f9`, `8f34a97c`. IN-050–IN-076, SU-140–SU-168. Saknas i backenden: prova en enskild inkorg, syftet i `GET /inbox/mailboxes`, antalet ur första hämtningen, vilken inkorg som föll i `/inbox/sync`, lås eller version på `PUT /support/config` |
| 5.4 | Inställningar: Kanaler, Integrationer (nya ytor) | byggt, granskat och rättat 2026-12-02, sett i bild av orkestratören, inte kört inloggat | `c0f8e4f2`, `59eb1af8`, `8662037a`. SU-105, SU-107, SU-212, SU-213, IN-160–IN-165. Inte byggt: SU-106 och IN-166 (backend). Provanrop stoppas i proxyn under kundbesök (INV-SEC-015). Saknas i backenden: sparat provutfall, senaste fel per kanal |
| 5.5 | Inställningar: Team, Plan och fakturering, Tillägg, Notiser, Tema, Dataskydd, Kvitton | byggt, granskat och rättat 2026-12-02, sett i bild av orkestratören, inte kört inloggat | `31ef8050`, `d1cef445`. IN-080–IN-082, IN-090–IN-093, IN-120–IN-124, IN-143. Samma serveråtgärder som dagens sidor (`lib/actions/team.ts`, `notiser.ts`). Inte byggt: IN-083 (ingen skrivväg för rollbyte eller ta bort medlem), IN-094 och IN-095 (adminytan, 5.16), IN-125 (språket står i arbetsytemenyn), IN-145 (dagens app har ingen kvittoinställning), läget Följer systemet i Tema (cookien bär två lägen). Saknas i backenden: inget läser `notification_preferences`, så inga notismejl skickas |
| 5.6 | Inställningar: Plattformen (instruktioner, tvåstegsverifiering) | byggt, granskat och rättat 2026-12-02, sett i bild av orkestratören, inte kört inloggat | `e9961091`, `d1cef445`. IN-130–IN-137, AD-110–AD-116, SK-048. Grinden på servern: 404 för kund, läsroll, kundbesök och demovy (`plattformsvy`), och varje serveråtgärd kräver plattformsadmin. Hemligheten och koderna finns bara i minnet. Inte byggt: vem som sparade en version (backenden bär det inte). Öppet: med tvånget på stänger `app/crm/layout.tsx` CRM:et för en admin utan tvåfaktor, så inrullningen nås då bara på dagens sida |
| 5.7 | `/crm/kundtjanst` med Översikt, Ärenden, Testmail, Dolda | byggt, granskat och rättat 2026-12-01, sett i bild av orkestratören, inte kört inloggat | `66c586d0`, `4b225e6c`, `4552b1d1`. SU-001–SU-064. Lagt till: Dölj och Försök igen. Inte byggt: SU-029 till lead (finns inte i dagens inkorg), Eskalera (ingen ändpunkt), minidiagrammen i nyckeltalen (SU-050, SU-053), SU-032 och SU-042 (kölägen, 5.10), SU-044. Backenden läser inte om ett mejl som flyttats tillbaka från Dolda |
| 5.8 | `/crm/kundtjanst/testchatt` (chattvyn) | byggt, granskat och rättat 2026-12-02, sett i bild av orkestratören, inte kört inloggat | `5cf6b259`, `408a9e78`. SU-007, SU-070–SU-088. Mönstret `Chattvy.tsx`, logiken i `lib/crm/chatt.ts`. Inte byggt: SU-080 (skalets meny bär det), SU-085, SU-086, SU-088 (backend). Posten syns för läsrollen med läsläge i vyn: Antons beslut om den ska döljas |
| 5.9 | `/crm/kundtjanst/overlamnade` | byggt, granskat och rättat 2026-12-02, sett i bild av orkestratören, inte kört inloggat | `e0f8df30`, `d6fa75e3`, `ec455ba9`. SU-101–SU-104, SU-211 (bara via adressen). Inte byggt: SU-100, SU-218, SU-002 (Kör agent: portalens delar bor nu i CRM:et), SU-110 (API utan vy). Under kundbesök stoppar proxyn svar och återlämning (INV-SEC-015). Saknas i backenden: sparat leveransutfall, lista över samtal agenten äger |
| 5.10 | `/crm/att-gora` | byggt, granskat och rättat 2026-12-02, sett i bild av orkestratören, inte kört inloggat. **Utanför menyn (`iMenyn: false`): Anton avgör var kön står** | `85abb4d2`, `2afa1192`. OV-060, OV-061, OV-063–OV-075, OV-077 (genom länk till vyn), OV-078, KV-170 (länk till dagens kvittosida). Mönstret `Ko.tsx`, logiken i `lib/crm/attgora.ts`. Godkänn i raden visar hela mejlet, läser om posten före sändningen och tar aldrig ett tomt utkast. Inte byggt: OV-062 (nyckeltal per agent: upprepar översikten), OV-076 (pollning), detaljen i en panel på sidan. OV-079 står i Ärenden. Saknas i backenden: en räkneändpunkt för menyräknaren, total i `GET /inbox`, sändlås i `drafts.approve` |
| 5.11 | `/crm/larande` | byggt, granskat och rättat 2026-12-02, sett i bild av orkestratören, inte kört inloggat | `3d43fb62`, `b73cad88`. OV-080, OV-083–OV-086, OV-089–OV-091, SU-061, SU-132. Posten utanför menyn som i dag. Inte byggt: OV-087, OV-088 (testchatten bär dem), OV-081, OV-082 (backend). Saknas i backenden: statusspärr på godkänn, artikeln skapas efter att status satts |
| 5.12 | `/crm` Översikt utökad med agentavsnitt och Kom igång | byggt, granskat och rättat 2026-12-02, sett i bild av orkestratören, inte kört inloggat | `66c586d0`, `df012f6c`, `3566a000`. OV-032, OV-044, OV-045, OV-047, OV-048, OV-101 (Skickade, Svarsfrekvens, Eskalerade, med länk), SU-190, AD-138. Inget befintligt flyttat (före- och efterbild). Inte byggt: OV-043 (demoläget, Antons beslut), minidiagram i nyckeltalen (OV-023, SU-050, SU-053: inget mönster), SU-126 utöver antalet. Finns inte i det nya: OV-024, OV-027–OV-030, OV-038, OV-039, OV-041 (körningar per vecka, kostnad i kronor, dygnsbudget, per dag), se handoffen. Saknas i backenden: en källa för att målgruppen är granskad och rösten ändrad |
| 5.12b | Delarnas översikter: det av dagens översikt som saknades | byggt, granskat och rättat 2026-12-02, sett i bild av orkestratören, inte kört inloggat | `1ba2132b`, `4a1a328f`. OV-024, OV-027, OV-028, OV-030, OV-038, OV-039 (budgeten som stapel), OV-041, i `SupportOversiktVy` och `IrisOversiktVy`; `/crm` orörd. **Inte byggt: OV-029, kostnaden i kronor**: `lib/admin/halsa.ts` räknar på listpriset för en annan modell än driftens, och talet kan läsas som ett pris. Antons beslut. ISO-veckan rättad i `lib/crm/isovecka.ts`; `lib/admin/statistik.ts` bär kvar felet (v1 i stället för v53 från 2026-12-28) |
| 5.13 | `/crm/kvitton` (Översikt, Kvitton, assistenten) | byggt och rättat 2026-12-03, sett i bild av orkestratören, inte kört inloggat. Ingen oberoende granskare | `cd415f6f`, `a8707178`. Tre sidor. Vilande, bara plattformsadmin. Kvittoproxyn stoppar nu läsrollens och kundbesökets skrivningar (`lib/crm/kvittosparr.ts`). Inte byggt: KV-150–KV-153, KV-200, KV-201 (SIE4, avstämning, äldre chatten: kräver Antons ord), KV-05 och KV-190 (gamla adresser, växlingen) |
| 5.14 | `/crm/admin` Admin-översikt | byggt, granskat av en oberoende granskare och rättat 2026-12-03, sett i bild av orkestratören (1440 ljust och mörkt, 390), inte kört inloggat | `cd415f6f`, `b8ecd676`. AD-020–AD-027, demolänken läser adminvägen (SEC-08). Demoförfrågningar räknas för sig, inte som felrapporter |
| 5.15 | `/crm/admin/kunder` och `/crm/admin/kunder/[id]` (fyra flikar) | byggt, granskat av en oberoende granskare och rättat 2026-12-03, sett i bild av orkestratören (1440 ljust och mörkt, 390), inte kört inloggat | `cd415f6f`, `ac543893` (kortet Gränssnitt). AD-030–AD-077. Flytt till main kräver ett loggat kundbesök hos kunden, som i dag. Saknas i backenden: skrivväg för LK-126 och LK-127 |
| 5.16 | `/crm/admin/paket` | byggt, granskat av en oberoende granskare och rättat 2026-12-03, sett i bild av orkestratören (1440 ljust och mörkt, 390), inte kört inloggat | `cd415f6f`. AD-100–AD-105, IN-094, IN-095, KV-171 |
| 5.17 | `/crm/admin/logg` och `/crm/admin/logg/[id]` | byggt, granskat av en oberoende granskare och rättat 2026-12-03, sett i bild av orkestratören (1440 ljust och mörkt, 390), inte kört inloggat | `cd415f6f`. AD-080–AD-093, AD-130, AD-131, LK-134, KV-172. Stegspåret avgör stoppet ur grindens eget utfall. Inte byggt: snabbsöket under Testkörningar, AD-094 |
| 5.18 | Plattformsadmin i skalet: Byt kund, Admin/Demo, driftkort | byggt, granskat av en oberoende granskare och rättat 2026-12-03, sett i bild av orkestratören (1440 ljust och mörkt, 390), inte kört inloggat | `cd415f6f`. Gruppen Plattform i registret, grinden i `app/crm/admin/layout.tsx` |
| 5.19 | `/login` och `/auth/reset` i CRM:ets form | byggt som komponenter, granskat och rättat 2026-12-02, sett i bild av orkestratören. **Bara i förhandsvisningen** (`/forhandsvisning/crm-konto`, 404 i produktion): dagens sidor byts vid växlingen | `ca3b4836`, `40e40ceb`. SK-023–SK-031, SK-034–SK-036, SK-130–SK-137. `components/crm/app/konto/`, propparna är `typeof` dagens serveråtgärder. Inte byggt: SK-020–SK-022 (proxyn), SK-032, SK-033 (död kod), SK-175–SK-188 (serverlogik) |
| 5.20 | `/onboarding` i CRM:ets form | byggt som komponent, granskat och rättat 2026-12-02, sett i bild av orkestratören. Bara i förhandsvisningen | `ca3b4836`, `40e40ceb`. SK-046, SK-110–SK-119, SK-184. Dagens sex steg, inga belopp, två månader. Villkorsrutans etikett är satsen servern sparar som bevis; länkarna står under den (Astryx `CheckboxInput` tar bara text). Öppet för Anton: texten om att kunden själv kan byta paket (dagens ord, men det kan bara Snajp) |
| 5.21 | Installera som app, offline, kundens domän | byggt, granskat och rättat 2026-12-02, sett i bild av orkestratören, inte kört inloggat | `9ae07f80`, `40e40ceb`. Installera som app i arbetsytemenyn (inte i den publika demon) och offlineraden i banderollen. SK-001–SK-010, SK-150–SK-154, SK-170–SK-174 i övrigt oförändrade (ingen egen vy). Öppet för Anton: den installerade appen öppnar `/dashboard` (manifestet), och dagens installationsruta i rotlayouten syns också under `/crm` |
| 5.22 | Luckorna: demon, Duo-demon, demobokningen | byggt, granskat av en oberoende granskare och rättat 2026-12-03, sett i bild av orkestratören (1440 ljust och mörkt, 390), inte kört inloggat. Antons beslut 2026-12-03 (`docs/BESLUT.md`) | `ac543893`, `b8ecd676`. `/demo/crm` borttagen, `/duo-demo` leder till demon, demon per produkt (`/demo/bara-leads`, `/demo/bara-support`), demoförfrågan ger plattformsärende och mejl. Öppet: fem fall där en sparad förfrågan inte ger notis, gallring saknas (handoffen 2026-12-03) |

### Beställningarna (numreringen byggarna går efter)

Stegbeställningarna i `docs/crm/bestallningar/` är delade annorlunda än tabellen ovan från 5.14. Byggarna
går efter beställningarna:

| Beställning | Tabellens steg | Innehåll |
|---|---|---|
| `ui-steg-5-1.md` till `5-13.md` | 5.1 till 5.13 | Samma |
| `ui-steg-5-14.md` | 5.14 och 5.18 | Admin-översikten, plattformsadmin i skalet, och demolänken (Antons beslut 2026-11-29) |
| `ui-steg-5-15.md` | 5.15 | Kunderna och kundens sida |
| `ui-steg-5-16.md` | 5.16 och 5.17 | Paket och loggen |
| `ui-steg-5-17.md` | 5.19 och 5.20 | Inloggning, återställning och onboarding |
| `ui-steg-5-18.md` | 5.21 | Installera som app, offline, kundens domän |
| `ui-steg-5-19.md` | (ingen rad) | Läsroll och kundbesök i de äldre CRM-vyerna (SK-039): byggt, granskat och rättat, sett i bild av orkestratören, inte kört inloggat, `04ef9b3d`, `179e8539`. Kvar: backenden skickar demolänkens data till alla roller (`/leads/demobesok`, och klick och besök per erbjudande i `/leads/erbjudanden`); gränssnittet visar den bara i admin |
| `ui-steg-5-20.md` | 5.22 | Demons luckor. STOPP tills Anton beslutat om demon |

Parallellt arbete: `docs/crm/PAKET-PARALLELLT-ARBETE.md`. Den som bygger parallellt skriver sitt läge i
`docs/crm/parallellt/STATUS-<namn>.md`, inte här.

## Fas 6: växlingen

**Ersatt 2026-12-03 (fas 7).** Flaggorna `CRM_FOR_KUNDER`, `CRM_NYA_KUNDER`, `CRM_FOR_ADMIN`, arbetsytans `yta` och
kortet Gränssnitt är borttagna. Raderna nedan står kvar som historik.

**Koden är byggd bakom flaggor som står av (steg 6.1), granskad av en oberoende granskare och rättad
2026-12-03. Ingen flagga är satt i någon miljö, och inget är kört inloggat.** Commits: `dc16edba`,
`3fbfde22`, `0d596972`, `1ed1980e` (2026-11-29), `ac543893` (2026-12-03).

| Del | Läge |
|---|---|
| `CRM_FOR_KUNDER` och läget per arbetsyta (`workspaces.settings.yta`, migration 169) | byggt. Knappen finns i dagens admin och i `/crm/admin/kunder/<id>` (kortet Gränssnitt) |
| `CRM_NYA_KUNDER` (migration 170) | byggt |
| `CRM_FOR_ADMIN` (plattformsadmin, oberoende av kundernas) | byggt 2026-12-03, med egen omdirigeringstabell |
| Omdirigeringarna från `/dashboard`, `/settings`, `/admin` | byggt, i sidorna (inte i proxyn eller layouterna). Varje rad prövad i tre vyer i `lib/vaxling.test.ts` |
| Flaggorna av = dagens beteende | belagt rad för rad av granskaren; `proxy.ts`, `app/admin/layout.tsx` och `app/settings/layout.tsx` är oförändrade mot `main` |
| Inloggningen, återställningen och onboardingen | **inte inbytta**: CRM-formen finns bara i förhandsvisningen. Dagens sidor används |
| Dagens komponenter borttagna, kopierad logik sammanslagen (UI-27) | inte gjort. Görs först när allt är kört inloggat |

Så växlas en arbetsyta, och så backas den: `docs/crm/HANDOFF-2026-12-03-INFOR-MERGEN.md` § 4.

## Fas 7: det nya tar över /dashboard och /admin (2026-12-03)

Antons beställning och besked står ordagrant i `docs/BESLUT.md` (posten 2026-12-03 överst). Beställningarna:
`bestallningar/steg-7-*.md`. Arbetssätt: en Opus-byggare per del, oberoende granskare som bara läser, rättning
av samma byggare, och orkestratörens bilder (`bilder/steg7/`).

| Steg | Del | Läge | Not |
|---|---|---|---|
| 7.1 | Adresserna: `/dashboard/...` och `/admin/...`, nycklarna `leads` och `support`, `lib/crm/adress.ts` | byggt, oberoende granskat, sex fynd rättade, hela typkontrollen ren, inte kört inloggat | Ruttgruppen `app/(app)/`. Test fäller en hårdkodad `/crm/` och en `/dashboard/admin` |
| 7.2 | Gamla adresser leder vidare (`lib/crm/omdirigering.ts`) | byggt, test per rad och mot slingor | `/crm/...`, `/settings/...`, dagens flikar och länkar i skickade mejl |
| 7.3 | Dagens app i `app/gamla/` bakom nödbromsen `GAMLA_GRANSSNITTET=1` | byggt, beskrivet i `DEPLOY.md`. **Inte prövat i en webbläsare** | Tas bort en release senare, tillsammans med `app/gamla/` |
| 7.4 | Inloggningen och återställningen i ny form på `/login` och `/auth/reset` | byggt, sett i bild. Anton har inte sagt ja till utseendet | Knapparna för Google och Microsoft kunde aldrig fungera: rättat i 7.12 |
| 7.5 | Onboardingen: dagens utseende behålls (Antons besked), valet mellan provperiod och test i stället för kryssrutan | klart, sett i bild | `components/auth/OnboardingWizard.tsx`. Den nya formens `Onboarding.tsx` är inte inkopplad |
| 7.6 | Demon: `/demo` alltid båda agenterna, produktleden borta, banderollens två vägar | klart | En produkt för den inloggade: servergrind i `leads/layout.tsx` och `support/layout.tsx` |
| 7.7 | Testläget i backenden (`snajp-support/app/testlage.py`, kontraktet `TESTLAGE.md`, migration 172) | byggt, två oberoende granskningar, fynden rättade | Inget skickas, inga kopplingar, 10 körningar och 10 supportärenden per dygn, 5 leads per körning, 25 rader per lista, 5 meddelanden per ärende. Den delade kunden `testkund` är alltid i testläge |
| 7.8 | Testlägets ytor: banderollen, körnings- och listdialogerna, utkasten, testchatten, låsta inställningar, export, Starta provperioden, adminens undantag | byggt, oberoende granskat, fynden rättade, sett i bild | `components/crm/app/testlage/`. Förhandsvisningen: `?testlage=1` och `?testlage=slut` |
| 7.9 | Det jämförelsen fann saknas (`FLIKJAMFORELSE-2026-12-03.md`): snabbsöket under Testkörningar, felrapporter, demoförfrågningar och eskalerade ärenden per kund på Admin-översikten, Att göra i menyn | byggt, sett i bild | Ett enskilt eskalerat ärende går inte att öppna från admin: backenden lämnar bara antalet per kund |
| 7.10 | Agenter kunden inte har: mörklagda och låsta i menyn, med erbjudandets sida. Kvitton säger Kommer snart | klart, sett i bild | `AgentErbjudande.tsx`, `lib/crm/erbjudande.ts` |
| 7.11 | Kvitton: oberoende granskad för första gången, tio fel rättade | byggt | Byggs inte vidare (Antons ord). Det allvarligaste: Rensa kunde radera en annan period än den som visades |
| 7.12 | Kopplingarna verifierade (`KOPPLINGAR-VERIFIERING-2026-12-03.md`) | 19 kopplingar, alla med tester, fyra fel rättade | Ingen är prövad mot den riktiga tjänsten: kräver Antons konton |
| 7.13 | Demolänken i mejlen och tillägget Spårad webbplatslänk (`SPARAD-LANK.md`, migration 173) | byggt, oberoende granskat, tio fynd rättas | Tillägget är dolt för kunder tills Anton satt pris. Dataskyddet: rad 31 i `docs/JURIDIK_ATGARDER.md` |
| 7.14 | Chattwidgetens stabilitet (PR 129, 130, 132) sammanslagen från `development` | klart och pushat | Tre konflikter lösta |
| 7.15 | Kört inloggat i `development` som testkund | **inte gjort** | Antons ja finns. Migrationerna 172 och 173 körs där av sig själva vid pushen |

## Befintliga filer som ändrats utanför CRM:ets egna mappar

| Fil | Ändring | Commit |
|---|---|---|
| `app/globals.css` | Tailwinds grundstilar i kaskadlagret `tw-base` | e86d6675 |
| `lib/routes.ts`, `proxy.ts`, `lib/i18n.tsx`, `components/AppShell.tsx` | Rutten `/crm`, menyposten för plattformsadmin | e86d6675 |
| `tests/invariants/test_inv_ui_001.py` | `app/crm` och `components/crm/app` i grindens lista | e86d6675 |
| `snajp-support/app/api/deps.py`, `main.py`, `storage/*.py`, `leads/scheduler.py` | Nycklar med omfång, CRM-bolag som upptagna, kundadresser i sändspärren | 1cc6ff4d |
| `scripts/gdpr_radera.py`, `.github/workflows/verify.yml` | CRM-tabellerna i raderingen och i databastesterna | 1cc6ff4d |

## Kvoten

Veckokvoten 64 procent 2026-11-26. Se planens avsnitt 5.
