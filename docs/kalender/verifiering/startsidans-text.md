# Startsidans text om kalenderkopplingen (planen 2026-12-04, del F0 steg 8)

**Läggs INTE in än.** Kalenderkopplingen är inte granskad av Google och appen inte
verifierad hos Microsoft. Fram till dess får startsidan inte säga att kopplingen finns
för kunder. Texten nedan är färdig att lägga in den dag båda är godkända.

## Det som är sant i dag (kontrollerat 2026-12-04)

- Startsidan (`components/marketing/LandingPhoto.tsx`) visar sidfoten
  `components/marketing/Sidfot.tsx`, som länkar till `/integritetspolicy`, `/villkor`,
  `/angerratt` och `/cookies`. Avsnittet om dataskydd på startsidan länkar också till
  `/integritetspolicy`. Samma sidfot står på varje publik sida.
- Integritetspolicyn (`app/integritetspolicy/IntegritetspolicySida.tsx`) har avsnittet
  Kalenderkopplingen. Det är inte juristgranskat.
- Svaret "Hon bokar aldrig en tid utan bekräftelse" / "She never books a time without
  confirmation" i vanliga frågor (`lib/landningssidor.ts`) stämmer i dag: brytaren som låter
  Iris skicka möteslogistiken själv (`moten.iris_bokar_sjalv`, del G1) är av för varje kund.
  Svaret ska ses över i samma ändring som brytaren slås på för en kund.

## Var texten ska stå

I startsidans stycke om Iris, efter meningen om de tre nivåerna, och som ett svar i vanliga
frågor. Inte som en egen ruta: det är en egenskap hos Iris, inte en ny produkt
(`CLAUDE.md`, en ny funktion byggs in i den befintliga ytan). Länken till policyn står redan
i sidfoten och ska inte flyttas.

## Texten

### Stycket om Iris

**Svenska**

> Kopplar du din kalender hos Microsoft 365 eller Google ser Iris när du är ledig, och ett
> bekräftat möte hamnar direkt i din kalender med en inbjudan till den ni ska träffa. Snajp
> läser bara när du är upptagen, inte vad dina möten handlar om, och skapar bara de möten
> Iris bokar.

**English**

> If you connect your Microsoft 365 or Google calendar, Iris sees when you are free, and a
> confirmed meeting goes straight into your calendar with an invitation to the person you
> are meeting. Snajp only reads when you are busy, not what your meetings are about, and
> only creates the meetings Iris books.

### Vanliga frågor

**Svenska**

> **Vad gör Snajp med min kalender?**
> Bara två saker: Snajp läser när du är upptagen, så att Iris föreslår tider du kan, och
> skapar, flyttar eller ställer in de möten Iris själv bokat. Snajp läser inte rubriker,
> deltagare eller innehåll i dina andra möten, delar inte uppgifterna, säljer dem inte,
> använder dem inte för annonser, skickar dem inte till en språkmodell och använder dem inte
> för att träna modeller. Du kopplar från under Inställningar › Kalender, och då raderas
> nycklarna. Mer i vår integritetspolicy.

**English**

> **What does Snajp do with my calendar?**
> Only two things: Snajp reads when you are busy, so that Iris suggests times that work for
> you, and creates, moves or cancels the meetings Iris has booked herself. Snajp does not
> read the titles, attendees or content of your other meetings, does not share the data,
> does not sell it, does not use it for advertising, does not send it to a language model and
> does not use it to train models. You disconnect under Settings › Calendar, and the keys are
> then deleted. More in our privacy policy.

## Innan texten läggs in

1. Googles granskning av behörigheterna är godkänd, och appen är verifierad hos Microsoft
   (checklistorna i den här mappen).
2. Varje påstående ovan stämmer mot koden den dagen: behörigheterna i
   `snajp-support/app/kalender/` (bara ledig/upptagen och egna händelser), att nycklarna
   raderas vid frånkoppling, och att inget från kalendern når en modell.
3. Meningen om att Iris skickar inbjudan själv gäller bara kunder med brytaren på. Är den
   av för de flesta, skriv "när mötet är bekräftat" utan att säga vem som skickar.
4. Texten läggs in tvåspråkigt (`lib/i18n.tsx`) och INV-COPY-001 och
   `scripts/granska_ui_texter.py` körs. Bild på startsidan bred och telefon före commit.
