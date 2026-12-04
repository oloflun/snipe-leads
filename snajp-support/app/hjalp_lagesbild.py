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
webbläsaren och Next inte ändrar vad som prövas.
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


async def bygg(storage: Any, tenant_id: str, *, slug: str | None = None, nu: datetime | None = None) -> Lagesbild:
    """Lägesbilden för kunden, ur kundens egna rader. Anroparen har kundens nyckel."""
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
    kopplingar = [_inkorgslage(r) for r in inkorgar] + [_kalenderlage(r) for r in kalendrar]
    return Lagesbild(
        testlage="pa" if tl.get("testlage") else "av",
        korningar_kvar_idag=tl.get("korningar_kvar_idag") if tl.get("testlage") else None,
        korningar_per_dygn=tl.get("korningar_per_dygn") if tl.get("testlage") else None,
        nollstalls=nollstalls if isinstance(nollstalls, datetime) else None,
        senaste_korning=_korningslage(korningar[0]) if korningar else None,
        utkast_vantar=len(utkast),
        kopplingar=kopplingar[:KOPPLINGAR_MAX],
        kb_artiklar=len(artiklar),
    )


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


def signera(bild: Lagesbild, *, anvandare: str, nyckel: str, nu: datetime | None = None) -> dict[str, Any] | None:
    """Kuvertet med signatur. None utan nyckel eller utan en användare som är ett uuid."""
    if not nyckel or not _ar_uuid(anvandare):
        return None
    tid = (nu or datetime.now(timezone.utc)).astimezone(timezone.utc)
    kuvert: dict[str, Any] = {
        "v": VERSION,
        "anvandare": anvandare.lower(),
        "utfardad": tid.isoformat(),
        "bild": bild.model_dump(mode="json"),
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

    Prövas: att nyckeln finns, formen, längden, versionen, signaturen (konstant tid),
    att användaren är densamma som frågar, åldern och att bilden håller formen."""
    if not nyckel or not anvandare or not isinstance(kuvert, dict):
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
        delar = [f"{_KOPPLINGSNAMN[k.slag]} {_KOPPLINGSTEXT[k.lage]}" for k in bild.kopplingar]
        rader.append(f"Kopplingar: {len(bild.kopplingar)} ({', '.join(delar)}).")
    else:
        rader.append("Kopplingar: inga.")
    rader.append(f"Artiklar i kunskapsbasen: {bild.kb_artiklar}.")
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
