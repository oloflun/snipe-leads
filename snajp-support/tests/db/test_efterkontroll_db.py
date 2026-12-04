"""Mot en riktig Postgres, som approllen snajp_app: efterkontrollens lagring
(P8, migration 190).

Minnet släpper igenom det Postgres vägrar: NUL-tecken i text och jsonb, ett id
i fel form, en kolumn som inte finns. Testet prövar `spara_kontaktspar`,
`efterkontroll_urval` och `efterkontroll_antal_sedan` mot samma förväntan som
tests/leads/test_efterkontroll_lagring.py, och att en annan kunds rader aldrig
nås.

Körs i CI-jobbet `databas` (.github/workflows/verify.yml). Vägrar allt annat än
en lokal databas utan spegelmarkör. Kunderna är syntetiska och raderas efteråt.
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

SPAR = {
    "v": 1, "nar": "efter_korning", "utfall": "mejl", "webbplats": "https://alfa.se",
    "steg": [{"steg": "sajt", "provat": [{"url": "https://alfa.se", "via": "direkt"}], "traff": "info@alfa.se"}],
    "kostnad": {"sokningar": 1, "js_sidor": 0}, "stangt": [], "ofullstandig": False,
}


@pytest.fixture
def anyio_backend():
    return "asyncio"


async def _agare() -> asyncpg.Connection:
    assert urlsplit(DSN).hostname in _LOKALA, "Testet körs bara mot en lokal databas."
    conn = await asyncpg.connect(DSN)
    assert not await conn.fetchval("select to_regclass('public.mirror_meta') is not null")
    return conn


async def _ny_kund(agare: asyncpg.Connection) -> str:
    tid = uuid.uuid4()
    await agare.execute(
        "insert into ss_tenants (id, slug, name) values ($1, $2, 'Efterkontroll-test')", tid, f"ek-{tid.hex[:12]}"
    )
    return str(tid)


async def _stada(agare: asyncpg.Connection, tid: str) -> None:
    for tabell in ("lead_list_items", "lead_lists", "prospects"):
        await agare.execute(f"delete from {tabell} where tenant_id = $1", tid)
    await agare.execute("delete from ss_tenants where id = $1::uuid", tid)


@pytest.mark.anyio
async def test_sparet_urvalet_och_dagstaket_mot_postgres():
    from app.storage.postgres import PostgresStorage

    agare = await _agare()
    tid, annan = await _ny_kund(agare), await _ny_kund(agare)
    pool = await asyncpg.create_pool(APP_DSN, min_size=1, max_size=2)
    try:
        lager = PostgresStorage(pool)
        ring = await lager.create_prospect(
            tid, company_name="Alfa Bygg AB", origin="ring",
            profil={"orgnr": "556000-0001", "contact_phone": "031-12 34 56"},
        )
        aldrig = await lager.create_prospect(
            tid, company_name="Beta Bygg AB", origin="ring", profil={"orgnr": "556000-0002"}
        )
        framling = await lager.create_prospect(
            annan, company_name="Gamma AB", origin="ring", profil={"orgnr": "556000-0003"}
        )

        # NUL i spåret och i ett fält: Postgres vägrar det, lagringen tvättar.
        smutsigt = {**SPAR, "steg": [{"steg": "sajt", "provat": [{"url": "https://alfa.se/\x00x"}], "traff": None}]}
        await lager.spara_kontaktspar(
            tid, prospect_id=ring["id"], spar={**smutsigt, "nar": "dagligt", "stor": 2**70},
            falt={"website": "https://alfa.se", "contact_email": "info@alfa.se\x00", "contact_phone": ""},
        )
        rad = await lager.get_prospect(tid, ring["id"])
        assert rad["kontaktspar"]["steg"][0]["provat"][0]["url"] == "https://alfa.se/x"
        assert (rad["website"], rad["contact_email"], rad["contact_phone"]) == (
            "https://alfa.se", "info@alfa.se", "031-12 34 56"
        )
        assert rad["efterkontroll_at"] is not None

        # Ett id i fel form är en rad som inte finns.
        await lager.spara_kontaktspar(tid, prospect_id="inte-ett-uuid", spar=SPAR)
        # En annan kunds prospekt nås inte genom den här kundens id.
        await lager.spara_kontaktspar(tid, prospect_id=framling["id"], spar=SPAR)
        assert (await lager.get_prospect(annan, framling["id"])).get("kontaktspar") is None

        lista = await lager.create_lead_list(tid, titel="Ej kvalificerade, Iris", icp={}, antal=1)
        prov = await lager.create_lead_list(tid, titel="Ringlista, Iris", icp={}, antal=1, is_test=True)
        item = await lager.add_lead_list_item(
            tid, list_id=lista["id"], company_name="Delta AB", signal="listspar", kontaktspar=SPAR
        )
        assert item["kontaktspar"] == SPAR and item["efterkontroll_at"] is not None
        utan = await lager.add_lead_list_item(tid, list_id=lista["id"], company_name="Epsilon AB", signal="listspar")
        await lager.add_lead_list_item(tid, list_id=prov["id"], company_name="Prov AB", signal="ring")
        await lager.uppdatera_listrad(tid, item["id"], {"kontaktspar": {**SPAR, "utfall": "telefon"}})
        [forsta, _andra] = await lager.list_lead_list_items(tid, lista["id"])
        assert forsta["kontaktspar"]["utfall"] == "telefon"

        nu = datetime.now(timezone.utc)
        fonster = nu - timedelta(days=90)
        # Ingen periodisk omkontroll (INV-DATA-005): bara aldrig kontrollerade
        # rader, och rader vars spår ber om ett nytt försök.
        urval = await lager.efterkontroll_urval(tid, aldre_an=nu - timedelta(days=1), skapad_efter=fonster, limit=10)
        assert {(r["typ"], r["id"]) for r in urval} == {("prospekt", aldrig["id"]), ("listrad", utan["id"])}
        alla = await lager.efterkontroll_urval(tid, aldre_an=nu + timedelta(minutes=1), skapad_efter=fonster, limit=10)
        assert {r["id"] for r in alla} == {aldrig["id"], utan["id"]}
        assert await lager.efterkontroll_urval(tid, aldre_an=nu, skapad_efter=fonster, limit=0) == []
        assert await lager.efterkontroll_antal_sedan(tid, nu - timedelta(hours=1)) == 1
        assert await lager.efterkontroll_antal_sedan(annan, nu - timedelta(hours=1)) == 0

        # Ett nytt försök tas, men inte en tredje daglig skrivning.
        await lager.spara_kontaktspar(tid, prospect_id=ring["id"], spar={**SPAR, "omprova": True, "dagliga": 1})
        omprova = await lager.efterkontroll_urval(
            tid, aldre_an=nu + timedelta(minutes=1), skapad_efter=fonster, limit=10
        )
        assert ring["id"] in {r["id"] for r in omprova}
        await lager.spara_kontaktspar(tid, prospect_id=ring["id"], spar={**SPAR, "omprova": True, "dagliga": 2})
        tredje = await lager.efterkontroll_urval(
            tid, aldre_an=nu + timedelta(minutes=1), skapad_efter=fonster, limit=10
        )
        assert ring["id"] not in {r["id"] for r in tredje}
        # Utanför fönstret tas ingenting, och aldrig en enskild firma.
        assert await lager.efterkontroll_urval(
            tid, aldre_an=nu + timedelta(minutes=1), skapad_efter=nu + timedelta(minutes=1), limit=10
        ) == []
        enskild = await lager.create_prospect(
            tid, company_name="Annas Måleri", origin="ring", profil={"orgnr": "800312-1234"}
        )
        enskild_rad = await lager.add_lead_list_item(
            tid, list_id=lista["id"], company_name="Bertils Måleri", signal="listspar", signal_detalj="Enskild firma"
        )
        efter = await lager.efterkontroll_urval(tid, aldre_an=nu + timedelta(minutes=1), skapad_efter=fonster, limit=10)
        assert not {enskild["id"], enskild_rad["id"]} & {r["id"] for r in efter}

        # Svepet fyller bara tomma kontaktfält: numret står kvar.
        await lager.spara_kontaktspar(
            tid, prospect_id=ring["id"], spar=SPAR, falt={"contact_phone": "070-999 99 99"}
        )
        assert (await lager.get_prospect(tid, ring["id"]))["contact_phone"] == "031-12 34 56"
    finally:
        await pool.close()
        await _stada(agare, tid)
        await _stada(agare, annan)
        await agare.close()


@pytest.mark.anyio
async def test_bytet_av_ursprung_ar_villkorat_mot_postgres():
    """Två samtidiga klick på Gör till lead (granskningen 2026-12-05, fall F):
    den villkorade satsen byter en gång, och en annan kunds rad nås inte."""
    import asyncio

    from app.storage.postgres import PostgresStorage

    agare = await _agare()
    tid, annan = await _ny_kund(agare), await _ny_kund(agare)
    pool = await asyncpg.create_pool(APP_DSN, min_size=2, max_size=4)
    try:
        lager = PostgresStorage(pool)
        p = await lager.create_prospect(tid, company_name="Dubbel AB", origin="ring", profil={"orgnr": "556000-0009"})
        a, b = await asyncio.gather(
            lager.byt_prospekt_ursprung(tid, p["id"], fran="ring", till="iris"),
            lager.byt_prospekt_ursprung(tid, p["id"], fran="ring", till="iris"),
        )
        assert sorted([a is None, b is None]) == [False, True]
        assert (a or b)["origin"] == "iris"
        assert await lager.byt_prospekt_ursprung(annan, p["id"], fran="iris", till="ring") is None
        assert await lager.byt_prospekt_ursprung(tid, "inte-ett-uuid", fran="ring", till="iris") is None
        assert (await lager.byt_prospekt_ursprung(tid, p["id"], fran="iris", till="ring"))["origin"] == "ring"
    finally:
        await pool.close()
        await _stada(agare, tid)
        await _stada(agare, annan)
        await agare.close()
