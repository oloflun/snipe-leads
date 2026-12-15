"""Plattformsärendena: kundens felrapporter ur Hjälprutan (migration 156).

Plan: docs/PLAN-HJALPRUTAN-2026-11-25.md, del 5.

Varje väg här kräver HJÄLPENS nyckel (`hjalp.require_hjalp_tenant`); en annan
tenants nyckel får 404. Next-servern anropar efter att ha byggt identiteten ur
sessionen: rapportör, arbetsyta, kund, vy, roll och besöket kommer därifrån,
aldrig ur klientens kropp. Det här lagret litar alltså på Next för VEM, men
filtrerar själv på rapportören i varje läsning och skrivning, så att en
felaktig eller förfalskad parameter bara kan nå den rapportörens egna ärenden.

Felrapporten går ett eget flöde och inte genom agentens eskalering: en
eskalering tystar chatten, och kunden ska kunna fortsätta fråga medan felet
rättas.

Kunden ser bara händelser märkta `synlig_for_kund`. Adminvyn
(admin_plattformsarenden.py) ser allt.
"""

from __future__ import annotations

import asyncio
import logging
import re
from typing import Any

from fastapi import APIRouter, Depends, HTTPException, Request

from ..notifications.prioriterat_mejl import skicka_felrapport
from ..storage.base import PLATTFORMSARENDE_VANTAR_PA_KUND
from .chat import MAX_ATTACHMENT_BYTES
from .deps import kraev_uuid
from .hjalp import require_hjalp_tenant
from .schemas import (
    PlattformsarendeRequest,
    PlattformsarendeSvarRequest,
    PlattformsarendeUtslagRequest,
)
from .. import omfang

router = APIRouter()
logger = logging.getLogger("snajp-support.plattformsarenden")

#: Mejlen om nya rapporter körs efter svaret, så att kunden får sitt nummer
#: direkt även när mejlvägen är långsam. Referenserna håller uppgifterna vid
#: liv (asyncio.create_task är svag).
_pagaende: set[asyncio.Task] = set()


# -- Formerna ut ---------------------------------------------------------------


def kavy_kund(varv: list[dict[str, Any]] | None) -> dict[str, Any] | None:
    """Den kodande agentens förlopp som kunden ser det (planen 2026-12-04 del L4): bara
    vilket försök det är, hur många som finns, och om rättningen ligger i en
    förhandsvisning, och efter kundens ja om rättningen väntar på att släppas i main eller
    kontrolleras där (`main`, uppgift 8.2b: `vantar` eller `kontroll`, annars None; bara med
    KA_MAIN_PA på når ett varv de lägena). Inga lägen, koder, grenar eller utslag. None utan varv, och för ett
    ärende som en människa stoppat (då är det hennes besked som gäller). Ett varv i skuggläget
    (uppgift 6.1) syns aldrig för kunden: det räknas som om det inte fanns."""
    from ..ka import tillstand

    varv = [v for v in varv or [] if not tillstand.ar_skugga(v)]
    if not varv or tillstand.ar_stoppat(varv):
        return None
    aktuellt = tillstand.aktuellt(varv) or {}
    rattningar = [v for v in varv if v.get("slag") != "aterstallning"]
    return {
        "forsok": len(rattningar) or 1,
        "av": tillstand.KUNDTAK,
        "i_forhandsvisning": aktuellt.get("lage") == "hos_kunden",
        "aterstalls": aktuellt.get("slag") == "aterstallning" and aktuellt.get("lage") not in tillstand.SLUTLAGEN,
        "main": {"vantar_main": "vantar", "kontroll_main": "kontroll"}.get(str(aktuellt.get("lage"))),
    }


#: Det publika repots namn, `ägare/namn` (KA_GITHUB_REPO). Allt annat ger ingen länk.
_REPO = re.compile(r"^[A-Za-z0-9][A-Za-z0-9-]{0,38}/[A-Za-z0-9._-]{1,100}$")


def andringsbegarans_adress(repo: str | None, nummer: Any) -> str | None:
    """Länken till ändringsbegäran hos GitHub (uppgift 5.3, raden "väntar på dig"), eller None
    när repot inte är inställt eller inte har formen `ägare/namn`, eller numret inte är ett
    positivt heltal. Byggs här, så att webben aldrig sätter ihop en adress själv."""
    if not isinstance(nummer, int) or isinstance(nummer, bool) or nummer <= 0:
        return None
    repo = (repo or "").strip()
    if not _REPO.fullmatch(repo) or ".." in repo:
        return None
    return f"https://github.com/{repo}/pull/{nummer}"


def _kunskapens_vy(kunskap: Any, repo: str) -> dict[str, Any] | None:
    """Kunskapsfilen på varvets rad (uppgift 5.5): läget, ändringsbegärans nummer och länken,
    byggd som rättningens. Brister, kontrollsumma och gren följer inte med. None utan
    kunskapsfil eller med ett läge som inte är kunskapsfilens."""
    from ..storage.base import KA_KUNSKAPSLAGEN

    if not isinstance(kunskap, dict) or kunskap.get("lage") not in KA_KUNSKAPSLAGEN:
        return None
    nummer = kunskap.get("andringsbegaran")
    nummer = nummer if isinstance(nummer, int) and not isinstance(nummer, bool) and nummer > 0 else None
    return {
        "lage": kunskap["lage"],
        "andringsbegaran": nummer,
        "andringsbegaran_url": andringsbegarans_adress(repo, nummer),
    }


def kavy_admin(varv: list[dict[str, Any]] | None, *, repo: str | None = None) -> list[dict[str, Any]]:
    """Varvens spår för plattformsadmin. Underlaget följer inte med i listan, bara att det
    finns; bilderna bara som antal (de ligger i Snajps lagring). `repo` är det publika repot för
    länken till ändringsbegäran; None läser KA_GITHUB_REPO ur inställningarna."""
    if repo is None:
        from ..config import get_settings

        repo = getattr(get_settings(), "ka_github_repo", "") or ""
    return [
        {
            "varv": v["varv"],
            "slag": v.get("slag"),
            "lage": v["lage"],
            "granskarvarv": v.get("granskarvarv") or 0,
            "gren": v.get("gren"),
            "andringsbegaran": v.get("andringsbegaran"),
            # Länken till ändringsbegäran (uppgift 5.3): raden "väntar på dig" visar den.
            "andringsbegaran_url": andringsbegarans_adress(repo, v.get("andringsbegaran")),
            "version": v.get("version"),
            "grind": v.get("grind_utslag"),
            "granskare": v.get("granskare_utslag"),
            "bilder": len(v.get("bilder") or []),
            "har_underlag": v.get("underlag") is not None,
            "forhandsvisning_url": v.get("forhandsvisning_url"),
            # Kunskapsfilen (uppgift 5.5): läget och dess egen ändringsbegäran, inget annat.
            "kunskap": _kunskapens_vy(v.get("kunskap"), repo),
            "eskalering": v.get("eskalering"),
            # Skuggläget (uppgift 6.1): varvet publicerades aldrig och syns inte för kunden. Utfallet
            # är det som skulle ha publicerats, eller hur varvet slutade: bara koder och tal.
            "skugga": v.get("skugga") is True,
            "skuggans_utfall": v.get("skuggans_utfall"),
            # Körningens kostnad och antal nya starter (uppgift 1.9): en död körning räknas
            # med hela taket, så att talet aldrig visar för lite.
            "kostnad_ore": int(v.get("kostnad_ore") or 0),
            "forsok": int(v.get("forsok") or 0),
            "created_at": v.get("created_at"),
            "updated_at": v.get("updated_at"),
        }
        for v in varv or []
    ]


async def varv_per_arende(storage, arenden: list[dict[str, Any]]) -> dict[str, list[dict[str, Any]]]:
    """Varven för ärendena i en fråga, per ärende."""
    if not arenden:
        return {}
    ut: dict[str, list[dict[str, Any]]] = {}
    for v in await storage.list_ka_varv(arende_ids=[a["id"] for a in arenden]):
        ut.setdefault(v["arende_id"], []).append(v)
    return ut


def kundvy(arende: dict[str, Any], varv: list[dict[str, Any]] | None = None) -> dict[str, Any]:
    """Det rapportören ser: läget, sitt eget första fält och de händelser som
    är märkta för kunden. Inga interna anteckningar, ingen aktör."""
    return {
        "ka": kavy_kund(varv),
        "id": arende["id"],
        "nummer": arende["nummer"],
        "status": arende["status"],
        "sida": arende["sida"],
        "gjorde": arende["gjorde"],
        "created_at": arende["created_at"],
        "updated_at": arende["updated_at"],
        "vantar_pa_kund": arende["status"] in PLATTFORMSARENDE_VANTAR_PA_KUND,
        "testversion_url": arende.get("testversion_url"),
        "handelser": [
            {"tid": h["tid"], "typ": h["typ"], "status": h.get("status"), "meddelande": h.get("meddelande")}
            for h in arende.get("handelser") or []
            if h.get("synlig_for_kund")
        ],
    }


def _ar_demoforfragan(arende: dict[str, Any]) -> bool:
    from ..demoforfragan import ar_demoforfragan

    return ar_demoforfragan(arende)


def _ar_stoppat_utskick(arende: dict[str, Any]) -> bool:
    from ..leads.stoppat_utskick import ar_stoppat_utskick

    return ar_stoppat_utskick(arende)


def _stoppvy(arende: dict[str, Any]) -> dict[str, Any] | None:
    from ..leads.stoppat_utskick import stoppvy

    return stoppvy(arende)


def adminvy(
    arende: dict[str, Any],
    varv: list[dict[str, Any]] | None = None,
    overlamning: dict[str, Any] | None = None,
    granskning: dict[str, Any] | None = None,
    granskning_kunde_inte_lasas: bool = False,
) -> dict[str, Any]:
    """Plattformsadminens vy: allt i kundvyn, hela kontexten och alla
    händelser. Bilden själv följer inte med, bara att den finns."""
    vy = kundvy(arende, varv)
    vy.update(
        {
            # Överlämningskortet (planen 2026-12-13, uppgift 2.9, app/ka/overlamning.py):
            # None utom när ärendet lämnats till en människa och GRANSKARE_PA är på.
            "overlamning": overlamning,
            # Granskarens senaste rapport på ärendet (uppgift 2.6, app/granskare/ytan.py):
            # utan kundens ord och utan bilderna. None med brytaren av eller utan granskning.
            "granskning": granskning,
            "granskning_kunde_inte_lasas": bool(granskning_kunde_inte_lasas),
            # Källan (migration 183) och den kodande agentens spår (planen del L4).
            "kalla": arende.get("kalla") or "system",
            # Ingången (migration 221, uppgift 4.6): hjälpruta, mejl, chatt eller system.
            "ingang": arende.get("ingang") or ("hjalpruta" if arende.get("kalla") == "kund" else "system"),
            "ka_varv": kavy_admin(varv),
            "rapportor_user_id": arende["rapportor_user_id"],
            "rapportor_namn": arende.get("rapportor_namn"),
            "kund_workspace_id": arende["kund_workspace_id"],
            "kund_tenant_slug": arende["kund_tenant_slug"],
            "vy": arende["vy"],
            "roll": arende["roll"],
            "besok_av_admin": bool(arende.get("besok_av_admin")),
            "hande": arende["hande"],
            "vantade": arende.get("vantade") or "",
            "har_bild": bool(arende.get("har_bild")),
            # Lägesbilden (migration 180): paket, tillägg, roll och sidans val när
            # felet rapporterades. Bara uppräkningar; kunden ser den inte i sin vy.
            # Ett stoppat utskick har ingen lägesbild: där bär `lage` räknarna,
            # som står i `stopp`.
            "lage": None if _ar_stoppat_utskick(arende) else arende.get("lage"),
            # En demoförfrågan från /boka-demo (app/demoforfragan.py), inte en felrapport:
            # adminytan räknar den för sig och stänger den utan meddelande till någon kund.
            "demoforfragan": _ar_demoforfragan(arende),
            # Ett stoppat utskick (planen 2026-12-04, P4): systemets anmälan att kunden
            # fastnat på ett krav. Adminytan visar det under Stoppade utskick.
            "stoppat_utskick": _ar_stoppat_utskick(arende),
            # Kravet med beredskapens rubrik och räknarna (stopp, dygn, första och
            # senaste dagen), granskningen 2026-12-06. None för andra ärenden.
            "stopp": _stoppvy(arende),
            "handelser": [
                {
                    "tid": h["tid"],
                    "typ": h["typ"],
                    "status": h.get("status"),
                    "meddelande": h.get("meddelande"),
                    "synlig_for_kund": bool(h.get("synlig_for_kund")),
                    "aktor": h.get("aktor"),
                }
                for h in arende.get("handelser") or []
            ],
        }
    )
    return vy


# -- Kontrollerna --------------------------------------------------------------


#: De bildformat en felrapport får bära. Samma mönster som adminytans
#: bildläsning (admin_plattformsarenden.BILD).
_BILDFORMAT = re.compile(r"data:image/(?:png|jpeg|webp|gif);base64,[A-Za-z0-9+/=]+")


def _validera_bild(bild: str | None) -> str | None:
    """Samma kontroll som chattens bilagor (chat._validate_attachments)."""
    if bild is None or not bild.strip():
        return None
    if not bild.startswith("data:image/"):
        raise HTTPException(status_code=422, detail="Endast bilder (data:image/...) stöds.")
    if len(bild) > MAX_ATTACHMENT_BYTES:
        raise HTTPException(status_code=422, detail="Bilden är för stor (max ~4 MB).")
    # Samma fyra format som Next-lagret släpper in (lib/snajp/hjalp.ts:renBild)
    # och som adminytans bildläsning lämnar ut. En SVG kan bära skript och
    # ska inte ens lagras (granskningen 2026-11-25).
    if not _BILDFORMAT.fullmatch(bild):
        raise HTTPException(status_code=422, detail="Bilden måste vara PNG, JPEG, WebP eller GIF.")
    return bild


def _rapportor(varde: str) -> str:
    """Rapportörens id ur frågesträngen eller kroppen. Ett id som inte är ett
    uuid kan inte äga något ärende: 422, så att Next-felet syns i loggen."""
    from uuid import UUID

    try:
        return str(UUID(varde))
    except (ValueError, AttributeError, TypeError):
        raise HTTPException(status_code=422, detail="rapportor måste vara ett uuid.") from None


async def _forklara_nej(storage, arende_id: str, rapportor: str) -> HTTPException:
    """Varför en villkorad ändring inte gick igenom: 404 för ett ärende som
    inte finns eller inte är rapportörens (de ska inte gå att skilja åt), 409
    när ärendet är hans men står i fel läge."""
    arende = await storage.hamta_plattformsarende(arende_id)
    if not arende or arende["rapportor_user_id"] != rapportor:
        return HTTPException(status_code=404, detail="Ärendet finns inte.")
    return HTTPException(status_code=409, detail="Ärendet står inte i det läget längre.")


async def _mejla_ny_rapport(nummer: str, arende_id: str, tenant_id: str) -> None:
    try:
        await skicka_felrapport(nummer=nummer, arende_id=arende_id, tenant_id=tenant_id)
    except Exception:  # noqa: BLE001 — mejlet får aldrig fälla ärendet
        logger.warning("Mejlet om felrapport %s kunde inte skickas.", nummer, exc_info=True)


# -- Vägarna -------------------------------------------------------------------


@router.post("/api/plattformsarenden", status_code=201)
async def skapa_arende(
    request: Request, payload: PlattformsarendeRequest, tenant: dict = Depends(require_hjalp_tenant)
) -> dict:
    """Sparar felrapporten och kvitterar med ett nummer. Mejlet till Snajp
    går efter svaret och bär bara numret och en länk."""
    falt = payload.model_dump()
    falt["bild"] = _validera_bild(payload.bild)
    # Ingången (uppgift 4.6): hjälprutan eller chatten på startsidan, aldrig mejl eller system.
    ingang = falt.pop("ingang")
    arende = await request.app.state.storage.skapa_plattformsarende(falt, ingang=ingang)
    uppgift = asyncio.create_task(omfang.bakgrund(_mejla_ny_rapport(arende["nummer"], arende["id"], tenant["tenant_id"])))
    _pagaende.add(uppgift)
    uppgift.add_done_callback(_pagaende.discard)
    return {
        "id": arende["id"],
        "nummer": arende["nummer"],
        "status": arende["status"],
        "created_at": arende["created_at"],
    }


@router.get("/api/plattformsarenden")
async def lista_arenden(
    request: Request, rapportor: str, tenant: dict = Depends(require_hjalp_tenant)
) -> dict:
    """Rapportörens egna ärenden, nyast först. Filtret sitter här och i
    lagringens fråga; en annan användare i samma arbetsyta ser ingenting."""
    arenden = await request.app.state.storage.list_plattformsarenden(rapportor_user_id=_rapportor(rapportor))
    varv = await varv_per_arende(request.app.state.storage, arenden)
    return {"arenden": [kundvy(a, varv.get(a["id"])) for a in arenden]}


@router.post("/api/plattformsarenden/{arende_id}/svar")
async def svara_pa_arende(
    request: Request,
    arende_id: str,
    payload: PlattformsarendeSvarRequest,
    tenant: dict = Depends(require_hjalp_tenant),
) -> dict:
    """Kundens svar när Snajp behöver mer. Bara i läget behover_mer; ärendet
    går tillbaka till undersoks med svaret som händelse."""
    kraev_uuid(arende_id, "Ärendet")
    rapportor = _rapportor(payload.rapportor_user_id)
    storage = request.app.state.storage
    arende = await storage.andra_plattformsarende(
        arende_id,
        status="undersoks",
        kraver_status=("behover_mer",),
        rapportor_user_id=rapportor,
        handelse={"typ": "kundsvar", "meddelande": payload.text.strip(), "synlig_for_kund": True, "aktor": "kund"},
    )
    if arende is None:
        raise await _forklara_nej(storage, arende_id, rapportor)
    return kundvy(arende, (await varv_per_arende(storage, [arende])).get(arende["id"]))


@router.post("/api/plattformsarenden/{arende_id}/utslag")
async def utslag_pa_arende(
    request: Request,
    arende_id: str,
    payload: PlattformsarendeUtslagRequest,
    tenant: dict = Depends(require_hjalp_tenant),
) -> dict:
    """Kundens svar på "Fungerade det?". Bara i läget redo_att_testa. Ja ger
    kund_godkand (information, aldrig ett godkännande som släpper något), nej
    ger rattning_pagar med kommentaren som händelse och samma nummer. "Det
    blev sämre" (`blev_samre`) är ett nej med händelsen `utslag_samre`, som
    dirigenten gör till en återställning (del L)."""
    kraev_uuid(arende_id, "Ärendet")
    rapportor = _rapportor(payload.rapportor_user_id)
    kommentar = (payload.kommentar or "").strip() or None
    storage = request.app.state.storage
    arende = await storage.andra_plattformsarende(
        arende_id,
        status="kund_godkand" if payload.fungerar else "rattning_pagar",
        kraver_status=("redo_att_testa",),
        rapportor_user_id=rapportor,
        handelse={
            "typ": "utslag_samre" if payload.blev_samre else "utslag", "meddelande": kommentar,
            "synlig_for_kund": True, "aktor": "kund",
        },
    )
    if arende is None:
        raise await _forklara_nej(storage, arende_id, rapportor)
    return kundvy(arende, (await varv_per_arende(storage, [arende])).get(arende["id"]))
