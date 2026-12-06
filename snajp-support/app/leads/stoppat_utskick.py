"""Kundens hinder når Snajp (planen 2026-12-04, P4).

Ett utskick som stoppas av en spärr som beror på kundens egna uppgifter
(`beredskap.SPARR_KRAV`) blir ett plattformsärende, så att Snajp ser vilka
kunder som har fastnat och på vad. Ett ärende per kund, krav och svenskt dygn:
fler stopp samma dygn räknar upp det öppna ärendet med en intern händelse.

Ärendet bär kravet, fältet och sidan där kunden åtgärdar det. Aldrig
mottagaren, ämnet, mejltexten, tråden eller köposten: Snajp behöver veta att
kunden har fastnat, inte vem kunden skulle skriva till.

Kunden ser inte ärendet bland sina egna (kundens lista är rapportörens egna
ärenden, och rapportören här är systemet). Adminytan känner igen det på
rapportören (`ar_stoppat_utskick`) och visar det under Stoppade utskick.

`anmal` kastar aldrig: ett ärende som inte går att skapa får aldrig fälla
sändaren.
"""

from __future__ import annotations

import logging
import uuid
from datetime import datetime, timezone
from typing import Any
from zoneinfo import ZoneInfo

from .beredskap import KRAV, krav_for

logger = logging.getLogger("snajp-support.leads.stoppat_utskick")

#: Systemets rapportör för ärendena. Fast, så att ärendena går att känna igen.
STOPPRAPPORTOR = str(uuid.uuid5(uuid.NAMESPACE_URL, "https://snajp.se/leads/stoppat-utskick"))
STOPPRAPPORTOR_NAMN = "Snajp, utskicken"
#: Ärendets vy (`ss_plattformsarenden.vy`).
VY = "stoppat_utskick"
_KALLA = "stoppat_utskick"
_STOCKHOLM = ZoneInfo("Europe/Stockholm")


def ar_stoppat_utskick(arende: dict[str, Any]) -> bool:
    """Är plattformsärendet ett stoppat utskick (och inte en felrapport)?"""
    return str(arende.get("rapportor_user_id") or "") == STOPPRAPPORTOR


def dag(now: datetime) -> str:
    """Den svenska kalenderdagen: ärendet gäller ett dygn som kunden räknar det."""
    tid = now if now.tzinfo else now.replace(tzinfo=timezone.utc)
    return tid.astimezone(_STOCKHOLM).date().isoformat()


def markning(now: datetime, krav: str) -> str:
    """Köpostens anteckning om att stoppet är anmält i dag (`gate_checks.stopp_anmalt`)."""
    return f"{dag(now)}:{krav}"


def _gjorde(krav: str, idag: str) -> str:
    return f"Utskicken stoppas av kravet {krav} ({idag})."


def _sida(krav: str) -> str:
    sektion = KRAV[krav].sektion if krav in KRAV else None
    return f"/dashboard/installningar/{sektion}" if sektion else "/dashboard"


def _hande(krav: str) -> str:
    k = KRAV.get(krav)
    rubrik = k.rubrik[0] if k else krav
    if k and k.atgardas_av == "snajp":
        vem = "Det är Snajps sak att åtgärda: kunden kan inte göra det själv."
    elif k and k.atgardas_av == "agare":
        vem = "Arbetsytans ägare åtgärdar det under Inställningar."
    else:
        vem = "Kunden åtgärdar det under Inställningar."
    return (
        f"Ett utskick hos kunden stoppades av kravet {krav} ({rubrik}). {vem} "
        "Mottagare, ämne och mejltext står med flit inte här."
    )


async def _handelse(storage: Any, meddelande: str, tenant_id: str) -> None:
    try:
        await storage.log_platform_event(level="warning", source=_KALLA, message=meddelande, tenant_id=tenant_id)
    except Exception:  # noqa: BLE001 — loggen får aldrig fälla sändaren
        logger.warning("%s", meddelande)


async def anmal(storage: Any, tenant_id: str, regel: object, orsak: object, *, now: datetime) -> dict | None:
    """Skapar eller räknar upp ärendet för stoppet. None när stoppet inte beror
    på kundens uppgifter, när kunden saknar arbetsyta (en plattformshändelse
    loggas i stället) eller när något föll. Kastar aldrig."""
    par = krav_for(regel, orsak)
    if par is None:
        return None
    idag = dag(now)
    gjorde = _gjorde(par.krav, idag)
    try:
        from ..crm import supportrapport

        arbetsyta = await supportrapport._arbetsyta(storage, tenant_id)
        tenant = await storage.get_tenant(tenant_id) or {}
        slug = str(tenant.get("slug") or "").strip()
        if not arbetsyta or not slug:
            await _handelse(storage, f"{gjorde} Kunden saknar arbetsyta, så inget ärende skapades.", tenant_id)
            return None
        for _ in range(3):
            oppet = await storage.hitta_oppet_plattformsarende(
                rapportor_user_id=STOPPRAPPORTOR, kund_workspace_id=arbetsyta, kund_tenant_slug=slug, gjorde=gjorde
            )
            if oppet is None:
                break
            andrat = await storage.andra_plattformsarende(
                oppet["id"], status=oppet["status"], kraver_status=(oppet["status"],),
                handelse={"typ": "stoppat_utskick", "synlig_for_kund": False, "aktor": "system",
                          "meddelande": "Ännu ett utskick stoppades av samma krav."},
            )
            if andrat is not None:
                return oppet
        else:
            return None

        from ..api.schemas import PlattformsarendeRequest

        falt = PlattformsarendeRequest(
            rapportor_user_id=STOPPRAPPORTOR, rapportor_namn=STOPPRAPPORTOR_NAMN, kund_workspace_id=arbetsyta,
            kund_tenant_slug=slug, vy=VY, roll="system", besok_av_admin=False, sida=_sida(par.krav),
            gjorde=gjorde, hande=_hande(par.krav), vantade="Att kundens utskick går.",
        ).model_dump()
        return await storage.skapa_plattformsarende(falt, aktor="system", synlig_for_kund=False)
    except Exception as fel:  # noqa: BLE001 — ärendet får aldrig fälla sändaren
        logger.warning("Ärendet om ett stoppat utskick kunde inte skapas (%s).", type(fel).__name__)
        return None
