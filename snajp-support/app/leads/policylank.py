"""Policylänken hittas av sig själv (planen 2026-12-04, P1 Redo att skicka).

Sändspärrens regel 2 kräver en länk till kundens integritetspolicy i varje
mejl till en namngiven person. Buddy hade länken på sin sajt men fältet fanns
bara i adminens kundregister. Uppstarten letar därför upp länken på kundens
webbplats och fyller fältet när det är tomt; kunden ser och ändrar den under
Inställningar › Företaget.

Sökningen läser startsidan (länkar i sidfoten räknas: `html_till_text` samlar
länkarna även där texten rensas bort) och väljer den länk som bäst bär orden
integritet, privacy, personuppgift, gdpr eller dataskydd, helst på samma
domän. En cookiesida ensam duger inte. Utan träff prövas några vanliga
sökvägar, som måste svara 200 och nämna ordet i titel eller rubrik.

Hela sökningen ryms under Next-proxyns nio sekunder per försök: varje
hämtning har en kort timeout och klockan kontrolleras före varje ny.

Egen modul med flit: discovery.py och platshallare.py ändras samtidigt i ett
annat spår, och den här funktionen behöver bara kb_skanningens hämtare och
textplockare.
"""

from __future__ import annotations

import time
from collections.abc import Callable
from urllib.parse import urljoin, urlsplit, urlunsplit

from .. import kb_skanning
from ..kb_skanning import HamtningsFel, Hamtare, html_till_text, samma_doman

#: Orden en policylänk bär, i formen `_for_matchning` ger (gemener, åäö utan
#: prickar). Samma ord som kunskapsbasens skanning rankar som integritet.
POLICYORD = ("integritet", "privacy", "personuppgift", "gdpr", "dataskydd", "datenschutz")

#: Sökvägar som prövas när startsidan inte länkar till policyn.
GISSADE_SOKVAGAR = (
    "/integritetspolicy",
    "/integritetspolicy/",
    "/personuppgiftspolicy",
    "/privacy-policy",
    "/privacy",
    "/gdpr",
)

#: Varje hämtning får högst så här länge. Startsidan plus ett par gissningar
#: ryms då under proxyns gräns.
HAMTNING_TIMEOUT_S = 3.5


class SnabbHamtare(kb_skanning.PublikHamtare):
    """PublikHamtare (bara publika adresser, omdirigeringar kontrollerade steg
    för steg) med kort timeout: sökningen sker medan kunden väntar."""

    def __init__(self) -> None:
        super().__init__()
        self._klient = self._httpx.Client(
            timeout=self._httpx.Timeout(HAMTNING_TIMEOUT_S, connect=2.5),
            follow_redirects=False,
            headers={"user-agent": kb_skanning.USER_AGENT, "accept": "text/html,text/plain;q=0.9,*/*;q=0.1"},
        )


def _matchtext(text: str) -> str:
    return kb_skanning._for_matchning(text)


def _har_policyord(text: str) -> bool:
    mal = _matchtext(text)
    return any(ord_ in mal for ord_ in POLICYORD)


def _utan_fragment(url: str) -> str:
    delar = urlsplit(url)
    return urlunsplit((delar.scheme, delar.netloc, delar.path, delar.query, ""))


def poang(url: str, lanktext: str, webbplats: str) -> int | None:
    """Hur väl en länk pekar på integritetspolicyn, eller None om den inte gör det.

    Ordet i länktexten väger tyngst (en sajt kan ha "/sida-12" som policy),
    sökvägen därnäst, samma domän ger ett tillägg. En cookiesida utan något av
    orden räknas inte."""
    delar = urlsplit(url)
    if delar.scheme not in ("http", "https") or not delar.hostname:
        return None
    i_text = _har_policyord(lanktext)
    i_sokvag = _har_policyord(delar.path + " " + (delar.query or ""))
    if not (i_text or i_sokvag):
        return None
    tal = (4 if i_text else 0) + (2 if i_sokvag else 0)
    if samma_doman(url, webbplats):
        tal += 3
    if "policy" in _matchtext(lanktext + " " + delar.path):
        tal += 1
    return tal


def basta_lank(lankar: list[tuple[str, str]], webbplats: str) -> str | None:
    """Den länk som bäst pekar på policyn, utan fragment. Vid lika poäng
    vinner den första (sidfotens ordning)."""
    bast: tuple[int, str] | None = None
    for url, text in lankar:
        tal = poang(url, text, webbplats)
        if tal is not None and (bast is None or tal > bast[0]):
            bast = (tal, _utan_fragment(url))
    return bast[1] if bast else None


def hitta_policylank(
    webbplats: str,
    hamtare: Hamtare | None = None,
    *,
    deadline_s: float = 8.0,
    klocka: Callable[[], float] = time.monotonic,
) -> str | None:
    """Adressen till kundens integritetspolicy, eller None.

    Synkron (hämtaren är det): anropas med `asyncio.to_thread`. Kastar aldrig
    för nätverksfel; en sajt som inte svarar ger None."""
    slut = klocka() + deadline_s
    hamtare = hamtare or SnabbHamtare()
    try:
        start = hamtare.hamta(webbplats)
    except HamtningsFel:
        return None
    if start.status != 200:
        return None
    bas = start.url or webbplats
    sida = html_till_text(start.text, bas)
    hittad = basta_lank(sida.lankar, bas)
    if hittad:
        return hittad

    for sokvag in GISSADE_SOKVAGAR:
        if klocka() + HAMTNING_TIMEOUT_S > slut:
            return None
        url = urljoin(bas, sokvag)
        try:
            svar = hamtare.hamta(url)
        except HamtningsFel:
            continue
        if svar.status != 200 or "html" not in (svar.content_type or "html"):
            continue
        gissad = html_till_text(svar.text, svar.url or url)
        if _har_policyord(gissad.titel) or _har_policyord(gissad.h1):
            return _utan_fragment(svar.url or url)
    return None
