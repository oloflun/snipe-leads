"""Miljöns läge: kundens läge som kod hos granskaren (planen 2026-12-13, uppgift 2.5).

## Vad som händer

Supportskillens steg 2 ("läs kundens läge") gjordes förut av ett skript på en dator, som
läste produktionen med Snajps nycklar och Railways variabler. Här läser vanlig kod samma
sak genom appens egen lagring och inställningar, i den miljö koden kör i. Resultatet är
kontraktets `underlag.lage` och `underlag.tidigare` (planen, "Kontrakten mellan delarna"):
koder, av eller på, antal och sant eller falskt, aldrig kundens värden. Inget namn, ingen
adress, ingen mejltext, inget spärrskäl i text.

Det som läses, i den ordning ett mejlärende brukar avgöras:

1. Miljöns lås som rör ärendet (`las`, "av" eller "pa"), om inloggning hos Google och
   Microsoft är möjlig (`inloggning`) och om Snajps egna nycklar är satta (`nycklar`).
2. Kontots sort (`konto`): kund, provkund, testkund eller demokonto.
3. Kundens uppgifter för foten: företagsnamn och policylänk finns eller saknas, mejlvalet.
4. Leadsinställningarna: autopiloten vald eller inte, utskicksnivån, fotens form, signatur.
5. Avsändarna och inkorgarna: slag, status, fel finns, och hur inkorgen är kopplad.
6. Utskickskön: antal per status, spärrarna på köade mejl som krav, köade som borde ha
   gått, och hur många dagar sedan senaste utskicket.

`tidigare` listar tidigare ärenden på samma sida: ärendenummer, rättningens commit och om
den nått main (ärendet har stått i `i_main`).

## Ett lås räknas först när det är driftsatt

Låsen läses ur tjänstens inställningar som de lästes när tjänsten startade
(`config.get_settings`), aldrig ur Railways variabler eller en fil. En variabel som satts
men inte driftsatts syns alltså inte här, och låset läses som av: det är så tjänsten själv
beter sig. Låsen tas bara med när de rör ärendet (`_relevanta_las`), eftersom sorteringen
(`spar.py`) gör ett ärende med ett lås som är av till ett miljöärende. `KA_PA` tas aldrig
med: det är agentens eget lås.

## Läget läses i den miljö kunden använder

En spegel (development, `storage.spegel_info`) har sina egna variabler. Där läses låsen,
inloggningen och nycklarna inte alls, och de står som "kunde inte läsas": spegelns lås är
inte kundens. Det kunden har sparat (kundraden, inställningarna, kön) läses som vanligt.

## En tom läsning är inget fynd

En läsning som faller eller kommer tom görs om (`FORSOK` gånger, med en kort paus). Går den
ändå inte att läsa står dess namn i `kunde_inte_lasas` och dess fält saknas: aldrig
"saknas", noll eller "av" i stället. Ett fält som saknas lägger aldrig till ett spår i
sorteringen.

## Databasen mot appen

`jamfor_vy` jämför antalet rader databasen har för kunden med antalet vyn visade. En tom
vy där raderna finns är en behörighet (`behorighet: "skiljer"`), och sorteringen lämnar då
ärendet till en människa. Vyns antal läses ur de svar fångsten såg att sidan fick
(`vyns_antal`, K3), sparas som ett tal i rapporten och lämnas hit av dirigenten.
"""

from __future__ import annotations

import asyncio
import json
import logging
import re
from datetime import datetime, timezone
from typing import Any, Awaitable, Callable, Mapping
from urllib.parse import urlsplit

log = logging.getLogger(__name__)

#: Så många gånger görs en läsning som faller eller kommer tom.
FORSOK = 3
#: Paus mellan försöken.
PAUS_SEKUNDER = 0.5

#: Miljöns lås som rör en kunds ärende, och fältet i inställningarna där tjänsten har dem.
LAS: dict[str, str] = {
    "LEADS_AUTOPILOT": "leads_autopilot",
    "INKORG_SMTP_SANDNING": "inkorg_smtp_sandning",
    "SUPPORTATKOMST_KRAVS": "supportatkomst_kravs",
}
#: Snajps egna nycklar: bara satt eller saknas.
NYCKLAR: dict[str, str] = {
    "SNAJP_AVSANDARDOMAN": "snajp_avsandardoman",
    "SNAJP_EGEN_AVSANDARE": "snajp_egen_avsandare",
    "PUBLIK_BAS_URL": "publik_bas_url",
    "HJALP_LAGESBILD_NYCKEL": "hjalp_lagesbild_nyckel",
}
#: Inloggningens klienter per leverantör: inkorgens egen, annars kalenderns
#: (samma regel som `email_pipeline.inkorg_oauth.klient`).
_KLIENTER: dict[str, tuple[str, str]] = {"google": ("inkorg_google", "kalender_google"),
                                         "microsoft": ("inkorg_microsoft", "kalender_microsoft")}
#: Kontots sorter.
KONTOSORTER: tuple[str, ...] = ("kund", "provkund", "testkund", "demokonto")

#: Sidor där inloggningen hos leverantören och mejlets lås rör ärendet.
_MEJLSIDOR = ("mejl", "inkorg", "kalender", "avsandare")
#: Sidor där supportåtkomstens lås rör ärendet.
_SAKERHETSSIDOR = ("sakerhet", "supportatkomst")

_KOD = re.compile(r"^[a-z0-9_.:-]{1,40}$", re.IGNORECASE)
#: Rättningens commit: en hash, inget annat.
_COMMIT = re.compile(r"^[0-9a-f]{7,64}$")
#: Ärendenumret, som `base.nytt_arendenummer` skriver det.
_ARENDENUMMER = re.compile(r"^[A-Z]{1,3}-[0-9A-Z]{1,12}$")

#: Så många rader av varje slag följer med.
_TAK_RADER = 10


def _kod(varde: Any, standard: str = "okand") -> str:
    """Ett värde som är en kod, annars `standard`: kundens text följer aldrig med."""
    text = str(varde).strip() if varde is not None else ""
    return text if _KOD.match(text) else standard


def _finns(varde: Any) -> str:
    return "saknas" if varde in (None, "", {}, []) else "finns"


def _tom(varde: Any) -> bool:
    return varde is None


async def las_om(
    hamta: Callable[[], Awaitable[Any]], *, tom: Callable[[Any], bool] = _tom, forsok: int | None = None,
) -> tuple[bool, Any]:
    """Läsningen, gjord om när den faller eller kommer tom. (True, värdet) när den gick att
    läsa, (False, None) annars. Ett tomt svar efter sista försöket räknas som oläst."""
    ganger = max(1, forsok or FORSOK)
    for nr in range(ganger):
        try:
            varde = await hamta()
        except Exception:  # noqa: BLE001 - en läsning som faller görs om, och blir annars "kunde inte läsas"
            log.info("miljolage: en läsning föll (försök %s av %s)", nr + 1, ganger, exc_info=True)
            varde = None
        else:
            if not tom(varde):
                return True, varde
        if nr + 1 < ganger and PAUS_SEKUNDER > 0:
            await asyncio.sleep(PAUS_SEKUNDER)
    return False, None


# -- Miljön -------------------------------------------------------------------


def las_i_miljon(settings: Any) -> dict[str, str]:
    """Låsen som tjänsten läste dem vid start. Bara ett sant värde är på."""
    return {namn: "pa" if getattr(settings, falt, False) is True else "av" for namn, falt in LAS.items()}


def inloggning_i_miljon(settings: Any) -> dict[str, str]:
    """Om inloggningen hos leverantören går att använda: en publik adress att skicka tillbaka
    till och en klient med id och hemlighet (`inkorg_oauth.tillgangliga`)."""
    bas = str(getattr(settings, "publik_bas_url", "") or "").strip()
    ut: dict[str, str] = {}
    for lev, prefix in _KLIENTER.items():
        par = any(
            getattr(settings, f"{p}_klient_id", "") and getattr(settings, f"{p}_klienthemlighet", "")
            for p in prefix
        )
        ut[lev] = "mojlig" if bas and par else "inte_mojlig"
    return ut


def nycklar_i_miljon(settings: Any) -> dict[str, str]:
    return {namn: "satt" if str(getattr(settings, falt, "") or "").strip() else "saknas"
            for namn, falt in NYCKLAR.items()}


#: Listorna vars rader databasen och appen jämförs för (`las`): ordet i ärendets sida, vägen
#: sidans webbläsare läser listan på och nyckeln listan står under i svaret
#: (lib/crm/support.ts: `GET /inbox/mailboxes`, components/crm/app/mejl/kalla.tsx: `GET /mejl`).
VYNS_LISTOR: tuple[tuple[str, str, str], ...] = (
    ("inkorg", "/api/snajp-support/inbox/mailboxes", "mailboxes"),
    ("avsandare", "/api/snajp-support/mejl", "avsandare"),
)
#: En nekad behörighet på listans väg (403) betyder att vyn visade en tom lista, och med rader
#: i databasen skiljer behörigheten. En saknad inloggning (401) säger ingenting om behörigheten
#: (sessionen gällde inte, eller vägen kräver en inloggning): då jämförs ingenting.
_NEKAT = 403
_INTE_INLOGGAD = 401


def _rader_i_svaret(post: Mapping[str, Any], nyckel: str) -> int | None:
    """Raderna sidan fick i ett svar: antalet i listan, noll när behörigheten nekades (403),
    None när inloggningen saknades (401) och annars."""
    status = post.get("status")
    if status == _INTE_INLOGGAD:
        return None
    if status == _NEKAT:
        return 0
    if status != 200 or not isinstance(post.get("kropp"), str):
        return None
    try:
        data = json.loads(post["kropp"])
    except ValueError:
        return None
    lista = data.get(nyckel) if isinstance(data, dict) else None
    return len(lista) if isinstance(lista, list) else None


def vyns_antal(sida: Any, svar: Any) -> int | None:
    """Hur många rader vyn visade, läst ur de svar fångsten såg att sidan fick (K3). Bara
    läsningar på listans egen väg räknas, och båda vyerna (bred och telefon) ska säga samma sak.
    None när sidan inte är en av listorna, när inget svar finns eller när svaren inte går att
    läsa eller säger olika: det är inget fynd. Bara talet lämnar funktionen, aldrig en rad."""
    lag = str(sida or "").lower()
    lista = next(((vag, nyckel) for ord, vag, nyckel in VYNS_LISTOR if ord in lag), None)
    if lista is None or not isinstance(svar, list):
        return None
    vag, nyckel = lista
    antal: set[int | None] = set()
    for post in svar:
        if not isinstance(post, Mapping) or str(post.get("metod") or "").upper() != "GET":
            continue
        try:
            if urlsplit(str(post.get("url") or "")).path != vag:
                continue
        except ValueError:
            continue
        antal.add(_rader_i_svaret(post, nyckel))
    if len(antal) != 1:
        return None
    return next(iter(antal))


def jamfor_vy(databasens_antal: int | None, vyns_antal: int | None) -> str | None:
    """Databasen mot appen för samma kund. "skiljer" när raderna finns men vyn är tom,
    "lika" när båda har rader eller ingen har det, None när någon sida inte gick att läsa."""
    if not isinstance(databasens_antal, int) or not isinstance(vyns_antal, int):
        return None
    if databasens_antal > 0 and vyns_antal == 0:
        return "skiljer"
    return "lika"


# -- Kunden -------------------------------------------------------------------


def _koppling(inkorg: Mapping[str, Any]) -> str:
    """Hur inkorgen är kopplad: inloggning hos leverantören, app-lösenord eller annat. Bara
    leverantörens kod läses ur hemligheten, aldrig något värde."""
    from ..email_pipeline import inkorg_oauth

    try:
        if inkorg_oauth.leverantor_for(dict(inkorg)):
            return "inloggning"
    except Exception:  # noqa: BLE001 - en oläsbar rad är inte inloggad
        pass
    return "app_losenord" if str(inkorg.get("imap_host") or "").strip() else "annan"


def _kontosort(tenant_id: str, testlaget: Any) -> str:
    from ..config import DEFAULT_TENANT_ID, PUBLIC_DEMO_TENANT_ID

    if tenant_id in (DEFAULT_TENANT_ID, PUBLIC_DEMO_TENANT_ID):
        return "demokonto"
    if testlaget.aktiv:
        return "testkund"
    if testlaget.lyft == "provperiod":
        return "provkund"
    return "kund"


def _sidan_ror(sida: str, ord: tuple[str, ...]) -> bool:
    lag = sida.lower()
    return any(o in lag for o in ord)


def _relevanta_las(miljons: dict[str, str], *, sida: str, lage: dict[str, Any]) -> dict[str, str]:
    """Låsen som rör ärendet: autopilotens när kunden valt autopiloten, SMTP-sändningens när
    en inkorg är kopplad med app-lösenord, supportåtkomstens när sidan rör säkerheten."""
    ut: dict[str, str] = {}
    if lage.get("autopilot") == "vald":
        ut["LEADS_AUTOPILOT"] = miljons["LEADS_AUTOPILOT"]
    if lage.get("inkorg_koppling") == "app_losenord":
        ut["INKORG_SMTP_SANDNING"] = miljons["INKORG_SMTP_SANDNING"]
    if _sidan_ror(sida, _SAKERHETSSIDOR):
        ut["SUPPORTATKOMST_KRAVS"] = miljons["SUPPORTATKOMST_KRAVS"]
    return ut


def _relevant_inloggning(miljons: dict[str, str], *, sida: str) -> dict[str, str]:
    """Inloggningen hos leverantörerna när sidan rör mejlet, inkorgen eller kalendern, där
    knappen för inloggningen står. Annars rör den inte ärendet: en kund med en inkorg hos
    Google får inte ett miljöärende av varje fel bara för att inloggningen inte går."""
    return dict(miljons) if _sidan_ror(sida, _MEJLSIDOR) else {}


def _dagar(tid: Any, nu: datetime) -> int | None:
    if isinstance(tid, str):
        try:
            tid = datetime.fromisoformat(tid)
        except ValueError:
            return None
    if not isinstance(tid, datetime):
        return None
    tid = tid if tid.tzinfo else tid.replace(tzinfo=timezone.utc)
    return max(0, (nu - tid).days)


def _ko_sparrar(sparrar: list[dict[str, Any]]) -> list[str]:
    """Spärrarna på köade och stoppade mejl som krav (`beredskap.SPARR_KRAV`), annars
    spärrens regel som kod. Skälet i text läses aldrig."""
    from ..leads.beredskap import krav_for

    koder: list[str] = []
    for s in sparrar:
        if not s.get("regel"):
            continue
        par = krav_for(s.get("regel"), s.get("orsak"))
        kod = par.krav if par else _kod(s.get("regel"), "")
        if kod and kod not in koder:
            koder.append(kod)
    return sorted(koder)[:12]


async def _tenant(storage: Any, slug: str) -> dict[str, Any] | None:
    """Kundraden för ärendets kund, med registrets uppgifter (`get_tenant`), eller None."""
    ok, alla = await las_om(storage.list_tenants)
    rad = next((t for t in alla or [] if t.get("slug") == slug), None) if ok else None
    if rad is None:
        return None
    ok, hel = await las_om(lambda: storage.get_tenant(str(rad.get("id"))))
    return hel if ok and isinstance(hel, dict) else None


async def las(
    storage: Any,
    arende: Mapping[str, Any],
    *,
    settings: Any = None,
    nu: datetime | None = None,
    vyns_antal: int | None = None,
) -> dict[str, Any]:
    """Kundens läge för ärendet, ur appens lagring och tjänstens inställningar i den miljö
    koden kör i. Fäller aldrig: det som inte går att läsa står i `kunde_inte_lasas`."""
    from ..config import get_settings

    settings = settings if settings is not None else get_settings()
    nu = nu or datetime.now(timezone.utc)
    sida = str(arende.get("sida") or "")
    olast: list[str] = []
    lage: dict[str, Any] = {}

    ok, spegel = await las_om(storage.spegel_info, tom=lambda _v: False)
    miljon_ar_kundens = ok and not spegel
    lage["miljo"] = "spegel" if ok and spegel else ("egen" if ok else "okand")

    slug = str(arende.get("kund_tenant_slug") or "")
    tenant = await _tenant(storage, slug) if slug else None
    if tenant is None:
        olast += ["kunden", "konto", "leadsinstallningar", "avsandare", "inkorgar", "utskickskon"]
    else:
        tid = str(tenant.get("id"))
        from .. import testlage

        try:
            testlaget = await testlage.lage(storage, tid, slug=slug)
        except Exception:  # noqa: BLE001 - kundraden gick inte att läsa
            testlaget = None
        # Ett testläge som inte gick att läsa faller stängt (spärrens val): det är ingen sort.
        if testlaget is None or testlaget.okant:
            olast.append("konto")
        else:
            lage["konto"] = _kontosort(tid, testlaget)
        installt = tenant.get("settings") if isinstance(tenant.get("settings"), dict) else {}
        policy = tenant.get("policy_url") or installt.get("policy_url")
        lage["foretagsnamn"] = _finns(tenant.get("company_name") or tenant.get("name"))
        lage["policylank"] = (
            "saknas" if not policy else ("https" if str(policy).startswith("https://") else "inte_https")
        )
        lage["mejlval"] = _kod(tenant.get("mejlval"), "okand") if tenant.get("mejlval") else "inget_val"

        ok, s = await las_om(lambda: storage.get_agent_settings(tid, agent_type="leads"))
        if ok and isinstance(s, dict):
            automation = s.get("automation") if isinstance(s.get("automation"), dict) else {}
            autopilot = automation.get("autopilot") if isinstance(automation.get("autopilot"), dict) else {}
            lage["autopilot"] = "vald" if autopilot.get("pa") else "inte_vald"
            lage["utskicksniva"] = _kod(s.get("autonomy"), "okand") if s.get("autonomy") else "standard"
            lage["fot_form"] = _kod(s.get("fot_form"), "okand") if s.get("fot_form") else "snajps_fot"
            lage["egen_fot"] = _finns(s.get("fot_egen"))
            lage["signatur"] = _finns(s.get("signatur"))
        else:
            olast.append("leadsinstallningar")

        ok, avsandare = await las_om(lambda: storage.list_avsandare(tid))
        if ok:
            lage["avsandare"] = [
                {"slag": _kod(r.get("slag")), "standard": bool(r.get("standard")),
                 "svarslage": _kod(r.get("svarslage")), "signatur": r.get("signatur") not in (None, "")}
                for r in (avsandare or [])[:_TAK_RADER]
            ]
        else:
            olast.append("avsandare")

        ok, inkorgar = await las_om(lambda: storage.list_mailboxes(tid))
        if ok:
            rader = []
            for r in (inkorgar or [])[:_TAK_RADER]:
                rader.append({"leverantor": _kod(r.get("provider")), "status": _kod(r.get("status")),
                              "fel": bool(r.get("last_error")), "koppling": _koppling(r),
                              "syfte": _kod(r.get("syfte"), "ingen") if r.get("syfte") else "ingen"})
            lage["inkorgar"] = rader
            kopplingar = {r["koppling"] for r in rader}
            if "app_losenord" in kopplingar:
                lage["inkorg_koppling"] = "app_losenord"
            elif "inloggning" in kopplingar:
                lage["inkorg_koppling"] = "inloggning"
        else:
            olast.append("inkorgar")

        ok, ko = await las_om(lambda: storage.utskickskons_lage(tid, nu=nu))
        if ok and isinstance(ko, dict):
            lage["ko"] = {_kod(k): int(v) for k, v in (ko.get("per_status") or {}).items()}
            lage["ko_sparrar"] = _ko_sparrar(list(ko.get("sparrar") or []))
            lage["forsenade"] = int(ko.get("forsenade") or 0)
            lage["senast_skickad_dagar"] = _dagar(ko.get("senast_skickad"), nu)
        else:
            olast.append("utskickskon")

        # Databasen mot appen: raderna sidan visar, när sidan är en av dem lagret kan räkna.
        for falt, ord in (("inkorgar", "inkorg"), ("avsandare", "avsandare")):
            if ord in sida.lower() and falt in lage:
                jamford = jamfor_vy(len(lage[falt]), vyns_antal)
                if jamford:
                    lage["behorighet"] = jamford
                break

    if miljon_ar_kundens:
        lage["las"] = _relevanta_las(las_i_miljon(settings), sida=sida, lage=lage)
        lage["inloggning"] = _relevant_inloggning(inloggning_i_miljon(settings), sida=sida)
        lage["nycklar"] = nycklar_i_miljon(settings)
    else:
        olast += ["las", "inloggning", "nycklar"]
    lage["kunde_inte_lasas"] = olast
    return lage


# -- Tidigare ärenden -----------------------------------------------------------


def _har_natt_main(arende: Mapping[str, Any]) -> bool:
    return arende.get("status") == "i_main" or any(
        h.get("status") == "i_main" for h in arende.get("handelser") or [] if isinstance(h, Mapping)
    )


async def tidigare(storage: Any, arende: Mapping[str, Any]) -> list[dict[str, Any]] | None:
    """Tidigare ärenden på samma sida, nyast först: ärendenummer, rättningens commit (None
    utan rättning) och om rättningen nått main. None när ärendena inte gick att läsa."""
    sida = str(arende.get("sida") or "")
    ok, alla = await las_om(lambda: storage.list_plattformsarenden(limit=200, kalla="kund"))
    if not ok:
        return None
    from ..ka.tillstand import _tid

    skapad = _tid(arende.get("created_at"))
    tidigare_ = [
        a for a in alla or []
        if a.get("id") != arende.get("id") and str(a.get("sida") or "") == sida
        and (skapad is None or (_tid(a.get("created_at")) or skapad) <= skapad)
    ][:_TAK_RADER]
    if not tidigare_:
        return []
    ok, varven = await las_om(lambda: storage.list_ka_varv(arende_ids=[a["id"] for a in tidigare_]))
    if not ok:
        return None
    commit: dict[str, str] = {}
    for v in sorted(varven or [], key=lambda x: int(x.get("varv") or 0)):
        version = str(v.get("version") or "")
        if _COMMIT.match(version):
            commit[str(v.get("arende_id"))] = version
    return [
        {"arende": a.get("nummer") if _ARENDENUMMER.match(str(a.get("nummer") or "")) else None,
         "commit": commit.get(str(a["id"])), "i_main": _har_natt_main(a)}
        for a in tidigare_
    ]


def sammanfoga(arendets: Any, miljons: Mapping[str, Any]) -> dict[str, Any]:
    """Ärendets lägesbild (hjälprutans, migration 180) med miljöns läge ovanpå. Låsen och
    inloggningen slås ihop nyckel för nyckel; miljöns läsning vinner."""
    ut = dict(arendets) if isinstance(arendets, Mapping) else {}
    for nyckel, varde in miljons.items():
        if nyckel in ("las", "inloggning") and isinstance(ut.get(nyckel), Mapping) and isinstance(varde, Mapping):
            ut[nyckel] = {**ut[nyckel], **varde}
        else:
            ut[nyckel] = varde
    return ut
