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
3. **Nyhetssökning**, bara när de två inte gav något, och AV som standard
   (`LEADS_HANDELSER_NYHETSSOK`, granskningen M2): en grundad sökning
   (`discovery.sok_bolagsnyheter`, med bara bolagsnamn och ort som indata, INV-DATA-007).
   En träff godtas bara när rubriken nämner bolagets hela namn som ord (granskningen M3),
   den har ett datum (S1) och adressen är en av sökningens egna källor (`groundingChunks`)
   som efter högst tre omdirigeringar svarar 2xx; det är slutadressen som sparas. Kostar en
   grundad sökning (listpris i storleksordningen 0,35 kr, inte uppmätt) och modellens tokens.
4. **LinkedIn-inlägg via Apify** (tillägg D, `sources/apify.py`), bara när inget av ovan
   gav något, och bakom en brytare som är av.

## Tak och cache (samma mönster som kredittaket i webbrevision.py)

* Svaret per källa och bolag cachas per kund i `leads_sidcache` (sidhämtningens tabell),
  med en egen nyckel per källa: 7 dagar för de fria källorna, 30 för Apify, ett dygn för
  ett fel. Utan sidhämtningens kontext (skript) finns ingen cache.
* En fråga per källa och bolag. De betalda källorna (nyhetssökningen, Apify) har EGNA
  tak, aldrig ScrapeGraphs (granskningen M1): de räknas i fasen `handelser` resp. `apify`
  i kontexten, som `sidhamtning.UTANFOR_SCRAPEGRAPH` håller utanför sidtaket och
  skärmbildens krediter. Taket per körning och per kund och dygn tas atomiskt i
  `leads_sidcache` (`storage.ta_sidcacheplats`), så att researchjobb som går samtidigt
  aldrig tar fler platser än taket. Räknaren per fas hamnar i körningens liggare, och
  sökningens tokens i researchkörningens agent_runs-post (leadsbudgeten).
* En källas grind (brytare, nyckel) prövas FÖRE cachen: en avslagen källa ger aldrig
  cachade händelser (granskningen S4).

## Av och på

Miljöns `LEADS_HANDELSER`: osatt är på, tom sträng är av. Nyhetssökningen dessutom bakom
`LEADS_HANDELSER_NYHETSSOK`: osatt eller tom är av, `1` är på. Testsviten sätter båda
tomma (tests/conftest.py), som de andra källorna med nät.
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
from urllib.parse import quote, urljoin, urlsplit

logger = logging.getLogger("snajp-support.leads.sources.handelser")

#: Typerna och källorna som får sparas. Leadpanelen (lib/crm/iris/handelser.ts) har samma.
TYPER = ("platsannons", "pressmeddelande", "nyhet", "linkedin")
KALLOR = ("jobtech", "mynewsdesk", "pressflode", "nyhetssokning", "apify")

#: Högst så här många händelser per bolag, nyast först.
MAX_PER_BOLAG = 5
#: Äldre än så här är ingen händelse att grunda en ingång i.
MAX_ALDER = timedelta(days=180)

#: Cachens livslängd per källa (leads_sidcache), och för ett fel.
LIVSLANGD = {
    "jobtech": timedelta(days=7),
    "mynewsdesk": timedelta(days=7),
    "pressflode": timedelta(days=7),
    "nyhetssokning": timedelta(days=7),
    "apify": timedelta(days=30),
}
FEL_LIVSLANGD = timedelta(days=1)

#: Fasen i körningens skrapkontext för den betalda nyhetssökningen (utanför ScrapeGraph).
FAS = "handelser"
#: Nyhetssökningens tak (granskningen M2): per körning och per kund och dygn.
NYHETSSOK_TAK_PER_KORNING = 20
NYHETSSOK_TAK_PER_DYGN = 60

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


#: Utfallskoderna per källa (prospects.handelser_utfall, migration 204). Driftens skäl
#: (avstangt, nyckel_saknas, kredit_slut, fel, raknare_fel) visas bara för plattformsadmin
#: (lib/crm/drift.ts); kunden ser bara tidpunkten och om något hittades.
UTFALL = ("traff", "inga", "hoppad", "ingen_sida", "tak", "avstangt", "nyckel_saknas", "kredit_slut", "fel", "raknare_fel")


class Kallfel(RuntimeError):
    """En källa som föll med ett känt skäl (en utfallskod, inte felets klass)."""

    def __init__(self, utfall: str, text: str = "") -> None:
        super().__init__(text or utfall)
        self.utfall = utfall if utfall in UTFALL else "fel"


def aktiv() -> bool:
    return os.environ.get("LEADS_HANDELSER") != ""


def nyhetssok_aktiv() -> bool:
    """Nyhetssökningen: av tills den mätts (granskningen M2). Bara `1` slår på den."""
    return os.environ.get("LEADS_HANDELSER_NYHETSSOK", "").strip() == "1"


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


def _ord(text: str | None) -> str:
    return " ".join(re.sub(r"[^a-z0-9åäöéü]+", " ", str(text or "").casefold()).split())


def _nämner(text: str, bolag: dict[str, Any]) -> bool:
    """Nämner texten bolaget? Hela namnet utan bolagsform (AB, HB, KB …) och som ord, med
    genitiv-s: "Nord AB" träffar "Nords nya kontor" men aldrig "Nordea" (granskningen M3)."""
    from ..tilltal import kortnamn

    namn = _ord(kortnamn(bolag.get("company_name")))
    if not namn:
        return False
    return re.search(rf"(?<![a-z0-9åäöéü]){re.escape(namn)}s?(?![a-z0-9åäöéü])", _ord(text)) is not None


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


#: Högst så här många omdirigeringar följs till en nyhets slutadress (M3).
MAX_HOPP = 3
_OMDIRIGERING = (301, 302, 303, 307, 308)


async def _slutadress(url: str) -> str | None:
    """Adressen efter högst MAX_HOPP omdirigeringar, eller None. Varje hopp går genom
    hämtvakten (inga interna adresser), och bara ett slutligt 2xx godtas; en sajt som
    vägrar HEAD (403, 405, 501) frågas med GET utan att kroppen läses. Kastar aldrig."""
    import httpx

    from ...tls import ssl_kontext
    from .. import hamtvakt

    adress = url
    try:
        async with httpx.AsyncClient(
            verify=ssl_kontext(), timeout=httpx.Timeout(5.0), follow_redirects=False,
            event_hooks=hamtvakt.krokar(),
        ) as http:
            for _hopp in range(MAX_HOPP + 1):
                delar = urlsplit(adress)
                if delar.scheme not in ("http", "https") or not delar.hostname:
                    return None
                svar = await http.head(adress)
                status, plats = svar.status_code, svar.headers.get("location")
                if status in (403, 405, 501):
                    async with http.stream("GET", adress) as svar:
                        status, plats = svar.status_code, svar.headers.get("location")
                if 200 <= status < 300:
                    return adress
                if status not in _OMDIRIGERING or not plats:
                    return None
                adress = urljoin(adress, plats)
    except Exception:  # noqa: BLE001 — ett prov som faller är ett nej
        return None
    return None


def _jamforbar(url: str) -> str:
    """Adressen utan schema, www., fragment och avslutande snedstreck, för jämförelse."""
    delar = urlsplit(url)
    vard = (delar.hostname or "").lower().removeprefix("www.")
    return f"{vard}{delar.path.rstrip('/')}" + (f"?{delar.query}" if delar.query else "")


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
            # Arbetsgivarens org.nr i svaret ska vara leadets när det står där (S2): en
            # annons från ett annat bolag (en bemanningsfirma) är inte leadets händelse.
            arbetsgivare = (hit.get("employer") or {}) if isinstance(hit.get("employer"), dict) else {}
            svarets = re.sub(r"\D", "", str(arbetsgivare.get("organization_number") or ""))
            if svarets and svarets != orgnr:
                continue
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
        # Källan heter efter flödet: Mynewsdesk bara när flödet är Mynewsdesks.
        vard = (urlsplit(self._mall.replace("%s", "x")).hostname or "").lower()
        if not (vard == "mynewsdesk.com" or vard.endswith(".mynewsdesk.com")):
            self.namn = "pressflode"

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
    #: Kostar en grundad sökning: egna tak, utanför ScrapeGraph (granskningen M1, M2).
    betald = True
    fas = FAS
    tak_per_korning = NYHETSSOK_TAK_PER_KORNING
    tak_per_dygn = NYHETSSOK_TAK_PER_DYGN

    async def grind(self, storage: Any, tenant_id: str) -> str | None:
        return None if nyhetssok_aktiv() else "avstangt"

    async def hamta(self, bolag: dict[str, Any]) -> list[Handelse]:
        import asyncio

        from .. import discovery

        svar = await discovery.sok_bolagsnyheter(str(bolag.get("company_name") or ""), bolag.get("ort"))
        if isinstance(svar, dict) and svar.get("fel"):
            raise Kallfel("fel", "sökningen kunde inte köra")
        traffar = (svar or {}).get("traffar") if isinstance(svar, dict) else None
        kallor = [k for k in ((svar or {}).get("kallor") if isinstance(svar, dict) else None) or [] if isinstance(k, str)]
        # Modellens påståenden prövas (M3, S1): datum, hela namnet som ord, och en adress
        # som är en av sökningens egna källor. Utan källor godtas ingenting.
        kandidater = []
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
            if h.datum and _farsk_nog(h.datum) and _nämner(h.rubrik, bolag) and h.adress.startswith(("http://", "https://")):
                kandidater.append(h)
        if not kandidater or not kallor:
            return []
        kallor = list(dict.fromkeys(kallor))[:10]
        slut = dict(zip(kallor, await asyncio.gather(*(_slutadress(k) for k in kallor))))
        godkanda = {_jamforbar(s) for s in slut.values() if s}
        ut = []
        for h in kandidater:
            adress = slut.get(h.adress) if h.adress in slut else await _slutadress(h.adress)
            if not adress or _jamforbar(adress) not in godkanda:
                continue
            h = Handelse(typ=h.typ, rubrik=h.rubrik, datum=h.datum, adress=adress, kalla=h.kalla)
            if giltig(h):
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


async def _plats(storage: Any, tenant_id: str, nyckel: str, tak: int) -> bool | None:
    """En plats under taket (atomiskt i lagret), eller False. None när räknaren inte gick
    att läsa: då frågas källan inte (en betald källa utan räknare är en källa utan tak)."""
    try:
        return bool(await storage.ta_sidcacheplats(tenant_id, nyckel, tak=tak))
    except Exception:  # noqa: BLE001
        logger.exception("Händelsernas räknare gick inte att läsa (%s).", nyckel)
        return None


async def _ta_platser(storage: Any, tenant_id: str, kalla: Any, kontext: Any) -> str | None:
    """Taket per kund och dygn, sedan per körning. None när källan får frågas, annars
    skälet ("tak" eller "raknare_fel"). Ingen plats tas när den andra vägras."""
    idag = datetime.now(timezone.utc).date().isoformat()
    dygn = f"{kalla.fas}-dygn#{idag}"
    fick = await _plats(storage, tenant_id, dygn, int(kalla.tak_per_dygn))
    if not fick:
        return "tak" if fick is False else "raknare_fel"
    korning = getattr(kontext, "korning", None)
    if korning:
        fick = await _plats(storage, tenant_id, f"{kalla.fas}-korning#{korning}", int(kalla.tak_per_korning))
        if not fick:
            try:
                await storage.slapp_sidcacheplats(tenant_id, dygn)
            except Exception:  # noqa: BLE001
                logger.exception("Dygnets plats gick inte att lämna tillbaka (%s).", kalla.namn)
            return "tak" if fick is False else "raknare_fel"
    return None


Utfall = dict[str, Any]


def _utfall(kalla: str, kod: str, *, antal: int = 0, cache: bool = False) -> Utfall:
    ut: Utfall = {"kalla": kalla, "utfall": kod}
    if antal:
        ut["antal"] = antal
    if cache:
        ut["cache"] = True
    return ut


async def _fran_kalla(
    storage: Any, tenant_id: str, kalla: Kalla, bolag: dict[str, Any]
) -> tuple[list[Handelse], Utfall]:
    """Källans händelser och utfallet (S5), ur cachen när den är färsk. Kastar aldrig: en
    källa som faller ger inga händelser och fäller inte researchen.

    Ordningen: källans grind (brytare, nyckel) före cachen, så att en avslagen källa aldrig
    ger cachade händelser (S4); sedan cachen; sist, för en betald källa, taken per kund och
    dygn och per körning, tagna atomiskt innan anropet går ut (M2, S3)."""
    from .. import sidhamtning

    grind = getattr(kalla, "grind", None)
    if grind is not None:
        skal = await grind(storage, tenant_id)
        if skal:
            return [], _utfall(kalla.namn, skal)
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
            if not rad.get("innehall"):
                kod = rad.get("fel") if rad.get("fel") in UTFALL else "fel"
                return [], _utfall(kalla.namn, kod, cache=True)
            ur = [h for h in _ur_cache(rad["innehall"]) if giltig(h)]
            return ur, _utfall(kalla.namn, "traff" if ur else "inga", antal=len(ur), cache=True)
    if getattr(kalla, "betald", False):
        skal = await _ta_platser(storage, tenant_id, kalla, kontext)
        if skal:
            # Inget cachas: bolaget frågas nästa gång taket tillåter.
            return [], _utfall(kalla.namn, skal)
        if kontext is not None:
            # Körningens liggare; utanför ScrapeGraphs tak (sidhamtning.UTANFOR_SCRAPEGRAPH).
            kontext.anrop[kalla.fas] = kontext.anrop.get(kalla.fas, 0) + 1
    fel: str | None = None
    try:
        hittade = [h for h in await kalla.hamta(bolag) if giltig(h)]
    except Exception as e:  # noqa: BLE001
        logger.info("Händelsekällan %s föll för ett bolag: %s", kalla.namn, type(e).__name__)
        hittade, fel = [], getattr(e, "utfall", None) or "fel"
    if lager is not None:
        try:
            await lager.put_sidcache(
                tenant_id, nyckel,
                innehall=None if fel else json.dumps([h.som_dict() for h in hittade], ensure_ascii=False),
                fel=fel,
            )
        except Exception:  # noqa: BLE001
            logger.exception("Händelsecachen gick inte att skriva (%s).", kalla.namn)
    if fel:
        return [], _utfall(kalla.namn, fel)
    return hittade, _utfall(kalla.namn, "traff" if hittade else "inga", antal=len(hittade))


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
    är av (då skrivs ingenting) eller inget hittades.

    Varje hämtning sparas (S5): listan skrivs över, också med en tom lista, så att en
    händelse äldre än 180 dagar inte står kvar, och `handelser_utfall` bär tidpunkten och
    utfallet per källa, även utan träff. `material` är researchens redan hämtade sajttext,
    där Apify-adaptern letar efter bolagets LinkedIn-länk."""
    if not aktiv() or not prospekt.get("id"):
        return []
    bolag = {f: prospekt.get(f) for f in ("company_name", "orgnr", "ort", "website")}
    if not bolag["company_name"]:
        return []
    from . import apify

    hittade: list[Handelse] = []
    utfall: list[Utfall] = []
    for kalla in (Platsannonser(), Pressmeddelanden()):
        funna, u = await _fran_kalla(storage, tenant_id, kalla, bolag)
        hittade += funna
        utfall.append(u)
    if _urval(hittade):
        utfall.append(_utfall(Nyhetssokning.namn, "hoppad"))
    else:
        funna, u = await _fran_kalla(storage, tenant_id, Nyhetssokning(), bolag)
        hittade += funna
        utfall.append(u)
    # Inlägg på bolagets egen LinkedIn-sida via Apify (tillägg D), sist och bara när
    # sajten länkar till sidan. Bakom kundens brytare, som är av (apify.saknas).
    if _urval(hittade):
        utfall.append(_utfall(apify.LinkedinInlagg.namn, "hoppad"))
    else:
        sida = apify.linkedin_sida(material, bolag)
        if sida:
            funna, u = await _fran_kalla(storage, tenant_id, apify.LinkedinInlagg(sida), bolag)
            hittade += funna
            utfall.append(u)
        else:
            utfall.append(_utfall(apify.LinkedinInlagg.namn, "ingen_sida"))
    valda = [h.som_dict() for h in _urval(hittade)]
    try:
        await storage.spara_bedomning(
            tenant_id, str(prospekt["id"]),
            bedomning={
                "handelser": valda,
                "handelser_utfall": {"hamtad_at": datetime.now(timezone.utc).isoformat(), "kallor": utfall},
            },
        )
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
