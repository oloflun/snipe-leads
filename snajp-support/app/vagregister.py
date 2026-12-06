"""Appens vägar som en platt lista (planen P11).

Testerna och invarianterna för roller och insyn går igenom VARJE väg som tar
`require_tenant` eller `require_crm_nyckel` (CRM-API:t, granskningen M1), så att en väg som läggs till i morgon prövas utan att
testet ändras. FastAPI 0.165 lägger inkluderade routrar som `_IncludedRouter`,
som inte syns som `APIRoute` i `app.routes`; här plattas de ut.
"""

from __future__ import annotations

from collections.abc import Callable, Iterator
from dataclasses import dataclass
from typing import Any


@dataclass(frozen=True)
class Vag:
    metod: str
    sokvag: str
    dependant: Any
    endpoint: Callable[..., Any]


def _beror_pa(dependant: Any, mal: Callable[..., Any]) -> bool:
    for d in getattr(dependant, "dependencies", None) or ():
        if d.call is mal or _beror_pa(d, mal):
            return True
    return False


def _kontexter(rutter: Any) -> Iterator[Any]:
    for r in rutter:
        kontexter = getattr(r, "effective_route_contexts", None)
        if callable(kontexter):
            yield from kontexter()
        elif getattr(r, "dependant", None) is not None:
            yield r


def alla_vagar(app: Any) -> list[Vag]:
    """Varje (metod, sökväg) i appen med sitt dependant-träd."""
    ut: dict[tuple[str, str], Vag] = {}
    for k in _kontexter(app.routes):
        for metod in sorted((getattr(k, "methods", None) or set()) - {"HEAD"}):
            ut.setdefault((metod, k.path), Vag(metod, k.path, k.dependant, k.endpoint))
    return sorted(ut.values(), key=lambda v: (v.sokvag, v.metod))


def kundvagar(app: Any) -> list[Vag]:
    """Vägarna som tar `require_tenant` eller `require_crm_nyckel`, direkt
    eller genom en annan grind. Båda läser rollen och insynen ur rubrikerna.

    `require_mejlratt` anropar `require_tenant` i sin kropp, inte som ett
    beroende, så trädet visar det inte: grinden räknas för sig (mejlvalet,
    avsändarna och egen domän; granskningen av samlat, småsak 4)."""
    from .api.deps import require_crm_nyckel, require_mejlratt, require_tenant

    grindar = (require_tenant, require_crm_nyckel, require_mejlratt)
    return [v for v in alla_vagar(app) if any(_beror_pa(v.dependant, g) for g in grindar)]
