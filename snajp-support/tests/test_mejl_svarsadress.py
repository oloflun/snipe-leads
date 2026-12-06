"""En ogiltig svarsadress ger 422 med felkod, aldrig 500 (granskningen av P2
2026-12-05, fynd 10, prov test_05 fall b).

API:ts kontroll släppte igenom adresser som lagringen sedan vägrade (NUL, punkt
sist, tom domändel). Lagringens ValueError fångades inte i PUT /api/mejl/val,
och kunden fick 500. Nu prövas adressen i API:t före lagringen, och ett
ValueError från lagringen blir ändå 422.
"""

from __future__ import annotations

import pytest

from app.storage.memory import MemoryStorage
from tests.test_mejl_agarskap import AGARE, _klient, _kund, app  # noqa: F401 — fixturen används

pytestmark = pytest.mark.anyio

OGILTIGA = [
    "svar\x00@bolaget.test",
    "svar@bolaget.test.",
    "svar@.bolaget.test",
    "svar@bolaget..test",
    "svar@-bolaget.test",
    "sv ar@bolaget.test",
    "svar@bolaget.test\r\nBcc: x@annan.test",
    "<svar@bolaget.test>",
    "svar@bolaget",
]


@pytest.fixture
def anyio_backend():
    return "asyncio"


@pytest.mark.parametrize("adress", OGILTIGA)
async def test_mejlvalet_nekar_en_ogiltig_svarsadress_med_422(app, adress):
    _, nyckel = await _kund(app)
    async with _klient(app, nyckel, **{"X-Snajp-User": AGARE}) as k:
        svar = await k.put("/api/mejl/val", json={"mejlval": "snajp_adress", "vidare_till": adress})
    assert svar.status_code == 422, (repr(adress), svar.status_code, svar.text)
    assert svar.json()["detail"]["code"] == "vidare_till"


@pytest.mark.parametrize("adress", OGILTIGA)
async def test_avsandaren_nekar_en_ogiltig_svarsadress_med_422(app, adress):
    from app.leads import avsandare

    tid, nyckel = await _kund(app)
    rad = await avsandare.sakra_snajp_adress(app.state.storage, tid)
    async with _klient(app, nyckel, **{"X-Snajp-User": AGARE}) as k:
        svar = await k.put(f"/api/mejl/avsandare/{rad['id']}", json={"vidare_till": adress})
    assert svar.status_code == 422, (repr(adress), svar.status_code, svar.text)


@pytest.mark.parametrize("adress", ["svar@bolaget.se", "Anna.Berg+svar@Bolaget.SE", "svar@sub.bolaget.co.uk", "svar@åkeri.se"])
async def test_giltiga_svarsadresser_gar_igenom(app, adress):
    _, nyckel = await _kund(app)
    async with _klient(app, nyckel, **{"X-Snajp-User": AGARE}) as k:
        svar = await k.put("/api/mejl/val", json={"mejlval": "snajp_adress", "vidare_till": adress})
    assert svar.status_code == 200, (adress, svar.text)


async def test_lagringens_nej_blir_422_och_aldrig_500(app, monkeypatch):
    _, nyckel = await _kund(app)

    async def nej(*_a, **_k):
        raise ValueError("vidare_till bryter mot kolumnens villkor")

    monkeypatch.setattr(MemoryStorage, "andra_avsandare", nej)
    async with _klient(app, nyckel, **{"X-Snajp-User": AGARE}) as k:
        svar = await k.put("/api/mejl/val", json={"mejlval": "snajp_adress", "vidare_till": "svar@bolaget.se"})
    assert svar.status_code == 422 and svar.json()["detail"]["code"] == "vidare_till"
