"""Rate limiting som överlever en omstart — tre oberoende tak, räknade i
LLM-anrop.

Skiljer sig från `rate_limit.py` (som blir kvar för demons IP-tak, se nedan)
på den enda punkt som betyder något i drift: räknaren ligger i databasen, inte
i processminnet. Rendes free-tier spinner ner efter 15 minuter, och varje
uppvakning nollställde det gamla taket. Ett tak som nollställs vid inaktivitet
skyddar inte mot den enda trafik som faktiskt är farlig — den som kommer i
skov efter en tyst period.

Varför LLM-anrop och inte meddelanden: ett supportsvar är sex skill-steg, ett
research-steg åtta. Ett tak i meddelanden mäter alltså kostnaden med sex till
åtta gångers fel, och felet är olika stort för olika agenter.

Ordningen är kontrollera-först, bokför-efter. Kontrollen sker innan körningen
startar och bokföringen när den är klar, med det antal anrop den faktiskt
gjorde. Det betyder att en kund kan passera taket med som mest EN körning
(sex till åtta anrop) — priset för att slippa tråda en räknare genom varje
LLM-anropsplats i koden.

# ponytail: taket kan överskridas med en körning. Flytta kontrollen in i
# step_runner via en contextvar den dagen den precisionen är värd sitt pris.

Fail-open: går uppslaget inte att göra släpps anropet igenom och en varning
loggas. Att stoppa en betalande kunds support för att vår egen mätning
krånglar vore ett värre fel än att missa ett tak en timme.
"""

from __future__ import annotations

import hashlib
import ipaddress
import logging
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone

logger = logging.getLogger(__name__)

WINDOW = timedelta(hours=1)
DAY = timedelta(hours=24)
LLM_CALL = "llm_call"

#: Taken. Vilket som helst som slår stoppar anropet.
#:
#: Tenant-taket är den bärande kostnadsspärren och ligger på TENANTEN, inte på
#: personen — annars blir kvoten en funktion av hur många kunden bjudit in, och
#: den kund som växer straffas för att den växer.
#:
#: Användartaket finns av ett annat skäl: det skyddar mot ett enskilt kapat
#: konto. Det är därför lägre än tenant-taket men inte en tredjedel av det —
#: en flitig människa ska aldrig träffa det.
TENANT_HOURLY_LLM_CALLS = 400
USER_HOURLY_LLM_CALLS = 120
#: Demo-workspace: ett lägre tak så provperioden inte kostar som ett fullt konto.
DEMO_USER_HOURLY_LLM_CALLS = 20

#: Den ANONYMA chatten: widgeten på kundens sajt och kundernas chattlänkar.
#: Besökaren loggar aldrig in, så före 2026-12-01 gällde bara tenant-taket: en
#: enda besökare, eller ett skript, kunde bränna hela kundens timkvot. Tre tak
#: per besökare, räknade i LLM-anrop som de andra (ett supportsvar är runt fem):
#:
#: - per chattsession och timme: ungefär 20 frågor, mer än ett samtal behöver
#: - per chattsession och dygn: ungefär 60 frågor, taket för en och samma flik
#: - per IP-adress och timme: ungefär 40 frågor. Högre än sessionstaket,
#:   eftersom ett kontor eller en skola delar adress, men det är det här taket
#:   som stoppar den som byter session för varje fråga.
#:
#: Tenant-taket och supportens dygnsbudget (app/budget.py) ligger kvar ovanpå
#: och är det som håller mot den som byter både session och adress.
CHATT_SESSION_HOURLY_LLM_CALLS = 100
CHATT_SESSION_DAILY_LLM_CALLS = 300
CHATT_IP_HOURLY_LLM_CALLS = 200

#: Demons IP-tak. Räknas i SVAR, inte i LLM-anrop — det är ett rent
#: kostnadstak och värdet (30/h) är oförändrat från den processlokala
#: versionen. Demon får ingen strypning av variationen; det är säljargumentet.
DEMO_RESPONSE = "demo_response"
DEMO_IP_HOURLY_RESPONSES = 30


_KUNDTEXT = {
    "tenant": "Agenten har nått sitt tak för den här timmen. Försök igen om en stund.",
    "user": "Det har kommit många frågor på kort tid. Vänta en stund och försök igen.",
    "ip": "Det har kommit många frågor på kort tid. Vänta en stund och försök igen.",
    # Dygnstaket per chattsession: "vänta en stund" vore fel besked, taket
    # släpper inte förrän i morgon.
    "session_dygn": (
        "Du har ställt många frågor i dag, så chatten tar en paus till i morgon. "
        "Hör gärna av dig direkt till oss så hjälper vi dig vidare."
    ),
}


class RateLimitDbExceededError(RuntimeError):
    """Ett tak nåddes. Bär vilket, så att anroparen kan skriva ett begripligt
    svenskt besked i stället för ett generiskt 429."""

    def __init__(self, scope_kind: str, used: int, cap: int, *, text: str | None = None) -> None:
        self.scope_kind = scope_kind
        self.used = used
        self.cap = cap
        # Texten går ut som 429-besked i chatten. Förut stod "Timtaket för
        # tenant är nått (400/400 LLM-anrop senaste timmen)", våra egna ord
        # för saken. Talen finns kvar på felet för loggen.
        super().__init__(_KUNDTEXT.get(text or scope_kind, _KUNDTEXT["user"]))


@dataclass(frozen=True)
class Scope:
    scope_kind: str  # 'tenant' | 'user' | 'ip'
    id: str
    cap: int
    event_kind: str = LLM_CALL
    #: Hur långt bakåt taket räknar. En timme som standard.
    window: timedelta = WINDOW
    #: Anrop som bokförs redan när frågan TAS EMOT (forboka nedan), och som
    #: record() därför drar av när körningen är klar. Se anonyma_chattscopes.
    forbokat: int = 0
    #: False för ett tak som bara LÄSER en räknare ett annat scope redan
    #: skriver (dygnstaket läser samma händelser som timtaket).
    bokfor: bool = True
    #: Nyckel i _KUNDTEXT när beskedet ska vara ett annat än scope_kind:s.
    text: str | None = None


def scopes_for(tenant_id: str | None, user_id: str | None, *, is_demo: bool = False) -> list[Scope]:
    """De tak som gäller för ett inloggat anrop. En saknad användare är inte
    ett fel — den anonyma demon har ingen, och den har sitt eget IP-tak."""
    scopes: list[Scope] = []
    if tenant_id:
        scopes.append(Scope("tenant", tenant_id, TENANT_HOURLY_LLM_CALLS))
    if user_id:
        cap = DEMO_USER_HOURLY_LLM_CALLS if is_demo else USER_HOURLY_LLM_CALLS
        scopes.append(Scope("user", user_id, cap))
    return scopes


def demo_ip_scope(ip: str) -> list[Scope]:
    return [Scope("ip", ip, DEMO_IP_HOURLY_RESPONSES, DEMO_RESPONSE)]


def _avtryck(*delar: str) -> str:
    return hashlib.sha256(":".join(delar).encode("utf-8")).hexdigest()[:40]


def chatt_ip_id(tenant_id: str | None, ip: str | None) -> str | None:
    """Räknarnyckeln för en besökares adress i den anonyma chatten, eller None.

    Adressen lagras ALDRIG som den är: nyckeln är ett avtryck av tenant och
    adress. Besökaren är kundens kund, och räknaren behöver bara kunna säga
    "samma som nyss", inte vem. Tenanten i avtrycket gör dessutom att två
    kunders tak aldrig delar räknare.

    Ett värde som inte är en adress ger None (inget IP-tak), hellre än en
    räknare på skräp som alla besökare delar. IPv6 räknas per /64: en besökare
    byter annars adress inom sitt eget nät för varje fråga.
    """
    if not ip:
        return None
    try:
        adress = ipaddress.ip_address(ip.strip())
    except ValueError:
        return None
    if adress.version == 6:
        if adress.ipv4_mapped is not None:
            normaliserad = str(adress.ipv4_mapped)
        else:
            normaliserad = str(ipaddress.ip_network(f"{adress}/64", strict=False).network_address)
    else:
        normaliserad = str(adress)
    return "chatt:" + _avtryck(tenant_id or "", normaliserad)


def anonyma_chattscopes(
    tenant_id: str | None, *, session: str | None, ip_id: str | None
) -> list[Scope]:
    """Taken per besökare i den anonyma chatten (se konstanterna överst).

    `session` är chattsessionens identitet (`<uuid>@session.snajp.se`) och
    `ip_id` värdet från chatt_ip_id. Båda är frivilliga: saknas en av dem
    gäller de tak som går att räkna.

    Varför förbokning: de vanliga taken kontrolleras före körningen och
    bokförs efter den. För en inloggad kund är glappet en körning. För en
    anonym väg är det ett hål: hundra samtidiga anrop passerar alla kontrollen
    innan det första har bokförts. Här bokförs därför ETT anrop redan när
    frågan tas emot, och resten när körningen är klar.

    Räknarna bor i samma tabell som de andra taken. Sessionen bokförs som
    scope_kind 'user' (en chattsession är den anonyma vägens användare), med
    ett eget prefix så att den aldrig kan sammanfalla med ett riktigt
    användar-id.
    """
    scopes: list[Scope] = []
    if session and session.strip():
        sid = "chatt:" + _avtryck(tenant_id or "", session.strip().lower())
        scopes.append(Scope("user", sid, CHATT_SESSION_HOURLY_LLM_CALLS, forbokat=1))
        scopes.append(
            Scope(
                "user",
                sid,
                CHATT_SESSION_DAILY_LLM_CALLS,
                window=DAY,
                bokfor=False,
                text="session_dygn",
            )
        )
    if ip_id:
        scopes.append(Scope("ip", ip_id, CHATT_IP_HOURLY_LLM_CALLS, forbokat=1))
    return scopes


async def enforce(storage, scopes: list[Scope], *, now: datetime | None = None) -> None:
    """Kastar RateLimitDbExceededError om något tak redan är nått.

    Fail-open vid lagringsfel: en trasig mätning får inte bli ett avbrott."""
    if not scopes:
        return
    nu = now or datetime.now(timezone.utc)
    for scope in scopes:
        since = nu - scope.window
        try:
            used = await storage.count_rate_events(
                scope_kind=scope.scope_kind,
                scope_id=scope.id,
                kind=scope.event_kind,
                since=since,
            )
        except Exception as error:  # noqa: BLE001 — fail-open är avsiktligt
            logger.warning(
                "rate_limit_db: uppslaget för %s:%s misslyckades, släpper igenom (%s)",
                scope.scope_kind,
                scope.id,
                error,
            )
            return
        if used >= scope.cap:
            raise RateLimitDbExceededError(scope.scope_kind, used, scope.cap, text=scope.text)


async def forboka(storage, scopes: list[Scope]) -> None:
    """Bokför det förbokade anropet för de scopes som har ett, när frågan tas
    emot. Tyst vid fel, som record(): en trasig räknare stoppar inte chatten."""
    for scope in scopes:
        if scope.forbokat <= 0 or not scope.bokfor:
            continue
        try:
            await storage.record_rate_events(
                scope_kind=scope.scope_kind,
                scope_id=scope.id,
                kind=scope.event_kind,
                count=scope.forbokat,
            )
        except Exception as error:  # noqa: BLE001
            logger.warning(
                "rate_limit_db: kunde inte förboka för %s:%s (%s)",
                scope.scope_kind,
                scope.id,
                error,
            )


async def record(storage, scopes: list[Scope], llm_calls: int) -> None:
    """Bokför de LLM-anrop en avslutad körning faktiskt gjorde.

    Tyst vid fel av samma skäl som enforce() är fail-open — och för att den här
    anropas i en färdig-körning-väg där ett kastat undantag hade förvandlat ett
    lyckat svar till ett misslyckat jobb."""
    if llm_calls <= 0 or not scopes:
        return
    for scope in scopes:
        # Det som förbokades när frågan togs emot är redan räknat.
        antal = llm_calls - scope.forbokat
        if antal <= 0 or not scope.bokfor:
            continue
        try:
            await storage.record_rate_events(
                scope_kind=scope.scope_kind,
                scope_id=scope.id,
                kind=scope.event_kind,
                count=antal,
            )
        except Exception as error:  # noqa: BLE001
            logger.warning(
                "rate_limit_db: kunde inte bokföra %d anrop för %s:%s (%s)",
                llm_calls,
                scope.scope_kind,
                scope.id,
                error,
            )
