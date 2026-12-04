"""Vem som når Snajp CRM: tillägget, eller en provperiod som inte gått ut.

Antons svar 2026-11-26: CRM:et är ett tillägg, med fri tillgång under
provperioden. Tillägget är nyckeln `crm` på arbetsytan (workspaces.addons,
migration 161) och provperioden är workspaces.trial_slut (migration 074).
Provperioden räknas när CRM_OPPEN är på, vilket den är som standard sedan
Antons besked 2026-12-04 ("ska ingå under provperiod"). CRM_OPPEN=0 stänger
provperiodens väg igen (SEC-15/REL-23 2026-11-29).

Grinden sitter i backenden och inte bara i webben, till skillnad från
tillägget leadslistor: CRM:et har ett publikt API som nås med en nyckel utan
att passera webben, och en grind som bara fanns i webben hade inte gällt där.

En kund utan kopplad arbetsyta når INTE CRM:et (2026-11-30, handoffen § 5).
Förut släpptes den igenom, som i `require_bookkeeping_tenant`, med skälet att
det där inte finns något tillägg att läsa. Det gick att utnyttja: demonyckeln
står som standardvärde i källkoden och hör till demokunden, som saknar
arbetsyta, så vem som helst kunde skapa CRM-nycklar, skriva bolag och personer
och registrera webhooks där. En kund som lagts upp med skript, eller vars
arbetsyta tagits bort, hade också hela CRM:et utan tillägget. CRM:et är nytt:
ingen kund från före arbetsytorna har haft det, så ingen tappar något.

Undantaget är uttryckligt: `CRM_UTAN_ARBETSYTA` räknar upp de kunder (id eller
slug, kommaseparerat) som ska nå CRM:et utan arbetsyta. Demokunden går aldrig
att undanta, och demonyckeln avvisas dessutom redan i `require_crm_nyckel`.

Svaret sparas en minut per kund, så att ett API som tar 600 anrop i minuten
inte gör 600 uppslag.
"""

from __future__ import annotations

import time
from datetime import date, datetime, timezone
from typing import Any

TILLAGG = "crm"
_SEKUNDER = 60.0
_sparat: dict[str, tuple[float, bool]] = {}


def nollstall() -> None:
    """Glömmer sparade svar. Anropas när ett tillägg ändras, och i tester."""
    _sparat.clear()


def _datum(varde: Any) -> date | None:
    if isinstance(varde, datetime):
        return varde.date()
    if isinstance(varde, date):
        return varde
    try:
        return date.fromisoformat(str(varde)[:10]) if varde else None
    except ValueError:
        return None


def avgor(grund: dict[str, Any] | None, idag: date, *, oppen: bool = False, undantagen: bool = False) -> bool:
    """Regeln, utan databas: `grund` är arbetsytans tillägg och provperiodens
    sista dag, eller None när kunden saknar arbetsyta. Utan arbetsyta är svaret
    nej, om kunden inte är uttryckligt undantagen (`CRM_UTAN_ARBETSYTA`).
    Provperioden räknas bara när CRM:et är öppnat för kunderna (`oppen`,
    CRM_OPPEN=1; SEC-15)."""
    if grund is None:
        return undantagen
    if TILLAGG in (grund.get("addons") or []):
        return True
    slut = _datum(grund.get("trial_slut"))
    return oppen and slut is not None and slut >= idag


async def grund(storage: Any, tenant_id: str) -> dict[str, Any] | None:
    """Arbetsytans tillägg och provperiod. Oskopad läsning, samma väg och
    samma policy som `get_tenant_products` (064): `workspaces` bär
    workspace-RLS, och en tenant-skopad anslutning ser noll rader. Den
    tidigast skapade arbetsytan vinner när flera delar kund."""
    if hasattr(storage, "pool") and hasattr(storage, "_scoped"):
        async with storage.pool.acquire() as conn:
            rad = await conn.fetchrow(
                "select addons, trial_slut from workspaces where ss_tenant_id = $1 "
                "order by created_at limit 1", tenant_id)
        return None if rad is None else {"addons": list(rad["addons"] or []), "trial_slut": rad["trial_slut"]}
    return getattr(storage, "_crm_tillgang", {}).get(str(tenant_id))


async def har_tillgang(storage: Any, tenant_id: str) -> bool:
    nyckel = str(tenant_id)
    nu = time.monotonic()
    traff = _sparat.get(nyckel)
    if traff and nu - traff[0] < _SEKUNDER:
        return traff[1]
    from ..config import DEFAULT_TENANT_ID, SNAJP_TENANT_ID, get_settings

    if nyckel == SNAJP_TENANT_ID:
        # Snajps egen arbetsyta, där plattformsadmin arbetar: vi använder vår egen
        # produkt, och Data ska alltid finnas där (Anton 2026-12-04: "varför Data-fliken
        # inte syns för Admin").
        _sparat[nyckel] = (nu, True)
        return True
    installningar = get_settings()
    arbetsyta = await grund(storage, nyckel)
    undantagen = False
    if arbetsyta is None and nyckel != DEFAULT_TENANT_ID:
        undantagen = await _undantagen(storage, nyckel, installningar.crm_utan_arbetsyta)
    svar = avgor(arbetsyta, datetime.now(timezone.utc).date(), oppen=installningar.crm_oppen, undantagen=undantagen)
    _sparat[nyckel] = (nu, svar)
    return svar


async def _undantagen(storage: Any, tenant_id: str, ratt: str | None) -> bool:
    """Står kunden i `CRM_UTAN_ARBETSYTA`, på id eller slug?"""
    undantag = {d.strip().lower() for d in (ratt or "").split(",") if d.strip()}
    if not undantag:
        return False
    if tenant_id.lower() in undantag:
        return True
    tenant = await storage.get_tenant(tenant_id)
    slug = str((tenant or {}).get("slug") or "").strip().lower()
    return bool(slug) and slug in undantag
