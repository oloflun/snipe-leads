"""Mot en riktig Postgres: sökträffen på evalsvitens frågor, med chattens
gamla och nya antal träffar per sökfråga (del 2, 2026-12-03).

Del 2 (docs/PLAN-CHATT-SVAR-2026-12-03.md) höjde träffarna per sökfråga från
3 till 5. Testet läser in ögonblicksbilden av Livrustnings kunskapsbas
(evals/kb/livrustning.json) och söker på varje besvarbart falls fråga, som
den står, med båda antalen. Ett fall räknas som träff när det sökningen
hämtade bär allt fallet kräver (samma regel som evals/bedomning.soktraff).

Det mäter bara ordsökningen: CI har inga embeddings, och triagens
omformulering och delfrågor kräver en modell. Utfallet skrivs ut och står i
PR:en; testet fäller om det nya antalet tappar en träff det gamla hade.

Körs i CI-jobbet `databas` (.github/workflows/verify.yml). Vägrar allt annat än
en lokal databas utan spegelmarkör. Kunden är syntetisk och raderas efteråt.
"""

from __future__ import annotations

import json
import os
import re
import uuid
from pathlib import Path
from urllib.parse import urlsplit

import asyncpg
import pytest

DSN = os.environ.get("GALLRING_TEST_DSN", "")
APP_DSN = os.environ.get("GALLRING_TEST_APP_DSN", "")
_LOKALA = {"localhost", "127.0.0.1", "::1"}
EVALS = Path(__file__).resolve().parents[2] / "evals"

pytestmark = pytest.mark.skipif(
    not (DSN and APP_DSN),
    reason="Kräver GALLRING_TEST_DSN och GALLRING_TEST_APP_DSN mot en tom testdatabas.",
)


@pytest.fixture
def anyio_backend():
    return "asyncio"


def _bar(grupper: list[list[str]], text: str) -> bool:
    return all(any(re.search(m, text, re.I | re.S) for m in grupp) for grupp in grupper)


@pytest.mark.anyio
async def test_fler_traffar_per_sokfraga_tappar_ingen_traff_och_redovisar_andelen():
    from app.agent.support_agent import KB_TRAFFAR_PER_FRAGA
    from app.storage.postgres import PostgresStorage

    kb = json.loads((EVALS / "kb" / "livrustning.json").read_text(encoding="utf-8"))
    fall = [
        f
        for f in json.loads((EVALS / "support_livrustning.json").read_text(encoding="utf-8"))["fall"]
        if f.get("utfall") == "svar" and f.get("ska_innehalla") and f["typ"] in ("fakta", "forklara", "flera")
    ]
    # 29 besvarbara fall 2026-12-03 (21 fakta, 5 forklara, 3 flera). Golvet
    # fångar en svit som tyst krympt, inte ett exakt antal.
    assert len(fall) >= 25

    assert urlsplit(DSN).hostname in _LOKALA, "Testet körs bara mot en lokal databas."
    agare = await asyncpg.connect(DSN)
    assert not await agare.fetchval("select to_regclass('public.mirror_meta') is not null")
    tid = uuid.uuid4()
    await agare.execute(
        "insert into ss_tenants (id, slug, name) values ($1, $2, 'Sokträff-test')", tid, f"st-{tid.hex[:12]}"
    )
    pool = await asyncpg.create_pool(APP_DSN, min_size=1, max_size=2)
    try:
        lager = PostgresStorage(pool)
        for artikel in kb:
            await lager.add_kb_article(
                str(tid), title=artikel["title"], content=artikel["content"], category="ovrigt"
            )

        rader: list[tuple[str, str, bool, bool]] = []
        for f in fall:
            traff = {}
            for antal in (3, KB_TRAFFAR_PER_FRAGA):
                hamtat = await lager.search_kb(str(tid), f["fraga"], embedding=None, limit=antal)
                text = "\n".join(f"{a['title']}\n{a['content']}" for a in hamtat)
                traff[antal] = _bar(f["ska_innehalla"], text)
            rader.append((f["id"], f["typ"], traff[3], traff[KB_TRAFFAR_PER_FRAGA]))

        fore = sum(r[2] for r in rader)
        efter = sum(r[3] for r in rader)
        print(f"\nSökträff, ordsökning, {len(rader)} besvarbara fall:")
        print(f"  3 per sökfråga: {fore}/{len(rader)}")
        print(f"  {KB_TRAFFAR_PER_FRAGA} per sökfråga: {efter}/{len(rader)}")
        for typ in ("fakta", "forklara", "flera"):
            urval = [r for r in rader if r[1] == typ]
            print(f"  {typ}: {sum(r[2] for r in urval)} -> {sum(r[3] for r in urval)} av {len(urval)}")
        for id_, _, gammal, ny in rader:
            if gammal != ny or not ny:
                print(f"  {id_}: {'träff' if gammal else 'miss'} -> {'träff' if ny else 'miss'}")

        tappade = [r[0] for r in rader if r[2] and not r[3]]
        assert not tappade, f"fler träffar tappade en träff: {tappade}"
        assert efter >= fore
    finally:
        await pool.close()
        await agare.execute("delete from ss_knowledge_base where tenant_id = $1", tid)
        await agare.execute("delete from ss_tenants where id = $1", tid)
        await agare.close()
