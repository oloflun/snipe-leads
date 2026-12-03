"""En demoförfrågan når Snajp: en notis i adminytan och ett mejl till oss.

Antons beslut 2026-12-03 (docs/BESLUT.md, "Demon, och rutan för det som
pågår", svar 3): "Notis i Snajp och mejl till oss". Ingen lista i CRM:et och
inget Cal.com. Förut sparades förfrågan i `demo_requests` och ingen läste den
(LX-012).

## Samma vägar som felrapporten, ingen ny

- **Notisen** är ett plattformsärende (migration 156), samma tabell som
  Hjälprutans och felrapporteringens ärenden. Det syns för plattformsadmin i
  adminytan (`/api/admin/plattformsarenden`, översiktens "Öppna felrapporter"
  och listan i `components/admin/Felrapporter.tsx`) och för ingen kund:
  arbetsytan är plattformens, och rapportören är den fasta identiteten
  `DEMORAPPORTOR`, som ingen användare är.
- **Mejlet** går genom `skicka_prioriterat` (notifications/prioriterat_mejl.py)
  till Snajps inkorg. Det bär ärendets nummer och en länk in i adminytan,
  aldrig besökarens namn, adress eller text: den som svarar läser förfrågan i
  ärendet, där åtkomsten redan är reglerad.

Förfrågan i sin helhet (namn, företag, e-post, önskad tid, meddelande) står i
ärendets `hande`, eftersom det är det enda ställe plattformsadmin kan läsa den
på: `demo_requests` har ingen läsväg för backenden (migration 050 ger
`snajp_app` select men ingen policy). `scripts/gdpr_radera.py` hittar ärendet
på adressen i texten.

## Förfrågan sparas alltid

Next-servern har redan sparat raden i `demo_requests` när den anropar hit.
Det som händer här får aldrig ta den ifrån besökaren: ingenting kastas. Faller
ärendet eller mejlet når felet Snajp genom felrapporten (app/felrapport.py),
som ett eget ärende och ett eget mejl.

## Mot missbruk

Formuläret är öppet för vem som helst. Utöver formulärets honungsfälla och
fälttak: samma adress inom `_FONSTER_SEKUNDER` ger inget nytt ärende och inget
nytt mejl, och högst `_TAK_PER_TIMME` nya ärenden per timme och process. En
förfrågan över taket finns ändå kvar i `demo_requests`.
"""

from __future__ import annotations

import asyncio
import logging
import re
import time
import uuid
from typing import Any

from . import felrapport
from .config import get_settings
from .notifications.prioriterat_mejl import felrapportlank, skicka_prioriterat

logger = logging.getLogger("snajp-support.demoforfragan")

#: Demoförfrågningarnas identitet som rapportör. Fast, och ingen användare kan
#: ha den (som `felrapport.FELRAPPORTOR`).
DEMORAPPORTOR = str(uuid.uuid5(uuid.NAMESPACE_URL, "https://snajp.se/plattform/demoforfragan"))
DEMORAPPORTOR_NAMN = "Snajp, demoförfrågningarna"

#: Ärendets första rad. Listan i adminytan visar den, och den bär ingen person.
RUBRIK = "Demoförfrågan"

#: Samma adress igen inom fönstret är samma förfrågan: inget nytt ärende, inget nytt mejl.
_FONSTER_SEKUNDER = 10 * 60

#: Högst så här många nya ärenden per timme och process.
_TAK_PER_TIMME = 20

#: Fälttaken, desamma som formulärets (lib/actions/demo.ts).
TAK = {"namn": 120, "foretag": 160, "epost": 254, "onskad_tid": 200, "meddelande": 2000, "kalla": 120}

_EPOST = re.compile(r"^[^\s@]+@[^\s@]+\.[^\s@]+$")

#: epost (gemener) -> när den senast gav ett ärende.
_sedda: dict[str, float] = {}
_nya: list[float] = []
_pagaende: set[asyncio.Task] = set()


def nollstall_minnet() -> None:
    """För tester: glömmer sedda adresser och räknade ärenden."""
    _sedda.clear()
    _nya.clear()


def _putsa(varde: Any, tak: int) -> str:
    return varde.strip()[:tak] if isinstance(varde, str) else ""


def _ren_kalla(kalla: str) -> str:
    """Sidan formuläret stod på, som en sökväg utan frågesträng."""
    vag = felrapport.ren_vag(kalla)
    return vag if vag != "/" else "/boka-demo"


def _hande(falt: dict[str, str]) -> str:
    rader = [
        f"Namn: {falt['namn']}",
        f"Företag: {falt['foretag'] or '(inte angivet)'}",
        f"E-post: {falt['epost']}",
        f"Tid som passar: {falt['onskad_tid'] or '(inte angivet)'}",
        f"Från sidan: {falt['kalla']}",
        "",
        "Vad de vill titta på:",
        falt["meddelande"] or "(inget skrivet)",
        "",
        "Förfrågan är också sparad i demo_requests. Svara besökaren från Snajps inkorg och stäng ärendet.",
    ]
    return "\n".join(rader)[:4000]


async def _mejla(storage: Any, nummer: str | None, arende_id: str | None, kalla: str) -> None:
    """Mejlet till Snajp. Numret och länken, aldrig besökarens uppgifter.
    Gick det inte iväg når felet oss genom felrapporten."""
    try:
        if nummer and arende_id:
            vad = f"Ärende {nummer}: en ny demoförfrågan från {kalla}."
            lank = felrapportlank(get_settings().publik_bas_url, arende_id)
            nyckel = f"demoforfragan:{arende_id}"
        else:
            vad = f"En ny demoförfrågan från {kalla}. Ärendet kunde inte skrivas; förfrågan finns i demo_requests."
            lank = ""
            nyckel = f"demoforfragan:utan-arende:{int(time.time() // 60)}"
        gick = await skicka_prioriterat(
            "Ny demoförfrågan",
            tenant_id=felrapport.PLATTFORMENS_SLUG,
            vad=vad,
            varfor="En besökare har bett om en demo. Läs förfrågan i ärendet och svara inom en arbetsdag.",
            lank=lank,
            nyckel=nyckel,
        )
    except Exception:  # noqa: BLE001 — mejlet får aldrig fälla förfrågan
        logger.warning("Mejlet om demoförfrågan %s kastade.", nummer, exc_info=True)
        gick = False
    if not gick:
        await _rapportera_fel(storage, "demomejl")


async def _rapportera_fel(storage: Any, feltyp: str) -> None:
    """Felet till Snajp som ett eget ärende (app/felrapport.py). Kastar aldrig."""
    try:
        await felrapport.rapportera(
            storage, kalla="api", kod=None,
            vag="/api/demoforfragningar", metod="POST", feltyp=feltyp,
        )
    except Exception:  # noqa: BLE001
        logger.warning("Felrapporten om demoförfrågan (%s) kunde inte skrivas.", feltyp, exc_info=True)


def _i_bakgrunden(koroutin) -> None:
    uppgift = asyncio.create_task(koroutin)
    _pagaende.add(uppgift)
    uppgift.add_done_callback(_pagaende.discard)


async def meddela(storage: Any, ra: dict[str, Any]) -> dict[str, Any]:
    """Gör förfrågan till ett plattformsärende och mejlar Snajp om det.

    Ger `{"arende": bool, "nummer": str | None, "skal": str | None}`. `skal` är
    `ogiltig`, `samma_adress` eller `taket` när inget ärende skapades med
    flit, `fel` när skrivningen föll (och felrapporten då har tagit över).
    Kastar aldrig."""
    falt = {nyckel: _putsa(ra.get(nyckel), tak) for nyckel, tak in TAK.items()}
    falt["kalla"] = _ren_kalla(falt["kalla"])
    if not falt["namn"] or not _EPOST.fullmatch(falt["epost"]):
        return {"arende": False, "nummer": None, "skal": "ogiltig"}

    nu = time.monotonic()
    adress = falt["epost"].lower()
    for gammal in [a for a, t in _sedda.items() if nu - t >= _FONSTER_SEKUNDER]:
        _sedda.pop(gammal, None)
    if adress in _sedda:
        return {"arende": False, "nummer": None, "skal": "samma_adress"}
    _nya[:] = [t for t in _nya if nu - t < 3600]
    if len(_nya) >= _TAK_PER_TIMME:
        logger.warning("Taket för demoförfrågningar är nått (%s per timme); förfrågan finns bara i demo_requests.", _TAK_PER_TIMME)
        return {"arende": False, "nummer": None, "skal": "taket"}
    # Märk adressen och taket INNAN något väntas in: två samtidiga anrop ska inte ge två ärenden.
    _sedda[adress] = nu
    _nya.append(nu)

    try:
        from .api.schemas import PlattformsarendeRequest

        ny = PlattformsarendeRequest(
            rapportor_user_id=DEMORAPPORTOR, rapportor_namn=DEMORAPPORTOR_NAMN,
            kund_workspace_id=felrapport.PLATTFORMENS_ARBETSYTA, kund_tenant_slug=felrapport.PLATTFORMENS_SLUG,
            vy="system", roll="system", besok_av_admin=False, sida=falt["kalla"],
            gjorde=RUBRIK, hande=_hande(falt),
            vantade="Att någon på Snajp hör av sig och bokar en tid.",
        ).model_dump()
        arende = await storage.skapa_plattformsarende(ny, aktor="system", synlig_for_kund=False)
    except Exception as fel:  # noqa: BLE001 — förfrågan är redan sparad; felet går till felrapporten
        logger.warning("Demoförfrågan blev inget ärende (%s).", type(fel).__name__)
        _i_bakgrunden(_mejla(storage, None, None, falt["kalla"]))
        _i_bakgrunden(_rapportera_fel(storage, "demoarende"))
        return {"arende": False, "nummer": None, "skal": "fel"}

    _i_bakgrunden(_mejla(storage, arende["nummer"], arende["id"], falt["kalla"]))
    return {"arende": True, "nummer": arende["nummer"], "skal": None}
