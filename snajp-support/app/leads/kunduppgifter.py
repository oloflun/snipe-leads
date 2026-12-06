"""Vad som får stå i kundens uppgifter i utskicken (P1 Redo att skicka).

Företagsnamnet, org.nr, postadressen och policylänken skrivs ordagrant i foten
under varje leadsmejl (utskicksfot.bygg_fot). Det som sparas här går alltså ut
till mottagare, och ska vara just en uppgift av sitt slag: ett namn, ett
nummer, en adress, en länk. Granskningen 2026-12-05 sparade radbrytningar, en
hel påhittad sidfot i adressfältet och `https://.se` som policylänk.

Ren kod utan lagring och utan nätanrop, delad av kundens väg
(api/beredskap.py) och plattformsadminens (api/admin_kunddata.py), så att de
två vägarna inte kan döma olika.
"""

from __future__ import annotations

import ipaddress
import re
import unicodedata
from urllib.parse import urlsplit


class Faltfel(ValueError):
    """Ett värde som inte går att spara, med fältets namn och texten på båda
    språken. Vägen svarar 422 med fältnamnet som kod, så att formuläret sätter
    felet vid rätt fält."""

    def __init__(self, falt: str, sv: str, en: str) -> None:
        super().__init__(sv)
        self.falt = falt
        self.sv = sv
        self.en = en


#: Rad- och styckesavgränsare som inte är styrtecken (kategori Zl och Zp) men
#: bryter raden lika väl som en radbrytning.
_RADBRYTARE = chr(0x2028) + chr(0x2029)


def har_styrtecken(text: str) -> bool:
    """NUL, tab, radbrytning och övriga styrtecken (Unicode-kategori Cc), och
    rad- och styckesavgränsarna. Inget av dem hör hemma i en rad i en fot."""
    return any(unicodedata.category(t) == "Cc" or t in _RADBRYTARE for t in text)


_STYRTECKEN = {
    "foretagsnamn": (
        "Företagsnamnet ska stå på en rad, utan radbrytningar och tabbar.",
        "The company name must be on one line, without line breaks or tabs.",
    ),
    "orgnr": (
        "Organisationsnumret ska ha tio siffror, till exempel 556677-8899.",
        "The organisation number has ten digits, for example 556677-8899.",
    ),
    "foretagsadress": (
        "Postadressen ska stå på en rad, till exempel Gatan 1, 123 45 Orten.",
        "The postal address must be on one line, for example Street 1, 123 45 Town.",
    ),
    "policy_url": (
        "Policylänken ska vara en webbadress, till exempel https://bolaget.se/integritetspolicy.",
        "The policy link must be a web address, for example https://company.com/privacy.",
    ),
}


def utan_styrtecken(falt: str, text: str) -> str:
    """Texten oförändrad, eller Faltfel när den bär ett styrtecken."""
    if har_styrtecken(text):
        raise Faltfel(falt, *_STYRTECKEN[falt])
    return text


# -- Postadressen -------------------------------------------------------------------

_LANK_I_ADRESS = re.compile(r"https?:|://|www\.|mailto:", re.IGNORECASE)


def postadress_ur(text: str) -> str:
    """En postadress på en rad, eller Faltfel. Tom sträng nollställer.

    En adress, inte en sidfot: ingen länk, och inte bara streck (foten börjar
    med "--", och ett fält som bara är streck ritar en extra avgränsare)."""
    utan_styrtecken("foretagsadress", text)
    adress = text.strip()
    if not adress:
        return ""
    if _LANK_I_ADRESS.search(adress):
        raise Faltfel(
            "foretagsadress",
            "Postadressen ska vara en adress, inte en länk. Policylänken har ett eget fält.",
            "The postal address must be an address, not a link. The policy link has its own field.",
        )
    if not any(t.isalnum() for t in adress):
        raise Faltfel(
            "foretagsadress",
            "Skriv en postadress, till exempel Gatan 1, 123 45 Orten.",
            "Enter a postal address, for example Street 1, 123 45 Town.",
        )
    return adress


# -- Policylänken -------------------------------------------------------------------

_POLICYFEL = (
    "Policylänken ska vara en webbadress, till exempel https://bolaget.se/integritetspolicy.",
    "The policy link must be a web address, for example https://company.com/privacy.",
)

#: Tecken som aldrig hör hemma i en länk som skrivs i ett mejl: mellanrum,
#: vinkelparenteser och citattecken (de bryter länken i mejlets HTML-del).
_OTILLATNA_I_LANK = re.compile(r"[\s<>\"'`\\]")
_SCHEMA = re.compile(r"^([a-z][a-z0-9+.\-]*):", re.IGNORECASE)
_ETIKETT = re.compile(r"^[^\W_](?:[^\W_]|-)*$")


def _policyfel() -> Faltfel:
    return Faltfel("policy_url", *_POLICYFEL)


def _vard_duger(vard: str) -> bool:
    """Ett domännamn med minst två delar och en toppdomän av bokstäver. Aldrig
    en IP-adress: en policy ligger på bolagets webbplats, och en IP-adress i
    foten går lika gärna till en intern tjänst som till en policy."""
    try:
        ipaddress.ip_address(vard.strip("[]"))
        return False
    except ValueError:
        pass
    delar = vard.split(".")
    if len(delar) < 2:
        return False
    for del_ in delar:
        if not del_ or len(del_) > 63 or del_.endswith("-") or not _ETIKETT.match(del_):
            return False
    topp = delar[-1]
    return len(topp) >= 2 and (topp.isalpha() or topp.lower().startswith("xn--"))


def policy_url_ur(text: str) -> str:
    """En webbadress med http eller https och ett domännamn, eller Faltfel.
    Tom sträng nollställer. Utan schema läggs https:// till: kunden klistrar
    ofta in "bolaget.se/policy"."""
    utan_styrtecken("policy_url", text)
    ra = text.strip()
    if not ra:
        return ""
    if _OTILLATNA_I_LANK.search(ra) or "mailto:" in ra.lower():
        raise _policyfel()
    if ra.lower().startswith(("http://", "https://")):
        schema, _, rest = ra.partition("://")
        ra = f"{schema.lower()}://{rest}"
    elif "://" in ra or ra.startswith("//") or (_SCHEMA.match(ra) and not _ser_ut_som_vard_med_port(ra)):
        # Ett annat schema (ftp:, javascript:) eller en adress utan schema alls.
        raise _policyfel()
    else:
        ra = "https://" + ra
    try:
        delar = urlsplit(ra)
        vard = delar.hostname or ""
        delar.port  # noqa: B018 — kastar ValueError för en port som inte är ett tal
    except ValueError:
        raise _policyfel() from None
    if "@" in delar.netloc or not _vard_duger(vard):
        raise _policyfel()
    return ra


def _ser_ut_som_vard_med_port(text: str) -> bool:
    """`bolaget.se:8443/policy` är en värd med port, inte ett schema."""
    return bool(re.match(r"^[^/:]+\.[^/:]+:\d+(?:/|$)", text))
