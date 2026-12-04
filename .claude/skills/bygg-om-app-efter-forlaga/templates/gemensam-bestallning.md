# Gemensamt för alla byggare i <PROJEKT> (läs först, hela)

Mall. Byt allt inom <…>. Ligger i repot: `docs/<projekt>/bestallningar/gemensamt.md`. Ett verkligt,
ifyllt exempel står i `references/exempel-snajp-crm/ui-gemensamt.md`.

Arbetskatalog: `<absolut sökväg>` (gren `<gren>`). <Ramverk och komponentbibliotek>. Backend: <var>,
rörs inte av dig.

## Uppdraget

<Ägarens beställning i en mening, ordagrant om det går.> Du bygger ETT steg av det. Måttet är
funktionslistan `<sökväg>`: varje rad som hör till ditt steg ska vara byggd, eller redovisad som inte
byggd med skälet.

**Så läser du in dig, i den här ordningen:**

1. Designkontraktet `<sökväg>`, hela. Formen är låst av <ägaren>. Du bygger ur den, inte bredvid den.
2. Verktygslådan och förebildsvyerna, hela filerna: <lista med filer, den senast byggda vyn sist>.
3. Radernas beskrivning: funktionslistans rader för ditt steg, och samma ID:n i underlaget under
   `<mapp>` (<vilket prefix som hör till vilken fil>).
4. Dagens komponent för samma sak (din beställning pekar ut den). Den är FACIT FÖR BETEENDET: vilka
   anrop, i vilken ordning, vad som visas när. Den är INTE facit för formen.

## Gränser

- Du skriver bara i: <mappar>. Rör ALDRIG <dagens app, backend, migrationer, de levande dokumenten>.
- En backend, ett API: samma ändpunkter som dagens, genom <proxyn>. Saknas en ändpunkt: bygg inte runt
  det, skriv det i rapporten under `saknas_i_backend`.
- Pusha aldrig. Inga grenar, ingen rebase, ingen reset, ingen stash.
- Commit bara dina egna filer: `git add <filer>` och `git commit -F <meddelandefil> -- <filer>`.
  Aldrig `git add -A`. Skriv meddelandet i en fil.
- Installera ingenting. <Maskinens förbud: inget produktionsbygge, cachen är en länk, och så vidare.>

## Formen (det som oftast går fel)

- Bara <bibliotekets> komponenter och verktygslådan. Ett nytt mönster byggs EN gång, i samma form, med
  en kommentar "NYTT MÖNSTER" om vad det är till för.
- Inga färger utanför tokens.
- En ny funktion byggs in i den befintliga ytan, aldrig ovanpå den.
- Listvyn, posten och formuläret: <vilka förebilder>.
- **Besluten för en post står i panelens fot, aldrig under vecket.**
- **Tabellen ryms i bladet i 1440**: `scrollWidth` lika med förälderns `clientWidth`, och ingen cell
  kapas medan en annan kolumn har tomrum. Fri text får proportionell bredd, känt innehåll fast bredd.
- **Två fält i bredd står på samma höjd.** Förklaringen under raden.
- **Vyraden ryms på en rad.** Sällan använda vyer under Fler.
- Fokus flyttas när en rad lämnar en lista. Dialoger stängs inte medan de sparar. Utfall sägs upp i en
  region som finns hela tiden.

## Reglerna (det som oftast går fel)

<Projektets egna: språk, förlopp och utfall som finns kvar efter omladdning, sekretess, roller,
ordval, påhittad exempeldata utan riktiga namn.>

## Förhandsvisningen (krav: varje ny yta går att se utan inloggning och utan databas)

- Svaren i egna filer per område, med EXAKT backendens form (läs ändpunkten och svara likadant).
- Skrivningar ändrar den påhittade datan, så att flödet går att följa.
- Lägen i adressen för läsroll, kundbesök och tomt läge.

## Kontroller som ska vara gröna innan du committar

1. <Avgränsad typkontroll: exakt kommando.>
2. <Invarianter och tester: exakt kommando, och dagens antal.>

## Bilderna (du tar dem, huvudagenten bedömer dem)

1. Kontrollera ledigt minne och att porten är ledig. EN server.
2. Varje vy, panel, dialog, tomläge och fel i <bred ljus, bred mörk, telefon>, plus läsroll och
   kundbesök. Spara som `<mapp>/<steg>-<vad>-<storlek>.png`. Högst omkring 25 bilder.
3. Läs dina bilder och rätta det du ser. Ta om dem.
4. STÄNG servern, döda porten, återställ genererade filer.

## Rapporten

Commitens hash, filerna, vilka rad-ID:n som är byggda (fil och komponent), vilka som inte är det med
skälet rad för rad, ändpunkterna vyn anropar, vad som saknas i backenden, kontrollerna med utfall i
tal, bildernas filnamn, adresserna i förhandsvisningen, och allt du inte kunde verifiera. En lucka du
redovisar är bättre än en du döljer.

## Lärdomar (huvudagenten fyller på efter varje omgång)

<En punkt per sak som syntes i bild eller i granskningen och som nästa byggare ska göra rätt direkt.>
