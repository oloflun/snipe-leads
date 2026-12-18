"""De proaktiva kontrollerna (den autonoma supportagenten, planen 2026-12-13, uppgift 2.8).

## Vad som händer

Fem av veckans ärenden stod i systemet innan någon sa till. Jobbet letar efter dem själv,
en gång per `PROAKTIVA_SEKUNDER`, över alla kunder och Snajp (krav 6: gäller en kund gäller
alla, även Snajp, som är en kund bland andra här):

1. `godkanda_sena`: godkända mejl vars planerade tid passerat med mer än en timme, och som
   inte väntar med flit (`vantar_med_flit`): kön rör sig i takten (kunden har skickat inom
   timmen), kunden har nått dagens tak (`send_guard.kundens_volymgrind`, regel 5c och 5d),
   Snajp-adressernas gemensamma tak är nått (`scheduler.avsandarens_sparr`), eller ett
   kallmejl väntar på kallmejlens fönster (`timing_gate.check_cold_outreach_gate`: stänger
   16, svaren i en tråd där leadet svarat går till 17). Samma regler som sändaren
   (`scheduler.process_godkanda`) läser, anropade och inte kopierade. Ett leveransstopp
   prövas före takten, så att det inte döljs av att kunden nyss skickat. En post som det
   stoppade utskicket redan anmäler (mejlvalet, avsändaren som saknas, de andra kraven,
   sändarens paus efter sändfel) räknas inte som sen (`anmals_redan`).
2. `samma_sparr`: köade mejl som står med samma spärrskäl hos flera kunder, räknat ihop med
   det `app/leads/stoppat_utskick.py` redan räknar (dess öppna ärenden per kund och krav).
   Samma krav hos två kunder är en spärr som inte fyllts i bakåt (Ä4). En kund ensam med ett
   krav har redan sitt ärende där och får inget till här. Testläget är kontots läge, inte
   en spärr som står, och räknas inte. Bara köade mejl räknas, inte stoppade utkast som
   väntar på en människas nya ja (`koade` i köns tal, och en kund vars stoppade poster för
   kravet bara är sådana utkast räknas inte via sitt ärende heller), och bara krav som fortfarande är
   ouppfyllda enligt beredskapen (`beredskap.utskicksberedskap`): köpostens spärrskäl är
   från förra försöket, och ett krav kunden fyllt i sedan dess står inte kvar.
3. `utskick_star`: kundens sista utskick är äldre än senaste releasen medan kön växer (Ä7).
   Releasen är när den här processen startade, och kön växer när antalet köade är större än
   förra rundans.
4. `autopilot`: autopiloten är vald men har inte kört i dag, med skälet ur
   `leads.autopilot.lage` (miljöns lås, testläget, dagstaket, eller ingen start fast tiden
   passerat). Helg, före starttimmen, en körning som pågår och uppföljningar som tagit dagens
   antal är inga hinder (Ä5).
5. `tjanst_kraschad`: en tjänst i den här miljön står som kraschad hos Railway, läst med en
   läsning (`las_tjanster_hos_railway`).
6. `google_tak`: antalet Google-konton som är kopplade med inloggningen, mot Googles tak på
   100 konton för en app som inte granskats. Säger till från `GOOGLE_VARNING` (Ä8).

Kontroll 1 och 3 slår till först när sändfönstret varit öppet hela den senaste timmen
(`fonstret_har_varit_oppet`): ett mejl som väntar på fönstret på kvällen, en helg eller
före klockan åtta står där med flit och är inget fel.

## Ett fel i hela miljön är ett ärende

Ett fel som gäller miljön och inte en kund ger ETT ärende med antalet kunder i lägets
`delas_av`, aldrig ett per kund (`samla_miljons`): autopiloten avstängd i miljön (låset
`LEADS_AUTOPILOT`, alltid), och godkända mejl som står, utskick som står eller en autopilot
som inte startat hos minst `MILJON_FRAN` kunder samma runda. En kraschad tjänst och Googles
tak gäller redan miljön, och den kraschade tjänsten bär antalet kunder. Kundens egna
hinder (testläget, dagstaket) blir aldrig ett miljöärende. För godkända mejl och utskick som
står räknas bara kunder utan eget skäl (`MED_EGET_SKAL`: ett leveransstopp eller ett öppet
ärende om stoppat utskick): en kund med eget skäl får sitt eget ärende, med skälet i läget.
När miljöärendet anmäls får kundernas öppna ärenden för samma fel en intern händelse som
pekar på det (`peka_fran_kunderna`), en gång. Inget stängs av sig självt.

## Varje träff är ett systemärende genom sorteringen

En träff blir ett plattformsärende med källan `system` (rapportören `PROAKTIV_RAPPORTOR`),
internt och aldrig synligt för en kund. Ärendet sorteras av `granskare/spar.py` (2.4) med
en rapport i fast form som koden skriver ur kontrollen (`rapport_for`), och sorteringens spår
och skäl står i ärendets läge och i en intern händelse. Dirigenten tar bara kundens egna
ärenden (`kalla = 'kund'`), så en träff når aldrig den kodande agenten, och kontrollernas
kategorier (miljö och kundens åtgärd) ger aldrig spåret rättning.

Samma fel två rundor i rad ger ett ärende, inte två: ett öppet ärende för samma kontroll och
samma kund (eller samma krav eller tjänst) hittas med `hitta_oppet_plattformsarende` och får
i stället en intern händelse, en gång per nytt svenskt dygn. Ett ärende stängs bara av en
människa: en paus i köns tillväxt är inget tecken på att felet är borta. Ett stängt ärende
ger ett nytt nästa gång felet syns.

## Bara koder

Ärendet bär kontrollens namn, krav, tjänstens namn som kod och antal. Aldrig en mottagare,
ett ämne, en mejladress, ett spärrskäl i text eller en kunds namn: en träff som gäller en
kund bär kunden i ärendets arbetsyta och kundfält, som det stoppade utskickets ärende.

## Läsningarna

Läget läses i den miljö kunden använder (2.5). I en spegel (development) läses inte
kundernas utskick och autopilot alls: spegelns kö och lås är inte kundens. En läsning som
faller görs om (`miljolage.las_om`) och står annars i loggen som "kunde inte läsas", aldrig
som ett fynd. En kund som inte går att läsa fäller aldrig rundan.

**Avstängd som standard.** Jobbet startas i backendens uppstart bara när `PROAKTIVA_PA` och
`GRANSKARE_PA` båda är på och `PROAKTIVA_SEKUNDER` är över noll (`starta_proaktiva`), och
`kor` gör ingenting utan båda brytarna.
"""

from __future__ import annotations

import asyncio
import logging
import os
import re
import uuid
from dataclasses import dataclass, field, replace
from datetime import datetime, timedelta, timezone
from typing import Any, Awaitable, Callable
from zoneinfo import ZoneInfo

import httpx

from ..granskare import spar
from ..granskare.miljolage import las_om

logger = logging.getLogger("snajp-support.proaktiva")

#: Systemets rapportör, arbetsyta och kundfält för kontrollernas ärenden. Fasta, så att de
#: går att känna igen. En träff som gäller en kund bär kundens arbetsyta och kundfält.
PROAKTIV_RAPPORTOR = str(uuid.uuid5(uuid.NAMESPACE_URL, "https://snajp.se/granskare/proaktiva"))
PROAKTIV_RAPPORTOR_NAMN = "Snajp, proaktiva kontroller"
PROAKTIVA_ARBETSYTA = str(uuid.uuid5(uuid.NAMESPACE_URL, "https://snajp.se/granskare/proaktiva/arbetsyta"))
PROAKTIVA_SLUG = "snajp-proaktiv"
#: Ärendets vy (`plattformsarenden.vy`) och händelsernas typ.
VY = "proaktiv"
HANDELSE = "proaktiv"

#: De sex kontrollerna, i planens ordning.
KONTROLLER: tuple[str, ...] = (
    "godkanda_sena", "samma_sparr", "utskick_star", "autopilot", "tjanst_kraschad", "google_tak",
)
#: Så länge får ett godkänt mejl ligga efter sin planerade tid.
FORSENING = timedelta(hours=1)
#: Googles tak för en app som inte granskats, och antalet där kontrollen säger till.
GOOGLE_TAK = 100
GOOGLE_VARNING = 80
#: Autopilotens utfall (`leads.autopilot.lage`) som är ett hinder. "strax" är ett hinder
#: först när starten borde ha skett: en timme efter starttimmen.
AUTOPILOT_HINDER: tuple[str, ...] = ("avstangd", "testlage", "dagstak", "strax")
#: En tjänst hos Railway som står som kraschad.
KRASCHAD = "CRASHED"
#: Kontrollernas slag (kontroll, autopilotens hinder) som alltid är miljöns fel, och de som
#: är miljöns fel när minst `MILJON_FRAN` kunder har dem samma runda (`samla_miljons`).
MILJONS_FEL: frozenset[tuple[str, str]] = frozenset({("autopilot", "avstangd")})
MILJONS_FEL_HOS_FLERA: frozenset[tuple[str, str]] = frozenset({
    ("godkanda_sena", ""), ("utskick_star", ""), ("autopilot", "strax"),
})
MILJON_FRAN = 2
#: Kontrollerna där en kund kan ha ett eget skäl till felet, och skälen (dirigentens beslut
#: 2026-12-14). En kund med eget skäl räknas inte mot `MILJON_FRAN` och får sitt eget ärende.
MED_EGET_SKAL: tuple[str, ...] = ("godkanda_sena", "utskick_star")
EGET_LEVERANSSTOPP = "leveransstopp"
EGET_STOPPAT_UTSKICK = "stoppat_utskick"
#: Sändspärrens regel för leveransstoppet (`send_guard.kundens_volymgrind`, 5e).
LEVERANSSTOPP_REGEL = "5_leveransstopp"
#: Kortaste tid mellan två rundor, oavsett inställningen.
MINSTA_SEKUNDER = 300

#: Lägen där ärendet visas som avslutat fast `hitta_oppet_plattformsarende` räknar det som
#: öppet (bara `stangd` utesluts där): samma som det stoppade utskicket.
_AVSLUTADE = ("i_main", "kund_godkand", "stangd")
_STOCKHOLM = ZoneInfo("Europe/Stockholm")
_KOD = re.compile(r"^[a-z0-9_.:-]{1,40}$", re.IGNORECASE)
_RAILWAY = "https://backboard.railway.com/graphql/v2"
#: Cloudflare framför Railway svarar 403 (1010) på en klients förvalda User-Agent
#: (scripts/railway.py:USER_AGENT); samma namn som driftskripten och motparterna.
_RAILWAYS_USER_AGENT = "snajp-railway-client/1.0"
_TIDSTAK = 20.0

#: Sidan där kontrollens fel syns, för ärendet. Bara sökvägar.
_SIDA: dict[str, str] = {
    "godkanda_sena": "/dashboard/leads",
    "samma_sparr": "/dashboard/leads",
    "utskick_star": "/dashboard/leads",
    "autopilot": "/dashboard/leads",
    "tjanst_kraschad": "/admin",
    "google_tak": "/dashboard/installningar/mejl",
}

#: När processen startade: den senaste releasen för kontrollen `utskick_star`.
_PROCESSENS_START = datetime.now(timezone.utc)
#: Förra rundans antal köade per kund, för att se om kön växer.
_FORRA_KON: dict[tuple[int, str], int] = {}
#: Ett lås per ärendenyckel i processen, så att två samtidiga rundor inte skapar två ärenden.
_LAS: dict[tuple[int, str], asyncio.Lock] = {}

LasTjanster = Callable[[], Awaitable[dict[str, str] | None]]


def nollstall() -> None:
    """Glömmer köns antal från tidigare rundor (för proven)."""
    _FORRA_KON.clear()


def proaktiva_pa(settings: Any) -> bool:
    """Båda brytarna: kontrollernas egen och fasens (`GRANSKARE_PA`)."""
    return bool(getattr(settings, "proaktiva_pa", False)) and bool(getattr(settings, "granskare_pa", False))


@dataclass(frozen=True)
class Traff:
    """En kontroll som slog till. Bara koder och heltal."""

    kontroll: str
    #: Vad inom kontrollen: kravet, tjänstens namn, eller tomt för en kund.
    nyckel: str
    #: Rapportens kategori för sorteringen: "miljo" eller "kundens_atgard".
    kategori: str
    #: Lägets fält (`spar.LAGETS_FALT` och kontrollens egna tal).
    lage: dict[str, Any] = field(default_factory=dict)
    #: Kunden träffen gäller, None för en träff över alla kunder.
    tenant_id: str | None = None
    slug: str | None = None
    sida: str = "/dashboard"
    #: Kundens eget skäl (`EGET_LEVERANSSTOPP`, `EGET_STOPPAT_UTSKICK`), eller tomt.
    eget_skal: str = ""
    #: Ett miljöärendes kunder (arbetsyta via tenant och slug), för pekaren från kundens
    #: öppna ärende. Följer aldrig med till ärendet.
    kunder: tuple[tuple[str, str], ...] = ()


def rapport_for(traff: Traff) -> dict[str, Any]:
    """Kontrollens rapport i 2.3:s fasta form, skriven av kod: ingen modell har sett något."""
    return {
        "kategori": traff.kategori, "slag": "fel", "visshet": "hog", "stammer_med_kunden": "ja",
        "besked_utan_nasta_steg": False, "ror": [], "kontrollfraga": "",
    }


def sortera(traff: Traff) -> spar.Sortering:
    return spar.sortera(rapport_for(traff), traff.lage)


def _kod(varde: Any) -> str:
    text = str(varde).strip() if varde is not None else ""
    return text if _KOD.match(text) else "okand"


def _tid(varde: Any) -> datetime | None:
    if isinstance(varde, str):
        try:
            varde = datetime.fromisoformat(varde)
        except ValueError:
            return None
    if not isinstance(varde, datetime):
        return None
    return varde if varde.tzinfo else varde.replace(tzinfo=timezone.utc)


def _dag(nu: datetime) -> str:
    return nu.astimezone(_STOCKHOLM).date().isoformat()


def fonstret_har_varit_oppet(nu: datetime) -> bool:
    """Har sändfönstret (`scheduler.sandfonster_oppet`) varit öppet hela den senaste
    timmen? Ett godkänt mejl som väntar på fönstret, på kvällen, en helg eller före
    klockan åtta, står där med flit: det är inget fel. Kontroll 1 och 3 slår därför till
    först när kön haft en hel timme med öppet fönster på sig."""
    from ..leads.scheduler import sandfonster_oppet

    return sandfonster_oppet(nu) and sandfonster_oppet(nu - FORSENING)


def kallmejlens_fonster_har_varit_oppet(nu: datetime) -> bool:
    """Har kallmejlens fönster (`timing_gate.check_cold_outreach_gate`, samma som sändaren
    läser) varit öppet hela den senaste timmen? Det stänger 16 fast sändfönstret går till
    17: ett godkänt kallmejl som står efter 16 väntar på morgondagen med flit."""
    from ..leads.timing_gate import check_cold_outreach_gate

    return check_cold_outreach_gate(nu).allowed and check_cold_outreach_gate(nu - FORSENING).allowed


async def _volymgrind(storage: Any, tenant_id: str, nu: datetime) -> Any:
    """Kundens volymgrind (`send_guard.kundens_volymgrind`, regel 5e, 5c och 5d), som sändaren läser den."""
    from ..leads import scheduler
    from ..leads.send_guard import kundens_volymgrind

    return kundens_volymgrind(await scheduler.kundens_historik(storage, tenant_id, now=nu))


async def har_leveransstopp(storage: Any, tenant_id: str, nu: datetime) -> bool:
    """Står kundens utskick i ett leveransstopp (regel 5e)? Kundens eget skäl."""
    vantan = await _volymgrind(storage, tenant_id, nu)
    return vantan is not None and vantan.regel == LEVERANSSTOPP_REGEL


def anmals_redan(post: dict[str, Any], nu: datetime) -> bool:
    """Anmäler det stoppade utskicket redan posten? Ett stopp vars skäl beror på kundens
    uppgifter (`beredskap.krav_ur_grindar`: mejlvalet, avsändaren som saknas och de andra
    kraven) blir ett ärende där, och en post med bokförda sändfel väntar ut sändarens paus
    (`scheduler.nasta_forsok`). Sådana poster är inte sena i kontroll 1: samma fel hade
    annars gett två ärenden (dirigentens beslut 2026-12-14).

    Pausen räknas med samma timme som kontrollen ger tiden (`FORSENING`): sändaren förnyar
    den efter varje fel, så en paus som nyss löpt ut slår inte fram och tillbaka, men en
    paus som löpte ut för mer än en timme sedan utan att posten prövats om håller den inte."""
    from ..leads import scheduler
    from ..leads.beredskap import krav_ur_grindar

    grindar = scheduler._grindar(post)
    if krav_ur_grindar(grindar) is not None:
        return True
    paus_till = scheduler.nasta_forsok(grindar)
    return paus_till is not None and paus_till > nu - FORSENING


async def vantar_med_flit(storage: Any, tenant_id: str, nu: datetime) -> str:
    """Skälet till att kundens godkända mejl står med flit, eller "" när inget håller dem.
    Samma regler som sändaren (`scheduler.process_godkanda`), anropade och inte kopierade:

    - Ett leveransstopp (5e) håller också kön men är ett fel någon ska se: det ger "", och
      det prövas FÖRST, så att ett stopp som börjar mitt i en kö inte döljs en timme av att
      kunden nyss skickat (dirigentens beslut 2026-12-14).
    - "takt": sändaren tar ett mejl per kund och varv (`scheduler.for_tatt`), så en lång kö
      blir sen med flit. Kön rör sig när kunden har skickat inom den senaste timmen, räknat
      med samma tal som takten (`count_sent_outreach`).
    - "dagstak": kunden har nått dagens tak (`send_guard.kundens_volymgrind`, regel 5c och 5d).
    - "snajpadress_dagstak": Snajp-adressernas gemensamma tak (`scheduler.avsandarens_sparr`)."""
    from ..leads import scheduler

    vantan = await _volymgrind(storage, tenant_id, nu)
    if vantan is not None and vantan.regel == LEVERANSSTOPP_REGEL:
        return ""
    if await storage.count_sent_outreach(tenant_id, since=nu - FORSENING) > 0:
        return "takt"
    if vantan is not None and vantan.regel == "5_volymtak":
        return "dagstak"
    sparr, _val = await scheduler.avsandarens_sparr(storage, tenant_id, now=nu)
    if sparr is not None and sparr.regel == "snajpadress_dagstak":
        return "snajpadress_dagstak"
    return ""


def _slag(traff: Traff) -> tuple[str, str]:
    return traff.kontroll, str(traff.lage.get("autopilot_hinder") or "")


def samla_miljons(traffar: list[Traff]) -> list[Traff]:
    """Kundernas träffar för ett fel som gäller hela miljön, samlade till ett ärende utan
    kund med antalet kunder i `delas_av` och kundernas tal summerade. Övriga träffar som de är.
    En kund med eget skäl (`Traff.eget_skal`) samlas aldrig och räknas inte mot `MILJON_FRAN`:
    den får sitt eget ärende."""
    grupper: dict[tuple[str, str], list[Traff]] = {}
    for traff in traffar:
        if traff.tenant_id and not traff.eget_skal:
            grupper.setdefault(_slag(traff), []).append(traff)
    samlade = {
        slag for slag, lista in grupper.items()
        if slag in MILJONS_FEL or (slag in MILJONS_FEL_HOS_FLERA and len(lista) >= MILJON_FRAN)
    }
    ut = [t for t in traffar if not (t.tenant_id and not t.eget_skal and _slag(t) in samlade)]
    for slag in sorted(samlade):
        lista = grupper[slag]
        forst = lista[0]
        lage = dict(forst.lage)
        for nyckel, varde in forst.lage.items():
            if isinstance(varde, int) and not isinstance(varde, bool):
                lage[nyckel] = sum(int(t.lage.get(nyckel) or 0) for t in lista)
        lage["delas_av"] = len(lista)
        ut.append(Traff(forst.kontroll, "miljon" + (f":{slag[1]}" if slag[1] else ""), forst.kategori, lage,
                        sida=forst.sida, kunder=tuple((str(t.tenant_id), str(t.slug or "")) for t in lista)))
    return ut


def autopilotens_hinder(utfall: Any, nu: datetime) -> str | None:
    """Autopilotens utfall som hinder, eller None när utfallet är i sin ordning."""
    if utfall not in AUTOPILOT_HINDER:
        return None
    if utfall == "strax":
        from ..leads.autopilot import KORTIMME

        if nu.astimezone(_STOCKHOLM).hour < KORTIMME + 1:
            return None
    return str(utfall)


# -- Läsningarna -----------------------------------------------------------------------


async def las_tjanster_hos_railway(
    settings: Any, *, transport: httpx.AsyncBaseTransport | None = None,
) -> dict[str, str] | None:
    """Tjänsterna i den här miljön och deras senaste driftsättnings läge, ur en läsning hos
    Railway med `KA_RAILWAY_NYCKEL`. None när nyckeln, projektet eller miljöns id saknas, eller
    läsningen faller: då är det "kunde inte läsas", aldrig ett fynd. Skriven mot de frågor
    som redan finns i repot (scripts/railway.py, ka/motparter.py), inte prövad mot Railway."""
    projekt = str(getattr(settings, "ka_railway_projekt", "") or "").strip()
    nyckel = str(getattr(settings, "ka_railway_nyckel", "") or "").strip()
    miljo = os.environ.get("RAILWAY_ENVIRONMENT_ID", "").strip()
    if not (projekt and nyckel and miljo):
        return None
    fraga = (
        "query($p:String!){ project(id:$p){ services{ edges{ node{ name "
        "serviceInstances{ edges{ node{ environmentId latestDeployment{ status } } } } } } } } }"
    )
    try:
        from ..ka.motparter import railways_rubriker

        rubriker = await railways_rubriker(nyckel, transport=transport, adress=_RAILWAY)
        async with httpx.AsyncClient(timeout=_TIDSTAK, transport=transport) as klient:
            svar = await klient.post(_RAILWAY, headers=rubriker,
                                     json={"query": fraga, "variables": {"p": projekt}})
        svar.raise_for_status()
        data = svar.json()
        if data.get("errors"):
            return None
        ut: dict[str, str] = {}
        for tjanst in data["data"]["project"]["services"]["edges"]:
            nod = tjanst.get("node") or {}
            for instans in (nod.get("serviceInstances") or {}).get("edges") or []:
                i = instans.get("node") or {}
                if i.get("environmentId") == miljo:
                    ut[str(nod.get("name") or "")] = str((i.get("latestDeployment") or {}).get("status") or "")
        return ut
    except Exception:  # noqa: BLE001 - en läsning som faller är "kunde inte läsas"
        logger.info("Proaktiva: tjänsterna gick inte att läsa hos Railway.", exc_info=True)
        return None


def _google_konton(inkorgar: list[dict[str, Any]]) -> set[str]:
    """Adresserna som är kopplade med inloggningen hos Google. Adressen lämnar aldrig
    funktionen: bara antalet följer med."""
    from ..email_pipeline import inkorg_oauth

    ut: set[str] = set()
    for rad in inkorgar:
        try:
            if inkorg_oauth.leverantor_for(dict(rad)) == "google":
                ut.add(str(rad.get("address") or rad.get("id") or "").strip().lower())
        except Exception:  # noqa: BLE001 - en oläsbar rad är inte inloggad
            continue
    return ut


async def _kunden(storage: Any, tenant_id: str, slug: str) -> tuple[str, str]:
    """Arbetsytan och kundfältet för en träff hos kunden. Utan arbetsyta bär ärendet
    kontrollernas egen, med kundens slug."""
    try:
        from ..crm import supportrapport

        arbetsyta = await supportrapport._arbetsyta(storage, tenant_id)
    except Exception:  # noqa: BLE001 - utan arbetsyta används kontrollernas egen
        arbetsyta = None
    return (str(arbetsyta) if arbetsyta else PROAKTIVA_ARBETSYTA), (slug or PROAKTIVA_SLUG)


async def kontrollera(
    storage: Any, *, settings: Any, nu: datetime, release: datetime, las_tjanster: LasTjanster,
) -> tuple[list[Traff], list[str]]:
    """Rundans träffar och det som inte gick att läsa (namn, aldrig ett värde)."""
    from ..leads import autopilot, scheduler
    from ..leads import stoppat_utskick as su
    from ..leads.beredskap import krav_for, utskicksberedskap

    traffar: list[Traff] = []
    olast: list[str] = []

    ok, spegel = await las_om(storage.spegel_info, tom=lambda _v: False)
    kundens_miljo = ok and not spegel
    if not ok:
        olast.append("miljon")
    elif spegel:
        olast.append("utskicken (spegel)")

    ok, kunder = await las_om(storage.list_tenants)
    if not ok:
        olast.append("kunderna")
        kunder = []

    sparrar: dict[str, set[str]] = {}
    google: set[str] = set()
    google_last = True
    fonstret = fonstret_har_varit_oppet(nu)
    kallt = kallmejlens_fonster_har_varit_oppet(nu)
    per_slug: dict[str, str] = {}
    uppfyllda_per_kund: dict[str, set[str] | None] = {}
    #: Köns spärrar per kund (`utskickskons_lage`), för kontroll 2:s blockerade utkast.
    kons_sparrar: dict[str, list[dict[str, Any]]] = {}
    #: Det stoppade utskickets öppna ärenden, lästa en gång per runda.
    stoppets: list[list[dict[str, Any]] | None] = []

    async def stoppets_arenden() -> list[dict[str, Any]] | None:
        """Det stoppade utskickets öppna ärenden, en läsning per runda. None när de inte
        gick att läsa, och det står i loggen."""
        if not stoppets:
            ok, lista = await las_om(lambda: storage.list_plattformsarenden(limit=200, kalla="system", oppna=True))
            stoppets.append(
                [a for a in lista or [] if su.ar_stoppat_utskick(a) and a.get("status") not in _AVSLUTADE]
                if ok else None
            )
            if not ok:
                olast.append("det stoppade utskickets ärenden")
        return stoppets[0]

    def bara_blockerade(tid: str, krav: str) -> bool:
        """Är kundens stoppade poster för kravet bara utkast som står blocked, och ingen köad?
        Ett sådant utkast väntar på en människas nya ja, inte på kravet. Utan lästa tal: nej."""
        rader = [r for r in kons_sparrar.get(tid) or []
                 if (par := krav_for(r.get("regel"), r.get("orsak"))) is not None and par.krav == krav]
        return (sum(int(r.get("antal") or 0) for r in rader) > 0
                and sum(int(r.get("koade") or 0) for r in rader) == 0)

    async def eget_skal(tid: str, slug: str) -> str:
        """Kundens eget skäl till att utskicken står: ett leveransstopp eller ett öppet ärende
        om stoppat utskick (dirigentens beslut 2026-12-14). Tomt när inget av dem finns."""
        ok, stopp = await las_om(lambda: har_leveransstopp(storage, tid, nu))
        if not ok:
            olast.append(f"leveransstoppet ({slug or tid})")
        elif stopp:
            return EGET_LEVERANSSTOPP
        vem = slug or tid
        if any(str(a.get("kund_tenant_slug") or a.get("kund_workspace_id")) == vem
               for a in await stoppets_arenden() or []):
            return EGET_STOPPAT_UTSKICK
        return ""

    async def uppfyllda(tid: str, slug: str) -> set[str] | None:
        """Kundens uppfyllda krav enligt beredskapen, en gång per runda. None när den
        inte gick att läsa: då räknas kundens krav inte, och det står i loggen."""
        if tid not in uppfyllda_per_kund:
            ok, svar = await las_om(lambda: utskicksberedskap(storage, tid, slug=slug or None))
            uppfyllda_per_kund[tid] = (
                {str(k.get("nyckel")) for k in svar.get("krav") or [] if k.get("uppfyllt")}
                if ok and isinstance(svar, dict) else None
            )
            if uppfyllda_per_kund[tid] is None:
                olast.append(f"kraven ({slug or tid})")
        return uppfyllda_per_kund[tid]

    for tenant in kunder or []:
        tid = str(tenant.get("id") or "")
        slug = str(tenant.get("slug") or "")
        if not tid:
            continue
        per_slug.setdefault(slug or tid, tid)
        kund = {"tenant_id": tid, "slug": slug}

        ok, inkorgar = await las_om(lambda: storage.list_mailboxes(tid))
        if ok:
            google |= _google_konton(list(inkorgar or []))
        else:
            google_last = False

        if not kundens_miljo:
            continue

        # 1. Godkända mejl vars tid passerat med mer än en timme, och som inte väntar med
        # flit: på sändfönstret, kallmejlens fönster, takten eller dagstaket. Kön läses bara
        # när fönstret varit öppet: posterna kommer hela, och utanför fönstret väntar de med flit.
        ok, forfallna = (await las_om(lambda: storage.list_due_send_queue(tid, nu - FORSENING))
                         if fonstret else (True, []))
        if ok:
            # En post som det stoppade utskicket redan anmäler räknas inte (`anmals_redan`).
            sena = sum(1 for r in forfallna or []
                       if scheduler.godkannande(r) is not None and (kallt or r.get("trad_svarad_at"))
                       and not anmals_redan(r, nu))
            if sena:
                ok, flit = await las_om(lambda: vantar_med_flit(storage, tid, nu))
                if not ok:
                    olast.append(f"sändarens tak och takt ({slug or tid})")
                elif not flit:
                    traffar.append(Traff("godkanda_sena", "", "miljo", {"forsenade": sena},
                                         sida=_SIDA["godkanda_sena"], **kund))
        else:
            olast.append(f"godkända mejl ({slug or tid})")

        # 2 och 3 ur köns tal.
        ok, ko = await las_om(lambda: storage.utskickskons_lage(tid, nu=nu))
        if ok and isinstance(ko, dict):
            kons_sparrar[tid] = [r for r in ko.get("sparrar") or [] if isinstance(r, dict)]
            # Bara köade mejl, inte stoppade utkast som väntar på en människa, och bara
            # krav som fortfarande är ouppfyllda.
            koade_krav: set[str] = set()
            for rad in ko.get("sparrar") or []:
                par = krav_for(rad.get("regel"), rad.get("orsak"))
                if par is not None and par.krav != "testlage" and int(rad.get("koade") or 0) > 0:
                    koade_krav.add(par.krav)
            if koade_krav:
                klara = await uppfyllda(tid, slug)
                for krav in koade_krav - (klara if klara is not None else koade_krav):
                    sparrar.setdefault(krav, set()).add(slug or tid)
            koade = int((ko.get("per_status") or {}).get("queued") or 0)
            nyckel = (id(storage), tid)
            forra = _FORRA_KON.get(nyckel)
            _FORRA_KON[nyckel] = koade
            senast = _tid(ko.get("senast_skickad"))
            if fonstret and senast is not None and senast < release and forra is not None and koade > forra:
                traffar.append(Traff("utskick_star", "", "miljo", {"utskick_star": True, "koade": koade},
                                     sida=_SIDA["utskick_star"], **kund))
        else:
            olast.append(f"utskickskön ({slug or tid})")

        # 4. En autopilot som är vald men inte har kört.
        try:
            ap = await autopilot.lage(storage, tid, nu=nu, slug=slug or None)
        except Exception:  # noqa: BLE001 - en kund som inte går att läsa fäller inte rundan
            olast.append(f"autopiloten ({slug or tid})")
        else:
            hinder = autopilotens_hinder(ap.get("utfall"), nu) if ap.get("pa") else None
            if hinder:
                lage: dict[str, Any] = {"autopilot": "vald", "autopilot_hinder": hinder}
                kategori = "miljo"
                if hinder == "avstangd":
                    lage["las"] = {"LEADS_AUTOPILOT": "av"}
                elif hinder == "testlage":
                    kategori = "kundens_atgard"
                traffar.append(Traff("autopilot", "", kategori, lage, sida=_SIDA["autopilot"], **kund))

    # 2. Samma spärrskäl hos flera kunder, med det stoppade utskickets öppna ärenden.
    if kundens_miljo:
        for a in await stoppets_arenden() or []:
            krav = su.krav_ur_gjorde(str(a.get("gjorde") or ""))
            vem = str(a.get("kund_tenant_slug") or a.get("kund_workspace_id"))
            tid = per_slug.get(vem)
            if not krav or krav == "testlage" or tid is None:
                continue
            # Är kundens stoppade poster för kravet bara utkast som står blocked räknas
            # kunden inte: utkastet väntar på en människas nya ja (dirigentens beslut 2026-12-14).
            if bara_blockerade(tid, krav):
                continue
            # Ett ärende för ett krav kunden uppfyllt sedan dess räknas inte (beredskapen
            # stänger det också, `stoppat_utskick.stang_uppfyllda`).
            klara = await uppfyllda(tid, vem)
            if klara is not None and krav not in klara:
                sparrar.setdefault(krav, set()).add(vem)
        from ..leads.beredskap import SPARR_KRAV

        kundens = {par.krav for par in SPARR_KRAV if par.falt}
        for krav, vilka in sorted(sparrar.items()):
            if len(vilka) >= 2:
                traffar.append(Traff(
                    "samma_sparr", _kod(krav), "kundens_atgard" if krav in kundens else "miljo",
                    {"ko_sparrar": [_kod(krav)], "sparr_utan_ifyllnad": True, "delas_av": len(vilka)},
                    sida=_SIDA["samma_sparr"],
                ))

    # 5. En tjänst som står som kraschad.
    try:
        tjanster = await las_tjanster()
    except Exception:  # noqa: BLE001 - en läsning som faller är inget fynd
        tjanster = None
    if tjanster is None:
        olast.append("tjanster")
    else:
        antal_kunder = sum(1 for t in kunder or [] if t.get("id"))
        for namn, status in sorted(tjanster.items()):
            if str(status).upper() == KRASCHAD:
                kod = _kod(namn)
                lage = {"tjanst_kraschad": True, "tjanst": kod, **({"delas_av": antal_kunder} if antal_kunder else {})}
                traffar.append(Traff("tjanst_kraschad", kod, "miljo", lage, sida=_SIDA["tjanst_kraschad"]))

    # 6. Antalet använda konton mot Googles tak.
    if not google_last:
        olast.append("inkorgarna")
    if len(google) >= GOOGLE_VARNING:
        traffar.append(Traff("google_tak", "", "miljo", {"google_konton": len(google), "google_tak": GOOGLE_TAK},
                             sida=_SIDA["google_tak"]))

    # Kundens eget skäl, innan miljöns fel samlas: en kund med eget skäl räknas inte mot
    # miljöärendet och får sitt eget ärende, med skälet som kod i läget.
    for i, traff in enumerate(traffar):
        if traff.kontroll in MED_EGET_SKAL and traff.tenant_id:
            skal = await eget_skal(traff.tenant_id, traff.slug or "")
            if skal:
                traffar[i] = replace(traff, eget_skal=skal, lage={**traff.lage, "eget_skal": skal})
    return samla_miljons(traffar), olast


# -- Ärendet ----------------------------------------------------------------------------


def _gjorde(traff: Traff) -> str:
    return f"Proaktiv kontroll: {traff.kontroll}" + (f" ({traff.nyckel})." if traff.nyckel else ".")


def _hande(traff: Traff, s: spar.Sortering) -> str:
    tal = ", ".join(f"{k}={v}" for k, v in sorted(traff.lage.items()) if isinstance(v, (int, bool, str)))
    vem = f"En människa tar ärendet ({s.skal})." if s.manniska else "Den interna agenten tar svaret och kundens åtgärd."
    return (
        f"Kontrollen {traff.kontroll} slog till innan någon sa till. Läget: {tal or 'inga tal'}. "
        f"Sorterad i spåren {', '.join(s.spar) or 'inget spår'}. {vem} "
        "Mottagare, mejltext och kundernas namn står med flit inte här."
    )


def _las(nyckel: str) -> asyncio.Lock:
    return _LAS.setdefault((id(asyncio.get_running_loop()), nyckel), asyncio.Lock())


async def _igen(storage: Any, oppet: dict[str, Any], nu: datetime) -> None:
    """Ett öppet ärende för samma fel får en intern händelse, en gång per nytt dygn."""
    dag = _dag(nu)
    meddelande = f"Kontrollen slog till igen {dag}."
    hel = await storage.hamta_plattformsarende(oppet["id"])
    if hel is None:
        return
    if any(h.get("typ") == HANDELSE and (h.get("meddelande") or "") == meddelande for h in hel.get("handelser") or []):
        return
    lage = hel.get("lage") if isinstance(hel.get("lage"), dict) else {}
    if lage.get("forst") == dag:
        return  # samma dygn som ärendet skapades: inget nytt att säga
    await storage.andra_plattformsarende(
        oppet["id"], status=hel["status"], kraver_status=(hel["status"],),
        handelse={"typ": HANDELSE, "synlig_for_kund": False, "aktor": "system", "meddelande": meddelande},
    )


async def anmal(storage: Any, traff: Traff, *, nu: datetime) -> tuple[dict[str, Any] | None, bool]:
    """Träffens systemärende: (ärendet, True) när det skapades nu, (det öppna, False) när
    samma fel redan har ett. (None, False) när något föll. Kastar aldrig."""
    try:
        if traff.tenant_id:
            arbetsyta, slug = await _kunden(storage, traff.tenant_id, traff.slug or "")
        else:
            arbetsyta, slug = PROAKTIVA_ARBETSYTA, PROAKTIVA_SLUG
        gjorde = _gjorde(traff)
        async with _las(f"{arbetsyta}|{slug}|{gjorde}"):
            oppet = await storage.hitta_oppet_plattformsarende(
                rapportor_user_id=PROAKTIV_RAPPORTOR, kund_workspace_id=arbetsyta, kund_tenant_slug=slug,
                gjorde=gjorde,
            )
            if oppet is not None and oppet.get("status") not in _AVSLUTADE:
                await _igen(storage, oppet, nu)
                return oppet, False

            from ..api.schemas import PlattformsarendeRequest

            s = sortera(traff)
            falt = PlattformsarendeRequest(
                rapportor_user_id=PROAKTIV_RAPPORTOR, rapportor_namn=PROAKTIV_RAPPORTOR_NAMN,
                kund_workspace_id=arbetsyta, kund_tenant_slug=slug, vy=VY, roll="system", besok_av_admin=False,
                sida=traff.sida, gjorde=gjorde, hande=_hande(traff, s), vantade="Att felet är borta innan en kund märker det.",
            ).model_dump()
            # Bara koder: kontrollen, lägets fält och sorteringens utslag.
            falt["lage"] = {
                "kontroll": traff.kontroll, **traff.lage, "spar": list(s.spar), "manniska": s.manniska,
                "skal": s.skal, "kodande_agent": False, "forst": _dag(nu),
            }
            arende = await storage.skapa_plattformsarende(falt, aktor="system", synlig_for_kund=False)
            await storage.andra_plattformsarende(
                arende["id"], status=arende["status"], kraver_status=(arende["status"],),
                handelse={"typ": HANDELSE, "synlig_for_kund": False, "aktor": "system",
                          "meddelande": f"Sorterad i spåren {', '.join(s.spar) or 'inget spår'}"
                                        + (f": en människa tar ärendet ({s.skal})." if s.manniska else ".")},
            )
            return arende, True
    except Exception as fel:  # noqa: BLE001 - ett ärende som inte går att skapa fäller aldrig rundan
        logger.warning("Proaktiva: ärendet för %s kunde inte skapas (%s).", traff.kontroll, type(fel).__name__)
        return None, False


async def peka_fran_kunderna(storage: Any, traff: Traff, miljon: dict[str, Any]) -> int:
    """Kundernas öppna ärenden för samma fel får en intern händelse som pekar på
    miljöärendet, en gång per ärende (dirigentens beslut 2026-12-14). Inget stängs av sig
    självt: en människa avgör om kundens ärende är samma fel. Samma fel är samma kontroll,
    och för autopiloten samma hinder. Returnerar hur många som fick händelsen. Kastar aldrig."""
    meddelande = f"Samma fel i hela miljön: ärende {miljon.get('nummer')}."
    antal = 0
    for tenant_id, slug in traff.kunder:
        try:
            arbetsyta, kundslug = await _kunden(storage, tenant_id, slug)
            oppet = await storage.hitta_oppet_plattformsarende(
                rapportor_user_id=PROAKTIV_RAPPORTOR, kund_workspace_id=arbetsyta, kund_tenant_slug=kundslug,
                gjorde=_gjorde(Traff(traff.kontroll, "", traff.kategori)),
            )
            if oppet is None or oppet.get("status") in _AVSLUTADE:
                continue
            hel = await storage.hamta_plattformsarende(oppet["id"]) or oppet
            lage = hel.get("lage") if isinstance(hel.get("lage"), dict) else {}
            if str(lage.get("autopilot_hinder") or "") != str(traff.lage.get("autopilot_hinder") or ""):
                continue
            if any(h.get("typ") == HANDELSE and (h.get("meddelande") or "") == meddelande
                   for h in hel.get("handelser") or []):
                continue
            await storage.andra_plattformsarende(
                hel["id"], status=hel["status"], kraver_status=(hel["status"],),
                handelse={"typ": HANDELSE, "synlig_for_kund": False, "aktor": "system", "meddelande": meddelande},
            )
            antal += 1
        except Exception as fel:  # noqa: BLE001 - en pekare som inte går att skriva fäller aldrig rundan
            logger.warning("Proaktiva: pekaren till miljöärendet kunde inte skrivas (%s).", type(fel).__name__)
    return antal


async def kor(
    storage: Any,
    *,
    settings: Any = None,
    nu: datetime | None = None,
    release: datetime | None = None,
    las_tjanster: LasTjanster | None = None,
) -> list[str]:
    """En runda. Returnerar vad som hände, en rad per steg: kontroller och ärendenummer,
    aldrig en kunds namn. Gör ingenting utan båda brytarna."""
    from ..config import get_settings

    settings = settings if settings is not None else get_settings()
    if not proaktiva_pa(settings):
        return []
    nu = nu or datetime.now(timezone.utc)
    release = release or _PROCESSENS_START
    if las_tjanster is None:
        async def las_tjanster() -> dict[str, str] | None:
            return await las_tjanster_hos_railway(settings)

    traffar, olast = await kontrollera(storage, settings=settings, nu=nu, release=release, las_tjanster=las_tjanster)
    logg = [f"kunde inte läsas: {namn}" for namn in olast]
    for traff in traffar:
        arende, nytt = await anmal(storage, traff, nu=nu)
        if arende is None:
            logg.append(f"{traff.kontroll}: ärendet kunde inte skapas")
        else:
            logg.append(f"{traff.kontroll}: {'nytt ärende' if nytt else 'samma ärende'} {arende.get('nummer')}")
            if traff.kunder:
                pekade = await peka_fran_kunderna(storage, traff, arende)
                if pekade:
                    logg.append(f"{traff.kontroll}: {pekade} kundärenden pekar på {arende.get('nummer')}")
    return logg


async def run_proaktiva(app_state: Any, *, settings: Any = None) -> None:
    from ..config import get_settings

    settings = settings or get_settings()
    intervall = max(int(getattr(settings, "proaktiva_sekunder", 0) or 0), MINSTA_SEKUNDER)
    logger.info("De proaktiva kontrollerna aktiva: var %s sekund.", intervall)
    while True:
        try:
            for rad in await kor(app_state.storage, settings=settings):
                logger.info("Proaktiva: %s", rad)
        except asyncio.CancelledError:
            raise
        except Exception:  # noqa: BLE001 - jobbet får aldrig dö
            logger.exception("Oväntat fel i de proaktiva kontrollernas runda, fortsätter nästa varv.")
        await asyncio.sleep(intervall)


def starta_proaktiva(app_state: Any, settings: Any) -> asyncio.Task | None:
    """Startar jobbet när båda brytarna är på och intervallet är över noll, annars None."""
    if not getattr(settings, "proaktiva_pa", False):
        return None
    if not proaktiva_pa(settings):
        logger.warning("PROAKTIVA_PA är på men GRANSKARE_PA är av: de proaktiva kontrollerna startas inte.")
        return None
    if int(getattr(settings, "proaktiva_sekunder", 0) or 0) <= 0:
        logger.warning("PROAKTIVA_PA är på men PROAKTIVA_SEKUNDER är 0: de proaktiva kontrollerna startas inte.")
        return None
    from .. import omfang

    # Motorns jobb över alla kunder, utan en begärans omfång (INV-SEC-020).
    return asyncio.create_task(omfang.bakgrund(run_proaktiva(app_state, settings=settings)))
