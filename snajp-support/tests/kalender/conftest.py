"""Gemensamt för kalenderkopplingens tester (planen 2026-12-04, del F).

Allt går mot den påhittade leverantören (app/kalender/pahittad.py). Ingen
Microsoft, ingen Google, inget nätverk."""

from __future__ import annotations

import uuid

import pytest
from fastapi import FastAPI
from httpx import ASGITransport, AsyncClient

from app import testlage
from app.api import kalenderkoppling
from app.config import get_settings
from app.kalender import koppling, leverantor
from app.storage.memory import MemoryStorage


@pytest.fixture
def anyio_backend():
    return "asyncio"


@pytest.fixture(autouse=True)
def _pahittad(monkeypatch):
    monkeypatch.setenv("KALENDER_PAHITTAD", "1")
    monkeypatch.setenv("PUBLIK_BAS_URL", "https://app.exempel.test")
    get_settings.cache_clear()
    leverantor.nollstall()
    testlage.nollstall()
    koppling._las.clear()
    yield
    leverantor.nollstall()
    testlage.nollstall()
    get_settings.cache_clear()


class Kund:
    def __init__(self, app: FastAPI, tenant: dict, nyckel: str, anvandare: list[dict]) -> None:
        self.app, self.tenant, self.nyckel, self.anvandare = app, tenant, nyckel, anvandare
        self.id = tenant["id"]

    def klient(self, user_id: str | None) -> AsyncClient:
        huvuden = {"X-API-Key": self.nyckel}
        if user_id:
            huvuden["X-Snajp-User"] = user_id
            huvuden["X-Snajp-Roll"] = "agare"  # webbens proxy skickar rollen (P11)
        return AsyncClient(transport=ASGITransport(app=self.app), base_url="http://test", headers=huvuden)


@pytest.fixture
def app() -> FastAPI:
    app = FastAPI()
    app.include_router(kalenderkoppling.router)
    app.state.storage = MemoryStorage()
    return app


@pytest.fixture
def storage(app):
    return app.state.storage


async def ny_kund(app: FastAPI, slug: str, antal_anvandare: int = 2) -> Kund:
    storage = app.state.storage
    tenant = await storage.create_tenant(slug=slug, name=f"{slug} AB", kraver_avtal=False)
    nyckel = f"snajp_live_{uuid.uuid4().hex}"
    await storage.create_api_key(tenant["id"], tenant_name=tenant["name"], raw_key=nyckel)
    anvandare = [
        {"user_id": str(uuid.uuid4()), "email": f"person{i}@{slug}.test", "locale": "sv",
         "email_enabled": None, "events": None}
        for i in range(antal_anvandare)
    ]
    storage.notismottagare[tenant["id"]] = anvandare
    return Kund(app, tenant, nyckel, anvandare)


@pytest.fixture
async def kund(app) -> Kund:
    return await ny_kund(app, "kalenderkund")


@pytest.fixture
def pahittad():
    return leverantor.hamta("pahittad")
