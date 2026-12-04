# Pilotavtal — Snajp

> **Utkast 2026-09-13. Ska läsas av jurist innan det skickas** (se
> [`JURIDIK_ATGARDER.md`](JURIDIK_ATGARDER.md), P0.3c). Hakparenteser är
> uppgifter som fylls i per kund eller som ännu inte är verifierade — ett avtal
> med en kvarlämnad hakparentes ska inte skrivas under.
>
> Hålls på 2–3 sidor med flit. Styrningen av vad agenterna får göra ligger i
> produktens regler (auto/utkast/eskalera), inte i avtalstext — avtalet
> beskriver bara att de reglerna finns och vem som äger dem.

---

**Parter**

1. **Snajp** (enskild firma), org.nr [xxxxxx-xxxx], [adress] ("Snajp")
2. **[Kund AB]**, org.nr [xxxxxx-xxxx], [adress] ("Kunden")

## 1. Pilotperiod och pris

1.1 Piloten löper i **8 veckor** från [startdatum] till [slutdatum].

1.2 Pilotavgiften är **[belopp] kr exkl. moms** för hela perioden och avser
paketet **[Snajp Support / Leads / Duo / Trio / Bokföring]**. Uppstartsavgiften
är [inkluderad / X kr].

1.3 Ordinarie prislista vid avtalets tecknande, för att Kunden ska veta vad som
gäller efter piloten (priser per månad exkl. moms, ingångspriser som sätts efter
volym):

| Paket | Pris från |
|---|---|
| Snajp Support | 3 990 kr |
| Snajp Leads (150 prospekt, 300 mejl/mån) | 4 490 kr |
| Snajp Duo (Support + Leads) | 6 990 kr |
| Snajp Trio (Support + Leads + Bokföring) | 9 990 kr |
| Snajp Bokföring | 2 690 kr |
| Uppstart (kunskapsbas och konfiguration), engång | 1 590 kr |
| Extra prospekt / extra mejl | 9 kr / 3 kr st |

Ingen bindningstid. *(Källa: `lib/pricing.ts` — uppdatera tabellen om filen ändras.)*

1.4 Piloten övergår **inte** automatiskt i ett betalt abonnemang. Senast vecka 7
meddelar Kunden om den vill fortsätta till ordinarie pris.

## 2. Upplägg och styrning

2.1 Piloten genomförs i tre faser. Övergången mellan faserna görs i produktens
regler per ärendekategori — *utkast* (människa godkänner), *auto* (skickas
direkt) eller *eskalera* (alltid till människa) — och kräver att Kunden har
godkänt den.

| Vecka | Läge | Vad som mäts |
|---|---|---|
| 1–2 | Allt som utkast. Snajp och Kunden bygger kunskapsbas och regler tillsammans. | Luckor i kunskapsbasen |
| 3–6 | Kunden granskar och godkänner själv. | Andel utkast som godkänns **utan redigering**, per kategori |
| 7–8 | Autosvar på de kategorier Kunden valt ut som ofarliga. Övrigt som tidigare. | Samma andel, plus reklamationer på autosvar |

2.2 Ett ärende skickas bara automatiskt om kategorins regel är *auto*, agentens
konfidens når tröskeln och tonen i kundens mejl inte är negativ. Annars blir det
ett utkast.

## 3. Mänsklig granskning

3.1 **Inga utgående säljmejl (Leads) skickas utan att en människa hos Kunden
har godkänt dem.** Så fungerar produkten redan; här blir det ett avtalsvillkor.

3.2 Supportsvar skickas som utkast, utom i kategorier som Kunden uttryckligen
satt till *auto* (punkt 2). Ärenden på listan i Bilaga 2 punkt 7 är alltid
*eskalera*.

3.3 Kunden ansvarar för innehållet i det Kunden godkänner. Snajp ansvarar för
att regler och spärrar fungerar som de är beskrivna.

## 4. Kundens medverkan

4.1 Kunden lämnar underlaget i Bilaga 2 senast [datum, vecka 1].

4.2 **Motprestation:** Kunden deltar i ett **veckovis feedbacksamtal** (30 min)
under pilotperioden. Kunden ger Snajp **rätt att nämna Kunden som referens**
(namn och logotyp) samt att använda ett citat efter att Kunden godkänt texten.

## 5. Personuppgifter (personuppgiftsbiträdesavtal)

5.1 Kunden är personuppgiftsansvarig och Snajp personuppgiftsbiträde för de
uppgifter som behandlas i tjänsten: kundmejl och ärenden, prospekt och
kontaktuppgifter, samt bokföringsunderlag.

5.2 Snajp behandlar uppgifterna endast enligt Kundens dokumenterade
instruktioner, som utgörs av detta avtal och Kundens inställningar i tjänsten.

5.2a **Offentlig bolagsdata** *(preliminär lydelse 2026-10-08, ej juridiskt
granskad)*. Uppgifter om juridiska personer som är offentliga — bolagsnamn,
organisationsnummer, webbplats, ort och län, bransch — samt Snajps egen
bedömning av ett bolags publika webbplats är inte Kundens data i avtalets
mening. Snajp får använda dem för egna ändamål, även i tjänster till andra
kunder. Det gäller aldrig personuppgifter (kontaktpersoner, e-postadresser,
telefonnummer), Kundens utkast, anteckningar eller status, eller uppgiften om
att just Kunden har bearbetat ett visst bolag.

5.3 Snajp anlitar de underbiträden som anges i **Bilaga 1**. Byte eller tillägg
meddelas Kunden minst [30] dagar i förväg; Kunden får invända och säga upp
piloten utan kostnad.

5.4 Personuppgifter överförs inte till tredje land utan skyddsåtgärder enligt
dataskyddsförordningen kapitel V. Språkmodeller som behandlar data utanför
EU/EES utan sådana åtgärder används inte för Kundens uppgifter.

5.5 Snajp underrättar Kunden om en personuppgiftsincident utan onödigt dröjsmål
och senast inom [24] timmar efter upptäckt. Rutinen står i `INCIDENT_RESPONSE.md`.

5.6 Snajp bistår Kunden vid de registrerades begäran om tillgång, rättelse och
radering.

## 6. Ansvar

6.1 Snajps sammanlagda ansvar under avtalet är **begränsat till den
pilotavgift Kunden har betalat**.

6.2 Snajp ansvarar inte för indirekt skada eller utebliven vinst, eller för
innehåll som Kunden har godkänt (punkt 3.3).

6.3 Begränsningarna gäller inte vid uppsåt eller grov vårdslöshet.

## 7. Avslut, export och radering

7.1 Vid pilotens slut, eller om Kunden inte fortsätter, lämnar Snajp på begäran
inom 14 dagar en **export** av Kundens data: kunskapsbas, ärenden och svar,
prospekt och leadslistor (CSV/JSON) samt bokföringsunderlag (SIE4 där det finns).

7.2 Senast **30 dagar** efter avslut **raderas** Kundens data ur tjänsten.
Snajp bekräftar raderingen skriftligt. Säkerhetskopior gallras enligt ordinarie
cykel om [X] dagar.

## 8. Övrigt

8.1 Parterna håller den andra partens affärsinformation konfidentiell.

8.2 Avtalet lyder under svensk rätt. Tvist avgörs av allmän domstol.

---

Ort och datum ______________________

**Snajp** ______________________ **Kunden** ______________________

---

## Bilaga 1 — Underbiträden

Läget 2026-11-17, ur leverantörsgranskningen samma dag.

| Underbiträde | Ändamål | Region / avtal |
|---|---|---|
| Google Cloud, Vertex AI ([FYLL: avtalspart enligt Googles avtal]) | Språkmodell (Gemini): klassificerar och skriver text, läser bilder och kvitton, bygger sökvektorer | Inom EU: anrop till europe-west1 (Belgien), reserv europe-west4 och europe-north1; behandlingen sker inom EU men inte nödvändigtvis i det land som anropas. Flaggade meddelanden kan sparas upp till 90 dagar. Cloud Data Processing Addendum gäller automatiskt via Google Cloud-villkoren. Överföring: DPF och SCC |
| Railway (Railway Corporation) | Drift av applikationen, databasen, bakgrundsjobben, jobbkön och cachen, i produktion och i en testmiljö som är en kopia av produktionen | Amsterdam (EU West) för alla tjänster och volymer, hämtat 2026-11-17. Jobbkön nås över Railways privata nätverk, med en egen databas per miljö. Backupernas plats ej belagd ([FYLL: Railways besked]). DPA signeras via DocuSign, ännu inte signerad 2026-11-17. Överföring enligt DPA:n: DPF, annars SCC, när den är signerad |
| Redis Cloud (Redis EMEA Ltd), avvecklas | Tidigare jobbkö och cache. Används inte i driften sedan 2026-11-17, då jobbkön flyttades till Railway. Har kvar tillfälliga uppgifter (cache och arbetsminne) tills databasen raderats; raden stryks då | Google Cloud europe-west1 (Belgien). DPA gäller automatiskt via Redis Cloud Agreement §5.3; oklart om gratisnivån omfattas ([FYLL: bekräfta betald plan]). Överföring: SCC med UK-tillägg |
| Resend | Utskick av mejl och rapporter om studs och klagomål | Skickar från eu-west-1 (Irland), men mejlinnehåll och loggar lagras i USA i 30 dagar. DPA gäller automatiskt med avtalet. Överföring: DPF (under omprövning 2026-11-17) och SCC |
| TypeSafe AI, Inc. (Jev) | Klassning av prospekt under leadsresearch: publika bolagsuppgifter och sidutdrag utan e-postadresser, telefonnummer och personnummer. Kundmejl går inte hit sedan 2026-11-17 (ägarens beslut; inkorgsklassningen är avstängd) | USA. DPA inkorporerad i Master Customer Agreement; ej belagt vilka villkor kontot accepterade. Villkoren ger en tidsobegränsad rätt till telemetri ur kunddata. Överföring: SCC; ej i DPF |
| ScrapeGraphAI, Inc. | Hämtning och skärmbilder av publika webbsidor under leadsresearch | USA. Ingen publicerad DPA (begärs via kontaktvägen i villkoren). Ingen överföringsmekanism angiven; ej i DPF |
| GitHub, Inc. (Microsoft) | Körmaskiner för synken från produktion till testmiljö var tionde minut och för databasmigreringar | Region anges inte (Azure, vissa AWS). GitHubs DPA gäller inte Free-planen, som kontot har. Ingen avtalad överföringsmekanism. Stryks när synken inte längre bär persondata |
| Microsoft Corporation (Microsoft Graph), kalenderkopplingen | Bara när en av Kundens användare själv kopplar sin Microsoft 365-kalender: när användaren är upptagen, och mötena med kontaktpersoner som Snajp skapar, flyttar eller ställer in där | Där användarens Microsoft 365 lagras. Byggd 2026-12-05, inte i drift. Avtal och överföringsmekanism: [FYLL] |
| Google LLC (Google Calendar API), kalenderkopplingen | Samma som raden ovan, för Google Kalender | Där användarens Google-konto lagras. Byggd 2026-12-05, inte i drift; Googles granskning är inte gjord. Avtal och överföringsmekanism: [FYLL] |

*Håll i synk med `UNDERLEVERANTORER` i `lib/bolag.ts`, Bilaga 3 i
`docs/pub-avtal.md` och `docs/registerforteckning.md`. OpenAI är inte i drift
och står inte med. Supabase är inte längre driftdatabas och får inga nya
uppgifter; det gamla projektet bär historiska uppgifter tills det raderats.*

## Bilaga 2 — Underlag från Kunden (vecka 1)

Det här blir kunskapsbasen och reglerna. Det mesta går att förifylla med
`scripts/pilot_kb_utkast.py` (orgnr + webbplats → utkast). Kunden granskar
utkastet och kompletterar det som saknas.

1. **Villkorstexter** — köpvillkor, leveransvillkor, retur och ångerrätt
2. **Garantier** — vad som gäller och hur ett garantiärende går till
3. **Prislista** — aktuell, med vad som ingår
4. **Topp-10-frågor** från kunder, med det svar Kunden ger i dag
5. **Målgrupp:** 3 drömkunder (namngivna bolag) och 3 bolag Kunden aldrig vill kontakta
6. **Avsändaradress** för mejl, och vem som kan lägga in DNS-poster (SPF/DKIM)
7. **Ärenden som alltid ska till människa** — t.ex. reklamationer över [X] kr,
   hot om rättsliga åtgärder, personuppgiftsbegäranden, uppsägningar
