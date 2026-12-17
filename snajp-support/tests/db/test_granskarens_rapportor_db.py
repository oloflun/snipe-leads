"""Mot en riktig Postgres, som approllen snajp_app: ärendets rapportör för granskarens
omfång (resten av K2, `hamta_granskarens_rapportor`, migration 217).

* Rollen och insynen läses ur profiles och medlemsinsyn för ärendets rapportör i ärendets
  arbetsyta, och bara när arbetsytan hör till kunden. En rapportör i en annan arbetsyta,
  eller en arbetsyta hos en annan kund, ger ingen roll.
* Kundbesöket står i raden. Ett okänt ärende och ett id i fel form ger None.
* snajp_app får ingen rätt på medlemsinsyn: bara funktionen, och den svarar inte alls
  under en tenant-kontext.
* Läsningen går under granskarens lås (skrivskyddad anslutning).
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


def _falt(slug: str, arbetsyta: str, rapportor: str, besok: bool = False) -> dict:
    return {
        "rapportor_user_id": rapportor, "rapportor_namn": "Test Testsson", "kund_workspace_id": arbetsyta,
        "kund_tenant_slug": slug, "vy": "leads", "roll": "saljare", "besok_av_admin": besok, "sida": "/leads",
        "gjorde": "Öppnade listan", "hande": "Den var tom", "vantade": "Mina leads", "bild": None,
    }


async def _foljd(lager, *, kund: str, annan: str, arenden: dict[str, str]) -> list:
    return [
        await lager.hamta_granskarens_rapportor(arende_id=arenden["saljare"], tenant_id=kund),
        await lager.hamta_granskarens_rapportor(arende_id=arenden["agare"], tenant_id=kund),
        await lager.hamta_granskarens_rapportor(arende_id=arenden["besok"], tenant_id=kund),
        await lager.hamta_granskarens_rapportor(arende_id=arenden["utanfor"], tenant_id=kund),
        # Rätt ärende, fel kund: arbetsytan hör inte till den.
        await lager.hamta_granskarens_rapportor(arende_id=arenden["saljare"], tenant_id=annan),
        await lager.hamta_granskarens_rapportor(arende_id=str(uuid.uuid4()), tenant_id=kund),
        await lager.hamta_granskarens_rapportor(arende_id="inte-ett-id", tenant_id=kund),
        await lager.hamta_granskarens_rapportor(arende_id=arenden["saljare"], tenant_id="inte-ett-id"),
    ]


@pytest.mark.anyio
async def test_rapportorens_roll_och_insyn_bara_i_arendets_arbetsyta_och_lagren_svarar_lika():
    from app.granskare import session as gs
    from app.storage.memory import MemoryStorage
    from app.storage.postgres import PostgresStorage

    agare = await _agare()
    kund, annan = uuid.uuid4(), uuid.uuid4()
    yta, annans_yta = uuid.uuid4(), uuid.uuid4()
    saljare, chef, utanfor = uuid.uuid4(), uuid.uuid4(), uuid.uuid4()
    produkt = uuid.uuid4()
    slug = f"gr-{kund.hex[:12]}"
    egna_ytor: list[uuid.UUID] = []
    arende_ider: list[str] = []
    pool = None
    try:
        for tid, s in ((kund, slug), (annan, f"gr-{annan.hex[:12]}")):
            await agare.execute("insert into ss_tenants (id, slug, name) values ($1, $2, 'Rapportörtest')", tid, s)
        for wid, tid in ((yta, kund), (annans_yta, annan)):
            await agare.execute("insert into workspaces (id, name, ss_tenant_id) values ($1, 'Yta', $2)", wid, tid)
        # Kontot skapar en egen arbetsyta och profil (on_auth_user_created); profilen flyttas sedan.
        for uid, roll, till in ((saljare, "saljare", yta), (chef, "owner", yta), (utanfor, "owner", annans_yta)):
            await agare.execute(
                "insert into auth.users (id, email, raw_user_meta_data) values ($1, $2, jsonb_build_object('full_name', 'Kim Exempel'))",
                uid, f"kim-{uid.hex[:8]}@exempelbolaget.test",
            )
            egen = await agare.fetchval("select workspace_id from public.profiles where id = $1", uid)
            if egen is not None:
                egna_ytor.append(egen)
            await agare.execute("update public.profiles set workspace_id = $1, role = $3 where id = $2", till, uid, roll)
        await agare.execute(
            "insert into public.medlemsinsyn (workspace_id, anvandare, produkter, bara_tilldelade, far_kora_iris) "
            "values ($1, $2, $3, true, false)",
            yta, saljare, [produkt],
        )

        pool = await asyncpg.create_pool(APP_DSN, min_size=1, max_size=1)
        lager = PostgresStorage(pool)
        arenden = {
            "saljare": (await lager.skapa_plattformsarende(_falt(slug, str(yta), str(saljare))))["id"],
            "agare": (await lager.skapa_plattformsarende(_falt(slug, str(yta), str(chef))))["id"],
            "besok": (await lager.skapa_plattformsarende(_falt(slug, str(yta), str(chef), besok=True)))["id"],
            # Rapportören står i en annan kunds arbetsyta, inte i ärendets.
            "utanfor": (await lager.skapa_plattformsarende(_falt(slug, str(yta), str(utanfor))))["id"],
        }
        arende_ider.extend(arenden.values())

        pg = await _foljd(lager, kund=str(kund), annan=str(annan), arenden=arenden)
        assert pg[0] == {
            "anvandare": str(saljare), "besok_av_admin": False, "roll": "saljare",
            "insyn": {"produkter": [str(produkt)], "bara_tilldelade": True, "far_kora_iris": False},
        }
        assert pg[1] == {"anvandare": str(chef), "besok_av_admin": False, "roll": "owner", "insyn": None}
        assert pg[2] == {"anvandare": str(chef), "besok_av_admin": True, "roll": "owner", "insyn": None}
        assert pg[3] == {"anvandare": str(utanfor), "besok_av_admin": False, "roll": None, "insyn": None}
        assert pg[4] == {"anvandare": str(saljare), "besok_av_admin": False, "roll": None, "insyn": None}
        assert pg[5:] == [None, None, None]

        # Minnet med samma rader svarar lika.
        minne = MemoryStorage()
        for wid, tid in ((yta, kund), (annans_yta, annan)):
            minne._arbetsytor()[str(wid)] = {"id": str(wid), "ss_tenant_id": str(tid), "name": "Yta"}
        for uid, roll, till in ((saljare, "saljare", yta), (chef, "owner", yta), (utanfor, "owner", annans_yta)):
            minne._profiler()[str(uid)] = {"workspace_id": str(till), "role": roll}
        minne._medlemsinsyn()[(str(yta), str(saljare))] = {
            "produkter": [str(produkt)], "bara_tilldelade": True, "far_kora_iris": False,
        }
        m_arenden = {}
        for namn, rapp, besok in (("saljare", saljare, False), ("agare", chef, False), ("besok", chef, True),
                                  ("utanfor", utanfor, False)):
            m_arenden[namn] = (await minne.skapa_plattformsarende(_falt(slug, str(yta), str(rapp), besok)))["id"]
        assert pg == await _foljd(minne, kund=str(kund), annan=str(annan), arenden=m_arenden)

        # Under granskarens lås är anslutningen skrivskyddad, och läsningen går ändå.
        token = gs.satt_endast_lasning(True)
        try:
            rapportor = await gs.rapportoren(lager, {"arende_id": arenden["saljare"], "tenant_id": str(kund)})
            assert rapportor is not None
            assert (rapportor.roll, rapportor.omfang.produkter, rapportor.omfang.bara_tilldelade) == (
                "saljare", frozenset({str(produkt)}), True,
            )
            assert await gs.rapportoren(lager, {"arende_id": arenden["besok"], "tenant_id": str(kund)}) is None
        finally:
            gs.nolla_endast_lasning(token)

        # snajp_app når inte medlemsinsyn själv, och funktionen svarar inte under en kunds kontext.
        async with pool.acquire() as conn:
            with pytest.raises(asyncpg.InsufficientPrivilegeError):
                await conn.fetch("select * from public.medlemsinsyn")
            async with conn.transaction():
                await conn.execute("select set_config('app.tenant_id', $1, true)", str(kund))
                assert await conn.fetch(
                    "select * from public.granskarens_rapportor($1, $2)", uuid.UUID(arenden["saljare"]), kund
                ) == []
    finally:
        if pool is not None:
            await pool.close()
        await agare.execute("delete from plattformsarenden where id = any($1::uuid[])", arende_ider)
        await agare.execute("delete from public.medlemsinsyn where anvandare = any($1::uuid[])", [saljare, chef, utanfor])
        await agare.execute("delete from public.profiles where id = any($1::uuid[])", [saljare, chef, utanfor])
        await agare.execute("delete from auth.users where id = any($1::uuid[])", [saljare, chef, utanfor])
        await agare.execute("delete from workspaces where id = any($1::uuid[])", [yta, annans_yta, *egna_ytor])
        await agare.execute("delete from ss_tenants where id = any($1::uuid[])", [kund, annan])
        await agare.close()
