# Steg <N.M>: <vyn eller vyfamiljen, med adressen>

Mall. En fil per steg: `docs/<projekt>/bestallningar/steg-<N>-<M>.md`. Håll den kort: den pekar,
den skriver inte om underlaget. Verkliga exempel: `references/exempel-snajp-crm/ui-steg-4-3.md` och
`ui-steg-5-7.md`.

Bildernas prefix: `<NM>-`. Läs `git log --oneline -15` först: stegen före ditt är byggda, och du
återanvänder deras komponenter (läs dem) i stället för att bygga egna.

## Raderna

<ID-spann> (`<underlagsfil>`, <avsnitt>). <Vilka rader i spannet som hör till ett annat steg, och
vilket.> <Rader som är "ingen egen vy": hur de ska synas (som skäl, utfall, förlopp).>

## Facit för beteendet (läs, kopiera inte formen)

<Dagens komponenter och biblioteksfiler för samma sak. Backendens ändpunkt om svaret är oklart.>

## Det som ska byggas

1. **<Nytt mönster, om steget har ett>** (NYTT MÖNSTER, `<fil>`), en gång, så att <vilka senare steg>
   använder samma: <vad det ska kunna, i en mening>.
2. **Vyn** `<fil>` på `<adress>` med vyerna <…>. <Mängdåtgärder, bekräftelser, förlopp.>
3. **Kopplingar bakåt:** <platser i redan byggda vyer som väntar på det här, och länkar som ska pekas om>.
4. Posten i navigeringsregistret (<grupp, vem som ser den>) och i kommandopaletten.

<En mening om det som är lätt att göra fel i just det här steget: sekretess, en regel, ett val som
är ägarens och inte byggarens.>

Commit: `<typ>(<område>): <vad>`.
