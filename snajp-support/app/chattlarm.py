"""Chattens utfall: en strukturerad loggrad per svar, och ett larm när svaren
börjar misslyckas.

## Varför den finns

Före 2026-12-01 fanns tre larm kring chatten: slut på AI-kredit
(`kvotfel.larma_kreditslut`), supportens dygnsbudget (`budget.py`) och den
yttre övervakningen var femtonde minut (`scripts/overvakning.py`), som bara
ser om tjänsterna SVARAR. Ingen av dem märker det vanligaste felet: api:t är
uppe, hälsokontrollen är grön, och varje chattsvar misslyckas ändå (modellen
svarar inte, ett beroende har bytt form, en deploy bär ett fel). Det hände
2026-11-30, när ett underberoende till modellklienten gjorde att varje
klient kastade vid bygget medan `/health` svarade ok. Kunden hade varit den
som upptäckte det.

## Vad den gör

Varje avslutad chattkörning bokförs här (`bokfor`, anropad av
`app/api/chat.py:_process`):

1. **En loggrad** med utfall, tid i millisekunder, felklass, jobb och kund.
   Med `LOG_FORMAT=json` ligger fälten som egna nycklar (`app/sparning.py`),
   så att det går att söka och räkna på dem.
2. **Ett glidande fönster** över den senaste halvtimmens körningar. När
   minst `MINST_FEL` har misslyckats och de är minst `MINST_ANDEL` av
   fönstret skrivs en rad i platform_events och ett prioriterat mejl går
   till oss, högst en gång per timme så länge felet står kvar.

Trösklarna är satta för LITEN trafik. En pilotkund har några samtal i
timmen: ett larm som kräver tjugo fel hade aldrig löst ut. Tre fel som är
minst hälften av en halvtimmes svar är sällsynt av en slump och vanligt när
något är trasigt.

## Vad den inte gör

- Fönstret bor i processminnet. Det nollställs vid en omstart och delas inte
  mellan processer; api:t kör en process (docs/stabilitet-2026-11).
- Den ser bara körningar som AVSLUTAS. En process som dör mitt i ett svar
  bokför ingenting; det fallet fångas av jobbets tidsgräns och av den yttre
  övervakningen.
- Kreditslut räknas inte: det har sitt eget larm, och hade annars gett två
  mejl om samma sak.
- Testkörningar (`is_test`) räknas inte.

Kastar aldrig. Ett fel här får inte göra ett lyckat svar till ett
misslyckat jobb.
"""

from __future__ import annotations

import logging
import time
from collections import Counter, deque
from dataclasses import dataclass, field
from datetime import datetime, timezone

logger = logging.getLogger("snajp-support.chatt")

#: Hur långt bakåt fönstret ser.
FONSTER_SEKUNDER = 30 * 60
#: Så många misslyckade svar krävs i fönstret ...
MINST_FEL = 3
#: ... och de ska vara minst den här andelen av fönstrets svar.
MINST_ANDEL = 0.5
#: Ett svar som tar längre än så loggas som varning: det gick fram, men
#: besökaren har troligen redan gett upp.
LANGSAMT_MS = 30_000
#: Fönstret håller högst så här många körningar (skydd mot obegränsat minne).
_MAX_UTFALL = 2_000

#: Stopp: en besökare som nekas innan något jobb finns (tak, slut budget, full
#: kö). Så många stopp av SAMMA slag för SAMMA kund inom fönstret ger ett larm.
#: En enstaka besökare som når sitt tak är taket som gör sitt jobb; tio stopp
#: på en timme är besökare som inte får hjälp.
STOPP_FONSTER_SEKUNDER = 60 * 60
STOPP_MINST = 10
#: En fråga som väntat i kö längre än så räknas som ett fel i felprocentlarmet,
#: också om svaret sedan blir bra: besökaren har väntat i över en minut på att
#: någon ens ska börja.
KOTID_LARM_S = 60
#: Högst så här många par av kund och slag hålls i minnet.
_MAX_STOPPNYCKLAR = 2_000

#: Vad varje slag betyder, för den som läser larmet.
_STOPPSLAG = {
    "tak_timme": "en besökares eller en adress tak per timme är nått",
    "tak_dygn": "en besökares tak per dygn är nått",
    "tak_kund": "kundens tak per timme för chatten är nått, och alla kundens besökare stoppas",
    "budget": "kundens dygnsbudget är slut, och alla kundens besökare stoppas till i morgon",
    "ko_full": "kön är full, och nya frågor tas inte emot",
    "kunde_inte_ta_emot": "frågor går inte att lägga i kön (Redis)",
}


@dataclass(frozen=True)
class Utfall:
    tid: float
    lyckades: bool
    ms: float
    tenant_id: str | None = None
    klass: str | None = None


@dataclass(frozen=True)
class Lage:
    """Fönstrets läge efter en bokföring."""

    antal: int
    fel: int
    larma: bool
    kunder: tuple[str, ...] = ()
    klasser: dict[str, int] = field(default_factory=dict)

    @property
    def andel(self) -> float:
        return self.fel / self.antal if self.antal else 0.0


class Felfonster:
    """Glidande fönster över chattens senaste körningar."""

    def __init__(self) -> None:
        self._utfall: deque[Utfall] = deque(maxlen=_MAX_UTFALL)

    def registrera(self, utfall: Utfall) -> Lage:
        self._utfall.append(utfall)
        return self.lage(utfall.tid)

    def lage(self, nu: float) -> Lage:
        grans = nu - FONSTER_SEKUNDER
        while self._utfall and self._utfall[0].tid < grans:
            self._utfall.popleft()
        felen = [u for u in self._utfall if not u.lyckades]
        antal, fel = len(self._utfall), len(felen)
        return Lage(
            antal=antal,
            fel=fel,
            larma=fel >= MINST_FEL and antal > 0 and fel / antal >= MINST_ANDEL,
            kunder=tuple(sorted({u.tenant_id for u in felen if u.tenant_id})),
            klasser=dict(Counter(u.klass or "okänt" for u in felen)),
        )

    def nollstall(self) -> None:
        self._utfall.clear()


_fonster = Felfonster()
#: Timblocket för det senast skickade larmet. Ett larm per timme räcker så
#: länge felet står kvar; händelseloggen och loggraderna bär frekvensen.
_senaste_larmblock: str | None = None


#: Stoppens tidpunkter per (kund, slag), och timblocket för det senaste larmet.
_stopp: dict[tuple[str, str], deque[float]] = {}
_stopplarm: dict[tuple[str, str], str] = {}


def nollstall() -> None:
    """Tömmer fönstren och larmminnet. För testerna."""
    global _senaste_larmblock
    _fonster.nollstall()
    _senaste_larmblock = None
    _stopp.clear()
    _stopplarm.clear()


def _timblock(nu: datetime) -> str:
    return nu.strftime("%Y-%m-%dT%H")


async def bokfor(
    storage,
    *,
    tenant_id: str | None,
    job_id: str,
    lyckades: bool,
    ms: float,
    klass: str | None = None,
    is_test: bool = False,
    raknas: bool = True,
) -> None:
    """Bokför en avslutad chattkörning. Kastar aldrig.

    `klass` är felets slag (undantagets typnamn, eller "kvot"/"kreditslut"),
    aldrig dess text: texten kan bära kundens ord eller leverantörens svar.
    `raknas=False` loggar körningen utan att den går in i larmets fönster.
    """
    try:
        ms = max(0.0, float(ms))
        falt = {
            "handelse": "chattsvar",
            "utfall": "ok" if lyckades else "fel",
            "ms": int(ms),
            "klass": klass,
            "job": job_id,
            "tenant": tenant_id,
            "test": bool(is_test),
        }
        if not lyckades:
            niva = logging.ERROR
        elif ms > LANGSAMT_MS:
            niva = logging.WARNING
        else:
            niva = logging.INFO
        logger.log(
            niva,
            "chattsvar utfall=%s ms=%d klass=%s job=%s tenant=%s test=%s",
            falt["utfall"],
            falt["ms"],
            klass or "-",
            job_id,
            tenant_id or "-",
            falt["test"],
            extra={"falt": falt},
        )
        if is_test or not raknas:
            return
        lage = _fonster.registrera(
            Utfall(tid=time.monotonic(), lyckades=lyckades, ms=ms, tenant_id=tenant_id, klass=klass)
        )
        if not lyckades and lage.larma:
            await _larma(storage, lage)
    except Exception:  # noqa: BLE001 — bokföringen får aldrig fälla ett svar
        logger.warning("chattlarm: bokföringen misslyckades", exc_info=True)


async def _larma(storage, lage: Lage) -> None:
    global _senaste_larmblock
    block = _timblock(datetime.now(timezone.utc))
    if _senaste_larmblock == block:
        return
    _senaste_larmblock = block

    minuter = FONSTER_SEKUNDER // 60
    slag = ", ".join(f"{namn} ({antal})" for namn, antal in sorted(lage.klasser.items()))
    mening = (
        f"Chatten misslyckas ofta: {lage.fel} av {lage.antal} svar de senaste "
        f"{minuter} minuterna gick inte att ta fram"
    )
    kund = lage.kunder[0] if len(lage.kunder) == 1 else ("flera kunder" if lage.kunder else "okänd kund")

    try:
        from .api.events import log_event

        await log_event(
            storage,
            level="error",
            source="chat",
            message=mening,
            tenant_id=lage.kunder[0] if len(lage.kunder) == 1 else None,
            detail={
                "klass": "felprocent",
                "fel": lage.fel,
                "antal": lage.antal,
                "andel": round(lage.andel, 2),
                "fonster_minuter": minuter,
                "felklasser": lage.klasser,
                "kunder": list(lage.kunder),
            },
        )
    except Exception:  # noqa: BLE001 — larmet får aldrig skugga grundfelet
        logger.warning("chattlarm: kunde inte skriva larmet till platform_events")

    try:
        from .notifications.prioriterat_mejl import skicka_prioriterat

        await skicka_prioriterat(
            "Chatten misslyckas ofta",
            tenant_id=kund,
            vad=(
                f"{mening}. Besökarna får ett vänligt felbesked i stället för ett svar. "
                f"Felens slag: {slag or 'okänt'}."
            ),
            varfor=(
                "Hälsokontrollen kan vara grön ändå: den ser om tjänsten svarar, inte om "
                "svaren går att ta fram. Se händelserna (källa chat) och api:ts logg "
                "(sök på handelse=chattsvar utfall=fel). Vanliga orsaker: modellen svarar "
                "inte eller långsamt, kvoten är nådd, eller en deploy bär ett fel."
            ),
            lank="/admin/handelser",
            nyckel=f"chattfel:{block}",
        )
    except Exception:  # noqa: BLE001
        logger.warning("chattlarm: kunde inte skicka larmet")


async def bokfor_stopp(storage, *, tenant_id: str | None, slag: str) -> None:
    """Bokför att en besökare stoppades innan något jobb fanns. Kastar aldrig.

    `slag` är beskedets kod (tak_timme, tak_dygn, tak_kund, budget, ko_full,
    kunde_inte_ta_emot), aldrig frågans text. Felprocentlarmet ovan ser bara
    körningar, så utan den här raden syntes en stoppad besökare ingenstans.
    """
    try:
        logger.warning(
            "chattstopp slag=%s tenant=%s",
            slag,
            tenant_id or "-",
            extra={"falt": {"handelse": "chattstopp", "slag": slag, "tenant": tenant_id}},
        )
        nu = time.monotonic()
        nyckel = (tenant_id or "-", slag)
        if nyckel not in _stopp and len(_stopp) >= _MAX_STOPPNYCKLAR:
            # Hellre ett tappat fönster än ett minne som växer utan gräns.
            _stopp.pop(next(iter(_stopp)))
        tider = _stopp.setdefault(nyckel, deque(maxlen=_MAX_UTFALL))
        tider.append(nu)
        while tider and tider[0] < nu - STOPP_FONSTER_SEKUNDER:
            tider.popleft()
        if len(tider) >= STOPP_MINST:
            await _larma_stopp(storage, tenant_id, slag, len(tider))
    except Exception:  # noqa: BLE001 — bokföringen får aldrig fälla ett svar
        logger.warning("chattlarm: stoppet gick inte att bokföra", exc_info=True)


async def _larma_stopp(storage, tenant_id: str | None, slag: str, antal: int) -> None:
    block = _timblock(datetime.now(timezone.utc))
    nyckel = (tenant_id or "-", slag)
    if _stopplarm.get(nyckel) == block:
        return
    _stopplarm[nyckel] = block

    minuter = STOPP_FONSTER_SEKUNDER // 60
    betyder = _STOPPSLAG.get(slag, "okänt slag")
    mening = (
        f"Besökare stoppas i chatten: {antal} frågor har nekats de senaste "
        f"{minuter} minuterna (slag {slag}: {betyder})"
    )
    try:
        from .api.events import log_event

        await log_event(
            storage,
            level="warning",
            source="chat",
            message=mening,
            tenant_id=tenant_id,
            detail={"klass": "chattstopp", "slag": slag, "antal": antal, "fonster_minuter": minuter},
        )
    except Exception:  # noqa: BLE001 — larmet får aldrig skugga det som hände
        logger.warning("chattlarm: kunde inte skriva stopplarmet till platform_events")

    try:
        from .notifications.prioriterat_mejl import skicka_prioriterat

        await skicka_prioriterat(
            "Besökare stoppas i chatten",
            tenant_id=tenant_id or "okänd kund",
            vad=f"{mening}. Besökarna får ett vänligt besked i stället för ett svar.",
            varfor=(
                "Chatten visar aldrig serverns text för besökaren, så det här larmet är "
                "stället där stoppen syns. Taken står i app/api/rate_limit_db.py och "
                "budgeten i app/budget.py (SUPPORT_BUDGET_<SLUG>). Är det missbruk gör "
                "taken sitt jobb; är det riktiga besökare är talen för låga. Sök i api:ts "
                "logg på handelse=chattstopp."
            ),
            lank="/admin/handelser",
            nyckel=f"chattstopp:{tenant_id or '-'}:{slag}:{block}",
        )
    except Exception:  # noqa: BLE001
        logger.warning("chattlarm: kunde inte skicka stopplarmet")
