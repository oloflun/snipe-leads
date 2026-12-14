"""De proaktiva kontrollerna (den autonoma supportagenten, planen 2026-12-13, uppgift 2.8).

## Vad som händer

Fem av veckans ärenden stod i systemet innan någon sa till. Jobbet letar efter dem själv,
en gång per `PROAKTIVA_SEKUNDER`, över alla kunder och Snajp (krav 6: gäller en kund gäller
alla, även Snajp, som är en kund bland andra här):

1. `godkanda_sena`: godkända mejl vars planerade tid passerat med mer än en timme.
2. `samma_sparr`: köade mejl som står med samma spärrskäl hos flera kunder, räknat ihop med
   det `app/leads/stoppat_utskick.py` redan räknar (dess öppna ärenden per kund och krav).
   Samma krav hos två kunder är en spärr som inte fyllts i bakåt (Ä4). En kund ensam med ett
   krav har redan sitt ärende där och får inget till här. Testläget är kontots läge, inte
   en spärr som står, och räknas inte.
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
from dataclasses import dataclass, field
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
#: Kortaste tid mellan två rundor, oavsett inställningen.
MINSTA_SEKUNDER = 300

#: Lägen där ärendet visas som avslutat fast `hitta_oppet_plattformsarende` räknar det som
#: öppet (bara `stangd` utesluts där): samma som det stoppade utskicket.
_AVSLUTADE = ("i_main", "kund_godkand", "stangd")
_STOCKHOLM = ZoneInfo("Europe/Stockholm")
_KOD = re.compile(r"^[a-z0-9_.:-]{1,40}$", re.IGNORECASE)
_RAILWAY = "https://backboard.railway.com/graphql/v2"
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
    Railway med projektnyckeln. None när nyckeln, projektet eller miljöns id saknas, eller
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
        async with httpx.AsyncClient(timeout=_TIDSTAK, transport=transport) as klient:
            svar = await klient.post(_RAILWAY, headers={"Project-Access-Token": nyckel},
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
    from ..leads import autopilot
    from ..leads import stoppat_utskick as su
    from ..leads.beredskap import krav_for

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
    for tenant in kunder or []:
        tid = str(tenant.get("id") or "")
        slug = str(tenant.get("slug") or "")
        if not tid:
            continue
        kund = {"tenant_id": tid, "slug": slug}

        ok, inkorgar = await las_om(lambda: storage.list_mailboxes(tid))
        if ok:
            google |= _google_konton(list(inkorgar or []))
        else:
            google_last = False

        if not kundens_miljo:
            continue

        # 1. Godkända mejl vars tid passerat med mer än en timme.
        ok, godkanda = await las_om(lambda: storage.godkand_ko_ordning(tid))
        if ok:
            sena = sum(1 for r in godkanda or [] if (t := _tid(r.get("scheduled_at"))) and t < nu - FORSENING)
            if sena and fonstret:
                traffar.append(Traff("godkanda_sena", "", "miljo", {"forsenade": sena}, sida=_SIDA["godkanda_sena"],
                                     **kund))
        else:
            olast.append(f"godkända mejl ({slug or tid})")

        # 2 och 3 ur köns tal.
        ok, ko = await las_om(lambda: storage.utskickskons_lage(tid, nu=nu))
        if ok and isinstance(ko, dict):
            for rad in ko.get("sparrar") or []:
                par = krav_for(rad.get("regel"), rad.get("orsak"))
                if par is not None and par.krav != "testlage" and int(rad.get("antal") or 0) > 0:
                    sparrar.setdefault(par.krav, set()).add(slug or tid)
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
        ok, oppna = await las_om(lambda: storage.list_plattformsarenden(limit=200, kalla="system", oppna=True))
        if ok:
            for a in oppna or []:
                if su.ar_stoppat_utskick(a) and a.get("status") not in _AVSLUTADE:
                    krav = su.krav_ur_gjorde(str(a.get("gjorde") or ""))
                    if krav and krav != "testlage":
                        sparrar.setdefault(krav, set()).add(str(a.get("kund_tenant_slug") or a.get("kund_workspace_id")))
        else:
            olast.append("det stoppade utskickets ärenden")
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
        for namn, status in sorted(tjanster.items()):
            if str(status).upper() == KRASCHAD:
                kod = _kod(namn)
                traffar.append(Traff("tjanst_kraschad", kod, "miljo", {"tjanst_kraschad": True, "tjanst": kod},
                                     sida=_SIDA["tjanst_kraschad"]))

    # 6. Antalet använda konton mot Googles tak.
    if not google_last:
        olast.append("inkorgarna")
    if len(google) >= GOOGLE_VARNING:
        traffar.append(Traff("google_tak", "", "miljo", {"google_konton": len(google), "google_tak": GOOGLE_TAK},
                             sida=_SIDA["google_tak"]))
    return traffar, olast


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
    if not proaktiva_pa(settings) or int(getattr(settings, "proaktiva_sekunder", 0) or 0) <= 0:
        return None
    from .. import omfang

    # Motorns jobb över alla kunder, utan en begärans omfång (INV-SEC-020).
    return asyncio.create_task(omfang.bakgrund(run_proaktiva(app_state, settings=settings)))
