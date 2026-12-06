"""Granskningen av samlingsgrenen, M1 (P11 x utskicksjobben): "Skicka alla"
för en körning eller en kampanj som jobb skickar bara det anroparen ser.

Urvalet görs i begäran, med anroparens omfång, och jobbet får listan med
köposter. Jobbet skickar aldrig något utanför listan, också om det skulle
köras utan begärans filter (en kö, ett återtag), och dess utfall nämner
aldrig ett bolag utanför insynen. Provet ur granskningen
(`prov/test_prov_massutskick_omfang.py`) står här som regressionstest.
"""

from __future__ import annotations

import asyncio
import json
import uuid
from datetime import datetime, timedelta, timezone

import pytest
from httpx import ASGITransport, AsyncClient

from app import omfang
from app.leads import scheduler
from app.main import app
from tests.api.test_omfang_crm import _crm_kund
from tests.api.test_omfang_vagar import _kund
from tests.leads.test_omfang_lagring import ANNAN, KIM, _bygg

pytestmark = pytest.mark.anyio


@pytest.fixture
def anyio_backend():
    return "asyncio"


@pytest.fixture(params=["med_omfang", "utan_filter"])
def jobbets_omfang(request, monkeypatch):
    """Jobbet med begärans omfång (som i drift) och utan filter (som om det
    togs upp av en kö): urvalet ska hålla i båda."""
    if request.param == "utan_filter":
        monkeypatch.setattr(omfang, "med_omfang", omfang.bakgrund)
    return request.param


def _spion(monkeypatch) -> list[str]:
    skickade: list[str] = []

    async def _fejk(storage, tenant_id, item_id, provider, *, now, **_k):
        skickade.append(str(item_id))
        return ("redan_hanterad", None)

    monkeypatch.setattr(scheduler, "skicka_godkant", _fejk)
    return skickade


async def _vanta(c, jobb: str, rubriker: dict) -> dict:
    svar: dict = {}
    for _ in range(200):
        svar = (await c.get(f"/api/jobs/{jobb}", headers=rubriker)).json()
        if svar.get("status") in ("completed", "failed"):
            break
        await asyncio.sleep(0.02)
    return svar


async def test_korningens_utskick_som_jobb_skickar_bara_det_saljaren_ser(monkeypatch, jobbets_omfang):
    skickade = _spion(monkeypatch)
    async with app.router.lifespan_context(app):
        async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test", timeout=20) as c:
            kund, tid = await _kund(c)
            ids = await _bygg(app.state.storage, tid)
            st = app.state.storage
            for n, prod, ansv in (("x_kim", ids["produkt_a"], KIM), ("x_annan", ids["produkt_a"], ANNAN),
                                  ("x_b", ids["produkt_b"], KIM)):
                pr = await st.create_prospect(tid, company_name=f"Prov {n} AB", contact_email=f"info@{n.replace('_', '')}.test",
                                              ansvarig_anvandare=ansv)
                await st.satt_prospekt_produkt(tid, pr["id"], prod)
                tr = await st.ensure_outreach_thread(tid, prospect_id=pr["id"])
                q = await st.queue_outreach_message(tid, thread_id=tr["id"], subject="Hej", body="Hej!", humanizer_variant="x",
                                                    scheduled_at="2026-10-07T08:00:00+00:00", status="awaiting_review")
                ids[n] = {"prospekt": pr["id"], "ko": q["queue_item"]["id"]}
            korning = {"produkt_id": ids["produkt_a"], "startad_av": KIM, "mal": 3, "levererade": 3, "pagaende": 0,
                       "klar": True, "tratt": [],
                       "jobs": [{"job_id": f"barn-{n}", "prospect_id": ids[n]["prospekt"], "company_name": n}
                                for n in ("x_kim", "x_annan", "x_b")]}
            jid = await app.state.jobs.create(tenant_id=tid, status="queued")
            await app.state.jobs.complete(jid, {"fase": "klar", "korning": korning})
            await st.set_leads_job_status(tid, job_id=jid, status="completed", scope="batch", korning=korning)
            saljare = {**kund, "X-Snajp-User": KIM, "X-Snajp-Roll": "saljare",
                       "X-Snajp-Insyn": json.dumps({"produkter": [ids["produkt_a"]], "tilldelade": True})}

            j = await c.post(f"/api/leads/korningar/{jid}/utkast/skicka-jobb", headers=saljare)
            assert j.status_code == 202, j.text
            svar = await _vanta(c, j.json()["job_id"], saljare)
            assert svar.get("status") == "completed", svar
    assert skickade == [str(ids["x_kim"]["ko"])], f"jobbet skickade utanför insynen ({jobbets_omfang})"
    assert "Prov x_annan AB" not in str(svar) and "Prov x_b AB" not in str(svar)


async def test_kampanjens_utskick_som_jobb_skickar_bara_det_saljaren_ser(monkeypatch, jobbets_omfang):
    skickade = _spion(monkeypatch)
    async with app.router.lifespan_context(app):
        async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test", timeout=30) as c:
            kund, tid, ids, _ = await _crm_kund(c)
            kampanj = str(uuid.uuid4())
            nu = datetime.now(timezone.utc)
            poster = {}
            for n in ("a_kim", "b"):
                q = await app.state.storage.queue_outreach_message(
                    tid, thread_id=ids[n]["trad"], body=f"Kampanj {n}", subject=f"Kampanj {n}", humanizer_variant="a",
                    scheduled_at=nu - timedelta(minutes=1), status="awaiting_review", kampanj_id=kampanj)
                poster[n] = str(q["queue_item"]["id"])
            saljare = {**kund, "X-Snajp-User": KIM, "X-Snajp-Roll": "saljare",
                       "X-Snajp-Insyn": json.dumps({"produkter": [ids["produkt_a"]], "kor_iris": True})}
            start = await c.post(f"/api/leads/kampanjer/{kampanj}/skicka-jobb", headers=saljare)
            assert start.status_code == 202, start.text
            svar = await _vanta(c, start.json()["job_id"], saljare)
            assert svar.get("status") == "completed", svar
    assert skickade == [poster["a_kim"]], f"jobbet skickade utanför insynen ({jobbets_omfang})"
    assert "Bolaget Beta AB" not in str(svar)
