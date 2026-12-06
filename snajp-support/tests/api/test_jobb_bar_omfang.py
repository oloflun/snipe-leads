"""Granskningen RM1 (P11, 2026-12-06): ett jobb som en begäran startar med
`jobs/bakgrund.starta` bär begärans roll och insyn. Kampanjens utskick som
jobb skickar bara det anroparen ser, och utfallet nämner aldrig ett bolag
utanför insynen. Ett jobb som någon annan startat läses inte av den som har
smalare insyn.
"""

from __future__ import annotations

import asyncio
import uuid
from datetime import datetime, timedelta, timezone

import pytest
from httpx import ASGITransport, AsyncClient

from app import omfang
from app.main import app
from tests.api.test_omfang_crm import _crm_kund, _rubriker
from tests.leads.test_omfang_lagring import ANNAN, _som

pytestmark = pytest.mark.anyio


@pytest.fixture
def anyio_backend():
    return "asyncio"


def _saljare(kund: dict, ids: dict, **extra) -> dict:
    return {**kund, **_rubriker("saljare", {"produkter": [ids["produkt_a"]], **extra})}


async def _vanta_pa_jobb(client, jobb: str, rubriker: dict) -> dict:
    svar = None
    for _ in range(100):
        svar = await client.get(f"/api/jobs/{jobb}", headers=rubriker)
        if svar.status_code != 200 or svar.json().get("status") in ("completed", "failed"):
            break
        await asyncio.sleep(0.03)
    return {"status_code": svar.status_code, "json": svar.json(), "text": svar.text}


async def test_bakgrundsjobbet_bar_begarans_omfang():
    from app.jobs import bakgrund

    async with app.router.lifespan_context(app):
        bakgrund.nollstall()
        o = _som("saljare", {"produkter": [str(uuid.uuid4())]})
        omfang.satt(o)
        sett: dict = {}

        async def arbete(_forlopp):
            sett["omfang"] = omfang.begaran()
            sett["aktivt"] = omfang.aktivt()
            return {}

        try:
            jobb, _ = await bakgrund.starta(app.state, "kund-x", "provjobb", arbete)
        finally:
            omfang.satt(None)
        for _ in range(100):
            if "omfang" in sett:
                break
            await asyncio.sleep(0.01)
        assert sett["omfang"] is o and sett["aktivt"] is o
        post = await app.state.jobs.get(jobb)
        assert post.get("startad_av") == o.anvandare


async def test_kampanjens_utskick_som_jobb_ror_inte_b():
    async with app.router.lifespan_context(app):
        async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test", timeout=30) as client:
            kund, tid, ids, bolag = await _crm_kund(client)
            kampanj = str(uuid.uuid4())
            nu = datetime.now(timezone.utc)
            poster = {}
            for n in ("a_kim", "b"):
                q = await app.state.storage.queue_outreach_message(
                    tid, thread_id=ids[n]["trad"], body=f"Kampanj {n}", subject=f"Kampanj {n}", humanizer_variant="a",
                    scheduled_at=nu - timedelta(minutes=1), status="awaiting_review", kampanj_id=kampanj)
                poster[n] = q["queue_item"]["id"]
            saljare = _saljare(kund, ids, kor_iris=True)
            start = await client.post(f"/api/leads/kampanjer/{kampanj}/skicka-jobb", headers=saljare)
            assert start.status_code == 202, start.text
            svar = await _vanta_pa_jobb(client, start.json()["job_id"], saljare)
            assert svar["status_code"] == 200, svar["text"]
            b_post = await app.state.storage.get_send_queue_item(tid, str(poster["b"]))
            assert b_post["status"] == "awaiting_review", "jobbet rörde B:s utkast"
            assert "Bolaget Beta AB" not in svar["text"]
            resultat = svar["json"]["result"]
            assert resultat["skickade"] + resultat["vantar_pa_fonstret"] + len(resultat["stoppade"]) == 1


async def test_ett_annat_anvandares_jobb_lases_inte_av_saljaren():
    """Ägarens jobb kan bära bolag utanför säljarens insyn: säljaren får 404."""
    from app.jobs import bakgrund

    async with app.router.lifespan_context(app):
        async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test", timeout=30) as client:
            kund, tid, ids, bolag = await _crm_kund(client)
            bakgrund.nollstall()
            agare = _som("agare", anvandare=ANNAN)
            omfang.satt(agare)

            async def arbete(_forlopp):
                return {"stoppade": [{"company_name": "Bolaget Beta AB"}]}

            try:
                jobb, _ = await bakgrund.starta(app.state, tid, "agarens-jobb", arbete)
            finally:
                omfang.satt(None)
            for _ in range(100):
                if ((await app.state.jobs.get(jobb)) or {}).get("status") == "completed":
                    break
                await asyncio.sleep(0.01)
            saljare = _saljare(kund, ids)
            sett = await client.get(f"/api/jobs/{jobb}", headers=saljare)
            assert sett.status_code == 404 and "Beta" not in sett.text, sett.text
            # Ägaren själv, och nyckeln utan rubriker, läser jobbet.
            assert (await client.get(f"/api/jobs/{jobb}", headers=kund)).status_code == 200


async def test_samma_jobb_som_en_annan_startat_ger_409_till_den_som_inte_ser_det():
    from app.jobs import bakgrund

    async with app.router.lifespan_context(app):
        bakgrund.nollstall()
        hall = asyncio.Event()

        async def arbete(_forlopp):
            await hall.wait()
            return {}

        omfang.satt(_som("agare", anvandare=ANNAN))
        try:
            jobb, _ = await bakgrund.starta(app.state, "kund-y", "delat", arbete)
        finally:
            omfang.satt(None)
        omfang.satt(_som("saljare", {"produkter": [str(uuid.uuid4())]}))
        try:
            from fastapi import HTTPException

            with pytest.raises(HTTPException) as fel:
                await bakgrund.starta(app.state, "kund-y", "delat", arbete)
            assert fel.value.status_code == 409
        finally:
            omfang.satt(None)
            hall.set()


