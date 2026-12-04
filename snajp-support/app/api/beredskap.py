"""Redo att skicka (planen 2026-12-04, P1, docs/plan-buddy/p1.md).

* `GET /api/leads/beredskap`: vad som saknas innan kundens leadsmejl kan gå ut
  (app/leads/beredskap.py). Kom igång, Godkänn-knappen och felraden läser den.

Kundens nyckel (`require_tenant`). Läsning, inget skrivs.
"""

from __future__ import annotations

from fastapi import APIRouter, Depends, Query, Request

from .. import testlage
from ..leads.beredskap import utskicksberedskap
from .deps import require_tenant

router = APIRouter()


@router.get("/api/leads/beredskap")
async def beredskap(
    request: Request,
    mottagare: str | None = Query(default=None, max_length=320),
    tenant: dict = Depends(require_tenant),
) -> dict:
    """Kraven för kundens utskick. Med `mottagare` säger varje krav i `galler`
    om det stoppar just den adressen."""
    adress = (mottagare or "").strip() or None
    return await utskicksberedskap(
        request.app.state.storage,
        tenant["tenant_id"],
        slug=testlage.slug_ur(tenant),
        mottagare=adress,
    )
