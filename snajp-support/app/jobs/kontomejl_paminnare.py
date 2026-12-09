"""Påminnelsen om kontomejl som ligger kvar (app/notifications/kontomejl_larm.py).

Larmet går när kontomejlet kommer; påminnelsen dagen efter måste gå också hos
en kund som inte får något nytt mejl, och därför finns ett svep. Spärren står
i beslutsloggen, så ett extra varv eller en andra replik skickar ingenting
dubbelt.
"""

from __future__ import annotations

import asyncio
import logging
from typing import Any

from ..config import get_settings
from ..notifications.kontomejl_larm import kor_svep

logger = logging.getLogger("snajp-support.kontomejl-paminnare")


async def run_kontomejl_paminnare(app_state: Any) -> None:
    intervall = max(get_settings().kontomejl_paminnelse_sekunder, 300)
    logger.info("Påminnelsen om kontomejl aktiv: var %s sekund.", intervall)
    while True:
        try:
            skickade = await kor_svep(app_state.storage)
            if skickade:
                logger.info("Påminnelsen om kontomejl gick till %s kund(er).", skickade)
        except asyncio.CancelledError:
            raise
        except Exception:  # noqa: BLE001 — påminnaren får aldrig dö
            logger.exception("Oväntat fel i påminnelsen om kontomejl, fortsätter nästa varv.")
        await asyncio.sleep(intervall)
