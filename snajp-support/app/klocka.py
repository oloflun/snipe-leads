"""Appens klocka för tidsstämplar som appen själv sätter: aldrig samma två gånger.

Windows klocka tickar med 0,5 till 15,6 ms, så stämplar som sätts tätt efter
varandra blir lika. Koden som jämför dem (sändvägens "skrevs utkastet efter
svaret", tidslinjens "senast", CRM:ets "senast ändrad först") avgjorde då på
slump. CRM:et hade en egen sådan klocka (2026-11-29), minneslagret stämplade
med `datetime.now()`; de två gick isär med några mikrosekunder åt fel håll
(tests/test_klocka.py beskriver felen).

En klocka för båda: `nu()` flyttar fram tiden en mikrosekund när den står
still, och `klockan()` är "nu" för den som jämför mot en stämpel ur `nu()`.
Postgres stämplar med sin egen klocka (mikrosekunder, Linux) och berörs inte.
"""

from __future__ import annotations

import threading
from datetime import datetime, timedelta, timezone

_las = threading.Lock()
_senaste = datetime.min.replace(tzinfo=timezone.utc)


def nu() -> str:
    """Tiden nu i ISO-form, alltid senare än förra stämpeln."""
    global _senaste
    with _las:
        tid = datetime.now(timezone.utc)
        if tid <= _senaste:
            tid = _senaste + timedelta(microseconds=1)
        _senaste = tid
    return tid.isoformat()


def klockan() -> datetime:
    """Tiden nu för den som jämför mot en stämpel ur `nu()`: aldrig före den
    senaste stämpeln. Förbrukar ingen stämpel."""
    return max(datetime.now(timezone.utc), _senaste)
