"""En demoförfrågan når Snajp: en notis i adminytan och ett mejl till oss.

Antons beslut 2026-12-03 (docs/BESLUT.md, "Demon, och rutan för det som
pågår", svar 3): "Notis i Snajp och mejl till oss". Ingen lista i CRM:et och
inget Cal.com. Förut sparades förfrågan i `demo_requests` och ingen läste den
(LX-012).

## Samma vägar som felrapporten, ingen ny

- **Notisen** är ett plattformsärende (migration 156), samma tabell som
  Hjälprutans och felrapporteringens ärenden, märkt som demoförfrågan
  (`ar_demoforfragan`): adminens svar bär `demoforfragan: true`, översikten
  räknar dem för sig och inte bland felrapporterna, och ärendet stängs utan
  meddelande till någon kund (api/admin_plattformsarenden.py). Ingen kund ser
  det: arbetsytan är plattformens, och rapportören är den fasta identiteten
  `DEMORAPPORTOR`, som ingen användare är.
- **Mejlet** går genom `skicka_prioriterat` (notifications/prioriterat_mejl.py)
  till Snajps inkorg. Det bär ärendets nummer och en länk in i adminytan,
  aldrig besökarens namn, adress eller text.

Förfrågan i sin helhet står i ärendets `hande`, eftersom det är det enda
ställe plattformsadmin kan läsa den på: `demo_requests` har ingen läsväg för
backenden (migration 050 ger `snajp_app` select men ingen policy).

## Adressraden, som GDPR-raderingen läser

`scripts/gdpr_radera.py` hittar ärendet på EN rad: `E-post: <adress>`, hela
raden, exakt. Därför får ingen annan rad i texten kunna se ut så: de enradiga
fälten rensas från radbrytningar (`_enradig`), och meddelandets rader dras in
två steg (`_indraget`), så att ingen rad i det börjar med "E-post:".

## Förfrågan sparas alltid, och tappas aldrig tyst

Next-servern har redan sparat raden i `demo_requests` när den anropar hit.
Ingenting här kastar. Faller ärendet eller mejlet når felet Snajp genom
felrapporten (app/felrapport.py). Samma adress igen inom `_FONSTER_SEKUNDER`
blir en händelse med hela förfrågan på det befintliga ärendet. Över taket
(`_TAK_PER_TIMME` nya ärenden per timme och process) blir det inget ärende,
men en felrapport högst en gång i timmen säger hur många som blev utan.

## Kodande agenter

Ärendena bär en besökares namn, adress och fritext. De lämnas ALDRIG till en
kodande agent (CLAUDE.md, Hjälprutan regel 2): se `far_lamnas_till_agent`.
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
from . import omfang

logger = logging.getLogger("snajp-support.demoforfragan")

#: Demoförfrågningarnas identitet som rapportör. Fast, och ingen användare kan
#: ha den (som `felrapport.FELRAPPORTOR`). Samma värde står i scripts/gdpr_radera.py.
DEMORAPPORTOR = str(uuid.uuid5(uuid.NAMESPACE_URL, "https://snajp.se/plattform/demoforfragan"))
DEMORAPPORTOR_NAMN = "Snajp, demoförfrågningarna"

#: Ärendets första rad. Listan i adminytan visar den, och den bär ingen person.
RUBRIK = "Demoförfrågan"

#: Samma adress igen inom fönstret: en händelse på samma ärende, inget nytt ärende, inget nytt mejl.
_FONSTER_SEKUNDER = 10 * 60

#: Högst så här många nya ärenden per timme och process.
_TAK_PER_TIMME = 20

#: Fälttaken, desamma som formulärets (lib/actions/demo.ts).
TAK = {"namn": 120, "foretag": 160, "epost": 254, "onskad_tid": 200, "meddelande": 2000, "kalla": 120}

#: Sidorna formuläret står på. Samma lista som `KANDA_KALLOR` i lib/actions/demo.ts;
#: allt annat blir tomt, så att besökaren inte kan skriva in egen text i ärendet och mejlet.
KANDA_KALLOR = ("/boka-demo",)

_EPOST = re.compile(r"^[^\s@]+@[^\s@]+\.[^\s@]+$")
_SURROGAT = re.compile(r"[\ud800-\udfff]")
#: Allt som kan bryta en rad, i Python, i Postgres och i en läsare.
_RADBRYT = re.compile(r"[\r\n\v\f\x1c-\x1e\x85  ]+")

#: epost (gemener) -> (när den senast gav ett ärende, ärendets id eller None).
_sedda: dict[str, tuple[float, str | None]] = {}
_nya: list[float] = []
#: Förfrågningar över taket sedan förra larmet, och när larmet senast gick.
_tak: dict[str, float] = {"utan": 0, "larm": -1e12}
_pagaende: set[asyncio.Task] = set()


def nollstall_minnet() -> None:
    """För tester: glömmer sedda adresser, räknade ärenden och taklarmet."""
    _sedda.clear()
    _nya.clear()
    _tak.update({"utan": 0, "larm": -1e12})


def ar_demoforfragan(arende: dict[str, Any]) -> bool:
    """Är plattformsärendet en demoförfrågan (och inte en felrapport)?"""
    return str(arende.get("rapportor_user_id") or "") == DEMORAPPORTOR


def far_lamnas_till_agent(arende: dict[str, Any]) -> bool:
    """SPÄRR: får ärendet lämnas vidare till en kodande agent?

    Varje framtida väg som låter en agent läsa plattformsärenden (Hjälprutans
    plan, del 5–7) SKA fråga här först. En demoförfrågan är en besökares namn,
    adress och fritext och lämnas aldrig dit (CLAUDE.md, Hjälprutan regel 2:
    kundens text når aldrig en kodande agent direkt)."""
    return not ar_demoforfragan(arende)


def _putsa(varde: Any, tak: int) -> str:
    """Trimmad och klippt på hela kodpunkter, utan ensamma surrogattecken."""
    if not isinstance(varde, str):
        return ""
    return _SURROGAT.sub("", varde).strip()[:tak]


def _enradig(text: str) -> str:
    return _RADBRYT.sub(" ", text).strip()


def _indraget(text: str) -> str:
    """Meddelandet med varje rad indragen: ingen rad kan se ut som `E-post: …`."""
    return "\n".join(f"  {rad}" for rad in text.splitlines())


def _ren_kalla(kalla: str) -> str:
    """Sidan formuläret stod på, bara om den är känd; annars tomt."""
    vag = felrapport.ren_vag(kalla)
    return vag if vag in KANDA_KALLOR else ""


def _hande(falt: dict[str, str]) -> str:
    rader = [
        f"Namn: {falt['namn']}",
        f"Företag: {falt['foretag'] or '(inte angivet)'}",
        f"E-post: {falt['epost']}",
        f"Tid som passar: {falt['onskad_tid'] or '(inte angivet)'}",
        f"Från sidan: {falt['kalla'] or '(okänd)'}",
        "",
        "Vad de vill titta på:",
        _indraget(falt["meddelande"]) if falt["meddelande"] else "  (inget skrivet)",
        "",
        "Förfrågan är också sparad i demo_requests. Svara besökaren från Snajps inkorg och stäng ärendet.",
    ]
    return "\n".join(rader)[:4000]


async def _mejla(storage: Any, nummer: str | None, arende_id: str | None, kalla: str) -> None:
    """Mejlet till Snajp. Numret och länken, aldrig besökarens uppgifter.
    Gick det inte iväg når felet oss genom felrapporten."""
    sida = kalla or "formuläret"
    try:
        if nummer and arende_id:
            vad = f"Ärende {nummer}: en ny demoförfrågan från {sida}."
            lank = felrapportlank(get_settings().publik_bas_url, arende_id)
            nyckel = f"demoforfragan:{arende_id}"
        else:
            vad = f"En ny demoförfrågan från {sida}. Ärendet kunde inte skrivas; förfrågan finns i demo_requests."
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


async def _rapportera_fel(storage: Any, feltyp: str, referens: str | None = None) -> None:
    """Felet till Snajp som ett eget ärende (app/felrapport.py). Kastar aldrig."""
    try:
        await felrapport.rapportera(
            storage, kalla="api", kod=None,
            vag="/api/demoforfragningar", metod="POST", feltyp=feltyp, referens=referens,
        )
    except Exception:  # noqa: BLE001
        logger.warning("Felrapporten om demoförfrågan (%s) kunde inte skrivas.", feltyp, exc_info=True)


def _i_bakgrunden(koroutin) -> None:
    uppgift = asyncio.create_task(omfang.bakgrund(koroutin))
    _pagaende.add(uppgift)
    uppgift.add_done_callback(_pagaende.discard)


async def _pa_samma_arende(storage: Any, arende_id: str, falt: dict[str, str]) -> bool:
    """Den nya förfrågan som en händelse på det befintliga ärendet. Sant om den skrevs."""
    try:
        for _ in range(3):
            arende = await storage.hamta_plattformsarende(arende_id)
            if arende is None:
                return False
            andrat = await storage.andra_plattformsarende(
                arende_id, status=arende["status"], kraver_status=(arende["status"],),
                handelse={"typ": "demoforfragan", "synlig_for_kund": False, "aktor": "system",
                          "meddelande": "Samma besökare igen:\n" + _hande(falt)})
            if andrat is not None:
                return True
    except Exception:  # noqa: BLE001
        logger.warning("Demoförfrågan kunde inte läggas på det befintliga ärendet.", exc_info=True)
    return False


async def meddela(storage: Any, ra: dict[str, Any]) -> dict[str, Any]:
    """Gör förfrågan till ett plattformsärende och mejlar Snajp om det.

    Ger `{"arende": bool, "nummer": str | None, "skal": str | None}`. `skal` är
    `ogiltig` (inget skrivs), `samma_adress` (en händelse på det befintliga
    ärendet), `taket` (inget ärende; taklarmet räknar den) eller `fel` (felrapporten
    har tagit över). Kastar aldrig."""
    falt = {nyckel: _putsa(ra.get(nyckel), tak) for nyckel, tak in TAK.items()}
    for nyckel in ("namn", "foretag", "epost", "onskad_tid"):
        falt[nyckel] = _enradig(falt[nyckel])
    falt["kalla"] = _ren_kalla(falt["kalla"])
    if not falt["namn"] or not _EPOST.fullmatch(falt["epost"]):
        return {"arende": False, "nummer": None, "skal": "ogiltig"}

    nu = time.monotonic()
    adress = falt["epost"].lower()
    for gammal in [a for a, (t, _) in _sedda.items() if nu - t >= _FONSTER_SEKUNDER]:
        _sedda.pop(gammal, None)
    if adress in _sedda:
        arende_id = _sedda[adress][1]
        if arende_id and await _pa_samma_arende(storage, arende_id, falt):
            return {"arende": True, "nummer": None, "skal": "samma_adress"}
        # Det första ärendet finns inte (än): förfrågan går vidare som en ny.
    _nya[:] = [t for t in _nya if nu - t < 3600]
    if len(_nya) >= _TAK_PER_TIMME:
        _tak["utan"] += 1
        logger.warning("Taket för demoförfrågningar är nått (%s per timme); förfrågan finns bara i demo_requests.", _TAK_PER_TIMME)
        if nu - _tak["larm"] >= 3600:
            # En gång i timmen: hur många som blev utan ärende sedan förra larmet. Inga personuppgifter.
            antal = int(_tak["utan"])
            _tak.update({"utan": 0, "larm": nu})
            _i_bakgrunden(_rapportera_fel(storage, "demotak", referens=f"{antal}-utan-arende"))
        return {"arende": False, "nummer": None, "skal": "taket"}
    # Märk adressen och taket INNAN något väntas in: två samtidiga anrop ska inte ge två ärenden.
    _sedda[adress] = (nu, None)
    _nya.append(nu)

    try:
        from .api.schemas import PlattformsarendeRequest

        ny = PlattformsarendeRequest(
            rapportor_user_id=DEMORAPPORTOR, rapportor_namn=DEMORAPPORTOR_NAMN,
            kund_workspace_id=felrapport.PLATTFORMENS_ARBETSYTA, kund_tenant_slug=felrapport.PLATTFORMENS_SLUG,
            vy="system", roll="system", besok_av_admin=False, sida=falt["kalla"] or "/boka-demo",
            gjorde=RUBRIK, hande=_hande(falt),
            vantade="Att någon på Snajp hör av sig och bokar en tid.",
        ).model_dump()
        arende = await storage.skapa_plattformsarende(ny, aktor="system", synlig_for_kund=False)
    except Exception as fel:  # noqa: BLE001 — förfrågan är redan sparad; felet går till felrapporten
        logger.warning("Demoförfrågan blev inget ärende (%s).", type(fel).__name__)
        _sedda.pop(adress, None)
        _i_bakgrunden(_mejla(storage, None, None, falt["kalla"]))
        _i_bakgrunden(_rapportera_fel(storage, "demoarende"))
        return {"arende": False, "nummer": None, "skal": "fel"}

    _sedda[adress] = (nu, arende["id"])
    _i_bakgrunden(_mejla(storage, arende["nummer"], arende["id"], falt["kalla"]))
    return {"arende": True, "nummer": arende["nummer"], "skal": None}
