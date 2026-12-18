"""Användarens huvud läses bara efter nyckelns prövning (K2b).

Granskarens tenant (`api/deps.py: _granskartenant`) sätter `X-Snajp-User` till biljettens
id när nyckeln prövas. Ett beroende som tar huvudet som parameter läses av FastAPI före
sin egen kropp, och ett beroende bredvid nyckelns grind läses före den. Därför: ingen väg
har ett beroende som tar huvudet som parameter, utom `require_mejlratt`, som bara gäller
skrivningar (granskarens session får aldrig skriva) och som nekar ett kundbesök innan
värdet används. Vägens egna parametrar läses efter beroendena och är tillåtna.

Går igenom varje väg i appen, så att en väg som läggs till i morgon prövas utan att
testet ändras.
"""

from __future__ import annotations

from typing import Any

from fastapi import Depends, FastAPI, Header

from app.api.deps import require_mejlratt, require_tenant
from app.main import app
from app.vagregister import alla_vagar

HUVUDET = "x-snajp-user"
TILLATNA = {require_mejlratt}


def _beroenden_som_tar_huvudet(dependant: Any) -> list[Any]:
    ut: list[Any] = []
    for under in getattr(dependant, "dependencies", None) or ():
        if any(str(getattr(f, "alias", "")).lower() == HUVUDET for f in under.header_params):
            ut.append(under.call)
        ut.extend(_beroenden_som_tar_huvudet(under))
    return ut


def _fynd(appen: FastAPI) -> list[str]:
    return sorted(
        f"{v.metod} {v.sokvag}: {getattr(anrop, '__qualname__', repr(anrop))}"
        for v in alla_vagar(appen)
        for anrop in _beroenden_som_tar_huvudet(v.dependant)
        if anrop not in TILLATNA
    )


def test_inget_beroende_tar_anvandarens_huvud_som_parameter():
    assert _fynd(app) == []


def test_provet_ser_ett_beroende_som_tar_huvudet():
    """Provet själv: ett beroende bredvid grinden som tar huvudet fälls."""
    appen = FastAPI()

    async def bredvid(x_snajp_user: str | None = Header(default=None)) -> str | None:
        return x_snajp_user

    @appen.get("/prov")
    async def vag(_a: Any = Depends(bredvid), _t: dict = Depends(require_tenant)) -> dict:
        return {}

    assert _fynd(appen) == ["GET /prov: test_provet_ser_ett_beroende_som_tar_huvudet.<locals>.bredvid"]
