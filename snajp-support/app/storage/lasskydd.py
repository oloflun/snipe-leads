"""Granskarens lås i lagringen (K1, uppgift 2.1).

## Varför låset sitter här

Granskarens session får bara läsa (`app/granskare/session.py`). Förut hölls läsningen ren
ställe för ställe: varje väg som skrev när kunden själv läste fick en egen kontroll av
`granskarsession.endast_lasning()`. En ny läsning som skriver hade då gått igenom utan att
någon märkte det. Nu vägrar lagret självt varje skrivning så länge märket är satt, på ETT
ställe per lagring:

- **Postgres.** Varje anslutning lagringen lämnar ut (`PostgresStorage.pool`, också de
  som inte går genom kundens omfång, som `storage.pool.acquire()` i CRM, konverteringen
  och domänerna) öppnas med `default_transaction_read_only` på. Då är varje transaktion
  i anslutningen skrivskyddad, och databasen själv svarar `ReadOnlySQLTransactionError`
  på en skrivning. Ingen lista i koden avgör vad som är en skrivning.
- **Minnet.** Varje offentlig metod i `MemoryStorage` tar en ögonblicksbild av lagret före
  anropet och jämför efteråt. Ändrades något läggs ögonblicksbilden tillbaka och anropet
  nekas med `SkrivningNekad`. En ny metod får skyddet av sig själv, och provet
  `tests/granskare/test_lagrets_las.py` går igenom varje metod i lagringens gränssnitt.

## Vad som inte låses

Granskarens egen bokföring sker innan märket sätts: inlösningen och raden i kundens
åtkomstlogg (`POST /api/granskare/inlos`, med master-nyckeln) och uppslaget av sessionen
(`deps._granskartenant`). Märket sätts bara av granskarens session, så en vanlig kund
eller admin skriver som förut.

## Minnets likhet

En tom behållare som en läsning skapar för att slippa en saknad nyckel (`setdefault(id,
[])`, också ett fack med tomma underfack) räknas inte som en skrivning: tom och saknad är
samma sak för lagret.
"""

from __future__ import annotations

import contextvars
import copy
import functools
import inspect
from typing import Any

from ..granskare.session import endast_lasning


class SkrivningNekad(PermissionError):
    """En skrivning i lagret under granskarens session. Bär aldrig något ur raden."""

    code = "granskare_las"

    def __init__(self, metod: str = "") -> None:
        super().__init__(f"Granskarens session får bara läsa ({metod})." if metod else "Granskarens session får bara läsa.")
        self.metod = metod


# -- Postgres --------------------------------------------------------------------

#: Satsen som gör varje transaktion i anslutningen skrivskyddad, och den som tar bort det.
SATT_LASSKYDD = "set default_transaction_read_only = on"
TA_BORT_LASSKYDD = "reset default_transaction_read_only"


async def _las_upp(conn: Any) -> None:
    """Anslutningen tillbaka till poolen utan skyddet. Står en transaktion öppen rullas den
    tillbaka vid återlämningen, och då skulle också återställningen rullas tillbaka: en
    sådan anslutning, och en där återställningen inte går, stängs i stället. Också när
    återställningen avbryts (`CancelledError`): då stängs den och avbrottet går vidare."""
    try:
        if conn.is_in_transaction():
            raise RuntimeError("öppen transaktion")
        await conn.execute(TA_BORT_LASSKYDD)
    except BaseException as fel:  # noqa: BLE001 - en skrivskyddad anslutning får aldrig gå tillbaka till poolen
        conn.terminate()
        if not isinstance(fel, Exception):
            raise


class _SkyddadAnskaffning:
    """`pool.acquire()` med skyddet: som asyncpg:s egen, både `async with` och `await`."""

    def __init__(self, pool: "SkyddadPool", inre: Any) -> None:
        self._pool = pool
        self._inre = inre
        self._skyddad: Any = None

    async def __aenter__(self) -> Any:
        conn = await self._inre.__aenter__()
        if endast_lasning():
            try:
                await conn.execute(SATT_LASSKYDD)
            except BaseException:
                await self._inre.__aexit__(None, None, None)
                raise
            self._skyddad = conn
        return conn

    async def __aexit__(self, *fel: Any) -> Any:
        # Anslutningen lämnas alltid tillbaka, också när upplåsningen avbryts.
        try:
            if self._skyddad is not None:
                conn, self._skyddad = self._skyddad, None
                await _las_upp(conn)
        finally:
            utfall = await self._inre.__aexit__(*fel)
        return utfall

    def __await__(self):
        return self._hamta().__await__()

    async def _hamta(self) -> Any:
        conn = await self._inre
        if endast_lasning():
            try:
                await conn.execute(SATT_LASSKYDD)
            except BaseException:
                await self._pool._inre.release(conn)
                raise
            self._pool._skyddade.add(id(conn))
        return conn


class SkyddadPool:
    """asyncpg-poolen med granskarens lås. Allt utom anskaffningen går till poolen som den
    är; poolens egna genvägar (`fetch`, `execute` …) går genom anskaffningen här, så att
    ingen väg förbi skyddet finns."""

    def __init__(self, inre: Any) -> None:
        self._inre = inre
        self._skyddade: set[int] = set()

    @property
    def inre(self) -> Any:
        return self._inre

    def acquire(self, *, timeout: float | None = None) -> _SkyddadAnskaffning:
        # Tidsgränsen skickas bara vidare när anroparen satt en: poolen får annars sitt eget förval.
        inre = self._inre.acquire() if timeout is None else self._inre.acquire(timeout=timeout)
        return _SkyddadAnskaffning(self, inre)

    async def release(self, conn: Any, *, timeout: float | None = None) -> None:
        try:
            if id(conn) in self._skyddade:
                self._skyddade.discard(id(conn))
                await _las_upp(conn)
        finally:
            if timeout is None:
                await self._inre.release(conn)
            else:
                await self._inre.release(conn, timeout=timeout)

    async def execute(self, query: str, *args: Any, timeout: float | None = None) -> str:
        async with self.acquire() as conn:
            return await conn.execute(query, *args, timeout=timeout)

    async def executemany(self, command: str, args: Any, *, timeout: float | None = None) -> None:
        async with self.acquire() as conn:
            return await conn.executemany(command, args, timeout=timeout)

    async def fetch(self, query: str, *args: Any, **kw: Any) -> list[Any]:
        async with self.acquire() as conn:
            return await conn.fetch(query, *args, **kw)

    async def fetchval(self, query: str, *args: Any, **kw: Any) -> Any:
        async with self.acquire() as conn:
            return await conn.fetchval(query, *args, **kw)

    async def fetchrow(self, query: str, *args: Any, **kw: Any) -> Any:
        async with self.acquire() as conn:
            return await conn.fetchrow(query, *args, **kw)

    async def fetchmany(self, query: str, args: Any, **kw: Any) -> Any:
        async with self.acquire() as conn:
            return await conn.fetchmany(query, args, **kw)

    def __getattr__(self, namn: str) -> Any:
        if namn.startswith("copy_"):
            # COPY går genom en anslutning ur anskaffningen, aldrig förbi den.
            raise AttributeError(namn)
        return getattr(self._inre, namn)


def skyddad_pool(pool: Any) -> Any:
    """Poolen med granskarens lås, en gång: en redan skyddad pool lämnas som den är."""
    if pool is None or isinstance(pool, SkyddadPool):
        return pool
    return SkyddadPool(pool)


# -- Minnet ----------------------------------------------------------------------

#: Sant medan en skyddad metod körs: en metod som anropar en annan tar en ögonblicksbild,
#: inte en per anrop.
_I_SKYDD: contextvars.ContextVar[bool] = contextvars.ContextVar("lagrets_las_i_skydd", default=False)

#: Märket på en skyddad metod. Provet läser det.
MARKE = "__lasskydd__"

_TOMMA = (dict, list, set, frozenset, tuple)


def _tom(varde: Any) -> bool:
    """Bär värdet inga data? En tom behållare, eller en karta med bara tomma behållare
    (ett fack som skapas med sina tomma underfack, `{"salt": {}, "summor": []}`)."""
    if isinstance(varde, dict):
        return all(_tom(v) for v in varde.values())
    return isinstance(varde, _TOMMA) and len(varde) == 0


def lika(a: Any, b: Any) -> bool:
    """Är lagrets tillstånd detsamma? Som `==`, utom att en tom behållare och en saknad
    nyckel är lika, på varje nivå."""
    if isinstance(a, dict) and isinstance(b, dict):
        for nyckel in a.keys() | b.keys():
            if nyckel not in a:
                if not _tom(b[nyckel]):
                    return False
            elif nyckel not in b:
                if not _tom(a[nyckel]):
                    return False
            elif not lika(a[nyckel], b[nyckel]):
                return False
        return True
    if isinstance(a, list) and isinstance(b, list):
        return len(a) == len(b) and all(lika(x, y) for x, y in zip(a, b))
    try:
        return bool(a == b)
    except Exception:  # noqa: BLE001 - ett värde som inte går att jämföra räknas som ändrat
        return False


def _tillstand(lager: Any) -> dict[str, Any]:
    return copy.deepcopy(vars(lager))


def _aterstall(lager: Any, fore: dict[str, Any]) -> None:
    nu = vars(lager)
    for namn in list(nu):
        if namn not in fore and not _tom(nu[namn]):
            del nu[namn]
    for namn, varde in fore.items():
        if namn not in nu or not lika(varde, nu[namn]):
            nu[namn] = varde


def _skydda(namn: str, fn: Any) -> Any:
    if inspect.iscoroutinefunction(fn):

        @functools.wraps(fn)
        async def skyddad(self, *args, **kwargs):
            if not endast_lasning() or _I_SKYDD.get():
                return await fn(self, *args, **kwargs)
            token = _I_SKYDD.set(True)
            fore = _tillstand(self)
            try:
                try:
                    utfall = await fn(self, *args, **kwargs)
                except BaseException:
                    if not lika(fore, vars(self)):
                        _aterstall(self, fore)
                        raise SkrivningNekad(namn) from None
                    raise
                if not lika(fore, vars(self)):
                    _aterstall(self, fore)
                    raise SkrivningNekad(namn)
                return utfall
            finally:
                _I_SKYDD.reset(token)

    else:

        @functools.wraps(fn)
        def skyddad(self, *args, **kwargs):
            if not endast_lasning() or _I_SKYDD.get():
                return fn(self, *args, **kwargs)
            token = _I_SKYDD.set(True)
            fore = _tillstand(self)
            try:
                try:
                    utfall = fn(self, *args, **kwargs)
                except BaseException:
                    if not lika(fore, vars(self)):
                        _aterstall(self, fore)
                        raise SkrivningNekad(namn) from None
                    raise
                if not lika(fore, vars(self)):
                    _aterstall(self, fore)
                    raise SkrivningNekad(namn)
                return utfall
            finally:
                _I_SKYDD.reset(token)

    setattr(skyddad, MARKE, True)
    return skyddad


#: Klassens skyddade metoder, satta när klassen byggdes. Provet läser dem, eftersom
#: testsviten själv byter ut någon metod på klassen (tests/conftest.py) efter bygget.
SKYDDADE = "__lasskyddade_metoder__"


def _skydda_klassens_metoder(cls: type) -> None:
    skyddade = set(getattr(cls, SKYDDADE, ()))
    for namn, varde in list(vars(cls).items()):
        if namn.startswith("_") or not inspect.isfunction(varde):
            continue
        if not getattr(varde, MARKE, False):
            setattr(cls, namn, _skydda(namn, varde))
        skyddade.add(namn)
    setattr(cls, SKYDDADE, frozenset(skyddade))


def skyddat_minne(cls: type) -> type:
    """Klassdekoratorn för `MemoryStorage`: varje offentlig metod, också i en underklass
    (provens egna lager), vägrar att ändra lagret under granskarens session."""
    _skydda_klassens_metoder(cls)
    tidigare = cls.__dict__.get("__init_subclass__")

    def __init_subclass__(underklass, **kw):  # noqa: N807
        if tidigare is not None:
            tidigare.__func__(underklass, **kw)
        else:
            super(cls, underklass).__init_subclass__(**kw)
        _skydda_klassens_metoder(underklass)

    cls.__init_subclass__ = classmethod(__init_subclass__)
    return cls


def ar_skyddad(metod: Any) -> bool:
    """Bär metoden lagrets lås? För provet."""
    return bool(getattr(getattr(metod, "__func__", metod), MARKE, False))
