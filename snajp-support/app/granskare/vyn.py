"""Det granskarens vy saknar jämfört med kundens egen (resten av K2).

Granskaren ritar kundens sidor med rapportörens roll och insyn (`session.rapportoren`,
`lib/snajp/granskarvy.ts: granskarTillstand`), så att bilderna och raderna är de kunden
såg. Några saker hör ändå till en inloggad användare och ritas inte för granskaren, med
flit. Listan är fast och står här på ett ställe: rapportens instruktion
(`rapport.py: _SYSTEM`) säger att de sakerna inte är fel, så att modellen inte rapporterar
en saknad hjälpruta eller ett nekat sparande som kundens fel.

Webbens motsvarighet är `granskarTillstand` (inte inloggad, aldrig plattformsadmin) och
proxyns och backendens skrivskydd. Serveråtgärderna ser aldrig granskaren (`lib/vy.ts`), så
det som läses genom dem saknas, och vägarna per användare läser biljettens id
(`api/deps.py: _satt_granskarens_anvandare`). Ändras vad granskaren ritar ändras listan här.
"""

from __future__ import annotations

#: (nyckel, beskrivning). Beskrivningen går ordagrant in i rapportens instruktion.
SAKNAS_I_GRANSKARENS_VY: tuple[tuple[str, str], ...] = (
    ("hjalprutan", "Hjälprutan (Hjälp och fel) och dess räknare: menyn visar i stället Anmäl felaktigt svar"),
    ("notiserna", "notiserna"),
    ("arbetsytemenyns_inloggade_lage", "Arbetsytemenyns inloggade läge: Logga ut, kontots adress och Installera som app"),
    ("testlaget", "testlägets ruta och Starta provperioden"),
    ("autopilotforslaget", "frågan om autopiloten i Leads"),
    ("adminytan", "adminsidorna, Plattform, Byt kund och vyväxeln, också när rapportören är plattformsadmin"),
    ("vilande_produkter", "produkter som vilar och bara plattformsadmin ser"),
    ("serveratgardernas_lasningar",
     "det som läses genom en serveråtgärd och därför kräver en inloggning: Team, Företaget och säljlistan, "
     "som för granskaren visar en felruta eller en tom yta"),
    ("vyerna_per_anvandare",
     "vyerna per användare, som kalenderkopplingen och den egna inkorgskopplingen: de visar granskarens egen "
     "användare utan kopplingar, inte rapportörens"),
    ("skrivningar", "varje skrivning: en knapp som sparar, skickar eller ändrar nekas, och anropet svarar 403 med koden granskare_las"),
)


def instruktionsrad() -> str:
    """Raden i rapportens instruktion."""
    return (
        "Granskarens vy saknar med flit: " + "; ".join(b for _, b in SAKNAS_I_GRANSKARENS_VY) + ". "
        "Att de saknas är inte fel, och ett nekat anrop med koden granskare_las är granskarens eget skrivskydd."
    )
