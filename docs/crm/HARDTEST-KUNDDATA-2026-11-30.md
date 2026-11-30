# Hårdtestet av kundens väg in med egen data (2026-11-30)

Antons handoff 2026-11-30 § 5: "kontrollera att en kund verkligen kan använda vårt API för att lägga in sina
kundlistor och data från egna system (även egengjorda), att datan dyker upp rätt hos oss, med så lite bortfall
och så hög anpassning som möjligt. Hårdtesta."

Det här är mätningen, vad som rättades och vad som står kvar att avgöra.

**Vad som är kört och inte:** allt nedan är kört mot appen i minnet (MemoryStorage). Mot Postgres finns ett
nytt test (`tests/db/test_crm_lagring.py`), som bara körs i Verify. Ingenting är kört i en miljö, och ingen
riktig kundfil har gått igenom: korpusen är påhittad, skriven efter de former jag känner till.

## Så mättes det

En påhittad kundstock med känt facit (`snajp-support/tests/crm/kunddata.py`): 120 bolag med 18 fält var. Samma
stock skrevs i tolv former som kunder har, och varje värde i de skrivsätt som förekommer. Organisationsnumret
skrivs på tio sätt (med streck, utan, med sekel, som momsnummer, med blanksteg, med tankstreck, som tal),
telefonnumret på tolv, datumet på fjorton, och så vidare. Formen väljs av radens nummer, så varje skrivsätt
finns i varje fil och utfallet är detsamma varje körning.

Varje form skickades som en sats till `POST /api/crm/v1/sync/companies` hos en tom kund. Sedan lästes bolagen
tillbaka med `GET /companies` och jämfördes med facit, fält för fält. Varje värde hamnar i en av tre högar:

- **rätt**: det sparade värdet är facits,
- **förklarat bortfall**: värdet saknas, och svaret säger varför (ett fältfel på raden, eller ett skäl till att
  raden hoppades över),
- **tyst bortfall**: värdet saknas eller är fel, och svaret säger ingenting.

Kör mätningen själv: `python -m tests.crm.kunddata` i `snajp-support/`. "Före" är samma korpus mot koden i
commit `1fdea55b`.

## Före och efter

12 former, 120 bolag, 18 fält: 25 920 värden.

| Form | Rätt före | Rätt efter | Vad som hände före |
|---|---:|---:|---|
| JSON med API:ts egna fältnamn | 2 116 | 2 160 | Excels löpnummer i ett datumfält sparades tyst som **1970-01-01** (16 värden). Flyttal i nummerfält gav fältfel (28) |
| JSON i camelCase ur ett eget system | 0 | 2 160 | `companyName` kändes inte igen: **inget bolag skapades**, alla 120 hoppades över med skälet `saknar_namn` |
| JSON ur ett äldre system, VERSALER utan å, ä, ö | 1 891 | 2 160 | `MOMSREGNR` föll bort tyst (120). `KUNDTYP` föll bort tyst, så **96 bolag blev kunder** fast de var prospekt, partner med mera |
| pandas `to_json` (flyttal, NaN) | 1 753 | 2 160 | `5560360793.0`, `11122.0`, `62010.0` och `701234567.0` gav fältfel (407 värden) |
| JSON med egna namn och kundens mappning | 0 | 2 160 | Mappningen avvisades: omsättning i tkr gick inte att räkna om (`faktor` fanns inte) |
| Svensk Excel, CSV UTF-8 med BOM | 2 107 | 2 160 | Fältfel för skrivsätt som går att tolka: hårt bindestreck, `12 st`, två mejladresser i fältet |
| Svensk Excel, CSV (avgränsad), Windows-1252 | 0 | 2 160 | **Hela filen avvisades**: 422 `invalid_encoding` |
| Engelsk export, komma och citat | 2 107 | 2 160 | Som UTF-8-filen |
| Excels Unicode-text, tabb, UTF-16 | 0 | 2 160 | **Hela filen avvisades**: 422 `invalid_encoding` |
| CSV med `sep=;`, andra svenska rubriker | 936 | 2 160 | Tio kolumner föll bort tyst (1 200 värden): `Organisationsnr`, `VAT-nummer`, `Juridisk form`, `Webbadress`, `E-postadress`, `Telefonnr`, `Besöksadress`, `Omsättning (kr)`, `Avtal t.o.m.`, `Ansvarig säljare` |
| Excel för Mac, Mac Roman, radslut CR | 0 | 2 160 | **Hela filen avvisades**: 422 `invalid_encoding` |
| Excel, CSV (MS-DOS), DOS-kodningen CP850 | 0 | 2 160 | **Hela filen avvisades**: 422 `invalid_encoding` |
| **Summa** | **10 910 (42,1 %)** | **25 920 (100 %)** | |

Före gick fem av tolv former inte in alls, en gav inga bolag, och i de sex som gick in föll 1 432 värden
bort utan att svaret sa något. Efter: inget tyst bortfall och inget förklarat.

Testet som håller det: `tests/crm/test_hardtest_kunddata.py::test_varje_form_gar_in_utan_bortfall`, ett fall
per form.

## Vad som rättades

**Filen tas som den är.** CSV läses i UTF-8 (med eller utan BOM), UTF-16, Windows-1252, Mac Roman och
DOS-kodningen CP850, med radslut LF, CRLF eller CR. Det är Excels alla fyra sätt att spara CSV och
Unicode-texten. En Excel-fil (`.xlsx`, `.xls`) ger 415 `unsupported_format` med besked om vad som ska göras, i
stället för "inte giltig JSON". Är filen UTF-8 läses den som UTF-8 vad avsändarens `charset` än påstår
(annars blev å till `Ã¥`).

**Webbens listimport fick DOS-kodningen också** (`lib/leads/importfil.ts`), så att samma fil läses lika på
båda ställena. Den läste redan de andra fyra, men en fil sparad som "CSV (MS-DOS)" kom in med `”` för ö och
`„` för ä, utan besked.

**Rubrikerna behöver inte heta som i API:t.** Namn jämförs utan skiftläge, skiljetecken och å, ä och ö:
`companyName`, `Company Name`, `COMPANY_NAME` och `company_name` är samma fält. Standardmappningen fick också
fler skrivsätt (`Organisationsnr`, `Webbadress`, `Kundtyp`, `Momsregnr` med flera).

**En kolumn faller aldrig bort utan besked.** Svaret bär `unmapped_fields`: namnet på varje fält i källan som
ingen regel läste, med antalet poster som hade ett värde där. Namnen, aldrig värdena. Det gäller också
nästlade fält (`nyckeltal.vinst_tkr`) och förhandsvisningen.

**Värden som ett kalkylblad eller ett skript har förstört läses som det de var.**

| In | Före | Efter |
|---|---|---|
| `5560360793.0`, `11122.0`, `62010.0` (flyttal ur pandas eller Excel) | fältfel | numret |
| Excels löpnummer `45322` i ett datumfält | **1970-01-01, utan besked** | 2024-01-31 |
| Ett litet tal (`5`) i ett datumfält | **1970-01-01, utan besked** | fältfelet `datum_ogiltigt` |
| `-`, `N/A`, `NULL`, `nan`, `#SAKNAS!`, JSON-värdet `NaN` | sparades som värde: ett bolag kunde heta `-` och en postort `nan` | tom cell |
| `2025-12-31T23:00:00Z` (midnatt i Sverige skriven som UTC) | 2025-12-31 | 2026-01-01 |
| `1 234 tkr`, `1,5 mkr`, rubriken `Omsättning (tkr)` | fältfel, eller ingen träff | kronor |
| `info@bolaget.se; ekonomi@bolaget.se` | fältfel | den första adressen, som för telefon |
| `556036‑0793` med hårt bindestreck | fältfel | numret |
| `Berg, Anna` i ett namnfält | förnamnet blev `Berg,` | efternamnet först |
| En status som uppslaget inte känner (`VIP`) | **blev tyst kund** | kund, och värdet räknas upp i svarets `unrecognized_values` |
| `0701234567` i kolumnen för antal anställda | **701 miljoner anställda, utan besked** | fältfelet `utanfor_intervall` |
| Ett organisationsnummer som tal i ett datumfält | **en dag år 2146, utan besked** | fältfelet `datum_ogiltigt` |
| `Anna Berg, VD` i ett namnfält | efternamnet blev `Berg, VD` | Anna, Berg och titeln VD |

**Kundens egen mappning kan räkna om.** `{"fran": "nyckeltal.oms_tkr", "faktor": 1000}`.

**Ett värde som ett uppslag inte känner sägs i svaret.** `unrecognized_values` räknar upp värdet, fältet
och antalet poster, så att kunden kan lägga det i sitt uppslag. Det är med flit inget fältfel: Lime skickar
relationen som ett tal ingen dokumenterat, Dynamics och Salesforce har kundtyper utan motsvarighet, och ett
fel på varje rad hade gett en supportrapport per synk. Min första rättning gjorde det till ett fältfel för
alla system; det upptäcktes vid genomläsningen och gjordes om innan något pushades.

**Dubbletter i samma fil utan organisationsnummer** blir en post (samma domän eller samma namn), som de
redan blev över två satser. Med nummer gällde det redan.

**Rubrikjämförelsen fick ett minne.** Den normaliserade varje nyckel om för varje synonym. 5 000 bolag två
gånger tog 199 sekunder i testet före och 55 efter.

## Det en riktig databas inte tar emot

Minneslagret i testerna tar emot allt. Postgres gör det inte, och fyra sorters värden hade fällt **hela
satsen med ett serverfel**, inte bara sin rad. De hittades vid genomläsningen, inte av mätningen:

| Värde | Varför det fäller | Nu |
|---|---|---|
| NUL-tecken i en text (`Nul\0l AB`) | Postgres tar inte emot NUL i text eller jsonb | tecknet tas bort |
| Ett halvt tecken (en avklippt emoji, `\ud83d`) | går inte att koda som UTF-8, varken till databasen eller i svaret | tecknet tas bort |
| Ett telefonnummer i kolumnen för antal anställda (`46701234567`) | kolumnen är 32 bitar | fältfelet `utanfor_intervall`, raden sparas |
| Oändligt (`Infinity` i JSON) eller ett tal på trettio siffror | två tolkar kraschade, och jsonb har inget oändligt | fältfel (`tal_ogiltigt`, `datum_ogiltigt`, `utanfor_intervall`) |

Tester: `test_varden_som_en_databas_inte_tar_emot_faller_aldrig_satsen` och
`test_tolkarna_kastar_bara_faltfel` (varje tolk med fyrtio sorters skräp: svaret är ett värde, ingenting
eller ett fältfel), och mot Postgres `tests/db/test_crm_lagring.py::
test_kundens_svaraste_varden_och_hela_korpusen_gar_in_i_databasen`. **Databastestet har inte körts än:**
det går inte att köra på Sebbes dator, och körs första gången i Verify när grenen pushas.

## Det som inte går att tolka

Det står kvar som fältfel på raden, med en kod, och resten av raden sparas. Testet
`test_otolkbara_varden_blir_faltfel_och_resten_av_raden_sparas` går igenom 21 sådana värden: fel
kontrollsiffra, `5,56036E+09` (Excel i grundpotensform), `10-19` anställda, `2024-02-30`, `3/31/2024`
(amerikansk ordning går inte att gissa), `tills vidare` som avtalsslut, ett telefonnummer utan riktnummer.
Ett fel värde sparas aldrig tyst.

## Listimportens endpoint, anropad direkt

`POST /api/leads/import` är byggd för webben, där webbläsaren redan läst filen (`lib/leads/import*.ts`,
hårdtestad sedan tidigare i `importkorpus.test.ts`: teckenkodningar, xlsx, rubrikrad). Ett eget system som
anropar den direkt skickar värdena som det har dem. Uppmätt:

| Prov | Före | Efter |
|---|---|---|
| Samma bolag, numret skrivet på nio sätt | 3 rader | 1 rad |
| **En befintlig kund i kundlistan med numret i momsform (`SE556036079301`), importerad igen under ett annat namn** | **importerades som ett nytt lead** | avvisas som befintlig kund |
| Organisationsnumret skickat som tal | hela importen 422 | går in |

Orsaken var `upptagna.orgnr_nyckel`: momsformen gav en nyckel av fel siffror (`6055433801` för
`5560554338`), och `5560360793.0` gav ingen nyckel alls. Samma nyckel används när Iris utesluter befintliga
kunder, så rättningen gäller dit också. Tester: `tests/leads/test_import_eget_system.py`.

## Att avgöra av Anton

1. **Leads-kundens väg.** En Leads-kund utan tillägget `crm` har i dag inget API för egna system.
   `/api/leads/import` kräver kundens fulla nyckel (inget omfång), tar rader som redan är mappade, och är inte
   dokumenterad för kunder. Förslag: ett eget omfång för import på samma läsare som CRM-synken (kodningar,
   rubriker, `unmapped_fields`), som skriver till kundlistan, så att kundens befintliga kunder utesluts av
   Iris utan att kunden får CRM:et. Inte byggt: det är ditt beslut.
2. **Två bolag som heter lika men har olika organisationsnummer räknas som dubbletter i listimporten**, och
   det andra hoppas över (redovisat som dubblett). I CRM-synken är de två bolag. Beslutet 2026-11-26 om
   `bara_orgnr` gäller CRM-kundlistor, inte en vanlig import.
3. **En tidpunkt i UTC blir dagen i Sverige.** Rätt för ett system som skriver svensk midnatt som UTC
   (`23:00Z`), vilket är vad JavaScript ger. Fel för ett system som skriver dagens sista sekund i UTC
   (`2026-12-31T23:59:59Z` blir den 1 januari). Rena datum och midnatt i UTC påverkas inte, och en tidpunkt
   med egen tidszon (`+02:00`, `-05:00`) behåller dagen den skrevs med.
4. **Rimlighetsgränser.** Antalet anställda får vara högst 9 999 999, och ett tal i ett datumfält måste bli
   ett år mellan 1900 och 2100. Det fångar ett telefonnummer eller organisationsnummer i fel kolumn, som
   annars sparades som ett tal. Ett utskrivet datum (`9999-12-31`) sparas som det står.
5. **Den lösa rubrikjämförelsen** kan i teorin träffa en kolumn kunden inte menade. Den används bara när
   den exakta nyckeln och den skiftlägeslösa inte träffar, och kundens egen mappning går alltid före.
6. **DOS-kodningen gissas på byten.** En fil utan BOM som inte är UTF-8 och saknar både Windows å, ä, ö och
   Windows citattecken och tankstreck, men har byten där DOS har å, ä och ö, läses som CP850. En
   Windows-fil helt utan å, ä och ö men med tecknen `„`, `†` eller `™` skulle läsas fel. För en svensk
   kundlista är det osannolikt, men det är en gissning.
7. **`unmapped_fields` står i svaret, inte på körningen.** Den som läser körningen efteråt
   (`GET /sync/runs/{id}`, eller körningsvyn i webben) ser inte vilka kolumner som inte användes. Att spara
   dem kräver en kolumn på körningen, alltså en migration.
8. **Inte byggt:** en titelrad före rubrikraden i en CSV (webbens import klarar det), och `.xlsx` direkt i
   API:t (webbens import klarar det; API:t svarar 415 med besked).

## Tillgången: en kund utan arbetsyta

Handoffens varning stämde. Med demonyckeln, som står som standardvärde i `config.py`, svarade
`GET /api/crm/v1/me` 200 med alla omfång, och det gick att skapa CRM-nycklar, skriva bolag och personer och
registrera webhooks i demokunden. En kund som lagts upp utan arbetsyta hade hela CRM:et utan tillägget.

Nu är svaret nej utan arbetsyta. Undantag är uttryckligt (`CRM_UTAN_ARBETSYTA`, id eller slug), demokunden
går inte att undanta, och demonyckeln avvisas redan i `require_crm_nyckel`. Tester:
`tests/crm/test_tillgang_utan_arbetsyta.py`.

Mätt i development-spegeln (bara läsning): 27 av 63 kunder saknar arbetsyta. Ingen av dem har en rad i någon
CRM-tabell eller en CRM-nyckel, och ingen arbetsyta har tillägget `crm`. Ingen tappar alltså något.
Följden att känna till: plattformsadminens demovy kör med demonyckeln och får nu "tillägget saknas" på
CRM-sidorna, som en Leads-kund utan CRM. Leads-sidorna påverkas inte.

## En rättelse om § 4

Databastestet för autopilotens liggare (`tests/db/test_autopilot_liggare_db.py`, skrivet i § 4) stod inte i
listan över databastester i Verify (`.github/workflows/verify.yml`). I det vanliga pytest-steget hoppas det
över, eftersom databasen inte finns där. Det har alltså **aldrig körts mot Postgres**, tvärtemot vad
handoffen och PR-beskrivningen sa. Det upptäcktes när § 5 fick sitt eget databastest. Testet står nu i
listan och körs första gången när grenen pushas. Faller det är det nya SQL:et i § 4 (markören för dagens
autopilotkörning och bokningen av uppföljningar) inte verifierat förrän det är rättat.
