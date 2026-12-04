"""Kodens egen tolk av tidsuttryck (planen 2026-12-04, del E steg 4).

Modellen läser ut vad prospektets svar säger om tid. Koden tolkar samma
uttryck själv, och en tid godtas bara när de två tolkningarna stämmer
(`moten.prova_utlast_tid`). Tolken är därför medvetet smal: ett uttryck den
inte känner igen ger ingen tid, och då går frågan till en människa. Fel tid är
värre än ingen tid.

Uttrycken räknas från tiden då meddelandet kom in (`mottaget`), i arbetsytans
tidszon, inte från när det behandlas. Sommartiden sköts av `zoneinfo`: en
lokal tid byggs i zonen och blir rätt UTC-tid också dagen klockan ställs om.

Svenska och engelska:

  dagar     idag, imorgon/i morgon, i övermorgon, tomorrow, day after
            tomorrow, veckodagar (måndag, på fredag, nästa tisdag, next
            Wednesday), nästa vecka / next week, v. 50 / vecka 50 / week 50,
            datum (8 december, den 8:e dec, 8/12, December 8, 2026-12-08)
  klockslag kl 14, kl. 9.30, 14:30, 14.30, halv tre, kvart över två, kvart i
            tre, 3pm, 2:30 pm, at 10
  fönster   förmiddag och morning (9–12), eftermiddag och afternoon (13–17),
            lunch (12–13), intervall (mellan 09:30 och 12:00, 9–11, between
            10 and 12, from 10 to 11)

Ett klockslag ensamt (1–6) läses som eftermiddag: ingen föreslår ett möte
klockan tre på natten.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from datetime import date, datetime, time, timedelta
from zoneinfo import ZoneInfo

STANDARDZON = "Europe/Stockholm"

#: Fönstren för delar av dagen (planen, steg 4).
DELAR = {
    "formiddag": (time(9, 0), time(12, 0)),
    "eftermiddag": (time(13, 0), time(17, 0)),
    "lunch": (time(12, 0), time(13, 0)),
}

_VECKODAGAR = {
    "måndag": 0, "mandag": 0, "monday": 0, "tisdag": 1, "tuesday": 1, "onsdag": 2, "wednesday": 2,
    "torsdag": 3, "thursday": 3, "fredag": 4, "friday": 4, "lördag": 5, "lordag": 5, "saturday": 5,
    "söndag": 6, "sondag": 6, "sunday": 6,
}
_MANADER = {
    "jan": 1, "januari": 1, "january": 1, "feb": 2, "februari": 2, "february": 2, "mar": 3, "mars": 3,
    "march": 3, "apr": 4, "april": 4, "maj": 5, "may": 5, "jun": 6, "juni": 6, "june": 6, "jul": 7,
    "juli": 7, "july": 7, "aug": 8, "augusti": 8, "august": 8, "sep": 9, "sept": 9, "september": 9,
    "okt": 10, "oktober": 10, "oct": 10, "october": 10, "nov": 11, "november": 11, "dec": 12,
    "december": 12,
}
_TALORD = {
    "ett": 1, "en": 1, "one": 1, "två": 2, "two": 2, "tre": 3, "three": 3, "fyra": 4, "four": 4,
    "fem": 5, "five": 5, "sex": 6, "six": 6, "sju": 7, "seven": 7, "åtta": 8, "eight": 8, "nio": 9,
    "nine": 9, "tio": 10, "ten": 10, "elva": 11, "eleven": 11, "tolv": 12, "twelve": 12,
}

_TAL = "|".join(sorted(_TALORD, key=len, reverse=True))
_VD = "|".join(sorted(_VECKODAGAR, key=len, reverse=True))
_MAN = "|".join(sorted(_MANADER, key=len, reverse=True))
#: Ett klockslag i ett intervall: 9, 09:30, 9.30, 3pm, 2:30 pm.
_T = r"(?:[01]?\d|2[0-3])(?:[:.][0-5]\d)?(?:\s*(?:am|pm))?"


@dataclass(frozen=True)
class Tolkning:
    """En tid ur texten: start och slut i zonen, slaget och uttrycket."""

    start: datetime
    slut: datetime
    slag: str  # 'exakt' | 'fonster' | 'dag'
    uttryck: str


@dataclass
class _Dag:
    dag: date
    span: tuple[int, int]
    vecka: tuple[date, date] | None = None  # ett veckofönster utan veckodag
    #: En veckodag utan "nästa" som är dagens veckodag: dagen sätts till nästa
    #: vecka, och `tolka` flyttar den till i dag när tiden till största delen
    #: ligger kvar (`_i_dag_om_kvar`).
    samma_veckodag: bool = False


def _norm(text: str) -> str:
    return (text or "").replace("–", "-").replace("—", "-").replace("\xa0", " ")


def _timme_ur(text: str) -> time | None:
    """Ett klockslag ur '14', '9.30', '14:30', '3pm', '2:30 pm'."""
    m = re.fullmatch(r"\s*(\d{1,2})(?:[:.](\d{2}))?\s*(am|pm)?\s*", text, re.IGNORECASE)
    if not m:
        return None
    timme, minut = int(m.group(1)), int(m.group(2) or 0)
    ampm = (m.group(3) or "").lower()
    if ampm:
        if not 1 <= timme <= 12:
            return None
        timme = timme % 12 + (12 if ampm == "pm" else 0)
    if timme > 23 or minut > 59:
        return None
    return time(timme, minut)


def _eftermiddag(t: time, *, uttrycklig: bool) -> time:
    """Ett ensamt klockslag 1–6 utan am/pm och utan minuttal av typen 14:30
    läses som eftermiddag."""
    if not uttrycklig and 1 <= t.hour <= 6:
        return time(t.hour + 12, t.minute)
    return t


def _uttryckligt(text: str) -> bool:
    """Är klockslaget entydigt (24-timmars med två siffror, eller am/pm)?"""
    text = text.strip().lower()
    return bool(re.search(r"am|pm", text)) or bool(re.match(r"(?:0\d|1\d|2[0-3])", text))


def _ny_dag(bas: date, veckodag: int, *, nasta_vecka: bool) -> date:
    if nasta_vecka:
        mandag = bas - timedelta(days=bas.weekday()) + timedelta(days=7)
        return mandag + timedelta(days=veckodag)
    skillnad = (veckodag - bas.weekday()) % 7
    return bas + timedelta(days=skillnad or 7)


def _iso_vecka(bas: date, vecka: int) -> tuple[date, date] | None:
    for ar in (bas.isocalendar()[0], bas.isocalendar()[0] + 1):
        try:
            mandag = date.fromisocalendar(ar, vecka, 1)
        except ValueError:
            continue
        if mandag + timedelta(days=6) >= bas:
            return mandag, mandag + timedelta(days=4)
    return None


def _datum(bas: date, dag: int, manad: int, ar: int | None = None) -> date | None:
    for kandidat in ((ar,) if ar else (bas.year, bas.year + 1)):
        try:
            d = date(kandidat, manad, dag)
        except ValueError:
            continue
        if ar or d >= bas:
            return d
    return None


def _dagar(mening: str, bas: date) -> list[_Dag]:
    """Dagarna meningen nämner, i textordning."""
    hittade: list[_Dag] = []
    upptaget: list[tuple[int, int]] = []

    def ledigt(a: int, b: int) -> bool:
        return all(b <= x or a >= y for x, y in upptaget)

    def lagg(d: date | None, m: re.Match, vecka=None, samma: bool = False) -> None:
        if d is not None and ledigt(*m.span()):
            hittade.append(_Dag(d, m.span(), vecka, samma))
            upptaget.append(m.span())

    nasta_vecka = re.search(r"\b(?:nästa|kommande)\s+vecka\b|\bnext\s+week\b", mening, re.IGNORECASE)
    vecka_nr = re.search(r"\b(?:v\.?|vecka|week)\s*(\d{1,2})\b", mening, re.IGNORECASE)
    for m in re.finditer(r"\b(\d{4})-(\d{2})-(\d{2})\b", mening):
        lagg(_datum(bas, int(m.group(3)), int(m.group(2)), int(m.group(1))), m)
    for m in re.finditer(
        rf"\b(?:den\s+)?(\d{{1,2}})(?::?e|:?a|st|nd|rd|th)?\s+({_MAN})\b\.?(?:\s+(\d{{4}}))?", mening, re.IGNORECASE
    ):
        lagg(_datum(bas, int(m.group(1)), _MANADER[m.group(2).lower()], int(m.group(3)) if m.group(3) else None), m)
    for m in re.finditer(rf"\b({_MAN})\.?\s+(\d{{1,2}})(?:st|nd|rd|th)?\b(?!\s*[:.]\d)", mening, re.IGNORECASE):
        lagg(_datum(bas, int(m.group(2)), _MANADER[m.group(1).lower()]), m)
    for m in re.finditer(r"(?<![\d/])(\d{1,2})/(\d{1,2})(?![\d/])", mening):
        lagg(_datum(bas, int(m.group(1)), int(m.group(2))), m)
    for m in re.finditer(r"\b(?:i\s*övermorgon|övermorgon|(?:the\s+)?day\s+after\s+tomorrow)\b", mening, re.IGNORECASE):
        lagg(bas + timedelta(days=2), m)
    for m in re.finditer(r"\b(?:i\s*morgon|imorgon|tomorrow)\b", mening, re.IGNORECASE):
        lagg(bas + timedelta(days=1), m)
    for m in re.finditer(r"\b(?:i\s*dag|idag|today)\b", mening, re.IGNORECASE):
        lagg(bas, m)
    for m in re.finditer(rf"\b(?:(nästa|next|kommande)\s+)?(?:på\s+|on\s+)?({_VD})(?:en|s)?\b", mening, re.IGNORECASE):
        veckodag = _VECKODAGAR[m.group(2).lower()]
        if vecka_nr and (v := _iso_vecka(bas, int(vecka_nr.group(1)))):
            lagg(v[0] + timedelta(days=veckodag), m)
        else:
            nasta = bool(m.group(1) or nasta_vecka)
            lagg(_ny_dag(bas, veckodag, nasta_vecka=nasta), m, samma=not nasta and veckodag == bas.weekday())
    if not hittade:
        if vecka_nr and (v := _iso_vecka(bas, int(vecka_nr.group(1)))):
            hittade.append(_Dag(v[0], vecka_nr.span(), v))
        elif nasta_vecka:
            mandag = bas - timedelta(days=bas.weekday()) + timedelta(days=7)
            hittade.append(_Dag(mandag, nasta_vecka.span(), (mandag, mandag + timedelta(days=4))))
    return sorted(hittade, key=lambda d: d.span[0])


def _tider(mening: str) -> tuple[tuple[time, time, str] | None, list[tuple[time, str]], str | None]:
    """(intervall, klockslag, del av dagen) ur meningen."""
    rest = mening
    intervall = None
    m = re.search(
        rf"(?:\b(?:mellan|between|från|from)\s+)?(?:\bkl\.?\s*|\bklockan\s+)?({_T})\s*(?:-|\boch\b|\band\b|\btill\b|\bto\b)\s*(?:kl\.?\s*)?({_T})\b",
        rest,
        re.IGNORECASE,
    )
    if m and (m.group(0).lower().startswith(("mellan", "between", "från", "from", "kl")) or "-" in m.group(0)):
        a, b = _timme_ur(m.group(1)), _timme_ur(m.group(2))
        if a and b:
            a = _eftermiddag(a, uttrycklig=_uttryckligt(m.group(1)))
            b = _eftermiddag(b, uttrycklig=_uttryckligt(m.group(2)))
            if b > a:
                intervall = (a, b, m.group(0).strip())
                rest = rest[: m.start()] + " " * len(m.group(0)) + rest[m.end():]
    klockslag: list[tuple[time, str]] = []
    for m in re.finditer(rf"\bkvart\s+(över|i)\s+({_TAL}|\d{{1,2}})\b", rest, re.IGNORECASE):
        timme = _TALORD.get(m.group(2).lower()) or int(m.group(2))
        t = time(timme % 24, 15) if m.group(1).lower() == "över" else time((timme - 1) % 24, 45)
        klockslag.append((_eftermiddag(t, uttrycklig=False), m.group(0)))
        rest = rest[: m.start()] + " " * len(m.group(0)) + rest[m.end():]
    for m in re.finditer(rf"\bhalv\s+({_TAL}|\d{{1,2}})\b", rest, re.IGNORECASE):
        timme = _TALORD.get(m.group(1).lower()) or int(m.group(1))
        t = time((timme - 1) % 24, 30)
        klockslag.append((_eftermiddag(t, uttrycklig=False), m.group(0)))
        rest = rest[: m.start()] + " " * len(m.group(0)) + rest[m.end():]
    for m in re.finditer(
        rf"\b(?:kl\.?|klockan|at)\s*({_TAL}|\d{{1,2}}(?:[:.]\d{{2}})?(?:\s*(?:am|pm))?)\b", rest, re.IGNORECASE
    ):
        text = m.group(1)
        t = time(_TALORD[text.lower()], 0) if text.lower() in _TALORD else _timme_ur(text)
        if t:
            klockslag.append((_eftermiddag(t, uttrycklig=_uttryckligt(text)), m.group(0)))
            rest = rest[: m.start()] + " " * len(m.group(0)) + rest[m.end():]
    for m in re.finditer(r"\b(\d{1,2}(?::\d{2})?\s*(?:am|pm))\b", rest, re.IGNORECASE):
        if t := _timme_ur(m.group(1)):
            klockslag.append((t, m.group(0)))
            rest = rest[: m.start()] + " " * len(m.group(0)) + rest[m.end():]
    for m in re.finditer(r"(?<![\d/.:-])([01]?\d|2[0-3])[:.]([0-5]\d)(?![\d/.:-])", rest):
        t = time(int(m.group(1)), int(m.group(2)))
        klockslag.append((_eftermiddag(t, uttrycklig=_uttryckligt(m.group(0))), m.group(0)))
    del_av_dag = None
    if re.search(r"\b(?:förmiddag(?:en)?|on\s+the\s+morning|morning)\b", mening, re.IGNORECASE):
        del_av_dag = "formiddag"
    elif re.search(r"\b(?:eftermiddag(?:en)?|afternoon)\b", mening, re.IGNORECASE):
        del_av_dag = "eftermiddag"
    elif re.search(r"\b(?:lunch(?:en|tid|time)?)\b", mening, re.IGNORECASE):
        del_av_dag = "lunch"
    return intervall, sorted(klockslag, key=lambda k: mening.find(k[1])), del_av_dag


def _meningar(text: str) -> list[str]:
    # En punkt mellan siffror (9.30) delar inte meningen; inte heller en
    # förkortning som "kl." eller "v.".
    return [
        m.strip()
        for m in re.split(r"(?<!\bkl)(?<!\bv)(?<!\d)[.!?]+(?!\d)|\n+", _norm(text), flags=re.IGNORECASE)
        if m.strip()
    ]


def tolka(
    text: str,
    *,
    mottaget: datetime,
    tidszon: str = STANDARDZON,
    langd_minuter: int = 30,
) -> list[Tolkning]:
    """Alla tider texten nämner, i textordning, räknade från `mottaget` i
    `tidszon`. Ett klockslag utan dag gäller den senast nämnda dagen i
    meddelandet, annars i dag om det ligger efter `mottaget`. Tom lista när
    inget känns igen."""
    zon = ZoneInfo(tidszon)
    lokalt = mottaget.astimezone(zon)
    bas = lokalt.date()
    ut: list[Tolkning] = []
    senaste_dag: date | None = None
    for mening in _meningar(text):
        dagar = _dagar(mening, bas)
        intervall, klockslag, del_av_dag = _tider(mening)
        bara_idag = False
        if not dagar and (intervall or klockslag or del_av_dag):
            if senaste_dag is not None:
                dagar = [_Dag(senaste_dag, (0, 0))]
            else:
                dagar = [_Dag(bas, (0, 0))]
                bara_idag = True
        fore = len(ut)
        for dag in dagar:
            senaste_dag = dag.dag
            borjan = len(ut)
            if dag.vecka and not (intervall or klockslag or del_av_dag):
                ut.append(Tolkning(
                    datetime.combine(dag.vecka[0], time(0), zon),
                    datetime.combine(dag.vecka[1] + timedelta(days=1), time(0), zon),
                    "fonster", mening[dag.span[0]:dag.span[1]].strip(),
                ))
                continue
            dagtext = mening[dag.span[0]:dag.span[1]].strip()
            if intervall:
                a, b, uttryck = intervall
                ut.append(Tolkning(
                    datetime.combine(dag.dag, a, zon), datetime.combine(dag.dag, b, zon), "fonster",
                    " ".join(x for x in (dagtext, uttryck) if x),
                ))
            elif klockslag:
                for t, uttryck in klockslag:
                    start = datetime.combine(dag.dag, t, zon)
                    ut.append(Tolkning(
                        start, start + timedelta(minutes=langd_minuter), "exakt",
                        " ".join(x for x in (dagtext, uttryck) if x),
                    ))
            elif del_av_dag:
                a, b = DELAR[del_av_dag]
                ut.append(Tolkning(
                    datetime.combine(dag.dag, a, zon), datetime.combine(dag.dag, b, zon), "fonster",
                    " ".join(x for x in (dagtext, del_av_dag) if x),
                ))
            else:
                ut.append(Tolkning(
                    datetime.combine(dag.dag, time(0), zon),
                    datetime.combine(dag.dag + timedelta(days=1), time(0), zon),
                    "dag", dagtext,
                ))
            if dag.samma_veckodag:
                # Dagens veckodag ("fredag" en fredag): i dag om tiden till
                # största delen ligger kvar, annars nästa vecka (rättelsen
                # efter mätningen 2026-12-04: "Friday afternoon" en fredag kl
                # 15.16 är nästa fredag, samma ord en fredag kl 10 är i dag).
                ut[borjan:] = [x if x.slag == "dag" else _i_dag_om_kvar(x, lokalt, zon) for x in ut[borjan:]]
        if bara_idag:
            # Ett klockslag utan dag som redan passerat i dag är tvetydigt:
            # ingen tid hellre än en gissning om vilken dag som menas.
            ut[fore:] = [t for t in ut[fore:] if t.start > lokalt]
    return ut


def _i_dag_om_kvar(t: Tolkning, lokalt: datetime, zon: ZoneInfo) -> Tolkning:
    """`t` ligger en vecka fram; samma tid i dag om den till största delen
    ligger kvar: en exakt tid som inte börjat, eller ett fönster där mer än
    hälften återstår."""
    dag = t.start.astimezone(zon).date() - timedelta(days=7)
    if dag != lokalt.date():
        return t
    start = datetime.combine(dag, t.start.astimezone(zon).time(), zon)
    slut = datetime.combine(dag, t.slut.astimezone(zon).time(), zon)
    if t.slag == "exakt":
        kvar = start > lokalt
    else:
        kvar = (slut - max(start, lokalt)) * 2 > (slut - start)
    return Tolkning(start, slut, t.slag, t.uttryck) if kvar else t


def tolka_ett(
    uttryck: str, *, mottaget: datetime, tidszon: str = STANDARDZON, langd_minuter: int = 30
) -> Tolkning | None:
    """Exakt en tid ur ett kort uttryck, eller None när det ger ingen eller flera."""
    tider = tolka(uttryck, mottaget=mottaget, tidszon=tidszon, langd_minuter=langd_minuter)
    return tider[0] if len(tider) == 1 else None
