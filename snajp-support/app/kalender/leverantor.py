"""Gränssnittet mot en kalenderleverantör (planen 2026-12-04, del F steg 6).

Fem saker och inget mer: upptagen tid i ett intervall, skapa möte, läs möte,
flytta och ställ in, plus inloggningsflödets tre steg (adressen, bytet av kod
mot nycklar och förnyelsen) och återkallelsen.

## Vad gränssnittet aldrig lämnar ut

`upptagen` ger bara tidsintervall. Ingen implementation får be leverantören
om ämnen, deltagare eller text i användarens andra möten, och ingen får lämna
ut dem om leverantören ändå skickar dem. `las_handelse` gäller bara en händelse
Snajp själv skapat (`extern_id` på mötet), och ger tiden, om den är borttagen,
prospektets svar och länken.

## Felen

- `AvvisadNyckel`: leverantören säger att nycklarna inte gäller längre
  (`invalid_grant`, återkallad åtkomst, Googles sju dagar i testläge). Kopplingen
  får läget `behover_kopplas_om` (koppling.py).
- `Leverantorsfel`: allt annat som gick fel hos leverantören. Prövas igen.

Felens text bär aldrig ett nyckelvärde: implementationerna lägger in
leverantörens felkod, aldrig svarskroppen.
"""

from __future__ import annotations

import base64
import hashlib
from dataclasses import dataclass, field
from datetime import datetime
from typing import Protocol

from ..config import get_settings


class AvvisadNyckel(Exception):
    """Leverantören avvisade nycklarna. Användaren behöver koppla om."""


class Leverantorsfel(Exception):
    """Ett fel hos leverantören som kan gå över."""


class EjTillganglig(Exception):
    """Leverantören är inte påslagen i den här miljön."""


@dataclass(frozen=True)
class Nycklar:
    """Det leverantören lämnar efter bytet eller förnyelsen. Lämnar bara
    koden; lagras krypterat (koppling.py)."""

    atkomst: str = field(repr=False)
    fornyelse: str | None = field(default=None, repr=False)
    giltig_till: datetime | None = None
    behorigheter: tuple[str, ...] = ()
    konto_epost: str | None = None


@dataclass(frozen=True)
class Upptagen:
    start: datetime
    slut: datetime


@dataclass(frozen=True)
class Motesbeskrivning:
    """Mötet Snajp skapar i användarens kalender."""

    #: Stabilt id för mötet, så att ett omtag inte skapar två händelser.
    nyckel: str
    rubrik: str
    start: datetime
    slut: datetime
    tidszon: str
    deltagare_epost: str
    deltagare_namn: str | None
    beskrivning: str
    #: teams, meet, telefon, besok, lank eller oklar (lead_moten.form).
    form: str
    plats: str | None = None


@dataclass(frozen=True)
class Handelse:
    """En händelse Snajp skapat, som leverantören beskriver den nu."""

    extern_id: str
    start: datetime | None = None
    slut: datetime | None = None
    borttagen: bool = False
    #: Prospektets svar: accepterad, avbojd, preliminar eller vantar.
    deltagarsvar: str | None = None
    lank: str | None = None


class Leverantor(Protocol):
    namn: str
    behorigheter: tuple[str, ...]

    def auktoriseringsadress(self, *, tillstand: str, kodutmaning: str, omdirigering: str) -> str: ...

    async def byt_kod(self, *, kod: str, verifierare: str, omdirigering: str) -> Nycklar: ...

    async def fornya(self, fornyelse: str) -> Nycklar: ...

    async def aterkalla(self, nyckel: str) -> bool:
        """True när leverantören tog emot återkallelsen. Microsoft har ingen
        återkallelse per nyckel och svarar False."""
        ...

    async def upptagen(self, atkomst: str, fran: datetime, till: datetime) -> list[Upptagen]: ...

    async def skapa_handelse(self, atkomst: str, mote: Motesbeskrivning) -> Handelse: ...

    async def las_handelse(self, atkomst: str, extern_id: str) -> Handelse | None: ...

    async def flytta_handelse(self, atkomst: str, extern_id: str, start: datetime, slut: datetime, tidszon: str) -> Handelse: ...

    async def stall_in_handelse(self, atkomst: str, extern_id: str) -> None: ...


NAMN = ("microsoft", "google", "pahittad")

#: Hur leverantören visas i ytan och i notisen.
VISNINGSNAMN = {"microsoft": "Microsoft 365", "google": "Google Kalender", "pahittad": "Exempelkalender"}


def kodutmaning(verifierare: str) -> str:
    """PKCE S256: base64url(sha256(verifierare)) utan utfyllnad (RFC 7636)."""
    return base64.urlsafe_b64encode(hashlib.sha256(verifierare.encode("ascii")).digest()).rstrip(b"=").decode("ascii")


def pahittad_tillaten() -> bool:
    """Den påhittade leverantören gäller bara där ingen riktig kunddata finns."""
    settings = get_settings()
    pa = str(settings.kalender_pahittad or "").strip().lower() in ("1", "true", "ja", "on")
    return pa and not settings.har_riktig_kunddata()


def tillgangliga() -> list[str]:
    """Leverantörerna som är påslagna i miljön: klientens id och hemlighet
    satta i backenden (DEPLOY.md § Kalenderkopplingen)."""
    settings = get_settings()
    ut = []
    if settings.kalender_microsoft_klient_id and settings.kalender_microsoft_klienthemlighet:
        ut.append("microsoft")
    if settings.kalender_google_klient_id and settings.kalender_google_klienthemlighet:
        ut.append("google")
    if pahittad_tillaten():
        ut.append("pahittad")
    return ut


def omdirigering(namn: str) -> str:
    """Återanropets adress i webben. Samma värde i adressen och i bytet."""
    bas = (get_settings().publik_bas_url or "").strip().rstrip("/")
    if not bas:
        raise EjTillganglig("PUBLIK_BAS_URL saknas: återanropets adress går inte att bygga.")
    return f"{bas}/api/kalender/aterkomst/{namn}"


#: Ett genomförande per namn. Tester byter ut posten.
_instanser: dict[str, Leverantor] = {}


def hamta(namn: str) -> Leverantor:
    """Leverantören med namnet, om den är påslagen i miljön."""
    if namn not in tillgangliga():
        raise EjTillganglig(f"Leverantören {namn!r} är inte påslagen i den här miljön.")
    if namn not in _instanser:
        if namn == "microsoft":
            from .microsoft import Microsoft

            _instanser[namn] = Microsoft()
        elif namn == "google":
            from .google import Google

            _instanser[namn] = Google()
        else:
            from .pahittad import Pahittad

            _instanser[namn] = Pahittad()
    return _instanser[namn]


def nollstall() -> None:
    """Glömmer instanserna. För tester."""
    _instanser.clear()
