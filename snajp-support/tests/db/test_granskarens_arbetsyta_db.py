"""Mot en riktig Postgres, som approllen snajp_app: granskarens arbetsyta (K2,
`hamta_granskarens_arbetsyta`), som webbens layout ritar kundens sidor med.

* Ärendets arbetsyta läses oskopat (workspace-RLS, policyn i 064) och bara när den hör
  till sessionens kund. En arbetsyta hos en annan kund ger None, också med rätt id.
* Bara namnet, produkterna och tilläggen lämnar lagret.
* Läsningen går under granskarens lås: anslutningen är skrivskyddad, och läsningen
  fungerar ändå.
* Postgres och minnet svarar lika på samma följd av anrop.

Vägrar allt annat än en lokal databas utan spegelmarkör. Allt är påhittat och raderas
efteråt av ägarrollen.
"""

from __future__ import annotations

import os
import uuid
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


async def _foljd(lager, *, kund: str, annan: str, yta: str, annans_yta: str) -> list:
    return [
        await lager.hamta_granskarens_arbetsyta(tenant_id=kund, kund_workspace_id=yta),
        # Rätt id, fel kund, och tvärtom.
        await lager.hamta_granskarens_arbetsyta(tenant_id=annan, kund_workspace_id=yta),
        await lager.hamta_granskarens_arbetsyta(tenant_id=kund, kund_workspace_id=annans_yta),
        await lager.hamta_granskarens_arbetsyta(tenant_id=kund, kund_workspace_id=str(uuid.uuid4())),
        await lager.hamta_granskarens_arbetsyta(tenant_id=kund, kund_workspace_id="inte-ett-id"),
        await lager.hamta_granskarens_arbetsyta(tenant_id="inte-ett-id", kund_workspace_id=yta),
    ]


@pytest.mark.anyio
async def test_arendets_arbetsyta_bara_hos_kunden_och_lagren_svarar_lika():
    from app.granskare import session as gs
    from app.storage.memory import MemoryStorage
    from app.storage.postgres import PostgresStorage

    agare = await _agare()
    kund, annan = uuid.uuid4(), uuid.uuid4()
    yta, annans_yta = uuid.uuid4(), uuid.uuid4()
    for tid in (kund, annan):
        await agare.execute("insert into ss_tenants (id, slug, name) values ($1, $2, 'Arbetsytetest')", tid, f"ga-{tid.hex[:12]}")
    await agare.execute(
        "insert into workspaces (id, name, ss_tenant_id, products, addons) values ($1, 'Granskyta', $2, $3, $4)",
        yta, kund, ["leads", "support"], ["crm"],
    )
    await agare.execute(
        "insert into workspaces (id, name, ss_tenant_id, products, addons) values ($1, 'Annans yta', $2, $3, $4)",
        annans_yta, annan, ["leads"], [],
    )
    pool = await asyncpg.create_pool(APP_DSN, min_size=1, max_size=1)
    try:
        lager = PostgresStorage(pool)
        pg = await _foljd(lager, kund=str(kund), annan=str(annan), yta=str(yta), annans_yta=str(annans_yta))
        assert pg[0] == {"name": "Granskyta", "products": ["leads", "support"], "addons": ["crm"]}
        assert pg[1:] == [None] * 5

        minne = MemoryStorage()
        for rad in (
            {"id": str(yta), "ss_tenant_id": str(kund), "name": "Granskyta", "products": ["leads", "support"], "addons": ["crm"]},
            {"id": str(annans_yta), "ss_tenant_id": str(annan), "name": "Annans yta", "products": ["leads"], "addons": []},
        ):
            minne._arbetsytor()[rad["id"]] = rad
        assert pg == await _foljd(minne, kund=str(kund), annan=str(annan), yta=str(yta), annans_yta=str(annans_yta))

        # Under granskarens lås (K1) är anslutningen skrivskyddad, och läsningen går ändå.
        token = gs.satt_endast_lasning(True)
        try:
            assert await gs.arbetsyta(lager, {"tenant_id": str(kund), "kund_workspace_id": str(yta)}) == {
                "namn": "Granskyta", "produkter": ["leads", "support"], "tillagg": ["crm"],
            }
        finally:
            gs.nolla_endast_lasning(token)
    finally:
        await pool.close()
        await agare.execute("delete from workspaces where id = any($1::uuid[])", [yta, annans_yta])
        await agare.execute("delete from ss_tenants where id = any($1::uuid[])", [kund, annan])
        await agare.close()
