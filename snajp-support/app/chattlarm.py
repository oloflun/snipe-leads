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


def nollstall() -> None:
    """Tömmer fönstret och larmminnet. För testerna."""
    global _senaste_larmblock
    _fonster.nollstall()
    _senaste_larmblock = None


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
