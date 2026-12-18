"""Granskarsessionens två vägar (uppgift 2.1, app/granskare/session.py).

- `POST /api/granskare/inlos`: webben löser in en biljett åt granskarens webbläsare. Bara
  med master-nyckeln, som bara webbservern har, och biljetten i huvudet `X-Snajp-Biljett`:
  aldrig i adressen, där den hade hamnat i loggar.
- `GET /api/granskare/session`: webben frågar vad en sessionsnyckel gäller (ärendet,
  kunden och tiden). Nyckeln går som `X-API-Key`, som kundens egen nyckel annars gör.
  Svaret bär också ärendets arbetsyta (namnet, produkterna och tilläggen) och rapportörens
  roll och insyn, som webbens layout ritar kundens sidor med vid varje sida (K2).

Båda svarar 404 när brytaren GRANSKARE_PA är av, och samma 401 för varje biljett eller
session som inte gäller, så att svaret aldrig säger varför.
"""

from __future__ import annotations

from fastapi import APIRouter, Depends, Header, HTTPException, Request, Response

from ..granskare import session as granskarsession
from .deps import require_api_key, require_master_key

router = APIRouter()


def _avstangd() -> HTTPException:
    return HTTPException(status_code=404, detail="Sidan finns inte.")


def _galler_inte() -> HTTPException:
    return HTTPException(status_code=401, detail=dict(granskarsession.GALLER_INTE))


@router.post("/api/granskare/inlos")
async def losa_in_biljett(
    request: Request,
    response: Response,
    x_snajp_biljett: str | None = Header(default=None),
    _master: dict = Depends(require_master_key),
) -> dict:
    if not granskarsession.granskare_pa():
        raise _avstangd()
    utfall = await granskarsession.losa_in(request.app.state.storage, x_snajp_biljett)
    if utfall is None:
        raise _galler_inte()
    response.headers["Cache-Control"] = "no-store"
    return {
        "session": utfall["session"],
        "giltig_till": utfall["giltig_till"],
        "biljett_id": utfall["biljett_id"],
        "arende_id": utfall["arende_id"],
        "kund_workspace_id": utfall["kund_workspace_id"],
        "kund_tenant_slug": utfall["kund_tenant_slug"],
    }


@router.get("/api/granskare/session")
async def granskarsessionen(
    request: Request, response: Response, tenant: dict = Depends(require_api_key)
) -> dict:
    if not granskarsession.granskare_pa():
        raise _avstangd()
    sessionen = tenant.get("granskare")
    if not sessionen:
        # En vanlig kundnyckel eller master-nyckeln: vägen finns inte för dem.
        raise _avstangd()
    response.headers["Cache-Control"] = "no-store"
    return {
        "biljett_id": sessionen["biljett_id"],
        "arende_id": sessionen["arende_id"],
        "kund_workspace_id": sessionen["kund_workspace_id"],
        "kund_tenant_slug": sessionen["kund_tenant_slug"],
        "giltig_till": sessionen["giltig_till"],
        # Rapportörens roll och insyn, som webbens tillstånd ritar med (resten av K2).
        "rapportor": sessionen["rapportor"],
        "arbetsyta": await granskarsession.arbetsyta(
            request.app.state.storage,
            {"tenant_id": tenant["tenant_id"], "kund_workspace_id": sessionen["kund_workspace_id"]},
        ),
    }
