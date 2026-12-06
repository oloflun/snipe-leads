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
