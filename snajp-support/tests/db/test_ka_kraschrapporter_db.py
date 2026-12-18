"""Mot en riktig Postgres: kraschrapporterna hos dirigenten och mätningen (planen 2026-12-13,
uppgift 8.4 och 8.5).

* En kraschrapport som felrapporteringen sparat läses ur listan över systemets ärenden med de fält
  regeln prövar (källa, ingång, rapportör, arbetsyta, de fasta raderna och händelserna), och tas.
  En demoförfrågan i samma lista tas aldrig.
* Veckorapportens mätning läser ärendena ur Postgres och sätter kraschrapporten i sin egen grupp.

Vägrar allt annat än en lokal databas utan spegelmarkör. Allt är påhittat och raderas efteråt av
ägarrollen.
"""

from __future__ import annotations

import os
from datetime import datetime, timedelta, timezone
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


@pytest.fixture
def anyio_backend():
    return "asyncio"


async def _agare() -> asyncpg.Connection:
    assert urlsplit(DSN).hostname in _LOKALA, "Testet körs bara mot en lokal databas."
    conn = await asyncpg.connect(DSN)
    assert not await conn.fetchval("select to_regclass('public.mirror_meta') is not null")
    return conn


def _krasch_falt() -> dict:
    from app import felrapport

    vag = "/crm/kampanjer/:id"
    return {
        "rapportor_user_id": felrapport.FELRAPPORTOR, "rapportor_namn": felrapport.FELRAPPORTOR_NAMN,
        "kund_workspace_id": felrapport.PLATTFORMENS_ARBETSYTA, "kund_tenant_slug": felrapport.PLATTFORMENS_SLUG,
        "vy": "system", "roll": "system", "besok_av_admin": False, "sida": vag,
        "gjorde": felrapport.signatur("webb", 500, "GET", vag),
        "hande": felrapport._hande(kalla="webb", kod=500, metod="GET", vag=vag, referens="ref-9", feltyp="TypeError",
                                   kund="kund-test", spar="lib/crm/kampanjer.ts:12 laddaKampanjer"),
        "vantade": "Att sidan eller anropet fungerade.", "bild": None,
    }


@pytest.mark.anyio
async def test_kraschrapporten_las_och_tas_ur_postgres_och_matningen_grupperar_den():
    from app.demoforfragan import DEMORAPPORTOR
    from app.ka import kraschrapporter as kr
    from app.ka import veckorapport as vr
    from app.storage.postgres import PostgresStorage

    agare = await _agare()
    pool = await asyncpg.create_pool(APP_DSN, min_size=1, max_size=1)
    ider: list[str] = []
    sedan = datetime.now(timezone.utc) - timedelta(minutes=1)
    try:
        lager = PostgresStorage(pool)
        krasch = await lager.skapa_plattformsarende(_krasch_falt(), aktor="system", synlig_for_kund=False)
        ider.append(str(krasch["id"]))
        await lager.andra_plattformsarende(krasch["id"], status="mottagen", handelse={
            "typ": "fel", "synlig_for_kund": False, "aktor": "system", "meddelande": "Samma fel igen"})
        demo = await lager.skapa_plattformsarende({**_krasch_falt(), "rapportor_user_id": DEMORAPPORTOR},
                                                  aktor="system", synlig_for_kund=False)
        ider.append(str(demo["id"]))

        lista = {str(a["id"]): a for a in await lager.list_plattformsarenden(limit=200, kalla="system", oppna=True)}
        las = lista[str(krasch["id"])]
        assert kr.ar_kraschrapport(las) and kr.far_tas(las, backend_pa=False)
        assert kr.ganger(las) == 2
        assert not kr.far_tas(lista[str(demo["id"])], backend_pa=True)

        v = await lager.skapa_ka_varv(krasch["id"], varv=1, bedomning=kr.bedomning(las))
        await lager.andra_ka_varv(v["id"], falt={"lage": "lost", "kostnad_ore": 70})
        r = await vr.hamta(lager, sedan=sedan, till=datetime.now(timezone.utc) + timedelta(minutes=1))
        m = r["matning"]
        assert (m["krasch"]["arenden"], m["krasch"]["utan_manniska"], m["kund"]["arenden"]) == (1, 1, 0)
        assert m["krasch"]["tid_till_lost_min"] is not None
        assert m["lackor"] == {"antal": 0, "arenden": []}
        vr.kontrollera(r)
    finally:
        await pool.close()
        for i in ider:
            await agare.execute("delete from plattformsarenden where id = $1::uuid", i)
        await agare.close()
