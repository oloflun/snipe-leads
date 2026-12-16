"""Granskningens start: biljetten, fångsten och rapporten i följd (K3, planen 2026-12-13,
uppgift 2.1 till 2.3).

## Vad som händer

Dirigenten (`ka/dirigent.py:_sortera`) anropar `granska` för ett ärende i `mottagen` som
ännu inte har någon granskning. Här:

1. räknas sidans adress fram: appens ursprung i den här miljön (`PUBLIK_BAS_URL`) och
   ärendets sökväg. Läget läses alltid i den miljö kunden använder (uppgift 2.5).
2. utfärdas en biljett för ärendet och dess arbetsyta (`session.utfarda_biljett`), giltig
   tio minuter och en gång.
3. anropas fångsten (`ka/motparter.py:Fangsten`) med adressen och biljetten.
4. skriver rapporten sin granskning (`rapport.skriv_rapport`): modellsteget utan verktyg på
   Vertex i EU, och bilderna på ärendet med gallring.

## Aldrig en väntan för evigt

Faller något av stegen sparas ändå en granskning, med utfallet överlämning och sitt skäl.
Saknas adressen, biljetten, fångsten eller fångstens svar är skälet `fangsten_foll`, och
rapporten sparar då bara kodens fält. Faller rapportsteget självt är skälet `modellen_foll`.
Sorteringen läser en överlämning som oklar och lämnar ärendet till en människa.

## Kundens data

Fångstens svar är kundens data. Det lämnas bara till rapporten, vars modellsteg är den väg
uppgift 2.3 prövar (Vertex i EU), och sparas inte utöver rapportens fält och bilderna.
Biljetten och svaret loggas aldrig: loggen här bär bara ärendets nummer och en kod.

## Svarspaketet

Med `KA_MASKNING_PA` på (utöver `GRANSKARE_PA`) byggs svarspaketet i samma steg, ur samma
fångst (`svarspaket.bygg_svarspaket`, uppgift 3.4): svaren sidan fick, i samma form och med
påhittade värden. Bara paketet sparas med granskningen (migration 218), aldrig svaren.
Dirigenten lägger det i uppdraget till den kodande agenten. Går paketet inte att bygga
sparas granskningen utan paket: rapporten väntar aldrig på det.
"""

from __future__ import annotations

import logging
import re
from datetime import datetime, timezone
from typing import Any
from urllib.parse import urlsplit

from . import rapport
from .session import GranskareAv, utfarda_biljett
from .svarspaket import bygg_svarspaket

log = logging.getLogger(__name__)

#: Ärendets sida är en sökväg utan frågedel (schemas.py, `_bara_sokvag`). Prövas igen här.
_SOKVAG = re.compile(r"^/(?!/)[^\s?#]*$")


def svarspaket_pa(settings: Any) -> bool:
    """Byggs och skickas svarspaketet? Bara med både `GRANSKARE_PA` och `KA_MASKNING_PA` på."""
    return getattr(settings, "granskare_pa", False) is True and getattr(settings, "ka_maskning_pa", False) is True


def _paketet(settings: Any, fangstens_svar: Any, nummer: Any) -> dict[str, Any] | None:
    if fangstens_svar is None or not svarspaket_pa(settings):
        return None
    try:
        return bygg_svarspaket(fangstens_svar, settings=settings)
    except GranskareAv:
        return None
    except Exception:  # noqa: BLE001 - ett paket som inte går att bygga hindrar aldrig rapporten
        log.warning("Granskningen av %s: svarspaketet kunde inte byggas.", nummer)
        return None


def adress_for(ursprung: Any, sida: Any) -> str | None:
    """Adressen fångsten öppnar: ursprunget och ärendets sökväg. None när ursprunget saknas
    eller inte är http eller https med en värd och utan inloggning i adressen, eller när sidan
    inte är en sökväg. Samma regel för kundens miljö (`sidans_adress`) och förhandsmiljön
    (slutkontrollen, uppgift 8.1b)."""
    sida = str(sida or "")
    if not _SOKVAG.match(sida):
        return None
    try:
        bas = urlsplit(str(ursprung or "").strip())
    except ValueError:
        return None
    if bas.scheme not in ("http", "https") or not bas.hostname or bas.username or bas.password:
        return None
    return f"{bas.scheme}://{bas.netloc}{sida}"


def sidans_adress(settings: Any, sida: Any) -> str | None:
    """Adressen fångsten öppnar: appens ursprung ur `PUBLIK_BAS_URL` och ärendets sökväg. None
    när ursprunget saknas eller inte är http eller https, eller när sidan inte är en sökväg."""
    return adress_for(getattr(settings, "publik_bas_url", ""), sida)


async def granska(
    storage: Any,
    arende: dict[str, Any],
    fangst: Any,
    *,
    settings: Any,
    nu: datetime | None = None,
    modell: rapport.Modell | None = None,
) -> dict[str, Any]:
    """Granskningen av ärendet, sparad: en rapport eller en överlämning med skälet. Fäller
    bara när granskningen inte går att spara alls (lagret föll): då görs den om nästa runda."""
    nu = nu or datetime.now(timezone.utc)
    nummer = arende.get("nummer")
    fangstens_svar: Any = None
    adress = sidans_adress(settings, arende.get("sida"))
    if fangst is None:
        log.warning("Granskningen av %s: fångsten är inte inställd.", nummer)
    elif adress is None:
        log.warning("Granskningen av %s: sidans adress kunde inte räknas fram.", nummer)
    else:
        try:
            biljett = await utfarda_biljett(storage, arende_id=str(arende["id"]),
                                            arbetsyta=str(arende.get("kund_workspace_id") or ""),
                                            settings=settings, nu=nu)
            fangstens_svar = await fangst.fanga(adress=adress, biljett=biljett)
        except Exception as fel:  # noqa: BLE001 - ingen fångst blir en överlämning, aldrig en väntan
            kod = getattr(fel, "skal", None) or getattr(fel, "kod", None) or type(fel).__name__
            log.warning("Granskningen av %s: ingen fångst (%s).", nummer, str(kod)[:40])
            fangstens_svar = None
    paket = _paketet(settings, fangstens_svar, nummer)
    try:
        return await rapport.skriv_rapport(storage, arende, fangstens_svar, modell=modell, settings=settings, nu=nu,
                                           svarspaket=paket)
    except Exception:  # noqa: BLE001 - rapportsteget föll: ändå en sparad granskning
        log.warning("Granskningen av %s: rapporten kunde inte skrivas, överlämning.", nummer)
        return await rapport.spara_overlamning(storage, arende, "modellen_foll", nu=nu)
