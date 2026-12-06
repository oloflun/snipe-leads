"""Granskningen RS1 (P11, 2026-12-06): `omfang.utan_filter()` återställer
insynen när blocket är slut, så att nästa läsning i samma begäran filtreras
igen. Bara app/omfang.py rör kontextvariabeln.
"""

from __future__ import annotations

import uuid

import pytest
from httpx import ASGITransport, AsyncClient

from app import omfang
from app.main import app
from tests.api.test_omfang_crm import _crm_kund
from tests.leads.test_omfang_lagring import _som

pytestmark = pytest.mark.anyio


@pytest.fixture
def anyio_backend():
    return "asyncio"


async def test_utan_filter_aterstaller_insynen_efter_blocket():
    o = _som("saljare", {"produkter": [str(uuid.uuid4())]})
    omfang.satt(o)
    try:
        with omfang.utan_filter():
            assert omfang.aktivt() is None
        assert omfang.aktivt() is o, "insynen ska gälla igen efter blocket"
    finally:
        omfang.satt(None)


async def test_utfallets_kontroll_lamnar_insynen_pa_i_begaran():
    from app.crm import objekt, utfall

    async with app.router.lifespan_context(app):
        async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test", timeout=30) as client:
            kund, tid, ids, bolag = await _crm_kund(client)
            post = await objekt.hamta(app.state.storage, tid, "bolag", bolag["a_kim"])
            o = _som("saljare", {"produkter": [ids["produkt_a"]]})
            omfang.satt(o)
            try:
                await utfall.leads_utanfor_insyn(app.state.storage, tid, post)
                assert omfang.aktivt() is o
                # Nästa läsning i samma begäran är filtrerad: B-leadet syns inte.
                assert await app.state.storage.get_prospect(tid, ids["b"]["prospekt"]) is None
            finally:
                omfang.satt(None)


def test_ingen_modul_nollar_insynen_utanfor_omfang():
    """Bara app/omfang.py rör kontextvariabeln; andra moduler går genom
    `utan_filter()` (blocket) eller `bakgrund(...)` (motorns jobb)."""
    from pathlib import Path

    rot = Path(__file__).resolve().parents[2] / "app"
    traffar = []
    for fil in rot.rglob("*.py"):
        if fil.name == "omfang.py":
            continue
        kalla = fil.read_text(encoding="utf-8")
        for privat in ("omfang._utan_filter", "omfang._omfang", "_omfang.set("):
            if privat in kalla:
                traffar.append(f"{fil.relative_to(rot)}: {privat}")
    assert not traffar, traffar


