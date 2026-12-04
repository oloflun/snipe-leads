# Testplan: Leads-kunden i det nya gränssnittet, kört inloggat (K5)

Skriven 2026-11-29 för punkt K5 i `VAXLINGEN-TILL-MAIN.md` § 0 (punkterna VER-01, VER-08, UI-40). Den gäller
bara Leads-vägen: Antons prioritering 2026-11-29 kväll säger att bara Leads går skarpt på main. Support,
Kunder och Data, Plattform och adminytan i det nya prövas inte här.

**Grinden:** varje rad nedan har utfallet *ja* med datum, eller ett fel som är rättat och prövat igen. En rad
som inte går att pröva skrivs som *ej prövad* med skälet. K6 (`crm` in i `development`) börjar först när
planen är genomgången.

## Var den körs

Aldrig mot `development` eller `main` med en riktig kunds data. Två vägar, Antons val (VER-10, VER-02):

1. **Railway-miljön `crm` med egen Postgres och påhittad data** (föreslagen). Kräver Antons ja till
   tjänsterna och att han lägger modellnyckeln och adminlösenordet (VER-11, skillen `api-key-setup`).
2. **Den lokala stacken** (`python scripts/lokal_stack.py --apply`). Kräver Docker och minst 4 GB ledigt
   virtuellt minne för databasen, backenden och webben samtidigt. Maskinen klarar det inte i dag.

Flaggorna i miljön: `CRM_FOR_KUNDER=1` på webben, läget `crm` på testkundens arbetsyta (Admin › kunden),
`CRM_FORHANDSVISNING` av.

## Testdata (påhittad)

| Vem | Vad |
|---|---|
| Testkund A | Arbetsyta med produkten Leads, utan tillägget `crm`, läget `crm`. Ägare och en läsroll (viewer). Iris-profil ifylld, minst en körning med leads, utkast, ett svar och ett samtal |
| Testkund B | Samma som A, för isoleringen: A:s id i en adress ska ge 404 eller tomt, aldrig B:s data |
| Webbyrå | En arbetsyta som står i `WEBBBEDOMNING_SYNLIG` (påhittad slug), för att se att bedömningen visas där och bara där |
| Plattformsadmin | Inloggad admin som går in i kundbesök hos A |

## Rollerna i varje rad

**K** = kunden (ägare), **L** = läsroll, **B** = plattformsadmin i kundbesök, **W** = webbyrån.
Varje rad prövas i alla roller som står i kolumnen. I varje vy kontrolleras också: svenska och engelska,
1440 ljust, 1440 mörkt och 390 utan vågrät rullning, inga svar 4xx eller 5xx i nätverket utom de väntade,
inga konsolfel, och att förlopp och utfall står kvar efter en omladdning (projektregeln 2026-10-10).

## Raderna

| # | Vy eller väg | Vad som prövas | Väntat | Roller | Utfall | Datum |
|---|---|---|---|---|---|---|
| 1 | Inloggning | Logga in som A | Landar på `/crm/oversikt`, inte `/dashboard` | K, L | *ej prövad* som K och L: `CRM_FOR_KUNDER` är av i main, så en kund når inte `/crm`. Som kund svarar `/crm` 404 och inloggningen landar i `/dashboard` | 2026-12-01 |
| 2 | Onboarding | Ny kund i läget `crm` går igenom onboardingen | Landar på `/crm/oversikt` | K | *ej prövad* i läget `crm` (flaggorna av). Onboardingen är genomförd med en testarbetsyta och landade i `/dashboard`; paketvalet visar inga belopp | 2026-12-01 |
| 3 | Gamla adresser | `/dashboard`, `/settings`, dagens Leads-adresser (bokmärken) | 307 till rätt `/crm/...`, ingen loop | K, L | *ej prövad* som K och L: `CRM_FOR_KUNDER` är av i main, så en kund når inte `/crm` | 2026-12-01 |
| 4 | Okänd adress | `/crm/finns-inte`, `/crm/bolag` (tillägget saknas) | 404 i skalets form, respektive sidan om tillägget, aldrig CRM-data | K | B: `/crm/bolag` visar sidan om tillägget, ingen CRM-data: *ja*. **Avvikelse:** `/crm/finns-inte` ger 404 med den allmänna 404-sidan, inte skalets form | 2026-12-01 |
| 5 | Menyn | Kategorierna | Översikt, Leads (nio vyer), Inställningar, arbetsytemenyn. Inte Support, Kunder, Data, Plattform | K, L, B | B: *ja* (Översikt, Leads, Inställningar, Till arbetsytan). K och L: ej prövade (flaggan) | 2026-12-01 |
| 6 | Översikten `/crm/oversikt` | Raden med fyra tal och panelerna | Svar från leads, Utkast att granska, Möten bokade, Uppgifter i dag; inga CRM-kort, ingen Nytt bolag; inga anrop till `/api/crm` (K1) | K, L, B | B: *ja* för talen, inga CRM-kort, ingen Nytt bolag. **Avvikelse mot raden:** skalet anropar `/api/snajp-support/crm/v1/me` en gång och får 403 (avsett, `Tillagg.tsx`), synligt som fel i konsolen | 2026-12-01 |
| 7 | Leads-översikten `/crm/iris` | Talen, ringarna, korten | Samma tal som dagens Leads-översikt för samma kund | K, L | B: öppnas. **Avvikelse:** översikten säger Att bearbeta 2, Leads visar 0 (provkörda leads räknas i översikten och ligger i en egen vy i listan) | 2026-12-01 |
| 8 | Leads `/crm/iris/leads` | Listan, filter, panelen `?lead=` | Leads ur körningen; webbbedömningen syns bara för W, och fälten `webbrevision`, `webbniva`, `lan` finns inte i A:s nätverkssvar | K, L, B, W | K i arbetsytan: `webbrevision`, `webbniva`, `lan` saknas i svaren för listan, leadet och utkastet: *ja*. B: listan öppnas. W: *ej prövad* (ingen webbyrå att logga in som) | 2026-12-01 |
| 9 | Isoleringen | B:s lead-id i A:s adress | 404 eller tomt, aldrig B:s data | K | *ej prövad*: kräver en andra testkund | 2026-12-01 |
| 10 | Konversationer | Tråd, svar, Hanterat | Tråden läses; svar går att skriva som K, är stängt som L och B | K, L, B | B: öppnas, tom (inga svar finns att läsa). Skrivning: *ej prövad* | 2026-12-01 |
| 11 | Samtal | Ringlista och återkoppling, ett utfall | Utfallet sparas och står kvar efter omladdning; stängt som L | K, L | B: öppnas, tom (inga kontaktade leads). Utfall: *ej prövat* | 2026-12-01 |
| 12 | Utkast | Granska, redigera, godkänn ett utkast | Godkänt utkast hamnar i Skickas snart; inget skickas som L eller B (knappen stängd, och direktanrop ger 403 om spärren SEC-10 är på) | K, L, B | B: Godkänn och skicka, Avvisa och Skriv om är stängda, med skälet om kundbesök: *ja*. Godkännande som K: *ej prövat* (inga utskick till riktiga bolag). Direktanropets 403: *ej prövat* av samma skäl | 2026-12-01 |
| 13 | Uppföljningar | Listan | Rätt leads, rätt ordning | K, L | B: öppnas, tom. *ja* så långt | 2026-12-01 |
| 14 | Körningar | Kör Iris med ett litet antal | Förloppet syns där körningen startades och står kvar efter omladdning; körningens sida visar utfallet; `webbpool_startad` finns inte i svaret | K, B | K i arbetsytan: förloppet syns där körningen startades och efter omladdning: *ja*. B: körningen står under Körningar (2 av 3 leads, Klar), och inget om webbpoolen i sidan | 2026-12-01 |
| 15 | Listor | Öppna en lista, importera en liten CSV | Raderna syns; inga webbpoolsfält (`signal_detalj`, `source_name` = webbpool) hos A | K, L, W | Import: *ej prövad* (webbläsarpanelen kan inte välja en fil). B: Listor visar tillvalet Leadslistor. **Avvikelse:** provkörningens ringlista (23 bolag) syns inte, fast körningens utfall pekar dit | 2026-12-01 |
| 16 | Kampanjer | Öppna en kampanj och erbjudandena | Demolänkens klick och besök syns inte för K eller L (SEC-08) | K, L, B | B: öppnas, inga kampanjer att öppna. *ej prövad* för klick och besök | 2026-12-01 |
| 17 | Inställningar | Företaget, Vad ni säljer, Så ska agenten låta, Iris, Inkorgar | Sparar som K, stängt som L och B; sektioner som inte är byggda leder till dagens `/settings/<sektion>` utan loop tillbaka till `/crm` | K, L, B | B: Företaget öppnas. Sparande som K och spärren som L: *ej prövade* | 2026-12-01 |
| 18 | CRM-API:t | `GET /api/snajp-support/crm/v1/companies` som A | 403 eller 404 (tillägget saknas; SEC-15 om provperioden) | K | B: 403 `addon_missing` med ett läsbart besked: *ja* | 2026-12-01 |
| 19 | Kommandopaletten | Sök ett bolag | Bara A:s leads | K | *ej prövad* | 2026-12-01 |
| 20 | Utloggning och språk | Byt språk, logga ut och in igen | Språket står kvar, ingen sida på fel språk | K | K i arbetsytan: språkbytet slår igenom och står kvar efter en sidladdning: *ja*. Utloggningen gör Sebbe själv | 2026-12-01 |

## Körd 2026-12-01, delvis

Körd i main med testkunden `testkund-29ba1597` (Antons beslut i handoffen 2026-11-30, inte någon av de två
vägarna ovan), i appens webbläsarpanel. Rollen B är prövad i det nya gränssnittet: 1440 och 390 utan vågrät
rullning på någon sida, mörkt läge (översikten och utkastets panel) och engelska.
Rollen K är bara prövad i arbetsytan, eftersom `CRM_FOR_KUNDER` är av i main. L, W och den andra testkunden
är inte prövade. Grinden är alltså
inte passerad. Detaljerna står i `HANDOFF-2026-11-30-TILL-SEBBE.md` § 10.

## När något fallerar

Skriv felet i raden (vy, roll, vad som hände, nätverkssvarets kod), rätta det på grenen, pröva raden igen
och skriv det nya utfallet. Ett fält som heter fel i förhandsvisningen rättas i förhandsvisningens svar
(`app/forhandsvisning/crm/svar/*.ts`) i samma commit som i vyn, så att de två inte glider isär.
