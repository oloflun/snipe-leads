"""Användarens kalenderkoppling (planen 2026-12-04, del F steg 3, 5 och 9).

## Vems kalender

Varje användares egen (antagande 7, agentens förslag). En användare har högst
en aktiv koppling. Koden prövar att användaren hör till kunden varje gång
(`kraev_medlem`): radspärren i databasen är per kund, inte per användare. En
användare som inte längre hör till kunden förlorar kopplingen när den används
nästa gång (`aktiv_for`).

## Nycklarna

Krypterade med INTEGRATION_NYCKEL (`hemligheter.kryptera`), i kolumnen
`nycklar`. De lämnar den här modulen som klartext bara till leverantörens
anrop, och skrivs aldrig i en logg, ett fel eller ett API-svar (`ut`).

## Förnyelsen

Vid användning: är åtkomstnyckeln på väg att gå ut förnyas den under lås.
Låset är dubbelt: ett asyncio-lås i processen och `fornyas_till` i databasen,
som en annan process respekterar. Den som inte får låset väntar och läser om
raden: den andra har då förnyat. Microsoft byter förnyelsenyckeln varje gång,
och den nya sparas i samma uppdatering som åtkomstnyckeln och det släppta
låset.

## Behöver kopplas om

Avvisar leverantören nycklarna (återkallad åtkomst, Googles sju dagar för ett
projekt i testläge, ett byte av lösenord hos Microsoft) får kopplingen läget
`behover_kopplas_om`, nycklarna tas bort och användaren får en notis
(`kundnotis.skicka_till_anvandare`, händelsen `kalender`).

## Frånkoppling

Raderar raden. Hos Google återkallas nycklarna först. Microsoft har ingen
återkallelse per nyckel: ytan säger var användaren tar bort appens åtkomst.
"""

from __future__ import annotations

import asyncio
import logging
from datetime import datetime, timedelta, timezone
from typing import Any

from ..integrationer import hemligheter
from . import leverantor
from .leverantor import AvvisadNyckel, Leverantorsfel, Nycklar, Upptagen

logger = logging.getLogger("snajp-support.kalender.koppling")

#: Så här långt före utgången förnyas åtkomstnyckeln.
MARGINAL = timedelta(minutes=2)
#: Låsets längd i databasen. Ett hängt jobb släpper det av sig självt.
LASTID = timedelta(seconds=30)
_VANTA_PA_LAS = 0.2
_FORSOK = 10

#: Felkoderna i `senaste_fel`. Aldrig leverantörens text.
FEL_AVVISADE = "nycklarna_avvisades"
FEL_LEVERANTOR = "leverantoren_svarade_inte"

#: Där användaren tar bort appens åtkomst hos Microsoft (ingen återkallelse per nyckel).
MICROSOFT_ATKOMST = ("https://myapps.microsoft.com", "https://account.live.com/consent/Manage")


class Kopplingsfel(ValueError):
    """Kopplingen går inte att göra eller använda. `kod` är stabil för ytan."""

    def __init__(self, kod: str) -> None:
        super().__init__(kod)
        self.kod = kod


def _tid(varde: Any) -> datetime | None:
    if varde in (None, ""):
        return None
    if isinstance(varde, datetime):
        return varde if varde.tzinfo else varde.replace(tzinfo=timezone.utc)
    t = datetime.fromisoformat(str(varde).replace("Z", "+00:00"))
    return t if t.tzinfo else t.replace(tzinfo=timezone.utc)


async def ar_medlem(storage: Any, tenant_id: str, user_id: str) -> bool:
    """Hör användaren till kunden? Samma uppslag som notisvägen (del B)."""
    try:
        medlemmar = await storage.list_notismottagare(tenant_id)
    except Exception:  # noqa: BLE001 — går det inte att pröva släpps ingen igenom
        logger.exception("Medlemmarna hos %s gick inte att läsa", tenant_id)
        return False
    return any(str(m.get("user_id")) == str(user_id) for m in medlemmar)


async def kraev_medlem(storage: Any, tenant_id: str, user_id: str) -> None:
    if not user_id or not await ar_medlem(storage, tenant_id, user_id):
        raise Kopplingsfel("inte_medlem")


def ut(rad: dict[str, Any]) -> dict[str, Any]:
    """Det ytan får se. Aldrig nycklarna, aldrig låset."""
    return {
        "id": str(rad["id"]),
        "leverantor": rad["leverantor"],
        "leverantor_namn": leverantor.VISNINGSNAMN.get(rad["leverantor"], rad["leverantor"]),
        "konto_epost": rad.get("konto_epost"),
        "behorigheter": list(rad.get("behorigheter") or []),
        "lage": rad["lage"],
        "senaste_fel": rad.get("senaste_fel"),
        "kopplad_at": str(rad.get("created_at") or "") or None,
        "aterkallas_hos_leverantoren": rad["leverantor"] == "google",
    }


def _krypterade(nycklar: Nycklar, *, gammal_fornyelse: str | None = None) -> str:
    return hemligheter.kryptera({
        "atkomst": nycklar.atkomst,
        # Utan ny förnyelsenyckel i svaret gäller den gamla.
        "fornyelse": nycklar.fornyelse or gammal_fornyelse or "",
    }) or ""


async def spara(storage: Any, tenant_id: str, *, user_id: str, namn: str, nycklar: Nycklar) -> dict[str, Any]:
    if not nycklar.fornyelse:
        # Utan förnyelsenyckel slutar kopplingen gälla inom en timme.
        raise Kopplingsfel("ingen_fornyelsenyckel")
    rad = await storage.spara_kalenderkoppling(
        tenant_id, user_id=user_id, leverantor=namn, konto_epost=nycklar.konto_epost,
        behorigheter=list(nycklar.behorigheter or leverantor.hamta(namn).behorigheter),
        nycklar=_krypterade(nycklar), atkomst_giltig_till=nycklar.giltig_till,
    )
    return ut(rad)


async def anvandarens(storage: Any, tenant_id: str, user_id: str) -> list[dict[str, Any]]:
    return [ut(k) for k in await storage.list_kalenderkopplingar(tenant_id, user_id=user_id)]


async def aktiv_for(storage: Any, tenant_id: str, user_id: str | None) -> dict[str, Any] | None:
    """Användarens aktiva koppling, eller None. En användare som inte längre
    hör till kunden förlorar kopplingen här (del F steg 9)."""
    if not user_id:
        return None
    kopplingar = await storage.list_kalenderkopplingar(tenant_id, user_id=str(user_id))
    if not kopplingar:
        return None
    if not await ar_medlem(storage, tenant_id, str(user_id)):
        for k in kopplingar:
            await _radera(storage, tenant_id, k)
        logger.info("En kalenderkoppling hos %s togs bort: användaren hör inte längre till kunden.", tenant_id)
        return None
    return next((k for k in kopplingar if k["lage"] == "aktiv" and k["leverantor"] in leverantor.tillgangliga()), None)


_las: dict[str, asyncio.Lock] = {}
#: Väntan på en annan process lås. Tester byter ut den.
_vanta = asyncio.sleep


async def atkomst(storage: Any, tenant_id: str, rad: dict[str, Any], *, nu: datetime | None = None) -> str:
    """En giltig åtkomstnyckel för kopplingen, förnyad under lås vid behov.
    Kastar AvvisadNyckel (läget är då satt och notisen skickad),
    Leverantorsfel och Kopplingsfel."""
    nu = nu or datetime.now(timezone.utc)
    if rad["lage"] != "aktiv":
        raise Kopplingsfel("behover_kopplas_om")
    nycklar = hemligheter.dekryptera(rad.get("nycklar"))
    giltig = _tid(rad.get("atkomst_giltig_till"))
    if nycklar.get("atkomst") and giltig and giltig - MARGINAL > nu:
        return nycklar["atkomst"]
    async with _las.setdefault(str(rad["id"]), asyncio.Lock()):
        return await _fornya(storage, tenant_id, str(rad["id"]), nu=nu)


async def _fornya(storage: Any, tenant_id: str, koppling_id: str, *, nu: datetime) -> str:
    for _ in range(_FORSOK):
        tagen = await storage.las_kalenderkoppling_for_fornyelse(tenant_id, koppling_id, nu=nu, till=nu + LASTID)
        if tagen is not None:
            break
        # Någon annan förnyar. Vänta och läs om: den andra har kanske redan gjort jobbet.
        await _vanta(_VANTA_PA_LAS)
        rad = await storage.get_kalenderkoppling(tenant_id, koppling_id)
        if rad is None or rad["lage"] != "aktiv":
            raise Kopplingsfel("behover_kopplas_om")
        giltig = _tid(rad.get("atkomst_giltig_till"))
        if giltig and giltig - MARGINAL > datetime.now(timezone.utc):
            return hemligheter.dekryptera(rad.get("nycklar"))["atkomst"]
    else:
        raise Leverantorsfel("fornyelselaset_upptaget")

    # Den som tagit låset kan ha fått det efter en annans förnyelse: läs om.
    giltig = _tid(tagen.get("atkomst_giltig_till"))
    gamla = hemligheter.dekryptera(tagen.get("nycklar"))
    if gamla.get("atkomst") and giltig and giltig - MARGINAL > nu:
        await storage.uppdatera_kalenderkoppling(tenant_id, koppling_id, falt={"fornyas_till": None})
        return gamla["atkomst"]
    lev = leverantor.hamta(tagen["leverantor"])
    try:
        nya = await lev.fornya(gamla.get("fornyelse") or "")
    except AvvisadNyckel:
        await markera_behover_kopplas_om(storage, tenant_id, tagen)
        raise
    except Exception:
        await storage.uppdatera_kalenderkoppling(
            tenant_id, koppling_id, falt={"fornyas_till": None, "senaste_fel": FEL_LEVERANTOR}
        )
        raise
    # Nyckeln, den roterade förnyelsenyckeln och det släppta låset i ett steg.
    await storage.uppdatera_kalenderkoppling(
        tenant_id, koppling_id,
        falt={
            "nycklar": _krypterade(nya, gammal_fornyelse=gamla.get("fornyelse")),
            "atkomst_giltig_till": nya.giltig_till,
            "fornyas_till": None,
            "senaste_fel": None,
        },
    )
    return nya.atkomst


async def markera_behover_kopplas_om(storage: Any, tenant_id: str, rad: dict[str, Any]) -> None:
    """Leverantören avvisade nycklarna: läget, inga nycklar kvar, och en notis
    till användaren. Kastar aldrig."""
    from ..notifications.kundnotis import skicka_till_anvandare

    try:
        await storage.uppdatera_kalenderkoppling(
            tenant_id, str(rad["id"]),
            falt={"lage": "behover_kopplas_om", "nycklar": None, "atkomst_giltig_till": None,
                  "fornyas_till": None, "senaste_fel": FEL_AVVISADE},
        )
    except Exception:  # noqa: BLE001
        logger.exception("Kopplingens läge kunde inte sättas")
        return
    logger.info("En kalenderkoppling hos %s behöver kopplas om.", tenant_id)
    await skicka_till_anvandare(
        storage, tenant_id, user_id=str(rad["user_id"]), handelse="kalender",
        objekt=f"kalender:{rad['id']}:{str(rad.get('updated_at') or '')[:40]}",
        vag="/dashboard/installningar/kalender",
    )


async def _radera(storage: Any, tenant_id: str, rad: dict[str, Any]) -> bool:
    """Återkallar hos leverantören när det går, och raderar raden. True när
    leverantören tog emot återkallelsen."""
    aterkallad = False
    try:
        nycklar = hemligheter.dekryptera(rad.get("nycklar"))
    except hemligheter.OlasbarHemlighetError:
        nycklar = {}
    nyckel = nycklar.get("fornyelse") or nycklar.get("atkomst")
    if nyckel and rad["leverantor"] in leverantor.tillgangliga():
        try:
            aterkallad = await leverantor.hamta(rad["leverantor"]).aterkalla(nyckel)
        except Exception as fel:  # noqa: BLE001 — frånkopplingen raderar ändå
            logger.warning("Återkallelsen hos %s misslyckades (%s)", rad["leverantor"], type(fel).__name__)
    await storage.radera_kalenderkoppling(tenant_id, str(rad["id"]))
    return aterkallad


async def koppla_fran(storage: Any, tenant_id: str, *, user_id: str, koppling_id: str) -> dict[str, Any]:
    """Användarens egen frånkoppling. Kastar Kopplingsfel om kopplingen inte
    är användarens."""
    rad = await storage.get_kalenderkoppling(tenant_id, koppling_id)
    if rad is None or str(rad["user_id"]) != str(user_id):
        raise Kopplingsfel("finns_inte")
    aterkallad = await _radera(storage, tenant_id, rad)
    logger.info("En kalenderkoppling hos %s kopplades från av användaren.", tenant_id)
    return {
        "frankopplad": True,
        "leverantor": rad["leverantor"],
        "aterkallad": aterkallad,
        # Microsoft: användaren tar bort appens åtkomst själv.
        "ta_bort_atkomst_hos": list(MICROSOFT_ATKOMST) if rad["leverantor"] == "microsoft" else [],
    }


async def upptagen_tid(
    storage: Any, tenant_id: str, user_id: str | None, fran: datetime, till: datetime
) -> list[Upptagen] | None:
    """När användaren är upptagen mellan `fran` och `till`, eller None utan
    aktiv koppling. Bara intervall: inga ämnen, inga deltagare."""
    rad = await aktiv_for(storage, tenant_id, user_id)
    if rad is None:
        return None
    lev = leverantor.hamta(rad["leverantor"])
    nyckel = await atkomst(storage, tenant_id, rad)
    try:
        return await lev.upptagen(nyckel, fran, till)
    except AvvisadNyckel:
        await markera_behover_kopplas_om(storage, tenant_id, await storage.get_kalenderkoppling(tenant_id, str(rad["id"])) or rad)
        raise
