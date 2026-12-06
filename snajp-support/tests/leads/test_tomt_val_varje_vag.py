"""Varje sändväg vägrar med tomt mejlval, prövat utan testsvitens genväg
(granskningen av P2 2026-12-05, fynd 20).

`tests/conftest.py:_kunden_har_en_avsandare` ger varje kund ett gjort mejlval,
så att hundratals äldre tester om annat kan stå. Genvägen får stå, men varje
väg ut ska också prövas med tomt val, där kunden uttryckligen har `mejlval`
None (det går före genvägen). Vägarna och var de prövas:

- Godkänn och skicka, Skicka nu, körningens och kampanjens utskick (direkt
  och som jobb), konversationens svar, sändaren (kön och autopiloten) och
  köläggningen: tests/leads/test_mejlval_sparr.py.
- Provmejlet: här. Det gick förut ut till kundens egen adress utan att
  någon prövat det tomma valet.
- Mötesutskicken går genom kön (sändaren ovan); kalenderinbjudan går från
  användarens kalender, utanför Snajps sändväg (app/kalender/utskick.py).
- Spärrarnas register: INV-SPARR-001 (tests/invariants/test_inv_sparr_001.py)
  läser att regeln för mejlvalet har sitt krav, inte att vägen vägrar.

Mot MemoryStorage och en påhittad sändare. Inget riktigt utskick.
"""

from __future__ import annotations

import pytest

from app.leads.provmejl import ProvmejlFel, skicka_provmejl
from app.storage.memory import MemoryStorage
from tests.leads.test_provmejl_svarskod import TENANT, _kund, _Levererande, _mottagningen_pa  # noqa: F401 — fixturen används

pytestmark = pytest.mark.anyio


@pytest.fixture
def anyio_backend():
    return "asyncio"


async def test_provmejlet_vagrar_med_tomt_mejlval():
    storage, sandare = MemoryStorage(), _Levererande()
    _trad, ko_id = await _kund(storage, vidare="agare@exempel.test")
    storage.tenants[TENANT]["mejlval"] = None

    with pytest.raises(ProvmejlFel) as fel:
        await skicka_provmejl(storage, TENANT, sandare, till="agare@exempel.test", queue_item_id=ko_id)
    assert fel.value.status == 409
    assert sandare.skickat == []


async def test_provmejlet_gar_aldrig_med_en_sandare_som_inte_tar_avsandaren():
    """Samma regel som utskicket (INV-AVS-001): en levererande sändare utan
    `from_email` hade skickat provet från plattformens adress."""

    class Smal:
        levererar = True

        def __init__(self) -> None:
            self.skickat: list = []

        async def send(self, *, to, subject, body):
            self.skickat.append(to)

    storage, sandare = MemoryStorage(), Smal()
    _trad, ko_id = await _kund(storage, vidare="agare@exempel.test")

    with pytest.raises(ProvmejlFel) as fel:
        await skicka_provmejl(storage, TENANT, sandare, till="agare@exempel.test", queue_item_id=ko_id)
    assert fel.value.status == 503
    assert sandare.skickat == []
