"""Slingskyddet i svarsmottagningen (granskningen av P2 2026-12-05, småsak).

Kopian Snajp skickar till kundens vidare-adress kan komma tillbaka till
svarsbrevlådan: en vidarebefordringsregel hos kunden, eller ett svara-alla.
Den blev då ett nytt svar i tråden och en ny kopia, och så vidare. Nu stoppas
Snajps egna mejl, och mejl från Snajps egna domäner, före allt annat: inget
sparas, inget skickas vidare, och mejlet raderas ur brevlådan.

Ingen brevlåda rörs.
"""

from __future__ import annotations

import pytest

from app.email_pipeline import svarsmottagning
from app.storage.memory import MemoryStorage
from tests.test_svarsmottagning import (  # noqa: F401 — fixturerna används
    A, DOMAN, SVARSDOMAN, _mejl, _mejlen, _mottagningen_pa, _Sandare, _tva_kunder, hanterade,
)


@pytest.fixture
def anyio_backend():
    return "asyncio"


@pytest.mark.anyio
async def test_kopian_som_kommer_tillbaka_blir_varken_svar_eller_ny_kopia(hanterade):
    storage, sandare = MemoryStorage(), _Sandare()
    a, _ = await _tva_kunder(storage)
    forsta = await svarsmottagning.ta_emot(storage, _mejl([f"{a['kod']}@{SVARSDOMAN}"]), provider=sandare)
    assert forsta["slag"] == "svar" and len(sandare.sent) == 1
    (kopia,) = sandare.sent
    fore = len(_mejlen(storage, A))

    # Kunden har en regel som skickar allt vidare till Snajp-adressen.
    tillbaka = _mejl([f"{a['kod']}@{SVARSDOMAN}"], fran="agare@exempel.test", amne=kopia["subject"], text=kopia["body"])
    utfall = await svarsmottagning.ta_emot(storage, tillbaka, provider=sandare)

    assert utfall["slag"] == "slinga"
    assert len(sandare.sent) == 1, "Ingen ny kopia."
    assert len(_mejlen(storage, A)) == fore, "Inget nytt svar i tråden."


@pytest.mark.anyio
async def test_mejl_fran_snajps_egna_domaner_tas_inte_emot(hanterade):
    storage, sandare = MemoryStorage(), _Sandare()
    a, _ = await _tva_kunder(storage)
    for fran in (f"andra-bolaget@{DOMAN}", f"x@{SVARSDOMAN}"):
        utfall = await svarsmottagning.ta_emot(storage, _mejl([f"{a['kod']}@{SVARSDOMAN}"], fran=fran), provider=sandare)
        assert utfall["slag"] == "slinga", fran
    assert sandare.sent == []
    assert _mejlen(storage, A) == []
