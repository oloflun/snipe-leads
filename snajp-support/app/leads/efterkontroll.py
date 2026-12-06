"""Efterkontrollen: en andra kontroll av ringlistan och ej kvalificerade (P8).

## Varför den finns

Svea Elresurser AB hamnade i ringlistan utan sajt och utan adress
(planen 2026-12-04, avsnitt 4 rad 1–3). Registret gav e-posten
`info@sveahus.se`; sveahus.se bar inte bolagsnamnet och fälldes, och där gav
sökningen upp. Bolagets sajt var elresurser.se, och adressen stod på
kontaktsidan. Ingenting prövade ett delnamn, och ingenting prövade igen.

## Vad den gör

Fyra steg, billigast först, stopp vid första godkända sajt:

1. **Register** (gratis): kandidatens registeruppgifter, allabolag och hitta.se
   på org.nr. Ger hemsida, e-post och telefon.
2. **Domängissningar** (gratis): e-postens domän, hela namnet, namnet med
   bindestreck och varje särskiljande delnamn, på .se, .com och .nu.
3. **Sökning** (betald): ett grounded uppslag på namn och ort.
4. **Sajten**: startsidan, kontakt- och om oss-länkarna och de gissade
   sökvägarna alltid, förbi 14-dagarscachen. Ger menyn inga länkar och sidorna
   ingen adress hämtas sidorna med JavaScript (betalt).

En sajt godtas när den svarar, är bolagets (aldrig en katalog, aldrig en adress
med sökväg), inte är oanvändbar, inte har en adress på annan ort och bär det
bevis vägen dit kräver (granskningen 2026-12-05): registrets hemsida, e-postens
domän och hela namnet på .se räcker med namnet i domänen (existens.styrk); ett
delnamn kräver namnet på sidan; .com, .nu, bindestreck och varje gissning läst
med JavaScript kräver namnet och orten; sökningens träff måste bära namnet i
domänen, och dess kontaktadress måste ligga på sajtens domän. Org.nr på sidan
räcker alltid. Avvecklat räknas bara på en sida som visats vara bolagets.

## Tak och stängt läge

Per bolag högst en sökning och tre sidor med JavaScript. Ovanpå det en
`Budget` per körning, svep och kund och dygn. Ett betalt steg som inte körs
står i spåret med skälet: `avstangt` (EFTERKONTROLL_BETALT=0), `nyckel_saknas`,
`kredit_slut` eller `tak`, och bolaget märks `ofullstandig` så att nästa svep
tar det.

## Spåret

`kontaktspar` på prospektet eller listraden (migration 190): vad som prövades
och vad som gav träff, som koder utan fritext. Webbplatsbedömningen är hemlig
(CLAUDE.md 2026-10-08): en oanvändbar sajt står som `ej_vald`, aldrig med
skälet.

## När den körs

Före placeringen i körningen (sources/merinfo._komplettera_iris), som svep
efter körningen (svep_efter_korning, med förlopp på körningens rad) och
dagligen på äldre rader (dagligt_svep). Regel 24: en adress som hittas efter
körningen gör inget bolag till ett lead. Kunden klickar Gör till lead
(api/efterkontroll.py).
"""

from __future__ import annotations

import asyncio
import logging
import os
import re
import time
from dataclasses import dataclass, field
from datetime import datetime, timedelta, timezone
from typing import Any, Protocol
from urllib.parse import urljoin, urlparse

logger = logging.getLogger("snajp-support.leads.efterkontroll")

#: Per bolag (planen, P8).
TAK_SOKNINGAR = 1
TAK_JS_SIDOR = 3
#: Högst så många gissade adresser per bolag (HEAD plus läsning).
MAX_GISSNINGAR = 15
TOPPDOMANER = (".se", ".com", ".nu")
#: Sökvägarna som alltid prövas på en hittad sajt.
GISSADE_SIDOR = ("/kontakt", "/kontakta-oss", "/om-oss", "/om", "/contact", "/about")
#: Längsta listan prövade adresser per steg i spåret (adresser som inte
#: svarar räknas i `tysta` och listas inte).
MAX_PROVAT = 10
#: Gissningarnas HEAD-anrop samtidigt per bolag (körningen kör
#: merinfo.SAMTIDIGA bolag åt gången, så högst 6 x 6 öppna anrop).
HEAD_SAMTIDIGA = 6
#: Tidsgränserna (granskningen 2026-12-05): kontrollen före placeringen körs
#: inne i sökrundan (api/leads.SOKRUNDA_MAX_S, 15 minuter, utan puls för
#: Iris-körningar). Ett bolag får högst MAX_S_BOLAG sekunder, och rundans
#: kontroller sammanlagt högst MAX_S_RUNDA räknat från rundans första
#: kontroll. Det som inte hinns blir `ofullstandig` med skälet `tid`, och
#: svepet efter körningen tar det.
MAX_S_BOLAG = float(os.environ.get("EFTERKONTROLL_MAX_S_BOLAG", "45") or 45)
MAX_S_RUNDA = float(os.environ.get("EFTERKONTROLL_MAX_S_RUNDA", "300") or 300)
#: Efter ett kvot- eller kreditfel från sökningen stängs den så länge.
SOKPAUS_S = 600
_SOK_STANGD_TILL = [0.0]
_KREDITFEL = re.compile(
    r"\b40[23]\b|\b429\b|quota|kvot|credit|kredit|billing|resource.?exhausted|rate.?limit", re.IGNORECASE
)
_ORGNR_PA_SIDA = re.compile(r"(?<!\d)(\d{6})\s?-?\s?(\d{4})(?!\d)")

#: Spårets koder (gränssnittet översätter dem).
UTFALL = ("mejl", "telefon", "sajt_utan_kontakt", "ingen_sajt", "avvecklat")
NAR = ("fore_placering", "efter_korning", "dagligt")

#: Spårets koder som härleds ur webbplatsbedömningen: `avvecklat` är
#: platshållarskälet AVVECKLAT, och `inte_bolagets` bygger delvis på
#: katalogsidorna (webbrevision.ar_katalog). En kund som inte får se
#: bedömningen ser dem som `ej_vald`, utan skäl (CLAUDE.md: bedömningen är
#: hemlig; orkestratörens beslut 2026-12-06 efter granskningen av gränssnittet).
HARLEDDA_KODER = frozenset({"avvecklat", "inte_bolagets"})

#: Driftens uppgifter i efterkontrollens förlopp: kostnaden och felets
#: klassnamn. De står kvar i lagringen men lämnar aldrig kundens API
#: (granskningen S9 2026-12-06); kunden får `fel_kod`, en stabil kod.
_EK_DRIFT = frozenset({"kostnad", "fel"})
_FORE_DRIFT = frozenset({"sokningar", "js_sidor"})


def spar_for_kund(spar: Any, *, far_se_webb: bool, drift: bool = False) -> Any:
    """Spåret så som kunden får se det, i varje API-svar som bär det.

    Kostnaden är driftens och följer bara med när `drift` är sant: ett
    master-anrop eller ett giltigt adminbevis från plattformsadmin
    (app/api/adminbevis.py). För en kund som inte får se webbplatsbedömningen
    (`webbpool.far_se`) blir de härledda koderna `ej_vald`, både radernas och
    spårets eget utfall. Lagringens spår rörs inte."""
    if not isinstance(spar, dict):
        return spar
    ut = dict(spar) if drift else {k: v for k, v in spar.items() if k != "kostnad"}
    if far_se_webb:
        return ut
    if ut.get("utfall") in HARLEDDA_KODER:
        ut["utfall"] = "ej_vald"
    steg = []
    for st in ut.get("steg") or []:
        if isinstance(st, dict) and isinstance(st.get("provat"), list):
            st = {**st, "provat": [
                {**p, "utfall": "ej_vald"} if isinstance(p, dict) and p.get("utfall") in HARLEDDA_KODER else p
                for p in st["provat"]
            ]}
        steg.append(st)
    if "steg" in ut:
        ut["steg"] = steg
    return ut


def efterkontroll_for_kund(ek: Any, *, drift: bool = False) -> Any:
    """Körningens efterkontroll utan driftens uppgifter (kostnaden, också den
    under körningen, och felets klassnamn). Med `drift` (master eller ett
    giltigt adminbevis, app/api/adminbevis.py) står de kvar."""
    if not isinstance(ek, dict) or drift:
        return ek
    ut = {k: v for k, v in ek.items() if k not in _EK_DRIFT}
    fore = ut.get("fore_placering")
    if isinstance(fore, dict):
        ut["fore_placering"] = {k: v for k, v in fore.items() if k not in _FORE_DRIFT}
    return ut

#: Vad en sida måste bära för att godtas som bolagets (granskningen
#: 2026-12-05), svagast först:
#: DOMAN: org.nr, namnet på sidan eller namnet i domänen (existens.styrk);
#: NAMN: org.nr eller namnet på sidan;
#: NAMN_ORT: org.nr, eller namnet och orten (eller postnumret) på sidan.
DOMAN, NAMN, NAMN_ORT = "doman", "namn", "namn_ort"
_BEVISORDNING = (DOMAN, NAMN, NAMN_ORT)

#: Sökningens fel när anropet aldrig gick iväg: inget kostade.
EJ_ANROPAD = "ej_anropad: "


def _starkast(*niva: str) -> str:
    return max(niva, key=_BEVISORDNING.index)


def _www(url: str) -> str:
    """Adressens www-variant (https://x.se -> https://www.x.se)."""
    return url if "://www." in url else url.replace("://", "://www.", 1)


def _vard(url: str | None) -> str:
    """Värdnamnet utan www., gemener."""
    from urllib.parse import urlsplit

    text = str(url or "").strip()
    host = (urlsplit(text if "://" in text else f"https://{text}").hostname or "").lower()
    return host[4:] if host.startswith("www.") else host


def aktiv() -> bool:
    """LEADS_EFTERKONTROLL: osatt = på. Tom = av, testsvitens läge
    (tests/conftest.py): kontrollen gör riktiga anrop."""
    return os.environ.get("LEADS_EFTERKONTROLL") != ""


def betalt_pa() -> bool:
    """EFTERKONTROLL_BETALT: osatt eller "1" = de betalda stegen får köras
    (inom taken). "0" = bara de gratis stegen."""
    return os.environ.get("EFTERKONTROLL_BETALT", "1").strip() not in ("", "0")


def betalt_dagligt_pa() -> bool:
    """EFTERKONTROLL_BETALT_DAGLIGT: de betalda stegen i det dagliga svepet.
    AV som standard ("1" slår på) tills Anton sagt ja; och aldrig när
    EFTERKONTROLL_BETALT stänger dem överallt."""
    return betalt_pa() and os.environ.get("EFTERKONTROLL_BETALT_DAGLIGT", "").strip() == "1"


#: Skälen som gör att en ofullständig kontroll prövas igen: ett betalt steg
#: stängdes av kredit eller kvot (`kredit_slut`), av ett tak eller av
#: tidsgränsen. `avstangt` (betalt av i inställningarna), `nyckel_saknas`
#: och `ej_tillganglig` tas inte om: ett nytt försök ger samma svar.
OMPROVA_SKAL = frozenset({"kredit_slut", "tak", "tid"})


def _heltal(namn: str, standard: int) -> int:
    try:
        return max(0, int(os.environ.get(namn, str(standard))))
    except ValueError:
        return standard


@dataclass
class Budget:
    """Betalda steg kvar i en körning, ett svep eller en kund och dygn.
    None = inget tak utöver taket per bolag."""

    sokningar: int | None = None
    js_sidor: int | None = None
    anvant: dict[str, int] = field(default_factory=lambda: {"sokningar": 0, "js_sidor": 0})

    def rymmer(self, slag: str) -> bool:
        tak = getattr(self, slag)
        return tak is None or self.anvant[slag] < tak

    def dra(self, slag: str) -> None:
        self.anvant[slag] += 1


def _ny_korningsbudget() -> Budget:
    return Budget(
        sokningar=_heltal("EFTERKONTROLL_SOK_PER_KORNING", 20),
        js_sidor=_heltal("EFTERKONTROLL_JS_PER_KORNING", 30),
    )


#: En budget per körning i den här processen, delad av alla sökrundor och
#: svepet efter körningen. En omstart nollställer den (som webbpoolens
#: dygnstak); de äldsta glöms när fler än MAX_BUDGETAR körningar setts.
_KORNINGARS_BUDGET: dict[str, Budget] = {}
MAX_BUDGETAR = 200


def budget_for_korning(batch_id: str) -> Budget:
    if batch_id not in _KORNINGARS_BUDGET:
        while len(_KORNINGARS_BUDGET) >= MAX_BUDGETAR:
            del _KORNINGARS_BUDGET[next(iter(_KORNINGARS_BUDGET))]
        _KORNINGARS_BUDGET[batch_id] = _ny_korningsbudget()
    return _KORNINGARS_BUDGET[batch_id]


def korningsbudget() -> Budget:
    """Budgeten för den pågående sökrundan: körningens, som api/leads.py
    knyter till sidhämtningens kontext (`efterkontroll_budget`). Utan den
    (ett listbygge, ett skript) en egen budget för rundan med samma tak."""
    from . import sidhamtning

    kontext = sidhamtning.aktuell()
    if kontext is None:
        return _ny_korningsbudget()
    befintlig = getattr(kontext, "efterkontroll_budget", None)
    if befintlig is None:
        befintlig = kontext.efterkontroll_budget = _ny_korningsbudget()
    return befintlig


# -- Nätet ------------------------------------------------------------------------


class Nat(Protocol):
    """Allt efterkontrollen hämtar utifrån. Driften: RiktigtNat. Testerna: ett
    påhittat nät ur sparade sidor (tests/leads/test_efterkontroll*.py)."""

    async def head(self, url: str) -> bool: ...

    async def stannar(self, url: str) -> bool:
        """Stannar adressen på sin domän (ingen omdirigering till en annan)?"""
        ...

    async def las(self, url: str) -> str | None: ...

    async def las_js(self, url: str) -> tuple[str | None, str | None]: ...

    def js_stangt(self) -> str | None: ...

    async def sok(self, namn: str, ort: str | None) -> tuple[str | None, str | None]: ...

    async def register(self, k: dict[str, Any]) -> dict[str, Any]: ...


class RiktigtNat:
    """Sidhämtningen, uppslaget och katalogerna. Gratis hämtning går aldrig
    via ScrapeGraph (`betald=False`) och läser förbi cachen. Med
    direkthämtningen av (testsviten) hämtas ingenting."""

    async def head(self, url: str) -> bool:
        from . import discovery, sidhamtning

        if not sidhamtning._direkt_forst():
            return False
        try:
            return await discovery._head_ok(url)
        except Exception:  # noqa: BLE001
            return False

    async def stannar(self, url: str) -> bool:
        """Följer omdirigeringarna med HEAD (gratis) och jämför domänen. En
        gissning som leder bort är någon annans sajt och får ingen betald
        sida (granskningen 2026-12-05, fall E)."""
        import httpx

        from ..tls import ssl_kontext
        from . import hamtvakt, sidhamtning

        if not sidhamtning._direkt_forst():
            return False
        try:
            async with httpx.AsyncClient(
                verify=ssl_kontext(), timeout=httpx.Timeout(5.0), follow_redirects=True,
                event_hooks=hamtvakt.krokar(),
            ) as client:
                svar = await client.head(url)
        except Exception:  # noqa: BLE001
            return False
        return _vard(str(svar.url)) == _vard(url)

    async def las(self, url: str) -> str | None:
        from . import sidhamtning

        text, _fel, _via = await sidhamtning.hamta(url, fas="webb", direkt=True, betald=False, utan_cache=True)
        return text

    def js_stangt(self) -> str | None:
        from ..config import get_settings
        from . import sidhamtning

        if not get_settings().scrapegraphai_api_key:
            return "nyckel_saknas"
        if time.monotonic() < sidhamtning._KREDIT_SLUT_TILL[0]:
            return "kredit_slut"
        kontext = sidhamtning.aktuell()
        if kontext and kontext.webb_slut:
            return "tak"
        return None

    async def las_js(self, url: str) -> tuple[str | None, str | None]:
        from . import sidhamtning

        text, _fel, via = await sidhamtning.hamta(url, fas="webb", direkt=False, js=True, utan_cache=True)
        if via == "tak":
            return None, "tak"
        if text is None and time.monotonic() < sidhamtning._KREDIT_SLUT_TILL[0]:
            # Hämtningen satte (eller låg under) kreditpausen.
            return None, "kredit_slut"
        return text, None

    async def sok(self, namn: str, ort: str | None) -> tuple[str | None, str | None]:
        """(url, fel). Gick anropet aldrig iväg (nyckel saknas, regionen
        vägras) börjar felet med EJ_ANROPAD: då kostade det ingenting."""
        from . import discovery

        try:
            url, fel, anropad = await discovery.sok_webbplats(namn, geografi=ort)
        except Exception as fel:  # noqa: BLE001 — ett uppslag får inte fälla kontrollen
            return None, type(fel).__name__
        if fel and not anropad:
            return None, f"{EJ_ANROPAD}{fel}"
        return url, fel

    async def register(self, k: dict[str, Any]) -> dict[str, Any]:
        from . import katalog
        from .sources import allabolag

        ut: dict[str, Any] = {"kallor": [], "hemsidor": [], "eposter": [], "telefon": None}
        siffror = re.sub(r"\D", "", str(k.get("orgnr") or ""))
        if len(siffror) != 10:
            return ut
        try:
            traffar = await allabolag.sok_sida(siffror, None, 1) or []
        except Exception:  # noqa: BLE001
            traffar = []
        ut["kallor"].append("allabolag")
        for b in traffar:
            if re.sub(r"\D", "", str(b.get("orgnr") or "")) == siffror:
                ut["hemsidor"].append(b.get("website"))
                ut["eposter"].append(b.get("epost"))
                ut["telefon"] = ut["telefon"] or b.get("telefon")
        try:
            h = await katalog.hitta(siffror)
        except Exception:  # noqa: BLE001
            h = None
        ut["kallor"].append("hitta")
        if h:
            ut["eposter"].append(h.get("epost"))
            ut["telefon"] = h.get("telefon") or ut["telefon"]
        return ut


#: Driftens nät. Testerna byter det (monkeypatch) när de prövar körningens väg.
standardnat: Nat = RiktigtNat()


# -- Ren logik --------------------------------------------------------------------


def _ascii(text: str) -> str:
    ersatt = {"å": "a", "ä": "a", "ö": "o", "é": "e", "ü": "u", "è": "e", "æ": "a", "ø": "o"}
    return "".join(ersatt.get(t, t) for t in (text or "").lower())


_SUFFIX = ("aktiebolag", "ab", "hb", "kb", "publ", "i", "sverige")


def namnled(namn: str) -> list[str]:
    """Bolagsnamnets led utan bolagsform, asciifierade: "Svea Elresurser AB"
    -> ["svea", "elresurser"]."""
    led = [re.sub(r"[^a-z0-9]", "", d) for d in re.split(r"[\s&+/,.\-]+", _ascii(namn))]
    led = [d for d in led if d]
    while led and led[-1] in _SUFFIX:
        led.pop()
    # "AB Ståltornet": bolagsformen först.
    while len(led) > 1 and led[0] in ("ab", "aktiebolag"):
        led.pop(0)
    return led


def gissade_adresser(namn: str, eposter: list[str | None]) -> list[tuple[str, str]]:
    """Adresserna steg 2 prövar, i ordning: e-postens domän, hela namnet,
    namnet med bindestreck och varje särskiljande delnamn (minst fem tecken,
    inte generiskt), på .se, .com och .nu. Högst MAX_GISSNINGAR.

    Det andra värdet är beviset sidan måste bära (granskningen 2026-12-05):
    e-postens domän och hela namnet på .se räcker med namnet i domänen
    (DOMAN); ett delnamn bevisar ingenting ensamt (elresurser.se kan vara
    vems som helst), så där måste namnet stå på sidan (NAMN); på .com och .nu
    och med bindestreck finns namnar utomlands och hos andra, så där krävs
    namnet och orten (NAMN_ORT). Org.nr på sidan räcker alltid."""
    from . import discovery
    from .sources.merinfo import _LEVERANTORSDOMANER

    ut: list[tuple[str, str]] = []

    def lagg(url: str, bevis: str) -> None:
        if all(u != url for u, _b in ut):
            ut.append((url, bevis))

    for epost in eposter:
        epost = str(epost or "").strip().lower()
        if "@" not in epost or discovery.ar_privat_epost(epost):
            continue
        doman = discovery._epostdoman(epost)
        if doman and doman not in _LEVERANTORSDOMANER and discovery.webbplats_ar_bolagets(f"https://{doman}"):
            lagg(f"https://{doman}", DOMAN)
    led = namnled(namn)
    stammar: list[tuple[str, str]] = []
    if led:
        stammar.append(("".join(led), DOMAN))
        if len(led) >= 2:
            stammar.append(("-".join(led), NAMN_ORT))
            for d in led:
                if len(d) >= 5 and d not in discovery._GENERISKA_NAMNLED and all(d != s for s, _ in stammar):
                    stammar.append((d, NAMN))
    for stam, bevis in stammar:
        if len(stam.replace("-", "")) < 3:
            continue
        for tld in TOPPDOMANER:
            lagg(f"https://{stam}{tld}", bevis if tld == ".se" else _starkast(bevis, NAMN_ORT))
    return ut[:MAX_GISSNINGAR]


def orgnr_pa_sidan(text: str, orgnr: str | None) -> bool:
    siffror = re.sub(r"\D", "", str(orgnr or ""))
    if len(siffror) != 10:
        return False
    return any(a + b == siffror for a, b in _ORGNR_PA_SIDA.findall(text or ""))


def namnet_pa_sidan(text: str, namn: str) -> bool:
    from .existens import _slugga_bolagsnamn, _slugga_text

    slug = _slugga_bolagsnamn(namn or "")
    return len(slug) >= 4 and slug in _slugga_text(text or "")


def orten_pa_sidan(text: str, k: dict[str, Any]) -> bool:
    """Står bolagets ort eller postnummer på sidan?"""
    sida = _ascii(text or "")
    ort = _ascii(str(k.get("ort") or "")).strip()
    if len(ort) >= 3 and re.search(rf"(?<![a-z0-9]){re.escape(ort)}(?![a-z0-9])", sida):
        return True
    postnr = re.sub(r"\D", "", str(k.get("postnr") or ""))
    return len(postnr) == 5 and re.search(rf"(?<!\d){postnr[:3]}\s?{postnr[3:]}(?!\d)", sida) is not None


def godkand(text: str, url: str, k: dict[str, Any], *, bevis: str = DOMAN) -> bool:
    """Bär sidan beviset (DOMAN, NAMN eller NAMN_ORT, se ovan)? Org.nr på
    sidan räcker alltid."""
    from .existens import styrk

    if orgnr_pa_sidan(text, k.get("orgnr")):
        return True
    namn = str(k.get("company_name") or "")
    if bevis == NAMN:
        return namnet_pa_sidan(text, namn)
    if bevis == NAMN_ORT:
        return namnet_pa_sidan(text, namn) and orten_pa_sidan(text, k)
    return styrk({"company_name": namn, "website": url}, {"matt": True, "sidtext": text}) is None


@dataclass
class Utfall:
    webbplats: str | None
    kontakt: dict[str, Any] | None
    avvecklat: bool
    spar: dict[str, Any]
    #: Bolagsnivåns e-post ur registret eller katalogen (regel 13), om någon.
    register_epost: str | None = None
    register_telefon: str | None = None


def _nu() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


async def kontrollera(
    k: dict[str, Any],
    *,
    nat: Nat | None = None,
    budget: Budget | None = None,
    nar: str = "fore_placering",
    betalt: bool | None = None,
) -> Utfall:
    """Efterkontrollen för ett bolag. `k` är kandidaten i körningens form
    (company_name, orgnr, ort, postnr, website, _epost, _telefon, vd_namn;
    `_fallda` är adresser körningen redan fällt; `_sokt` att körningen redan
    sökt bolaget). `betalt` None = EFTERKONTROLL_BETALT. Kastar aldrig.

    Spåret bär `omprova` när ett betalt steg stängdes av kredit, kvot, tak
    eller tid (OMPROVA_SKAL): bara då tar ett senare svep raden igen."""
    nat = nat or standardnat
    budget = budget or Budget()
    spar: dict[str, Any] = {
        "v": 1, "tid": _nu(), "nar": nar, "utfall": "ingen_sajt", "webbplats": None, "kontakt": None,
        "steg": [], "kostnad": {"sokningar": 0, "js_sidor": 0}, "stangt": [], "ofullstandig": False,
    }
    try:
        utfall = await asyncio.wait_for(
            _kontrollera(k, nat, budget, spar, betalt_pa() if betalt is None else betalt), timeout=MAX_S_BOLAG
        )
    except asyncio.TimeoutError:
        # Det som hanns står i spåret; bolaget står som förut, och svepet
        # efter körningen (eller det dagliga) tar det.
        logger.info("Efterkontrollen hann inte klart för %s (%s s).", k.get("company_name"), MAX_S_BOLAG)
        spar["stangt"].append({"steg": "kontroll", "skal": "tid"})
        spar["ofullstandig"] = True
        utfall = Utfall(None, None, False, spar)
    except Exception:  # noqa: BLE001 — kontrollen får aldrig fälla körningen eller svepet
        logger.exception("Efterkontrollen föll för %s", k.get("company_name"))
        spar["ofullstandig"] = True
        utfall = Utfall(None, None, False, spar)
    spar["omprova"] = any(p.get("skal") in OMPROVA_SKAL for p in spar["stangt"])
    return utfall


def _tidsspar(nar: str) -> dict[str, Any]:
    """Spåret för ett bolag rundan inte hann kontrollera (MAX_S_RUNDA)."""
    return {
        "v": 1, "tid": _nu(), "nar": nar, "utfall": "ingen_sajt", "webbplats": None, "kontakt": None,
        "steg": [], "kostnad": {"sokningar": 0, "js_sidor": 0},
        "stangt": [{"steg": "kontroll", "skal": "tid"}], "ofullstandig": True, "omprova": True,
    }


async def _kontrollera(
    k: dict[str, Any], nat: Nat, budget: Budget, spar: dict[str, Any], betalt: bool
) -> Utfall:
    from . import discovery
    from .platshallare import AVVECKLAT, platshallarskal
    from .sources.merinfo import adress_motsager_registret, registrets_epost

    namn = str(k.get("company_name") or "").strip()
    js_kvar = [TAK_JS_SIDOR]
    provade: set[str] = {discovery.normalisera_webbplats(u) for u in k.get("_fallda") or [] if u}
    starttext: dict[str, str] = {}
    avvecklat = [False]
    #: Adresser vars startsida bara gick att läsa med JavaScript.
    js_lasta: set[str] = set()

    def stang(steg: str, skal: str) -> None:
        post = {"steg": steg, "skal": skal}
        if post not in spar["stangt"]:
            spar["stangt"].append(post)
        spar["ofullstandig"] = True

    def js_tillatet() -> str | None:
        if not betalt:
            return "avstangt"
        if js_kvar[0] <= 0:
            # Taket per bolag: ett nytt försök ger samma svar.
            return "tak_bolag"
        if not budget.rymmer("js_sidor"):
            return "tak"
        return nat.js_stangt()

    async def las_js(url: str) -> str | None:
        skal = js_tillatet()
        if skal:
            stang("js", skal)
            return None
        js_kvar[0] -= 1
        budget.dra("js_sidor")
        spar["kostnad"]["js_sidor"] += 1
        text, skal = await nat.las_js(url)
        if skal:
            stang("js", skal)
        return text

    async def prova(
        url: str, post: list[dict[str, Any]], *, kant_levande: bool = False, bevis: str = DOMAN,
        gissning: bool = False, namn_i_doman: bool = False,
    ) -> str | None:
        """Läser adressen och godtar den eller inte; skriver utfallet i post.

        Spärrar (granskningen 2026-12-05): en katalog eller ett register är
        aldrig bolagets sajt, och en adress med sökväg godtas aldrig som
        sajtens rot. Sökningens träff måste bära namnet i domänen
        (`namn_i_doman`, som merinfo._webbplats). En gissning som omdirigerar
        till en annan domän får ingen betald sida, och en gissning läst med
        JavaScript kräver namnet och orten. Avvecklat räknas bara på en sida
        som visats vara bolagets."""
        from .webbrevision import ar_katalog

        try:
            norm = discovery.normalisera_webbplats(url)
        except Exception:  # noqa: BLE001
            return None
        if not norm or norm in provade:
            return None
        provade.add(norm)
        rad: dict[str, Any] = {"url": norm}
        if len(post) < MAX_PROVAT:
            post.append(rad)
        if not discovery.webbplats_ar_bolagets(norm) or ar_katalog(norm):
            rad["utfall"] = "inte_bolagets"
            return None
        if urlparse(norm).path not in ("", "/"):
            rad["utfall"] = "inte_startsida"
            return None
        if namn_i_doman and not discovery.webbplats_matchar_namn(namn, norm):
            # Ett varumärke med annat namn får researchen hitta.
            rad["utfall"] = "doman_utan_namn"
            return None
        text = await nat.las(norm)
        if not text and gissning and bevis != DOMAN:
            # Ett delnamn, .com, .nu eller bindestreck (någon annans domän,
            # eller en omdirigering bort) är inte värt en betald sida.
            rad["utfall"] = "svarar_inte"
            return None
        if not text and (kant_levande or await nat.head(norm)):
            # Sajten svarar men ger ingen text: ett JavaScript-skal. En
            # gissning som leder till en annan domän är någon annans sajt.
            if gissning and not await nat.stannar(norm):
                rad["utfall"] = "omdirigerar"
                return None
            text = await las_js(norm)
            if text:
                rad["via"] = "js"
                js_lasta.add(norm)
                if gissning:
                    bevis = _starkast(bevis, NAMN_ORT)
            elif js_tillatet():
                rad["utfall"] = "kraver_js"
                return None
        if not text:
            rad["utfall"] = "svarar_inte"
            return None
        skal = platshallarskal(text)
        if skal == AVVECKLAT:
            if godkand(text, norm, k, bevis=_starkast(bevis, NAMN)):
                rad["utfall"] = "avvecklat"
                avvecklat[0] = True
            else:
                # En annan parts avvecklingssida (delnamnets domän, e-postens
                # byrå) säger ingenting om vårt bolag.
                rad["utfall"] = "fel_bolag"
            return None
        if skal:
            # Skälet är webbplatsbedömning och hemligt: bara koden.
            rad["utfall"] = "ej_vald"
            return None
        if adress_motsager_registret(text, k):
            rad["utfall"] = "annan_ort"
            return None
        if not godkand(text, norm, k, bevis=bevis):
            rad["utfall"] = "fel_bolag"
            return None
        rad["utfall"] = "godkand"
        starttext[norm] = text
        return norm

    # Steg 1: registren.
    reg = await nat.register(k)
    hemsidor = [k.get("website"), *(reg.get("hemsidor") or [])]
    eposter = [k.get("_epost"), *(reg.get("eposter") or [])]
    steg1: dict[str, Any] = {"steg": "register", "kallor": ["register", *(reg.get("kallor") or [])],
                             "provat": [], "traff": None}
    spar["steg"].append(steg1)
    webb: str | None = None
    for url in hemsidor:
        if url and not avvecklat[0]:
            webb = await prova(url if "://" in str(url) else f"https://{url}", steg1["provat"])
            if webb:
                steg1["traff"] = webb
                break

    # Steg 2: gissningarna. HEAD-anropen (gratis) görs samtidigt, högst
    # HEAD_SAMTIDIGA åt gången, på adressen och dess www-variant; sedan
    # prövas de som svarade i ordning. En gissning som inte svarar räknas
    # (`tysta`) men listas inte: spåret ska vara litet.
    if not webb and not avvecklat[0] and namn:
        steg2: dict[str, Any] = {"steg": "gissning", "provat": [], "tysta": 0, "traff": None}
        spar["steg"].append(steg2)
        gissningar = [
            (url, bevis) for url, bevis in gissade_adresser(namn, eposter)
            if discovery.normalisera_webbplats(url) not in provade
        ]
        varianter = [v for url, _b in gissningar for v in (url, _www(url))]
        grind = asyncio.Semaphore(HEAD_SAMTIDIGA)

        async def svarar(url: str) -> bool:
            async with grind:
                return await nat.head(url)

        levande = {v for v, ok in zip(varianter, await asyncio.gather(*(svarar(v) for v in varianter))) if ok}
        for url, bevis in gissningar:
            if avvecklat[0]:
                break
            traffad = url if url in levande else _www(url) if _www(url) in levande else None
            if traffad is None:
                provade.add(discovery.normalisera_webbplats(url))
                steg2["tysta"] += 1
                continue
            webb = await prova(traffad, steg2["provat"], kant_levande=True, bevis=bevis, gissning=True)
            if webb:
                steg2["traff"] = webb
                break

    # Steg 3: sökningen (betald). Har körningen redan sökt bolaget
    # (merinfo._webbplats, `_sokt`) söks det inte igen.
    fran_sokningen = False
    if not webb and not avvecklat[0] and namn and k.get("_sokt"):
        spar["steg"].append({"steg": "sokning", "redan_sokt": True, "provat": [], "traff": None})
    elif not webb and not avvecklat[0] and namn:
        steg3: dict[str, Any] = {"steg": "sokning", "provat": [], "traff": None}
        spar["steg"].append(steg3)
        skal = (
            "avstangt" if not betalt
            else "kredit_slut" if time.monotonic() < _SOK_STANGD_TILL[0]
            else "tak" if not budget.rymmer("sokningar")
            else None
        )
        if skal:
            stang("sokning", skal)
        else:
            url, fel = await nat.sok(namn, k.get("ort"))
            if fel and fel.startswith(EJ_ANROPAD):
                # Anropet gick aldrig iväg (nyckel saknas, regionen vägras):
                # ingenting kostade.
                stang("sokning", "nyckel_saknas")
            else:
                budget.dra("sokningar")
                spar["kostnad"]["sokningar"] += TAK_SOKNINGAR
                if fel and _KREDITFEL.search(fel):
                    _SOK_STANGD_TILL[0] = time.monotonic() + SOKPAUS_S
                    logger.warning("Efterkontrollens sökning stängs %d s: %s", SOKPAUS_S, fel[:200])
                    stang("sokning", "kredit_slut")
                elif fel and not url:
                    stang("sokning", "ej_tillganglig")
            if url:
                webb = await prova(url, steg3["provat"], namn_i_doman=True)
                steg3["traff"] = webb
                fran_sokningen = bool(webb)

    if avvecklat[0]:
        spar["utfall"] = "avvecklat"
        return Utfall(None, None, True, spar)

    register_epost = next((e for e in (registrets_epost({"_epost": x}) for x in eposter if x) if e), None)
    register_telefon = k.get("_telefon") or reg.get("telefon")
    if not webb:
        return Utfall(None, None, False, spar, register_epost, register_telefon)

    # Steg 4: sajten.
    steg4: dict[str, Any] = {"steg": "sajt", "provat": [], "traff": None}
    spar["steg"].append(steg4)
    sidor = [starttext[webb]]
    lasta = {webb}
    lankar = discovery.extrahera_kontaktlankar(starttext[webb], webb, tak=5)
    steg4["provat"].append({"url": webb, "via": "js" if webb in js_lasta else "direkt"})

    def kontakt_nu() -> dict[str, Any] | None:
        kontakt = discovery.kontakt_ur_sidor(
            sidor, webb, k.get("vd_namn"), bolagsadress_racker=True, bolagsnamn=namn
        )
        epost = str((kontakt or {}).get("contact_email") or "")
        if fran_sokningen and epost and _vard("https://" + epost.rsplit("@", 1)[-1]) != _vard(webb):
            # En sajt ur sökningen: adressen måste ligga på sajtens egen domän
            # (webbyråns eller katalogens adress är någon annans; granskningen
            # 2026-12-05). Regel 13:s gmail-undantag gäller sajter registret
            # eller domänen styrkt.
            kontakt = {f: v for f, v in kontakt.items() if not f.startswith("contact_email")}
            kontakt = kontakt if kontakt.get("contact_phone") else None
        return kontakt

    async def las_sida(url: str, *, js: bool = False) -> None:
        norm = discovery.normalisera_webbplats(url)
        if norm in lasta:
            return
        lasta.add(norm)
        text = await las_js(norm) if js else await nat.las(norm)
        if len(steg4["provat"]) < MAX_PROVAT:
            steg4["provat"].append({"url": norm, "via": "js" if js else "direkt", **({} if text else {"utfall": "tom"})})
        if text:
            sidor.append(text)

    for lank in lankar:
        await las_sida(lank)
    for sokvag in GISSADE_SIDOR:
        await las_sida(urljoin(webb + "/", sokvag.lstrip("/")))
    kontakt = kontakt_nu()
    if not (kontakt and kontakt.get("contact_email")) and not lankar and webb not in js_lasta:
        # Menyn gav inga länkar: sajten bygger troligen menyn med JavaScript.
        js_start = await las_js(webb)
        if len(steg4["provat"]) < MAX_PROVAT:
            steg4["provat"].append({"url": webb, "via": "js", **({} if js_start else {"utfall": "tom"})})
        if js_start:
            sidor.append(js_start)
            for lank in discovery.extrahera_kontaktlankar(js_start, webb, tak=TAK_JS_SIDOR):
                if js_kvar[0] <= 0:
                    break
                await las_sida(lank, js=True)
        kontakt = kontakt_nu()

    if kontakt and kontakt.get("contact_email"):
        spar["utfall"] = "mejl"
        steg4["traff"] = kontakt["contact_email"]
    elif kontakt and kontakt.get("contact_phone"):
        spar["utfall"] = "telefon"
        steg4["traff"] = kontakt["contact_phone"]
    else:
        spar["utfall"] = "sajt_utan_kontakt"
    spar["webbplats"] = webb
    if kontakt:
        spar["kontakt"] = {
            "contact_email": kontakt.get("contact_email"),
            "contact_phone": kontakt.get("contact_phone"),
            "kalla": "webbplats",
        }
    return Utfall(webb, kontakt, False, spar, register_epost, register_telefon)


# -- Gör till lead (regel 24) --------------------------------------------------------

#: Avslutande lägen: ett sådant ringbolag blir aldrig ett lead (samtal._KLARA).
AVSLUTADE = frozenset({"lost", "suppressed", "meeting", "won"})


def lead_hinder(p: dict[str, Any], *, webbplats_kravs: bool = True) -> str | None:
    """Varför ett ringprospekt inte kan bli ett Iris-lead, eller None.

    Samma krav som ett Iris-prospekt i körningen: en adress som duger som
    mottagare (discovery.mottagare, regel 13: bolagets egen eller registrets
    bolags-e-post, aldrig HR, ekonomi eller robot) och en webbplats när kunden
    kräver det (regel 22). Koderna översätts i gränssnittet."""
    from . import discovery

    if p.get("origin") != "ring":
        return "inte_ringbolag"
    if p.get("status") in AVSLUTADE or p.get("arkiverad_at"):
        return "avslutat"
    if not str(p.get("contact_email") or "").strip():
        return "saknar_mejl"
    if not discovery.mottagare({**p, "origin": "iris"}):
        return "ogiltig_adress"
    if webbplats_kravs and not p.get("website"):
        return "saknar_webbplats"
    return None


# -- Före placeringen ---------------------------------------------------------------


async def fore_placering(
    k: dict[str, Any], kontakt: dict[str, Any] | None, *, fallda: set[str] | frozenset[str] = frozenset()
) -> tuple[dict[str, Any], dict[str, Any] | None, bool]:
    """Körningens väg (merinfo._komplettera_iris): kandidaten och kontakten
    efter kontrollen, och om bolaget avvecklas. Fördelningen gör anroparen.
    En hittad sajt ersätter kandidatens; utan sajt står allt som förut, med
    spåret på kandidaten.

    Rundans tidsgräns (MAX_S_RUNDA): när rundans kontroller tagit så lång
    tid kontrolleras resten inte här; de märks `tid` och svepet efter
    körningen tar dem."""
    from . import discovery, sidhamtning

    kontext = sidhamtning.aktuell()
    if kontext is not None:
        start = getattr(kontext, "efterkontroll_start", None)
        if start is None:
            start = time.monotonic()
            kontext.efterkontroll_start = start
        if time.monotonic() - start >= MAX_S_RUNDA:
            return {**k, "kontaktspar": _tidsspar("fore_placering")}, kontakt, False
    utfall = await kontrollera({**k, "_fallda": sorted(fallda)}, budget=korningsbudget(), nar="fore_placering")
    k = {**k, "kontaktspar": utfall.spar}
    k.pop("_sokt", None)  # bara för kontrollen; följer inte med kandidaten
    if utfall.avvecklat:
        return k, kontakt, True
    if utfall.webbplats:
        samma = bool(k.get("website")) and (
            discovery.normalisera_webbplats(str(k["website"])) == discovery.normalisera_webbplats(utfall.webbplats)
        )
        k["website"] = utfall.webbplats
        # Samma sajt som förut och inget nytt: kontaktsökningens svar står.
        if not samma or utfall.kontakt:
            kontakt = utfall.kontakt
        if not k.get("_epost") and utfall.register_epost:
            # allabolags eller katalogens bolags-e-post (regel 13) när en sajt
            # nu finns att bygga ingången på.
            k["_epost"] = utfall.register_epost
    return k, kontakt, False


# -- Svepet efter körningen ----------------------------------------------------------


_FORE_NOLL = {"provade": 0, "till_iris": 0, "sokningar": 0, "js_sidor": 0}


def rakna_fore(k: dict[str, Any], kandidater: list[dict[str, Any]], ovriga: list[dict[str, Any]]) -> None:
    """Lägger en sökrundas kontroller före placeringen till körningens
    räkning (`efterkontroll_fore`). Anropas när rundan slås in i körningen
    (api/leads._sla_in_sokrunda), medan kandidaterna finns kvar: motorn tar
    dem till researchen innan svepet efter körningen läser körningen, så en
    räkning ur k["kandidater"] i efterhand gav alltid till_iris 0.
    Kandidaterna är de som gick till Iris; övriga (listspåret och bolag en
    annan körning tog) räknas som prövade och för kostnaden."""
    ut = dict(k.get("efterkontroll_fore") or _FORE_NOLL)
    for till_iris, rader in ((True, kandidater), (False, ovriga)):
        for rad in rader or []:
            spar = rad.get("kontaktspar") if isinstance(rad, dict) else None
            if not isinstance(spar, dict) or spar.get("nar") != "fore_placering":
                continue
            ut["provade"] += 1
            ut["sokningar"] += int((spar.get("kostnad") or {}).get("sokningar") or 0)
            ut["js_sidor"] += int((spar.get("kostnad") or {}).get("js_sidor") or 0)
            if till_iris:
                ut["till_iris"] += 1
    k["efterkontroll_fore"] = ut


def _forlopp_fore(k: dict[str, Any]) -> dict[str, int]:
    """Kontrollen före placeringen i siffror (rakna_fore)."""
    return {**_FORE_NOLL, **(k.get("efterkontroll_fore") or {})}


def _som_kandidat(rad: dict[str, Any]) -> dict[str, Any]:
    """En sparad rad (prospekt eller listrad) i kandidatens form."""
    vd = rad.get("contact_name") if str(rad.get("contact_role") or "").upper() == "VD" else None
    return {
        "company_name": rad.get("company_name"),
        "orgnr": rad.get("orgnr"),
        "ort": rad.get("ort"),
        "postnr": rad.get("postnr"),
        "website": rad.get("website"),
        "_epost": rad.get("contact_email"),
        "_telefon": rad.get("contact_phone"),
        "vd_namn": vd,
    }


def _falt_ur(utfall: Utfall) -> dict[str, Any]:
    """Kontaktfälten att skriva på raden: bara det sajten gav. Registrets
    nummer skrivs aldrig dit av svepet: på en ej kvalificerad rad utan VD hör
    det inte hemma (regel 5 och 15), och på ringraden står det redan."""
    kontakt = utfall.kontakt or {}
    return {
        "website": utfall.webbplats,
        "contact_email": kontakt.get("contact_email"),
        "contact_phone": kontakt.get("contact_phone"),
    }


def ar_enskild_rad(rad: dict[str, Any]) -> bool:
    """En enskild firma (org.nr är ägarens personnummer, eller skälet säger
    det): personuppgifter och NIX-spärren (regel 15). Efterkontrollen rör
    dem aldrig, i inget svep (granskningen 2026-12-05, fall C)."""
    from .forfilter import ar_enskild_firma

    return ar_enskild_firma(rad.get("orgnr")) or "enskild" in str(rad.get("signal_detalj") or "").casefold()


#: Det dagliga svepet skriver en rad högst så många gånger under radens
#: livstid: första passet och ett enda nytt försök (INV-DATA-005).
MAX_DAGLIGA = 2


async def kontrollera_rad(
    storage: Any, tenant_id: str, rad: dict[str, Any], *, typ: str, nar: str, budget: Budget,
    nat: Nat | None = None, betalt: bool | None = None,
) -> Utfall | None:
    """Kontrollen för en sparad rad, med spåret och fynden skrivna på den.
    En enskild firma kontrolleras aldrig: None, ingenting skrivs, inget
    betalt steg körs. Det dagliga svepets skrivningar räknas i spåret
    (`dagliga`), och räkningen följer med när ett annat svep skriver."""
    if ar_enskild_rad(rad):
        return None
    utfall = await kontrollera(_som_kandidat(rad), nat=nat, budget=budget, nar=nar, betalt=betalt)
    tidigare = rad.get("kontaktspar") if isinstance(rad.get("kontaktspar"), dict) else {}
    utfall.spar["dagliga"] = int(tidigare.get("dagliga") or 0) + (1 if nar == "dagligt" else 0)
    nyckel = {"prospect_id": str(rad["id"])} if typ == "prospekt" else {"item_id": str(rad["id"])}
    await storage.spara_kontaktspar(tenant_id, **nyckel, spar=utfall.spar, falt=_falt_ur(utfall))
    return utfall


def _rakna(forlopp: dict[str, Any], utfall: Utfall) -> None:
    hittade = forlopp.setdefault("hittade", {"mejl": 0, "telefon": 0, "sajt": 0})
    if utfall.spar.get("utfall") == "mejl":
        hittade["mejl"] += 1
    elif utfall.spar.get("utfall") == "telefon":
        hittade["telefon"] += 1
    if utfall.webbplats:
        hittade["sajt"] += 1
    kostnad = forlopp.setdefault("kostnad", {"sokningar": 0, "js_sidor": 0})
    for slag in ("sokningar", "js_sidor"):
        kostnad[slag] += int(utfall.spar["kostnad"][slag])
    for post in utfall.spar.get("stangt") or []:
        if post not in forlopp.setdefault("stangt", []):
            forlopp["stangt"].append(post)


async def _korningens_rader(storage: Any, tenant_id: str, k: dict[str, Any]) -> list[tuple[str, dict[str, Any]]]:
    """Körningens sparade ring- och ej kvalificerade-rader som saknar spår
    eller vars kontroll ska tas om (`omprova`: ett betalt steg stängdes av
    kredit, kvot, tak eller tid; Agentens val 3 i docs/plan-buddy/p8.md:
    kontrollen före placeringen har redan kört alla stegen på resten).
    Aldrig en enskild firma (granskningen 2026-12-05, fall C)."""
    namn = {
        str(r.get("company_name") or "").casefold()
        for r in k.get("listspar") or []
        if r.get("spar") in ("ring", "ej_kvalificerad") and not ar_enskild_rad(r)
    }
    rader: list[tuple[str, dict[str, Any]]] = []
    if not namn:
        return rader

    def behover(rad: dict[str, Any]) -> bool:
        spar = rad.get("kontaktspar")
        return not ar_enskild_rad(rad) and (not isinstance(spar, dict) or bool(spar.get("omprova")))

    if not k.get("is_test"):
        # Körningens ringprospekt är bland de nyaste; bara de lätta kolumnerna
        # läses för urvalet, hela raden sedan för de som ska kontrolleras.
        latta = await storage.list_prospects(
            tenant_id, limit=MAX_SVEP_PROSPEKT, kolumner=("company_name", "origin", "orgnr", "kontaktspar")
        )
        for p in latta:
            if p.get("origin") == "ring" and str(p.get("company_name") or "").casefold() in namn and behover(p):
                hel = await storage.get_prospect(tenant_id, str(p["id"]))
                if hel:
                    rader.append(("prospekt", hel))
    for falt in ("listspar_lista", "listspar_ringlista"):
        if k.get(falt):
            for i in await storage.list_lead_list_items(tenant_id, str(k[falt])):
                if str(i.get("company_name") or "").casefold() in namn and behover(i):
                    rader.append(("listrad", i))
    return rader


#: Så många av kundens nyaste prospekt läses för att hitta körningens ringrader.
MAX_SVEP_PROSPEKT = 2000


#: Hur långt bak uppstarten letar efter svep som stod som pågående. Ett svep startar när
#: körningen är klar, så ett avbrutet svep hör till kundens senaste körningar.
UPPSTART_KORNINGAR = 50


async def avbryt_vid_uppstart(app_state: Any) -> int:
    """Avslutar varje svep som står som pågående när tjänsten startar, som `fallen` med
    koden `omstart`, och lämnar antalet (granskningen av gränssnitten 2026-12-06, S3).

    Svepet körs som en uppgift i api-processen och överlever ingen omstart. Före rättningen
    stod `efterkontroll.status` kvar som `pagar` för alltid och körningens sida frågade var
    tredje sekund. Samma mönster som kunskapsbasens hämtningar (api/kb.py:avbryt_vid_uppstart).
    Bolagen som inte hann kontrolleras prövas av nästa körning, som förut."""
    from ..api.leads import _korningslas, _las_korning, _spara_korning

    antal = 0
    for kund in await app_state.storage.list_tenants():
        tenant_id = str(kund["id"])
        try:
            rader = await app_state.storage.list_leads_korningar(tenant_id, limit=UPPSTART_KORNINGAR)
            for rad in rader:
                if ((rad.get("korning") or {}).get("efterkontroll") or {}).get("status") != "pagar":
                    continue
                batch_id = str(rad["job_id"])
                async with _korningslas(batch_id):
                    resultat, k = await _las_korning(app_state, tenant_id, batch_id)
                    ek = (k or {}).get("efterkontroll") or {}
                    if ek.get("status") != "pagar":
                        continue
                    k["efterkontroll"] = {**ek, "status": "fallen", "fel_kod": "omstart", "klar_at": _nu(), "uppdaterad": _nu()}
                    resultat["korning"] = k
                    await app_state.jobs.complete(batch_id, resultat)
                    await _spara_korning(app_state, tenant_id, batch_id, k)
                    antal += 1
        except Exception:  # noqa: BLE001 — en kund som inte går att läsa får inte hindra de andra
            logger.exception("Efterkontrollen: pågående svep kunde inte avslutas för en kund")
    return antal


async def svep_efter_korning(app_state: Any, tenant_id: str, batch_id: str) -> dict[str, Any] | None:
    """Svepet efter körningen, med förloppet i `korning.efterkontroll` på
    körningens rad (projektregeln 2026-10-10: förlopp och utfall där det
    startades, kvar efter en omladdning). Kastar aldrig.

    Läsning och skrivning av körningen sker under körningens lås, som motorn
    håller när den startar svepet: svepet läser därför först när motorn
    sparat sitt tillstånd, och motorn skriver aldrig över förloppet."""
    from ..api.leads import _korningslas, _las_korning, _spara_korning

    storage = app_state.storage
    forlopp: dict[str, Any] = {
        "status": "pagar", "totalt": 0, "klara": 0, "hittade": {"mejl": 0, "telefon": 0, "sajt": 0},
        "kostnad": {"sokningar": 0, "js_sidor": 0}, "stangt": [], "fore_placering": {},
        "startad": _nu(), "klar_at": None,
    }

    async def skriv(k: dict[str, Any], resultat: dict[str, Any]) -> None:
        # `uppdaterad`: sidan ser när ett svep tystnat (granskningen 2026-12-06, S3).
        forlopp["uppdaterad"] = _nu()
        k["efterkontroll"] = {**forlopp, "hittade": dict(forlopp["hittade"]),
                              "kostnad": dict(forlopp["kostnad"]), "stangt": list(forlopp["stangt"])}
        # Som motorn och rapporten: Redis-posten (snabbvägen) och liggaren.
        resultat["korning"] = k
        await app_state.jobs.complete(batch_id, resultat)
        await _spara_korning(app_state, tenant_id, batch_id, k)

    async def spara() -> None:
        async with _korningslas(batch_id):
            resultat, k = await _las_korning(app_state, tenant_id, batch_id)
            if k:
                await skriv(k, resultat)

    try:
        async with _korningslas(batch_id):
            resultat, k = await _las_korning(app_state, tenant_id, batch_id)
            if not k:
                return None
            forlopp["fore_placering"] = _forlopp_fore(k)
            rader = await _korningens_rader(storage, tenant_id, k)
            forlopp["totalt"] = len(rader)
            await skriv(k, resultat)
        budget = budget_for_korning(batch_id)
        for typ, rad in rader:
            utfall = await kontrollera_rad(storage, tenant_id, rad, typ=typ, nar="efter_korning", budget=budget)
            forlopp["klara"] += 1
            if utfall is not None:
                _rakna(forlopp, utfall)
            await spara()
        forlopp.update(status="klar", klar_at=_nu())
        await spara()
        logger.info("Efterkontrollen efter körning %s: %s", batch_id, forlopp)
    except Exception as fel:  # noqa: BLE001 — svepet får aldrig dö tyst
        logger.exception("Efterkontrollen efter körning %s föll.", batch_id)
        # `fel_kod` är den stabila koden sidan läser; klassnamnet stannar i lagringen
        # (efterkontroll_for_kund tar bort det ur kundens svar).
        forlopp.update(status="fallen", fel_kod="fel", fel=type(fel).__name__, klar_at=_nu())
        try:
            await spara()
        except Exception:  # noqa: BLE001
            logger.exception("Efterkontrollens förlopp kunde inte sparas för %s.", batch_id)
    return forlopp


def starta_efter_korning(app_state: Any, tenant_id: str, k: dict[str, Any], batch_id: str) -> None:
    """Startar svepet en gång per körning (`efterkontroll_startad` följer
    tillståndet till liggaren). Anropas av api/leads.py när listspåret
    sparats, bredvid webbpoolen."""
    if not aktiv() or k.get("efterkontroll_startad"):
        return
    if not any(r.get("spar") in ("ring", "ej_kvalificerad") for r in k.get("listspar") or []):
        return
    k["efterkontroll_startad"] = True
    from .. import omfang

    uppgift = asyncio.create_task(omfang.bakgrund(svep_efter_korning(app_state, tenant_id, batch_id)))
    # En referens tills uppgiften är klar: händelseloopen håller bara svaga.
    _SVEP.add(uppgift)
    uppgift.add_done_callback(_SVEP.discard)


#: Svepen som pågår i den här processen.
_SVEP: set[asyncio.Task] = set()


# -- Det dagliga svepet --------------------------------------------------------------

#: Dagen svepet senast kördes i den här processen.
_SENAST_DAG: list[str | None] = [None]
#: Betalda steg per kund och dygn i den här processen (som webbpoolens dygnstak).
_DYGNETS_BUDGET: dict[tuple[str, str], Budget] = {}
#: Ett nytt försök (`omprova`) görs tidigast så många dygn efter förra.
OMPROVA_DAGAR = 1
#: Det dagliga svepet tar bara rader skapade de senaste så många dygnen
#: (INV-DATA-005: ingen återkommande teknisk skrivning på gamla rader, för då
#: gallras de aldrig). Anton kan vidga det; se Agentens val i p8.md.
FONSTER_DAGAR = 90


def _dygnsbudget(tenant_id: str, dag: str) -> Budget:
    nyckel = (tenant_id, dag)
    if nyckel not in _DYGNETS_BUDGET:
        for gammal in [n for n in _DYGNETS_BUDGET if n[1] != dag]:
            del _DYGNETS_BUDGET[gammal]
        _DYGNETS_BUDGET[nyckel] = Budget(
            sokningar=_heltal("EFTERKONTROLL_SOK_PER_DYGN", 20),
            js_sidor=_heltal("EFTERKONTROLL_JS_PER_DYGN", 30),
        )
    return _DYGNETS_BUDGET[nyckel]


async def svep_kund(
    storage: Any, tenant_id: str, *, nu: datetime | None = None, nat: Nat | None = None
) -> dict[str, Any]:
    """Det dagliga svepet för en kund. Returnerar utfallet i siffror.

    Urvalet (storage.efterkontroll_urval): rader skapade de senaste
    FONSTER_DAGAR dygnen som aldrig kontrollerats, eller vars kontroll ska tas
    om (`omprova`), och som svepet skrivit färre än MAX_DAGLIGA gånger. De
    betalda stegen är av som standard (EFTERKONTROLL_BETALT_DAGLIGT)."""
    nu = nu or datetime.now(timezone.utc)
    tak = _heltal("EFTERKONTROLL_DAGSTAK", 20)
    midnatt = nu.replace(hour=0, minute=0, second=0, microsecond=0)
    kvar = tak - await storage.efterkontroll_antal_sedan(tenant_id, midnatt)
    ut: dict[str, Any] = {"klara": 0, "hittade": {"mejl": 0, "telefon": 0, "sajt": 0},
                          "kostnad": {"sokningar": 0, "js_sidor": 0}, "stangt": []}
    if kvar <= 0:
        return ut
    rader = await storage.efterkontroll_urval(
        tenant_id, aldre_an=nu - timedelta(days=OMPROVA_DAGAR), skapad_efter=nu - timedelta(days=FONSTER_DAGAR),
        limit=kvar, max_dagliga=MAX_DAGLIGA,
    )
    budget = _dygnsbudget(tenant_id, midnatt.date().isoformat())
    betalt = betalt_dagligt_pa()
    for rad in rader:
        utfall = await kontrollera_rad(
            storage, tenant_id, rad, typ=rad["typ"], nar="dagligt", budget=budget, nat=nat, betalt=betalt
        )
        if utfall is None:
            continue
        ut["klara"] += 1
        _rakna(ut, utfall)
    return ut


def _dagligt_ska_kora(dag: str) -> bool:
    return aktiv() and _heltal("EFTERKONTROLL_DAGSTAK", 20) > 0 and _SENAST_DAG[0] != dag


def _ar_demo(tenant_id: str) -> bool:
    """Demokunderna (Nordlys Handel bakom demonyckeln och den publika demon)
    får inget dagligt svep: inga riktiga leads, bara kostnad."""
    from ..config import DEFAULT_TENANT_ID, PUBLIC_DEMO_TENANT_ID

    return str(tenant_id) in (DEFAULT_TENANT_ID, PUBLIC_DEMO_TENANT_ID)


async def dagligt_svep(app_state: Any, *, nu: datetime | None = None, nat: Nat | None = None) -> dict[str, Any] | None:
    """Det dagliga svepet över alla kunder, högst en gång per dygn och
    process; dagstaket per kund räknas i databasen och överlever därför en
    omstart. EFTERKONTROLL_DAGSTAK=0 eller LEADS_EFTERKONTROLL tom stänger av.

    Körs bara i main: development är en spegel som skrivs över av synken, och
    svepet hade kostat där utan att något stod kvar (samma grind som
    autopiloten). Kunder som är pausade eller avstängda, kunder i testläge
    och demokunderna hoppas över. En kund som fallerar loggas, och nästa tas.
    Kastar aldrig."""
    from .. import testlage

    nu = nu or datetime.now(timezone.utc)
    dag = nu.date().isoformat()
    if not _dagligt_ska_kora(dag):
        return None
    _SENAST_DAG[0] = dag
    storage = app_state.storage
    resultat: dict[str, Any] = {}
    try:
        if await storage.spegel_info():
            return None
        kunder = await storage.list_tenants()
    except Exception:  # noqa: BLE001
        logger.exception("Efterkontrollens dagliga svep kunde inte läsa kunderna.")
        return None
    for tenant in kunder:
        tid = tenant["id"]
        try:
            if (
                tenant.get("active") is False or _ar_demo(tid)
                or await testlage.ar_testlage(storage, tid, slug=tenant.get("slug"))
            ):
                continue
            ut = await svep_kund(storage, tid, nu=nu, nat=nat)
        except Exception:  # noqa: BLE001 — en kund stoppar inte de andra
            logger.exception("Efterkontrollens dagliga svep föll för %s.", tid)
            continue
        if ut["klara"]:
            resultat[tid] = ut
    if resultat:
        logger.info("Efterkontrollens dagliga svep: %s", resultat)
    return resultat


#: Det dagliga svepet som pågår i den här processen.
_DAGLIGT: list[asyncio.Task | None] = [None]


def starta_dagligt_svep(app_state: Any) -> None:
    """Leads-städarens krok (jobs/stadare.py), varje varv. Startar svepet i en
    egen uppgift när dygnet är nytt, så att städarens varv (väckningen av
    stillastående körningar) aldrig väntar på det."""
    dag = datetime.now(timezone.utc).date().isoformat()
    pagar = _DAGLIGT[0]
    if (pagar is not None and not pagar.done()) or not _dagligt_ska_kora(dag):
        return
    from .. import omfang

    _DAGLIGT[0] = asyncio.create_task(omfang.bakgrund(dagligt_svep(app_state)))
