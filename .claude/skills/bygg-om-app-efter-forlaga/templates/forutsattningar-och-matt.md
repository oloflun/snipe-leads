# Förutsättningar och mått: mallar

## A. Förutsättningarna (fas 0), `docs/<projekt>/FORUTSATTNINGAR.md`

| Fråga | Svar | Följd |
|---|---|---|
| Ledigt på systemdisken | <GB> | Under 10 GB: cache, nedladdat och paketcache på annan disk före första bygget |
| Ledigt virtuellt minne | <MB> | Under 4 000 MB: en tung process i taget, avgränsad typkontroll |
| Går produktionsbygge lokalt | ja/nej | Nej: verifiera med typkontroll och utvecklingsserver, bygg hos värden |
| Kvot som arbetet får ta | <ägarens ord> | Antal steg per dygn. Räkna en miljon subagent-tokens per steg |
| Testmiljö med påhittad data | <hur, eller "saknas"> | Saknas: kontraktstest för förhandsvisningens svar, och säg det i varje rapport |
| Förlagans licens | <val och ägarens ord> | Vad som får läsas, vad som aldrig får kopieras |
| Får aldrig röras | <mappar, tjänster, data> | In i den gemensamma beställningens Gränser |
| Var arbetet landar | <gren>, aldrig <standardgrenen> | Push bara på ägarens ord |
| Lager som ska kunna slås ihop var för sig | <kärna / flytt / delad kod> | En gren per lager, eller en tydlig tabell i varje rapport |
| Var beställningar och skript ligger | `docs/<projekt>/bestallningar/` | Aldrig bara i scratchpaden |
| Hur ägaren vill ha frågor | <klartext, numrerade> | Samla dem, ställ dem i ett svep, bygg vidare på det som inte beror på svaret |

Kommandon (Windows):

```powershell
[math]::Round((Get-PSDrive C).Free/1GB,1); [math]::Round((Get-CimInstance Win32_OperatingSystem).FreeVirtualMemory/1024)
```

## B. Funktionslistan, kolumnerna

| ID | Funktion | Plats och mönster i det nya | Fas | Backend | Läge |
|---|---|---|---|---|---|
| `<PREFIX>-001` | <vad användaren kan göra, en mening> | `<adress>` · <vilket mönster ur verktygslådan> | 4 | finns: `<ändpunkt>` / saknas | inte gjord / byggd / verifierad |

Prefixet säger vilken underlagsfil raden kommer ur. "Ingen egen vy" är ett giltigt värde i
platskolumnen: raden syns då som ett skäl, ett utfall eller ett förlopp i en annan vy.

Listan ska också bära: navigeringen i det nya (tabell: plats, post, adress, vem ser den, ersätter i
dag), var varje gammal adress hamnar, nya mönster som måste byggas (mönster, vad som saknas, rader som
behöver det, utgångspunkt), ordningen (steg, del, beror på, varför här), sekretessreglerna med raderna
de gäller, och en ärlig lista "det jag inte hann läsa".

## C. Statusfilen, en rad per steg

| Steg | Vy | Läge | Not |
|---|---|---|---|
| 4.3 | <vyn och adressen> | inte påbörjat / byggs <datum> / byggt och granskat, inte kört inloggat / kört inloggat | commits, radspann, och vart rader som inte byggdes hör |

Under tabellen: "Öppet efter steg X och Y" (numrerat) och tabellen "Saknas i backenden" (vad, följden
i gränssnittet i dag).

## D. Beslutsloggen, två sorters poster

- **Ägarens:** datum, ägarens ord ordagrant, vad det betyder i koden.
- **Agentens val:** rubriken säger "(agentens val)", första raden säger "Inget av detta är <ägarens>
  ord", sedan numrerade val med skälet. Val som avviker från dagens beteende pekas ut som att de
  väntar på ägarens ord.
