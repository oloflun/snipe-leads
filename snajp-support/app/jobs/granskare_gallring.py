"""Gallringen av granskarens bilder (den autonoma supportagenten, uppgift 2.3).

Granskarens bilder visar kundens sida och sparas på ärendet i `BILDERNAS_LIVSTID`
(app/granskare/rapport.py, migration 214). Därefter tas de bort och rapporten står kvar.

Jobbet tittar en gång i timmen. Det går så länge `GRANSKARE_PA` är på, och därefter så
länge någon granskning fortfarande bär bilder: att slå av brytaren får aldrig lämna
bilder kvar ogallrade. Med brytaren av och inget kvar slutar jobbet efter första varvet,
och gör då ingenting annat än att fråga lagret en gång. Loggraderna bär bara antal.
"""

from __future__ import annotations

import asyncio
import logging
from typing import Any

from ..granskare.rapport import gallra_bilder
from ..granskare.session import granskare_pa

logger = logging.getLogger("snajp-support.granskare-gallring")

#: Tid mellan två varv.
INTERVALL_SEKUNDER = 3600


async def run_bildgallring(app_state: Any, *, settings: Any = None) -> None:
    from ..config import get_settings

    while True:
        settings_nu = settings or get_settings()
        pa = granskare_pa(settings_nu)
        try:
            utfall = await gallra_bilder(app_state.storage)
        except asyncio.CancelledError:
            raise
        except Exception:  # noqa: BLE001 - gallringen får aldrig fälla tjänsten
            if not pa:
                # Av, och lagret kunde inte fråga (till exempel innan migration 214 körts):
                # då har inga bilder sparats här.
                return
            logger.exception("Gallringen av granskarens bilder föll, försöker igen nästa varv.")
        else:
            if utfall.get("gallrade"):
                logger.info("Granskarens bilder gallrade: %s, kvar: %s.", utfall["gallrade"], utfall.get("kvar"))
            if not pa and not utfall.get("kvar"):
                return
        await asyncio.sleep(INTERVALL_SEKUNDER)
