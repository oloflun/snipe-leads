"""Mot en riktig Postgres: människans väg utan skrivarbete (uppgift 6.4).

* Samma följd (git ur den påhittade GitHub-motparten i rundans steg, sedan sessionen genom
  mottagaren, sedan git igen när ärendet nått main) ger samma väg i Postgres och i minnet.
* Vägen håller protokollets villkor i databasen (`ka_lardomar_innehall_check`, migration 225),
  också när den är så stor den kan bli: den är avkortad till protokollets tak.
* Commitmeddelandets ord står ingenstans i tabellen.

Vägrar allt annat än en lokal databas utan spegelmarkör. Allt är påhittat och raderas
efteråt av ägarrollen.
"""

from __future__ import annotations

import json
import os
import uuid
from datetime import datetime, timezone
from urllib.parse import urlsplit

import asyncpg
import pytest

DSN = os.environ.get("GALLRING_TEST_DSN", "")
APP_DSN = os.environ.get("GALLRING_TEST_APP_DSN", "")
_LOKALA = {"localhost", "127.0.0.1", "::1"}

pytestmark = pytest.mark.skipif(
    not (DSN and APP_DSN),
    reason="Kräver GALLRING_TEST_DSN och GALLRING_TEST_APP_DSN mot en tom testdatabas.",
)

SESSIONEN = {"forst_last": ["kundlage", "lib/crm/kampanj.ts"], "sant": ["behorighet_saknades"],
             "gjort": ["rattade_flodet"], "filer_andrade": ["app/api/[id]/route.ts"], "spar": "rattning",
             "fall_eller_klass": "fall", "minuter": 42, "meddelanden": 7}


@pytest.fixture
def anyio_backend():
    return "asyncio"


async def _agare() -> asyncpg.Connection:
    assert urlsplit(DSN).hostname in _LOKALA, "Testet körs bara mot en lokal databas."
    conn = await asyncpg.connect(DSN)
    assert not await conn.fetchval("select to_regclass('public.mirror_meta') is not null")
    return conn


def _falt() -> dict:
    return {
        "rapportor_user_id": str(uuid.uuid4()), "rapportor_namn": "Test Testsson",
        "kund_workspace_id": str(uuid.uuid4()), "kund_tenant_slug": "kund-test", "vy": "leads",
        "roll": "agare", "besok_av_admin": False, "sida": "/leads", "gjorde": "Klickade på Kör",
        "hande": "Inget hände", "vantade": "En körning", "bild": None,
    }


def _commits(nummer: str, *, i_main: bool, manga: bool = False):
    from app.ka.motparter import Commit

    if manga:
        return [Commit(f"{i:040x}", f"fix(crm): Hemlig rad ({nummer})",
                       filer=tuple(f"components/crm/app/del{i}/fil{j}.tsx" for j in range(300)), i_main=i_main)
                for i in range(40)]
    return [Commit("1" * 40, f"fix(crm): kampanjen sparas igen ({nummer})\n\nHemlig brödtext.",
                   filer=("components/crm/app/OversiktVy.tsx", "app/api/[id]/route.ts", "en fil.ts"), i_main=i_main),
            Commit("2" * 40, "fix(leads): något annat (F-ZZZZ)", filer=("x.py",), i_main=i_main)]


async def _vara(rundan, a: dict) -> int:
    """Rundans rader för det här ärendet: databasen kan bära andra provs ärenden."""
    return len([r for r in await rundan if r.startswith(f"{a['nummer']} ")])


async def _foljd(lager, *, manga: bool = False) -> list:
    """Samma anrop mot båda lagren: ärendet tas över, rättas för hand och når main."""
    from app.ka import manniskans_vag as mv
    from app.ka.pahittade import PahittadGitHub

    nu = datetime.now(timezone.utc)
    gh = PahittadGitHub()
    a = await lager.skapa_plattformsarende(_falt())
    v = await lager.skapa_ka_varv(a["id"], varv=1)
    await lager.andra_ka_varv(v["id"], falt={"lage": "eskalerad", "eskalering": "granskartaket"})
    handelse = {"typ": "status", "meddelande": None, "aktor": "plattformsadmin"}
    await lager.andra_plattformsarende(a["id"], status="i_development", handelse=handelse)
    gh.commits = _commits(a["nummer"], i_main=False, manga=manga)
    logg: list = [await _vara(mv.fyll_ur_git(lager, gh, nu=nu), a)]
    rad = await mv.ta_emot_sessionen(lager, gh, nummer=a["nummer"], sammanfattning=SESSIONEN, nu=nu)
    logg.append(rad["manniskans_vag"])
    await lager.andra_plattformsarende(a["id"], status="i_main", handelse=handelse)
    gh.commits = _commits(a["nummer"], i_main=True, manga=manga)
    logg.append(await _vara(mv.fyll_ur_git(lager, gh, nu=nu), a))
    logg.append(await _vara(mv.fyll_ur_git(lager, gh, nu=nu), a))
    [p] = await lager.list_ka_lardomar(arende_ids=[a["id"]])
    logg.append(p["manniskans_vag"])
    return [a["id"], logg]


@pytest.mark.anyio
@pytest.mark.parametrize("manga", [False, True])
async def test_samma_vag_i_postgres_och_i_minnet_och_villkoren_haller(manga):
    from app.ka import lardomar
    from app.storage.memory import MemoryStorage
    from app.storage.postgres import PostgresStorage

    agare = await _agare()
    pool = await asyncpg.create_pool(APP_DSN, min_size=1, max_size=1)
    ider: list[str] = []
    try:
        lager = PostgresStorage(pool)
        arende_id, pg = await _foljd(lager, manga=manga)
        ider.append(arende_id)
        _, minne = await _foljd(MemoryStorage(), manga=manga)
        assert pg == minne

        assert pg[0] == 1 and pg[2] == 1 and pg[3] == 0
        vag = pg[4]
        assert vag["kalla"] == ["git", "sessionen"] and vag["sessionen"] == SESSIONEN
        assert vag["git_vid"] == "i_main" and vag["i_main"] is True
        if manga:
            assert vag["avkortat"] is True
            assert len(json.dumps(vag, ensure_ascii=False).encode("utf-8")) <= lardomar.TAK_BYTE
        else:
            assert [c["sha"] for c in vag["commits"]] == ["1" * 40]
            assert vag["filer"] == ["components/crm/app/OversiktVy.tsx", "app/api/[id]/route.ts"]
            assert vag["utelamnade_filer"] == 1
        # Ur databasen själv: vägen står där, och inga ord ur commitmeddelandet.
        text = json.dumps([dict(r) for r in await agare.fetch(
            "select manniskans_vag from ka_lardomar where arende_id = $1::uuid", arende_id)], default=str)
        assert "sessionen" in text
        for ord_ in ("kampanjen", "Hemlig", "brödtext", "något annat"):
            assert ord_ not in text
    finally:
        await pool.close()
        for arende_id in ider:
            await agare.execute("delete from plattformsarenden where id = $1::uuid", arende_id)
        await agare.close()
