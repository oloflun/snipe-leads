"""Ändringar i värdens kalender kommer tillbaka genom avläsning (planen 2026-12-04, del F steg 8).

Var femtonde minut läses Snajps EGNA händelser för aktiva möten: flyttad tid,
borttagen händelse, och om prospektet tackat ja eller nej. Utfallet skrivs på
mötet av leads/moten.py (`vid_kalenderandring`, INV-MOTE-002). Inget annat i
kalendern läses, och inget av det går till en språkmodell.

Avläsning och inte leverantörens prenumerationer: de kräver förnyelse och en
publik mottagare, och väntar tills antalet möten kräver det.

Ingenting läses i en spegel (development har inga riktiga kalendrar) eller hos
en kund i testläge.
"""

from __future__ import annotations

import logging
from datetime import datetime, timedelta, timezone
from typing import Any

from .. import testlage
from ..leads import moten
from . import koppling, leverantor
from .leverantor import AvvisadNyckel

logger = logging.getLogger("snajp-support.kalender.avlasning")

#: Hur ofta sändarens varv läser av.
INTERVALL_SEKUNDER = 900
#: Lägen där händelsen kan ändras av någon annan än Snajp.
LAGEN = ("inbjuden", "accepterad", "ombokas")
#: Möten som redan passerat läses av ett dygn till, sedan inte.
EFTERSLAP = timedelta(days=1)


async def las_av_kund(storage: Any, tenant_id: str, *, nu: datetime) -> list[dict[str, Any]]:
    utfall: list[dict[str, Any]] = []
    if await testlage.ar_testlage(storage, tenant_id):
        return utfall
    for mote in await storage.list_moten(tenant_id, lagen=list(LAGEN), fran=nu - EFTERSLAP):
        if not mote.get("extern_id") or not mote.get("vard_user_id"):
            continue
        rad = await koppling.aktiv_for(storage, tenant_id, str(mote["vard_user_id"]))
        if rad is None or rad["leverantor"] != mote.get("extern_leverantor"):
            continue
        try:
            nyckel = await koppling.atkomst(storage, tenant_id, rad, nu=nu)
            handelse = await leverantor.hamta(rad["leverantor"]).las_handelse(nyckel, str(mote["extern_id"]))
        except (AvvisadNyckel, koppling.Kopplingsfel):
            aktuell = await storage.get_kalenderkoppling(tenant_id, str(rad["id"]))
            if aktuell and aktuell["lage"] == "aktiv":
                await koppling.markera_behover_kopplas_om(storage, tenant_id, aktuell)
            continue
        except Exception as fel:  # noqa: BLE001 — nästa varv försöker igen
            logger.warning("Avläsningen av möte %s föll (%s)", mote["id"], type(fel).__name__)
            continue
        if handelse is None:
            continue
        andrat = await moten.vid_kalenderandring(storage, tenant_id, mote, handelse)
        if andrat:
            utfall.append({"mote": str(mote["id"]), "andrat": andrat})
    return utfall


async def las_av(storage: Any, *, nu: datetime | None = None) -> list[dict[str, Any]]:
    """Ett varv över alla kunder. En kund som fallerar stoppar inte de andra."""
    nu = nu or datetime.now(timezone.utc)
    try:
        if await storage.spegel_info():
            return []
    except Exception:  # noqa: BLE001 — okänd markör: läs inget
        return []
    utfall: list[dict[str, Any]] = []
    for tenant in await storage.list_tenants():
        try:
            for rad in await las_av_kund(storage, tenant["id"], nu=nu):
                utfall.append({"tenant": tenant.get("slug"), **rad})
        except Exception:  # noqa: BLE001
            logger.exception("Avläsningen av kalendrarna hos %s föll", tenant.get("slug"))
    return utfall
