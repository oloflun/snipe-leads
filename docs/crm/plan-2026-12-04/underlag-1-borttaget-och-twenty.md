# Underlag 1: vad som försvann sedan kanban-versionen, och vad från Twenty som inte kom med

Datum: 2026-12-04. Skrivet av en läsande utredare (agent) på grenen `crm-arbete-anton`, HEAD `640f1cae`.
Inget är kört mot development eller någon databas; allt nedan är läst ur koden, git-historiken och
dokumenten i repot. Det som inte gick att belägga står sist under "Inte verifierat".

## Sammanfattning

Ingen av CRM-vyerna från kanban-versionen är borttagen ur koden. Bolag, Personer, Affärer med
kanban-tavlan, Uppgifter, Synk, Spärrar och Utvecklare finns kvar, och affärens panel har samma tre
flikar (Översikt, Historik, Filer) och samma fält som på bilden. Att Anton inte ser dem i development
beror på att de sju vyerna sedan 2026-11-29 är grindade på tillägget Snajp CRM (nyckeln `crm` på
arbetsytan), och att menyn bara visar dem när backenden svarar att arbetsytan når tillägget. Den
bilden Anton jämför med kom från förhandsvisningen, som i webbläsaren alltid svarar "ja" på frågan om
tillägget; i kanban-versionen stängde skalet dessutom hela CRM:et när tillägget saknades, så samma
arbetsyta hade då inte visat tavlan heller. Enligt beslutsloggen 2026-11-30 hade ingen arbetsyta i
development-spegeln tillägget `crm`, och provperioden räknas inte så länge `CRM_OPPEN` är osatt. För
att se vyerna ska tillägget Snajp CRM slås på för arbetsytan under Admin, Kunder, kunden, fliken
Agentprofil och tillägg (panelen Tillägg); det slår igenom inom en minut. Det som faktiskt är borta ur
sidofältet är länken Till arbetsytan (det finns ingen gammal arbetsyta att gå tillbaka till sedan
2026-12-03), synkkortet (ersatt av rutan Pågår) och den publika sidan `/demo/crm` (Antons beslut
2026-12-03); Hjälp och fel ligger nu i arbetsytemenyn. En samlad kundbild finns i bolagets panel:
fliken Historik visar CRM:ets ändringar, anteckningar, uppgifter, aktiviteter och affärer tillsammans
med bolagets leads, skickade mejl, svar, samtal och supportärenden, men det finns ingen helsida för
ett bolag och ingen mejl- eller kalenderflik. Mot Twenty saknas fortfarande hela områdena
arbetsflöden och automationer, mejl- och kalendersynk, egna dashboards, AI-agenter, sparade vyer med
filterbyggare, egna objekt och fält, import och export i gränssnittet samt favoriter. För de flesta av
de raderna finns ingen nedskriven motivering: paritetslistan märker dem "ej planerad", vilket enligt
dess egen definition bara betyder att planen saknar en fas för raden. Ett stickprov på 13 rader i
paritetslistan gav 4 inaktuella, alla åt det hållet att listan säger att mindre finns än det gör.

## Del A: vad som tagits bort eller dolts sedan kanban-versionen

### Vilken version som är kanban-versionen

Jag har valt commit `22f421fd` (2026-11-28 06:37), den sista commiten före `ad8d2487` (2026-11-28
12:25) som bytte sidofältets grupper mot huvudkategorier. Skälen:

- I `22f421fd` har `lib/crm/navigering.ts` grupperna Arbetsyta (Översikt, Bolag, Personer, Affärer,
  Uppgifter), Iris (Leads, Utkast, Körningar), Kundtjänst, Kvitton, Data och Plattform, och
  `components/crm/app/CrmRam.tsx` har Synkkortet, Hjälp och fel och Till arbetsytan i sidofältets fot.
  Det är exakt det Anton beskriver.
- Antons genomgång av förhandsvisningen på Railway 2026-11-28 (`docs/BESLUT.md`, posten "navigeringen i
  huvudkategorier och översikter per del", rad 1503 och framåt) nämner "Hubspot- synken svävar" och
  "Kanban-boarden är snygg men väldigt svår att navigera sidledes", alltså samma version. Den
  genomgången ledde till `ad8d2487`.
- Mellan `4455670d` (2026-11-27, Iris körningar) och `22f421fd` ändrades varken navigeringen eller
  CRM-vyerna, bara rättelser och dokument. Jämförelsen nedan gäller båda.

Designdomen 2026-11-26 (`docs/crm/DESIGN-CRM.md`, version 2 i `d438ff84`) och utvärderingen
`docs/crm/UTVARDERING-2026-11-28.md` beskriver samma skal.

### Grinden som döljer vyerna

- `lib/crm/navigering.ts:107-114` och `:191-193`: Bolag, Personer, Affärer, Uppgifter (kategorin
  Kunder) och Synk, Spärrar, Utvecklare (kategorin Data) har `tillagg: "crm"`. Grinden lades på i
  `3fbfde22` (2026-11-29, rättelser efter steg 6.1).
- `lib/crm/navigering.ts:239-245` (`narbar`): när skalet har ett besked om tillägget (`crm` satt) döljs
  posten om beskedet är nej. En kategori utan synlig post syns inte (`synligaKategorier`).
- `components/crm/app/Tillagg.tsx:42-59`: `useNarCrm` är sant bara när backenden svarat ja (eller inte
  svarat alls). Ett okänt läge räknas som nej, så menyn visar inte Kunder och Data förrän svaret kommit.
- `app/api/snajp-support/crm/tillgang/route.ts`: webbens väg frågar backendens `/api/crm/v1/me` och
  svarar `ja`, `saknas` eller `aktiveras`.
- `snajp-support/app/crm/tillgang.py:65-76` (`avgor`): ja om `crm` står i arbetsytans `addons`, eller om
  provperioden inte gått ut OCH `CRM_OPPEN=1`. `snajp-support/app/config.py:534-539`: `crm_oppen` är
  falskt som standard. `docs/crm/MAIN-KOPPLING-LEADS.md:58` säger att `CRM_OPPEN` är osatt med flit.
- `app/(app)/dashboard/bolag|personer|affarer|uppgifter|synk|sparrar|utvecklare/page.tsx`: varje sida
  är inlindad i `KraverTillagg`, som visar helsidan "Snajp CRM är inte påslaget för arbetsytan" när
  beskedet är `saknas`. För plattformsadmin säger helsidan var tillägget slås på
  (`Tillagg.tsx:105-140`).
- `docs/BESLUT.md:850-852` (2026-11-30): "ingen arbetsyta har tillägget `crm`" i development-spegeln.

### Vad som krävs för att Anton ska se vyerna i development

1. Öppna Admin, Kunder, välj arbetsytans kund (den som "Snajp Admin workspace" hör till), fliken
   Agentprofil och tillägg, panelen Tillägg, och slå på växeln Snajp CRM
   (`components/crm/app/admin/kunder/AgentprofilFlik.tsx:365-440`, sparar genom
   `lib/actions/tillagg.ts:sattTillagg` och databasfunktionen `set_workspace_addons`).
2. Backenden sparar svaret en minut per kund (`tillgang.py:33`, `_SEKUNDER = 60`), så det slår igenom
   inom en minut, och efter en omladdning syns kategorierna Kunder och Data i sidofältet.
3. Alternativet är `CRM_OPPEN=1` på api-tjänsten, som öppnar CRM:et för alla arbetsytor med en
   pågående provperiod. Det är ett beslut som enligt `MAIN-KOPPLING-LEADS.md:58` väntar på Antons ja och
   påverkar kunder, inte bara Anton.
4. Utan något av det: gå direkt till `/dashboard/affarer`. Sidan finns, men visar helsidan om tillägget.

### Tabellen

Lägena: **kvar** (synlig som förut), **dold** (koden finns, syns bara med tillägget Snajp CRM),
**flyttad**, **ändrad**, **ersatt**, **borttagen**.

| Vy eller funktion | Läge i kanban-versionen (`22f421fd`) | Läge i dag (`640f1cae`) | Vad som hänt | Källa |
|---|---|---|---|---|
| Sidofältets grupp Arbetsyta | Grupp med Översikt, Bolag, Personer, Affärer, Uppgifter, alltid synlig i förhandsvisningen | Kategorin Kunder med Bolag, Personer, Affärer, Uppgifter; Översikt är en fast post | Flyttad och **dold**: kategorin syns bara med tillägget | `ad8d2487` (kategorier, Antons beställning 2026-11-28), `3fbfde22` (grinden); `lib/crm/navigering.ts:107-114` |
| Översikt | Fast först i Arbetsyta, CRM:ets fyra paneler | Fast post. För plattformsadmin heter den Arbetsytan och står efter Admin-översikten; visar Leads, Support, uppgifter och, med tillägget, CRM:ets paneler | **Ändrad** | `b37a2f24`; `navigering.ts:203-217`, `:280-285`; `docs/BESLUT.md` 2026-11-28 rad 1503 och framåt |
| Översiktens fyra CRM-paneler (Bolag per relation, Senaste synkarna, Största orterna, Senast ändrade) och knappen Nytt bolag | Synliga | Finns, men bara när `harCrm` är sant | **Dold**. Togs bort 2026-11-28 av agenten och återställdes samma dag på Antons ord | `components/crm/app/OversiktVy.tsx:242`, `:731-848`; `docs/BESLUT.md:1469-1500` |
| Bolag (lista, vyerna Alla, Kunder, Papperskorg, Iris och Egna, sök, tre sorteringar, markering med åtgärdsrad) | Synlig | Oförändrad i sak; knapparna avstängda i läsroll och kundbesök | **Dold** | `app/(app)/dashboard/bolag/page.tsx` (`KraverTillagg`); diffen i `BolagVy.tsx` är bara skrivrätt och adress |
| Bolagets panel (flikarna Översikt, Personer, Historik, Filer, Källa) | Synlig | Samma fem flikar | **Dold** | `components/crm/app/BolagPanel.tsx:59`, `:324-343` |
| Personer och personens panel | Synlig | Oförändrad i sak | **Dold** | `app/(app)/dashboard/personer/page.tsx`; `PersonPanel.tsx` |
| Affärer med kanban-tavlan (dra mellan steg, Anpassa stegen, Ny affär per kolumn, öppet och viktat värde, ångra stegbyte, Papperskorg som vy) | Synlig | Samma tavla; nytt: pilar för att bläddra i sidled och rullning som inte öppnar kort (Antons punkt 6); dragning av i läsroll | **Dold** (och ändrad) | `components/crm/app/AffarerVy.tsx:29`, `:87`, `:538`; `tavlarullning.ts`; `app/(app)/dashboard/affarer/page.tsx` |
| Affärens panel (flikarna Översikt, Historik, Filer; Steg, Plats i steget, Belopp, Sannolikhet, Väntat avslut; Kopplingar Bolag, Kontaktperson, Ansvarig) | Synlig | Samma flikar och fält | **Dold** | `components/crm/app/AffarPanel.tsx` (`type Flik = "oversikt" \| "historik" \| "filer"` i båda versionerna) |
| Uppgifter (samlad lista) | Synlig | Samma lista; nytt: uppgiften öppnas i en panel med affären och kunden (Antons punkt 8, 2026-11-28) | **Dold** (och utökad) | `app/(app)/dashboard/uppgifter/page.tsx`; `UppgiftPanel.tsx`; `docs/BESLUT.md:1530-1532` |
| Historik med skrivyta (anteckning, uppgift, aktivitet, utfall) och Filer | Synlig i panelerna | Samma; anteckningar, uppgifter och aktiviteter går att ändra och ta bort | **Dold** (och utökad) | `components/crm/app/Tidslinje.tsx:102`, `:309`; `Bilagor.tsx` |
| Grupp Iris (Leads, Utkast, Körningar) | Grupp med tre poster under `/crm/iris/...` | Kategorin Leads: Översikt, Leads, Konversationer, Samtal, Utkast, Uppföljningar, Körningar, Listor, Kampanjer under `/dashboard/leads/...` | **Flyttad** och utökad; kräver produkten Leads, inte tillägget | `navigering.ts:115-145`; `6ab99dd5` (adresserna) |
| Grupp Data (Synk, Spärrar, Utvecklare med API-nycklar och webhooks) | Synlig | Samma tre vyer | **Dold** | `navigering.ts:191-193`; `app/(app)/dashboard/synk|sparrar|utvecklare/page.tsx` |
| Synkkortet i sidofältets fot ("HubSpot, synkar nu") | Synligt, kunde skymma menyn | Rutan Pågår: synk, pågående körning eller supportsamtal, går att stänga; synkdelen bara med tillägget | **Ersatt** på Antons beställning 2026-12-03 | `ac543893`; `components/crm/app/pagar/PagarKalla.tsx:21-24`; `docs/BESLUT.md:136-170` |
| Hjälp och fel | Egen post i sidofältets fot | I arbetsytemenyn, med talet för väntande ärenden | **Flyttad** | `ad8d2487`; `docs/BESLUT.md:1546` (punkt 4); `CrmRam.tsx` (`Arbetsytemeny`, `oppnaHjalp`) |
| Till arbetsytan | Post i sidofältets fot för plattformsadmin, länk till dagens `/dashboard` | Finns inte | **Borttagen**. Skäl i commit: det nya gränssnittet tar över `/dashboard` och `/admin`; dagens app ligger i `app/gamla/` bakom nödbromsen `GAMLA_GRANSSNITTET=1` | `6ab99dd5` (2026-12-03), Antons ord citerade i commiten: "befintliga /dashboard och /admin ska ersättas helt av det nya CRM:et" |
| Kommandopaletten (Ctrl K) | Gå till, Skapa (Nytt bolag, Ny affär, Ny uppgift, Ny anslutning, Ny spärr, Ny nyckel) och bolagssök | Samma plus leadssök, inställningarnas sektioner, Kör Iris, Importera lista och Byt kund; Skapa-gruppen och bolagssöket bara med tillägget | **Ändrad** (CRM-delen dold) | `components/crm/app/Kommandopalett.tsx:100-102`, `:122-156`, `:179` |
| Banderoll, notiser, läsroll, kundbesök, arbetsytemeny | Synliga | Synliga; i läsroll och kundbesök står skrivknappar kvar men avstängda (SK-039) | **Kvar** (ändrad i detalj) | `Banderoll.tsx`, `Notiser.tsx`, `kit.tsx` (`useSkrivratt`) |
| Inställningar som fast post i sidofältet | Nåddes via arbetsytemenyn | Fast post längst ned | **Ny** (inget togs bort) | `CrmRam.tsx:525`; `docs/BESLUT.md:1503` och framåt |
| Förhandsvisningen `/forhandsvisning/crm/...` | Visade allt, svarade "ja" på tillägget | Visar fortfarande allt, utom med `?tillagg=saknas` | **Kvar** | `app/forhandsvisning/crm/Forhandsvisning.tsx:792-801` |
| Publika sidan `/demo/crm` (kundlista in som CSV, en Email studio per kund) | Fanns (`components/crm/CrmDemo.tsx`) | Leder till Listor | **Borttagen**. Antons ord 2026-12-03: "Skippa den sidan helt, innehållet där täcks av Listor i CRM:et" | `ac543893`; `docs/BESLUT.md:138-150` |

Antal rader per läge i Del A (20 rader): dold 10, flyttad 2, ändrad 2, ersatt 1, borttagen 2, kvar 2,
ny 1.

**Är något faktiskt borta?** Av CRM-funktionerna för kundöversikt och hantering: nej. Varje vy, panel,
flik och fält från kanban-versionen finns i koden. Borta är bara länken Till arbetsytan, synkkortet (i
sin gamla form) och den publika demosidan `/demo/crm`. En viktig skillnad i läget: i kanban-versionen
stängde skalet hela CRM:et när tillägget saknades (`22f421fd:components/crm/app/CrmRam.tsx:170-171`,
`if (tillgang === "saknas") return <TillaggSaknas />`). Inloggad i en arbetsyta utan tillägget hade
Anton alltså inte sett tavlan då heller; han såg den i förhandsvisningen, som svarar ja i webbläsaren.

### Finns en samlad kundöversikt?

Delvis. Bolagets panel (`BolagPanel.tsx`) har fem flikar: Översikt (allmänna fält, Kontakta inte,
bolagets affärer med Ny affär, Iris-läget med lead och utfall), Personer, Historik, Filer och Källa.
Fliken Historik är bolagets samlade tidslinje (`components/crm/app/Tidslinje.tsx`, backend
`snajp-support/app/crm/tidslinje.py`, typerna i `snajp-support/app/api/crm_v1_tidslinje.py:27-35`):

- ur CRM:et: skapad, ändrad, raderad, återställd, anteckningar, uppgifter, aktiviteter (samtal, möte,
  mejl, besök, annat), affär skapad och affär avslutad;
- ur Leads: lead skapat, leadets status, mejl skickat, uppföljning skickad, svar, konversationens steg,
  möte bokat, överlämnat, samtal och utfall;
- ur Support: supportärenden.

Det som saknas för en full kundöversikt, enligt paritetslistan och koden: ingen helsida för bolaget
(`app/(app)/dashboard/bolag/` har bara `page.tsx`; PS-009 och PS-111), ingen mejlflik där en tråd går
att läsa (PS-126 delvis), ingen kalenderflik (PS-160 inte gjord), inget filter eller "hämta fler" i
historiken (panelen läser 200 rader), och historiken visar vilka fält som ändrats men inte värdena
(PS-124, med flit). Personens Historik bär samma källor för personens exakta adress.

## Del B: det från Twenty som inte kom med

Underlaget är paritetslistan `docs/crm/PARITET.md` (senast uppdaterad 2026-11-27, 3 665 rader) och
områdesfilerna i `docs/crm/paritet/`. Talen i tabellerna är räknade ur områdesfilerna i dag; de skiljer
sig något från sammanställningen i `PARITET.md` för område 03 (247 rader mot 241) och 07 (358 mot 351).

**Det gemensamma skälet för hela förlagan.** `docs/BESLUT.md:2116-2150` (2026-11-25, Anton): "Snajp CRM
byggs som Snajps egen kod efter en beteende- och funktionsspecifikation (alternativ A). Twenty forkas
inte." Följden, ur samma post: det som är Enterprise-licensierat i Twenty "måste skrivas själv i båda
fallen om inget ska skäras bort". Det beslutet är en motivering för varför inget kopierades, inte för
att en viss funktion utelämnades.

**Vad "ej planerad" betyder.** Områdesfilerna skriver det själva: "\"Ej planerad\" i kolumnen Fas
betyder att planen inte har någon fas för raden" (`docs/crm/paritet/paritet-06-arbetsfloden-automationer.md:7`).
Det är alltså ingen motivering. Där kolumnen bara säger "finns inte" står det nedan som "ingen
motivering nedskriven".

**Avstår-raderna** (397 i sammanställningen) har alltid ett skäl, och skälen är av fyra slag:
Enterprise-fil i förlagan, gäller bara egen drift av Twenty, ersätts av något Snajp redan har, eller
strider mot en regel. De räknas inte som utelämnade funktioner nedan, utom där skälet är ett eget val.

Märkningen **[Ny beställning]** står på rader som rör Antons nya beställning: kalender, möten,
mötesbokning, mejlsynk, tidslinje per bolag och automationer.

### Antal per område och läge

| Område | Rader | Verifierad | Byggd | Delvis | Inte gjord | Avstår | Inte gjord eller delvis utan fas ("ej planerad") |
|---|---:|---:|---:|---:|---:|---:|---:|
| 01 Datamodell, fält, relationer | 210 | 4 | 4 | 75 | 110 | 17 | 147 |
| 02 Vyer, filter, sortering, gruppering | 208 | 3 | 2 | 54 | 147 | 2 | 14 (126 står som "senare") |
| 03 Postsida, tidslinje, anteckningar, uppgifter | 247 | 25 | 2 | 83 | 126 | 11 | 72 |
| 04 Navigering, kommandomeny, sök, favoriter | 166 | 2 | 6 | 40 | 117 | 1 | 87 |
| 05 Mejl, kalender, synk, utskick | 347 | 0 | 0 | 14 | 317 | 16 | 194 |
| 06 Arbetsflöden och automationer | 291 | 0 | 0 | 10 | 270 | 11 | 276 |
| 07 API, webhooks, appar, MCP | 358 | 24 | 6 | 45 | 263 | 20 | 304 |
| 08 Inloggning, arbetsyta, roller, säkerhet | 346 | 11 | 7 | 91 | 96 | 141 | 112 |
| 09 Import, export, dubbletter, berikning | 203 | 25 | 15 | 41 | 117 | 5 | 104 |
| 10 Dashboards och diagram | 192 | 1 | 0 | 32 | 154 | 5 | 186 |
| 11 AI-agenter och färdiga appar | 271 | 0 | 0 | 2 | 259 | 10 | 241 |

Område 12 (UI-system), 13 (handboken) och 99a till 99c (luckgranskningar) räknar delvis samma
funktioner en gång till (`PARITET.md:56-59`) och är inte uppdelade här.

### 01 Datamodell, fält och relationer

| Funktion i Twenty (ID där det finns) | Snajps CRM i dag | Läge | Nedskriven motivering |
|---|---|---|---|
| Egna objekt (en ny posttyp som Projekt eller Avtal) och en sida för datamodellen | Sju fasta objekt | inte gjord, ej planerad | Ingen motivering nedskriven |
| Egna fält med typ, etikett och visning (DM-001 m.fl.) | Upp till 50 lösa värden i `custom` via API:t, osynliga i gränssnittet | delvis, ej planerad | Ingen motivering nedskriven. Namnrummet `custom` motiveras som skydd mot krockar (DM-041, DM-269: "Ersätts av att egna värden ligger i ett eget namnrum") |
| Val-, flervals-, betygs- och taggfält som administratören bestämmer | Bara affärens steg går att anpassa | inte gjord | Ingen motivering nedskriven |
| Egna relationer, många-till-många, moderbolag | En person hör till högst ett bolag | inte gjord | Ingen motivering nedskriven |
| Flervärdesfält (flera e-postadresser, telefoner, LinkedIn) | Ett värde per fält | inte gjord | Ingen motivering nedskriven |
| Skapad av och ändrad av på posten; ansvarig som koppling till en användare | Ansvarig är fritext | inte gjord | Ingen motivering nedskriven |
| Formaterad text i anteckningar | Ren text | inte gjord | Ingen motivering nedskriven |
| Valideringsregler (DM-155 till DM-159, DM-192, DM-212) | Fasta kontroller i `falt.py` | avstår | "Enterprise-fil i förlagan." (`paritet-01`, DM-155) |
| Belopp med godtycklig precision (DM-004) | Hela kronor som heltal | avstår | "beslutat i `docs/crm/SVENSK-STANDARD.md`" (`paritet-01`, DM-004) |

### 02 Vyer, filter, sortering och gruppering

| Funktion i Twenty | Snajps CRM i dag | Läge | Nedskriven motivering |
|---|---|---|---|
| Sparade vyer: skapa, döp om, dela, privat (VY-068 m.fl.) | Inga i CRM-registret; Leads-listan har sparade vyer (`iris/LeadsVy.tsx:195-220`) | inte gjord, fas 4 | Ingen motivering nedskriven |
| Filterbyggare med fält och villkor, filterchips, OCH- och ELLER-grupper | Fritextsökning och fasta relationsvyer | inte gjord, "senare" | Ingen motivering nedskriven |
| Sortering på valfritt fält och i flera nivåer | Tre fasta sorteringar | inte gjord | Ingen motivering nedskriven |
| Välja, dölja, flytta och bredda kolumner (VY-118 m.fl.) | Fasta kolumner | inte gjord, "senare" | Ingen motivering nedskriven |
| Redigering direkt i cellen, tangentbordsnavigering | Allt via dialog | inte gjord | Ingen motivering nedskriven |
| Gruppering av tabellen och summeringar per kolumn | Antal och andel kunder i räknefoten; antal och belopp per steg på tavlan | delvis | Ingen motivering nedskriven |
| Kalendervy | Finns inte | inte gjord | Ingen motivering nedskriven **[Ny beställning]** |
| Affärer som lista med filter, flera tavlor | Bara en tavla (och papperskorgen) | inte gjord | Ingen motivering nedskriven (`PARITET.md:96-99` nämner det som rest) |
| Var en post öppnas, panel eller helsida (VY-023) | Alltid panel | avstår | "posten öppnas alltid i panelen" (`paritet-02`, VY-023) |

### 03 Postsida, tidslinje, anteckningar och uppgifter

| Funktion i Twenty | Snajps CRM i dag | Läge | Nedskriven motivering |
|---|---|---|---|
| Helsida för en post med brödsmula, nästa och föregående post (PS-009) | Bara panelen | inte gjord / avstår | "Ersätts av det Snajp redan har: posten öppnas alltid i panelen (`docs/crm/DESIGN-CRM.md` § Postens panel" (`paritet-03`, PS-111) |
| Anteckning, uppgift och aktivitet som egna flikar | Skrivs i Historik | ändrat med flit | "Fem flikar ryms inte i panelens bredd på telefon, och en säljare skriver sin anteckning i samma rörelse som den läser den förra." (`docs/BESLUT.md:1810-1812`, agentens val 2026-11-26) |
| Tidslinjen visar värdet före och efter en ändring (PS-124) | Bara vilka fält som ändrats | delvis | "loggen bär med flit inga värden, så att den inte blir ett register över det som raderats" (`paritet-03`, PS-124) **[Ny beställning: tidslinje]** |
| Tidslinjen per bolag med filter, gruppering per månad och "hämta fler" | Samlad historik (CRM, Leads, Support), 200 rader, utan filter | delvis | Ingen motivering nedskriven **[Ny beställning: tidslinje]** |
| Mejl och kalenderhändelser som kort på posten (PS-126, PS-157) | Iris mejl och svar i historiken; ingen tråd att läsa | delvis | Ingen motivering nedskriven **[Ny beställning: mejl]** |
| Kalenderflik på posten och skapa kalenderhändelse med deltagare (PS-160, PS-161) | Ett möte kan loggas som aktivitet | inte gjord, "senare" | "Ingen kalendersynk." / "Ingen kalender i CRM:et." är konstateranden, ingen motivering **[Ny beställning: kalender, möten]** |
| Rik text i anteckningar (PS-023) | Ren text | inte gjord, fas 3 | Ingen motivering nedskriven |
| Redigering på plats i fält och rubrik (PS-058, PS-061) | Dialog | delvis / inte gjord, fas 3 | Ingen motivering nedskriven |
| Anpassa postsidans layout, flikar och widgetar | Fasta | inte gjord | Ingen motivering nedskriven; luckan säger bara "är inte planerad" (`paritet-03`, lucka 10) |
| Dela en post med personer eller roller (PS-112) | Finns inte | avstår | "Enterprise-fil i förlagan." |

### 04 Navigering, kommandomeny, sök och favoriter

| Funktion i Twenty | Snajps CRM i dag | Läge | Nedskriven motivering |
|---|---|---|---|
| Favoriter och egna menyposter, mappar i sidofältet (NAV-016, NAV-069, NAV-093) | Finns inte | inte gjord, ej planerad | Ingen motivering nedskriven |
| Global sökning över alla objekt med rangordning | Varje lista söker i sina kolumner; paletten söker bolag och leads | delvis | Ingen motivering nedskriven |
| Kommandon på markering och på den post man står på, högerklicksmeny | Gå till, Skapa och sök | delvis | Ingen motivering nedskriven |
| Kortkommandon utöver Ctrl K (`/`, G-sekvenser, hjälpmeny) | Bara Ctrl K | inte gjord | Ingen motivering nedskriven |
| Permanent radering i papperskorgen i gränssnittet | Bara i API:t | inte gjord | Ingen motivering nedskriven |
| AI-chattinkorg med olästa (NAV-105) | Finns inte | inte gjord | Ingen motivering nedskriven |

### 05 Mejl, kalender, synk och utskick

Hela området är i stort sett ogjort: 317 av 347 rader. Paritetsfilens inledning: "Snajp CRM har i dag
ingen egen mejl- eller kalendersynk och inga utskick" (`paritet-05`, rad 3).

| Funktion i Twenty | Snajps CRM i dag | Läge | Nedskriven motivering |
|---|---|---|---|
| Ansluta Google (Gmail och Google Kalender) och Microsoft med OAuth (MK-A01, MK-A02) | Finns inte; Snajps inkorgar kopplas med IMAP och applösenord utanför CRM:et | inte gjord, ej planerad | Ingen motivering nedskriven. Raden konstaterar "Snajp kopplar inkorgar med IMAP och applösenord, aldrig OAuth (funktionslistan IN-074)" **[Ny beställning: mejlsynk, kalender]** |
| Egen server med IMAP, SMTP och CalDAV (MK-A06) | IMAP finns i Snajps inställningar, CalDAV inte alls | inte gjord, fas 5 | Ingen motivering nedskriven **[Ny beställning: kalender, mejlsynk]** |
| Mejl synkas in på person, bolag och affär | Bara Snajps egna utskick och svar når tidslinjen | inte gjord | Ingen motivering nedskriven **[Ny beställning: mejlsynk]** |
| Kalendersynk, möten på posterna, boka möte med inbjudan | Finns inte | inte gjord | Ingen motivering nedskriven **[Ny beställning: kalender, mötesbokning]** |
| Skriva och svara på mejl inifrån CRM:et | Mejla öppnar användarens mejlprogram | inte gjord | Ingen motivering nedskriven **[Ny beställning: mejl]** |
| Skapa personer och bolag ur korrespondens och kalender (MK-B04, MK-B05) | Personer kommer från synk och formulär | inte gjord, ej planerad | Ingen motivering nedskriven |
| Synlighet per brevlåda och kalender för kollegor (MK-B02, MK-B03) | Finns inte | inte gjord, ej planerad | Ingen motivering nedskriven |
| Kampanjer, avsändardomäner, avregistrering i CRM:et | Finns i Leads och Snajps inställningar, utanför CRM-registret | inte gjord, fas 4 och 5 | Flyttar in i fas 4 och 5 enligt raden; ingen motivering för att utelämna |
| Spårning av öppningar och klick per mottagare (MK-I38) | Finns inte i CRM:et | avstår | "Enterprise-fil i förlagan (`campaign-tracking-content.service.ts`)." |
| Mötesbokning via Cal.com för demoförfrågningar (Snajps egen sida, inte CRM-funktion) | Notis och mejl till Snajp | valt bort | Antons ord 2026-12-03: "Notis i Snajp och mejl till oss"; beslutet: "Ingen lista i CRM:et och inget Cal.com" (`docs/BESLUT.md:141`, `:151`) **[Ny beställning: mötesbokning]** |

### 06 Arbetsflöden och automationer

276 av 291 rader saknar fas. Paritetsfilen: "Snajp CRM har ingen arbetsflödesmotor, ingen
diagramredigerare och inga logikfunktioner, och `docs/crm/PLAN-MIGRERING.md` nämner inte området i
någon fas" (`paritet-06`, rad 7).

| Funktion i Twenty | Snajps CRM i dag | Läge | Nedskriven motivering |
|---|---|---|---|
| Arbetsflöden med utlösare (posthändelse, manuell, schema, webhook) och steg | Finns inte; posthändelser kan bara gå ut som webhook | inte gjord, ej planerad | Ingen motivering nedskriven **[Ny beställning: automationer]** |
| Schemalagda körningar i CRM:et | Leads har en fast autopilot per vardag utanför CRM-registret | inte gjord | Ingen motivering nedskriven **[Ny beställning: automationer]** |
| Steg som skapar, uppdaterar och raderar poster, villkor och loopar | Finns inte | inte gjord | Ingen motivering nedskriven **[Ny beställning: automationer]** |
| Automatiska mejl, mejlutkast och kalenderhändelser ur flöden | Leads skapar utkast och uppföljningar, bara i Leads | inte gjord | Ingen motivering nedskriven **[Ny beställning: automationer, kalender]** |
| Körningslogg, diagramredigerare, AI-steg, kod- och HTTP-steg | Finns inte | inte gjord | Ingen motivering nedskriven |
| Krediter per körd nod (AF-603, AF-604) | Tillägget är grinden | avstår | "Ersätts av något Snajp redan har: kunden betalar för CRM:et genom tillägget" (`paritet-06`, AF-603) |

### 07 API, webhooks, appar och MCP

| Funktion i Twenty | Snajps CRM i dag | Läge | Nedskriven motivering |
|---|---|---|---|
| Filterspråk i API:t (valfritt fält, and, or, not) | Fasta parametrar | inte gjord | Ingen motivering nedskriven |
| MCP-server för Claude, ChatGPT, Cursor | Finns inte för CRM:et (Snajps supportagent har en MCP-klient mot externa servrar, `snajp-support/app/integrationer/`, vilket är något annat) | inte gjord | Ingen motivering nedskriven |
| OAuth för externa appar | Bara API-nycklar | inte gjord | Ingen motivering nedskriven |
| GraphQL och metadata-API | Fast REST för sju objekt | inte gjord | Ingen motivering nedskriven |
| API-nycklar med utgångsdatum, roll och regenerering | Skapa med omfång och återkalla | delvis | Ingen motivering nedskriven |
| Massoperationer, dubblettsökning via API | Finns inte | inte gjord | Ingen motivering nedskriven |
| Appplattform, SDK, CLI, marknadsplats, Zapier, realtid | Finns inte | inte gjord | Ingen motivering nedskriven |

### 08 Inloggning, arbetsyta, roller och säkerhet

| Funktion i Twenty | Snajps CRM i dag | Läge | Nedskriven motivering |
|---|---|---|---|
| Egna roller och behörighet per objekt och fält | Tre fasta roller (ägare, medlem, läsare) | inte gjord / delvis | Ingen motivering nedskriven för egna roller; radnivåbehörighet: "Enterprise-fil i förlagan" |
| Medlemshantering (inbjudan per mejl, ta bort medlem) | Delvis | delvis, fas 5 | Ingen motivering nedskriven |
| Profilsida, sessionslista, tvåfaktor för kundens användare | Finns inte i CRM:et | inte gjord | Ingen motivering nedskriven |
| SSO, postdelning, fakturering mot Stripe, användningsgränser | Snajps egen inloggning och prissättning | avstår (141 rader) | "de flesta Enterprise-filer i förlagan ... eller gäller bara egen drift av Twenty" (`paritet-08`, efter luckorna) |

### 09 Import, export, dubbletter och berikning

| Funktion i Twenty | Snajps CRM i dag | Läge | Nedskriven motivering |
|---|---|---|---|
| Import av CSV och Excel i gränssnittet med kolumnmappning och granskning | Bara över API:t; Leads har listimport | inte gjord, fas 3 | Ingen motivering nedskriven |
| Export av vy, markerade poster eller post som CSV | Finns inte | inte gjord | Ingen motivering nedskriven |
| Sammanslagning av dubbletter och dubblettsökning | Dubblettskydd vid skrivning | inte gjord | Ingen motivering nedskriven |
| Export av hela arbetsytan som zip | Finns inte | inte gjord | Ingen motivering nedskriven |
| Bolagslogotyp ur domänen | Initialer | inte gjord | Ingen motivering nedskriven |
| Berikning av personer från extern tjänst (People Data Labs, AI-315) | Finns inte | avstår | "Strider mot CLAUDE.md, leadsreglerna 3 och 6" (`paritet-11`, AI-315); Antons ja 2026-11-27: "Berikning från SCB: ja, bara på bolagsnivå. Aldrig personer." (`docs/BESLUT.md:1790`) |
| Rader med fel stoppas vid import (IE-187) | Raden importeras med tomt fält | avstår | "Strider mot `docs/BESLUT.md` 2026-11-23 (listimporten)" |

### 10 Dashboards och diagram

| Funktion i Twenty | Snajps CRM i dag | Läge | Nedskriven motivering |
|---|---|---|---|
| Egna dashboards med flikar och widgetar | En fast översikt per kund | inte gjord, ej planerad | Ingen motivering nedskriven |
| Egna diagram med typ, källa, mått och filter | Fasta nyckeltal och några diagram i översikterna | inte gjord | Ingen motivering nedskriven |
| Tidsserier och affärsdiagram (pipelinevärde per steg, per ansvarig, intäkt över tid) | Öppet och viktat värde i tavlans vyrad | inte gjord | Ingen motivering nedskriven |
| Nedborrning från diagram till poster | Nyckeltalskort länkar till listan utan filter | inte gjord | Ingen motivering nedskriven |
| Exempeldashboard med påhittade data (DB-166) | Finns inte | avstår | "Strider mot `docs/BESLUT.md` 2026-11-26 ... \"ett påhittat diagram är värre än inget\"" (`paritet-10`, DB-166) |

### 11 AI-agenter och färdiga appar

| Funktion i Twenty | Snajps CRM i dag | Läge | Nedskriven motivering |
|---|---|---|---|
| AI-chatt i CRM:et om bolag, personer och affärer | Hjälprutan (Snajps supportagent om hur appen fungerar) finns; ingen chatt över CRM-datat | inte gjord, ej planerad | Ingen motivering för att utelämna. Villkor som gäller om den byggs: "Språkmodell i CRM:et bara som kundens val, och bara inom EU." (`docs/BESLUT.md:1791`) |
| Egna agenter med instruktion, modell och utlösare | Finns inte i CRM:et (Iris och supportagenten är fasta) | inte gjord | Ingen motivering nedskriven **[Ny beställning: automationer]** |
| Godkännandekort där en agent föreslår en ändring | Finns i Leads (utkast) och Lärande, inte för CRM-poster | inte gjord, fas 4 | Ingen motivering nedskriven |
| Mötesinspelning, transkribering, sammanfattning | Finns inte | inte gjord | Ingen motivering nedskriven **[Ny beställning: möten]** |
| Kanaler från Slack, Teams, WhatsApp, LinkedIn | Finns inte | inte gjord | Ingen motivering nedskriven |
| Fält för senaste kontakt på personer, bolag och affärer | Tidslinjen visar kontakterna | inte gjord | Ingen motivering nedskriven |
| Användningsanalys och AI-kvot per medlem (AI-170 till AI-175) | Snajps dygnsbudget | avstår | "Enterprise-fil i förlagan." |

### Stickprov på paritetslistan

Jag prövade 13 rader eller luckpunkter mot koden i HEAD. 4 var inaktuella, alla åt hållet att listan
säger att mindre finns än det gör (motsatt den varning `PARITET.md:64-68` ger):

| Rad | Listan säger | Koden säger | Rätt? |
|---|---|---|---|
| VY-012 (och lucka 6 i 02) | Tavlan för affärer finns bara i API:t | Tavlan finns i `AffarerVy.tsx` | Fel |
| NAV-029 | Paletten har tre slag: gå till, skapa, bolagsträff | Fem slag, med leadssök och "gör" (`Kommandopalett.tsx:28`) | Inaktuell |
| Lucka 1 i 03 | Anteckningar går inte att ändra eller ta bort | Går (`Tidslinje.tsx:102`, `:309`) | Fel (`PARITET.md` medger det) |
| Lucka i 04 | Inga banderoller och ingen notisräknare | `Banderoll.tsx`, `Notiser.tsx` med räknare | Fel |
| NAV-016 | Inga favoriter | Inga favoriter | Rätt |
| VY-068 | Inga sparade vyer | Inga i CRM-registret | Rätt |
| MK-A01 | Ingen Google-koppling | Ingen | Rätt |
| PS-160 | Ingen kalenderflik | Ingen | Rätt |
| Lucka 1 i 06 | Inga arbetsflöden | Inga (`snajp-support/app/crm/` saknar motor) | Rätt |
| Lucka 2 i 07 | Ingen MCP-server | Ingen för CRM:et | Rätt |
| Lucka 1 i 09 | Ingen import i gränssnittet | Ingen i Bolag och Personer | Rätt |
| PS-009 | Ingen helsida | Bara `page.tsx` under `bolag/` | Rätt |
| PS-124 | Historiken visar inte värdena | Stämmer | Rätt |

## Inte verifierat

- Att arbetsytan "Snajp Admin workspace" i development saknar tillägget `crm` i dag. Det enda belägget
  är mätningen 2026-11-30 i `docs/BESLUT.md:850-852` ("ingen arbetsyta har tillägget `crm`") och att
  Antons beskrivning stämmer med en saknad tilläggsgrind. Jag har inte läst development-databasen (den
  är en spegel av produktionen och ska inte röras för en sådan fråga utan uppdrag).
- Att arbetsytan är kopplad till en backend-kund. Om den inte vore det svarar backenden `aktiveras`,
  och då hade varje vy visat "arbetsytan aktiveras" (`CrmRam.tsx:181-191`); att Anton ser Leads och
  Support talar för att den är kopplad.
- Vilken kund i Admin, Kunder som "Snajp Admin workspace" hör till, och att växeln i fliken
  Agentprofil och tillägg sparar för just den arbetsytan. `set_workspace_addons` tar kundens id; om
  flera arbetsytor delar kund vinner den tidigast skapade i backendens läsning (`tillgang.py:79-90`).
- Inget av vyerna är renderat i den här utredningen; jämförelsen bygger på kod och diffar, inte på bilder.
- Exakt vilken commit som låg i Railway-miljön `crm` när Anton tog bilden. `22f421fd` är vald efter
  innehåll och datum, inte efter en deploylogg.
- Tolv av sexton paritetsområden är okontrollerade enligt `PARITET.md:7-9`; talen i Del B är
  områdesfilernas egna. Stickprovet omfattar 13 rader och är inget statistiskt mått.
- Raderna i områdesfilerna har jag inte läst en och en; tabellerna i Del B bygger på varje filens
  luckor, avstår-raderna och de rader jag sökte fram om kalender, mejl, möten, tidslinje och automationer.
- Om Antons nya beställning (kalender, möten, mötesbokning, mejlsynk, tidslinje, automationer) redan
  har en egen beställningsfil i `docs/crm/bestallningar/`: jag sökte efter orden i `docs/BESLUT.md`,
  `PLAN-MIGRERING.md`, `MIGRERING-FUNKTIONSLISTA.md` och handoffarna och fann ingen sådan post.
