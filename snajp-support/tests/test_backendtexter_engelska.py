"""Backendens texter når ytan med en stabil kod och ett engelskt par, aldrig rå
eller bara på svenska (granskningen av P2 2026-12-05, fynd 13).

* Godkänn och skicka bar beskedet bara på svenska.
* Resends råa felsvar (JSON) gick rakt in i kundens ruta när egen domän lades
  till, och Kontrollera utan domän svarade med en svensk sträng.
"""

from __future__ import annotations

import pytest
from fastapi import FastAPI
from httpx import ASGITransport, AsyncClient

from app import sending_domains
from app.api import leads as leads_api
from app.leads import scheduler
from tests.test_mejl_agarskap import AGARE, _klient, _kund, app  # noqa: F401 — fixturen används

pytestmark = pytest.mark.anyio


@pytest.fixture
def anyio_backend():
    return "asyncio"


@pytest.mark.parametrize("utfall", ["sent", "requeued", "blocked", "awaiting_review", "redan_hanterad", "sandfel"])
async def test_godkann_bar_besked_pa_bada_spraken(app, monkeypatch, utfall):
    tid, nyckel = await _kund(app)
    app.include_router(leads_api.router)

    async def skicka(*_a, **_k):
        return scheduler.Godkannande(utfall, None)

    monkeypatch.setattr(scheduler, "skicka_godkant", skicka)
    async with _klient(app, nyckel) as k:
        svar = (await k.post("/api/leads/queue/k1/approve")).json()
    assert svar["utfall"] == utfall
    assert svar["besked"] and svar["besked_en"] and svar["besked"] != svar["besked_en"]


async def test_godkann_utan_utkast_ger_kod_och_engelska(app, monkeypatch):
    _, nyckel = await _kund(app)
    app.include_router(leads_api.router)

    async def skicka(*_a, **_k):
        return scheduler.Godkannande("saknas")

    monkeypatch.setattr(scheduler, "skicka_godkant", skicka)
    async with _klient(app, nyckel) as k:
        svar = await k.post("/api/leads/queue/k1/approve")
    assert svar.status_code == 404
    detalj = svar.json()["detail"]
    assert detalj["code"] == "finns_inte" and detalj["meddelande"] and detalj["message_en"]


@pytest.mark.parametrize("status,kod,http", [(422, "doman_nekad", 422), (409, "doman_nekad", 422), (500, "leverantor", 502), (None, "leverantor", 502)])
async def test_leverantorens_fel_nar_aldrig_kunden_ratt(app, monkeypatch, status, kod, http):
    _, nyckel = await _kund(app)
    ratext = '{"statusCode":422,"message":"The domain is invalid","name":"validation_error"}'

    async def _request(method, path, **kw):
        raise sending_domains.DomanFel(status, ratext)

    monkeypatch.setattr(sending_domains, "_request", _request)
    async with _klient(app, nyckel, **{"X-Snajp-User": AGARE}) as k:
        svar = await k.post("/api/sending-domain", json={"domain": "exempel.test", "reply_to": "svar@exempel.test"})
    assert svar.status_code == http
    assert "validation_error" not in svar.text and "statusCode" not in svar.text
    detalj = svar.json()["detail"]
    assert detalj["code"] == kod and detalj["meddelande"] and detalj["message_en"]


async def test_kontrollera_utan_doman_ger_kod_och_engelska(app):
    _, nyckel = await _kund(app)
    async with _klient(app, nyckel, **{"X-Snajp-User": AGARE}) as k:
        svar = await k.post("/api/sending-domain/verify")
    assert svar.status_code == 404
    detalj = svar.json()["detail"]
    assert detalj["code"] == "ingen_doman" and detalj["meddelande"] and detalj["message_en"]


def test_leverantorens_http_fel_blir_domanfel(monkeypatch):
    import asyncio

    import httpx

    class _Klient:
        def __init__(self, *a, **k):
            pass

        async def __aenter__(self):
            return self

        async def __aexit__(self, *a):
            return False

        async def request(self, *a, **k):
            raise httpx.ConnectTimeout("tidsgräns")

    monkeypatch.setattr(httpx, "AsyncClient", _Klient)
    with pytest.raises(sending_domains.DomanFel) as fel:
        asyncio.run(sending_domains._request("GET", "/domains/d1"))
    assert fel.value.status is None


# -- Andra rättningsrundan (2026-12-06): message är engelska, meddelande svenska, på varje väg --------
#
# `_besked` satte det svenska skälet i det engelska beskedet när skal_en
# saknades ("hellre ett svenskt skäl än inget"), `message` var svenska i
# `_utkastet_finns_inte` och `sending_domains_api._fel`, och 409:orna för ett
# redan hanterat utkast var bara en svensk sträng.

import re  # noqa: E402
import uuid  # noqa: E402

_SVENSKA = re.compile(r"[åäöÅÄÖ]|\b(och|inte|utkastet|mejlet|skickas)\b", re.I)


def test_ett_svenskt_skal_hamnar_aldrig_i_det_engelska_beskedet():
    sv, en = leads_api._besked("blocked", "Rubrikerna fick inte bära radbrytningar.", None, ("blocked",))
    assert "radbrytningar" in sv and not _SVENSKA.search(en), en


def test_sandfelets_skal_har_ett_engelskt_par():
    sv, en = leads_api._besked("sandfel", scheduler.SANDFEL_TILLFALLIGT, None, ("sandfel",))
    assert scheduler.SANDFEL_TILLFALLIGT in sv
    assert not _SVENSKA.search(en) and "tried again" in en, en


async def test_godkant_men_hallet_utan_engelskt_skal_ar_engelska(app, monkeypatch):
    _, nyckel = await _kund(app)
    app.include_router(leads_api.router)

    async def skicka(*_a, **_k):
        g = scheduler.Godkannande("requeued", "Något svenskt skäl som inte har något par.")
        g.regel = "avsandare_okand"
        return g

    monkeypatch.setattr(scheduler, "skicka_godkant", skicka)
    async with _klient(app, nyckel) as k:
        svar = (await k.post("/api/leads/queue/k1/approve")).json()
    assert not _SVENSKA.search(svar["besked_en"]), svar["besked_en"]


async def test_utkastet_finns_inte_har_engelskt_message(app):
    _, nyckel = await _kund(app)
    app.include_router(leads_api.router)
    async with _klient(app, nyckel) as k:
        svar = await k.post(f"/api/leads/queue/{uuid.uuid4()}/reject")
    detalj = svar.json()["detail"]
    assert svar.status_code == 404 and detalj["message"] == detalj["message_en"]
    assert not _SVENSKA.search(detalj["message"]) and _SVENSKA.search(detalj["meddelande"])


@pytest.mark.parametrize("vag", ["put", "reject"])
async def test_ett_redan_hanterat_utkast_ger_kod_och_bada_spraken(app, vag):
    tid, nyckel = await _kund(app)
    app.include_router(leads_api.router)
    kid = str(uuid.uuid4())
    app.state.storage.send_queue.setdefault(tid, []).append(
        {"id": kid, "thread_id": str(uuid.uuid4()), "status": "sent", "gate_checks": {}, "scheduled_at": None}
    )
    async with _klient(app, nyckel) as k:
        if vag == "put":
            svar = await k.put(f"/api/leads/queue/{kid}", json={"subject": "Hej", "body": "Text"})
        else:
            svar = await k.post(f"/api/leads/queue/{kid}/reject")
    assert svar.status_code == 409
    detalj = svar.json()["detail"]
    assert detalj["code"] == "redan_hanterad"
    assert detalj["message"] == detalj["message_en"] and not _SVENSKA.search(detalj["message"])
    assert _SVENSKA.search(detalj["meddelande"])


def test_domanvagarnas_fel_har_engelskt_message():
    from app.api import sending_domains_api

    fel = sending_domains_api._fel(422, "x", "Domänen går inte att lägga till.", "The domain cannot be added.")
    assert fel.detail["message"] == fel.detail["message_en"] == "The domain cannot be added."
    assert fel.detail["meddelande"] == "Domänen går inte att lägga till."
