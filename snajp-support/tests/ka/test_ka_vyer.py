"""Den kodande agentens förlopp i kundens och adminens vyer, och adminens stopp (del L4).

Genom den riktiga appen med MemoryStorage, som tests/api/test_plattformsarenden.py.
"""

from __future__ import annotations

import pytest

from app.api import plattformsarenden
from tests.api.test_plattformsarenden import ANNA, MASTER, _klient, hjalpnyckel, rapport

from app.main import app


@pytest.fixture
def anyio_backend():
    return "asyncio"


@pytest.fixture(autouse=True)
def _inget_mejl(monkeypatch):
    async def falsk(**kw):
        return True

    monkeypatch.setattr(plattformsarenden, "skicka_felrapport", falsk)


@pytest.mark.anyio
async def test_kunden_ser_forsoket_och_forhandsvisningen_men_inga_koder_och_admin_ser_sparet_och_stoppar():
    async with app.router.lifespan_context(app):
        async with _klient() as c:
            hjalp = await hjalpnyckel(c)
            skapad = (await c.post("/api/plattformsarenden", headers=hjalp, json=rapport())).json()
            storage = app.state.storage
            assert (await storage.hamta_plattformsarende(skapad["id"]))["kalla"] == "kund"

            forsta = await storage.skapa_ka_varv(skapad["id"], varv=1)
            await storage.andra_ka_varv(forsta["id"], falt={
                "lage": "nytt_varv", "gren": "ka/f-x-v1", "andringsbegaran": 17, "version": "ver-zq7",
                "grind_utslag": {"godkand": True, "brister": []}, "bilder": ["b1", "b2"],
                "underlag": {"steg": "1. Öppna Leads."},
            })
            andra = await storage.skapa_ka_varv(skapad["id"], varv=2)
            await storage.andra_ka_varv(andra["id"], falt={"lage": "hos_kunden",
                                                            "forhandsvisning_url": "https://f.invalid"})

            kund = (await c.get(f"/api/plattformsarenden?rapportor={ANNA}", headers=hjalp)).json()["arenden"][0]
            assert kund["ka"] == {"forsok": 2, "av": 3, "i_forhandsvisning": True, "aterstalls": False, "main": None}
            text = str(kund)
            for internt in ("ka/f-x-v1", "ver-zq7", "grind", "hos_kunden", "eskalering", "Öppna Leads"):
                assert internt not in text

            admin = (await c.get("/api/admin/plattformsarenden", headers=MASTER)).json()["arenden"][0]
            assert admin["kalla"] == "kund"
            assert [v["lage"] for v in admin["ka_varv"]] == ["nytt_varv", "hos_kunden"]
            assert admin["ka_varv"][0]["bilder"] == 2 and admin["ka_varv"][0]["har_underlag"] is True
            assert "underlag" not in admin["ka_varv"][0]

            # Stoppet: bara med master-nyckeln, och kunden ser inget förlopp efteråt.
            assert (await c.post(f"/api/admin/plattformsarenden/{skapad['id']}/ka/stoppa", headers=hjalp)).status_code in (401, 403)
            stoppad = await c.post(f"/api/admin/plattformsarenden/{skapad['id']}/ka/stoppa", headers=MASTER)
            assert stoppad.status_code == 200, stoppad.text
            assert stoppad.json()["ka_varv"][-1]["lage"] == "stoppad"
            kund = (await c.get(f"/api/plattformsarenden?rapportor={ANNA}", headers=hjalp)).json()["arenden"][0]
            assert kund["ka"] is None
            okant = await c.post("/api/admin/plattformsarenden/00000000-0000-4000-8000-00000000ffff/ka/stoppa",
                                 headers=MASTER)
            assert okant.status_code == 404
