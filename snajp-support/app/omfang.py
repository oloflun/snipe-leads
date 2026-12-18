"""Omfånget för en begäran: vem som frågar, med vilken roll och vilken insyn
(planen P11, docs/plan-buddy/p11.md).

## Varifrån

Webbens proxy (`app/api/snajp-support/_lib.ts:omfangsrubriker`) skickar
`X-Snajp-User`, `X-Snajp-Roll` och `X-Snajp-Insyn` med kundens nyckel.
`api/deps.py:require_tenant` läser dem här, men bara när nyckeln har fullt
omfång: den nyckeln finns bara på servern. Rubrikerna kan bara BEGRÄNSA det
nyckeln ger. En begäran utan användare (schemaläggaren, skript, en
integration) har inget omfång och ser hela kunden, som i dag.

En begäran MED användare men utan roll kommer från en webbväg som glömt
rubrikerna. Den får läsarens omfång utan insyn: tomma listor och inga
skrivningar. Ett glömt anrop ska synas som ett fel, inte ge allt.

## Hur det verkar

`require_tenant` sätter omfånget i en kontextvariabel, och lagringslagrets
läsningar av prospekt, trådar, meddelanden, kö och körningar filtrerar på
det (`storage/postgres.py`, `storage/memory.py`, registret i
`storage/omfangsregister.py`). Då täcks varje väg och varje hjälpmodul utan
att anropsplatserna ändras, också en väg som läggs till i morgon.

Ett jobb som en begäran startar ärver kontextvariabeln, och varje jobb säger
uttryckligen vilket omfång det har:

- `bakgrund(...)`: motorns eget arbete (en Iris-körning), som ska se hela
  kundens data (dubblettskyddet). Filtret tas bort men skaparen behålls:
  prospekten jobbet skapar får den som startade körningen som ansvarig.
- `med_omfang(...)`: arbete som verkställer något på begärans data (ett
  utskick, ett svar i en tråd). Det behåller begärans roll och insyn, så att
  jobbet bara rör det användaren ser (granskningen RM1). `jobs/bakgrund.starta`
  går den vägen.

`tests/invariants/test_inv_sec_020.py` fäller ett `create_task` i `app/` som
inte går någon av vägarna eller står i `BAKGRUND_REGISTER` med skäl.
"""

from __future__ import annotations

import contextlib
import contextvars
import json
import uuid
from collections.abc import Awaitable, Coroutine, Iterator
from dataclasses import dataclass
from typing import Any, TypeVar

from . import roller

T = TypeVar("T")

RUBRIK_ANVANDARE = "x-snajp-user"
RUBRIK_ROLL = "x-snajp-roll"
RUBRIK_INSYN = "x-snajp-insyn"


@dataclass(frozen=True)
class Omfang:
    """En användares omfång.

    `produkter` None betyder alla produkter; en mängd betyder bara de
    produkterna (och då aldrig ett lead utan produkt). `bara_tilldelade`
    betyder bara leads där användaren är ansvarig, och bara körningar den
    själv startat."""

    anvandare: str
    roll: str
    produkter: frozenset[str] | None = None
    bara_tilldelade: bool = False
    kor_iris: bool = False

    @property
    def filtrerar(self) -> bool:
        """Begränsar omfånget läsningarna? Ägare och admin ser allt."""
        if self.roll in ("agare", "admin"):
            return False
        return self.produkter is not None or self.bara_tilldelade

    @property
    def produktlista(self) -> list[str] | None:
        """Produkterna som lista till en fråga, eller None för alla."""
        if not self.filtrerar or self.produkter is None:
            return None
        return sorted(self.produkter)

    @property
    def tilldelad(self) -> str | None:
        """Användaren som ansvarig ska vara, eller None när alla leads syns."""
        return self.anvandare if self.filtrerar and self.bara_tilldelade else None

    def far(self, handling: str) -> bool:
        return roller.far(self.roll, handling, kor_iris=self.kor_iris)


def som_uuid(varde: Any) -> str | None:
    try:
        return str(uuid.UUID(str(varde)))
    except (ValueError, TypeError, AttributeError):
        return None


def ur_rubriker(headers: Any) -> Omfang | None:
    """Omfånget ur begärans rubriker, eller None utan användare.

    En roll som inte finns i tabellen, eller som saknas, är en läsare utan
    insyn. Ägare och admin har alltid hela kundens insyn: rubriken kan inte
    smalna av den, eftersom de ska kunna arbeta med allt."""
    if isinstance(headers, dict):
        headers = {str(k).lower(): v for k, v in headers.items()}
    anvandare =(headers.get(RUBRIK_ANVANDARE) or "").strip()[:80]
    if not anvandare:
        return None
    roll = (headers.get(RUBRIK_ROLL) or "").strip()
    if roll not in roller.ROLLER:
        return Omfang(anvandare=anvandare, roll="lasare", produkter=frozenset())
    if roll in ("agare", "admin"):
        return Omfang(anvandare=anvandare, roll=roll, kor_iris=True)
    try:
        insyn = json.loads(headers.get(RUBRIK_INSYN) or "{}")
    except (ValueError, TypeError):
        insyn = None
    if not isinstance(insyn, dict) or "produkter" not in insyn:
        # Trasig eller saknad insyn: ingenting, inte allt (granskningen S1). Bara ett
        # uttryckligt `produkter: null` ger alla produkter.
        return Omfang(anvandare=anvandare, roll=roll, produkter=frozenset())
    produkter = insyn["produkter"]
    if produkter is None:
        mangd: frozenset[str] | None = None
    elif isinstance(produkter, list):
        mangd = frozenset(p for p in (som_uuid(x) for x in produkter) if p)
    else:
        mangd = frozenset()
    return Omfang(
        anvandare=anvandare,
        roll=roll,
        produkter=mangd,
        bara_tilldelade=insyn.get("tilldelade") is True,
        kor_iris=insyn.get("kor_iris") is True,
    )


_omfang: contextvars.ContextVar[Omfang | None] = contextvars.ContextVar("snajp_omfang", default=None)
_skapare: contextvars.ContextVar[str | None] = contextvars.ContextVar("snajp_skapare", default=None)


def satt(omfang: Omfang | None) -> None:
    """Sätter begärans omfång och skapare. Anropas av `require_tenant`."""
    _omfang.set(omfang)
    _skapare.set(som_uuid(omfang.anvandare) if omfang else None)


def aktivt() -> Omfang | None:
    """Omfånget som lagringen ska filtrera på, eller None."""
    o = _omfang.get()
    return o if o is not None and o.filtrerar else None


def begaran() -> Omfang | None:
    """Begärans omfång oavsett om det filtrerar (för roll och skrivrätt)."""
    return _omfang.get()


def skapare() -> str | None:
    """Användaren som ett nytt prospekt ska få som ansvarig, eller None."""
    return _skapare.get()


@contextlib.contextmanager
def som_skapare(anvandare: Any) -> Iterator[None]:
    """Skaparen för ett jobb som inte startades i en begäran (kön, ett
    återtag): den som startade körningen, ur körningens `startad_av`."""
    token = _skapare.set(som_uuid(anvandare))
    try:
        yield
    finally:
        _skapare.reset(token)


@contextlib.contextmanager
def utan_filter() -> Iterator[None]:
    """Läser hela kunden inom blocket och slår på insynen igen efteråt
    (granskningen RS1). För en kontroll som måste se det användaren inte ser,
    till exempel om ett bolag har leads utanför insynen. Svaret får aldrig
    bära det som lästes, bara slutsatsen."""
    token = _omfang.set(None)
    try:
        yield
    finally:
        _omfang.reset(token)


async def _bakgrund_utan_filter(coro: Awaitable[T]) -> T:
    # Bara för `bakgrund`: jobbets uppgift har en egen kopia av kontexten, och
    # blocket återställer ändå när jobbet är klart.
    with utan_filter():
        return await coro


#: Filer i app/ vars `create_task` inte går genom `bakgrund`, med skäl.
#: tests/invariants/test_inv_sec_020.py fäller varje annan.
BAKGRUND_REGISTER: dict[str, str] = {
    "app/main.py": "Bakgrundsjobben startas vid uppstart, utan begäran och alltså utan omfång.",
    "app/jobs/stream.py": "Köns arbetare och hjärtslag startas vid uppstart; posterna bär sin skapare (startad_av).",
}


def bakgrund(coro: Coroutine[Any, Any, T]) -> Coroutine[Any, Any, T]:
    """Motorns jobb som en begäran startar: utan begärans filter, med dess skapare.

    Används som `asyncio.create_task(omfang.bakgrund(jobb(...)))`."""
    return _bakgrund_utan_filter(coro)


async def _behall(coro: Awaitable[T]) -> T:
    # Uppgiften får en kopia av begärans kontext: roll, insyn och skapare följer med.
    return await coro


def med_omfang(coro: Coroutine[Any, Any, T]) -> Coroutine[Any, Any, T]:
    """Ett jobb som verkställer något på begärans data: med begärans roll och
    insyn (granskningen RM1). Läsningarna i jobbet filtreras som i begäran.

    Används som `asyncio.create_task(omfang.med_omfang(jobb(...)))`."""
    return _behall(coro)


def till_post(o: Omfang | None) -> dict[str, Any] | None:
    """Omfånget som en jobbpost kan bära (JSON), eller None när det inte
    filtrerar. För ett motorjobb som går utan begärans filter men ändå ska
    pröva en enskild rad mot den som startade det (andra granskningen)."""
    if o is None or not o.filtrerar:
        return None
    return {
        "anvandare": o.anvandare,
        "roll": o.roll,
        "produkter": sorted(o.produkter) if o.produkter is not None else None,
        "tilldelade": o.bara_tilldelade,
        "kor_iris": o.kor_iris,
    }


def ur_post(d: Any) -> Omfang | None:
    """Tillbaka ur `till_post`. Ett trasigt värde är en läsare utan insyn:
    ingenting, inte allt."""
    if d is None:
        return None
    if not isinstance(d, dict) or not d.get("anvandare"):
        return Omfang(anvandare="okand", roll="lasare", produkter=frozenset())
    produkter = d.get("produkter")
    return Omfang(
        anvandare=str(d["anvandare"]),
        roll=str(d.get("roll") or "lasare"),
        produkter=None if produkter is None else frozenset(str(p) for p in produkter if p),
        bara_tilldelade=d.get("tilldelade") is True,
        kor_iris=d.get("kor_iris") is True,
    )


def syns_prospekt(rad: dict[str, Any] | None) -> bool:
    """Ligger prospektet inom det aktiva omfånget? För minneslagret och
    adressens id; Postgres filtrerar i frågan."""
    return syns_prospekt_for(rad, aktivt())


def syns_prospekt_for(rad: dict[str, Any] | None, o: Omfang | None) -> bool:
    """Ligger prospektet inom omfånget `o`? None ser allt."""
    if rad is None:
        return False
    if o is None or not o.filtrerar:
        return True
    if o.produkter is not None:
        produkt = rad.get("produkt_id")
        if not produkt or str(produkt) not in o.produkter:
            return False
    if o.bara_tilldelade and str(rad.get("ansvarig_anvandare") or "") != o.anvandare:
        return False
    return True


def dubblett_utanfor(befintlig: dict[str, Any], company_name: str) -> dict[str, Any] | None:
    """`create_prospect` hittade bolaget som ett befintligt prospekt. Ligger det
    utanför omfånget får anroparen bara veta att bolaget finns, inte vilket
    prospekt det är eller vad som står på det. None när prospektet syns."""
    if syns_prospekt(befintlig):
        return None
    return {"id": None, "company_name": company_name, "fanns_redan": True, "utanfor_omfang": True}


def syns_korning(korning: dict[str, Any] | None) -> bool:
    """Ligger körningen (`korning`-tillståndet) inom omfånget?"""
    o = aktivt()
    if o is None:
        return True
    k = korning or {}
    if o.produkter is not None:
        produkt = k.get("produkt_id")
        if not produkt or str(produkt) not in o.produkter:
            return False
    if o.bara_tilldelade and str(k.get("startad_av") or "") != o.anvandare:
        return False
    return True


class OmfangsMiddleware:
    """Nollar omfånget runt varje begäran (ren ASGI, samma uppgift som appen).

    I drift kör varje begäran i en egen uppgift, men en testklient som anropar
    appen direkt (httpx ASGITransport) kör i testets uppgift, och utan den här
    följde en säljares omfång med till nästa rad i testet."""

    def __init__(self, app: Any) -> None:
        self.app = app

    async def __call__(self, scope: Any, receive: Any, send: Any) -> None:
        if scope.get("type") != "http":
            await self.app(scope, receive, send)
            return
        from .granskare import session as granskarsession

        t1 = _omfang.set(None)
        t2 = _skapare.set(None)
        # Granskarens märke (app/granskare/session.py) följer inte heller med till nästa rad.
        t3 = granskarsession.satt_endast_lasning(False)
        try:
            await self.app(scope, receive, send)
        finally:
            _omfang.reset(t1)
            _skapare.reset(t2)
            granskarsession.nolla_endast_lasning(t3)
