"""Granskarens lås i lagringen (K1, uppgift 2.1).

Lagret självt vägrar varje skrivning när granskarens märke är satt
(`granskarsession.endast_lasning`), på ett ställe per lagring (`app/storage/lasskydd.py`):

- I minnet bär varje offentlig metod skyddet. Provet går igenom VARJE metod i lagringens
  gränssnitt med märket satt, mot ett lager med data, och fäller om en enda av dem ändrar
  lagret. En ny skrivande metod utan skyddet fälls här.
- I Postgres öppnas varje anslutning lagringen lämnar ut skrivskyddad. Här med en påhittad
  pool som skriver upp satserna; databasens eget nej står i tests/db/test_granskarens_las_db.py.
- Utan märket skriver lagret som förut: en vanlig kund eller admin rörs inte.
"""

from __future__ import annotations

import asyncio
import contextlib
import inspect
import typing
import uuid
from datetime import date, datetime, timedelta, timezone

import pytest

from app.granskare import session as gs
from app.storage import lasskydd
from app.storage.base import Storage
from app.storage.memory import MemoryStorage

pytestmark = pytest.mark.anyio

ETT_ID = "00000000-0000-4000-8000-000000000001"


@pytest.fixture
def anyio_backend():
    return "asyncio"


@contextlib.contextmanager
def _markt():
    """Granskarens märke, som `deps._granskartenant` sätter det."""
    token = gs.satt_endast_lasning(True)
    try:
        yield
    finally:
        gs.nolla_endast_lasning(token)


@pytest.fixture
def marke():
    with _markt():
        yield


def _gransnittets_metoder() -> list[str]:
    return sorted(n for n, v in vars(Storage).items() if not n.startswith("_") and callable(v))


def _minnets_metoder() -> list[str]:
    return sorted(n for n, v in vars(MemoryStorage).items() if not n.startswith("_") and callable(v))


def test_varje_metod_i_gransnittet_bar_skyddet_i_minnet():
    metoder = _gransnittets_metoder()
    assert len(metoder) >= 300
    saknas = [n for n in metoder if not hasattr(MemoryStorage, n)]
    assert not saknas, saknas
    skyddade = getattr(MemoryStorage, lasskydd.SKYDDADE)
    alla = sorted(set(metoder) | set(_minnets_metoder()))
    assert not [n for n in alla if n not in skyddade], "Metoder i minnet utan granskarens lås"
    # Det som står på klassen nu bär skyddet, utom där testsvitens egen conftest bytt ut
    # metoden mot en som anropar den skyddade.
    oskyddade = [n for n in alla if not lasskydd.ar_skyddad(getattr(MemoryStorage, n))
                 and getattr(getattr(MemoryStorage, n), "__module__", "") != "tests.conftest"]
    assert not oskyddade, f"Metoder i minnet utan granskarens lås: {oskyddade}"


def test_en_underklass_far_skyddet_av_sig_sjalv():
    class Egen(MemoryStorage):
        async def ny_skrivning(self, tenant_id: str) -> None:
            self.tenants[tenant_id]["name"] = "Ändrad"

    assert lasskydd.ar_skyddad(Egen.ny_skrivning)


async def test_en_ny_skrivande_metod_utan_skyddet_fangas_av_genomgangen(marke):
    """Provets egen kontroll: en metod som skriver utan skyddet ändrar lagret, och
    jämförelsen ser det."""
    lager = MemoryStorage()
    fore = lasskydd._tillstand(lager)

    async def oskyddad(self):
        self.tenants[next(iter(self.tenants))]["name"] = "Ändrad"

    await oskyddad(lager)
    assert not lasskydd.lika(fore, vars(lager))


async def _lager_med_data() -> tuple[MemoryStorage, str]:
    lager = MemoryStorage()
    kund = await lager.create_tenant(slug="lasprov", name="Låsprov")
    tid = kund["id"]
    lista = await lager.create_lead_list(tid, titel="Provlista", icp={}, antal=5)
    await lager.satt_listprocessering(tid, lista["id"], {"typ": "utkast", "status": "pagar", "job_id": ETT_ID})
    await lager.skapa_plattformsarende({
        "rapportor_user_id": ETT_ID, "rapportor_namn": "Prov", "kund_workspace_id": ETT_ID,
        "kund_tenant_slug": "lasprov", "vy": "egen", "roll": "owner", "sida": "/dashboard",
        "gjorde": "Prov.", "hande": "Prov.", "vantade": "",
    })
    return lager, tid


def _argument(namn: str, parameter: inspect.Parameter, tyst: dict, tid: str):
    """Ett värde av rätt slag för parametern: kundens id, ett id, en text, ett tal …"""
    if namn in ("tenant_id", "till_tenant_id", "fran_tenant_id"):
        return tid
    if namn == "kanal":
        return "master"
    typ = tyst.get(namn, parameter.annotation)
    text = str(typ)
    if namn.endswith("_id") or namn == "id":
        return ETT_ID
    if namn.endswith("_ids") or namn == "ider":
        return [ETT_ID]
    if "datetime" in text:
        return datetime.now(timezone.utc)
    if "date" in text:
        return date.today()
    if "bool" in text:
        return True
    if "int" in text or "float" in text or "Decimal" in text:
        return 1
    if "dict" in text or "Mapping" in text:
        return {}
    if "list" in text or "Sequence" in text or "tuple" in text or "set" in text:
        return []
    return "prov"


async def test_ingen_metod_i_gransnittet_andrar_lagret_under_markets():
    """Varje metod i lagringens gränssnitt, en i taget, med märket satt och lagret fyllt.
    Metoden får svara, kasta eller nekas, men lagret är detsamma efteråt."""
    lager, tid = await _lager_med_data()
    fel: list[str] = []
    nekade: list[str] = []
    with _markt():
        for namn in _gransnittets_metoder():
            metod = getattr(lager, namn)
            signatur = inspect.signature(metod)
            try:
                tyst = typing.get_type_hints(getattr(MemoryStorage, namn))
            except Exception:  # noqa: BLE001 - en framåtreferens som inte går att lösa
                tyst = {}
            args, kwargs = [], {}
            for pnamn, p in signatur.parameters.items():
                if p.kind in (p.VAR_POSITIONAL, p.VAR_KEYWORD) or p.default is not p.empty:
                    continue
                varde = _argument(pnamn, p, tyst, tid)
                if p.kind == p.KEYWORD_ONLY:
                    kwargs[pnamn] = varde
                else:
                    args.append(varde)
            fore = lasskydd._tillstand(lager)
            try:
                await asyncio.wait_for(metod(*args, **kwargs), timeout=5)
            except lasskydd.SkrivningNekad:
                nekade.append(namn)
            except Exception:  # noqa: BLE001 - metoden får kasta, bara inte skriva
                pass
            if not lasskydd.lika(fore, vars(lager)):
                fel.append(namn)
                lasskydd._aterstall(lager, fore)
    assert not fel, f"Metoder som ändrade lagret med granskarens märke: {fel}"
    # Genomgången når verkligen skrivningarna: de vanligaste nekas.
    for skrivning in ("create_tenant", "create_lead_list", "set_tenant_active", "logga_adminatkomst"):
        assert skrivning in nekade, skrivning
    assert len(nekade) >= 50, len(nekade)


async def test_en_nekad_skrivning_lamnar_lagret_orort():
    lager, tid = await _lager_med_data()
    fore = lasskydd._tillstand(lager)
    with _markt():
        with pytest.raises(lasskydd.SkrivningNekad):
            await lager.create_lead_list(tid, titel="Ny lista", icp={}, antal=3)
        with pytest.raises(lasskydd.SkrivningNekad):
            await lager.set_tenant_active(tid, active=False)
        assert lasskydd.lika(fore, vars(lager))
        # Läsningar svarar som vanligt.
        assert [lista["titel"] for lista in await lager.list_lead_lists(tid)] == ["Provlista"]


async def test_utan_market_skriver_lagret_som_forut():
    lager, tid = await _lager_med_data()
    assert gs.endast_lasning() is False
    await lager.create_lead_list(tid, titel="Kundens lista", icp={}, antal=3)
    assert len(await lager.list_lead_lists(tid)) == 2


async def test_en_tom_behallare_som_en_lasning_skapar_ar_ingen_skrivning():
    lager = MemoryStorage()
    with _markt():
        # Läsningen skapar sitt eget fack första gången (`setdefault`).
        assert await lager.hamta_granskarsession(session_hash="0" * 64, nu=datetime.now(timezone.utc)) is None
        assert await lager.list_lead_lists(str(uuid.uuid4())) == []


async def test_granskarens_bokforing_gar_fore_market():
    """Inlösningen och raden i kundens åtkomstlogg skrivs utan märket; med märket nekas
    de, så att ingen läsning kan lösa in eller logga åt granskaren."""
    lager, tid = await _lager_med_data()
    arende = next(iter(lager._plattformsarenden().values()))
    nu = datetime.now(timezone.utc)
    await lager.skapa_granskarbiljett(arende_id=arende["id"], tenant_id=tid, kund_workspace_id=ETT_ID,
                                      kund_tenant_slug="lasprov", biljett_hash="a" * 64,
                                      giltig_till=nu + timedelta(minutes=10))
    token = gs.satt_endast_lasning(True)
    try:
        with pytest.raises(lasskydd.SkrivningNekad):
            await lager.losa_in_granskarbiljett(biljett_hash="a" * 64, session_hash="b" * 64, nu=nu)
    finally:
        gs.nolla_endast_lasning(token)
    assert await lager.losa_in_granskarbiljett(biljett_hash="a" * 64, session_hash="b" * 64, nu=nu)


# -- Postgres, med en påhittad pool --------------------------------------------------


class _Anslutning:
    def __init__(self, satser: list[str]) -> None:
        self.satser = satser
        self.i_transaktion = False
        self.stangd = False

    async def execute(self, sats: str, *args, **kw):
        self.satser.append(sats)
        return "OK"

    async def fetchval(self, sats: str, *args, **kw):
        self.satser.append(sats)
        return None

    def is_in_transaction(self) -> bool:
        return self.i_transaktion

    def terminate(self) -> None:
        self.stangd = True

    def transaction(self):
        anslutning = self

        class _T:
            async def __aenter__(self):
                anslutning.satser.append("begin")

            async def __aexit__(self, *a):
                anslutning.satser.append("commit")

        return _T()


class _Pool:
    def __init__(self) -> None:
        self.satser: list[str] = []
        self.anslutning = _Anslutning(self.satser)
        self.expired = False

    def acquire(self, *, timeout=None):
        pool = self

        class _Ctx:
            async def __aenter__(self):
                return pool.anslutning

            async def __aexit__(self, *a):
                pool.satser.append("release")

        return _Ctx()

    async def expire_connections(self):
        self.expired = True


def _postgres(pool):
    from app.storage.postgres import PostgresStorage

    return PostgresStorage(pool)


async def test_postgres_lagret_oppnar_varje_anslutning_skrivskyddad_under_market(marke):
    pool = _Pool()
    lager = _postgres(pool)
    assert isinstance(lager.pool, lasskydd.SkyddadPool)
    async with lager._scoped(ETT_ID) as conn:
        await conn.execute("select 1")
    # Också en anslutning direkt ur poolen, utan kundens omfång.
    async with lager.pool.acquire() as conn:
        await conn.execute("select 2")
    await lager.pool.fetchval("select 3")
    assert pool.satser == [
        lasskydd.SATT_LASSKYDD, "begin", "select set_config('app.tenant_id', $1, true)", "select 1", "commit",
        lasskydd.TA_BORT_LASSKYDD, "release",
        lasskydd.SATT_LASSKYDD, "select 2", lasskydd.TA_BORT_LASSKYDD, "release",
        lasskydd.SATT_LASSKYDD, "select 3", lasskydd.TA_BORT_LASSKYDD, "release",
    ]
    # Allt annat går till poolen som förut.
    await lager.pool.expire_connections()
    assert pool.expired


async def test_postgres_utan_market_rors_ingenting():
    pool = _Pool()
    lager = _postgres(pool)
    async with lager._scoped(ETT_ID) as conn:
        await conn.execute("insert")
    assert lasskydd.SATT_LASSKYDD not in pool.satser and lasskydd.TA_BORT_LASSKYDD not in pool.satser


async def test_postgres_en_anslutning_med_oppen_transaktion_gar_aldrig_tillbaka_skrivskyddad(marke):
    pool = _Pool()
    lager = _postgres(pool)
    async with lager.pool.acquire() as conn:
        conn.i_transaktion = True
    assert pool.anslutning.stangd is True
    assert lasskydd.TA_BORT_LASSKYDD not in pool.satser


async def test_postgres_en_avbruten_upplasning_stanger_anslutningen_och_lamnar_tillbaka_den(marke):
    """Avbryts återställningen (begäran avbryts) stängs anslutningen ändå, och den lämnas
    tillbaka till poolen: varken en skrivskyddad anslutning eller en förlorad plats."""
    pool = _Pool()
    lager = _postgres(pool)
    riktig = pool.anslutning.execute

    async def avbryt_vid_upplasning(sats, *a, **kw):
        if sats == lasskydd.TA_BORT_LASSKYDD:
            raise asyncio.CancelledError()
        return await riktig(sats, *a, **kw)

    pool.anslutning.execute = avbryt_vid_upplasning
    with pytest.raises(asyncio.CancelledError):
        async with lager.pool.acquire() as conn:
            await conn.execute("select 1")
    assert pool.anslutning.stangd is True
    assert pool.satser[-1] == "release"


def test_poolen_skyddas_en_gang():
    pool = _Pool()
    skyddad = lasskydd.skyddad_pool(pool)
    assert lasskydd.skyddad_pool(skyddad) is skyddad
    assert _postgres(skyddad).pool is skyddad
