"""En ny kund startar i Snajp CRM efter onboardingen (migration 170).

Antons beslut 2026-11-29: onboardingflödet på hemsidan leder en ny kund direkt
in i det nya systemet. `ny_kund_till_crm()` låter den inloggade sätta läget
`crm` på sin egen arbetsyta, och bara när läget aldrig satts. Testet prövar att
dörren är smal: aldrig utan identitet, aldrig en annans arbetsyta, aldrig för
läsrollen, och ett läge som plattformsadmin valt skrivs aldrig över.

Körs i CI-jobbet `databas` (.github/workflows/verify.yml). Vägrar allt annat än
en lokal databas utan spegelmarkör. Kontona är syntetiska och raderas efteråt.
"""

from __future__ import annotations

import os
import uuid
from urllib.parse import urlsplit

import asyncpg
import pytest

DSN = os.environ.get("GALLRING_TEST_DSN", "")
WEB_DSN = os.environ.get("GALLRING_TEST_WEB_DSN", "")

pytestmark = pytest.mark.skipif(
    not (DSN and WEB_DSN),
    reason="Kräver GALLRING_TEST_DSN och GALLRING_TEST_WEB_DSN mot en tom testdatabas.",
)

_LOKALA = {"localhost", "127.0.0.1", "::1"}
VAXLA = "select public.ny_kund_till_crm()"


@pytest.fixture
def anyio_backend():
    return "asyncio"


async def _anslut(dsn: str) -> asyncpg.Connection:
    assert urlsplit(dsn).hostname in _LOKALA, "Testet körs bara mot en lokal databas."
    conn = await asyncpg.connect(dsn)
    assert not await conn.fetchval("select to_regclass('public.mirror_meta') is not null")
    return conn


async def _konto(agare) -> tuple[str, str]:
    """Ett konto som registreringen skapar det; triggern ger profil och arbetsyta."""
    uid = await agare.fetchval(
        "insert into auth.users (email, encrypted_password, raw_user_meta_data, email_confirmed_at)"
        " values ($1, 'scrypt$1$x$y', jsonb_build_object('full_name', 'Kund'), now()) returning id",
        f"kund-{uuid.uuid4().hex[:8]}@example.test",
    )
    ws = await agare.fetchval("select workspace_id from public.profiles where id = $1", uid)
    assert ws, "triggern on_auth_user_created skapade ingen arbetsyta"
    return str(uid), str(ws)


async def _som_anvandare(web, uid: str | None):
    """Samma som `sqlAsUser` i lib/db.ts: identiteten bara i transaktionen."""
    async with web.transaction():
        if uid:
            await web.execute("select set_config('app.user_id', $1, true)", uid)
        return await web.fetchval(VAXLA)


async def _yta(agare, ws: str) -> str | None:
    return await agare.fetchval("select settings->>'yta' from public.workspaces where id = $1", uuid.UUID(ws))


async def _stada(agare, konton: list[tuple[str, str]]) -> None:
    for uid, ws in konton:
        await agare.execute("delete from public.profiles where id = $1", uuid.UUID(uid))
        await agare.execute("delete from auth.users where id = $1", uuid.UUID(uid))
        await agare.execute("delete from public.workspaces where id = $1", uuid.UUID(ws))


@pytest.mark.anyio
async def test_ny_kund_far_crm_pa_sin_egen_arbetsyta():
    agare, web = await _anslut(DSN), await _anslut(WEB_DSN)
    konton = []
    try:
        kund, annan = await _konto(agare), await _konto(agare)
        konton += [kund, annan]
        assert await _yta(agare, kund[1]) is None
        assert await _som_anvandare(web, kund[0]) == "crm"
        assert await _yta(agare, kund[1]) == "crm"
        # Den andra kundens arbetsyta rörs inte.
        assert await _yta(agare, annan[1]) is None
        # Omkörbar: samma svar igen.
        assert await _som_anvandare(web, kund[0]) == "crm"
    finally:
        await _stada(agare, konton)
        await agare.close()
        await web.close()


@pytest.mark.anyio
async def test_dorren_ar_smal():
    agare, web = await _anslut(DSN), await _anslut(WEB_DSN)
    konton = []
    try:
        # Utan identitet: fel, ingenting skrivs.
        with pytest.raises(asyncpg.RaiseError):
            await _som_anvandare(web, None)

        # Ett läge som plattformsadmin valt skrivs aldrig över.
        vald = await _konto(agare)
        konton.append(vald)
        await agare.execute(
            "update public.workspaces set settings = jsonb_build_object('yta', 'klassisk') where id = $1",
            uuid.UUID(vald[1]),
        )
        assert await _som_anvandare(web, vald[0]) == "klassisk"
        assert await _yta(agare, vald[1]) == "klassisk"

        # Läsrollen kan inte växla arbetsytan.
        lasare = await _konto(agare)
        konton.append(lasare)
        await agare.execute("update public.profiles set role = 'viewer' where id = $1", uuid.UUID(lasare[0]))
        with pytest.raises(asyncpg.RaiseError):
            await _som_anvandare(web, lasare[0])
        assert await _yta(agare, lasare[1]) is None
    finally:
        await _stada(agare, konton)
        await agare.close()
        await web.close()
