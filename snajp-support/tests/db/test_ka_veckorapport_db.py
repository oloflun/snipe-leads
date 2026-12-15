"""Mot en riktig Postgres: veckorapporten (planen 2026-12-13, uppgift 6.6).

* Samma följd av anrop ger samma rapport ur Postgres och ur minnet, och ärendenumren kommer ur
  protokollen som utlösaren i migration 225 skrev.
* Skriptet `scripts/ka_veckorapport.py --env lokal` läser databasen som `LOKAL_DSN` pekar ut och
  skriver en rapport utan kundord, på svenska och som json.

Vägrar allt annat än en lokal databas utan spegelmarkör. Allt är påhittat och raderas efteråt
av ägarrollen.
"""

from __future__ import annotations

import json
import os
import subprocess
import sys
import uuid
from datetime import datetime, timedelta, timezone
from pathlib import Path
from urllib.parse import urlsplit

import asyncpg
import pytest

DSN = os.environ.get("GALLRING_TEST_DSN", "")
APP_DSN = os.environ.get("GALLRING_TEST_APP_DSN", "")
_LOKALA = {"localhost", "127.0.0.1", "::1"}
ROT = Path(__file__).resolve().parents[3]

pytestmark = pytest.mark.skipif(
    not (DSN and APP_DSN),
    reason="Kräver GALLRING_TEST_DSN och GALLRING_TEST_APP_DSN mot en tom testdatabas.",
)

KUNDORD = ("Klickade på Kör", "Inget hände", "En körning", "Testsson", "kund-test")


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
        "roll": "agare", "besok_av_admin": False, "sida": "/leads", "gjorde": KUNDORD[0],
        "hande": KUNDORD[1], "vantade": KUNDORD[2], "bild": None,
    }


async def _foljd(lager) -> list[dict]:
    """Fyra ärenden: en rättning till en människa, en löst i två varv, en backendändring som
    slogs ihop orörd, och ett skuggat varv."""
    arenden = [await lager.skapa_plattformsarende(_falt()) for _ in range(4)]
    v = await lager.skapa_ka_varv(arenden[0]["id"], varv=1, bedomning={"spar": ["svar", "rattning"]})
    await lager.andra_ka_varv(v["id"], falt={"lage": "eskalerad", "eskalering": "granskartaket", "kostnad_ore": 120,
                                             "granskarvarv": 2})
    v = await lager.skapa_ka_varv(arenden[1]["id"], varv=1)
    await lager.andra_ka_varv(v["id"], falt={"lage": "nytt_varv", "kostnad_ore": 80})
    v = await lager.skapa_ka_varv(arenden[1]["id"], varv=2)
    await lager.andra_ka_varv(v["id"], falt={"lage": "lost", "kostnad_ore": 40})
    v = await lager.skapa_ka_varv(arenden[2]["id"], varv=1)
    await lager.andra_ka_varv(v["id"], falt={
        "lage": "lost", "grind_utslag": {"godkand": True, "profil": "backend"}, "version": "c1",
        "ihopslagen_version": "c1", "ihopslagen_at": datetime.now(timezone.utc)})
    await lager.skapa_ka_varv(arenden[3]["id"], varv=1, skugga=True, lage="skuggad")
    return arenden


def _utan_nummer(r: dict) -> dict:
    kopia = json.loads(json.dumps(r))
    for post in kopia["overlamningar"].values():
        post["arenden"] = len(post["arenden"])
    return kopia


@pytest.mark.anyio
async def test_samma_rapport_ur_postgres_och_ur_minnet_och_ur_skriptet():
    from app.ka import veckorapport as vr
    from app.storage.memory import MemoryStorage
    from app.storage.postgres import PostgresStorage

    agare = await _agare()
    pool = await asyncpg.create_pool(APP_DSN, min_size=1, max_size=1)
    arenden: list[dict] = []
    sedan = datetime.now(timezone.utc) - timedelta(minutes=1)
    try:
        lager = PostgresStorage(pool)
        arenden = await _foljd(lager)
        till = datetime.now(timezone.utc) + timedelta(minutes=1)
        pg = await vr.hamta(lager, sedan=sedan, till=till)

        minne = MemoryStorage()
        await _foljd(minne)
        mi = await vr.hamta(minne, sedan=sedan, till=datetime.now(timezone.utc) + timedelta(minutes=1))
        assert _utan_nummer(pg) == _utan_nummer(mi)

        ratt = pg["spar"]["rattning"]
        assert (ratt["arenden"], ratt["losta"], ratt["till_manniska"], ratt["varv"]["summa"],
                ratt["kostnad_ore"], ratt["granskarvarv"]) == (2, 1, 1, 3, 240, 2)
        assert pg["spar"]["backend"]["losta"] == 1
        assert pg["overlamningar"] == {"granskartaket": {"antal": 1, "arenden": [arenden[0]["nummer"]]}}
        assert pg["raknaren"]["backend"] == {"ihopslagna": 1, "utan_andring": 1}
        assert pg["skugga"]["rattning"]["granskarens_ja"] == 1

        # Skriptet, mot samma databas, för veckan som pågår.
        _, _, vecka = vr.veckans_granser(datetime.now(timezone.utc) + timedelta(days=7))
        miljo = dict(os.environ, LOKAL_DSN=DSN, PYTHONIOENCODING="utf-8")
        ut = {}
        for format_ in (["--json"], ["--sprak", "sv"]):
            r = subprocess.run(
                [sys.executable, str(ROT / "scripts" / "ka_veckorapport.py"), "--env", "lokal", "--vecka", vecka,
                 *format_],
                cwd=ROT, env=miljo, capture_output=True, timeout=300,
            )
            assert r.returncode == 0, r.stderr.decode("utf-8", "replace")[-2000:]
            ut[format_[0]] = r.stdout.decode("utf-8")
        rapport = json.loads(ut["--json"])
        vr.kontrollera(rapport)
        assert arenden[0]["nummer"] in rapport["overlamningar"]["granskartaket"]["arenden"]
        assert rapport["facit"]["ratt"] == rapport["facit"]["rader"] and rapport["facit"]["fel"] == []
        assert arenden[0]["nummer"] in ut["--sprak"]
        for text in ut.values():
            for ord_ in KUNDORD:
                assert ord_ not in text
            for a in arenden:
                assert a["id"] not in text
    finally:
        await pool.close()
        for a in arenden:
            await agare.execute("delete from plattformsarenden where id = $1::uuid", a["id"])
        await agare.close()
