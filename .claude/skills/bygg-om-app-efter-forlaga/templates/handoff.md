# Handoff: <projekt>, läget <datum>

Mall. Skrivs av den som gjorde arbetet, för den som tar över. Säg i ingressen vilka andra dokument
den läses tillsammans med, och att "verifierat" betyder kört eller sett av skribenten. Ett ifyllt
exempel: `docs/crm/HANDOFF-2026-11-28.md` i snipe-leads, grenen `crm`.

## 1. Var allt finns
Tabell: grenen (namn lokalt och på servern, hur långt före och efter standardgrenen, om den är
sammanslagen), egen deploy (adress, vad den bär och inte bär), statussidan, beställningarna, bilderna,
underlaget, måtten, API-dokumentationen, anteckningar utanför repot.

## 2. Vad grenen bär, i lager
Ett stycke per lager. Sist en tabell över ändringar i DELAD kod: fil, ändring, risk. Det är tabellen
som avgör om grenen går att slå ihop. Säg uttryckligen vad som INTE är ändrat.

## 3. Kronologin
En rad per dag: vad som hände och vilka commits. Vändpunkter (en underkänd version, ett beslut) i fetstil.

## 4. Så är koden upplagd
Mappar och vad som bor var. Mönster som är byggda en gång och ska återanvändas. Mönster som INTE är
byggda än och som resten väntar på.

## 5. Vad som är verifierat, och hur
Tabell: vad, hur (exakt kommando eller metod), utfall i tal, efter vilken commit.
Sedan en numrerad lista **Inte verifierat**, i klartext, det viktigaste först. Göm ingenting här.

## 6. Vad som återstår, i ordning
Per fas: tabell med steg, vad, beställningens fil, och "tänk på". Det som har en beställning och det
som inte har det ska gå att skilja. Avbrutna körningar: säg om något halvfärdigt ligger kvar.

## 7. Öppet, per sort
- Väntar på ägaren (numrerat, ett beslut per punkt, med vad som gäller tills dess).
- Saknas i backenden (inget är byggt runt).
- Kända svagheter i det som är byggt.

## 8. Så arbetar man vidare
Arbetssättet i korthet, de exakta kommandona (typkontroll, tester, bilder, commit), och fällorna som
slog till, en rad var med vad man gör i stället.

## 9. Miljöer
Hur den egna deployen är skapad (skriptet), vad den bär, vad som går att se, vad som krävs för en hel
stack, och hur den tas bort.

## 10. Första timmen för den som tar över
Fem numrerade steg, det första är att hämta grenen och kontrollera om standardgrenen gått vidare.
