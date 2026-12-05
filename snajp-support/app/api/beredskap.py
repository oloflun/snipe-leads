"""Redo att skicka (planen 2026-12-04, P1, docs/plan-buddy/p1.md).

* `GET /api/leads/beredskap`: vad som saknas innan kundens leadsmejl kan gå ut
  (app/leads/beredskap.py). Kom igång, Godkänn-knappen och felraden läser den.
* `GET`/`PUT /api/kunduppgifter`: kundens egna uppgifter i utskicken
  (företagsnamn, org.nr, företagsadress, policylänk), Inställningar › Företaget.
* `POST /api/kunduppgifter/policylank`: uppstarten letar upp policylänken på
  kundens webbplats och fyller fältet när det är tomt (app/leads/policylank.py).

Kundens nyckel (`require_tenant`). Läsrollen stoppas i Next-proxyn; ett
kundbesök (`is_test`, som proxyn lägger på) får läsa men aldrig skriva: det
hade varit plattformsadminens egna ord i kundens utskick. Demonyckeln får
läsa men aldrig skriva: den står som standardvärde i källkoden och är därmed
känd (samma skäl som `require_crm_nyckel`).

Sökningen efter policylänken hämtar sidor på nätet och håller en tråd. Den
har därför fyra gränser (granskningen 2026-12-05): ett tak per kund och
timme, en sökning per kund i taget, ett fåtal samtidiga sökningar i egna
trådar (aldrig den delade trådpoolen, som resten av appen lever på) och en
klocka för hela sökningen i hämtaren (app/leads/policylank.py).
"""

from __future__ import annotations

import asyncio
from concurrent.futures import ThreadPoolExecutor

from fastapi import APIRouter, Depends, Header, HTTPException, Query, Request

from .. import testlage
from ..config import get_settings
from ..leads import kunduppgifter
from ..leads import orgnr as orgnr_mod
from ..leads.beredskap import utskicksberedskap
from ..storage.base import _kunduppgifter
from . import rate_limit_db
from .deps import require_tenant
from .schemas import KunduppgifterRequest, PolicylankRequest

router = APIRouter()

#: Felkoderna i `detail.code`, med text på båda språken (irisAnrop läser
#: `code`, `meddelande` och `message`).
_FEL: dict[str, tuple[int, str, str]] = {
    "kundbesok": (
        403,
        "Under ett kundbesök ändras inte kundens uppgifter.",
        "The customer's details are not changed during a customer visit.",
    ),
    "demonyckel": (
        403,
        "Demonyckeln får läsa uppgifterna men inte ändra dem.",
        "The demo key can read these details but not change them.",
    ),
    "for_manga_sokningar": (
        429,
        "Policylänken har sökts för många gånger den senaste timmen. Fyll i den själv eller försök igen senare.",
        "The policy link has been searched for too many times in the last hour. Enter it yourself or try again later.",
    ),
    "sokning_pagar": (
        409,
        "En sökning efter policylänken pågår redan. Vänta tills den är klar.",
        "A search for the policy link is already running. Wait until it has finished.",
    ),
    "sokning_upptagen": (
        429,
        "Många webbplatser söks igenom just nu. Försök igen om en stund.",
        "Many websites are being searched right now. Try again in a moment.",
    ),
    "foretagsnamn": (
        422,
        "Fyll i företagsnamnet. Mottagaren ska se vem som skriver.",
        "Enter the company name. The recipient must see who is writing.",
    ),
    "orgnr": (
        422,
        "Organisationsnumret ska ha tio siffror, till exempel 556677-8899.",
        "The organisation number has ten digits, for example 556677-8899.",
    ),
    "foretagsadress": (
        422,
        "Skriv en postadress, till exempel Gatan 1, 123 45 Orten.",
        "Enter a postal address, for example Street 1, 123 45 Town.",
    ),
    "webbplats": (
        422,
        "Ange er egen webbplats, till exempel bolaget.se.",
        "Enter your own website, for example company.com.",
    ),
    "policy_url": (
        422,
        "Policylänken ska vara en webbadress, till exempel https://bolaget.se/integritetspolicy.",
        "The policy link must be a web address, for example https://company.com/privacy.",
    ),
}


def _fel(kod: str, sv: str | None = None, en: str | None = None) -> HTTPException:
    """Felet med kodens standardtext, eller med en text som säger just vad som
    var fel i fältet (`kunduppgifter.Faltfel`). Koden är densamma: formuläret
    sätter felet vid fältet med det namnet."""
    status, standard_sv, standard_en = _FEL[kod]
    sv, en = sv or standard_sv, en or standard_en
    return HTTPException(
        status_code=status,
        detail={"kod": kod, "code": kod, "message": en, "message_en": en, "meddelande": sv},
    )


async def _ej_demonyckel(x_api_key: str | None = Header(default=None)) -> None:
    """Skrivvägarna tar inte demonyckeln. Den står som standardvärde i
    källkoden; med den gick demokundens namn och policylänk att byta, och
    sökningen att köra utan egen nyckel."""
    if x_api_key and x_api_key == get_settings().snajp_demo_api_key:
        raise _fel("demonyckel")


def policy_url_ur(text: str) -> str:
    """Policylänken normaliserad, eller ValueError. Reglerna bor i
    leads/kunduppgifter.py och delas med adminvägen."""
    return kunduppgifter.policy_url_ur(text)


@router.get("/api/leads/beredskap")
async def beredskap(
    request: Request,
    ko: str | None = Query(default=None, max_length=64),
    tenant: dict = Depends(require_tenant),
) -> dict:
    """Kraven för kundens utskick. Med `ko` (en köpost i granskningskön) säger
    varje krav i `galler` om det stoppar just det utkastets mottagare.

    Köpostens id och inte adressen: mottagarens adress ska inte stå i en
    adressrad som hamnar i åtkomstloggar. En köpost som inte finns hos kunden
    ger beredskapen utan mottagare."""
    storage = request.app.state.storage
    tid = tenant["tenant_id"]
    adress = None
    if ko and ko.strip():
        from ..leads import svarsadress

        try:
            post = await storage.get_send_queue_item(tid, ko.strip())
        except Exception:  # noqa: BLE001 — ett id som inte är ett uuid
            post = None
        if post and post.get("thread_id"):
            trad = await storage.get_outreach_thread(tid, post["thread_id"])
            adress = svarsadress.mottagare(trad) or None
    return await utskicksberedskap(storage, tid, slug=testlage.slug_ur(tenant), mottagare=adress)


@router.get("/api/kunduppgifter")
async def hamta_kunduppgifter(request: Request, tenant: dict = Depends(require_tenant)) -> dict:
    """Kundens fyra uppgifter i utskicken. `policy_url_kalla` är "webbplats"
    när länken är den som sökningen hittade och kunden inte sparat den själv:
    fältet säger då att den ska kontrolleras."""
    return _kunduppgifter(await request.app.state.storage.get_tenant(tenant["tenant_id"]))


@router.put("/api/kunduppgifter", dependencies=[Depends(_ej_demonyckel)])
async def spara_kunduppgifter(
    request: Request,
    payload: KunduppgifterRequest,
    is_test: bool = Query(default=False),
    tenant: dict = Depends(require_tenant),
) -> dict:
    """Sparar de fält som skickats med. None rör inte, tom sträng nollställer
    (utom namnet). Svarar med alla fyra fälten och vilka som sparades."""
    if is_test or payload.is_test:
        raise _fel("kundbesok")
    falt = payload.model_dump(exclude={"is_test"})

    # Det som sparas här skrivs ordagrant i foten under varje mejl. Reglerna
    # (inga styrtecken, en adress är en adress, en länk är en webbadress) bor
    # i leads/kunduppgifter.py och säger själva vad som var fel.
    try:
        for namn in ("foretagsnamn", "orgnr"):
            if falt[namn] is not None:
                kunduppgifter.utan_styrtecken(namn, falt[namn])
        if falt["foretagsadress"] is not None:
            falt["foretagsadress"] = kunduppgifter.postadress_ur(falt["foretagsadress"])
        if falt["policy_url"] is not None:
            falt["policy_url"] = kunduppgifter.policy_url_ur(falt["policy_url"])
    except kunduppgifter.Faltfel as fel:
        raise _fel(fel.falt, fel.sv, fel.en) from None
    if falt["foretagsnamn"] is not None and not falt["foretagsnamn"].strip():
        raise _fel("foretagsnamn")
    if falt["orgnr"] is not None and falt["orgnr"].strip():
        try:
            falt["orgnr"] = orgnr_mod.formatera(orgnr_mod.validera_format(falt["orgnr"]))
        except (orgnr_mod.OgiltigtOrgnrError, ValueError):
            raise _fel("orgnr") from None

    sparat = sorted(namn for namn, varde in falt.items() if varde is not None)
    storage = request.app.state.storage
    tid = tenant["tenant_id"]
    if not sparat:
        return {**await hamta_kunduppgifter(request, tenant), "sparat": []}
    try:
        svar = await storage.spara_kunduppgifter(tid, **falt)
    except ValueError:
        raise _fel("foretagsnamn") from None
    await storage.log_platform_event(
        level="info",
        source="kunduppgifter",
        message=f"Kunden ändrade sina uppgifter i utskicken: {', '.join(sparat)}.",
        tenant_id=tid,
    )
    return {**svar, "sparat": sparat}


#: Hela sökningen inom proxyns nio sekunder per försök (`ATTEMPT_TIMEOUT_MS`).
POLICYSOK_S = 7.5

#: Sökningar per kund och timme (rate_limit_db:s fönster), som kunskapsbasens
#: skanning. Uppstarten söker en gång; resten är utrymme för ett nytt försök.
POLICYSOK_PER_TIMME = 5
POLICYSOK = "policysok"

#: Sökningar som får pågå samtidigt, över alla kunder. De körs i en egen pool:
#: en trög sajt får aldrig ta trådar från den delade poolen (`to_thread`), som
#: bär resten av appens blockerande arbete.
POLICYSOK_SAMTIDIGA = 4
_pool = ThreadPoolExecutor(max_workers=POLICYSOK_SAMTIDIGA, thread_name_prefix="policysok")

#: Kunder vars sökning pågår. En kund får en ny först när trådens arbete är
#: klart, inte när svaret gått iväg: annars staplas trådar bakom en trög sajt.
_pagaende: set[str] = set()


def _policysok(webbplats: str) -> str | None:
    """Sökningen, utbytbar i testerna (ingen nätverkstrafik där)."""
    from ..leads.policylank import hitta_policylank

    return hitta_policylank(webbplats, deadline_s=POLICYSOK_S - 0.5)


async def _sok_med_grans(tid: str, webbplats: str) -> str | None:
    """Kör sökningen i den egna poolen och väntar högst POLICYSOK_S. Kunden
    står kvar i `_pagaende` tills tråden är klar, även om väntan gav upp."""
    try:
        jobb = _pool.submit(_policysok, webbplats)
    except BaseException:
        _pagaende.discard(tid)
        raise
    jobb.add_done_callback(lambda _klar: _pagaende.discard(tid))
    try:
        return await asyncio.wait_for(asyncio.shield(asyncio.wrap_future(jobb)), timeout=POLICYSOK_S)
    except asyncio.TimeoutError:
        return None
    except Exception:  # noqa: BLE001 — en sökning som kraschar är ingen träff
        return None


@router.post("/api/kunduppgifter/policylank", dependencies=[Depends(_ej_demonyckel)])
async def hitta_policylank(
    request: Request,
    payload: PolicylankRequest,
    is_test: bool = Query(default=False),
    tenant: dict = Depends(require_tenant),
) -> dict:
    """Letar upp policylänken på kundens webbplats och sparar den om fältet är
    tomt. Svarar `{policy_url, hittad, redan}`: `redan` när kunden redan hade
    en länk (den skrivs aldrig över), `hittad` när sökningen fyllde fältet.
    Ingen träff är inget fel: kunden fyller i länken under Inställningar ›
    Företaget, och beredskapen säger det.

    Att adressen är publik prövas av hämtaren, inför varje hämtning och under
    sökningens klocka (`SnabbHamtare`), inte här."""
    if is_test or payload.is_test:
        raise _fel("kundbesok")
    from ..leads.discovery import normalisera_webbplats, webbplats_ar_bolagets

    try:
        webbplats = normalisera_webbplats(payload.webbplats.strip())
    except Exception:  # noqa: BLE001 — en adress som inte går att tolka
        raise _fel("webbplats") from None
    if not webbplats_ar_bolagets(webbplats):
        raise _fel("webbplats")

    storage = request.app.state.storage
    tid = tenant["tenant_id"]
    befintlig = ((await storage.get_tenant(tid)) or {}).get("policy_url")
    if befintlig:
        return {"policy_url": befintlig, "hittad": False, "redan": True}

    # Prövningen och bokningen utan await emellan: två anrop i samma ögonblick
    # får aldrig båda en tråd.
    if tid in _pagaende:
        raise _fel("sokning_pagar")
    if len(_pagaende) >= POLICYSOK_SAMTIDIGA:
        raise _fel("sokning_upptagen")
    _pagaende.add(tid)
    try:
        tak = [rate_limit_db.Scope("tenant", tid, POLICYSOK_PER_TIMME, POLICYSOK)]
        try:
            await rate_limit_db.enforce(storage, tak)
        except rate_limit_db.RateLimitDbExceededError:
            raise _fel("for_manga_sokningar") from None
        # Sökningen räknas när den startar, så att fem snabba försök inte blir tio.
        await rate_limit_db.record(storage, tak, 1)
    except BaseException:
        _pagaende.discard(tid)
        raise
    hittad = await _sok_med_grans(tid, webbplats)

    if not hittad:
        return {"policy_url": None, "hittad": False, "redan": False}
    try:
        hittad = policy_url_ur(hittad)
    except ValueError:
        return {"policy_url": None, "hittad": False, "redan": False}
    # Bara om fältet fortfarande är tomt: kunden kan ha sparat en länk medan
    # sökningen hämtade sidor, och den går före.
    if not await storage.fyll_policylank_om_tom(tid, hittad):
        nu = ((await storage.get_tenant(tid)) or {}).get("policy_url")
        return {"policy_url": nu, "hittad": False, "redan": bool(nu)}
    await storage.log_platform_event(
        level="info",
        source="kunduppgifter",
        message="Policylänken hittades på kundens webbplats och sparades.",
        tenant_id=tid,
        detail={"policy_url": hittad},
    )
    return {"policy_url": hittad, "hittad": True, "redan": False}
