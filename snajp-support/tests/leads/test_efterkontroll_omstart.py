"""Ett svep efter körningen som tjänsten inte längre håller (granskningen av gränssnitten 2026-12-06, S3).

Svepet körs som en uppgift i api-processen och överlever ingen omstart. Före rättningen stod
`korning.efterkontroll.status` kvar som `pagar` för alltid, och körningens sida frågade var tredje
sekund. Nu avslutas ett sådant svep som `fallen` med koden `omstart` när tjänsten startar (som
kunskapsbasens hämtningar, kb.avbryt_vid_uppstart), och förloppet bär `uppdaterad`, så att sidan
kan se när ett svep tystnat. Ett svep som faller av ett fel får koden `fel`; klassnamnet står kvar
i lagringen men lämnar aldrig kundens API (test_kontaktspar_for_kund.py).
"""

from __future__ import annotations

from types import SimpleNamespace

import pytest

from app.leads import efterkontroll
from tests.leads.test_efterkontroll import _korning_med_listspar, _svea_kandidat
from tests.leads.test_efterkontroll_facit import PahittatNat, fall

pytestmark = pytest.mark.anyio


@pytest.fixture
def anyio_backend():
    return "asyncio"


async def _miljo(slug: str):
    from app.jobs.store import MemoryJobStore
    from app.storage.memory import MemoryStorage

    storage, jobs = MemoryStorage(), MemoryJobStore()
    tid = (await storage.create_tenant(slug=slug, name=f"{slug} AB"))["id"]
    return storage, jobs, tid


async def _med_efterkontroll(storage, jobs, tid: str, ek: dict) -> str:
    from app.api.leads import _spara_korning

    batch, k = await _korning_med_listspar(storage, jobs, tid, [])
    k["efterkontroll"] = ek
    await jobs.complete(batch, {"fase": "research", "jobs": [], "count": 0, "korning": k})
    await _spara_korning(SimpleNamespace(storage=storage, jobs=jobs), tid, batch, k)
    return batch


async def test_ett_svep_som_stod_som_pagaende_vid_uppstart_avslutas_med_skal():
    storage, jobs, tid = await _miljo("ek-omstart")
    pagar = await _med_efterkontroll(storage, jobs, tid, {"status": "pagar", "totalt": 6, "klara": 2, "startad": "2026-12-06T08:00:00+00:00"})
    klar = await _med_efterkontroll(storage, jobs, tid, {"status": "klar", "totalt": 1, "klara": 1, "klar_at": "2026-12-06T08:01:00+00:00"})
    state = SimpleNamespace(storage=storage, jobs=jobs)

    antal = await efterkontroll.avbryt_vid_uppstart(state)

    assert antal == 1
    ek = (await storage.get_leads_korning(tid, pagar))["korning"]["efterkontroll"]
    assert ek["status"] == "fallen" and ek["fel_kod"] == "omstart" and ek["klar_at"]
    assert (ek["totalt"], ek["klara"]) == (6, 2)
    # Redis-posten (snabbvägen) säger detsamma, så att en läsning inte får det gamla läget.
    post = await jobs.get(pagar)
    assert post["result"]["korning"]["efterkontroll"]["status"] == "fallen"
    # Ett klart svep rörs inte, och en andra uppstart gör ingenting.
    assert (await storage.get_leads_korning(tid, klar))["korning"]["efterkontroll"]["status"] == "klar"
    assert await efterkontroll.avbryt_vid_uppstart(state) == 0


async def test_forloppet_bar_uppdaterad_och_ett_fel_far_en_kod(monkeypatch):
    from app.leads.sources import merinfo as m

    storage, jobs, tid = await _miljo("ek-uppdaterad")
    batch, _k = await _korning_med_listspar(storage, jobs, tid, [m.ringrad(_svea_kandidat(), None)])
    monkeypatch.setattr(efterkontroll, "standardnat", PahittatNat(fall("svea_elresurser")))
    forlopp = await efterkontroll.svep_efter_korning(SimpleNamespace(storage=storage, jobs=jobs), tid, batch)
    assert forlopp["status"] == "klar" and forlopp["uppdaterad"]
    sparat = (await storage.get_leads_korning(tid, batch))["korning"]["efterkontroll"]
    assert sparat["uppdaterad"]

    storage2, jobs2, tid2 = await _miljo("ek-fel")
    batch2, _k2 = await _korning_med_listspar(storage2, jobs2, tid2, [m.ringrad(_svea_kandidat(), None)])

    async def faller(*_a, **_k):
        raise RuntimeError("påhittat")

    monkeypatch.setattr(efterkontroll, "kontrollera_rad", faller)
    forlopp2 = await efterkontroll.svep_efter_korning(SimpleNamespace(storage=storage2, jobs=jobs2), tid2, batch2)
    assert forlopp2["status"] == "fallen" and forlopp2["fel_kod"] == "fel" and forlopp2["fel"] == "RuntimeError"
