"""Kontomejlens larm: ett mejl, sedan en påminnelse nästa dag (Anton 2026-12-09).

Spärren står i beslutsloggen, så den håller över omstarter: testerna nollar
processens dubblettminne mellan stegen för att visa att det inte är det som
håller emot.
"""

from __future__ import annotations

import uuid
from datetime import datetime, timedelta, timezone
from unittest.mock import AsyncMock, patch

import pytest

from app.notifications import kontomejl_larm as km
from app.notifications.prioriterat_mejl import nollstall_dubblettminne
from app.storage.memory import MemoryStorage

TENANT = "kund-larm"
# 14:00 i Stockholm en vintervardag.
DAG1 = datetime(2026, 12, 8, 13, 0, tzinfo=timezone.utc)


def _kontomejl(storage: MemoryStorage, *, status: str = "att_hantera") -> str:
    storage.tenants.setdefault(TENANT, {"id": TENANT, "active": True})
    eid = str(uuid.uuid4())
    storage.emails[eid] = {"id": eid, "tenant_id": TENANT, "status": status, "is_test": False}
    storage.decisions.append(
        {"id": str(uuid.uuid4()), "tenant_id": TENANT, "email_id": eid, "event": "kontomejl",
         "detail": {}, "created_at": DAG1.isoformat()}
    )
    return eid


async def _kontomejl_kommer(storage: MemoryStorage, nu: datetime) -> str | None:
    eid = _kontomejl(storage)
    nollstall_dubblettminne()  # som efter en omstart
    return await km.larma_om_kontomejl(storage, TENANT, eid, nu=nu)


def _stampla_om(storage: MemoryStorage, event: str, tid: datetime) -> None:
    """Minneslagret stämplar med appens klocka; testet flyttar händelsen till sin egen tid."""
    for d in storage.decisions:
        if d["event"] == event:
            d["created_at"] = tid.isoformat()


@pytest.mark.anyio
async def test_tjugo_kontomejl_samma_dag_ger_ett_larm():
    storage = MemoryStorage()
    skicka = AsyncMock(return_value=True)
    with patch("app.notifications.prioriterat_mejl.skicka_prioriterat", new=skicka):
        utfall = []
        for i in range(20):
            utfall.append(await _kontomejl_kommer(storage, DAG1 + timedelta(minutes=10 * i)))
            _stampla_om(storage, km.LARM, DAG1)
    assert utfall.count("larm") == 1
    assert skicka.await_count == 1


@pytest.mark.anyio
async def test_paminnelsen_gar_en_gang_dagen_efter_och_inte_fore_atta():
    storage = MemoryStorage()
    skicka = AsyncMock(return_value=True)
    with patch("app.notifications.prioriterat_mejl.skicka_prioriterat", new=skicka):
        assert await _kontomejl_kommer(storage, DAG1) == "larm"
        _stampla_om(storage, km.LARM, DAG1)
        await _kontomejl_kommer(storage, DAG1 + timedelta(hours=1))

        # Samma dag: ingen påminnelse.
        assert await km.kor_svep(storage, nu=DAG1 + timedelta(hours=6)) == 0
        # Natten efter, 03:00 Stockholm: för tidigt.
        assert await km.kor_svep(storage, nu=datetime(2026, 12, 9, 2, 0, tzinfo=timezone.utc)) == 0
        # 09:00 Stockholm dagen efter: en påminnelse.
        dag2 = datetime(2026, 12, 9, 8, 0, tzinfo=timezone.utc)
        assert await km.kor_svep(storage, nu=dag2) == 1
        _stampla_om(storage, km.PAMINNELSE, dag2)
        # Fler svep, fler mejl och fler dagar: tyst så länge kön inte tömts.
        assert await km.kor_svep(storage, nu=dag2 + timedelta(hours=2)) == 0
        assert await _kontomejl_kommer(storage, dag2 + timedelta(hours=3)) is None
        assert await km.kor_svep(storage, nu=dag2 + timedelta(days=1)) == 0
    assert skicka.await_count == 2
    assert "Påminnelse" in skicka.await_args_list[1].args[0]


@pytest.mark.anyio
async def test_ingen_paminnelse_nar_kon_ar_tom():
    storage = MemoryStorage()
    skicka = AsyncMock(return_value=True)
    with patch("app.notifications.prioriterat_mejl.skicka_prioriterat", new=skicka):
        await _kontomejl_kommer(storage, DAG1)
        _stampla_om(storage, km.LARM, DAG1)
        for e in storage.emails.values():
            e["status"] = "sent"
        assert await km.kor_svep(storage, nu=datetime(2026, 12, 9, 9, 0, tzinfo=timezone.utc)) == 0
    assert skicka.await_count == 1


@pytest.mark.anyio
async def test_ny_omgang_efter_tomd_ko_larmar_igen_nasta_dag():
    storage = MemoryStorage()
    skicka = AsyncMock(return_value=True)
    with patch("app.notifications.prioriterat_mejl.skicka_prioriterat", new=skicka):
        await _kontomejl_kommer(storage, DAG1)
        _stampla_om(storage, km.LARM, DAG1)
        for e in storage.emails.values():
            e["status"] = "sent"
        # Samma dag, kön tömd, nytt mejl: fortfarande bara ett larm per dygn.
        assert await _kontomejl_kommer(storage, DAG1 + timedelta(hours=2)) is None
        for e in storage.emails.values():
            e["status"] = "sent"
        # Nästa dag, kön tom, nytt mejl: ny omgång.
        assert await _kontomejl_kommer(storage, DAG1 + timedelta(days=1)) == "larm"
    assert skicka.await_count == 2
