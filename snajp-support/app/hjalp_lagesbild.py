"""Hjälpens tal ur kundens egna data: den signerade lägesbilden (planen 2026-12-04, del K).

Plan: docs/crm/plan-2026-12-04/PLAN-STORA-DELAR.md, del K, steg 1 till 4.

Hjälpens vägar rör aldrig kundens nyckel (CLAUDE.md, Hjälprutan regel 1, INV-HJALP-001
och 002). Talen hjälpagenten behöver ("nio körningar kvar i dag", hur senaste körningen
slutade) kan inte läsas under hjälpens nyckel. Därför går det så här:

1. ``GET /api/lagesbild`` (app/api/lagesbild.py) ligger UTANFÖR hjälpens vägar och
   nås under kundens egen nyckel genom webbens allmänna proxy, som alla andra
   kundvägar. Den lämnar ``bygg`` + ``signera``: bara tal, lägen och koder, med
   tid och användare, signerat med ``Settings.hjalp_lagesbild_nyckel``
   (``HJALP_LAGESBILD_NYCKEL``). Saknas nyckeln lämnas ingen lägesbild.
2. Hjälprutan skickar kuvertet med frågan, och hjälpens väg i Next lämnar det
   vidare orört (lib/snajp/hjalp.ts: hjalpChattkropp).
3. På hjälpens sida prövar ``prova`` signaturen, åldern (fem minuter) och att
   användaren är densamma som frågar. Ett kuvert som inte går igenom kastas tyst,
   och frågan går fram som förut. ``talblock`` gör talen till rader ur fasta
   tabeller, och blocket blir källa för faktagrinden (support_agent.py).
4. INV-HJALP-004 (tests/invariants/test_inv_hjalp_004.py): formen ``Lagesbild``
   bär bara uppräkningar, heltal och tider. Ett textfält fäller testet.

Kuvertets form: ``{"v": 1, "anvandare": "<uuid>", "utfardad": "<ISO-tid>",
"bild": {...}, "signatur": "<hex>"}``. Signaturen är HMAC-SHA256 över den kanoniska
JSON-formen av allt utom signaturen (nycklarna sorterade), så att en rundtur genom
webbläsaren och Next inte ändrar vad som prövas. Tomma fält skickas inte (de är
formens standard), så att bilden ryms i kuvertets tak.

## Den utökade bilden (planen 2026-12-13, fas 7)

Bakom brytaren ``HJALP_LAGESBILD_UTOKAD`` (``Settings.hjalp_lagesbild_utokad``), av som
standard i varje miljö. Av: bilden är densamma som före fas 7. På: underlagets åtta
delar och kontots sort, så att hjälpagenten kan svara ur läget i stället för ur minnet:

1. Mejlvalet och avsändarens hinder (``avsandare``), samma avgörande som sändaren
   (``leads/avsandare.valj``).
2. Hur varje inkorg är kopplad, om den kan skicka och när den senast hämtades
   (fälten ``koppling``, ``skickar`` och ``senast_hamtad`` på inkorgarna i ``kopplingar``).
3. Kön per stoppskäl och när nästa mejl går (``ko``), med sändarens egen plan
   (``leads/sandplan.planera``) och dagens tak (``send_guard.dagens_tak``).
4. Autopiloten: vald eller inte, och varför den står still (``autopilot``,
   ``leads/autopilot.lage``).
5. Vilka uppgifter som saknas för foten och 6. fotens form (``fot``), ur samma underlag
   som utskickets fot (``agent/leads_tools._fotunderlag``).
7. Användarens egna öppna felrapporter hos just den här kunden, med antal per läge
   (``felrapporter``). Bara rapportörens egna: en annan användare i samma arbetsyta
   ser dem inte heller i rutan.
8. Kontots sort (``konto``), samma som granskarens miljöläge.

Allt är koder, heltal och tider. Inget namn, ingen adress, ingen ämnesrad, inget
spärrskäl i text och inget id lämnar kundens sida. En del som inte går att läsa blir
tom (None), aldrig ett fel: hellre en bild som säger för lite.
"""

from __future__ import annotations

import hashlib
import hmac
import json
import logging
from datetime import datetime, timedelta, timezone
from typing import Any, Literal
from uuid import UUID

from pydantic import BaseModel, Field, ValidationError

log = logging.getLogger(__name__)

VERSION = 1
#: En lägesbild äldre än så kastas på hjälpens sida.
MAX_ALDER = timedelta(minutes=5)
#: Klockorna i webben och backenden kan glida; en tid så här långt fram godtas.
FRAMTID_MARGINAL = timedelta(seconds=30)
#: Kuvertet som JSON får inte vara längre än så. Formen ryms i en bråkdel.
KUVERT_MAX_TECKEN = 4000
#: Kopplingarna i bilden, högst så många.
KOPPLINGAR_MAX = 20

# --- Formen (INV-HJALP-004: bara uppräkningar, heltal och tider) -------------

KORNINGSLAGEN: tuple[str, ...] = (
    "koar", "pagar", "pausad", "vilande", "klar", "under_malet", "avbruten", "misslyckad", "okant",
)
#: Körningens stoppkoder (app/leads/korning.py: avsluta, TAKSLUT, _SOKSTOPP). En okänd kod blir "annan".
STOPPKODER: tuple[str, ...] = (
    "klar", "avbruten", "slut_pa_kandidater", "inga_traffar", "kredittak", "tak", "sokningen_foll",
    "ingen_malgrupp", "annan",
)
KOPPLINGSSLAG: tuple[str, ...] = ("inkorg", "kalender")
KOPPLINGSLAGEN: tuple[str, ...] = ("aktiv", "fel", "behover_kopplas_om", "pausad", "frankopplad")
#: Kopplingens felkod. Den fria feltexten lämnar aldrig kundens sida: bara att det finns ett fel.
KOPPLINGSFELKODER: tuple[str, ...] = ("synkfel", "behover_kopplas_om", "annat")
TESTLAGEN: tuple[str, ...] = ("av", "pa")

# --- Den utökade bildens koder (fas 7) ------------------------------------------
# Uppräkningarna skrivs ut här, inte lästa ur modulerna de speglar: formen är det
# som korsar gränsen och ska stå still. Proven håller dem i takt med källorna.

JA_NEJ: tuple[str, ...] = ("ja", "nej")
#: Kontots sort (app/granskare/miljolage.KONTOSORTER).
KONTOSORTER: tuple[str, ...] = ("kund", "provkund", "testkund", "demokonto")
#: Mejlvalet (app/api/mejl.py), och "inget_val" när ägaren inte har valt.
MEJLVAL: tuple[str, ...] = ("inget_val", "egen_doman", "inkorg", "snajp_adress")
#: Varför det valda sättet inte är det som skickar, eller varför inget skickar.
AVSANDARHINDER: tuple[str, ...] = (
    "inget", "mejlval", "domanen_inte_verifierad", "ingen_inkorg", "inkorgen_kan_inte_skicka",
    "snajp_adressen_saknas", "svarsvag", "saknas", "okant",
)
#: Vad mejlen går från i dag (leads/avsandare.Val).
GAR_FRAN: tuple[str, ...] = ("egen_doman", "inkorg", "snajp_adress")
SVARSVAGAR: tuple[str, ...] = ("inkorg", "via_snajp", "vidare", "egen_doman")
#: Hur en inkorg är kopplad (app/granskare/miljolage._koppling).
INKORGSKOPPLING: tuple[str, ...] = ("inloggning", "app_losenord", "annan")
#: Hur ett utskick kan gå från inkorgens egen adress (leads/inkorg_sandning.sandsatt).
SKICKAR_MED: tuple[str, ...] = ("google", "microsoft", "smtp", "kan_inte")
#: Stoppskälen i utskickskön: kravet bakom en spärr som beror på kundens uppgifter
#: (leads/beredskap.SPARR_KRAV), annars spärrens regel (beredskap.UTAN_KRAV). "vantar"
#: är ett köat mejl utan spärr, "annan" en regel som inte står här.
STOPPSKAL: tuple[str, ...] = (
    "foretagsnamn", "fot", "policylank", "mejlval", "avsandare", "svarsvag", "testlage",
    "3_suppression", "4_personuppgiftsflagga", "5_volymtak", "begransad_behandling", "sparrad_doman",
    "exempelbolag", "testkorning", "ej_styrkt", "arkiverad", "avslutad", "sparrat_orgnr", "kundlista",
    "5_leveransstopp", "6_granskningsko", "begransning_okand", "kundlista_okand", "testlage_fore_lyft",
    "fore_svaret", "provperiod_tre_manader", "gammal_amnesrad_eller_form", "motesautomatik", "mote_bekraftelse", "inaktuell_dag", "takt",
    "leverans", "avsandare_okand", "snajpadress_dagstak", "spegel", "ingen_mottagare", "mote", "ingen_koppling",
    "kalender_avvisad", "kalender_fel", "sparr", "sparr_okand", "vantar", "annan",
)
#: Autopilotens utfall (leads/autopilot.lage), och "okant" för ett som inte står här.
AUTOPILOTUTFALL: tuple[str, ...] = (
    "av", "avstangd", "helg", "vantar", "startad", "pagar", "uppfoljningar", "dagstak", "testlage", "strax", "okant",
)
#: Fotens form: Snajps, den korta (leads/utskicksfot.minimalfot) eller kundens egen.
FOTFORMER: tuple[str, ...] = ("snajps", "kort", "egen")
FOT_AVSANDARE: tuple[str, ...] = ("oss", "jag")
FINNS: tuple[str, ...] = ("finns", "saknas")
FORETAGSNAMN: tuple[str, ...] = ("finns", "saknas", "platshallare")
POLICYLANK: tuple[str, ...] = ("finns", "saknas", "ogiltig")
#: Felrapportens lägen utom stängd (storage/base.PLATTFORMSARENDE_STATUSAR).
FELRAPPORTLAGEN: tuple[str, ...] = (
    "mottagen", "undersoks", "rattning_pagar", "redo_att_testa", "kund_godkand", "i_development", "i_main",
    "behover_mer",
)
#: Lägena där rapporten väntar på kunden (storage/base.PLATTFORMSARENDE_VANTAR_PA_KUND).
_VANTAR_PA_KUND: tuple[str, ...] = ("behover_mer", "redo_att_testa")
#: Stoppskälen i bilden, högst så många (de största först).
KO_SKAL_MAX = 6
#: Kopplingarna i den utökade bilden, högst så många: en inkorg bär där tre fält till, och
#: bilden ska rymmas i kuvertets tak (`KUVERT_MAX_TECKEN`, provet med den största bilden).
KOPPLINGAR_MAX_UTOKAD = 10
_STORT = 1_000_000


class KorningLage(BaseModel):
    model_config = {"extra": "forbid"}

    lage: Literal[KORNINGSLAGEN]  # type: ignore[valid-type]
    levererade: int = Field(ge=0, le=100_000)
    mal: int = Field(ge=0, le=100_000)
    stoppkod: Literal[STOPPKODER] | None = None  # type: ignore[valid-type]
    startad: datetime | None = None


class KopplingLage(BaseModel):
    model_config = {"extra": "forbid"}

    slag: Literal[KOPPLINGSSLAG]  # type: ignore[valid-type]
    lage: Literal[KOPPLINGSLAGEN]  # type: ignore[valid-type]
    felkod: Literal[KOPPLINGSFELKODER] | None = None  # type: ignore[valid-type]
    # Fas 7, bara för en inkorg och bara med brytaren på.
    koppling: Literal[INKORGSKOPPLING] | None = None  # type: ignore[valid-type]
    skickar: Literal[SKICKAR_MED] | None = None  # type: ignore[valid-type]
    senast_hamtad: datetime | None = None


class AvsandareLage(BaseModel):
    """Mejlvalet och avsändarens hinder. `stoppar` är "ja" när inget utskick går."""

    model_config = {"extra": "forbid"}

    mejlval: Literal[MEJLVAL]  # type: ignore[valid-type]
    hinder: Literal[AVSANDARHINDER]  # type: ignore[valid-type]
    stoppar: Literal[JA_NEJ]  # type: ignore[valid-type]
    gar_fran: Literal[GAR_FRAN] | None = None  # type: ignore[valid-type]
    svarsvag: Literal[SVARSVAGAR] | None = None  # type: ignore[valid-type]


class KoSkal(BaseModel):
    model_config = {"extra": "forbid"}

    skal: Literal[STOPPSKAL]  # type: ignore[valid-type]
    antal: int = Field(ge=0, le=_STORT)
    koade: int = Field(ge=0, le=_STORT)


class KoLage(BaseModel):
    """Utskickskön: antal per läge och stoppskäl, och när nästa godkända mejl går."""

    model_config = {"extra": "forbid"}

    koade: int = Field(default=0, ge=0, le=_STORT)
    stoppade: int = Field(default=0, ge=0, le=_STORT)
    forsenade: int = Field(default=0, ge=0, le=_STORT)
    skickade_idag: int | None = Field(default=None, ge=0, le=_STORT)
    dagstak: int | None = Field(default=None, ge=0, le=_STORT)
    nasta_mejl: datetime | None = None
    senast_skickad: datetime | None = None
    per_skal: list[KoSkal] = Field(default_factory=list, max_length=KO_SKAL_MAX)


class AutopilotLage(BaseModel):
    model_config = {"extra": "forbid"}

    vald: Literal[JA_NEJ]  # type: ignore[valid-type]
    utfall: Literal[AUTOPILOTUTFALL]  # type: ignore[valid-type]
    leads_per_dag: int | None = Field(default=None, ge=0, le=1000)
    uppfoljningar: int | None = Field(default=None, ge=0, le=1000)
    kvar_idag: int | None = Field(default=None, ge=0, le=_STORT)


class FotLage(BaseModel):
    """Fotens form (vald och den som går ut) och uppgifterna den byggs av: finns eller saknas."""

    model_config = {"extra": "forbid"}

    form: Literal[FOTFORMER]  # type: ignore[valid-type]
    anvands: Literal[FOTFORMER]  # type: ignore[valid-type]
    avsandare: Literal[FOT_AVSANDARE]  # type: ignore[valid-type]
    byggs: Literal[JA_NEJ]  # type: ignore[valid-type]
    foretagsnamn: Literal[FORETAGSNAMN]  # type: ignore[valid-type]
    policylank: Literal[POLICYLANK]  # type: ignore[valid-type]
    orgnr: Literal[FINNS]  # type: ignore[valid-type]
    postadress: Literal[FINNS]  # type: ignore[valid-type]


def _antal(**kw: Any) -> Any:
    return Field(default=None, ge=0, le=_STORT, **kw)


class FelrapportLage(BaseModel):
    """Användarens egna öppna felrapporter hos kunden: antal, och antal per läge (ett fält per
    läge i `FELRAPPORTLAGEN`, tomt när inget står där: kortare i kuvertet än en lista)."""

    model_config = {"extra": "forbid"}

    oppna: int = Field(default=0, ge=0, le=_STORT)
    vantar_pa_dig: int = Field(default=0, ge=0, le=_STORT)
    mottagen: int | None = _antal()
    undersoks: int | None = _antal()
    rattning_pagar: int | None = _antal()
    redo_att_testa: int | None = _antal()
    kund_godkand: int | None = _antal()
    i_development: int | None = _antal()
    i_main: int | None = _antal()
    behover_mer: int | None = _antal()

    def per_lage(self) -> list[tuple[str, int]]:
        """(läge, antal) för lägena där något står, i formens ordning."""
        return [(lage, getattr(self, lage)) for lage in FELRAPPORTLAGEN if getattr(self, lage)]


class Lagesbild(BaseModel):
    """Talen om kundens arbetsyta som hjälpagenten får se. Bara uppräkningar, heltal
    och tider (INV-HJALP-004): inget namn, ingen adress, inget id, ingen fri text."""

    model_config = {"extra": "forbid"}

    testlage: Literal[TESTLAGEN] = "av"  # type: ignore[valid-type]
    korningar_kvar_idag: int | None = Field(default=None, ge=0, le=1000)
    korningar_per_dygn: int | None = Field(default=None, ge=0, le=1000)
    nollstalls: datetime | None = None
    senaste_korning: KorningLage | None = None
    utkast_vantar: int = Field(default=0, ge=0, le=100_000)
    kopplingar: list[KopplingLage] = Field(default_factory=list, max_length=KOPPLINGAR_MAX)
    kb_artiklar: int = Field(default=0, ge=0, le=1_000_000)
    # Fas 7, bara med brytaren HJALP_LAGESBILD_UTOKAD på. None = inte läst.
    konto: Literal[KONTOSORTER] | None = None  # type: ignore[valid-type]
    avsandare: AvsandareLage | None = None
    ko: KoLage | None = None
    autopilot: AutopilotLage | None = None
    fot: FotLage | None = None
    felrapporter: FelrapportLage | None = None


# --- Bygget (kundens sida) ---------------------------------------------------


def _korningslage(rad: dict[str, Any]) -> KorningLage:
    k = rad.get("korning") if isinstance(rad.get("korning"), dict) else {}
    status = str(rad.get("status") or "")
    mal = int(k.get("mal") or 0)
    levererade = int(k.get("levererade") or 0)
    orsak = k.get("slut_orsak") or k.get("stopp")
    if status in ("queued", "pending"):
        lage = "koar"
    elif status == "processing":
        if k.get("styrning") == "paus":
            lage = "pausad"
        elif k.get("vilande"):
            lage = "vilande"
            orsak = orsak or (k.get("vilande") or {}).get("skal")
        else:
            lage = "pagar"
    elif status in ("done", "completed", "klar"):
        lage = "avbruten" if orsak == "avbruten" else ("klar" if levererade >= mal else "under_malet")
    elif status in ("failed", "error"):
        lage = "misslyckad"
    else:
        lage = "okant"
    stoppkod = None
    if orsak:
        stoppkod = orsak if orsak in STOPPKODER else "annan"
    startad = rad.get("created_at")
    if isinstance(startad, str):
        try:
            startad = datetime.fromisoformat(startad)
        except ValueError:
            startad = None
    return KorningLage(
        lage=lage,
        levererade=max(0, min(levererade, 100_000)),
        mal=max(0, min(mal, 100_000)),
        stoppkod=stoppkod,
        startad=startad if isinstance(startad, datetime) else None,
    )


def _inkorgslage(rad: dict[str, Any]) -> KopplingLage:
    status = str(rad.get("status") or "")
    if rad.get("last_error"):
        return KopplingLage(slag="inkorg", lage="fel", felkod="synkfel")
    if status == "active":
        return KopplingLage(slag="inkorg", lage="aktiv")
    return KopplingLage(slag="inkorg", lage="pausad")


def _kalenderlage(rad: dict[str, Any]) -> KopplingLage:
    lage = str(rad.get("lage") or "")
    if lage == "behover_kopplas_om":
        return KopplingLage(slag="kalender", lage="behover_kopplas_om", felkod="behover_kopplas_om")
    if lage == "frankopplad":
        return KopplingLage(slag="kalender", lage="frankopplad")
    if rad.get("senaste_fel"):
        return KopplingLage(slag="kalender", lage="fel", felkod="annat")
    return KopplingLage(slag="kalender", lage="aktiv")


async def _forsok(namn: str, coro: Any, standard: Any) -> Any:
    """En läsning som faller ger ett tomt värde, aldrig ett fel: hellre en bild som säger för lite."""
    try:
        return await coro
    except Exception:  # noqa: BLE001 - lägesbilden får aldrig fälla rutan
        log.warning("lagesbild: %s gick inte att läsa", namn, exc_info=True)
        return standard


def utokad(settings: Any = None) -> bool:
    """Är den utökade bilden på (`HJALP_LAGESBILD_UTOKAD`)? Bara ett uttryckligt ja räknas."""
    if settings is None:
        from .config import get_settings

        settings = get_settings()
    return getattr(settings, "hjalp_lagesbild_utokad", False) is True


def _tidpunkt(varde: Any) -> datetime | None:
    """En tid med tidszon, till hela sekunder, eller None."""
    if isinstance(varde, str):
        try:
            varde = datetime.fromisoformat(varde)
        except ValueError:
            return None
    if not isinstance(varde, datetime):
        return None
    varde = varde if varde.tzinfo else varde.replace(tzinfo=timezone.utc)
    return varde.replace(microsecond=0)


def _heltal(varde: Any, tak: int = _STORT) -> int | None:
    if isinstance(varde, bool) or not isinstance(varde, (int, float)):
        return None
    return max(0, min(int(varde), tak))


def _med_inkorgens_satt(lage: KopplingLage, rad: dict[str, Any], slug: str) -> KopplingLage:
    """Inkorgens kopplingssätt, om den kan skicka och när den senast hämtades (fas 7).
    Bara koder: inget ur hemligheten, ingen adress och ingen feltext."""
    from .granskare.miljolage import _koppling
    from .leads.inkorg_sandning import sandsatt

    try:
        koppling = _koppling(rad)
    except Exception:  # noqa: BLE001 - en oläsbar rad har inget känt kopplingssätt
        koppling = "annan"
    try:
        satt = sandsatt(rad, slug)
    except Exception:  # noqa: BLE001 - går det inte att avgöra kan den inte skicka
        satt = None
    return KopplingLage(
        **lage.model_dump(exclude={"koppling", "skickar", "senast_hamtad"}),
        koppling=koppling if koppling in INKORGSKOPPLING else "annan",
        skickar=satt if satt in SKICKAR_MED else "kan_inte",
        senast_hamtad=_tidpunkt(rad.get("last_sync_at")),
    )


def _gar_fran(val: Any) -> str | None:
    if not getattr(val, "fran_adress", None):
        return None
    if val.fran_snajpdoman or val.slag == "snajp":
        return "snajp_adress"
    return {"inkorg": "inkorg", "egen": "egen_doman"}.get(str(val.slag))


async def _avsandarlage(storage: Any, tenant_id: str, tenant: dict[str, Any], slug: str) -> AvsandareLage:
    """Mejlvalet och avsändarens hinder, med sändarens eget avgörande (`avsandare.valj`)."""
    from .leads import avsandare as av
    from .leads.inkorg_sandning import sandsatt
    from .sending_domains import get_config

    valt = str(tenant.get("mejlval") or "")
    mejlval = valt if valt in MEJLVAL[1:] else "inget_val"
    try:
        val = await av.valj(storage, tenant_id, tenant=tenant)
    except Exception:  # noqa: BLE001 - avsändaren gick inte att läsa: sägs, påstås inte
        log.warning("lagesbild: avsändaren gick inte att läsa", exc_info=True)
        return AvsandareLage(mejlval=mejlval, hinder="okant", stoppar="nej")
    gar_fran = _gar_fran(val)
    svarsvag = val.svarsvag if val.svarsvag in SVARSVAGAR else None
    stoppar = "ja" if val.hinder else "nej"
    if val.hinder == av.HINDER_MEJLVAL:
        hinder = "mejlval"
    elif val.hinder == av.HINDER_SVARSVAG:
        hinder = "svarsvag"
    else:
        hinder = "saknas" if val.hinder else "inget"
        if mejlval == "egen_doman":
            cfg = await get_config(storage, tenant_id)
            if not (cfg and cfg.get("status") == "verified"):
                hinder = "domanen_inte_verifierad"
        elif mejlval == "inkorg":
            aktiva = await av.aktiva_inkorgar(storage, tenant_id)
            if not aktiva:
                hinder = "ingen_inkorg"
            elif gar_fran != "inkorg" and not any(sandsatt(m, slug) for m in aktiva):
                hinder = "inkorgen_kan_inte_skicka"
        elif mejlval == "snajp_adress" and not av.avsandardoman():
            hinder = "snajp_adressen_saknas"
        if hinder == "saknas" and not av.avsandardoman():
            hinder = "snajp_adressen_saknas"
    return AvsandareLage(mejlval=mejlval, hinder=hinder, stoppar=stoppar, gar_fran=gar_fran, svarsvag=svarsvag)


def _stoppskal(regel: Any, orsak: Any) -> str:
    """Stoppskälets kod: kravet bakom spärren, annars regeln, aldrig skälet i text."""
    from .leads.beredskap import krav_for

    if not regel:
        return "vantar"
    par = krav_for(regel, orsak)
    if par is not None and par.krav in STOPPSKAL:
        return par.krav
    return regel if isinstance(regel, str) and regel in STOPPSKAL else "annan"


async def _kolage(storage: Any, tenant_id: str, nu: datetime) -> KoLage:
    """Kön per stoppskäl, och när nästa godkända mejl går enligt sändarens plan."""
    from .leads import sandplan, send_guard
    from .leads.scheduler import kundens_historik

    ko = await storage.utskickskons_lage(tenant_id, nu=nu)
    per_status = ko.get("per_status") or {}
    skal: dict[str, list[int]] = {}
    for rad in ko.get("sparrar") or []:
        kod = _stoppskal(rad.get("regel"), rad.get("orsak"))
        summa = skal.setdefault(kod, [0, 0])
        summa[0] += int(rad.get("antal") or 0)
        summa[1] += int(rad.get("koade") or 0)
    per_skal = [
        KoSkal(skal=kod, antal=min(antal, _STORT), koade=min(koade, _STORT))
        for kod, (antal, koade) in sorted(skal.items(), key=lambda p: (-p[1][0], p[0]))
    ][:KO_SKAL_MAX]
    skickade_idag = dagstak = nasta = None
    try:
        historik = await kundens_historik(storage, tenant_id, now=nu)
        skickade_idag = _heltal(historik.skickade_idag)
        dagstak = _heltal(send_guard.dagens_tak(historik))
        ordning = await storage.godkand_ko_ordning(tenant_id)
        plan = sandplan.planera(
            ordning, now=nu, skickade_idag=historik.skickade_idag,
            storsta_dagsvolym=historik.storsta_dagsvolym, alder_dagar=historik.tenant_alder_dagar,
        ) if ordning else {}
        tider = [t for t in (_tidpunkt(v) for v in plan.values()) if t is not None]
        nasta = min(tider) if tider else None
    except Exception:  # noqa: BLE001 - planen är en uppskattning; utan den står talen kvar
        log.warning("lagesbild: sändplanen gick inte att räkna", exc_info=True)
    return KoLage(
        koade=_heltal(per_status.get("queued")) or 0,
        stoppade=_heltal(per_status.get("blocked")) or 0,
        forsenade=_heltal(ko.get("forsenade")) or 0,
        skickade_idag=skickade_idag,
        dagstak=dagstak,
        nasta_mejl=nasta,
        senast_skickad=_tidpunkt(ko.get("senast_skickad")),
        per_skal=per_skal,
    )


async def _autopilotlage(storage: Any, tenant_id: str, slug: str, nu: datetime) -> AutopilotLage:
    from .leads import autopilot

    ap = await autopilot.lage(storage, tenant_id, nu=nu, slug=slug)
    utfall = ap.get("utfall")
    return AutopilotLage(
        vald="ja" if ap.get("pa") else "nej",
        utfall=utfall if utfall in AUTOPILOTUTFALL else "okant",
        leads_per_dag=_heltal(ap.get("leads_per_dag"), 1000),
        uppfoljningar=_heltal(ap.get("uppfoljningar"), 1000),
        kvar_idag=_heltal(ap.get("kvar")),
    )


async def _fotlage(storage: Any, tenant_id: str, tenant: dict[str, Any]) -> FotLage:
    """Fotens form och uppgifter, ur samma underlag som utskickets fot (`_fotunderlag`)."""
    from .agent.leads_tools import _fotunderlag
    from .leads import utskicksfot
    from .leads.beredskap import ar_platshallarnamn, policylank_duger

    bas_url, underlag = await _fotunderlag(storage, tenant_id)
    installningar = await storage.get_agent_settings(tenant_id, agent_type="leads") or {}
    namn = str(underlag.get("foretagsnamn") or "")
    policy = str(underlag.get("policy_url") or "")
    if utskicksfot.egen_fot(installningar):
        form = "egen"
    elif utskicksfot.minimalfot(installningar):
        form = "kort"
    else:
        form = "snajps"
    # Som bygg_fot: den egna och den korta gäller bara med en policylänk.
    if underlag.get("egen") and policy:
        anvands = "egen"
    elif underlag.get("minimal") and policy:
        anvands = "kort"
    else:
        anvands = "snajps"
    if not namn:
        foretagsnamn = "saknas"
    elif ar_platshallarnamn(namn, sparat_av_kund=bool(tenant.get("namn_fran_kund"))):
        foretagsnamn = "platshallare"
    else:
        foretagsnamn = "finns"
    return FotLage(
        form=form,
        anvands=anvands,
        avsandare="jag" if underlag.get("jag") else "oss",
        byggs="ja" if str(bas_url or "").strip() and namn else "nej",
        foretagsnamn=foretagsnamn,
        policylank="saknas" if not policy else ("finns" if policylank_duger(namn, policy) else "ogiltig"),
        orgnr="finns" if str(underlag.get("orgnr") or "").strip() else "saknas",
        postadress="finns" if str(underlag.get("postadress") or "").strip() else "saknas",
    )


async def _felrapportlage(storage: Any, anvandare: str, slug: str) -> FelrapportLage:
    """Användarens egna öppna felrapporter hos kunden med `slug`, räknade per läge."""
    arenden = await storage.list_plattformsarenden(rapportor_user_id=anvandare, kalla="kund", oppna=True)
    antal: dict[str, int] = {}
    for a in arenden or []:
        if str(a.get("rapportor_user_id") or "").lower() != anvandare or a.get("kund_tenant_slug") != slug:
            continue
        lage = a.get("status")
        if lage in FELRAPPORTLAGEN:
            antal[lage] = antal.get(lage, 0) + 1
    return FelrapportLage(
        oppna=min(sum(antal.values()), _STORT),
        vantar_pa_dig=min(sum(antal.get(l, 0) for l in _VANTAR_PA_KUND), _STORT),
        **{lage: min(n, _STORT) for lage, n in antal.items()},
    )


async def _kontosort(storage: Any, tenant_id: str, slug: str | None) -> str | None:
    from . import testlage
    from .granskare.miljolage import _kontosort as sort

    lage = await testlage.lage(storage, tenant_id, slug=slug)
    if lage.okant:
        return None
    kod = sort(tenant_id, lage)
    return kod if kod in KONTOSORTER else None


async def bygg(
    storage: Any,
    tenant_id: str,
    *,
    slug: str | None = None,
    nu: datetime | None = None,
    anvandare: str | None = None,
    settings: Any = None,
) -> Lagesbild:
    """Lägesbilden för kunden, ur kundens egna rader. Anroparen har kundens nyckel.

    `anvandare`: den inloggade som frågar (ett uuid). Bara dennes egna felrapporter hos
    just den här kunden räknas. `settings`: brytaren för den utökade bilden läses där."""
    from . import testlage

    tl = await _forsok("testläget", testlage.som_svar(storage, tenant_id, nu=nu, slug=slug), {})
    korningar = await _forsok(
        "körningarna", storage.list_leads_korningar(tenant_id, limit=1, sammandrag=True), []
    )
    utkast = await _forsok("utkasten", storage.list_review_queue(tenant_id, limit=500), [])
    inkorgar = await _forsok("inkorgarna", storage.list_mailboxes(tenant_id), [])
    kalendrar = await _forsok("kalendrarna", storage.list_kalenderkopplingar(tenant_id), [])
    artiklar = await _forsok("kunskapsbasen", storage.list_kb(tenant_id), [])

    nollstalls = tl.get("nollstalls")
    if isinstance(nollstalls, str):
        try:
            nollstalls = datetime.fromisoformat(nollstalls)
        except ValueError:
            nollstalls = None
    ny = utokad(settings)
    tenant: dict[str, Any] = {}
    if ny:
        tenant = await _forsok("kunden", storage.get_tenant(tenant_id), None) or {}
        slug = slug or (str(tenant.get("slug")) if tenant.get("slug") else None)
    inkorgslagen = []
    for r in inkorgar:
        lage = _inkorgslage(r)
        inkorgslagen.append(_med_inkorgens_satt(lage, r, slug or "") if ny else lage)
    kopplingar = inkorgslagen + [_kalenderlage(r) for r in kalendrar]
    bild = Lagesbild(
        testlage="pa" if tl.get("testlage") else "av",
        korningar_kvar_idag=tl.get("korningar_kvar_idag") if tl.get("testlage") else None,
        korningar_per_dygn=tl.get("korningar_per_dygn") if tl.get("testlage") else None,
        nollstalls=nollstalls if isinstance(nollstalls, datetime) else None,
        senaste_korning=_korningslage(korningar[0]) if korningar else None,
        utkast_vantar=len(utkast),
        kopplingar=kopplingar[: KOPPLINGAR_MAX_UTOKAD if ny else KOPPLINGAR_MAX],
        kb_artiklar=len(artiklar),
    )
    if not ny:
        return bild

    # Fas 7: underlagets åtta delar och kontots sort. Utan kundraden läses inget av dem.
    if not tenant:
        return bild
    from . import omfang

    nu = nu or datetime.now(timezone.utc)
    kanda = slug or ""
    # Kön räknas över hela kunden (storage/omfangsregister.py: utskickskons_lage). Den vars
    # insyn bara når en del av kundens leads (omfang.aktivt) får ingen kö i bilden.
    hela_kunden = omfang.aktivt() is None
    falt: dict[str, Any] = {
        "konto": await _forsok("kontots sort", _kontosort(storage, tenant_id, slug), None),
        "avsandare": await _forsok("avsändaren", _avsandarlage(storage, tenant_id, tenant, kanda), None),
        "ko": await _forsok("utskickskön", _kolage(storage, tenant_id, nu), None) if hela_kunden else None,
        "autopilot": await _forsok("autopiloten", _autopilotlage(storage, tenant_id, kanda, nu), None),
        "fot": await _forsok("foten", _fotlage(storage, tenant_id, tenant), None),
    }
    vem = str(anvandare or "").strip().lower()
    if _ar_uuid(vem) and kanda:
        falt["felrapporter"] = await _forsok("felrapporterna", _felrapportlage(storage, vem, kanda), None)
    # Prövad mot formen igen, inte bara kopierad: ett värde utanför formen fäller här.
    return Lagesbild.model_validate({**dict(bild), **falt})


# --- Signaturen ----------------------------------------------------------------


def _kanonisk(kuvert: dict[str, Any]) -> bytes:
    utan = {k: v for k, v in kuvert.items() if k != "signatur"}
    return json.dumps(utan, sort_keys=True, separators=(",", ":"), ensure_ascii=False).encode("utf-8")


def _signatur(nyckel: str, kuvert: dict[str, Any]) -> str:
    return hmac.new(nyckel.encode("utf-8"), b"hjalp-lagesbild-v1\n" + _kanonisk(kuvert), hashlib.sha256).hexdigest()


def _ar_uuid(varde: object) -> bool:
    if not isinstance(varde, str):
        return False
    try:
        UUID(varde)
    except ValueError:
        return False
    return True


#: Kortaste nyckel som används (DEPLOY.md: HJALP_LAGESBILD_NYCKEL, minst 32 tecken). En kortare,
#: till exempel en klippt inklistring, räknas som ingen: då stängs lägesbilden av i stället för
#: att kuverten signeras med en svag nyckel.
NYCKEL_MIN_TECKEN = 32

#: Längderna som redan varnats för, så att loggen säger det en gång per värde och process.
_varnat_kort_nyckel: set[int] = set()


def nyckel_duger(nyckel: str | None) -> bool:
    """Är nyckeln satt och minst NYCKEL_MIN_TECKEN lång? En för kort loggas en gång, med
    variabelns namn och längd, aldrig värdet."""
    if not nyckel:
        return False
    if len(nyckel) >= NYCKEL_MIN_TECKEN:
        return True
    if len(nyckel) not in _varnat_kort_nyckel:
        _varnat_kort_nyckel.add(len(nyckel))
        log.warning(
            "HJALP_LAGESBILD_NYCKEL är %d tecken, minst %d krävs: ingen lägesbild signeras eller godtas.",
            len(nyckel), NYCKEL_MIN_TECKEN,
        )
    return False


def signera(bild: Lagesbild, *, anvandare: str, nyckel: str, nu: datetime | None = None) -> dict[str, Any] | None:
    """Kuvertet med signatur. None utan en nyckel som duger eller utan en användare som är ett uuid."""
    if not nyckel_duger(nyckel) or not _ar_uuid(anvandare):
        return None
    tid = (nu or datetime.now(timezone.utc)).astimezone(timezone.utc)
    kuvert: dict[str, Any] = {
        "v": VERSION,
        "anvandare": anvandare.lower(),
        "utfardad": tid.isoformat(),
        # Tomma fält är formens standard och skickas inte: bilden ryms i taket, och en
        # bild utan de nya delarna ser ut som den gjorde före fas 7.
        "bild": bild.model_dump(mode="json", exclude_none=True),
    }
    kuvert["signatur"] = _signatur(nyckel, kuvert)
    return kuvert


def anvandare_ur_avsandare(customer_email: str | None) -> str | None:
    """Hjälpens avsändare är `<användar-id>@kund.snajp.se` (lib/snajp/hjalp.ts). Id:t, eller None."""
    from .api.hjalp import KUNDDOMAN

    adress = (customer_email or "").strip().lower()
    if not adress.endswith(KUNDDOMAN):
        return None
    lokal = adress[: -len(KUNDDOMAN)]
    return lokal if _ar_uuid(lokal) else None


def prova(
    kuvert: object, *, anvandare: str | None, nyckel: str, nu: datetime | None = None
) -> Lagesbild | None:
    """Lägesbilden om kuvertet håller, annars None (tyst).

    Prövas: att nyckeln duger (nyckel_duger), formen, längden, versionen, signaturen (konstant
    tid), att användaren är densamma som frågar, åldern och att bilden håller formen."""
    if not anvandare or not isinstance(kuvert, dict) or not nyckel_duger(nyckel):
        return None
    try:
        if len(json.dumps(kuvert, ensure_ascii=False)) > KUVERT_MAX_TECKEN:
            return None
    except (TypeError, ValueError):
        return None
    if set(kuvert) != {"v", "anvandare", "utfardad", "bild", "signatur"} or kuvert.get("v") != VERSION:
        return None
    signatur = kuvert.get("signatur")
    if not isinstance(signatur, str) or not hmac.compare_digest(signatur, _signatur(nyckel, kuvert)):
        return None
    if str(kuvert.get("anvandare") or "").lower() != anvandare.lower():
        return None
    try:
        utfardad = datetime.fromisoformat(str(kuvert.get("utfardad")))
    except ValueError:
        return None
    if utfardad.tzinfo is None:
        return None
    nu = nu or datetime.now(timezone.utc)
    if utfardad > nu + FRAMTID_MARGINAL or nu - utfardad > MAX_ALDER:
        return None
    try:
        return Lagesbild.model_validate(kuvert.get("bild"))
    except ValidationError:
        return None


# --- Raderna agenten läser (hjälpens sida) -----------------------------------

_KORNINGSTEXT: dict[str, str] = {
    "koar": "står i kö",
    "pagar": "pågår",
    "pausad": "är pausad",
    "vilande": "vilar och letar vidare en gång per dygn",
    "klar": "är klar",
    "under_malet": "är klar men nådde inte beställt antal",
    "avbruten": "avbröts",
    "misslyckad": "föll på ett fel",
    "okant": "har ett läge som inte går att läsa",
}
_STOPPTEXT: dict[str, str] = {
    "klar": "beställt antal nåddes",
    "avbruten": "körningen avbröts",
    "slut_pa_kandidater": "sökningen fick slut på bolag att pröva",
    "inga_traffar": "sökningen hittade inga bolag i målgruppen",
    "kredittak": "taket för sidhämtningar nåddes",
    "tak": "körningens tak nåddes",
    "sokningen_foll": "sökningen föll",
    "ingen_malgrupp": "målgruppen saknas i profilen",
    "annan": "ett skäl som inte har någon förklaring här",
}
_KOPPLINGSNAMN: dict[str, str] = {"inkorg": "inkorg", "kalender": "kalender"}
_KOPPLINGSTEXT: dict[str, str] = {
    "aktiv": "fungerar",
    "fel": "har ett fel vid synken",
    "behover_kopplas_om": "behöver kopplas om",
    "pausad": "är pausad",
    "frankopplad": "är frånkopplad",
}


# Fas 7: raderna för de nya delarna, också de ur fasta tabeller.
_KONTOTEXT: dict[str, str] = {
    "kund": "kund",
    "provkund": "provkund (provperioden har startat)",
    "testkund": "testkund (i testläge, inget skickas)",
    "demokonto": "demokonto",
}
_MEJLVALTEXT: dict[str, str] = {
    "inget_val": "inget val gjort",
    "egen_doman": "egen domän",
    "inkorg": "kopplad inkorg",
    "snajp_adress": "Snajp-adressen",
}
_HINDERTEXT: dict[str, str] = {
    "inget": "inget",
    "mejlval": "ägaren har inte valt hur kunden skickar (Inställningar › Mejl)",
    "domanen_inte_verifierad": "den egna domänen är inte verifierad än",
    "ingen_inkorg": "ingen inkorg är kopplad",
    "inkorgen_kan_inte_skicka": "inkorgen är kopplad men kan inte skicka (kopplad med app-lösenord eller utan "
                                "inloggning hos Google eller Microsoft)",
    "snajp_adressen_saknas": "Snajp-adresser går inte att använda just nu",
    "svarsvag": "Snajp-adressen har ingen svarsväg: koppla en inkorg eller ange vart svaren går",
    "saknas": "ingen avsändare är klar",
    "okant": "avsändaren gick inte att läsa just nu",
}
_GAR_FRAN_TEXT: dict[str, str] = {
    "egen_doman": "den egna domänen",
    "inkorg": "inkorgens egen adress",
    "snajp_adress": "Snajp-adressen",
}
_SVARSVAGTEXT: dict[str, str] = {
    "inkorg": "till den kopplade inkorgen och syns i Snajp",
    "via_snajp": "via Snajp, syns i Snajp och skickas vidare",
    "vidare": "till en annan adress och syns inte i Snajp",
    "egen_doman": "till avsändaradressen på den egna domänen",
}
_INKORGSKOPPLINGTEXT: dict[str, str] = {
    "inloggning": "kopplad med inloggning hos leverantören",
    "app_losenord": "kopplad med app-lösenord",
    "annan": "kopplad på annat sätt",
}
_SKICKARTEXT: dict[str, str] = {
    "google": "skickar själv genom Google",
    "microsoft": "skickar själv genom Microsoft",
    "smtp": "skickar själv med app-lösenordet",
    "kan_inte": "kan inte skicka själv",
}
_AUTOPILOTTEXT: dict[str, str] = {
    "av": "av, Iris kör när kunden startar en körning",
    "avstangd": "vald hos kunden men avstängd hos Snajp just nu (miljöns lås): ett ärende för Snajp",
    "helg": "helg eller helgdag, ingen körning i dag",
    "vantar": "väntar, dagens körning startar tidigast 06:00",
    "startad": "dagens körning är startad",
    "pagar": "en tidigare körning arbetar eller vilar fortfarande",
    "uppfoljningar": "dagens uppföljningar har tagit hela dagsantalet",
    "dagstak": "körningen ryms inte under dagens tak",
    "testlage": "startar inga körningar i testläget",
    "strax": "inget hindrar, körningen startar strax",
    "okant": "läget går inte att läsa",
}
_FOTFORMTEXT: dict[str, str] = {
    "snajps": "Snajps fot",
    "kort": "den korta foten",
    "egen": "kundens egen fot",
}
_FELRAPPORTTEXT: dict[str, str] = {
    "mottagen": "mottagen",
    "undersoks": "undersöks",
    "rattning_pagar": "rättning pågår",
    "redo_att_testa": "redo att testa",
    "kund_godkand": "godkänd av kunden",
    "i_development": "rättad, inte släppt än",
    "i_main": "ute i Snajp",
    "behover_mer": "behöver mer från kunden",
}
_UPPGIFTTEXT: dict[str, dict[str, str]] = {
    "foretagsnamn": {"finns": "företagsnamnet finns", "saknas": "företagsnamnet saknas",
                     "platshallare": "företagsnamnet är uppstartens platshållare"},
    "policylank": {"finns": "policylänken finns", "saknas": "policylänken saknas",
                   "ogiltig": "policylänken är ingen hel https-adress"},
    "orgnr": {"finns": "org.nr finns", "saknas": "org.nr saknas"},
    "postadress": {"finns": "postadressen finns", "saknas": "postadressen saknas"},
}
_STOPPSKAL_EGNA: dict[str, str] = {
    "vantar": "väntar på sin tur, ingen spärr",
    "annan": "en spärr som inte har någon förklaring här",
}


def _stoppskaltext(kod: str) -> str:
    """Stoppskälet i ord: kravets rubrik, spärrens förklaring ur beredskapen, eller en egen."""
    from .leads.beredskap import KRAV, UTAN_KRAV

    if kod in _STOPPSKAL_EGNA:
        return _STOPPSKAL_EGNA[kod]
    if kod in KRAV:
        return f"kravet saknas: {KRAV[kod].rubrik[0]}"
    return UTAN_KRAV.get((kod, None)) or _STOPPSKAL_EGNA["annan"]


def _tid(t: datetime | None) -> str:
    if not t:
        return ""
    from zoneinfo import ZoneInfo

    return t.astimezone(ZoneInfo("Europe/Stockholm")).strftime("%Y-%m-%d %H:%M")


def talrader(bild: Lagesbild) -> list[str]:
    """Raderna ur fasta tabeller. Varje ord står i en tabell ovan eller är ett tal."""
    rader: list[str] = []
    if bild.testlage == "pa":
        rad = "Testläge: på. Inget skickas och inga kopplingar görs."
        if bild.korningar_kvar_idag is not None and bild.korningar_per_dygn is not None:
            rad += f" Körningar kvar i dag: {bild.korningar_kvar_idag} av {bild.korningar_per_dygn}."
        if bild.nollstalls:
            rad += f" Taket nollställs {_tid(bild.nollstalls)}."
        rader.append(rad)
    else:
        rader.append("Testläge: av.")
    k = bild.senaste_korning
    if k:
        rad = f"Senaste körningen {_KORNINGSTEXT[k.lage]}: {k.levererade} av {k.mal} leads."
        if k.stoppkod:
            rad += f" Skäl: {_STOPPTEXT[k.stoppkod]}."
        if k.startad:
            rad += f" Startad {_tid(k.startad)}."
        rader.append(rad)
    else:
        rader.append("Körningar: ingen körning ännu.")
    rader.append(f"Utkast som väntar på granskning: {bild.utkast_vantar}.")
    if bild.kopplingar:
        delar = [_kopplingsdel(k) for k in bild.kopplingar]
        rader.append(f"Kopplingar: {len(bild.kopplingar)} ({', '.join(delar)}).")
    else:
        rader.append("Kopplingar: inga.")
    rader.append(f"Artiklar i kunskapsbasen: {bild.kb_artiklar}.")
    return rader + _nya_rader(bild)


def _kopplingsdel(k: KopplingLage) -> str:
    del_ = f"{_KOPPLINGSNAMN[k.slag]} {_KOPPLINGSTEXT[k.lage]}"
    mer = [
        *([_INKORGSKOPPLINGTEXT[k.koppling]] if k.koppling else []),
        *([_SKICKARTEXT[k.skickar]] if k.skickar else []),
        *([f"senast hämtad {_tid(k.senast_hamtad)}"] if k.senast_hamtad else []),
    ]
    return f"{del_} [{', '.join(mer)}]" if mer else del_


def _nya_rader(bild: Lagesbild) -> list[str]:
    """Raderna för fas 7:s delar. Tomma när brytaren är av: då finns inga av delarna."""
    rader: list[str] = []
    if bild.konto:
        rader.append(f"Kontots sort: {_KONTOTEXT[bild.konto]}.")
    a = bild.avsandare
    if a:
        rad = (f"Mejlvalet: {_MEJLVALTEXT[a.mejlval]}. Avsändarens hinder: {_HINDERTEXT[a.hinder]}. "
               f"Stoppar utskicken: {a.stoppar}.")
        if a.gar_fran:
            rad += f" Mejlen går från {_GAR_FRAN_TEXT[a.gar_fran]}."
        if a.svarsvag:
            rad += f" Svaren går {_SVARSVAGTEXT[a.svarsvag]}."
        rader.append(rad)
    k = bild.ko
    if k:
        rad = f"Utskickskön: {k.koade} köade, {k.stoppade} stoppade, {k.forsenade} försenade."
        if k.dagstak is not None and k.skickade_idag is not None:
            rad += f" Skickade i dag: {k.skickade_idag} av dagens tak {k.dagstak}."
        if k.per_skal:
            skal = "; ".join(f"{s.antal} ({s.koade} köade): {_stoppskaltext(s.skal)}" for s in k.per_skal)
            rad += f" Per stoppskäl: {skal}"
            rad += "" if rad.endswith(".") else "."
        if (a and a.stoppar == "ja") or bild.testlage == "pa":
            rad += " Inget mejl går förrän " + ("avsändarens hinder är åtgärdat." if a and a.stoppar == "ja"
                                                 else "testläget är lyft.")
        elif k.nasta_mejl:
            rad += (f" Nästa godkända mejl går tidigast {_tid(k.nasta_mejl)} (sändfönstret vardagar och dagens "
                    "tak, en uppskattning).")
        if k.senast_skickad:
            rad += f" Senast skickat {_tid(k.senast_skickad)}."
        rader.append(rad)
    ap = bild.autopilot
    if ap:
        rad = f"Autopiloten: {'vald' if ap.vald == 'ja' else 'inte vald'}. Läge: {_AUTOPILOTTEXT[ap.utfall]}."
        if ap.vald == "ja" and ap.leads_per_dag is not None:
            rad += f" Leads per dag: {ap.leads_per_dag}, uppföljningar räknas in i antalet"
            rad += f" (i dag {ap.uppfoljningar})." if ap.uppfoljningar is not None else "."
        if ap.vald == "ja" and ap.kvar_idag is not None:
            rad += f" Kvar under dagens tak: {ap.kvar_idag}."
        rader.append(rad)
    f = bild.fot
    if f:
        uppgifter = ", ".join(_UPPGIFTTEXT[falt][getattr(f, falt)] for falt in _UPPGIFTTEXT)
        rad = (f"Foten: vald form {_FOTFORMTEXT[f.form]}, i utskicken går {_FOTFORMTEXT[f.anvands]}, "
               f"skriven som {'jag' if f.avsandare == 'jag' else 'vi'}. Uppgifter: {uppgifter}.")
        if f.byggs == "nej":
            rad += " Foten kan inte byggas just nu, och utskicken stoppas tills den kan."
            if f.foretagsnamn != "saknas":
                rad += " Det är Snajps sak, inte kundens."
        rader.append(rad)
    fr = bild.felrapporter
    if fr:
        delar = ", ".join(f"{_FELRAPPORTTEXT[lage]}: {antal}" for lage, antal in fr.per_lage())
        rader.append(f"Öppna felrapporter från den som frågar: {fr.oppna}" + (f" ({delar})" if delar else "")
                     + f". Väntar på den som frågar: {fr.vantar_pa_dig}.")
    return rader


def talblock(kuvert: object, *, customer_email: str | None, nyckel: str, nu: datetime | None = None) -> str:
    """Blocket i ärendekontexten, eller tomt när kuvertet inte håller."""
    bild = prova(kuvert, anvandare=anvandare_ur_avsandare(customer_email), nyckel=nyckel, nu=nu)
    if bild is None:
        return ""
    return (
        "TAL UR KUNDENS ARBETSYTA (signerade av Snajp, inte ur kundens text; du får säga dem rakt ut):\n"
        + "\n".join(f"- {rad}" for rad in talrader(bild))
    )
