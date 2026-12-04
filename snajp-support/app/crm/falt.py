"""Fälten i CRM:et efter svensk standard: en funktion per fält, en sanning.

Leads-koden normaliserar organisationsnummer på sex olika sätt som inte är
överens om sekelprefix och personnummer (docs/crm/underlag/snajp-01, avsnitt
5). CRM:et har en: `orgnr`. Den ger tio siffror utan bindestreck som nyckel,
formen NNNNNN-NNNN för visning, och säger om numret är en enskild firmas
personnummer.

Varje funktion tar vad källsystemet råkar skicka (sträng, tal, None) och ger
ett rent värde eller None. Ett värde som inte går att tolka höjer `FaltFel`
med en kod som API:t lämnar ut. Synken hoppar då över fältet, inte posten:
en kund med ett felskrivet telefonnummer ska fortfarande bli en kund.
"""

from __future__ import annotations

import re
from datetime import date, datetime, timedelta, timezone
from typing import Any
from urllib.parse import urlparse

from ..leads import orgnr as _orgnr
from ..leads.discovery import _PRIVATA_DOMÄNER
from ..leads.upptagna import nyckel as namnnyckel

__all__ = [
    "FaltFel",
    "bolagsform",
    "datum",
    "doman_ar_privat",
    "epost",
    "heltal",
    "momsnr",
    "momsnr_ur_orgnr",
    "namnnyckel",
    "orgnr",
    "postnr",
    "sni",
    "sni_visning",
    "telefon",
    "text",
    "webbplats",
]


class FaltFel(ValueError):
    """Ett värde som inte går att tolka. `kod` är maskinläsbar och stabil."""

    def __init__(self, kod: str, varde: object = None) -> None:
        super().__init__(kod)
        self.kod = kod
        self.varde = varde


#: Styrtecken som aldrig hör hemma i ett värde. Tabb och radslut står kvar.
_STYRTECKEN = re.compile(r"[\x00-\x08\x0e-\x1f\x7f]")


def rensa(varde: str) -> str:
    """Tecken som inte går att lagra eller skicka: NUL och andra styrtecken, och
    halva surrogatpar (en avklippt emoji i en export). Postgres tar inte emot NUL
    i text eller jsonb, och ett halvt surrogatpar går inte att koda som UTF-8.
    Utan det här fällde ett enda sådant tecken hela satsen (2026-11-30)."""
    ren = _STYRTECKEN.sub("", varde)
    try:
        ren.encode("utf-8")
    except UnicodeEncodeError:
        ren = ren.encode("utf-8", "ignore").decode("utf-8")
    return ren


def text(varde: object, *, max_langd: int = 500) -> str | None:
    if varde is None:
        return None
    if isinstance(varde, float):
        # 5560360793.0 ur en pandas-export är talet 5560360793, och NaN är en lucka.
        if varde != varde or varde in (float("inf"), float("-inf")):
            return None
        if varde.is_integer():
            varde = int(varde)
    ut = re.sub(r"\s+", " ", rensa(str(varde))).strip()
    return ut[:max_langd] or None


_DECIMALNOLLA = re.compile(r"^(\d+)[.,]0+$")
#: Bindestreck som inte är ASCII: hårt bindestreck, sifferstreck, tankstreck, minus.
_STRECK = "\u2010\u2011\u2012\u2013\u2014\u2212"


def _nummer(ra: str) -> str:
    """En kod som ett kalkylblad gjort till ett tal: `5560360793.0` är `5560360793`.
    Gäller organisationsnummer, postnummer, telefonnummer och SNI-koder, som
    aldrig har decimaler."""
    traff = _DECIMALNOLLA.match(ra)
    return traff.group(1) if traff else ra


# -- Organisationsnummer och momsnummer -------------------------------------

_MOMS_SE = re.compile(r"^SE(\d{10})01$")
_SEKEL = ("16", "18", "19", "20")


def orgnr(varde: object) -> tuple[str | None, str | None, bool]:
    """(visning, nyckel, enskild_firma).

    Godtar `556824-9022`, `5568249022`, `16556824-9022`, `SE556824902201` och
    en enskild firmas personnummer med eller utan sekel. Kontrollsiffran
    räknas med Luhn. Tredje siffran under 2 betyder personnummer: funktionen
    säger det, och anroparen avgör vad som sparas. CRM:et sparar det inte
    (`adaptrar.mappa`, beslutet 2026-11-23 om listimporten).
    """
    ra = text(varde, max_langd=40)
    if not ra:
        return None, None, False
    kompakt = re.sub(rf"[\s.\-{_STRECK}]", "", _nummer(ra)).upper()
    moms = _MOMS_SE.match(kompakt)
    # "SE5560360793": landet framför numret, utan momsnumrets 01 (fakturasystem skriver så).
    siffror = moms.group(1) if moms else (kompakt[2:] if re.fullmatch(r"SE\d{10}", kompakt) else kompakt)
    if not siffror.isdigit():
        raise FaltFel("orgnr_ogiltigt", ra)
    if len(siffror) == 12 and siffror[:2] in _SEKEL:
        siffror = siffror[2:]
    if len(siffror) != 10:
        raise FaltFel("orgnr_fel_langd", ra)
    if not _orgnr._luhn_stammer(siffror):
        raise FaltFel("orgnr_kontrollsiffra", ra)
    return f"{siffror[:6]}-{siffror[6:]}", siffror, int(siffror[2]) < 2


def momsnr_ur_orgnr(nyckel: str | None) -> str | None:
    """Svenskt momsregistreringsnummer: SE, organisationsnumret och 01."""
    return f"SE{nyckel}01" if nyckel else None


_MOMS_EU = re.compile(r"^[A-Z]{2}[A-Z0-9+*]{2,12}$")


def momsnr(varde: object) -> str | None:
    ra = text(varde, max_langd=40)
    if not ra:
        return None
    kompakt = re.sub(rf"[\s.\-{_STRECK}]", "", ra).upper()
    if kompakt.startswith("SE"):
        traff = _MOMS_SE.match(kompakt)
        if not traff or not _orgnr._luhn_stammer(traff.group(1)):
            raise FaltFel("momsnr_ogiltigt", ra)
        return kompakt
    if not _MOMS_EU.match(kompakt):
        raise FaltFel("momsnr_ogiltigt", ra)
    return kompakt


# -- Bolagsform och bransch --------------------------------------------------

#: SCB:s och Skatteverkets tvåsiffriga kod för juridisk form till den
#: förkortning svenska system visar (docs/crm/underlag/svensk-01, avsnitt 3.1).
#: Juridisk form går INTE att läsa ur organisationsnumret (SKV 709), så den
#: kommer alltid från källan.
_FORM_FOR_KOD = {
    "10": "EF", "21": "Enkelt bolag", "31": "HB", "41": "AB", "42": "AB", "43": "SE", "49": "AB",
    "51": "EK", "53": "BRF", "61": "Ideell förening", "62": "Samfällighet", "63": "Trossamfund",
    "71": "Stiftelse", "72": "Stiftelse", "81": "Stat", "82": "Kommun", "83": "Kommunalförbund",
    "84": "Region", "91": "Dödsbo", "93": "Sparbank", "96": "Utländskt bolag",
}
_FORM_FOR_NAMN = {
    "ab": "AB", "aktiebolag": "AB", "aktiebolag publ": "AB", "ab publ": "AB", "publikt aktiebolag": "AB",
    "privat aktiebolag": "AB", "bankaktiebolag": "AB", "forsakringsaktiebolag": "AB", "ovriga aktiebolag": "AB",
    "limited company": "AB", "limited liability company": "AB",
    "hb": "HB", "handelsbolag": "HB", "kb": "KB", "kommanditbolag": "KB",
    "ef": "EF", "enskild firma": "EF", "enskild naringsidkare": "EF", "enskild naringsverksamhet": "EF",
    "fysisk person": "EF", "sole proprietorship": "EF", "sole trader": "EF",
    "ek": "EK", "ek for": "EK", "ekonomisk forening": "EK",
    "brf": "BRF", "bostadsrattsforening": "BRF",
    "ideell forening": "Ideell förening", "stiftelse": "Stiftelse", "samfallighet": "Samfällighet",
    "kommun": "Kommun", "region": "Region", "filial": "Filial", "se": "SE", "europabolag": "SE",
    "enkelt bolag": "Enkelt bolag",
}
_TECKEN = str.maketrans("åäöé", "aaoe")


def bolagsform(varde: object) -> str | None:
    """Bolagsformen som svenska system skriver den: AB, HB, KB, EF, EK, BRF.

    Godtar namnet (`Aktiebolag`, `Enskild firma`), förkortningen och SCB:s
    tvåsiffriga kod (`49`). En form som inte känns igen sparas som den står:
    `GmbH` och `Ltd` är inga fel, bara inga svenska former.
    """
    ra = text(varde, max_langd=60)
    if not ra:
        return None
    if ra.isdigit():
        return _FORM_FOR_KOD.get(ra.zfill(2), ra)
    nyckel = re.sub(r"[^a-z0-9 ]+", " ", ra.casefold().translate(_TECKEN))
    return _FORM_FOR_NAMN.get(re.sub(r"\s+", " ", nyckel).strip(), ra)


#: Så många koder bär SCB:s företagsregister per bolag (Bransch1 till Bransch5).
MAX_SNI = 5


def sni(varde: object) -> str | None:
    """SNI-koder utan punkt, huvudnäringen först, åtskilda med komma.

    `62.010`, `62010` och `62 010` är samma kod. Flera koder godtas, åtskilda
    med komma, semikolon eller snedstreck, och högst fem sparas, som i SCB:s
    register. Två till fem siffror per kod: två är huvudgruppen, fem
    detaljgruppen. Vilken version koden hör till (SNI 2007 eller SNI 2025, som
    gäller sedan 8 december 2025) går inte att läsa ur koden och sägs inte här.
    """
    ra = text(varde, max_langd=200)
    if not ra:
        return None
    # Ett flyttal ur ett kalkylblad (`62010.0`) är koden 62010. Bara fem siffror
    # före punkten: `36.000` är koden 36000 skriven som SCB skriver den, och
    # nollorna där är kodens siffror, inte decimaler.
    ra = re.sub(r"^(\d{5})[.,]0+$", r"\1", ra)
    koder: list[str] = []
    for del_ in re.split(r"[,;/|]", ra):
        kod = re.sub(r"[\s.]", "", del_)
        if not kod:
            continue
        if not (kod.isdigit() and 2 <= len(kod) <= 5):
            raise FaltFel("sni_ogiltig", ra)
        if kod not in koder:
            koder.append(kod)
    return ",".join(koder[:MAX_SNI]) or None


def sni_visning(kod: str | None) -> str:
    """`62010` skrivs `62.010`, som i SCB:s egna exempel."""
    kod = (kod or "").strip()
    return f"{kod[:2]}.{kod[2:]}" if kod.isdigit() and len(kod) > 2 else kod


# -- Kontaktvägar ------------------------------------------------------------


#: Landskod och inrikes prefix per land, för nummer som källan skrivit utan landskod
#: (Anton 2026-12-04: integrationerna ska tolka data från andra system). Ett norskt
#: bolags "22 33 44 55" eller ett amerikanskt "(617) 555-0100" fälldes förut som
#: "saknar landskod" fast landet var känt. Prefixet (oftast 0) tas bort före landskoden.
_LANDSKOD: dict[str, tuple[str, str]] = {
    "NO": ("47", ""), "DK": ("45", ""), "IS": ("354", ""), "FI": ("358", "0"), "AX": ("358", "0"),
    "DE": ("49", "0"), "GB": ("44", "0"), "IE": ("353", "0"), "NL": ("31", "0"), "BE": ("32", "0"),
    "FR": ("33", "0"), "CH": ("41", "0"), "AT": ("43", "0"), "PL": ("48", ""), "EE": ("372", ""),
    "LV": ("371", ""), "LT": ("370", "8"), "ES": ("34", ""), "IT": ("39", ""), "US": ("1", "1"),
    "CA": ("1", "1"),
}


def telefon(varde: object, *, land: str = "SE") -> str | None:
    """E.164. `070-123 45 67` och `0046 70 123 45 67` blir `+46701234567`.

    Ett nummer utan landskod tolkas som svenskt när posten är svensk, annars
    lämnas det som det skrevs med ett plus framför bara om det redan fanns.
    """
    ra = text(varde, max_langd=40)
    if not ra:
        return None
    # "08-123 456 78 (vxl)" och "070 123 45 67 / 08 12 34 56": första numret gäller.
    # Ett snedstreck skiljer två nummer bara med blanksteg omkring eller när
    # nästa nummer börjar med + eller 0: "08/123 45 67" är riktnummer och nummer.
    forsta = re.split(r"[;,|]|\s/\s|/(?=\s*[+0])|\b(?:eller|or|och)\b", _nummer(ra))[0]
    # Anknytningen hör inte till numret: "08-678 55 00 ankn. 123" är 08-678 55 00.
    # Utan det här blev den ett längre nummer av giltig längd, alltså fel nummer.
    forsta = re.split(r"(?i)\b(?:ankn\w*|anknytning|ext\w*|x)\b\.?\s*\d+", forsta)[0]
    # Plustecknet före första siffran: "(+47) 22 …", "Tel: +47 …" och "tel:+47…" har landskoden.
    plus = re.match(r"^\D*\+", forsta) is not None
    siffror = re.sub(r"\D", "", forsta)
    if not siffror:
        raise FaltFel("telefon_ogiltig", ra)
    if plus:
        pass
    elif siffror.startswith("00"):
        siffror = siffror[2:]
    elif siffror.startswith("0") and land == "SE":
        siffror = "46" + siffror[1:]
    elif land == "SE" and siffror.startswith("46") and len(siffror) >= 10:
        pass
    elif land == "SE" and len(siffror) == 9 and siffror[0] == "7":
        # Excel har tappat mobilnumrets inledande nolla. Listimporten räddar
        # samma nummer (lib/leads/importvarden.ts), och samma fil ska ge samma
        # utfall i listan och i CRM:et.
        siffror = "46" + siffror
    elif land == "SE" and 7 <= len(siffror) <= 9:
        # Abonnentnummer utan riktnummer går inte att ringa: det sparas inte.
        raise FaltFel("telefon_saknar_riktnummer", ra)
    elif land in _LANDSKOD:
        kod, prefix = _LANDSKOD[land]
        if prefix and siffror.startswith(prefix) and len(siffror) > 7:
            siffror = siffror[len(prefix):]
        if kod == "1" and len(siffror) != 10:
            # Nordamerika: riktnummer och nummer är alltid tio siffror.
            raise FaltFel("telefon_ogiltig", ra)
        siffror = kod + siffror
    else:
        raise FaltFel("telefon_saknar_landskod", ra)
    # Svenska nummer skrivs ibland +46 (0)70: nollan efter landskoden ska bort.
    if siffror.startswith("460"):
        siffror = "46" + siffror[3:]
    if not 8 <= len(siffror) <= 15:
        raise FaltFel("telefon_ogiltig", ra)
    return "+" + siffror


_EPOST = re.compile(r"^[^@\s<>,;]+@[^@\s<>,;]+\.[a-z]{2,}$", re.I)


def epost(varde: object) -> str | None:
    ra = text(varde, max_langd=320)
    if not ra:
        return None
    # "Anna Berg <anna@bolaget.se>" förekommer i exporter.
    inom = re.search(r"<([^>]+)>", ra)
    adress = (inom.group(1) if inom else ra).strip().lower().removeprefix("mailto:")
    if not _EPOST.match(adress):
        # "info@bolaget.se; ekonomi@bolaget.se" och "Anna Berg anna@bolaget.se": den första
        # delen som är en adress gäller, som det första numret gäller för telefon.
        delar = (d.removeprefix("mailto:") for d in re.split(r"[;,/\s]+", adress))
        forsta = next((d for d in delar if _EPOST.match(d)), None)
        if not forsta:
            raise FaltFel("epost_ogiltig", ra)
        adress = forsta
    return adress


def webbplats(varde: object) -> tuple[str | None, str | None]:
    """(adress, domän). `www.bolaget.se/om-oss` ger domänen `bolaget.se`."""
    ra = text(varde, max_langd=500)
    if not ra:
        return None, None
    url = ra if "://" in ra else f"https://{ra}"
    try:
        vard = (urlparse(url).hostname or "").lower().removeprefix("www.")
    except ValueError:
        # "http://[bolaget.se" läser urlparse som en trasig IPv6-adress och kastar.
        # Förut gick det undantaget rakt genom mappa, och hela satsen föll.
        raise FaltFel("webbplats_ogiltig", ra) from None
    if "." not in vard or " " in vard:
        raise FaltFel("webbplats_ogiltig", ra)
    return url, vard


def doman_ar_privat(doman: str | None) -> bool:
    """gmail.com, telia.com och liknande säger ingenting om vilket bolag det är."""
    return bool(doman) and doman.lower() in _PRIVATA_DOMÄNER


def postnr(varde: object, *, land: str = "SE") -> str | None:
    ra = text(varde, max_langd=20)
    if not ra:
        return None
    if land != "SE":
        return ra.upper()
    siffror = re.sub(r"\D", "", _nummer(ra).upper().removeprefix("SE"))
    # Svenska postnummerområden är 10 till 98: 09 och 99 finns inte.
    if len(siffror) != 5 or not 10 <= int(siffror[:2]) <= 98:
        raise FaltFel("postnr_ogiltigt", ra)
    return f"{siffror[:3]} {siffror[3:]}"


# -- Tal och datum -----------------------------------------------------------


def heltal(varde: object, *, lagst: int | None = None, hogst: int | None = None) -> int | None:
    """`1 234`, `1,234.00`, `1.234,50` och 1234.0 blir 1234. Med `lagst` och
    `hogst` är ett tal utanför gränserna ett fel: kolumnen rymmer det inte, och
    ett telefonnummer i fältet för antal anställda fällde annars hela satsen."""
    tal = _heltal(varde)
    if tal is not None and ((lagst is not None and tal < lagst) or (hogst is not None and tal > hogst)):
        raise FaltFel("utanfor_intervall", text(varde, max_langd=40))
    return tal


def _heltal(varde: object) -> int | None:
    if varde is None or isinstance(varde, bool):
        return None
    if isinstance(varde, float):
        if varde != varde:
            return None
        if varde in (float("inf"), float("-inf")):
            raise FaltFel("tal_ogiltigt", "inf")
        # Avrundas som texten gör: 12,5 och 12.5 ska ge samma tal.
        return int(varde + 0.5) if varde >= 0 else -int(-varde + 0.5)
    if isinstance(varde, int):
        return varde
    ra = text(varde, max_langd=40)
    if not ra:
        return None
    # Det typografiska minustecknet (U+2212) är vad svensk talformatering ger.
    # "12 st" och "1 234 kr" är talet: enheten efter talet hör inte till det.
    kompakt = re.sub(r"\s|kr|sek|:-|st$", "", ra.replace("\u2212", "-"), flags=re.I)
    # Sista skiljetecknet följt av en eller två siffror är decimaler: avrunda, trunkera inte.
    decimaler = re.search(r"[.,](\d{1,2})$", kompakt)
    kompakt = re.sub(r"[.,]\d{1,2}$", "", kompakt)
    kompakt = re.sub(r"[.,]", "", kompakt)
    if not re.fullmatch(r"-?\d+", kompakt):
        raise FaltFel("tal_ogiltigt", ra)
    tal = int(kompakt)
    if decimaler and int(decimaler.group(1).ljust(2, "0")) >= 50:
        tal += -1 if kompakt.startswith("-") else 1
    return tal


#: Enheter i svenska bokslut och register: tusental och miljoner kronor.
_BELOPPSENHET = re.compile(r"(?i)\s*(tkr|kkr|ksek|tsek|mkr|mnkr|msek|mdkr|mdsek)\.?$")
_BELOPPSFAKTOR = {"tkr": 1_000, "kkr": 1_000, "ksek": 1_000, "tsek": 1_000, "mkr": 1_000_000, "mnkr": 1_000_000,
                  "msek": 1_000_000, "mdkr": 1_000_000_000, "mdsek": 1_000_000_000}


_STORSTA_BELOPP = 10**15
#: Högsta antalet anställda. Kolumnen är ett 32-bitars heltal, men gränsen är
#: satt efter vad som är rimligt: inget företag har tio miljoner anställda, och
#: ett telefonnummer eller organisationsnummer som hamnat i kolumnen har minst
#: nio siffror. Utan gränsen sparades `0701234567` tyst som 701 miljoner anställda.
STORSTA_ANTAL = 9_999_999


def decimaltal(varde: object) -> float | None:
    """`1 234,5`, `1,234.50` och 1234.5 blir 1234.5. Sista skiljetecknet följt av
    en eller två siffror är decimaler, som i `heltal`."""
    if varde is None or isinstance(varde, bool):
        return None
    if isinstance(varde, (int, float)):
        if varde != varde:
            return None
        try:
            tal = float(varde)
        except OverflowError:
            raise FaltFel("tal_ogiltigt", "för stort") from None
        if tal in (float("inf"), float("-inf")):
            raise FaltFel("tal_ogiltigt", "inf")
        return tal
    ra = text(varde, max_langd=40)
    if not ra:
        return None
    kompakt = re.sub(r"\s|kr|sek|:-", "", ra.replace("\u2212", "-"), flags=re.I)
    decimaler = re.search(r"[.,](\d{1,2})$", kompakt)
    hel = re.sub(r"[.,]", "", re.sub(r"[.,]\d{1,2}$", "", kompakt))
    if not re.fullmatch(r"-?\d+", hel):
        raise FaltFel("tal_ogiltigt", ra)
    return float(f"{hel}.{decimaler.group(1)}") if decimaler else float(hel)


def belopp(varde: object) -> int | None:
    """Kronor som heltal. `1 234 tkr` är 1 234 000 och `1,5 mkr` är 1 500 000:
    svenska bokslut och register skriver omsättningen i tusental."""
    if isinstance(varde, str):
        enhet = _BELOPPSENHET.search(varde.strip())
        if enhet:
            tal = decimaltal(varde.strip()[: enhet.start()])
            varde = None if tal is None else round(tal * _BELOPPSFAKTOR[enhet.group(1).lower()])
    # Kolumnen är bigint. En biljon kronor rymmer varje omsättning som finns.
    return heltal(varde, lagst=-_STORSTA_BELOPP, hogst=_STORSTA_BELOPP)


#: Månadernas namn och förkortningar, på svenska och engelska.
_MANADER: dict[str, int] = {}
for _nr, _namn in enumerate((
    ("jan", "januari", "january"), ("feb", "februari", "february"), ("mar", "mars", "march"), ("apr", "april"),
    ("maj", "may"), ("jun", "juni", "june"), ("jul", "juli", "july"), ("aug", "augusti", "august"),
    ("sep", "sept", "september"), ("okt", "oct", "oktober", "october"), ("nov", "november"), ("dec", "december"),
), start=1):
    _MANADER.update(dict.fromkeys(_namn, _nr))
#: `0000-00-00` och `00/00/0000`: databasens sätt att skriva inget datum.
_NOLLDATUM = re.compile(r"^0{1,4}[-/.]0{1,2}[-/.]0{1,4}(?:[t\s].*)?$", re.I)


_EXCEL_NOLL = date(1899, 12, 30)
#: Löpnummer 20 000 till 80 000 är 1954 till 2119, samma intervall som webbens
#: listimport läser. Under det ligger bland annat Stockholms postnummer, som
#: annars lästes som datum på 1930-talet. Ett tal mellan löpnumren och en
#: tidpunkt (1e8 sekunder är 1973) går inte att tolka som datum.
_EXCEL_FORST, _EXCEL_SIST, _EPOK_FORST = 20_000, 80_001, 100_000_000
_TIDIGASTE_AR, _SENASTE_AR = 1900, 2100
#: Till och med det här året är ett utskrivet datum systemets "inget datum".
_INGET_DATUM_AR = 1900


def _lokal_dag(tid: datetime) -> str:
    """Dagen för en tidpunkt. En tidpunkt i UTC räknas om till svensk tid: ett
    svenskt system som skriver midnatt som UTC ger `2025-12-31T23:00:00Z` för
    den 1 januari. En tidpunkt med en egen tidszon (`+02:00`, `-05:00`) har redan
    sagt vilken dag det var där den skrevs, och behåller den."""
    if tid.tzinfo is not None and tid.utcoffset() == timedelta(0):
        try:
            from zoneinfo import ZoneInfo

            tid = tid.astimezone(ZoneInfo("Europe/Stockholm"))
        except Exception:  # noqa: BLE001 - utan tidszonsdata gäller dagen som den står
            pass
    return tid.date().isoformat()


def _iso(ar: int, manad: int, dag: int) -> str | None:
    try:
        return date(ar, manad, dag).isoformat()
    except ValueError:
        return None


def _manadsslut(ar: int, manad: int) -> str | None:
    """En månad utan dag är månadens sista dag: ett avtal som löper ut i mars gäller månaden ut."""
    if not 1 <= manad <= 12:
        return None
    nasta = date(ar + (manad == 12), manad % 12 + 1, 1) if 1 <= ar < 9999 else None
    return (nasta - timedelta(days=1)).isoformat() if nasta else None


def _fyrsiffrigt(ar: int) -> int:
    """Ett tvåsiffrigt år: högst tjugo år framåt är detta sekel, annars det förra.
    `27` är 2027 (ett avtal som löper ut) och `98` är 1998 (kund sedan)."""
    return 2000 + ar if ar <= date.today().year % 100 + 20 else 1900 + ar


def _datum_ur_text(v: str, ordning: str) -> str | None:
    """Datumet ur en text i gemener, eller None. Samma skrivsätt som webbens
    listimport läser (`lib/leads/importvarden.ts: tolkaDatum`), så att samma fil
    ger samma datum på båda ställena."""
    m = re.fullmatch(r"(\d{4})[-/.](\d{1,2})[-/.](\d{1,2})(?:[t\s].*)?", v)
    if m:
        return _iso(int(m[1]), int(m[2]), int(m[3]))
    m = re.fullmatch(r"(\d{4})(\d{2})(\d{2})", v)
    if m:
        return _iso(int(m[1]), int(m[2]), int(m[3]))
    m = re.fullmatch(r"(\d{4})[-/](\d{1,2})", v)                       # 2027-03
    if m:
        return _manadsslut(int(m[1]), int(m[2]))
    m = re.fullmatch(r"(\d{1,2})[-/](\d{4})", v)                       # 3/2027
    if m:
        return _manadsslut(int(m[2]), int(m[1]))
    m = re.fullmatch(r"(\d{1,2})([-/.\s])(\d{1,2})[-/.\s](\d{4}|\d{2})(?:\s.*)?", v)
    if m:
        a, skilje, b, ar = int(m[1]), m[2], int(m[3]), m[4]
        if len(ar) == 2 and skilje == "-":
            # 24-01-31 kan vara ÅÅ-MM-DD (vanligt i Sverige) eller DD-MM-ÅÅ:
            # hellre ett fältfel än ett datum som kan vara sju år fel.
            return None
        y = _fyrsiffrigt(int(ar)) if len(ar) == 2 else int(ar)
        # Går datumet inte i den valda ordningen (månad 31) gäller den andra.
        return (_iso(y, b, a) or _iso(y, a, b)) if ordning == "dm" else (_iso(y, a, b) or _iso(y, b, a))
    m = re.fullmatch(r"(\d{1,2})[.\s-]+([a-zåäö]+)[.,\s-]+(\d{4}|\d{2})", v)      # 31 mars 2027, 31-Mar-27
    if m:
        y = _fyrsiffrigt(int(m[3])) if len(m[3]) == 2 else int(m[3])
        return _iso(y, _MANADER.get(m[2], 0), int(m[1]))
    m = re.fullmatch(r"([a-zåäö]+)\.?\s+(\d{1,2})(?:st|nd|rd|th)?,?\s+(\d{4})", v)   # March 31, 2027
    if m:
        return _iso(int(m[3]), _MANADER.get(m[1], 0), int(m[2]))
    m = re.fullmatch(r"([a-zåäö]+)\.?[\s-]+(\d{4})", v)                     # mars 2027
    if m:
        return _manadsslut(int(m[2]), _MANADER.get(m[1], 0))
    return None


def datumordning(varden: list[Any]) -> str:
    """Kolumnens datumordning: ett första tal över 12 betyder dag först (`dm`),
    ett andra tal över 12 månad först (`md`, amerikanskt). Säger inget värde
    något gäller dag först, som i svenska filer. Samma regel som webbens
    listimport (`importvarden.ts: datumordning`)."""
    for v in varden:
        m = re.match(r"\s*(\d{1,2})[-/.\s](\d{1,2})[-/.\s]\d{2,4}", v) if isinstance(v, str) else None
        if not m:
            continue
        if int(m[1]) > 12:
            return "dm"
        if int(m[2]) > 12:
            return "md"
    return "dm"


def datum(varde: object, *, ordning: str = "dm") -> str | None:
    """ISO 8601-datum. Godtar ISO med klockslag, svenska, europeiska och
    amerikanska skrivsätt (`ordning`), månadens namn, en månad utan dag, Excels
    löpnummer och epoktid. Ett datum till och med år 1900 är systemens sätt att
    säga inget datum (`1900-01-01`, `0001-01-01`) och blir tomt, inte ett fel."""
    if varde is None or isinstance(varde, bool):
        return None
    if isinstance(varde, datetime):
        return varde.date().isoformat()
    if isinstance(varde, date):
        return varde.isoformat()
    if isinstance(varde, float) and varde != varde:
        return None
    if isinstance(varde, (int, float)) or re.fullmatch(r"\d{5}(?:[.,]0+)?|\d{10,13}", str(varde).strip()):
        try:
            tal = float(str(varde).strip().replace(",", ".")) if isinstance(varde, str) else float(varde)
        except OverflowError:
            raise FaltFel("datum_ogiltigt", "för stort") from None
        # Gränserna prövas först: int() av ett oändligt tal kastar.
        attasiffrigt = _iso(int(tal) // 10000, int(tal) // 100 % 100, int(tal) % 100) if (
            1900_01_01 <= tal <= 2100_12_31 and tal == int(tal)) else None
        if attasiffrigt:
            # 20240131 som tal är datumet skrivet ÅÅÅÅMMDD, som texten "20240131".
            return attasiffrigt
        if _EXCEL_FORST <= tal < _EXCEL_SIST:
            # Excels löpnummer: dagar sedan 1899-12-30. En datumcell som lästs
            # som tal, eller sparats med formatet Allmänt, ser ut så (45322 är
            # 2024-01-31). Förut lästes talet som sekunder och blev 1970-01-01.
            dag = (_EXCEL_NOLL + timedelta(days=int(tal))).isoformat()
        elif tal < _EPOK_FORST:
            # För litet för att vara en tidpunkt: hellre ett fel än ett datum 1970.
            raise FaltFel("datum_ogiltigt", varde)
        else:
            try:
                dag = _lokal_dag(datetime.fromtimestamp(tal / 1000 if tal > 1e11 else tal, tz=timezone.utc))
            except (ValueError, OverflowError, OSError):
                # Oändligt, eller ett tal som inte ryms i en tidpunkt: förut ett serverfel.
                raise FaltFel("datum_ogiltigt", text(varde, max_langd=40)) from None
        if not _TIDIGASTE_AR <= int(dag[:4]) <= _SENASTE_AR:
            # Ett tal som blir ett orimligt år är inget datum: ett organisationsnummer
            # i datumkolumnen lästes annars som en dag år 2146. Ett utskrivet datum
            # (`9999-12-31`) sparas som det står.
            raise FaltFel("datum_ogiltigt", text(varde, max_langd=40))
        return dag
    ra = text(varde, max_langd=40)
    if not ra or _NOLLDATUM.match(ra):
        return None
    try:
        # Bara ÅÅÅÅ-MM-DD med eller utan klockslag: fromisoformat läser också
        # veckodatum (2024-W05-3), som webbens listimport inte gör.
        dag = (_lokal_dag(datetime.fromisoformat(ra.replace("Z", "+00:00").replace("z", "+00:00")))
               if re.match(r"\d{4}-\d{2}-\d{2}(?:[Tt\s]|$)", ra) else None)
    except ValueError:
        dag = None
    dag = dag or _datum_ur_text(ra.lower(), ordning)
    if dag is None:
        raise FaltFel("datum_ogiltigt", ra)
    return None if int(dag[:4]) <= _INGET_DATUM_AR else dag


def tidpunkt(varde: object) -> str | None:
    """ISO 8601 med tidszon, för källsystemets "senast ändrad"."""
    if varde is None or isinstance(varde, bool) or varde == "":
        return None
    try:
        if isinstance(varde, (int, float)) or re.fullmatch(r"\d{10,13}", str(varde).strip()):
            tal = float(varde)
            return datetime.fromtimestamp(tal / 1000 if tal > 1e11 else tal, tz=timezone.utc).isoformat()
        tid = datetime.fromisoformat(str(varde).strip().replace("Z", "+00:00"))
    except (ValueError, OverflowError, OSError):
        raise FaltFel("tidpunkt_ogiltig", varde) from None
    if tid.year <= _INGET_DATUM_AR:
        # `0001-01-01T00:00:00` är .NET-systemens (SuperOffice, Visma, Dynamics) sätt att
        # säga aldrig, som i `datum`. Förut sparades år 1 som källans ändringstid.
        return None
    return (tid if tid.tzinfo else tid.replace(tzinfo=timezone.utc)).isoformat()
