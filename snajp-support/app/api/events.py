"""Plattformshändelser — det som gick fel, sparat i stället för utskrivet.

Före migration 026 fanns inga FastAPI-exception-handlers alls och ingen
middleware. Ohanterade fel gick till stdout på Render, där de rullar förbi
och försvinner vid nästa spin-down. Tre ställen i leads-koden svalde dessutom
fel utan spår. "Det funkar inte för kunden" gick alltså bara att felsöka
genom att be kunden göra om det medan någon tittade på loggen.

Loggningen får ALDRIG kasta vidare. Ett fel i felloggningen som fäller
requesten förvandlar en hanterbar bugg till ett avbrott, och gör dessutom
grundorsaken osynlig bakom sig själv.
"""

from __future__ import annotations

import errno
import logging
import traceback
from typing import Any

logger = logging.getLogger("snajp-support.events")

LEVELS = ("error", "warning", "info")


async def log_event(
    storage,
    *,
    level: str,
    source: str,
    message: str,
    tenant_id: str | None = None,
    run_id: str | None = None,
    detail: dict[str, Any] | None = None,
) -> None:
    """Skriver en rad till platform_events. Sväljer sina egna fel."""
    if level not in LEVELS:
        level = "error"
    try:
        await storage.log_platform_event(
            level=level,
            source=source,
            message=message[:2000],
            tenant_id=tenant_id,
            run_id=run_id,
            detail=detail or {},
        )
    except Exception:  # noqa: BLE001 — se modulens docstring
        logger.warning("platform_events: kunde inte skriva %s/%s", source, message[:80])


async def log_exception(
    storage,
    error: BaseException,
    *,
    source: str,
    tenant_id: str | None = None,
    run_id: str | None = None,
    extra: dict[str, Any] | None = None,
) -> None:
    """Som log_event, med traceback i detail.

    Tracebacken kapas: den är till för att peka ut raden, inte för att vara
    en andra kopia av koden i databasen.
    """
    detail = dict(extra or {})
    detail["traceback"] = "".join(
        traceback.format_exception(type(error), error, error.__traceback__)
    )[-4000:]
    detail["exception_type"] = type(error).__name__
    await log_event(
        storage,
        level="error",
        source=source,
        message=f"{type(error).__name__}: {error}",
        tenant_id=tenant_id,
        run_id=run_id,
        detail=detail,
    )


def _ar_kvotfel(error: Exception) -> bool:
    """Om felet är leverantörens kvottak snarare än vårt fel.

    Logiken bor i app/kvotfel.py sedan kreditslut-klassen byggdes — samma
    klassificerare ska svara i felhanteraren, i step_runnerns tålamodsloop
    och vid jobbläsningen, annars glider de isär. Namnet står kvar här för
    anropare och tester som redan känner det.
    """
    from ..kvotfel import ar_kvotfel

    return ar_kvotfel(error)


#: Nätverksfel på operativsystemsnivå som betyder "den andra sidan är inte
#: nåbar just nu". Övriga OSError (saknad fil, åtkomst nekad) är programfel.
_NATFEL = frozenset(
    {errno.ENETUNREACH, errno.EHOSTUNREACH, errno.ECONNREFUSED, errno.ECONNRESET,
     errno.ECONNABORTED, errno.ETIMEDOUT, errno.EPIPE}
)


def ar_beroendefel(error: BaseException) -> bool:
    """Tappade Redis, databasen eller nätet anslutningen, eller tog det för
    lång tid? Då är api:t friskt men tillfälligt utan ett beroende."""
    import asyncio

    if isinstance(error, (ConnectionError, TimeoutError, asyncio.TimeoutError)):
        return True
    if isinstance(error, OSError) and error.errno in _NATFEL:
        return True
    try:
        import redis.exceptions as redisfel

        if isinstance(error, (redisfel.ConnectionError, redisfel.TimeoutError, redisfel.BusyLoadingError)):
            return True
    except ImportError:  # pragma: no cover — redis står i requirements
        pass
    try:
        import asyncpg

        if isinstance(
            error,
            (asyncpg.PostgresConnectionError, asyncpg.InterfaceError, asyncpg.TooManyConnectionsError,
             asyncpg.CannotConnectNowError),
        ):
            return True
    except ImportError:  # pragma: no cover — asyncpg står i requirements
        pass
    return False


def install_exception_handler(app) -> None:
    """Fångar allt som ingen route hanterade.

    Registreras på Exception, inte på HTTPException: en 404 eller en 422 är
    ett svar, inte ett fel, och att logga dem hade dränkt notiscentret i
    normal trafik.
    """
    from fastapi import Request
    from fastapi.responses import JSONResponse

    from ..sparning import SCOPE_NYCKEL, anrops_id, inom

    @app.exception_handler(Exception)
    async def _unhandled(request: Request, error: Exception):  # noqa: ANN202
        # Den här hanteraren körs av Starlettes yttersta lager, utanför våra
        # mellanlager: anropets id finns i scopet, inte längre i
        # kontextvariabeln, och svaret passerar inte Sparning. Id:t sätts
        # därför tillbaka medan felet loggas, och läggs på svaret här.
        anrop = request.scope.get(SCOPE_NYCKEL)
        with inom(anrop):
            svar = await _hantera(request, error)
        if anrop:
            svar.headers["x-request-id"] = anrop
        return svar

    async def _hantera(request: Request, error: Exception):  # noqa: ANN202
        # LEVERANTÖRENS KVOT ÄR INTE EN KRASCH.
        #
        # Ett 429 från modelleverantören renderades som "Något gick fel på vår
        # sida. Felet är loggat" — samma svar som ett nullpointerfel. Det är
        # samma klass av vilseledning som resten av den här kodbasen redan
        # jagat: ett tillstånd som HAR en begriplig orsak presenterat som ett
        # okänt haveri.
        #
        # Kostnaden är konkret. Den som felsöker läser "felet är loggat", går
        # till loggen, och ser en stack som slutar i http-klienten. Att frågan
        # egentligen är "kvoten är slut, kolla planen" tar en halvtimme att
        # komma fram till. Det hände 2026-08-24.
        #
        # 429 vidare till klienten, inte 500: statuskoden är den enda delen av
        # svaret som en maskin läser, och en klient som gör om anropet direkt
        # gör kvotproblemet värre.
        if _ar_kvotfel(error):
            from ..kvotfel import KUNDTEXT_KVOT, ar_kreditslut, larma_kreditslut

            logger.warning(
                "Modelleverantören avvisade anropet på grund av kvot (%s %s).",
                request.method,
                request.url.path,
            )
            # KREDITSLUT är inte övergående: att be kunden försöka igen är
            # vilseledande, och rätt mottagare av beskedet är vi. Larmet
            # dedupliceras per dygn i larma_kreditslut.
            if ar_kreditslut(error):
                storage = getattr(request.app.state, "storage", None)
                if storage is not None:
                    # Tenant är okänd här — handlern fångar allt som ingen
                    # route hanterade, och att slå upp nyckeln igen vore en
                    # andra autentisering i en felväg. Plattformsnivå räcker:
                    # kreditslut träffar alla tenants samtidigt ändå.
                    await larma_kreditslut(storage, tenant_id=None, kalla="api")
                from ..kvotfel import KUNDTEXT_KREDITSLUT

                return JSONResponse(status_code=429, content={"error": KUNDTEXT_KREDITSLUT})
            return JSONResponse(status_code=429, content={"error": KUNDTEXT_KVOT})

        # ETT BEROENDE SOM ÄR NERE ÄR INTE ETT PROGRAMFEL (2026-11-10).
        #
        # Redis eller databasen som tappar anslutningen efter uppstart gav
        # samma 500 och samma text som ett nullpekarfel. 503 säger det som är
        # sant: tjänsten är tillfälligt otillgänglig, försök igen. Proxyn gör
        # om en GET på 503, och den som felsöker ser i loggen vilket beroende
        # det var utan att läsa en stack som slutar i en nätverksklient.
        if ar_beroendefel(error):
            logger.error(
                "Ett beroende svarade inte på %s %s: %s",
                request.method, request.url.path, type(error).__name__,
            )
            return JSONResponse(
                status_code=503,
                content={
                    "error": "Tjänsten är tillfälligt otillgänglig. Försök igen om en liten stund.",
                    "referens": anrops_id(),
                },
            )

        storage = getattr(request.app.state, "storage", None)
        if storage is not None:
            await log_exception(
                storage,
                error,
                source="api",
                extra={
                    "path": request.url.path,
                    "method": request.method,
                    # Samma id som svaret bär som `referens` och som står på
                    # loggraderna: det kunden citerar är det vi söker på.
                    "anrop": anrops_id(),
                    # Ingen query, ingen body: de kan innehålla kunddata, och
                    # ett notiscenter är inte rätt ställe att lagra den.
                },
            )
            # Felet når Snajp direkt: ett plattformsärende och ett prioriterat
            # mejl, avdubblat så att samma fel ger ett ärende (app/felrapport.py).
            # Efter loggningen och i bakgrunden: svaret väntar inte på det.
            from .. import felrapport

            felrapport.rapportera_i_bakgrunden(
                storage,
                kalla="api",
                kod=500,
                vag=request.url.path,
                metod=request.method,
                referens=anrops_id(),
                feltyp=type(error).__name__,
                # Spåret (filer, funktioner, rader) läses ur felet bara med GRANSKARE_PA på.
                undantag=error,
            )
        logger.exception("Ohanterat fel på %s %s", request.method, request.url.path)
        return JSONResponse(
            status_code=500,
            content={
                "error": "Något gick fel på vår sida. Felet är loggat.",
                "referens": anrops_id(),
            },
        )
