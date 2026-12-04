"""Mot en riktig Postgres, som approllen snajp_app: Snajps egna kunskapsbaser.

* Frågorna kunder ställer (tests/sokfragor.py) hittar rätt artikel genom den
  svenska fulltexten, som är den sökväg som faktiskt körs i drift. Minnets
  sökning räknar gemensamma ord och vet ingenting om böjningar: den svenska
  ordstamningen gör inte "priset" till "pris", och frågan "Vad är priset?"
  hittade ingen artikel alls förrän ordet stod i texten (2026-11-30).
* Hjälpens agent ser bara artiklarna för det gränssnitt kunden står i
  (snajp_hjalp.for_ytan), också när de bästa träffarna gäller det andra.
* Två processer som synkar basen mot filen samtidigt lämnar en rad per rubrik
  (egen_kb.synka), och en förlegad rubrik raderas.

Körs i CI-jobbet `databas` (.github/workflows/verify.yml), samma form som
test_kb_forslag_atomisk.py. Vägrar allt annat än en lokal databas utan
spegelmarkör. Kunden är syntetisk och raderas efteråt.
"""

from __future__ import annotations

import asyncio
import functools
import os
import uuid
from urllib.parse import urlsplit

import asyncpg
import pytest

from tests.sokfragor import HJALPFRAGOR, PUBLIKA_FRAGOR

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


async def _kund(agare: asyncpg.Connection) -> str:
    tid = uuid.uuid4()
    await agare.execute("insert into ss_tenants (id, slug, name) values ($1, $2, 'KB-sök')", tid, f"kbsok-{tid.hex[:12]}")
    return str(tid)


async def _stada(agare: asyncpg.Connection, tid: str) -> None:
    await agare.execute("delete from ss_knowledge_base where tenant_id = $1", tid)
    await agare.execute("delete from ss_tenants where id = $1::uuid", tid)


@pytest.mark.anyio
async def test_kundernas_fragor_hittar_ratt_artikel_i_svensk_fulltext():
    from app.agent.support_agent import _sok_kb
    from app.storage.postgres import PostgresStorage
    from app.tenants import egen_kb, snajp_hjalp, snajp_kb

    agare = await _agare()
    hjalp, publik = await _kund(agare), await _kund(agare)
    pool = await asyncpg.create_pool(APP_DSN, min_size=1, max_size=2)
    try:
        lager = PostgresStorage(pool)
        utfall = await egen_kb.synka(lager, hjalp, snajp_hjalp.artiklar_for())
        assert utfall == {"tillagda": len(snajp_hjalp.KB_ARTICLES), "bytta": 0, "borttagna": 0}
        await egen_kb.synka(lager, publik, snajp_kb.KB_ARTICLES)

        missar: list[str] = []
        for sida, fraga, vantad in HJALPFRAGOR:
            yta, sidnamn = snajp_hjalp.plats(sida)
            assert yta, f"sidan {sida} hör inte till något gränssnitt"
            # Sökfrågan som agenten bygger den (support_agent.py): frågan, och sidans namn när det pekar ut ett ämne.
            ordet = snajp_hjalp.sokord(sidnamn)
            sokfraga = f"{fraga} {ordet}" if ordet and ordet.casefold() not in fraga.casefold() else fraga
            traffar = await _sok_kb(lager, hjalp, sokfraga, urval=functools.partial(snajp_hjalp.for_ytan, yta=yta))
            rubriker = [t["title"] for t in traffar]
            andra = snajp_hjalp.KLASSISK if yta == snajp_hjalp.CRM else snajp_hjalp.CRM
            assert not [r for r in rubriker if snajp_hjalp.YTA_PER_RUBRIK.get(r.strip().lower()) == andra], (
                f"{fraga!r} från {sida} fick det andra gränssnittets artikel: {rubriker}"
            )
            assert len(rubriker) <= 3
            if vantad not in rubriker:
                missar.append(f"{sida} {fraga!r}: väntade {vantad!r}, fick {rubriker}")
        for fraga, vantad in PUBLIKA_FRAGOR:
            rubriker = [t["title"] for t in await _sok_kb(lager, publik, fraga)]
            if vantad not in rubriker:
                missar.append(f"snajp.se {fraga!r}: väntade {vantad!r}, fick {rubriker}")
        assert not missar, "En artikel saknar orden kunden använder. Rätta artikeln, inte frågan:\n" + "\n".join(missar)
    finally:
        await pool.close()
        await _stada(agare, hjalp)
        await _stada(agare, publik)
        await agare.close()


@pytest.mark.anyio
async def test_tva_samtidiga_synkar_lamnar_en_rad_per_rubrik():
    """Api-tjänsten startar flera processer som synkar samtidigt (egen_kb.synka_vid_uppstart)."""
    from app.storage.postgres import PostgresStorage
    from app.tenants import egen_kb, snajp_hjalp

    agare = await _agare()
    tid = await _kund(agare)
    pooler = [await asyncpg.create_pool(APP_DSN, min_size=1, max_size=1) for _ in range(2)]
    try:
        lager = [PostgresStorage(p) for p in pooler]
        artiklar = snajp_hjalp.artiklar_for()
        # En tom bas: båda processerna vill lägga in allt.
        await asyncio.gather(*(egen_kb.synka(l, tid, artiklar) for l in lager))
        rubriker = [r["title"] for r in await agare.fetch("select title from ss_knowledge_base where tenant_id = $1", tid)]
        assert sorted(rubriker) == sorted(a["title"] for a in artiklar), "en rubrik står två gånger eller saknas"

        # En ändrad artikel och en förlegad rubrik: båda processerna ser dem, och utfallet är en rad.
        await agare.execute(
            "update ss_knowledge_base set content = 'Gammal text.' where tenant_id = $1 and title = 'Så kör du Iris'", tid
        )
        await agare.execute(
            "insert into ss_knowledge_base (tenant_id, title, content, category) values ($1, 'Gamla menyn', 'Fanns förr.', 'ovrigt')",
            tid,
        )
        await asyncio.gather(*(egen_kb.synka(l, tid, artiklar, forlegade=("Gamla menyn",)) for l in lager))
        rader = await agare.fetch("select title, content from ss_knowledge_base where tenant_id = $1", tid)
        rubriker = [r["title"] for r in rader]
        assert sorted(rubriker) == sorted(a["title"] for a in artiklar)
        assert next(r["content"] for r in rader if r["title"] == "Så kör du Iris") != "Gammal text."
        # Och en tredje körning ändrar ingenting.
        assert await egen_kb.synka(lager[0], tid, artiklar) == {"tillagda": 0, "bytta": 0, "borttagna": 0}
    finally:
        for p in pooler:
            await p.close()
        await _stada(agare, tid)
        await agare.close()
