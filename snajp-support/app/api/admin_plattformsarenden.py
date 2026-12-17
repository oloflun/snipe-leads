"""Plattformsadminens sida av felrapporterna ur Hjälprutan (migration 156).

Plan: docs/PLAN-HJALPRUTAN-2026-11-25.md, del 5. Listan visas i adminytans
`FelOchEskaleringar` genom den befintliga adminproxyn
(app/api/admin/[...path]/route.ts).

Samma grind som övriga /api/admin-vägar: `require_master_key` på routern, och
därmed åtkomstloggen (adminlogg.py, INV-SEC-013).

Varje statusbyte skrivs som en händelse. Statusen själv är ett av kundens
lägen och syns för kunden; `meddelande_till_kund` står i samma händelse. stangd
och behover_mer kräver ett meddelande: kunden ska få veta varför ärendet
stängdes och vad Snajp behöver.
"""

from __future__ import annotations

import re
from typing import Literal
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Request
from fastapi.responses import JSONResponse

from .adminlogg import ADMIN_RUBRIK, _uuid, logga_for_kund
from .deps import kraev_uuid, require_master_key
from .plattformsarenden import adminvy, varv_per_arende
from .schemas import KaManniskansVagRequest, KaPausRequest, PlattformsarendeStatus, PlattformsarendeStatusRequest
from ..demoforfragan import ar_demoforfragan
from ..granskare.session import granskare_pa
from ..granskare.ytan import granskningar_for
from ..ka.overlamning import kort_for
from ..leads.stoppat_utskick import ar_stoppat_utskick

#: Händelsen när en demoförfrågan byter läge utan eget meddelande.
DEMO_STANGD = "Ingen kund får meddelandet: besökaren kontaktas på den e-postadress som står i ärendet."
#: Ett stoppat utskick (P4) har ingen kund som läser ärendet: kunden kontaktas om kravet direkt.
STOPP_STANGD = "Kunden ser inte ärendet: Snajp hör av sig till kunden om kravet direkt."

router = APIRouter(prefix="/api/admin", dependencies=[Depends(require_master_key)])

#: Lägena som kräver ett meddelande till kunden.
KRAVER_MEDDELANDE = ("stangd", "behover_mer")

#: Lägena där testversionen inte längre finns (planens del 7: den töms efter
#: kundens svar eller när rättningen nått produktionen).
UTAN_TESTVERSION = ("i_main", "stangd")

#: Bildformaten inlämningen släpper igenom (lib/snajp/hjalp.ts:renBild, samma
#: mönster). Bara de lämnas ut: en lagrad rad med en annan typ, till exempel
#: SVG som kan bära skript, visas aldrig i adminytan.
BILD = re.compile(r"data:image/(?:png|jpeg|webp|gif);base64,[A-Za-z0-9+/=]+")

#: Bilden kan visa kunddata: den får inte sparas av en mellanhand eller
#: webbläsaren, och typen ska inte gissas om.
BILDHUVUDEN = {"Cache-Control": "no-store", "X-Content-Type-Options": "nosniff"}


@router.get("/plattformsarenden")
async def lista_plattformsarenden(
    request: Request, status: PlattformsarendeStatus | None = None
) -> dict:
    # Kundernas felrapporter och systemets ärenden (stoppade utskick, demoförfrågningar,
    # synkens rapporter) läses var för sig, med var sitt tak: systemets ärenden får
    # aldrig tränga ut en kunds rapport ur listan (granskningen 2026-12-06, M2).
    storage = request.app.state.storage
    kund = await storage.list_plattformsarenden(status=status, kalla="kund")
    system = await storage.list_plattformsarenden(status=status, kalla="system")
    arenden = sorted([*kund, *system], key=lambda a: (str(a.get("created_at")), str(a["id"])), reverse=True)
    varv = await varv_per_arende(storage, arenden)
    # Granskarens rapporter (uppgift 2.6): en läsning för hela listan, bara med brytaren på.
    gr = await granskningar_for(storage, arenden)
    return {"arenden": [adminvy(a, varv.get(a["id"]), await kort_for(storage, a, varv.get(a["id"])),
                                gr["granskningar"].get(str(a["id"])), gr["kunde_inte_lasas"])
                        for a in arenden]}


@router.get("/plattformsarenden/{arende_id}/bild")
async def hamta_bild(request: Request, arende_id: str) -> JSONResponse:
    """Kundens bild till ett ärende, på adminens begäran och aldrig i listan.

    Svaret är JSON med bilden som data-URL, eftersom adminproxyn läser
    backendens svar som JSON. Åtkomstloggen skriver en rad utan innehåll
    (routerns `require_master_key`, INV-SEC-013); bilden loggas inte här."""
    kraev_uuid(arende_id, "Ärendet")
    bild = await request.app.state.storage.hamta_plattformsarende_bild(arende_id)
    if not bild:
        raise HTTPException(status_code=404, detail="Ärendet har ingen bild.", headers=BILDHUVUDEN)
    if not BILD.fullmatch(bild):
        raise HTTPException(status_code=415, detail="Bilden har ett format som inte visas.", headers=BILDHUVUDEN)
    return JSONResponse({"bild": bild}, headers=BILDHUVUDEN)


@router.get("/plattformsarenden/{arende_id}/granskningar/{granskning_id}/bilder/{vy}")
async def hamta_granskningsbild(
    request: Request, arende_id: str, granskning_id: str, vy: Literal["bred", "telefon"]
) -> JSONResponse:
    """En av granskarens bilder (uppgift 2.6), på adminens begäran och aldrig i listan, som
    kundens egen bild. Bara för en granskning av just det ärendet, och bara med brytaren
    GRANSKARE_PA på. En gallrad eller saknad bild ger 404.

    Bilden visar kundens sida, så läsningen står också i kundens åtkomstlogg: routerns rad
    saknar kunden, och kunden ser bara rader med sitt id (`logga_for_kund`, som för
    körningarna). Bilden själv loggas aldrig."""
    if not granskare_pa():
        raise HTTPException(status_code=404, detail="Sidan finns inte.", headers=BILDHUVUDEN)
    kraev_uuid(arende_id, "Ärendet")
    kraev_uuid(granskning_id, "Granskningen")
    storage = request.app.state.storage
    onskad = str(UUID(granskning_id))
    if not any(str(g.get("id")) == onskad for g in await storage.list_granskningar(arende_id)):
        raise HTTPException(status_code=404, detail="Ärendet har ingen sådan granskning.", headers=BILDHUVUDEN)
    bild = ((await storage.hamta_granskningsbilder(onskad)) or {}).get(vy)
    if not bild:
        raise HTTPException(status_code=404, detail="Bilden finns inte, eller är gallrad.", headers=BILDHUVUDEN)
    if not BILD.fullmatch(bild):
        raise HTTPException(status_code=415, detail="Bilden har ett format som inte visas.", headers=BILDHUVUDEN)
    arende = await storage.hamta_plattformsarende(arende_id)
    slug = str((arende or {}).get("kund_tenant_slug") or "")
    kund = next((t for t in await storage.list_tenants() if slug and t.get("slug") == slug), None)
    if kund is not None:
        await logga_for_kund(request, str(kund["id"]))
    return JSONResponse({"bild": bild}, headers=BILDHUVUDEN)


@router.post("/plattformsarenden/{arende_id}/status")
async def byt_status(request: Request, arende_id: str, payload: PlattformsarendeStatusRequest) -> dict:
    kraev_uuid(arende_id, "Ärendet")
    meddelande = (payload.meddelande_till_kund or "").strip() or None
    befintligt = await request.app.state.storage.hamta_plattformsarende(arende_id)
    if befintligt is None:
        raise HTTPException(status_code=404, detail="Ärendet finns inte.")
    admin = _uuid(request.headers.get(ADMIN_RUBRIK))
    if ar_demoforfragan(befintligt) or ar_stoppat_utskick(befintligt):
        # En demoförfrågan har ingen kund som läser ett meddelande: besökaren kontaktas på
        # adressen i ärendet, från Snajps inkorg. Ett stoppat utskick (P4) läser
        # kunden inte heller. Händelsen är intern.
        arende = await request.app.state.storage.andra_plattformsarende(
            arende_id,
            status=payload.status,
            handelse={
                "typ": "status",
                "meddelande": meddelande or (DEMO_STANGD if ar_demoforfragan(befintligt) else STOPP_STANGD),
                "synlig_for_kund": False,
                "aktor": f"admin:{admin}" if admin else "plattformsadmin",
            },
        )
        if arende is None:
            raise HTTPException(status_code=404, detail="Ärendet finns inte.")
        return await _med_varv(request, arende)
    if payload.status in KRAVER_MEDDELANDE and not meddelande:
        raise HTTPException(
            status_code=422, detail="Skriv ett meddelande till kunden när ärendet stängs eller behöver mer."
        )
    satt_testversion = payload.testversion_url is not None or payload.status in UTAN_TESTVERSION
    arende = await request.app.state.storage.andra_plattformsarende(
        arende_id,
        status=payload.status,
        handelse={
            "typ": "status",
            "meddelande": meddelande,
            "synlig_for_kund": True,
            "aktor": f"admin:{admin}" if admin else "plattformsadmin",
        },
        testversion_url=None if payload.status in UTAN_TESTVERSION else payload.testversion_url,
        satt_testversion=satt_testversion,
    )
    if arende is None:
        raise HTTPException(status_code=404, detail="Ärendet finns inte.")
    return await _med_varv(request, arende)


async def _med_varv(request: Request, arende: dict, varv: list | None = None) -> dict:
    """Ärendet i adminens vy med varven, kortet och granskningen, som i listan: svaret ersätter
    ärendet i panelen, så att granskarens rapport står kvar efter ett lägesbyte."""
    storage = request.app.state.storage
    if varv is None:
        varv = (await varv_per_arende(storage, [arende])).get(arende["id"])
    gr = await granskningar_for(storage, [arende])
    return adminvy(arende, varv, await kort_for(storage, arende, varv),
                   gr["granskningar"].get(str(arende["id"])), gr["kunde_inte_lasas"])


@router.post("/plattformsarenden/{arende_id}/ka/stoppa")
async def stoppa_kodande_agenten(request: Request, arende_id: str) -> dict:
    """Plattformsadmin stoppar den kodande agentens arbete med ärendet (planen 2026-12-04
    del L4). Det aktuella varvet blir stoppat och dirigenten tar aldrig ärendet igen.
    Kunden ser ingen ändring: ärendets läge står kvar tills admin byter det."""
    from ..ka.dirigent import stoppa

    kraev_uuid(arende_id, "Ärendet")
    admin = _uuid(request.headers.get(ADMIN_RUBRIK))
    utfall = await stoppa(request.app.state.storage, arende_id, av=f"admin:{admin}" if admin else "plattformsadmin")
    if utfall is None:
        raise HTTPException(status_code=404, detail="Ärendet finns inte.")
    arende = await request.app.state.storage.hamta_plattformsarende(arende_id)
    return await _med_varv(request, arende, utfall["varv"])


async def _ka_lage(request: Request) -> dict:
    """Dirigentens läge för plattformsadmin: pausen, spärren och månadens kostnad mot taket.
    Bara tider, heltal och fasta koder."""
    from datetime import datetime, timezone

    from ..config import get_settings
    from ..ka.dirigent import manadens_kostnad, manadens_start
    from ..ka.raknaren import lagesradens_backend, lagesradens_kunskap

    storage = request.app.state.storage
    settings = get_settings()
    nu = datetime.now(timezone.utc)
    inst = await storage.hamta_ka_installningar()
    varv = await storage.list_ka_varv_sedan(sedan=manadens_start(nu))
    # Kunskapsfilen rör aldrig varvets updated_at: de ihopslagna läses på sitt läge (uppgift 5.5).
    kunskaper = await storage.list_ka_varv_med_kunskap(lagen=("ihopslagen",)) \
        if getattr(settings, "ka_kunskap_pa", False) is True else []
    return {
        "pa": bool(settings.ka_pa),
        "pausad": bool(inst.get("pausad")),
        "pausad_at": inst.get("pausad_at"),
        "aterupptagen_at": inst.get("aterupptagen_at"),
        "sparr": inst.get("sparr"),
        "sparr_at": inst.get("sparr_at"),
        "manadens_kostnad_ore": manadens_kostnad(varv, nu=nu),
        "tak_ore_manad": int(settings.ka_tak_ore_manad),
        "tak_ore_korning": int(settings.ka_tak_ore_korning),
        # Räknaren (uppgift 5.4): månadens ihopslagna backendändringar och hur många av dem ingen
        # människa ändrat. None när backendspåret är av.
        "backend": lagesradens_backend(varv, settings=settings, nu=nu),
        # Samma räknare för kunskapsfilen (uppgift 5.5). None när kunskapsfilen är av.
        "kunskap": lagesradens_kunskap(kunskaper, settings=settings, nu=nu),
    }


@router.get("/ka/lage")
async def kodande_agentens_lage(request: Request) -> dict:
    """Den kodande agentens paus, spärr och månadskostnad (planen 2026-12-13, uppgift 1.9).
    Läses ur databasen, så att läget står kvar efter en omladdning."""
    return await _ka_lage(request)


@router.post("/ka/manniskans-vag")
async def ta_emot_manniskans_vag(request: Request, payload: KaManniskansVagRequest) -> dict:
    """Människans väg utan skrivarbete (planen 2026-12-13, uppgift 6.4): skillen
    sessionsgenomgang skickar sessionens sammanfattning i koder, tal och filnamn för ett
    ärendenummer när sessionen avslutas. Den läggs i det senaste protokollets `manniskans_vag`,
    och commits som bär numret läses samtidigt när GitHub-motparten finns. Bakom brytaren
    `KA_MANNISKANS_VAG_PA` (404 när den är av) och routerns master-nyckel. Svaret ekar aldrig
    det som nekades."""
    from datetime import datetime, timezone

    from ..config import get_settings
    from ..ka import manniskans_vag

    if not manniskans_vag.pa(get_settings()):
        raise HTTPException(status_code=404, detail="Not Found")
    motparter = getattr(request.app.state, "ka_motparter", None)
    try:
        rad = await manniskans_vag.ta_emot_sessionen(
            request.app.state.storage, getattr(motparter, "github", None), nummer=payload.nummer,
            sammanfattning=payload.sessionen, nu=datetime.now(timezone.utc),
        )
    except ValueError:
        raise HTTPException(status_code=422, detail="Sammanfattningen bär bara koder, tal och filnamn i repot.") from None
    if rad is None:
        raise HTTPException(status_code=404, detail="Ärendet har inget protokoll.")
    return {"nummer": rad["nummer"], "varv": rad["varv"], "manniskans_vag": rad["manniskans_vag"]}


@router.post("/ka/paus")
async def pausa_kodande_agenten(request: Request, payload: KaPausRequest) -> dict:
    """Plattformsadmin pausar eller återupptar dirigenten. Sparas i databasen och läses av
    dirigenten varje runda, så att ingen driftsättning behövs. Med pausen på tas inga nya
    ärenden och inga nya körningar startas; det som pågår läses färdigt. Återupptagandet
    stämplar tiden: säkringen räknar bara varv som slutat därefter."""
    from datetime import datetime, timezone

    from ..ka.dirigent import pausens_falt

    admin = _uuid(request.headers.get(ADMIN_RUBRIK))
    storage = request.app.state.storage
    falt = pausens_falt(
        await storage.hamta_ka_installningar(), pausad=payload.pausad, nu=datetime.now(timezone.utc),
        av=f"admin:{admin}" if admin else "plattformsadmin",
    )
    await storage.andra_ka_installningar(falt=falt)
    return await _ka_lage(request)
