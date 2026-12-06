"""Händelser per bolag (planen P9): det som hänt hos ett blivande lead, med källa.

Körs i researchsteget (`agent/leads_research_v2._research_v2`), alltså efter Jev och bara
för bolag som blivit prospekt. Varje händelse har typ, rubrik, datum, adress och källa,
och bara en händelse med adress sparas: en händelse som inte går att visa går inte att stå
för. Listan står på prospektet (`prospects.handelser`, migration 204), researchen får den
under egen rubrik och leadpanelen visar den med länk.

## Källorna, billigast först

1. **Platsannonser** på arbetsgivarens org.nr: Arbetsförmedlingens JobSearch-API (samma
   som `sources/jobtech.py`), parametern `employer` med org.nr utan bindestreck. Öppna
   data, gratis.
2. **Pressmeddelanden**: samma RSS-flöde som `sources/nyheter.py` (MyNewsdesk som
   standard), sökt på bolagets namn. Bara poster vars pressrum (`dc:creator`) är bolaget.
   Gratis.
3. **Nyhetssökning**, bara när de två inte gav något: en grundad sökning
   (`discovery.sok_bolagsnyheter`, med bara bolagsnamn och ort som indata, INV-DATA-007).
   En träff godtas bara när rubriken nämner bolaget och adressen svarar. Kostar ett
   modellanrop och räknas därför i körningens kredittak.
4. **LinkedIn-inlägg via Apify** (tillägg D, `sources/apify.py`), bara när inget av ovan
   gav något, och bakom en brytare som är av.

## Tak och cache (samma mönster som kredittaket i webbrevision.py)

* Svaret per källa och bolag cachas per kund i `leads_sidcache` (sidhämtningens tabell),
  med en egen nyckel per källa: 7 dagar för de fria källorna, 30 för Apify, ett dygn för
  ett fel. Utan sidhämtningens kontext (skript) finns ingen cache.
* En fråga per källa och bolag. Den betalda nyhetssökningen räknas som ett anrop i fasen
  `handelser` i körningens `Skrapkontext` och vägras när taket är nått, precis som
  skärmbilden i webbrevisionen. Räknaren hamnar i körningens liggare.

## Av och på

Miljöns `LEADS_HANDELSER`: osatt är på, tom sträng är av. Testsviten sätter den tom
(tests/conftest.py), som de andra källorna med nät.
"""

from __future__ import annotations

import json
import logging
import os
import re
import xml.etree.ElementTree as ET
from dataclasses import asdict, dataclass
from datetime import date, datetime, timedelta, timezone
from email.utils import parsedate_to_datetime
from typing import Any, Protocol
from urllib.parse import quote, urlsplit

logger = logging.getLogger("snajp-support.leads.sources.handelser")

#: Typerna och källorna som får sparas. Leadpanelen (lib/crm/iris/handelser.ts) har samma.
TYPER = ("platsannons", "pressmeddelande", "nyhet", "linkedin")
KALLOR = ("jobtech", "mynewsdesk", "nyhetssokning", "apify")

#: Högst så här många händelser per bolag, nyast först.
MAX_PER_BOLAG = 5
#: Äldre än så här är ingen händelse att grunda en ingång i.
MAX_ALDER = timedelta(days=180)

#: Cachens livslängd per källa (leads_sidcache), och för ett fel.
LIVSLANGD = {
    "jobtech": timedelta(days=7),
    "mynewsdesk": timedelta(days=7),
    "nyhetssokning": timedelta(days=7),
    "apify": timedelta(days=30),
}
FEL_LIVSLANGD = timedelta(days=1)

#: Fasen i körningens skrapkontext för den betalda nyhetssökningen.
FAS = "handelser"

JOBTECH_URL = "https://jobsearch.api.jobtechdev.se/search"
_PRESS_STANDARD = "https://www.mynewsdesk.com/se/search/rss?query=%s"


@dataclass(frozen=True)
class Handelse:
    typ: str
    rubrik: str
    #: ISO-datum (YYYY-MM-DD) eller None när källan inte anger något.
    datum: str | None
    adress: str
    kalla: str

    def som_dict(self) -> dict[str, Any]:
        return asdict(self)


class Kalla(Protocol):
    """Gränssnittet för en händelsekälla. `bolag` har company_name, orgnr, ort, website."""

    namn: str

    async def hamta(self, bolag: dict[str, Any]) -> list[Handelse]: ...


class HoppaOver(Exception):
    """En källa som inte frågade (brytaren av, ett tak nått). Inget cachas, och anropet
    räknas inte: bolaget frågas nästa gång taket tillåter."""


def aktiv() -> bool:
    return os.environ.get("LEADS_HANDELSER") != ""


def _ar_linkedin(vard: str) -> bool:
    return vard == "linkedin.com" or vard.endswith(".linkedin.com")


def giltig(h: Handelse) -> bool:
    """En händelse som får sparas: känd typ och källa, en rubrik och en http(s)-adress.
    En LinkedIn-adress godtas bara från Apify-adaptern (bolagets egna inlägg)."""
    if h.typ not in TYPER or h.kalla not in KALLOR or not (h.rubrik or "").strip():
        return False
    try:
        delar = urlsplit(str(h.adress or "").strip())
    except ValueError:
        return False
    vard = (delar.hostname or "").lower()
    if delar.scheme not in ("http", "https") or not vard:
        return False
    if _ar_linkedin(vard):
        return h.kalla == "apify" and h.typ == "linkedin"
    return True


def _datum(varde: Any) -> str | None:
    """ISO-datum ur ett ISO-värde eller ett RFC 2822-datum (RSS); None om inget går att läsa."""
    if not varde:
        return None
    text = str(varde).strip()
    try:
        return date.fromisoformat(text[:10]).isoformat()
    except ValueError:
        pass
    try:
        return parsedate_to_datetime(text).date().isoformat()
    except (TypeError, ValueError, IndexError):
        return None


def _farsk_nog(datum: str | None, *, idag: date | None = None) -> bool:
    if not datum:
        return True  # utan datum avgör ordningen; källan har själv sorterat
    idag = idag or datetime.now(timezone.utc).date()
    return idag - date.fromisoformat(datum) <= MAX_ALDER


def _normalisera(namn: str | None) -> str:
    from ..tilltal import kortnamn

    return re.sub(r"[^a-z0-9åäöé]+", " ", kortnamn(namn).casefold()).strip()


def _nämner(text: str, bolag: dict[str, Any]) -> bool:
    kort = _normalisera(bolag.get("company_name"))
    return bool(kort) and kort in _normalisera(text)


# -- Nätet (testerna ersätter de här) ---------------------------------------


async def _get_json(url: str, params: dict[str, Any]) -> Any:
    import httpx

    async with httpx.AsyncClient(timeout=10) as http:
        svar = await http.get(url, params=params, headers={"accept": "application/json"})
        svar.raise_for_status()
        return svar.json()


async def _get_text(url: str) -> str:
    import httpx

    async with httpx.AsyncClient(timeout=10, follow_redirects=True) as http:
        svar = await http.get(url, headers={"accept": "application/rss+xml"})
        svar.raise_for_status()
        return svar.text


async def _svarar(url: str) -> bool:
    """Svarar adressen? Samma HEAD-prov som discovery gör för webbplatser, genom
    hämtvakten (inga interna adresser)."""
    from ..discovery import _head_ok

    try:
        return await _head_ok(url)
    except Exception:  # noqa: BLE001 — ett prov som faller är ett nej
        return False


# -- Källorna ---------------------------------------------------------------


def _sparbara(handelser: list[Handelse]) -> list[Handelse]:
    """Det en källa lämnar: bara giltiga händelser inom MAX_ALDER."""
    return [h for h in handelser if giltig(h) and _farsk_nog(h.datum)]


class Platsannonser:
    namn = "jobtech"

    async def hamta(self, bolag: dict[str, Any]) -> list[Handelse]:
        orgnr = re.sub(r"\D", "", str(bolag.get("orgnr") or ""))
        if len(orgnr) != 10:
            return []
        data = await _get_json(JOBTECH_URL, {"employer": orgnr, "limit": MAX_PER_BOLAG})
        ut = []
        for hit in (data or {}).get("hits") or []:
            adress = hit.get("webpage_url")
            ut.append(
                Handelse(
                    typ="platsannons",
                    rubrik=str(hit.get("headline") or "").strip(),
                    datum=_datum(hit.get("publication_date")),
                    adress=str(adress).strip() if isinstance(adress, str) else "",
                    kalla=self.namn,
                )
            )
        return _sparbara(ut)


class Pressmeddelanden:
    namn = "mynewsdesk"

    def __init__(self) -> None:
        mallar = os.environ.get("LEADS_NYHETS_RSS") or _PRESS_STANDARD
        self._mall = mallar.split(",")[0].strip()

    async def hamta(self, bolag: dict[str, Any]) -> list[Handelse]:
        from ..tilltal import kortnamn

        namn = kortnamn(bolag.get("company_name"))
        if not namn or "%s" not in self._mall:
            return []
        text = await _get_text(self._mall.replace("%s", quote(namn)))
        try:
            rot = ET.fromstring(text)
        except ET.ParseError:
            logger.info("Pressflödet för %s gick inte att tolka.", namn)
            return []
        ns = {"dc": "http://purl.org/dc/elements/1.1/"}
        ut = []
        for item in rot.iter("item"):
            pressrum = (item.findtext("dc:creator", namespaces=ns) or "").strip()
            # Bara bolagets eget pressrum: en sökning på namnet träffar också andra
            # bolags pressmeddelanden som nämner det.
            if _normalisera(pressrum) != _normalisera(bolag.get("company_name")):
                continue
            ut.append(
                Handelse(
                    typ="pressmeddelande",
                    rubrik=(item.findtext("title") or "").strip(),
                    datum=_datum(item.findtext("pubDate")),
                    adress=(item.findtext("link") or "").strip(),
                    kalla=self.namn,
                )
            )
        return _sparbara(ut)


class Nyhetssokning:
    namn = "nyhetssokning"
    #: Den här källan kostar ett modellanrop och räknas i körningens tak.
    betald = True

    async def hamta(self, bolag: dict[str, Any]) -> list[Handelse]:
        from .. import discovery

        traffar = await discovery.sok_bolagsnyheter(str(bolag.get("company_name") or ""), bolag.get("ort"))
        ut = []
        for t in traffar or []:
            if not isinstance(t, dict):
                continue
            h = Handelse(
                typ="nyhet",
                rubrik=str(t.get("rubrik") or "").strip(),
                datum=_datum(t.get("datum")),
                adress=str(t.get("url") or "").strip(),
                kalla=self.namn,
            )
            # Modellens påståenden prövas: rubriken ska nämna bolaget och adressen svara.
            if giltig(h) and _farsk_nog(h.datum) and _nämner(h.rubrik, bolag) and await _svarar(h.adress):
                ut.append(h)
        return ut


# -- Cachen och taket --------------------------------------------------------


def _cachenyckel(kalla: str, bolag: dict[str, Any]) -> str:
    orgnr = re.sub(r"\D", "", str(bolag.get("orgnr") or ""))
    return f"handelser#{kalla}#{orgnr or _normalisera(bolag.get('company_name'))}"


def _farsk_rad(rad: dict[str, Any], kalla: str) -> bool:
    hamtad = rad.get("hamtad_at")
    if isinstance(hamtad, str):
        hamtad = datetime.fromisoformat(hamtad.replace("Z", "+00:00"))
    if not isinstance(hamtad, datetime):
        return False
    if hamtad.tzinfo is None:
        hamtad = hamtad.replace(tzinfo=timezone.utc)
    livslangd = LIVSLANGD.get(kalla, FEL_LIVSLANGD) if rad.get("innehall") is not None else FEL_LIVSLANGD
    return datetime.now(timezone.utc) - hamtad < livslangd


def _ur_cache(innehall: str) -> list[Handelse]:
    try:
        rader = json.loads(innehall)
    except ValueError:
        return []
    return [Handelse(**{k: r.get(k) for k in ("typ", "rubrik", "datum", "adress", "kalla")}) for r in rader if isinstance(r, dict)]


async def _fran_kalla(storage: Any, tenant_id: str, kalla: Kalla, bolag: dict[str, Any]) -> list[Handelse]:
    """Källans händelser, ur cachen när den är färsk. Taket gäller bara en betald källa.
    Kastar aldrig: en källa som faller ger inga händelser och fäller inte researchen."""
    from .. import sidhamtning

    kontext = sidhamtning.aktuell()
    lager = storage if kontext and kontext.tenant_id == tenant_id else None
    nyckel = _cachenyckel(kalla.namn, bolag)
    if lager is not None:
        try:
            rad = await lager.get_sidcache(tenant_id, nyckel)
        except Exception:  # noqa: BLE001
            logger.exception("Händelsecachen gick inte att läsa (%s).", kalla.namn)
            rad = None
        if rad and _farsk_rad(rad, kalla.namn):
            kontext.cachetraffar += 1
            return _ur_cache(rad["innehall"]) if rad.get("innehall") else []
    betald = bool(getattr(kalla, "betald", False))
    fas = getattr(kalla, "fas", FAS)
    if betald:
        if kontext is not None and kontext.slut:
            return []
        if kontext is not None:
            kontext.anrop[fas] = kontext.anrop.get(fas, 0) + 1
    fel: str | None = None
    try:
        hittade = [h for h in await kalla.hamta(bolag) if giltig(h)]
    except HoppaOver:
        if betald and kontext is not None:
            kontext.anrop[fas] -= 1
            if not kontext.anrop[fas]:
                del kontext.anrop[fas]
        return []
    except Exception as e:  # noqa: BLE001
        logger.info("Händelsekällan %s föll för ett bolag: %s", kalla.namn, type(e).__name__)
        hittade, fel = [], type(e).__name__
    if lager is not None:
        try:
            await lager.put_sidcache(
                tenant_id, nyckel,
                innehall=None if fel else json.dumps([h.som_dict() for h in hittade], ensure_ascii=False),
                fel=fel,
            )
        except Exception:  # noqa: BLE001
            logger.exception("Händelsecachen gick inte att skriva (%s).", kalla.namn)
    return hittade


def _urval(handelser: list[Handelse]) -> list[Handelse]:
    sett: set[str] = set()
    ut = []
    for h in handelser:
        if h.adress in sett or not _farsk_nog(h.datum):
            continue
        sett.add(h.adress)
        ut.append(h)
    # Nyast först; utan datum sist, i källans ordning.
    ut.sort(key=lambda h: h.datum or "", reverse=True)
    return ut[:MAX_PER_BOLAG]


async def hamta_for_prospekt(
    storage: Any,
    tenant_id: str,
    prospekt: dict[str, Any],
    *,
    material: str = "",
) -> list[dict[str, Any]]:
    """Hämtar, sparar och returnerar bolagets händelser (som dictar). Tom lista när modulen
    är av eller inget hittades; då skrivs ingenting. `material` är researchens redan
    hämtade sajttext, där Apify-adaptern letar efter bolagets LinkedIn-länk."""
    if not aktiv() or not prospekt.get("id"):
        return []
    bolag = {f: prospekt.get(f) for f in ("company_name", "orgnr", "ort", "website")}
    if not bolag["company_name"]:
        return []
    hittade: list[Handelse] = []
    for kalla in (Platsannonser(), Pressmeddelanden()):
        hittade += await _fran_kalla(storage, tenant_id, kalla, bolag)
    if not _urval(hittade):
        hittade += await _fran_kalla(storage, tenant_id, Nyhetssokning(), bolag)
    if not _urval(hittade):
        # Inlägg på bolagets egen LinkedIn-sida via Apify (tillägg D), sist och bara
        # när sajten länkar till sidan. Bakom kundens brytare, som är av (apify.saknas).
        from . import apify

        sida = apify.linkedin_sida(material)
        if sida:
            hittade += await _fran_kalla(storage, tenant_id, apify.LinkedinInlagg(sida, storage, tenant_id), bolag)
    valda = [h.som_dict() for h in _urval(hittade)]
    if valda:
        try:
            await storage.spara_bedomning(tenant_id, str(prospekt["id"]), bedomning={"handelser": valda})
        except Exception:  # noqa: BLE001 — t.ex. migration 204 inte körd: researchen får dem ändå
            logger.exception("Händelserna gick inte att spara på prospektet.")
    return valda


_TYPRUBRIK = {
    "platsannons": "Platsannons",
    "pressmeddelande": "Pressmeddelande",
    "nyhet": "Nyhet",
    "linkedin": "Inlägg på bolagets LinkedIn-sida",
}


def som_material(handelser: list[dict[str, Any]]) -> str:
    """Researchens rubrik: en rad per händelse med datum, typ, rubrik och källans adress."""
    if not handelser:
        return ""
    rader = [
        f"- {h.get('datum') or 'utan datum'} · {_TYPRUBRIK.get(h.get('typ'), h.get('typ'))}: "
        f"{h.get('rubrik')} (källa: {h.get('adress')})"
        for h in handelser
    ]
    return "## Händelser hos bolaget (källa per rad)\n" + "\n".join(rader)
