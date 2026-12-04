"""Varven och ärendets källa i minneslagret (migration 183). Postgres har samma kontrakt
(paritetstestet tests/invariants/test_inv_store_001.py)."""

from __future__ import annotations

import pytest

from app.storage.memory import MemoryStorage

FALT = {
    "rapportor_user_id": "00000000-0000-4000-8000-000000000001", "rapportor_namn": "Kim",
    "kund_workspace_id": "00000000-0000-4000-8000-0000000000aa", "kund_tenant_slug": "kunden",
    "vy": "egen", "roll": "owner", "sida": "/dashboard/leads", "gjorde": "x", "hande": "y",
}


@pytest.fixture
def anyio_backend():
    return "asyncio"


@pytest.mark.anyio
async def test_kallan_satts_ur_den_som_skapade_arendet():
    s = MemoryStorage()
    assert (await s.skapa_plattformsarende(FALT))["kalla"] == "kund"
    assert (await s.skapa_plattformsarende(FALT, aktor="system", synlig_for_kund=False))["kalla"] == "system"


@pytest.mark.anyio
async def test_varv_skapas_en_gang_andras_med_villkor_och_listas_i_ordning():
    s = MemoryStorage()
    arende = await s.skapa_plattformsarende(FALT)
    forsta = await s.skapa_ka_varv(arende["id"], varv=1)
    assert forsta["lage"] == "underlag" and forsta["bilder"] == [] and forsta["granskarvarv"] == 0
    assert await s.skapa_ka_varv(arende["id"], varv=1) is None  # samma nummer två gånger
    assert await s.skapa_ka_varv("00000000-0000-4000-8000-00000000ffff", varv=1) is None
    andra = await s.skapa_ka_varv(arende["id"], varv=2, slag="aterstallning", lage="kodar")

    andrad = await s.andra_ka_varv(forsta["id"], falt={"lage": "kodar", "underlag": {"steg": "1. Öppna"}},
                                   kraver_lage=("underlag",))
    assert andrad["lage"] == "kodar" and andrad["underlag"] == {"steg": "1. Öppna"}
    # Villkoret håller inte längre: ingenting skrivs.
    assert await s.andra_ka_varv(forsta["id"], falt={"lage": "grind"}, kraver_lage=("underlag",)) is None

    with pytest.raises(ValueError):
        await s.andra_ka_varv(forsta["id"], falt={"okant_falt": 1})
    with pytest.raises(ValueError):
        await s.andra_ka_varv(forsta["id"], falt={"lage": "hittepa"})

    varven = await s.list_ka_varv(arende_ids=[arende["id"]])
    assert [v["varv"] for v in varven] == [1, 2] and varven[1]["slag"] == "aterstallning" and varven[1]["id"] == andra["id"]
    assert await s.list_ka_varv(arende_ids=[]) == []
