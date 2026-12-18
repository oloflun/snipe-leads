"""Ämnesraden i Iris första mejl: skriven för just det bolaget, prövad i kod.

Sebbes granskning 2026-12-18 av ~50 utskick samma morgon (och ~40 från
2026-12-11): ämnesraden valdes ur en fast lista (`erbjudanden.valj_amne`,
Sebbe 2026-10-29) oberoende av mottagaren. Falafel Alshaam AB, grundat 2018,
fick "Kontakta bolaget medan nyheten fortfarande är färsk", en cykelbutik
"Vad kostar en timme av ert säljteams researchtid?", Carismar "Ett bolag
rekryterar eller expanderar" och ett tjugotal helt olika bolag samma rad,
"Effektivisering av prospektering". Raderna lovade något mejlet inte
innehöll, och listan stod i faktagrindens underlag, så ingen kontroll fällde
dem.

Sedan dess skriver modellen ämnesraden för varje bolag, och raden prövas här.
Ett fynd ger en omskrivning i kedjan; kvarstår det tvingar det granskning
(stilkontrollens fynd är alltid allvarliga). Sändvägen håller dessutom ett
köat förstamejl vars rad är ur den gamla listan (`scheduler`), så att inget
av de redan skrivna utkasten går ut som det står.

Reglerna (Sebbes beställning 2026-12-18):

- **utfasat_amne**: raden är en ur den gamla banken (`UTFASADE`) eller kundens
  egen lista, i du- eller ni-form. Listan är inte längre ett urval.
- **tidsord_i_amnet**: ett tidsord eller en händelse ("färsk", "nyheten",
  "just nu", "rekryterar", "expanderar", "växer", "redo att köpa") som inte
  står i själva mejlet. Står händelsen i mejlet ("inför återöppningen") har
  faktagrinden prövat den mot researchen, och då får ämnet bära den.
- **jargong_i_amnet**: våra interna ord ("prospektering", "pipeline",
  "leadlistor", "säljteam", "research") som mottagaren inte själv använder.
  Ett säljteam påstår dessutom något om dem som vi inte vet.
- **amne_utan_ankare**: inget ord i raden finns i mejlet. Raden ska säga
  något om just dem (vilka kunder, vad de gör, orten) och mejlet ska förklara
  det som raden lovar.
- **amne_form**: utropstecken, emoji, versalrad, "Re:"/"Fwd:", punkt sist,
  spamord ("gratis", "garanterat") eller över 60 tecken.

Bara standardbiblioteket, så att skript kan läsa modulen direkt.
"""

from __future__ import annotations

import re
import unicodedata
from collections.abc import Iterable
from dataclasses import dataclass

#: Visas helt i mobilens inkorg.
MAX_TECKEN = 60

#: Den fasta banken som gick ut till ~70 bolag 2026-12-11 och 2026-12-18,
#: i du-form (ni-formen prövas genom att båda normaliseras). Står kvar som
#: negativ referens: en ny rad får aldrig vara en av dessa.
UTFASADE: tuple[str, ...] = (
    "Effektivisering av prospektering",
    "Sluta leta efter kunder, låt dem hittas åt dig",
    "Från timmar av research till minuter",
    "Din säljare ska sälja, inte googla bolag",
    "Researchen är klar innan kaffet är slut",
    "Mer tid till samtal, mindre tid i Excel",
    "Den tråkiga delen av prospekteringen, automatiserad",
    "Rätt företag, rätt tidpunkt, varje morgon",
    "Bara bolag som matchar din idealkund",
    "Slipp leadlistor som inte leder någonvart",
    "Vilka bolag i din bransch växer just nu?",
    "Nya företagskunder som redan passar din profil",
    "Träffsäker prospektering, utan gissningar",
    "Vi märker när ett bolag är redo att köpa",
    "Nyanställd säljchef hos din målgrupp? Du vet det först",
    "Kontakta bolaget medan nyheten fortfarande är färsk",
    "Prospektering som styrs av vad som händer, inte av magkänsla",
    "Ett bolag rekryterar eller expanderar. Du får veta samma dag",
    "En full säljpipeline utan extra researchtjänster",
    "Fyll pipen utan att öka bemanningen",
    "Hur hittar du dina nästa 50 kunder?",
    "Så får ditt team jämnare flöde av nya leads",
    "Samma säljteam, fler kvalificerade samtal",
    "Hur lång tid tar det dig att hitta en ny kund?",
    "Vad kostar en timme av ditt säljteams researchtid?",
    "Hur vet du vilka bolag du borde ringa i dag?",
    "Skulle du vilja ha dina nästa leads färdiga i morgon bitti?",
    "Support 24/7 för dina kunder",
    "Svar till dina kunder, även klockan 03:00",
    "Halvera din supportkö utan att anställa",
    "Kunder som får svar direkt blir kvar längre",
    "Slipp upprepa samma svar 50 gånger om dagen",
    "Vad händer med frågorna som kommer efter kl. 17?",
    "En supportagent som kan din FAQ utantill",
    "Kortare svarstider, nöjdare kunder",
    "Så avlastar du supporten under säsongstopparna",
    "Din support, alltid på. Utan extra bemanning",
    "Färre tickets till teamet, snabbare svar till kunden",
)

#: Tidsord och händelser. Står ordets stam i mejlet får ämnet bära det (se
#: modulens text); annars är det ett påstående utan stöd.
_TIDSORD = re.compile(
    r"\b(färsk\w*|nyhet\w*|just\s+nu|nyligen|nyss|nystart\w*|nyöppna\w*|nyanställ\w*|"
    r"rekryter\w*|expander\w*|expansion\w*|växer|växande|tillväxt\w*|redo\s+att\s+köpa|"
    r"samma\s+dag|i\s+morgon\s+bitti|varje\s+morgon|i\s+dag|idag|nu\s+är\s+det\s+dags|"
    r"återöppn\w*|nyinvigd\w*|flytt\w*|nya\s+lokaler)\b",
    re.IGNORECASE,
)

#: Våra ord, inte mottagarens.
_JARGONG = re.compile(
    r"\b(prospekter\w*|pipeline\w*|pipen|säljpipe\w*|leadlist\w*|leads?|säljteam\w*|"
    r"research\w*|excel|idealkund\w*|tickets?|faq|supportkö\w*|kvalificerade\s+samtal|"
    r"effektiviser\w*|automatiser\w*)\b",
    re.IGNORECASE,
)

_SPAMORD = re.compile(
    r"\b(gratis|garanter\w*|sista\s+chansen|vunnit|erbjudande\s+som\s+går\s+ut|100\s*%|"
    r"klicka\s+här|missa\s+inte)\b",
    re.IGNORECASE,
)
_FALSK_TRAD = re.compile(r"^\s*(?:re|sv|fwd?|vb)\s*:", re.IGNORECASE)
_EMOJI = re.compile("[\U0001F300-\U0001FAFF☀-➿]")

#: Ord som inte förankrar något: de står i varje mejl.
_TOMORD = frozenset(
    """
    och att det som för med till av på i en ett er ert era ni du dig din ditt dina vi oss vår vårt våra
    har kan ska skulle kunde vill fler nya ny nytt mer mindre utan från hur vad vilka vilken när där här
    om så än inte alla varje bara även också eller men den denna dessa detta deras dem sin sitt sina
    kunder kund kunderna företag företagen företagskunder bolag bolagen tid tiden fler
    """.split()
)


@dataclass(frozen=True)
class Fynd:
    kod: str
    beskrivning: str


def _norm(text: str) -> str:
    """Jämförelseform: gemener, du-form till ni-form, bara bokstäver och siffror."""
    t = unicodedata.normalize("NFC", str(text or "")).casefold()
    for du, ni in (("dig", "er"), ("din", "er"), ("ditt", "ert"), ("dina", "era"), ("du", "ni")):
        t = re.sub(rf"\b{du}\b", ni, t)
    return " ".join(re.findall(r"[0-9a-zåäöéü]+", t))


_UTFASADE_NORM = frozenset(_norm(r) for r in UTFASADE)


def ar_utfasat(amne: str, egna: Iterable[str] = ()) -> bool:
    """Är raden en ur den gamla banken eller ur kundens egen lista?"""
    n = _norm(amne)
    if not n:
        return False
    return n in _UTFASADE_NORM or n in {_norm(r) for r in egna if r}


def _ordstammar(text: str) -> set[str]:
    """Innehållsord som stammar (fem första bokstäverna), för förankringen."""
    ord_ = re.findall(r"[a-zåäöéü]{4,}", str(text or "").casefold())
    return {o[:5] for o in ord_ if o not in _TOMORD}


def _stam_i(text: str, ord_: str) -> bool:
    stam = re.sub(r"\s+", " ", ord_.casefold())[:6]
    return bool(stam) and stam in str(text or "").casefold()


def fynd(amne: str, *, brodtext: str = "", egna: Iterable[str] = ()) -> list[Fynd]:
    """Fynden på en ämnesrad mot mejlets brödtext. Tom lista = raden duger.

    `egna` är kundens egen lista ur erbjudandevalet (`settings.erbjudanden.amnen`),
    som inte heller får väljas rakt av."""
    rad = " ".join(str(amne or "").split())
    ut: list[Fynd] = []
    if not rad:
        return [Fynd("amne_saknas", "ämnesraden saknas")]
    if ar_utfasat(rad, egna):
        ut.append(Fynd(
            "utfasat_amne",
            f"ämnesraden \"{rad}\" är en standardrad ur den gamla listan; skriv en rad för just dem, "
            "om vad de vinner, med en konkret detalj ur mejlet",
        ))
    tid = _TIDSORD.search(rad)
    if tid and not _stam_i(brodtext, tid.group(0)):
        ut.append(Fynd(
            "tidsord_i_amnet",
            f"ämnesraden påstår \"{tid.group(0)}\", men mejlet säger inget sådant om dem; "
            "lova bara det som står i mejlet",
        ))
    jargong = _JARGONG.search(rad)
    if jargong:
        ut.append(Fynd(
            "jargong_i_amnet",
            f"ämnesraden bär vårt eget ord \"{jargong.group(0)}\"; säg vad de vinner med deras ord "
            "(nya kunder, vilka sorters kunder, orten)",
        ))
    if brodtext and not (_ordstammar(rad) & _ordstammar(brodtext)):
        ut.append(Fynd(
            "amne_utan_ankare",
            f"ämnesraden \"{rad}\" har inget ord gemensamt med mejlet; den ska säga något om just dem "
            "som mejlet sedan förklarar",
        ))
    form = (
        "utropstecken" if "!" in rad
        else "emoji" if _EMOJI.search(rad)
        else "versaler" if sum(c.isupper() for c in rad) > max(3, len(rad) // 3)
        else "falsk tråd (Re:/Fwd:)" if _FALSK_TRAD.match(rad)
        else "punkt sist" if rad.endswith(".")
        # "relining och nya uppdrag i göteborg" (development 2026-12-18): en
        # rad i gemener ser slarvig ut, och ortnamnet tappade sin versal.
        else "gemen först" if rad[:1].isalpha() and rad[:1].islower()
        else f"över {MAX_TECKEN} tecken" if len(rad) > MAX_TECKEN
        else None
    )
    spam = _SPAMORD.search(rad)
    if form or spam:
        ut.append(Fynd("amne_form", f"ämnesraden har {form or 'spamordet ' + repr(spam.group(0))}: \"{rad}\""))
    return ut
