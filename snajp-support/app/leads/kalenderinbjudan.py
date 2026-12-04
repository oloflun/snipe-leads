"""Prospektets kalenderinbjudan (planen 2026-12-04, del E steg 11).

Ett prospekt som vill ses skickar ofta en inbjudan ur sin egen kalender i
stället för att skriva en tid. Inkorgen behåller kalenderdelen i mejlet
(`text/calendar`, i Outlook en del utan filnamn och i Gmail dessutom en
bifogad `invite.ics`), och den här modulen läser den.

Det finns inget kalenderbibliotek bland beroendena, och ett nytt beroende för
sex fält är inte värt det. Tolken läser bara det som behövs ur RFC 5545:
METHOD på kalendernivå och, i händelsen, UID, SEQUENCE, DTSTART, DTEND eller
DURATION (med TZID eller UTC), ORGANIZER, ATTENDEE och RRULE. Allt annat,
inklusive händelsens rubrik, plats och beskrivning, läses aldrig: filen är
prospektets och är opålitliga data. Koden i `moten.py` avgör sedan om tiden
godtas, med samma ramar som för en tid i texten.

Tidszonen: Gmail skriver tiden i UTC (`...Z`). Outlook skriver
`TZID=W. Europe Standard Time` med ett Windows-namn, och äldre Outlook ett
visningsnamn som "(UTC+01:00) Amsterdam, Berlin, Bern, Rome, Stockholm,
Vienna". Båda översätts till en IANA-zon, så att `zoneinfo` sköter
sommartiden. En okänd zon och en tid utan zon ("flytande") godtas inte: fel
tid är värre än ingen tid.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from datetime import date, datetime, timedelta, timezone
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

#: Större filer läses inte. En vanlig inbjudan är ett par kilobyte.
MAX_TECKEN = 64_000
#: Högst så många rader läses, och högst så många händelser.
MAX_RADER = 2_000
MAX_HANDELSER = 5

#: Windows tidszonsnamn (Outlook och Exchange) till IANA, efter CLDR:s
#: windowsZones. Bara de zoner Snajps kunder och deras prospekt rimligen har.
WINDOWS_ZONER: dict[str, str] = {
    "w. europe standard time": "Europe/Berlin",
    "central europe standard time": "Europe/Budapest",
    "central european standard time": "Europe/Warsaw",
    "romance standard time": "Europe/Paris",
    "gmt standard time": "Europe/London",
    "greenwich standard time": "Atlantic/Reykjavik",
    "fle standard time": "Europe/Helsinki",
    "e. europe standard time": "Europe/Chisinau",
    "gtb standard time": "Europe/Bucharest",
    "russian standard time": "Europe/Moscow",
    "turkey standard time": "Europe/Istanbul",
    "utc": "UTC",
    "coordinated universal time": "UTC",
    "eastern standard time": "America/New_York",
    "central standard time": "America/Chicago",
    "mountain standard time": "America/Denver",
    "pacific standard time": "America/Los_Angeles",
}

#: Städer i äldre Outlooks visningsnamn, i den ordning de prövas.
_STADER: tuple[tuple[str, str], ...] = (
    ("stockholm", "Europe/Stockholm"),
    ("oslo", "Europe/Oslo"),
    ("copenhagen", "Europe/Copenhagen"),
    ("helsinki", "Europe/Helsinki"),
    ("berlin", "Europe/Berlin"),
    ("amsterdam", "Europe/Amsterdam"),
    ("paris", "Europe/Paris"),
    ("brussels", "Europe/Brussels"),
    ("london", "Europe/London"),
    ("dublin", "Europe/Dublin"),
)

_DATUMTID = re.compile(r"^(\d{4})(\d{2})(\d{2})T(\d{2})(\d{2})(\d{2})(Z?)$")
_DATUM = re.compile(r"^(\d{4})(\d{2})(\d{2})$")
_LANGD = re.compile(r"^([+-])?P(?:(\d+)W)?(?:(\d+)D)?(?:T(?:(\d+)H)?(?:(\d+)M)?(?:(\d+)S)?)?$")
_EPOST = re.compile(r"^[^@\s<>\"]{1,64}@[^@\s<>\"]{1,253}$")


@dataclass(frozen=True)
class Inbjudan:
    """En händelse ur kalenderfilen. Tiderna är medvetna om zonen (UTC) eller
    None när filen inte gick att tolka säkert; `fel` säger då varför."""

    metod: str
    uid: str
    sekvens: int = 0
    start: datetime | None = None
    slut: datetime | None = None
    tidszon: str | None = None
    arrangor: str | None = None
    deltagare: tuple[str, ...] = field(default_factory=tuple)
    heldag: bool = False
    aterkommande: bool = False
    fel: str | None = None


def _vik_upp(text: str) -> list[str]:
    """RFC 5545 3.1: en rad som börjar med blanksteg eller tabb fortsätter
    raden före."""
    text = text.replace("\r\n", "\n").replace("\r", "\n")
    text = re.sub(r"\n[ \t]", "", text)
    return [r for r in text.split("\n") if r.strip()][:MAX_RADER]


def _dela_utanfor_citat(text: str, tecken: str, *, en_gang: bool = False) -> list[str]:
    delar: list[str] = []
    aktuell: list[str] = []
    citat = False
    for i, t in enumerate(text):
        if t == '"':
            citat = not citat
        if t == tecken and not citat:
            delar.append("".join(aktuell))
            if en_gang:
                delar.append(text[i + 1:])
                return delar
            aktuell = []
            continue
        aktuell.append(t)
    delar.append("".join(aktuell))
    return delar


def _rad(rad: str) -> tuple[str, dict[str, str], str] | None:
    """`NAMN;PARAM=V;PARAM2="V2":värde` → (NAMN, {PARAM: V}, värde)."""
    huvud_och_varde = _dela_utanfor_citat(rad, ":", en_gang=True)
    if len(huvud_och_varde) != 2:
        return None
    huvud, varde = huvud_och_varde
    namn, *parametrar = _dela_utanfor_citat(huvud, ";")
    param: dict[str, str] = {}
    for p in parametrar:
        nyckel, _, v = p.partition("=")
        param[nyckel.strip().upper()] = v.strip().strip('"')
    return namn.strip().upper(), param, varde.strip()


def zon_for(tzid: str | None) -> ZoneInfo | None:
    """IANA-zonen för ett TZID ur filen, eller None när den är okänd."""
    namn = (tzid or "").strip().strip('"').lstrip("/")
    if not namn:
        return None
    if namn.casefold() in WINDOWS_ZONER:
        return ZoneInfo(WINDOWS_ZONER[namn.casefold()])
    if "/" in namn and ".." not in namn and len(namn) <= 64:
        try:
            return ZoneInfo(namn)
        except (ZoneInfoNotFoundError, ValueError):
            pass
    vikt = namn.casefold()
    for stad, iana in _STADER:
        if stad in vikt:
            return ZoneInfo(iana)
    return None


def _tid(varde: str, param: dict[str, str]) -> tuple[datetime | None, bool, str | None, str | None]:
    """(tiden i UTC, heldag, zonens namn, fel)."""
    if param.get("VALUE", "").upper() == "DATE" or _DATUM.match(varde):
        m = _DATUM.match(varde)
        if not m:
            return None, True, None, "ogiltig_tid"
        try:
            date(int(m[1]), int(m[2]), int(m[3]))
        except ValueError:
            return None, True, None, "ogiltig_tid"
        return None, True, None, None
    m = _DATUMTID.match(varde)
    if not m:
        return None, False, None, "ogiltig_tid"
    try:
        naiv = datetime(int(m[1]), int(m[2]), int(m[3]), int(m[4]), int(m[5]), int(m[6]))
    except ValueError:
        return None, False, None, "ogiltig_tid"
    if m[7] == "Z":
        return naiv.replace(tzinfo=timezone.utc), False, "UTC", None
    if "TZID" not in param:
        return None, False, None, "flytande_tid"
    zonen = zon_for(param["TZID"])
    if zonen is None:
        return None, False, None, "okand_tidszon"
    return naiv.replace(tzinfo=zonen).astimezone(timezone.utc), False, zonen.key, None


def _langd(varde: str) -> timedelta | None:
    m = _LANGD.match(varde.strip().upper())
    if not m or m[1] == "-":
        return None
    veckor, dagar, timmar, minuter, sekunder = (int(x or 0) for x in m.groups()[1:])
    return timedelta(weeks=veckor, days=dagar, hours=timmar, minutes=minuter, seconds=sekunder)


def _adress(varde: str) -> str | None:
    adress = re.sub(r"^mailto:", "", varde.strip(), flags=re.IGNORECASE).strip().casefold()
    return adress if _EPOST.match(adress) else None


def tolka(text: str | bytes | None) -> list[Inbjudan]:
    """Händelserna i en kalenderfil, högst fem. En fil som inte går att läsa
    ger en tom lista; en händelse som inte går att tolka säkert har `fel`."""
    if text is None:
        return []
    if isinstance(text, bytes):
        text = text.decode("utf-8", errors="replace")
    if len(text) > MAX_TECKEN or "BEGIN:VCALENDAR" not in text.upper():
        return []
    metod = ""
    stack: list[str] = []
    handelser: list[dict] = []
    aktuell: dict | None = None
    for rad in _vik_upp(text):
        delad = _rad(rad)
        if delad is None:
            continue
        namn, param, varde = delad
        if namn == "BEGIN":
            stack.append(varde.upper())
            if stack[-1] == "VEVENT" and stack[:-1] == ["VCALENDAR"]:
                if len(handelser) >= MAX_HANDELSER:
                    break
                aktuell = {"deltagare": []}
            continue
        if namn == "END":
            if stack and stack[-1] == varde.upper():
                stack.pop()
                if varde.upper() == "VEVENT" and aktuell is not None and stack == ["VCALENDAR"]:
                    handelser.append(aktuell)
                    aktuell = None
            continue
        if stack == ["VCALENDAR"] and namn == "METHOD":
            metod = varde.upper()[:20]
        elif stack == ["VCALENDAR", "VEVENT"] and aktuell is not None:
            if namn in ("DTSTART", "DTEND") and namn not in aktuell:
                aktuell[namn] = (varde, param)
            elif namn == "DURATION":
                aktuell["DURATION"] = varde
            elif namn == "UID":
                aktuell["UID"] = varde[:250]
            elif namn == "SEQUENCE":
                aktuell["SEQUENCE"] = int(varde) if varde.isdigit() and len(varde) < 6 else 0
            elif namn == "ORGANIZER":
                aktuell["ORGANIZER"] = _adress(varde)
            elif namn == "ATTENDEE":
                adress = _adress(varde)
                if adress and len(aktuell["deltagare"]) < 50:
                    aktuell["deltagare"].append(adress)
            elif namn in ("RRULE", "RDATE", "RECURRENCE-ID"):
                aktuell["aterkommande"] = True
    return [_handelse(h, metod) for h in handelser]


def _handelse(h: dict, metod: str) -> Inbjudan:
    bas = {
        "metod": metod or "PUBLISH", "uid": str(h.get("UID") or ""), "sekvens": int(h.get("SEQUENCE") or 0),
        "arrangor": h.get("ORGANIZER"), "deltagare": tuple(dict.fromkeys(h["deltagare"])),
        "aterkommande": bool(h.get("aterkommande")),
    }
    if not bas["uid"]:
        return Inbjudan(**bas, fel="uid_saknas")
    if "DTSTART" not in h:
        return Inbjudan(**bas, fel="tid_saknas")
    start, heldag, zonnamn, fel = _tid(*h["DTSTART"])
    if fel or heldag:
        return Inbjudan(**bas, heldag=heldag, fel=fel or "heldag")
    slut: datetime | None = None
    if "DTEND" in h:
        slut, heldag_slut, _zon, fel = _tid(*h["DTEND"])
        if fel or heldag_slut:
            return Inbjudan(**bas, fel=fel or "heldag")
    elif "DURATION" in h:
        langd = _langd(h["DURATION"])
        if langd is None:
            return Inbjudan(**bas, fel="ogiltig_tid")
        slut = start + langd
    else:
        return Inbjudan(**bas, fel="slut_saknas")
    if slut is None or slut <= start:
        return Inbjudan(**bas, fel="ogiltig_tid")
    return Inbjudan(**bas, start=start, slut=slut, tidszon=zonnamn)


def ur_bilagor(bilagor: list[dict] | None) -> list[Inbjudan]:
    """Inbjudningarna i mejlets sparade bilagor (inkorgen sparar kalenderdelen
    som en bilaga, se email_pipeline/connectors/imap.py). Samma händelse som
    både del och bifogad fil räknas en gång."""
    import base64

    sett: set[tuple[str, int, str]] = set()
    ut: list[Inbjudan] = []
    for b in bilagor or []:
        typ = str(b.get("content_type") or "").lower()
        namn = str(b.get("filename") or "").lower()
        if typ not in ("text/calendar", "application/ics") and not namn.endswith(".ics"):
            continue
        data_url = str(b.get("data_url") or "")
        _huvud, _, kodat = data_url.partition(";base64,")
        if not kodat:
            continue
        try:
            text = base64.b64decode(kodat, validate=False)
        except (ValueError, TypeError):
            continue
        for inbjudan in tolka(text):
            nyckel = (inbjudan.uid, inbjudan.sekvens, inbjudan.metod)
            if nyckel not in sett:
                sett.add(nyckel)
                ut.append(inbjudan)
    return ut
