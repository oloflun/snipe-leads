"""Policylänken hittas av sig själv (planen 2026-12-04, P1 Redo att skicka).

Sändspärrens regel 2 kräver en länk till kundens integritetspolicy i varje
mejl till en namngiven person. Buddy hade länken på sin sajt men fältet fanns
bara i adminens kundregister. Uppstarten letar därför upp länken på kundens
webbplats och fyller fältet när det är tomt; kunden ser och ändrar den under
Inställningar › Företaget.

## Så väljs länken (skärpt efter granskningen 2026-12-05)

Första versionen tog den länk på startsidan som bäst bar ett policyord, utan
att öppna den. Det gav fel länk i kundens mejl: reCAPTCHA-raden ("the Google
Privacy Policy") gav Googles policy, sidfotens "Drivs av Shopify" gav
Shopifys, och en byrås tjänstesida "GDPR-rådgivning" vann över den egna
policyn. Länken står sedan i foten som "Så behandlar <kund> personuppgifter",
så en fel länk är ett fel påstående till mottagaren.

Nu gäller, i den här ordningen:

1. Länkar på kundens EGEN domän som bär ett policyord i text eller sökväg.
2. Några vanliga sökvägar på den egna domänen.
3. Sist en länk till en annan värd (en policytjänst), aldrig en känd
   plattform (`PLATTFORMAR`): deras policy är deras egen.

Varje kandidat HÄMTAS, och sidan måste själv heta något med ett policyord i
titel eller rubrik (`ar_policysida`). "GDPR" och "sekretess" räcker bara som
hel rubrik: "GDPR-rådgivning" är en tjänst och "sekretessavtal" ett avtal.
Hellre ingen träff än fel länk: kunden fyller då i fältet själv, och
beredskapen säger var.

Hela sökningen ryms under Next-proxyns nio sekunder per försök: hämtaren
(`SnabbHamtare`) bär sökningens sluttid, startar ingen hämtning efter den och
avbryter ett svar som droppar in.

Egen modul med flit: discovery.py och platshallare.py ändras samtidigt i ett
annat spår, och den här funktionen behöver bara kb_skanningens hämtare och
textplockare.
"""

from __future__ import annotations

import re
import threading
import time
from collections.abc import Callable
from typing import Any
from urllib.parse import urljoin, urlsplit, urlunsplit

from .. import kb_skanning
from ..kb_skanning import HamtningsFel, Hamtare, Sida, Svar, html_till_text, samma_doman

#: Orden som säger att en sida är en integritetspolicy, i formen
#: `_for_matchning` ger (gemener, åäö utan prickar, avskiljare som blanksteg:
#: "data-protection" och "Data Protection" blir båda "data protection").
STARKA_ORD = (
    "integritet", "privacy", "personuppgift", "dataskydd", "datenschutz",
    "sekretesspolicy", "sekretess policy", "sekretessmeddelande", "sekretessinformation",
    "data protection", "dataprotection", "personal data", "personaldata",
)

#: Ord som gör en länk till en KANDIDAT men inte räcker för sidan: "GDPR"
#: står lika ofta på en tjänstesida eller i ett blogginlägg som på policyn,
#: och "sekretess" är också ett avtal. Sidan godtas bara när ordet är hela
#: rubriken (`_SVAGA_RUBRIKER`) eller ett starkt ord står bredvid.
SVAGA_ORD = ("gdpr", "sekretess")

POLICYORD = STARKA_ORD + SVAGA_ORD

_SVAGA_RUBRIKER = frozenset(
    form.format(ord_)
    for ord_ in SVAGA_ORD
    for form in ("{}", "{} policy", "{} information", "information om {}", "var {} policy", "our {} policy")
)

#: Plattformar vars egen policy ofta är länkad från en kunds sajt (reCAPTCHA,
#: "Drivs av …", betalsätt, sociala medier, cookiebanderoller). En länk dit är
#: aldrig kundens policy. Jämförs mot värdnamnets delar utom toppdomänen, så
#: att policies.google.com, google.se och www.klarna.com alla träffar.
PLATTFORMAR = frozenset({
    "google", "gstatic", "recaptcha", "youtube", "facebook", "fb", "meta", "instagram", "whatsapp",
    "linkedin", "twitter", "x", "tiktok", "pinterest", "vimeo", "snapchat",
    "mailchimp", "intuit", "hubspot", "shopify", "klarna", "stripe", "paypal", "swish",
    "cookiebot", "cookieyes", "cookiefirst", "onetrust", "usercentrics", "complianz",
    "wordpress", "automattic", "wix", "wixsite", "squarespace", "weebly", "jimdo", "webnode", "godaddy",
    "apple", "microsoft", "trustpilot", "cloudflare",
})

#: Sökvägar som prövas när startsidan inte länkar till policyn.
GISSADE_SOKVAGAR = (
    "/integritetspolicy",
    "/integritetspolicy/",
    "/personuppgiftspolicy",
    "/privacy-policy",
    "/privacy",
    "/gdpr",
)

#: Högst så många länkar ur startsidan hämtas per slag. Den bästa är nästan
#: alltid rätt; resten är till för sajten med både "Cookies och integritet"
#: och "Integritetspolicy" i sidfoten.
MAX_EGNA_KANDIDATER = 3
MAX_EXTERNA_KANDIDATER = 2

#: Varje hämtning får högst så här länge. Startsidan plus ett par kandidater
#: ryms då under proxyns gräns.
HAMTNING_TIMEOUT_S = 3.5

#: Hela sökningen, när ingen annan gräns ges.
SOKNING_S = 7.0

#: Svar större än så kapas. En megabyte rymmer titel, rubrik och länkar på
#: nästan varje sajt; en sida vars sidfot ligger efter kapningen nås ändå
#: genom de gissade sökvägarna. Kunskapsbasens skanning har 8 MB, men den
#: körs som ett jobb: här väntar en kund, och varje byte läses i en tråd.
MAX_SVARSBYTES = 1024 * 1024


def publik_inom(url: str, sekunder: float) -> bool:
    """`kb_skanning.ar_publik_vard` med en tidsgräns.

    Namnuppslaget (`getaddrinfo`) har ingen egen tidsgräns och kan hänga i
    tiotals sekunder mot en trasig namnserver. Uppslaget görs därför i en
    egen tråd som lämnas åt sitt öde när tiden är slut: svaret räknas då som
    "inte publik", och ingenting hämtas."""
    svar: list[bool] = []
    trad = threading.Thread(
        target=lambda: svar.append(bool(kb_skanning.ar_publik_vard(url))), name="policysok-dns", daemon=True
    )
    trad.start()
    trad.join(max(sekunder, 0.0))
    return bool(svar and svar[0])


class SnabbHamtare:
    """Hämtaren för policysökningen: bara publika adresser, och en klocka för
    HELA sökningen.

    Samma skydd som `kb_skanning.PublikHamtare`: omdirigeringar följs för
    hand, högst fem steg, och varje steg måste gå till en publik adress (en
    adress från kunden som hämtas från vår server är annars en väg in till
    interna tjänster). Därtill, eftersom en kund väntar på svaret och varje
    hämtning håller en tråd (granskningen 2026-12-05):

    * `slut` är sökningens sluttid på `klocka`. Ingen hämtning startas efter
      den, namnuppslaget får bara den tid som är kvar, och ett svar som
      droppar in avbryts när tiden är slut. httpx egna tidsgränser gäller per
      läsning och stoppar inte en sajt som skickar en bit i taget.
    * Svaret kapas vid `MAX_SVARSBYTES`.
    * Klienten stängs (`close`, eller `with`).
    """

    MAX_OMDIRIGERINGAR = 5

    def __init__(
        self,
        *,
        slut: float | None = None,
        klocka: Callable[[], float] = time.monotonic,
        transport: Any = None,
    ) -> None:
        import httpx

        self._httpx = httpx
        self._klocka = klocka
        self._slut = klocka() + SOKNING_S if slut is None else slut
        self._klient = httpx.Client(
            timeout=httpx.Timeout(HAMTNING_TIMEOUT_S, connect=2.5),
            follow_redirects=False,
            headers={"user-agent": kb_skanning.USER_AGENT, "accept": "text/html,text/plain;q=0.9,*/*;q=0.1"},
            transport=transport,
        )

    def __enter__(self) -> "SnabbHamtare":
        return self

    def __exit__(self, *_fel: object) -> None:
        self.close()

    def close(self) -> None:
        self._klient.close()

    def kvar(self) -> float:
        """Sekunder kvar av sökningens tid."""
        return self._slut - self._klocka()

    def hamta(self, url: str) -> Svar:
        for _ in range(self.MAX_OMDIRIGERINGAR + 1):
            kvar = self.kvar()
            if kvar <= 0:
                raise HamtningsFel("tiden är slut")
            if not publik_inom(url, kvar):
                raise HamtningsFel("adressen är inte publik")
            kvar = self.kvar()
            if kvar <= 0:
                raise HamtningsFel("tiden är slut")
            grans = self._httpx.Timeout(min(HAMTNING_TIMEOUT_S, kvar), connect=min(2.5, kvar))
            try:
                with self._klient.stream("GET", url, timeout=grans) as svar:
                    if svar.is_redirect and svar.headers.get("location"):
                        url = urljoin(url, svar.headers["location"])
                        continue
                    return self._las(svar)
            except self._httpx.HTTPError as fel:
                raise HamtningsFel(type(fel).__name__) from fel
        raise HamtningsFel("för många omdirigeringar")

    def _las(self, svar: Any) -> Svar:
        """Kroppen upp till MAX_SVARSBYTES, avkodad. Klockan prövas för varje bit."""
        delar: list[bytes] = []
        storlek = 0
        for bit in svar.iter_bytes():
            delar.append(bit)
            storlek += len(bit)
            if storlek >= MAX_SVARSBYTES:
                break
            if self.kvar() <= 0:
                raise HamtningsFel("tiden är slut")
        return Svar(
            status=svar.status_code,
            url=str(svar.url),
            content_type=svar.headers.get("content-type", ""),
            text=b"".join(delar)[:MAX_SVARSBYTES].decode(svar.encoding or "utf-8", errors="replace"),
        )


def _matchtext(text: str) -> str:
    return kb_skanning._for_matchning(text)


def _har_ord(text: str, ordlista: tuple[str, ...]) -> bool:
    mal = _matchtext(text)
    return any(ord_ in mal for ord_ in ordlista)


def _utan_fragment(url: str) -> str:
    delar = urlsplit(url)
    return urlunsplit((delar.scheme, delar.netloc, delar.path, delar.query, ""))


def ar_plattform(url: str) -> bool:
    """Ligger adressen hos en känd plattform (`PLATTFORMAR`)?"""
    vard = (urlsplit(url).hostname or "").lower()
    return any(del_ in PLATTFORMAR for del_ in vard.split(".")[:-1])


def poang(url: str, lanktext: str) -> int | None:
    """Hur väl en länk pekar på integritetspolicyn, eller None om den inte gör det.

    Ordet i länktexten väger tyngst (en sajt kan ha "/sida-12" som policy),
    sökvägen därnäst, och ett starkt ord mer än ett svagt. En cookiesida utan
    något av orden räknas inte. Poängen ordnar bara kandidaterna: ingen länk
    godtas utan att sidan hämtats och är en policy (`ar_policysida`)."""
    delar = urlsplit(url)
    if delar.scheme not in ("http", "https") or not delar.hostname:
        return None
    sokvag = delar.path + " " + (delar.query or "")
    tal = 0
    if _har_ord(lanktext, STARKA_ORD):
        tal += 4
    elif _har_ord(lanktext, SVAGA_ORD):
        tal += 2
    if _har_ord(sokvag, STARKA_ORD):
        tal += 2
    elif _har_ord(sokvag, SVAGA_ORD):
        tal += 1
    if not tal:
        return None
    if "policy" in _matchtext(lanktext + " " + delar.path):
        tal += 1
    return tal


def kandidater(lankar: list[tuple[str, str]], webbplats: str) -> tuple[list[str], list[str]]:
    """Länkarna som kan vara policyn, bäst först: (på egen domän, hos en annan värd).

    Utan fragment och utan dubbletter; vid lika poäng står den första först
    (sidfotens ordning). En länk till en plattform (`ar_plattform`) och en
    länk tillbaka till startsidan tas aldrig med."""
    start = _utan_fragment(webbplats).rstrip("/")
    basta: dict[str, tuple[int, int]] = {}
    for plats, (url, text) in enumerate(lankar):
        tal = poang(url, text)
        ren = _utan_fragment(url)
        if tal is None or ren.rstrip("/") == start or ar_plattform(ren):
            continue
        if ren not in basta or tal > basta[ren][0]:
            basta[ren] = (tal, basta.get(ren, (0, plats))[1])
    ordnade = sorted(basta, key=lambda u: (-basta[u][0], basta[u][1]))
    egna = [u for u in ordnade if samma_doman(u, webbplats)]
    externa = [u for u in ordnade if not samma_doman(u, webbplats)]
    return egna, externa


#: Avskiljarna mellan sidans namn och sajtens i en titel ("Integritetspolicy |
#: Bolaget AB"). Bindestreck bara med blanksteg omkring: "GDPR-rådgivning" är
#: ett ord.
_TITELDELARE = re.compile(r"\s+[-–—]\s+|[|·»:]")


def ar_policysida(sida: Sida) -> bool:
    """Säger sidan själv, i titel eller rubrik, att den är en integritetspolicy?"""
    if _har_ord(sida.titel, STARKA_ORD) or _har_ord(sida.h1, STARKA_ORD):
        return True
    rubriker = [sida.h1, *_TITELDELARE.split(sida.titel or "")]
    return any(_matchtext(r).strip() in _SVAGA_RUBRIKER for r in rubriker)


def _policysida(hamtare: Hamtare, url: str) -> str | None:
    """Adressen att spara om `url` leder till en policysida, annars None.

    Sidan ska svara 200 med HTML och själv vara en policy. Har hämtningen
    omdirigerats inom samma sajt sparas slutadressen; ledde den till en
    plattform duger den inte, och ledde den till en annan värd sparas länken
    som sajten själv publicerar."""
    try:
        svar: Svar = hamtare.hamta(url)
    except HamtningsFel:
        return None
    if svar.status != 200 or "html" not in (svar.content_type or "html"):
        return None
    slutadress = svar.url or url
    if ar_plattform(slutadress):
        return None
    if not ar_policysida(html_till_text(svar.text, slutadress)):
        return None
    return _utan_fragment(slutadress if samma_doman(slutadress, url) else url)


def hitta_policylank(
    webbplats: str,
    hamtare: Hamtare | None = None,
    *,
    deadline_s: float = 8.0,
    klocka: Callable[[], float] = time.monotonic,
) -> str | None:
    """Adressen till kundens integritetspolicy, eller None.

    Synkron (hämtaren är det): körs i en egen tråd. Kastar aldrig för
    nätverksfel; en sajt som inte svarar ger None. Utan egen hämtare öppnas
    en `SnabbHamtare` med sökningens sluttid, och den stängs innan svaret
    lämnas."""
    slut = klocka() + deadline_s
    if hamtare is None:
        with SnabbHamtare(slut=slut, klocka=klocka) as egen:
            return _sok(webbplats, egen, slut=slut, klocka=klocka)
    return _sok(webbplats, hamtare, slut=slut, klocka=klocka)


def _sok(webbplats: str, hamtare: Hamtare, *, slut: float, klocka: Callable[[], float]) -> str | None:
    def hinner() -> bool:
        return klocka() + HAMTNING_TIMEOUT_S <= slut

    try:
        start = hamtare.hamta(webbplats)
    except HamtningsFel:
        return None
    if start.status != 200:
        return None
    bas = start.url or webbplats
    egna, externa = kandidater(html_till_text(start.text, bas).lankar, bas)

    for url in [*egna[:MAX_EGNA_KANDIDATER], *(urljoin(bas, s) for s in GISSADE_SOKVAGAR), *externa[:MAX_EXTERNA_KANDIDATER]]:
        if not hinner():
            return None
        hittad = _policysida(hamtare, url)
        if hittad:
            return hittad
    return None
