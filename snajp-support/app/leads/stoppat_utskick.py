"""Kundens hinder når Snajp (planen 2026-12-04, P4).

Ett utskick som stoppas av en spärr som beror på kundens egna uppgifter
(`beredskap.SPARR_KRAV`) blir ett plattformsärende, så att Snajp ser vilka
kunder som har fastnat och på vad.

Ett öppet ärende per kund och krav (granskningen 2026-12-06, M2 och A3; förut
ett per kund, krav och dygn). Ärendet räknar stoppen och dygnen i `lage`
(`storage.rakna_upp_stopp`), med högst en intern händelse per nytt dygn, inte
en per klick (S3). Det stängs av sig självt när kravet är uppfyllt: när
beredskapen läses och säger det (`stang_uppfyllda`, anropas från
`beredskap.utskicksberedskap`), eller när kundens nästa utskick går ut
(scheduler). Ett nytt stopp efter det blir ett nytt ärende.

Ärendet bär kravet, fältet och sidan där kunden åtgärdar det. Aldrig
mottagaren, ämnet, mejltexten, tråden eller köposten: Snajp behöver veta att
kunden har fastnat, inte vem kunden skulle skriva till.

Kunden ser inte ärendet bland sina egna (kundens lista är rapportörens egna
ärenden, och rapportören här är systemet). Adminytan känner igen det på
rapportören (`ar_stoppat_utskick`) och visar det under Stoppade utskick.

`anmal` och `stang_uppfyllda` kastar aldrig: ett ärende som inte går att
skapa eller stänga får aldrig fälla sändaren eller beredskapen.
"""

from __future__ import annotations

import asyncio
import logging
import time
import uuid
from collections.abc import Iterable
from datetime import datetime, timezone
from typing import Any
from zoneinfo import ZoneInfo

from .beredskap import KRAV, SPARR_KRAV, krav_for

logger = logging.getLogger("snajp-support.leads.stoppat_utskick")

#: Systemets rapportör för ärendena. Fast, så att ärendena går att känna igen.
STOPPRAPPORTOR = str(uuid.uuid5(uuid.NAMESPACE_URL, "https://snajp.se/leads/stoppat-utskick"))
STOPPRAPPORTOR_NAMN = "Snajp, utskicken"
#: Ärendets vy (`ss_plattformsarenden.vy`).
VY = "stoppat_utskick"
_KALLA = "stoppat_utskick"
_STOCKHOLM = ZoneInfo("Europe/Stockholm")

#: Kraven ett stoppat utskick kan bero på, i SPARR_KRAV:s ordning.
STOPPKRAV: tuple[str, ...] = tuple(dict.fromkeys(par.krav for par in SPARR_KRAV))

#: Lägen där ett ärende visas som avslutat fast `hitta_oppet_plattformsarende`
#: räknar det som öppet (bara `stangd` utesluts där): räknas inte upp.
_AVSLUTADE = ("i_main", "kund_godkand", "stangd")

STANGT_SKAL = "Kravet är uppfyllt: ärendet stängdes av sig självt."

#: Ett lås per kund och krav i processen: sändaren och ett klick samtidigt gav
#: förut två ärenden (granskningen 2026-12-06). Nyckeln bär händelseloopen, eftersom
#: ett asyncio-lås hör till den loop det först väntades i.
_LAS: dict[tuple[int, str, str], asyncio.Lock] = {}


def _las(tenant_id: str, krav: str) -> asyncio.Lock:
    return _LAS.setdefault((id(asyncio.get_running_loop()), str(tenant_id), krav), asyncio.Lock())

#: Kunder vars öppna ärenden nyss prövats och inga fanns, med tiden: beredskapen
#: läses vid varje vy, och en kund utan öppna ärenden ska inte kosta frågor
#: varje gång. `anmal` tar bort kunden. Efter TOMT_GILTIGT_SEKUNDER prövas igen
#: (en annan process kan ha skapat ett ärende).
_TOMMA: dict[tuple[int, str], float] = {}
TOMT_GILTIGT_SEKUNDER = 600.0


def ar_stoppat_utskick(arende: dict[str, Any]) -> bool:
    """Är plattformsärendet ett stoppat utskick (och inte en felrapport)?"""
    return str(arende.get("rapportor_user_id") or "") == STOPPRAPPORTOR


def dag(now: datetime) -> str:
    """Den svenska kalenderdagen: dygnen räknas som kunden räknar dem."""
    tid = now if now.tzinfo else now.replace(tzinfo=timezone.utc)
    return tid.astimezone(_STOCKHOLM).date().isoformat()


def markning(now: datetime, krav: str) -> str:
    """Köpostens anteckning om att stoppet är anmält i dag (`gate_checks.stopp_anmalt`)."""
    return f"{dag(now)}:{krav}"


def _gjorde(krav: str) -> str:
    return f"Utskicken stoppas av kravet {krav}."


def krav_ur_gjorde(gjorde: str) -> str | None:
    """Kravet ur ärendets `gjorde`, också i den äldre formen med dagen."""
    for krav in STOPPKRAV:
        if gjorde.startswith(f"Utskicken stoppas av kravet {krav}.") or gjorde.startswith(
            f"Utskicken stoppas av kravet {krav} ("
        ):
            return krav
    return None


def stoppvy(arende: dict[str, Any]) -> dict[str, Any] | None:
    """Adminens bild av ett stoppat utskick: kravet med beredskapens egen rubrik
    (inte en kopia i ytan) och räknarna. None för andra ärenden."""
    if not ar_stoppat_utskick(arende):
        return None
    krav = krav_ur_gjorde(str(arende.get("gjorde") or ""))
    lage = arende.get("lage") if isinstance(arende.get("lage"), dict) else {}
    k = KRAV.get(krav or "")
    skapad = dag(arende["created_at"]) if isinstance(arende.get("created_at"), datetime) else None
    return {
        "krav": krav,
        "rubrik": {"sv": k.rubrik[0], "en": k.rubrik[1]} if k else None,
        "antal": int(lage.get("stopp_antal") or 1),
        "dygn": int(lage.get("stopp_dygn") or 1),
        "forst": lage.get("stopp_forst") or skapad,
        "senast": lage.get("stopp_senast") or skapad,
    }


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
        f"Kundens utskick stoppas av kravet {krav} ({rubrik}). {vem} "
        "Ärendet räknar stoppen och dygnen och stängs av sig självt när kravet är uppfyllt. "
        "Mottagare, ämne och mejltext står med flit inte här."
    )


async def _handelse(storage: Any, meddelande: str, tenant_id: str) -> None:
    try:
        await storage.log_platform_event(level="warning", source=_KALLA, message=meddelande, tenant_id=tenant_id)
    except Exception:  # noqa: BLE001 — loggen får aldrig fälla sändaren
        logger.warning("%s", meddelande)


async def _kunden(storage: Any, tenant_id: str) -> tuple[str | None, str]:
    from ..crm import supportrapport

    arbetsyta = await supportrapport._arbetsyta(storage, tenant_id)
    tenant = await storage.get_tenant(tenant_id) or {}
    return arbetsyta, str(tenant.get("slug") or "").strip()


async def anmal(storage: Any, tenant_id: str, regel: object, orsak: object, *, now: datetime) -> dict | None:
    """Skapar ärendet för stoppet, eller räknar upp det öppna för samma kund och
    krav. Returnerar ärendet ({id, nummer, status} eller hela), None när stoppet
    inte beror på kundens uppgifter, när kunden saknar arbetsyta (en
    plattformshändelse loggas i stället) eller när något föll. Kastar aldrig."""
    par = krav_for(regel, orsak)
    if par is None:
        return None
    idag = dag(now)
    gjorde = _gjorde(par.krav)
    _TOMMA.pop((id(storage), str(tenant_id)), None)
    try:
        async with _las(tenant_id, par.krav):
            arbetsyta, slug = await _kunden(storage, tenant_id)
            if not arbetsyta or not slug:
                await _handelse(storage, f"{gjorde} Kunden saknar arbetsyta, så inget ärende skapades.", tenant_id)
                return None
            oppet = await storage.hitta_oppet_plattformsarende(
                rapportor_user_id=STOPPRAPPORTOR, kund_workspace_id=arbetsyta, kund_tenant_slug=slug, gjorde=gjorde
            )
            if oppet is not None and oppet["status"] not in _AVSLUTADE:
                raknat = await storage.rakna_upp_stopp(oppet["id"], dag=idag)
                if raknat is not None:
                    if int(raknat.get("stopp_idag") or 0) == 1:
                        # Högst en händelse per dygn (S3): det nya dygnet, inte varje klick.
                        await storage.andra_plattformsarende(
                            oppet["id"], status=oppet["status"], kraver_status=(oppet["status"],),
                            handelse={"typ": "stoppat_utskick", "synlig_for_kund": False, "aktor": "system",
                                      "meddelande": f"Utskicken stoppades igen {idag}."},
                        )
                    return oppet

            from ..api.schemas import PlattformsarendeRequest

            falt = PlattformsarendeRequest(
                rapportor_user_id=STOPPRAPPORTOR, rapportor_namn=STOPPRAPPORTOR_NAMN, kund_workspace_id=arbetsyta,
                kund_tenant_slug=slug, vy=VY, roll="system", besok_av_admin=False, sida=_sida(par.krav),
                gjorde=gjorde, hande=_hande(par.krav), vantade="Att kundens utskick går.",
            ).model_dump()
            # Räknarna (inte kundens lägesbild: ett stoppat utskick har ingen).
            falt["lage"] = {"stopp_antal": 1, "stopp_dygn": 1, "stopp_idag": 1, "stopp_forst": idag, "stopp_senast": idag}
            return await storage.skapa_plattformsarende(falt, aktor="system", synlig_for_kund=False)
    except Exception as fel:  # noqa: BLE001 — ärendet får aldrig fälla sändaren
        logger.warning("Ärendet om ett stoppat utskick kunde inte skapas (%s).", type(fel).__name__)
        return None


async def stang_uppfyllda(storage: Any, tenant_id: str, uppfyllda: Iterable[str]) -> list[str]:
    """Stänger kundens öppna ärenden för kraven i `uppfyllda`, med en intern
    händelse. Returnerar de stängda ärendenas nummer. Kastar aldrig."""
    krav = [k for k in dict.fromkeys(uppfyllda) if k in STOPPKRAV]
    tenant = str(tenant_id)
    if not krav:
        return []
    provad = _TOMMA.get((id(storage), tenant))
    if provad is not None and time.monotonic() - provad < TOMT_GILTIGT_SEKUNDER:
        return []
    stangda: list[str] = []
    try:
        arbetsyta, slug = await _kunden(storage, tenant)
        if not arbetsyta or not slug:
            return []
        kvar = False
        for nyckel in STOPPKRAV:
            oppet = await storage.hitta_oppet_plattformsarende(
                rapportor_user_id=STOPPRAPPORTOR, kund_workspace_id=arbetsyta, kund_tenant_slug=slug,
                gjorde=_gjorde(nyckel),
            )
            if oppet is None or oppet["status"] in _AVSLUTADE:
                continue
            if nyckel not in krav:
                kvar = True
                continue
            async with _las(tenant, nyckel):
                andrat = await storage.andra_plattformsarende(
                    oppet["id"], status="stangd", kraver_status=(oppet["status"],),
                    handelse={"typ": "status", "synlig_for_kund": False, "aktor": "system", "meddelande": STANGT_SKAL},
                )
            if andrat is not None:
                stangda.append(str(oppet.get("nummer") or oppet["id"]))
            else:
                kvar = True
        if not kvar:
            _TOMMA[(id(storage), tenant)] = time.monotonic()
    except Exception as fel:  # noqa: BLE001 — stängningen får aldrig fälla beredskapen eller sändaren
        logger.warning("Ärendena om stoppade utskick kunde inte prövas (%s).", type(fel).__name__)
    return stangda
