"""Mot en riktig Postgres, som approllen snajp_app: avsändarna, mejlvalet och
svarskoden (migration 186, planen P2 Avsändare och svar).

* Radspärren: en kund ser, ändrar och raderar bara sina egna avsändare.
* Högst en standard per kund, och en Snajp-adress hör till exakt en kund.
* Svarskoden pekar ut trådens kund genom funktionen `ss_svarskod_trad`, och
  bara den: en kund kan inte ge en annan kunds tråd en kod, och en okänd kod
  ger ingenting.
* Taket för Snajp-adresser räknas över kunderna men lämnar bara ett antal.
* Postgres och minnet svarar lika på samma följd av anrop.

Körs i CI-jobbet `databas` (.github/workflows/verify.yml), samma form som
test_autopilot_liggare_db.py. Vägrar allt annat än en lokal databas utan
spegelmarkör. Allt är påhittat och raderas efteråt av ägarrollen.
"""

from __future__ import annotations

import os
import uuid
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


async def _stada(agare: asyncpg.Connection, kunder: list[uuid.UUID]) -> None:
    await agare.execute("delete from outreach_messages where tenant_id = any($1::uuid[])", kunder)
    await agare.execute("delete from outreach_threads where tenant_id = any($1::uuid[])", kunder)
    await agare.execute("delete from prospects where tenant_id = any($1::uuid[])", kunder)
    await agare.execute("delete from ss_avsandare where tenant_id = any($1::uuid[])", kunder)
    await agare.execute("delete from ss_tenants where id = any($1::uuid[])", kunder)


async def _trad(agare: asyncpg.Connection, kund: uuid.UUID) -> str:
    prospekt = await agare.fetchval(
        "insert into prospects (tenant_id, company_name, contact_email) values ($1, 'Exempelbolaget AB', $2) returning id",
        kund, f"vd@{kund.hex[:10]}.test",
    )
    return str(await agare.fetchval(
        "insert into outreach_threads (tenant_id, prospect_id) values ($1, $2) returning id", kund, prospekt
    ))


async def _foljd(lager, a: str, b: str, ta: str, tb: str, doman: str) -> list:
    """Samma anrop mot båda lagren. Id:n och koder byts mot sant/falskt."""
    logg: list = []
    ett = await lager.spara_avsandare(a, {"adress": f"Ett@{doman}", "slag": "snajp", "namn": " Exempel  AB "})
    logg.append((ett["adress"], ett["namn"], ett["slag"], ett["svarslage"], ett["standard"]))
    tva = await lager.spara_avsandare(a, {"adress": "tva@egen.test", "slag": "egen"})
    igen = await lager.spara_avsandare(a, {"adress": f"ett@{doman}", "namn": "Exempel"})
    logg.append((igen["id"] == ett["id"], igen["namn"], igen["slag"]))
    logg.append(await lager.satt_standardavsandare(a, ett["id"]))
    logg.append(await lager.satt_standardavsandare(a, tva["id"]))
    logg.append([(r["adress"], r["standard"]) for r in await lager.list_avsandare(a)])
    # Kund B når ingenting av A:s.
    logg.append(await lager.list_avsandare(b))
    logg.append(await lager.satt_standardavsandare(b, ett["id"]))
    logg.append(await lager.andra_avsandare(b, ett["id"], {"namn": "x"}))
    logg.append(await lager.ta_bort_avsandare(b, ett["id"]))
    logg.append(await lager.satt_standardavsandare(a, "inte-ett-id"))
    # En Snajp-adress hör till en kund.
    try:
        await lager.spara_avsandare(b, {"adress": f"ett@{doman}", "slag": "snajp"})
        logg.append("släpptes")
    except ValueError:
        logg.append("upptagen")
    kund = await lager.kund_for_snajpadress(f"ETT@{doman}")
    logg.append((kund or {}).get("tenant_id") == a)
    logg.append(await lager.kund_for_snajpadress(f"okand@{doman}"))
    andrad = await lager.andra_avsandare(a, ett["id"], {"svarslage": "via_snajp", "vidare_till": "Svar@Egen.test"})
    logg.append((andrad["svarslage"], andrad["vidare_till"]))
    for fel in ({"adress": "ingen adress", "slag": "egen"}, {"adress": "x@y.test", "slag": "annat"},
                {"adress": "x\x00@y.test", "slag": "egen"}):
        try:
            await lager.spara_avsandare(a, fel)
            logg.append("släpptes")
        except ValueError:
            logg.append("vägrat")
    # Mejlvalet.
    await lager.satt_mejlval(a, "snajp_adress")
    logg.append(((await lager.get_tenant(a)).get("mejlval"), (await lager.get_tenant(b)).get("mejlval")))
    # Svarskoden.
    ka, kb = await lager.sakra_svarskod(a, ta), await lager.sakra_svarskod(b, tb)
    logg.append(ka != kb and await lager.sakra_svarskod(a, ta) == ka)
    logg.append(await lager.trad_for_svarskod(ka) == {"tenant_id": a, "thread_id": ta})
    logg.append(await lager.trad_for_svarskod(kb) == {"tenant_id": b, "thread_id": tb})
    logg.append(await lager.sakra_svarskod(b, ta))
    logg.append(await lager.sakra_svarskod(a, "inte-ett-id"))
    logg.append(await lager.trad_for_svarskod("a" * 16))
    logg.append(await lager.trad_for_svarskod("' or 1=1 --"))
    # Skickat bär avsändaren, och taket räknar över kunderna.
    nu = datetime.now(timezone.utc)
    for kund_id, trad, fran in ((a, ta, f"ett@{doman}"), (b, tb, f"bolag-b@{doman}"), (b, tb, "b@egen.test")):
        koat = await lager.queue_outreach_message(
            kund_id, thread_id=trad, body="Hej.", subject="Fråga", humanizer_variant="snajp:humanizer-svenska",
            scheduled_at=nu,
        )
        await lager.mark_outreach_message_sent(
            kund_id, koat["message"]["id"], nu,
            avsandare={"fran_adress": fran.upper(), "fran_namn": "Bolag", "svar_till": "svar@x.test", "leverantor_id": "re_1"},
        )
        m = [x for x in await lager.list_outreach_messages(kund_id, trad) if x["id"] == koat["message"]["id"]][0]
        logg.append((m["fran_adress"], m["fran_namn"], m["svar_till"], m["leverantor_id"]))
    logg.append(await lager.snajpadress_skickade(doman, nu - timedelta(hours=1)))
    logg.append(await lager.snajpadress_skickade(doman, nu + timedelta(hours=1)))
    logg.append(await lager.ta_bort_avsandare(a, tva["id"]))
    logg.append([r["adress"] for r in await lager.list_avsandare(a)])
    return logg


@pytest.mark.anyio
async def test_avsandarna_ar_kundens_egna_och_lagren_svarar_lika():
    from app.storage.memory import MemoryStorage
    from app.storage.postgres import PostgresStorage

    agare = await _agare()
    a, b = uuid.uuid4(), uuid.uuid4()
    for tid in (a, b):
        await agare.execute(
            "insert into ss_tenants (id, slug, name) values ($1, $2, 'Avsändartest')", tid, f"avs-{tid.hex[:12]}"
        )
    ta, tb = await _trad(agare, a), await _trad(agare, b)
    pool = await asyncpg.create_pool(APP_DSN, min_size=1, max_size=2)
    try:
        pg = await _foljd(PostgresStorage(pool), str(a), str(b), ta, tb, f"{a.hex[:8]}.test")

        minne = MemoryStorage()
        ma, mb = str(uuid.uuid4()), str(uuid.uuid4())
        for tid in (ma, mb):
            # mejlval uttryckligen: tests/conftest.py ger annars minnets kunder
            # ett gjort val (snajp_adress), och Postgres-kunderna har inget.
            minne.tenants[tid] = {
                "id": tid, "slug": f"avs-{tid[:8]}", "name": "Avsändartest", "active": True, "mejlval": None,
            }
        tradar = []
        for tid in (ma, mb):
            p = await minne.create_prospect(tid, company_name="Exempelbolaget AB", contact_email=f"vd@{tid[:8]}.test")
            tradar.append((await minne.ensure_outreach_thread(tid, prospect_id=p["id"]))["id"])
        i_minnet = await _foljd(minne, ma, mb, tradar[0], tradar[1], f"{a.hex[:8]}.test")
        assert pg == i_minnet

        # Radspärren själv, utan lagrets hjälp: approllen med kund B:s skop ser inget av A:s.
        async with pool.acquire() as conn:
            async with conn.transaction():
                await conn.fetchval("select set_config('app.tenant_id', $1, true)", str(b))
                assert await conn.fetchval("select count(*) from ss_avsandare where tenant_id = $1", a) == 0
            # Utan skop alls syns ingenting, och funktionerna lämnar bara det koden pekar ut.
            assert await conn.fetchval("select count(*) from ss_avsandare") == 0
            assert await conn.fetchval("select count(*) from ss_svarskod_trad('aaaaaaaaaaaaaaaa')") == 0
    finally:
        await pool.close()
        await _stada(agare, [a, b])
        await agare.close()


@pytest.mark.anyio
async def test_vidaresandningens_underlag_i_postgres():
    """Svarsmottagningen skickar mejl till en Snajp-adress vidare bara när
    avsändaren är en adress kunden har mejlat, och högst ett tak per dygn
    (orkestratörens beslut 2026-12-05). Båda uppslagen är kundens egna."""
    from app.storage.postgres import PostgresStorage

    agare = await _agare()
    a, b = uuid.uuid4(), uuid.uuid4()
    for tid in (a, b):
        await agare.execute(
            "insert into ss_tenants (id, slug, name) values ($1, $2, 'Avsändartest')", tid, f"avs-{tid.hex[:12]}"
        )
    await _trad(agare, a)
    pool = await asyncpg.create_pool(APP_DSN, min_size=1, max_size=2)
    try:
        pg = PostgresStorage(pool)
        assert await pg.kund_har_mejlat(str(a), f"VD@{a.hex[:10]}.test") is True
        assert await pg.kund_har_mejlat(str(b), f"vd@{a.hex[:10]}.test") is False
        assert await pg.kund_har_mejlat(str(a), "okand@annan.test") is False
        assert await pg.kund_har_mejlat(str(a), "x\x00@annan.test") is False
        nu = datetime.now(timezone.utc)
        await pg.log_platform_event(level="info", source="svarsmottagning_vidare", message="vidare", tenant_id=str(a))
        assert await pg.vidarebefordringar_sedan(str(a), nu - timedelta(minutes=5)) == 1
        assert await pg.vidarebefordringar_sedan(str(a), nu + timedelta(minutes=5)) == 0
        assert await pg.vidarebefordringar_sedan(str(b), nu - timedelta(minutes=5)) == 0
    finally:
        await pool.close()
        await agare.execute("delete from platform_events where tenant_id = any($1::uuid[])", [a, b])
        await _stada(agare, [a, b])
        await agare.close()


@pytest.mark.anyio
async def test_studsen_i_inkorgen_hittar_utskicket_i_postgres():
    """En leveransrapport i kundens inkorg knyts till utskicket som gick från
    inkorgens adress till trådens mottagare (email_pipeline/studs.py). Ett
    utskick vars leverantor_id är originalets Message-ID går före det senaste;
    utan träff tas det senaste, aldrig ett från en annan adress, en annan kund
    eller utanför fönstret."""
    from app.storage.postgres import PostgresStorage

    agare = await _agare()
    a, b = uuid.uuid4(), uuid.uuid4()
    for tid in (a, b):
        await agare.execute(
            "insert into ss_tenants (id, slug, name) values ($1, $2, 'Studstest')", tid, f"studs-{tid.hex[:12]}"
        )
    ta, tb = await _trad(agare, a), await _trad(agare, b)
    lead_a, lead_b = f"vd@{a.hex[:10]}.test", f"vd@{b.hex[:10]}.test"
    inkorg = f"anna@{a.hex[:8]}.test"
    pool = await asyncpg.create_pool(APP_DSN, min_size=1, max_size=2)
    try:
        pg = PostgresStorage(pool)
        nu = datetime.now(timezone.utc)

        async def skickat(kund, trad, *, fran, lev, dagar):
            koat = await pg.queue_outreach_message(
                str(kund), thread_id=trad, body="Hej.", subject="Fråga",
                humanizer_variant="snajp:humanizer-svenska", scheduled_at=nu,
            )
            await pg.mark_outreach_message_sent(
                str(kund), koat["message"]["id"], nu - timedelta(days=dagar),
                avsandare={"fran_adress": fran, "fran_namn": "Anna", "svar_till": None, "leverantor_id": lev},
            )
            return koat["message"]["id"]

        forsta = await skickat(a, ta, fran=inkorg.upper(), lev="<ett@x.test>", dagar=5)
        senaste = await skickat(a, ta, fran=inkorg, lev="18c1f0b", dagar=1)
        await skickat(a, ta, fran=f"bolag@via.{a.hex[:6]}.test", lev="re_1", dagar=0)
        await skickat(b, tb, fran=inkorg, lev="<ett@x.test>", dagar=1)

        async def uppslag(kund, mottagare, original_id, dagar=30):
            return await pg.utskick_for_studs(
                str(kund), fran_adress=inkorg, mottagare=mottagare, original_id=original_id, dagar=dagar
            )

        assert await uppslag(a, lead_a.upper(), "<ett@x.test>") == forsta
        assert await uppslag(a, lead_a, "<CAx@mail.gmail.com>") == senaste
        assert await uppslag(a, lead_a, None) == senaste
        assert await uppslag(a, "okand@annan.test", None) is None
        assert await uppslag(a, lead_b, "<ett@x.test>") is None
        assert await uppslag(a, lead_a, None, dagar=0) is None

        await pg.markera_leverans(str(a), senaste, utfall="studs", at=nu)
        assert await pg.leveransutfall(str(a)) == {"skickade": 3, "studsade": 1, "klagomal": 0}
    finally:
        await pool.close()
        await _stada(agare, [a, b])
        await agare.close()
