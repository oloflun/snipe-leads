"""Snajps larm om kontomejl: ett mejl, sedan en påminnelse nästa dag.

Anton 2026-12-09: "det räcker med Ett mail, sedan En påminnelse nästa dag".
Förut gick ett larm per kontomejl (tjugo på ett dygn för samma kund), och
spärren som skulle hålla emot satt i processens minne: en omstart, en deploy
eller en andra replik glömde den. Nu står spärren i beslutsloggen
(`ss_decision_log`), där den håller över omstarter och repliker.

Reglerna, per kund:

  - **Larmet** går när ett kontomejl kommer och inget annat kontomejl redan
    ligger i Att hantera (en ny omgång), eller första gången alls. Högst ett
    larm per kund och dygn (Stockholmstid).
  - **Påminnelsen** går en gång, tidigast dagen efter larmet och tidigast
    klockan 08, om kontomejlen fortfarande ligger kvar i Att hantera.
  - Därefter tystnad tills kön är tom och ett nytt kontomejl börjar en ny
    omgång. Kundens egen notis (account_mail) går som förut för varje mejl.
"""

from __future__ import annotations

import logging
from datetime import datetime, timezone
from typing import Any
from zoneinfo import ZoneInfo

logger = logging.getLogger("snajp-support.kontomejl-larm")

STOCKHOLM = ZoneInfo("Europe/Stockholm")
LARM = "kontomejl_larm"
PAMINNELSE = "kontomejl_paminnelse"
#: Påminnelsen väntar till arbetsdagen börjar, inte till midnatt.
PAMINNELSE_FRAN_TIMME = 8


def _dygnets_borjan(nu: datetime) -> datetime:
    return nu.astimezone(STOCKHOLM).replace(hour=0, minute=0, second=0, microsecond=0)


async def larma_om_kontomejl(storage: Any, tenant_id: str, email_id: str, *, nu: datetime | None = None) -> str | None:
    """Anropas för varje nytt kontomejl. Returnerar "larm", "paminnelse" eller None."""
    nu = nu or datetime.now(timezone.utc)
    oppna = await storage.antal_oppna_kontomejl(tenant_id)
    senaste = await storage.senaste_beslut(tenant_id, LARM)
    if senaste is not None and oppna > 1:
        # Omgången pågår: larmet har redan gått. Påminnelsen avgör själv om det är dags.
        return await paminn_om_kontomejl(storage, tenant_id, nu=nu)
    if not await storage.boka_beslut(
        tenant_id, event=LARM, sedan=_dygnets_borjan(nu), detail={"email_id": email_id, "oppna": oppna}
    ):
        return None
    from .prioriterat_mejl import skicka_prioriterat

    await skicka_prioriterat(
        "Mejl om kundens konto hos en leverantör",
        tenant_id=tenant_id,
        vad=f"{oppna or 1} mejl rör kundens eget konto och ligger i Att hantera (senast {email_id}).",
        varfor="Kodregeln för kontomejl (faktura, påminnelse, provperiod, uppsägning med mera). "
        "Ett larm per omgång, och en påminnelse nästa dag om mejlen fortfarande ligger kvar.",
        lank="",
        nyckel=f"{LARM}:{tenant_id}:{_dygnets_borjan(nu).date().isoformat()}",
    )
    return "larm"


async def paminn_om_kontomejl(storage: Any, tenant_id: str, *, nu: datetime | None = None) -> str | None:
    """En påminnelse per omgång, dagen efter larmet, om kontomejlen ligger kvar."""
    nu = nu or datetime.now(timezone.utc)
    if nu.astimezone(STOCKHOLM).hour < PAMINNELSE_FRAN_TIMME:
        return None
    larm = await storage.senaste_beslut(tenant_id, LARM)
    if larm is None or larm >= _dygnets_borjan(nu):
        return None
    oppna = await storage.antal_oppna_kontomejl(tenant_id)
    if oppna == 0:
        return None
    if not await storage.boka_beslut(tenant_id, event=PAMINNELSE, sedan=larm, detail={"oppna": oppna}):
        return None
    from .prioriterat_mejl import skicka_prioriterat

    await skicka_prioriterat(
        "Påminnelse: mejl om kundens konto ligger kvar",
        tenant_id=tenant_id,
        vad=f"{oppna} mejl om kundens eget konto ligger fortfarande i Att hantera.",
        varfor="Larmet gick i går. Det här är den enda påminnelsen för omgången.",
        lank="",
        nyckel=f"{PAMINNELSE}:{tenant_id}:{_dygnets_borjan(nu).date().isoformat()}",
    )
    return "paminnelse"


async def kor_svep(storage: Any, *, nu: datetime | None = None) -> int:
    """Påminnelserna för alla kunder. Returnerar hur många som gick."""
    skickade = 0
    for tenant_id in await storage.list_alla_tenant_ids():
        try:
            if await paminn_om_kontomejl(storage, tenant_id, nu=nu):
                skickade += 1
        except Exception:  # noqa: BLE001 — en kund som fallerar stoppar inte de andra
            logger.exception("Påminnelsen om kontomejl för %s gick inte", tenant_id)
    return skickade
