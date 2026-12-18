"""Den kodande agentens dirigent som bakgrundsjobb (planen 2026-12-13, uppgift 1.9).

En runda (`app.ka.dirigent.kor`) var `KA_POLL_SEKUNDER`. Jobbet startas i backendens
uppstart bara bakom tre grindar, alla av som standard i varje miljö:

* `KA_PA` är sann,
* `KA_POLL_SEKUNDER` är över noll,
* alla riktiga motparter är inställda (`motparter.riktiga_motparter`).

Pausen, taken och säkringen läses av dirigenten själv varje runda (migration 212), så
att plattformsadmin kan pausa agenten utan en driftsättning. Loggraderna bär bara
ärendenummer, varv och lägen, aldrig kundens text.
"""

from __future__ import annotations

import asyncio
import logging
from typing import Any

from .. import omfang
from ..ka import dirigent

logger = logging.getLogger("snajp-support.ka-dirigent")

#: Kortaste tid mellan två rundor, oavsett inställningen.
MINSTA_SEKUNDER = 30


async def run_ka_dirigent(app_state: Any) -> None:
    from ..config import get_settings

    settings = get_settings()
    intervall = max(int(getattr(settings, "ka_poll_sekunder", 0) or 0), MINSTA_SEKUNDER)
    logger.info("Den kodande agentens dirigent aktiv: var %s sekund.", intervall)
    while True:
        try:
            for rad in await dirigent.kor(app_state.storage, app_state.ka_motparter, settings=settings):
                logger.info("Dirigenten: %s", rad)
        except asyncio.CancelledError:
            raise
        except Exception:  # noqa: BLE001 - dirigenten får aldrig dö
            logger.exception("Oväntat fel i dirigentens runda, fortsätter nästa varv.")
        await asyncio.sleep(intervall)


def starta_ka_dirigent(app_state: Any, settings: Any) -> asyncio.Task | None:
    """Startar jobbet när alla tre grindarna är öppna, annars None. Motparterna sparas på
    `app_state.ka_motparter`, så att jobbet och testerna använder samma."""
    from ..ka.motparter import riktiga_motparter, saknade_motparter

    if not getattr(settings, "ka_pa", False):
        return None
    if int(getattr(settings, "ka_poll_sekunder", 0) or 0) <= 0:
        logger.warning("KA_PA är på men KA_POLL_SEKUNDER är 0 eller osatt: dirigenten startas inte.")
        return None
    motparter = riktiga_motparter(settings)
    if motparter is None:
        saknas = ", ".join(saknade_motparter(settings)) or "okänt"
        logger.warning("KA_PA och KA_POLL_SEKUNDER är satta men motparternas inställningar saknas (%s): "
                       "dirigenten startas inte.", saknas)
        return None
    if getattr(settings, "granskare_pa", False) is True and motparter.fangst is None:
        logger.warning("GRANSKARE_PA är på men GRANSKARE_URL eller GRANSKARE_NYCKEL saknas eller är felformad: "
                       "varje granskning blir en överlämning till en människa.")
    app_state.ka_motparter = motparter
    return asyncio.create_task(omfang.bakgrund(run_ka_dirigent(app_state)))
