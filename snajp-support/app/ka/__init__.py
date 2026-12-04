"""Den kodande agenten (planen docs/crm/plan-2026-12-04/PLAN-STORA-DELAR.md, del L).

Två agenter gör det som kräver omdöme (skriver ändringen och granskar den). Allt
som kräver behörighet görs av vanlig kod utan modell: dirigenten (`dirigent.py`)
driver ärendet mellan lägena i tillståndsmaskinen (`tillstand.py`), underlaget
(`underlag.py`) gör kundens text till ett tvättat underlag, och grinden
(`scripts/ka_grind.py`) prövar ändringen.

AVSTÄNGT SOM STANDARD: dirigenten gör ingenting utan `KA_PA` och riktiga motparter,
och några riktiga motparter (GitHub, Claude, Railway) är inte byggda. Allt prövas
mot påhittade motparter (`pahittade.py`).
"""
