"""INV-GRANSK-002 — Granskarens biljett gäller ett ärende och dess arbetsyta, i tio minuter, en gång.

Biljetten (den autonoma supportagenten, uppgift 2.1, `snajp-support/app/granskare/session.py`)
utfärdas bara för arbetsytan ärendet gäller, gäller tio minuter från utfärdandet och löses
in en gång. Sessionen den ger slutar gälla samtidigt, och kunden den når kommer ur raden,
aldrig ur anropet. Testet låser varje del där den hålls:

1. Utfärdandet nekar en annan arbetsyta, ett okänt och ett stängt ärende.
2. Inlösningen prövar villkoren (inte inlöst, inte gammal) i samma skrivning som den
   sätter sessionen: i Postgres i en enda `update ... where`, i minnet utan `await` emellan.
3. Tiden är tio minuter, och webbens kaka lever aldrig längre.
4. Migrationen bär unikheten och villkoret att en session bara finns på en inlöst biljett.
"""

from __future__ import annotations

import asyncio
import re
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path
from types import SimpleNamespace

import pytest

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "snajp-support"))

from app.granskare import session as gs  # noqa: E402
from app.storage.memory import MemoryStorage  # noqa: E402

PA = SimpleNamespace(granskare_pa=True)
ARBETSYTA = "00000000-0000-4000-8000-0000000000aa"
ANNAN = "00000000-0000-4000-8000-0000000000bb"


@pytest.fixture
def anyio_backend():
    return "asyncio"


async def _lager_och_arende(status: str | None = None) -> tuple[MemoryStorage, dict]:
    s = MemoryStorage()
    await s.create_tenant(name="Granskinv", slug="granskinv")
    a = await s.skapa_plattformsarende({
        "rapportor_user_id": "00000000-0000-4000-8000-000000000001", "rapportor_namn": "Prov",
        "kund_workspace_id": ARBETSYTA, "kund_tenant_slug": "granskinv", "vy": "egen", "roll": "owner",
        "sida": "/dashboard", "gjorde": "Prov.", "hande": "Prov.", "vantade": "",
    })
    if status:
        s._plattformsarenden()[a["id"]]["status"] = status
    return s, a


def test_tiden_ar_tio_minuter():
    assert gs.GILTIGHET == timedelta(minutes=10)
    regler = (ROOT / "lib" / "snajp" / "granskare.ts").read_text(encoding="utf-8")
    assert "export const LANGSTA_SESSION_S = 600;" in regler
    assert "Math.min(LANGSTA_SESSION_S," in regler


@pytest.mark.anyio
async def test_bara_arendets_arbetsyta_och_bara_ett_oppet_arende():
    s, a = await _lager_och_arende()
    with pytest.raises(gs.BiljettNekad):
        await gs.utfarda_biljett(s, arende_id=a["id"], arbetsyta=ANNAN, settings=PA)
    with pytest.raises(gs.BiljettNekad):
        await gs.utfarda_biljett(s, arende_id="00000000-0000-4000-8000-0000000000ff", arbetsyta=ARBETSYTA, settings=PA)
    stangt, b = await _lager_och_arende("stangd")
    with pytest.raises(gs.BiljettNekad):
        await gs.utfarda_biljett(stangt, arende_id=b["id"], arbetsyta=ARBETSYTA, settings=PA)
    with pytest.raises(gs.GranskareAv):
        await gs.utfarda_biljett(s, arende_id=a["id"], arbetsyta=ARBETSYTA, settings=SimpleNamespace(granskare_pa=False))


@pytest.mark.anyio
async def test_en_gang_och_aldrig_efter_tiden():
    s, a = await _lager_och_arende()
    nu = datetime(2026, 12, 14, 12, 0, tzinfo=timezone.utc)
    biljett = await gs.utfarda_biljett(s, arende_id=a["id"], arbetsyta=ARBETSYTA, settings=PA, nu=nu)
    utfall = await asyncio.gather(*(gs.losa_in(s, biljett, settings=PA, nu=nu) for _ in range(4)))
    sessioner = [u for u in utfall if u]
    assert len(sessioner) == 1, "samma biljett gav mer än en session"
    session = sessioner[0]
    assert session["tenant_id"] and session["kund_workspace_id"] == ARBETSYTA and session["arende_id"] == a["id"]
    assert await gs.las_session(s, session["session"], settings=PA, nu=nu + timedelta(minutes=9, seconds=59))
    assert await gs.las_session(s, session["session"], settings=PA, nu=nu + gs.GILTIGHET) is None

    sen = await gs.utfarda_biljett(s, arende_id=a["id"], arbetsyta=ARBETSYTA, settings=PA, nu=nu)
    assert await gs.losa_in(s, sen, settings=PA, nu=nu + gs.GILTIGHET) is None


def test_postgres_provar_villkoren_i_samma_skrivning():
    kalla = (ROOT / "snajp-support" / "app" / "storage" / "postgres.py").read_text(encoding="utf-8")
    losa = kalla.split("async def losa_in_granskarbiljett", 1)[1].split("\n    async def ", 1)[0]
    sats = re.sub(r"\s+", " ", losa)
    assert "update granskare_biljetter set session_hash = $2, inlost_at = now() " \
           "where biljett_hash = $1 and inlost_at is null and giltig_till > $3" in sats
    assert losa.count("fetchrow(") == 1, "inlösningen ska vara en enda sats"
    hamta = kalla.split("async def hamta_granskarsession", 1)[1].split("\n    async def ", 1)[0]
    assert "where session_hash = $1 and inlost_at is not null and giltig_till > $2" in re.sub(r"\s+", " ", hamta)


def test_minnet_provar_villkoren_utan_await_emellan():
    kalla = (ROOT / "snajp-support" / "app" / "storage" / "memory.py").read_text(encoding="utf-8")
    losa = kalla.split("async def losa_in_granskarbiljett", 1)[1].split("\n    async def ", 1)[0]
    kod = "\n".join(rad.split("#", 1)[0] for rad in losa.splitlines())
    assert "await" not in kod


def test_migrationen_bar_unikheten_och_villkoret():
    migration = next((ROOT / "db" / "migrations").glob("*_213_granskare_biljetter.sql")).read_text(encoding="utf-8")
    assert "create unique index if not exists granskare_biljetter_biljett_idx" in migration
    assert "on public.granskare_biljetter (biljett_hash)" in migration
    assert "(session_hash is null) = (inlost_at is null)" in migration
    assert "arende_id         uuid not null references public.plattformsarenden(id)" in migration
