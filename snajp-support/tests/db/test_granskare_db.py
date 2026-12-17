"""Mot en riktig Postgres, som approllen snajp_app: granskarens biljetter och sessioner
(migration 213), rapporterna och bilderna (214) och besöket i kundens åtkomstlogg (216).

* En biljett löses in en gång, också när två inlösningar går samtidigt, och sessionen
  gäller bara så länge biljetten gäller. Summorna lämnar aldrig lagret.
* Granskningarna: spara, lista, den senaste per ärende, bilderna för sig och gallringen,
  som tar bilderna men lämnar rapporten.
* Granskarens rad i åtkomstloggen skrivs av databasfunktionen, och kunden ser en rad per
  ärende, den senaste. En annan kund ser ingenting av den.
* Postgres och minnet svarar lika på samma följd av anrop.
* Radskyddet: en kundskopad anslutning ser varken biljetterna eller granskningarna och kan
  inte skriva dem, approllen får inte radera, och webbens roll har inga rättigheter.

Vägrar allt annat än en lokal databas utan spegelmarkör. Allt är påhittat och raderas
efteråt av ägarrollen.
"""

from __future__ import annotations

import asyncio
import hashlib
import os
import uuid
from datetime import datetime, timedelta, timezone
from types import SimpleNamespace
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

#: En bild på en bildpunkt, påhittad.
_BILD = (
    "data:image/png;base64,iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAYAAAAfFcSJAAAADUlEQVR42mNk+M9QDwADhgGAWjR9awAAAABJRU5ErkJggg=="
)


@pytest.fixture
def anyio_backend():
    return "asyncio"


async def _agare() -> asyncpg.Connection:
    assert urlsplit(DSN).hostname in _LOKALA, "Testet körs bara mot en lokal databas."
    conn = await asyncpg.connect(DSN)
    assert not await conn.fetchval("select to_regclass('public.mirror_meta') is not null")
    return conn


def _falt(slug: str, arbetsyta: str | None = None) -> dict:
    return {
        "rapportor_user_id": str(uuid.uuid4()),
        "rapportor_namn": "Test Testsson",
        "kund_workspace_id": arbetsyta or str(uuid.uuid4()),
        "kund_tenant_slug": slug,
        "vy": "leads",
        "roll": "agare",
        "besok_av_admin": False,
        "sida": "/leads",
        "gjorde": "Klickade på Kör",
        "hande": "Inget hände",
        "vantade": "En körning",
        "bild": None,
    }


def _summa(varde: str) -> str:
    return hashlib.sha256(varde.encode()).hexdigest()


def _tid(varde):
    if isinstance(varde, str):
        varde = datetime.fromisoformat(varde)
    if isinstance(varde, datetime) and varde.tzinfo is None:
        varde = varde.replace(tzinfo=timezone.utc)
    return varde


def _biljett(rad: dict | None, ider: dict[str, str]) -> dict | None:
    """Biljetten utan id och skapad-stämpel, med ärende och kund som etiketter."""
    if rad is None:
        return None
    return {
        "nycklar": sorted(rad),
        "arende": ider.get(str(rad["arende_id"]), "okant"),
        "kund": ider.get(str(rad["tenant_id"]), "okand"),
        "arbetsyta": ider.get(str(rad["kund_workspace_id"]), "okand"),
        "slug": rad["kund_tenant_slug"],
        "giltig_till": _tid(rad["giltig_till"]),
        "inlost": rad["inlost_at"] is not None,
    }


async def _biljettfoljd(lager, *, arende: str, kund: str, arbetsyta: str, nu: datetime) -> list:
    ider = {arende: "arendet", kund: "kunden", arbetsyta: "arbetsytan"}
    logg: list = []
    salt = uuid.uuid4().hex  # summorna är unika i databasen: varje följd får egna
    b1, b2, s1, s2 = (_summa(f"{salt}-{n}") for n in ("b1", "b2", "s1", "s2"))
    gammal, s3 = _summa(f"{salt}-gammal"), _summa(f"{salt}-s3")

    rad = await lager.skapa_granskarbiljett(
        arende_id=arende, tenant_id=kund, kund_workspace_id=arbetsyta, kund_tenant_slug="kund-test",
        biljett_hash=b1, giltig_till=nu + timedelta(minutes=10),
    )
    logg.append(_biljett(rad, ider))
    # Inlösningen en gång: andra gången och med en annan session ger ingenting.
    logg.append(_biljett(await lager.losa_in_granskarbiljett(biljett_hash=b1, session_hash=s1, nu=nu), ider))
    logg.append(await lager.losa_in_granskarbiljett(biljett_hash=b1, session_hash=s2, nu=nu))
    logg.append(await lager.losa_in_granskarbiljett(biljett_hash=b2, session_hash=s2, nu=nu))
    # Sessionen gäller till biljettens slut, inte en sekund efter.
    logg.append(_biljett(await lager.hamta_granskarsession(session_hash=s1, nu=nu + timedelta(minutes=9)), ider))
    logg.append(await lager.hamta_granskarsession(session_hash=s1, nu=nu + timedelta(minutes=10)))
    logg.append(await lager.hamta_granskarsession(session_hash=s2, nu=nu))
    # Biljettens summa är ingen session.
    logg.append(await lager.hamta_granskarsession(session_hash=b1, nu=nu))
    # En gammal biljett löses aldrig in.
    await lager.skapa_granskarbiljett(
        arende_id=arende, tenant_id=kund, kund_workspace_id=arbetsyta, kund_tenant_slug="kund-test",
        biljett_hash=gammal, giltig_till=nu - timedelta(seconds=1),
    )
    logg.append(await lager.losa_in_granskarbiljett(biljett_hash=gammal, session_hash=s3, nu=nu))
    logg.append(await lager.hamta_granskarsession(session_hash=s3, nu=nu - timedelta(minutes=5)))
    return logg


@pytest.mark.anyio
async def test_biljetten_loses_in_en_gang_och_lagren_svarar_lika():
    from app.storage.memory import MemoryStorage
    from app.storage.postgres import PostgresStorage

    agare = await _agare()
    tid = uuid.uuid4()
    await agare.execute(
        "insert into ss_tenants (id, slug, name) values ($1, $2, 'Granskartest')", tid, f"gt-{tid.hex[:12]}"
    )
    pool = await asyncpg.create_pool(APP_DSN, min_size=1, max_size=2)
    arende_id = None
    try:
        lager = PostgresStorage(pool)
        nu = datetime.now(timezone.utc)
        arbetsyta = str(uuid.uuid4())
        arende_id = (await lager.skapa_plattformsarende(_falt(f"gt-{tid.hex[:12]}", arbetsyta)))["id"]
        pg = await _biljettfoljd(lager, arende=arende_id, kund=str(tid), arbetsyta=arbetsyta, nu=nu)

        minne = MemoryStorage()
        m_arende = (await minne.skapa_plattformsarende(_falt("kund-test")))["id"]
        # Kunden finns och är aktiv i båda lagren: sessionen gäller bara då (K1).
        m_kund = str(uuid.uuid4())
        minne.tenants[m_kund] = {"id": m_kund, "slug": "kund-test", "name": "Granskartest", "active": True}
        i_minnet = await _biljettfoljd(
            minne, arende=m_arende, kund=m_kund, arbetsyta=str(uuid.uuid4()), nu=nu
        )
        # Etiketterna för kund och arbetsyta är samma i båda: id:n byts mot sina namn.
        assert pg == i_minnet
        assert "biljett_hash" not in pg[0]["nycklar"] and "session_hash" not in pg[0]["nycklar"]
        assert pg[1]["inlost"] is True

        # Summorna sparas, klartexten aldrig: kolumnerna bär bara 64 tecken hex.
        rader = await agare.fetch(
            "select biljett_hash, session_hash, inlost_at from granskare_biljetter where arende_id = $1::uuid",
            arende_id,
        )
        assert len(rader) == 2
        assert sum(1 for r in rader if r["session_hash"] is not None) == 1
        assert all(len(r["biljett_hash"]) == 64 for r in rader)

        # Två samtidiga inlösningar av samma biljett ger en session.
        biljett = _summa(uuid.uuid4().hex)
        await lager.skapa_granskarbiljett(
            arende_id=arende_id, tenant_id=str(tid), kund_workspace_id=arbetsyta,
            kund_tenant_slug="kund-test", biljett_hash=biljett, giltig_till=nu + timedelta(minutes=10),
        )
        svar = await asyncio.gather(*(
            lager.losa_in_granskarbiljett(biljett_hash=biljett, session_hash=_summa(f"s-{i}"), nu=nu)
            for i in range(2)
        ))
        assert sum(1 for s in svar if s is not None) == 1

        # Samma biljettsumma två gånger fälls av det unika indexet.
        with pytest.raises(asyncpg.exceptions.UniqueViolationError):
            await lager.skapa_granskarbiljett(
                arende_id=arende_id, tenant_id=str(tid), kund_workspace_id=arbetsyta,
                kund_tenant_slug="kund-test", biljett_hash=biljett, giltig_till=nu,
            )
        # En biljett till ett ärende som inte finns fälls av databasen.
        with pytest.raises(asyncpg.exceptions.ForeignKeyViolationError):
            await lager.skapa_granskarbiljett(
                arende_id=str(uuid.uuid4()), tenant_id=str(tid), kund_workspace_id=arbetsyta,
                kund_tenant_slug="kund-test", biljett_hash=_summa(uuid.uuid4().hex), giltig_till=nu,
            )
    finally:
        await pool.close()
        if arende_id:
            await agare.execute("delete from plattformsarenden where id = $1::uuid", arende_id)
        await agare.execute("delete from ss_tenants where id = $1", tid)
        await agare.close()


def _granskning(rad: dict | None, ider: dict[str, str]) -> dict | None:
    if rad is None:
        return None
    ut = {k: v for k, v in rad.items() if k not in ("id", "created_at", "bilder_gallrade_at")}
    ut["arende_id"] = ider.get(str(rad["arende_id"]), "okant")
    ut["bilder_gallras_at"] = _tid(rad["bilder_gallras_at"])
    ut["gallrad"] = rad["bilder_gallrade_at"] is not None
    return ut


async def _granskningsfoljd(lager, ett: str, tva: str, nu: datetime, ovriga) -> list:
    """Samma anrop mot båda lagren. `ovriga` räknar granskningar med bilder utanför
    provets ärenden (andra prov i samma databas), så att gallringens `kvar` jämförs lika."""
    ider = {ett: "ett", tva: "tva"}
    logg: list = []
    rapport = {"sida": "/leads", "laddade": True, "konsolfel": 2, "svar": [{"vag": "/api/leads", "status": 500}],
               "sammanfattning": "Knappen svarar inte, sidan visar ett fel."}
    forsta = await lager.spara_granskning(
        arende_id=ett, varv=1, utfall="rapport", skal=None, rapport=rapport, modell="modell-a",
        bild_bred=_BILD, bild_telefon=_BILD, bilder_gallras_at=nu - timedelta(minutes=1),
    )
    logg.append(_granskning(forsta, ider))
    andra = await lager.spara_granskning(
        arende_id=ett, varv=2, utfall="overlamning", skal="fangsten_foll", rapport={"laddade": False},
        modell=None, bild_bred=None, bild_telefon=_BILD, bilder_gallras_at=nu + timedelta(days=30),
    )
    logg.append(_granskning(andra, ider))
    tredje = await lager.spara_granskning(
        arende_id=tva, varv=None, utfall="rapport", skal=None, rapport={}, modell="modell-a",
        bild_bred=None, bild_telefon=None, bilder_gallras_at=nu - timedelta(days=1),
    )
    logg.append(_granskning(tredje, ider))
    for fel in (
        {"arende_id": str(uuid.uuid4()), "utfall": "rapport", "skal": None, "varv": 1, "rapport": {}},
        {"arende_id": "inte-ett-uuid", "utfall": "rapport", "skal": None, "varv": 1, "rapport": {}},
        {"arende_id": ett, "utfall": "overlamning", "skal": None, "varv": 1, "rapport": {}},
        {"arende_id": ett, "utfall": "rapport", "skal": "x", "varv": 1, "rapport": {}},
        {"arende_id": ett, "utfall": "annat", "skal": None, "varv": 1, "rapport": {}},
        {"arende_id": ett, "utfall": "rapport", "skal": None, "varv": 0, "rapport": {}},
        {"arende_id": ett, "utfall": "rapport", "skal": None, "varv": 1, "rapport": ["lista"]},
    ):
        try:
            await lager.spara_granskning(
                **fel, modell=None, bild_bred=None, bild_telefon=None, bilder_gallras_at=nu,
            )
            logg.append("släpptes")
        except ValueError:
            logg.append("vägrat")

    # Listan: nyaste först, utan bilderna.
    logg.append([_granskning(g, ider) for g in await lager.list_granskningar(ett)])
    logg.append(await lager.list_granskningar("inte-ett-uuid"))
    logg.append(await lager.list_granskningar(str(uuid.uuid4())))
    # Den senaste per ärende, i en läsning; ett okänt id och ett som inte är ett uuid hoppas över.
    senaste = await lager.senaste_granskningar([ett, tva, str(uuid.uuid4()), "inte-ett-uuid"])
    logg.append({ider[k]: _granskning(v, ider) for k, v in senaste.items()})
    logg.append(await lager.senaste_granskningar(["inte-ett-uuid"]))
    logg.append(await lager.senaste_granskningar([]))
    # Bilderna för sig.
    logg.append(await lager.hamta_granskningsbilder(forsta["id"]))
    logg.append(await lager.hamta_granskningsbilder(andra["id"]))
    logg.append(await lager.hamta_granskningsbilder(str(uuid.uuid4())))
    logg.append(await lager.hamta_granskningsbilder("inte-ett-uuid"))
    # Gallringen: bilderna på den första tas, den andra väntar, den tredje hade inga.
    gallrat = await lager.gallra_granskningsbilder(nu=nu)
    logg.append({"gallrade": gallrat["gallrade"], "kvar": gallrat["kvar"] - await ovriga()})
    logg.append(await lager.hamta_granskningsbilder(forsta["id"]))
    logg.append(await lager.hamta_granskningsbilder(andra["id"]))
    logg.append([_granskning(g, ider) for g in await lager.list_granskningar(ett)])
    logg.append(_granskning((await lager.senaste_granskningar([tva]))[tva], ider))
    # En andra gallring tar ingenting mer.
    igen = await lager.gallra_granskningsbilder(nu=nu)
    logg.append({"gallrade": igen["gallrade"], "kvar": igen["kvar"] - await ovriga()})
    # Trettio dagar senare går också den andra.
    sent = await lager.gallra_granskningsbilder(nu=nu + timedelta(days=31))
    logg.append({"gallrade": sent["gallrade"], "kvar": sent["kvar"] - await ovriga()})
    logg.append(await lager.hamta_granskningsbilder(andra["id"]))
    return logg


@pytest.mark.anyio
async def test_granskningarna_och_gallringen_och_lagren_svarar_lika():
    from app.storage.memory import MemoryStorage
    from app.storage.postgres import PostgresStorage

    agare = await _agare()
    pool = await asyncpg.create_pool(APP_DSN, min_size=1, max_size=1)
    ider: list[str] = []
    try:
        lager = PostgresStorage(pool)
        nu = datetime.now(timezone.utc)
        for _ in range(2):
            ider.append((await lager.skapa_plattformsarende(_falt("kund-test")))["id"])

        async def ovriga_i_databasen() -> int:
            return int(await agare.fetchval(
                "select count(*) from plattformsarende_granskningar where arende_id <> all($1::uuid[])"
                " and (bild_bred is not null or bild_telefon is not null)",
                ider,
            ))

        pg = await _granskningsfoljd(lager, ider[0], ider[1], nu, ovriga_i_databasen)

        async def inga() -> int:
            return 0

        minne = MemoryStorage()
        m_ider = [(await minne.skapa_plattformsarende(_falt("kund-test")))["id"] for _ in range(2)]
        i_minnet = await _granskningsfoljd(minne, m_ider[0], m_ider[1], nu, inga)
        assert pg == i_minnet

        # Rapporten kom tillbaka som ett objekt, bilderna bara som `har_bilder`.
        assert pg[0]["rapport"]["svar"][0]["status"] == 500 and pg[0]["har_bilder"] is True
        assert "bild_bred" not in pg[0] and "bild_telefon" not in pg[0]
        assert pg[16] == {"bred": _BILD, "telefon": _BILD} and pg[17] == {"bred": None, "telefon": _BILD}
        assert pg[20] == {"gallrade": 1, "kvar": 1}
        assert pg[21] == {"bred": None, "telefon": None} and pg[22] == {"bred": None, "telefon": _BILD}
        assert pg[25] == {"gallrade": 0, "kvar": 1} and pg[26] == {"gallrade": 1, "kvar": 0}
        assert pg[27] == {"bred": None, "telefon": None}
        # Rapporten står kvar efter gallringen, och raden bär när den gallrades.
        gallrad = await agare.fetchrow(
            "select rapport, bild_bred, bild_telefon, bilder_gallrade_at from plattformsarende_granskningar"
            " where arende_id = $1::uuid and varv = 1",
            ider[0],
        )
        assert gallrad["bild_bred"] is None and gallrad["bilder_gallrade_at"] == nu
        assert '"konsolfel": 2' in gallrad["rapport"]
    finally:
        await pool.close()
        for arende_id in ider:
            await agare.execute("delete from plattformsarenden where id = $1::uuid", arende_id)
        await agare.close()


def _logg(rader: list[dict], nummer: dict[str, str]) -> list[tuple]:
    """Kundens loggrader utan tid, med ärendenumret utbytt mot en etikett."""
    ut = []
    for r in rader:
        resurs = r["resurs"]
        for num, etikett in nummer.items():
            resurs = resurs.replace(num, etikett)
        ut.append((r["kanal"], r["atgard"], resurs, r["aktor"]))
    return ut


async def _besoksfoljd(lager, *, kund: str, annan: str, slug: str, nu: datetime) -> dict:
    """Två besök på ett ärende och ett på ett annat, genom granskarens egen väg
    (app/granskare/session.py), och ett vanligt besök i kundens arbetsyta."""
    from app.granskare import session

    installning = SimpleNamespace(granskare_pa=True, hjalp_tenant_slug="snajp-hjalp")
    arbetsyta = str(uuid.uuid4())
    ett = await lager.skapa_plattformsarende(_falt(slug, arbetsyta))
    tva = await lager.skapa_plattformsarende(_falt(slug, arbetsyta))
    nummer = {ett["nummer"]: "F-ETT", tva["nummer"]: "F-TVA"}
    besok = []
    await lager.logga_adminatkomst(
        kanal="kundbesok", admin_user_id=None, tenant_id=kund, metod=None, resurs="/leads",
    )
    for arende in (ett, tva, ett):
        biljett = await session.utfarda_biljett(
            lager, arende_id=arende["id"], arbetsyta=arbetsyta, settings=installning, nu=nu
        )
        inlost = await session.losa_in(lager, biljett, settings=installning, nu=nu)
        besok.append(inlost is not None and inlost["tenant_id"] == kund and inlost["arende_id"] == arende["id"])
        # En andra inlösning av samma biljett ger inget nytt besök.
        besok.append(await session.losa_in(lager, biljett, settings=installning, nu=nu))
        # Sessionen pekar ut ärendets kund.
        aktiv = await lager.hamta_granskarsession(session_hash=session._summa(inlost["session"]), nu=nu)
        besok.append(str(aktiv["tenant_id"]) == kund)
    return {
        "besok": besok,
        "kundens": _logg(await lager.kundens_atkomstlogg(kund), nummer),
        "annans": await lager.kundens_atkomstlogg(annan),
        "ider": [ett["id"], tva["id"]],
    }


@pytest.mark.anyio
async def test_granskarens_besok_ar_en_rad_per_arende_i_kundens_logg_och_lagren_svarar_lika():
    from app.storage.memory import MemoryStorage
    from app.storage.postgres import PostgresStorage

    agare = await _agare()
    kund, annan = uuid.uuid4(), uuid.uuid4()
    slug = f"gb-{kund.hex[:12]}"
    for tid, s in ((kund, slug), (annan, f"gb-{annan.hex[:12]}")):
        await agare.execute("insert into ss_tenants (id, slug, name) values ($1, $2, 'Besökstest')", tid, s)
    pool = await asyncpg.create_pool(APP_DSN, min_size=1, max_size=1)
    ider: list[str] = []
    try:
        lager = PostgresStorage(pool)
        nu = datetime.now(timezone.utc)
        pg = await _besoksfoljd(lager, kund=str(kund), annan=str(annan), slug=slug, nu=nu)
        ider = pg.pop("ider")

        minne = MemoryStorage()
        m_kund, m_annan = str(uuid.uuid4()), str(uuid.uuid4())
        for tid in (m_kund, m_annan):
            minne.tenants[tid] = {"id": tid, "slug": f"gb-{tid[:8]}", "name": "Besökstest", "active": True}
        i_minnet = await _besoksfoljd(minne, kund=m_kund, annan=m_annan, slug=f"gb-{m_kund[:8]}", nu=nu)
        i_minnet.pop("ider")
        assert pg == i_minnet

        assert pg["besok"] == [True, None, True] * 3
        # En rad per ärende, den senaste först, och kundbesöket under dem.
        assert pg["kundens"] == [
            ("granskare", "granska", "arende:F-ETT", "agent"),
            ("granskare", "granska", "arende:F-TVA", "agent"),
            ("kundbesok", "oppna", "/leads", "system"),
        ]
        assert pg["annans"] == []

        # Varje besök finns kvar i tabellen, utan person och utan något ur ärendet.
        rader = await agare.fetch(
            "select action, entity_type, entity_id, actor_user_id, aktor, metadata, workspace_id"
            " from audit_logs where tenant_id = $1 and kanal = 'granskare' order by created_at",
            kund,
        )
        assert len(rader) == 3
        assert [str(r["entity_id"]) for r in rader] == [ider[0], ider[1], ider[0]]
        for r in rader:
            assert (r["action"], r["entity_type"], r["aktor"]) == ("granska", "arende", "granskare")
            assert r["actor_user_id"] is None and r["workspace_id"] is None and r["metadata"] == "{}"

        # Funktionen själv: en annan kunds omfång får ingenting, inte ens med kundens id.
        async with lager._scoped(str(annan)) as conn:
            assert await conn.fetch("select * from public.kundens_atkomstlogg($1::uuid, 100)", kund) == []
        async with pool.acquire() as conn:
            assert await conn.fetch("select * from public.kundens_atkomstlogg($1::uuid, 100)", kund) == []
            # Approllen skriver aldrig i loggen direkt.
            with pytest.raises(asyncpg.exceptions.InsufficientPrivilegeError):
                await conn.execute(
                    "insert into audit_logs (action, entity_type, tenant_id, kanal) values ('granska', 'arende', $1, 'granskare')",
                    kund,
                )
    finally:
        await pool.close()
        await agare.execute("delete from audit_logs where tenant_id = any($1::uuid[])", [kund, annan])
        for arende_id in ider:
            await agare.execute("delete from plattformsarenden where id = $1::uuid", arende_id)
        await agare.execute("delete from ss_tenants where id = any($1::uuid[])", [kund, annan])
        await agare.close()


@pytest.mark.anyio
async def test_kundens_anslutning_ser_varken_biljetterna_eller_granskningarna():
    from app.storage.postgres import PostgresStorage

    agare = await _agare()
    tid = uuid.uuid4()
    await agare.execute(
        "insert into ss_tenants (id, slug, name) values ($1, $2, 'Radskydd')", tid, f"gr-{tid.hex[:12]}"
    )
    pool = await asyncpg.create_pool(APP_DSN, min_size=1, max_size=1)
    arende_id = None
    try:
        lager = PostgresStorage(pool)
        nu = datetime.now(timezone.utc)
        arbetsyta = str(uuid.uuid4())
        arende_id = (await lager.skapa_plattformsarende(_falt(f"gr-{tid.hex[:12]}", arbetsyta)))["id"]
        biljett, sessionen = _summa(uuid.uuid4().hex), _summa(uuid.uuid4().hex)
        await lager.skapa_granskarbiljett(
            arende_id=arende_id, tenant_id=str(tid), kund_workspace_id=arbetsyta,
            kund_tenant_slug=f"gr-{tid.hex[:12]}", biljett_hash=biljett, giltig_till=nu + timedelta(minutes=10),
        )
        await lager.spara_granskning(
            arende_id=arende_id, varv=1, utfall="rapport", skal=None, rapport={"laddade": True},
            modell=None, bild_bred=_BILD, bild_telefon=None, bilder_gallras_at=nu + timedelta(days=30),
        )

        # Inte ens kunden som biljetten gäller ser sin biljett eller granskningen.
        async with lager._scoped(str(tid)) as conn:
            assert await conn.fetchval("select count(*) from granskare_biljetter") == 0
            assert await conn.fetchval("select count(*) from plattformsarende_granskningar") == 0
            assert await conn.execute(
                "update granskare_biljetter set session_hash = $1, inlost_at = now() where biljett_hash = $2",
                sessionen, biljett,
            ) == "UPDATE 0"
            assert await conn.execute(
                "update plattformsarende_granskningar set bild_bred = null where arende_id = $1::uuid", arende_id
            ) == "UPDATE 0"
        with pytest.raises(asyncpg.exceptions.InsufficientPrivilegeError):
            async with lager._scoped(str(tid)) as conn:
                await conn.execute(
                    "insert into plattformsarende_granskningar (arende_id, utfall, bilder_gallras_at)"
                    " values ($1::uuid, 'rapport', now())",
                    arende_id,
                )
        with pytest.raises(asyncpg.exceptions.InsufficientPrivilegeError):
            async with lager._scoped(str(tid)) as conn:
                await conn.execute(
                    "insert into granskare_biljetter (arende_id, tenant_id, kund_workspace_id, kund_tenant_slug,"
                    " biljett_hash, giltig_till) values ($1::uuid, $2::uuid, $3::uuid, 'x', $4, now())",
                    arende_id, str(tid), arbetsyta, _summa(uuid.uuid4().hex),
                )
        # Ingenting ändrades: biljetten är oinlöst och bilden finns.
        assert await lager.hamta_granskarsession(session_hash=sessionen, nu=nu) is None
        assert (await lager.list_granskningar(arende_id))[0]["har_bilder"] is True

        # Approllen får inte radera, och webbens roll har inga rättigheter alls.
        async with pool.acquire() as conn:
            for tabell in ("granskare_biljetter", "plattformsarende_granskningar"):
                with pytest.raises(asyncpg.exceptions.InsufficientPrivilegeError):
                    await conn.execute(f"delete from {tabell} where arende_id = $1::uuid", arende_id)
        if await agare.fetchval("select exists (select 1 from pg_roles where rolname = 'snajp_web')"):
            for tabell in ("granskare_biljetter", "plattformsarende_granskningar"):
                assert not await agare.fetchval(
                    "select has_table_privilege('snajp_web', $1, 'select')", f"public.{tabell}"
                )
    finally:
        await pool.close()
        if arende_id:
            await agare.execute("delete from plattformsarenden where id = $1::uuid", arende_id)
        await agare.execute("delete from ss_tenants where id = $1", tid)
        await agare.close()
