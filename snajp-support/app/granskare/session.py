"""Granskarsessionen: en biljett till kundens sida, bara för läsning (uppgift 2.1).

## Vad biljetten är

Backenden utfärdar en biljett för ETT ärende och den arbetsyta ärendet gäller. Biljetten
gäller i tio minuter och kan lösas in en gång. Webben löser in den åt granskarens
webbläsare (`app/api/granskare/session/route.ts`) och får en sessionsnyckel, som slutar
gälla samtidigt som biljetten. Sessionsnyckeln är den nyckel webben sedan skickar till
backenden i stället för kundens egen (`X-API-Key`), så att granskaren aldrig bär kundens
nyckel. Backenden släpper bara igenom läsningar med den (`app/api/deps.py`), och bara hos
ärendets kund: kunden kommer ur raden, aldrig ur anropet.

## Varför två nycklar och inte en

Biljetten lämnas från backenden till fångsttjänsten och därifrån till webben, och kan
därför ha setts av fler led än webbläsaren som använder sessionen. Att den bara kan lösas
in en gång gör att en kopia av den är värdelös efter inlösningen. Sessionen lever bara i
granskarens webbläsare som en httpOnly-kaka.

## Raden i kundens åtkomstlogg (uppgift 2.6)

Varje inlöst biljett är ett besök hos kunden och ger en rad i åtkomstloggen, i kanalen
`granskare` (migration 216): kunden, ärendet och ärendets nummer, aldrig något ur ärendets
text. Granskarens läsningar med sessionen ger inga fler rader. Kunden ser en rad per
ärende, den senaste (`kundens_atkomstlogg`), och varje besök finns kvar internt. Går raden
inte att skriva blir det inget besök: inlösningen svarar som för en biljett som inte gäller.

## Rapportörens vy (resten av K2)

Granskaren ska fotografera det kunden såg, och jämförelsen mellan databasen och appen
(2.5) kräver samma rader. Sessionens läsningar får därför rapportörens roll och insyn
(`rapportoren`), lästa ur ärendet och registret vid varje läsning, aldrig ur rubrikerna
webben skickar och aldrig ur något fångsten skickar (`deps._satt_anvandaromfang`).
Skrivskyddet hänger inte på rollen: `deps._granskartenant` nekar varje skrivning före
vägen, och lagret vägrar skriva med märket satt. Ett ärende som anmäldes under en
plattformsadmins kundbesök får ingen biljett: det adminen såg finns inte hos någon av
kundens användare. Det granskarens vy ändå saknar står i `vyn.py`.

## Hemligheterna

Biljetten och sessionsnyckeln skrivs aldrig i en adress, en logg eller ett felmeddelande,
och bara deras sha256 sparas (migration 213). Funktionerna här loggar ingenting, och
felen säger aldrig vilket villkor som föll: en gammal, använd, okänd och felformad
biljett ger samma svar (INV-GRANSK-003).

## Brytaren

`GRANSKARE_PA` är av som standard. Av: ingen biljett utfärdas, ingen löses in och ingen
sessionsnyckel godtas, också en som utfärdats medan brytaren var på.
"""

from __future__ import annotations

import contextvars
import hashlib
import json
import re
import secrets
import uuid
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from typing import Any

from ..config import get_settings
from ..omfang import RUBRIK_ANVANDARE, RUBRIK_INSYN, RUBRIK_ROLL, Omfang, ur_rubriker
from ..roller import roll_ur

#: Hur länge en biljett och sessionen den ger gäller, räknat från utfärdandet.
GILTIGHET = timedelta(minutes=10)

#: Prefixen gör nycklarna igenkännbara: en sessionsnyckel kan aldrig tas för en kundnyckel
#: (`snajp_live_`), och en biljett godtas aldrig som en sessionsnyckel.
BILJETT_PREFIX = "snajp_gbilj_"
SESSION_PREFIX = "snajp_gsess_"

#: 32 slumpbyten i base64url utan utfyllnad ger 43 tecken.
_BILJETT_FORM = re.compile(r"^snajp_gbilj_[A-Za-z0-9_-]{43}$")
_SESSION_FORM = re.compile(r"^snajp_gsess_[A-Za-z0-9_-]{43}$")

#: Ärendets nummer i åtkomstloggens rad (`arende:F-XXXX`). Ett nummer i annan form skrivs inte.
_ARENDENUMMER = re.compile(r"^[A-Z]{1,3}-[0-9A-Z]{1,12}$")

#: Metoder som bara läser. Allt annat nekas med en granskarsession.
LASMETODER = frozenset({"GET", "HEAD", "OPTIONS"})

#: Felkoden när en granskarsession försöker skriva.
NEKAD_SKRIVNING = {
    "code": "granskare_las",
    "message": "The reviewer session can only read.",
    "meddelande": "Granskarens session får bara läsa.",
}

#: Felkoden när en granskarsession når CRM-API:ts adminomfång (`crm:admin`: webhooks och
#: deras hemliga adresser, anslutningarna). Granskaren får det aldrig, vilken roll
#: rapportören än har, och rapporten räknar det inte som kundens fel (`rapport.py`).
NEKAD_ADMIN = {
    "code": "granskare_admin",
    "message": "The reviewer session cannot open admin data.",
    "meddelande": "Granskarens session får inte öppna adminens uppgifter.",
}

#: Felkoderna som är granskarens egna spärrar och aldrig ett fel hos kunden.
EGNA_SPARRAR = frozenset({NEKAD_SKRIVNING["code"], NEKAD_ADMIN["code"]})

#: Samma svar för varje biljett eller session som inte gäller, oavsett varför.
GALLER_INTE = {
    "code": "biljetten_galler_inte",
    "message": "The ticket or session is not valid.",
    "meddelande": "Biljetten eller sessionen gäller inte.",
}


class GranskareAv(RuntimeError):
    """Brytaren GRANSKARE_PA är av."""


class BiljettNekad(ValueError):
    """Ingen biljett utfärdades. `skal` är en kod, aldrig något ur ärendet."""

    def __init__(self, skal: str) -> None:
        super().__init__(skal)
        self.skal = skal


def granskare_pa(settings: Any = None) -> bool:
    return bool(getattr(settings or get_settings(), "granskare_pa", False))


def _summa(varde: str) -> str:
    return hashlib.sha256(varde.encode()).hexdigest()


def ar_biljett(varde: object) -> bool:
    return isinstance(varde, str) and bool(_BILJETT_FORM.match(varde))


def ar_sessionsnyckel(varde: object) -> bool:
    return isinstance(varde, str) and bool(_SESSION_FORM.match(varde))


def far_anvandas(metod: str) -> bool:
    """Får en granskarsession göra ett anrop med metoden? Bara läsningar."""
    return str(metod or "").upper() in LASMETODER


#: Sant under en begäran med granskarens session. Några läsningar skriver när kunden själv
#: läser (de städar, stämmer av eller sparar något framräknat), och koden de går genom har
#: ingen `request`. Sätts av `deps._granskartenant` och nollas runt varje begäran
#: (`omfang.OmfangsMiddleware`), som omfånget.
_ENDAST_LASNING: contextvars.ContextVar[bool] = contextvars.ContextVar("granskare_endast_lasning", default=False)


def satt_endast_lasning(varde: bool) -> contextvars.Token[bool]:
    return _ENDAST_LASNING.set(bool(varde))


def nolla_endast_lasning(token: contextvars.Token[bool]) -> None:
    _ENDAST_LASNING.reset(token)


def endast_lasning() -> bool:
    """Går begäran med granskarens session? Då vägrar lagret självt varje skrivning
    (K1, `app/storage/lasskydd.py`), och läsningarna som annars skriver hoppar över det."""
    return _ENDAST_LASNING.get()


def _nu(nu: datetime | None) -> datetime:
    return nu if nu is not None else datetime.now(timezone.utc)


async def utfarda_biljett(
    storage: Any, *, arende_id: str, arbetsyta: str, settings: Any = None, nu: datetime | None = None
) -> str:
    """En ny biljett för ärendet och arbetsytan. Svarar med biljetten i klartext, som
    anroparen lämnar vidare till fångsttjänsten och aldrig loggar.

    Biljetten utfärdas bara när arbetsytan är ärendets (`kund_workspace_id`), ärendet inte
    är stängt och ärendets kund finns och är aktiv. Annars `BiljettNekad`."""
    if not granskare_pa(settings):
        raise GranskareAv("GRANSKARE_PA är av.")
    try:
        # Arbetsytan är ett id, aldrig en tom sträng som råkar stämma med ett tomt fält.
        uuid.UUID(str(arbetsyta or "").strip())
    except ValueError:
        raise BiljettNekad("annan_arbetsyta") from None
    arende = await storage.hamta_plattformsarende(str(arende_id))
    if not arende:
        raise BiljettNekad("arendet_saknas")
    if str(arende.get("kund_workspace_id") or "").lower() != str(arbetsyta or "").strip().lower():
        raise BiljettNekad("annan_arbetsyta")
    if arende.get("status") == "stangd":
        raise BiljettNekad("arendet_stangt")
    if arende.get("besok_av_admin"):
        # Anmält under en plattformsadmins kundbesök: det adminen såg kan kundens egna
        # användare inte se, och granskaren lånar bara en kundanvändares vy (K2).
        raise BiljettNekad("besok_av_admin")
    slug = str(arende.get("kund_tenant_slug") or "")
    if slug == str(getattr(settings or get_settings(), "hjalp_tenant_slug", "") or ""):
        # Hjälpens gemensamma kund delas av alla kunder och är aldrig ett ärendes kund.
        raise BiljettNekad("hjalpens_kund")
    kund = next((t for t in await storage.list_tenants() if t.get("slug") == slug and slug), None)
    if kund is None:
        raise BiljettNekad("kunden_saknas")
    biljett = BILJETT_PREFIX + secrets.token_urlsafe(32)
    await storage.skapa_granskarbiljett(
        arende_id=str(arende["id"]),
        tenant_id=str(kund["id"]),
        kund_workspace_id=str(arende["kund_workspace_id"]),
        kund_tenant_slug=slug,
        biljett_hash=_summa(biljett),
        giltig_till=_nu(nu) + GILTIGHET,
    )
    return biljett


def _ut(rad: dict[str, Any]) -> dict[str, Any]:
    """Det som får lämna lagret: aldrig summorna."""
    return {
        "biljett_id": str(rad["id"]),
        "arende_id": str(rad["arende_id"]),
        "tenant_id": str(rad["tenant_id"]),
        "kund_workspace_id": str(rad["kund_workspace_id"]),
        "kund_tenant_slug": str(rad["kund_tenant_slug"]),
        "giltig_till": rad["giltig_till"],
    }


async def losa_in(
    storage: Any, biljett: object, *, settings: Any = None, nu: datetime | None = None
) -> dict[str, Any] | None:
    """Löser in biljetten en gång och svarar med en ny sessionsnyckel (`session`) och vad
    den är bunden till. None för varje biljett som inte gäller: felformad, okänd, använd
    eller gammal. Inlösningen och villkoren prövas i samma skrivning, så att två samtidiga
    inlösningar av samma biljett ger en session."""
    if not granskare_pa(settings) or not ar_biljett(biljett):
        return None
    session = SESSION_PREFIX + secrets.token_urlsafe(32)
    rad = await storage.losa_in_granskarbiljett(
        biljett_hash=_summa(str(biljett)), session_hash=_summa(session), nu=_nu(nu)
    )
    if rad is None:
        return None
    try:
        await logga_besoket(storage, rad)
    except Exception:  # noqa: BLE001 - utan raden i kundens logg blir det inget besök
        return None
    return {**_ut(rad), "session": session}


async def logga_besoket(storage: Any, rad: dict[str, Any]) -> None:
    """Besökets rad i kundens åtkomstlogg: kunden ur biljetten, ärendet som `entity_id` och
    ärendets nummer som resurs. Kastar när raden inte gick att skriva."""
    arende = await storage.hamta_plattformsarende(str(rad["arende_id"]))
    if (arende or {}).get("besok_av_admin"):
        # En biljett för ett kundbesöks ärende utfärdas aldrig; finns en ändå blir det inget besök.
        raise BiljettNekad("besok_av_admin")
    nummer = str((arende or {}).get("nummer") or "")
    await storage.logga_adminatkomst(
        kanal="granskare",
        admin_user_id=None,
        tenant_id=str(rad["tenant_id"]),
        metod=None,
        resurs=f"arende:{nummer}" if _ARENDENUMMER.match(nummer) else "arende",
        entity_id=str(rad["arende_id"]),
    )


async def arbetsyta(storage: Any, sessionen: dict[str, Any]) -> dict[str, Any]:
    """Arbetsytan granskarens vy i webben ritar (K2, `lib/snajp/granskarvy.ts`): namnet,
    produkterna och tilläggen i ärendets arbetsyta, och bara när den hör till sessionens
    kund. Saknas raden ser granskaren mindre, aldrig mer: inget namn och tomma listor."""
    rad = await storage.hamta_granskarens_arbetsyta(
        tenant_id=str(sessionen["tenant_id"]), kund_workspace_id=str(sessionen["kund_workspace_id"])
    )
    if not rad:
        return {"namn": None, "produkter": [], "tillagg": []}
    namn = str(rad.get("name") or "").strip()
    return {
        "namn": namn or None,
        "produkter": [str(p) for p in rad.get("products") or []],
        "tillagg": [str(t) for t in rad.get("addons") or []],
    }


@dataclass(frozen=True)
class Rapportor:
    """Den som anmälde ärendet, som granskaren lånar vyn av (resten av K2): rolltabellens
    roll och insynen i ärendets arbetsyta, lästa ur registret vid varje läsning."""

    anvandare: str
    roll: str
    #: Säljarens och läsarens insyn som i webbens `Insyn`; None för ägare och admin.
    insyn: dict[str, Any] | None

    @property
    def omfang(self) -> Omfang:
        """Begärans omfång, byggt som `omfang.ur_rubriker` bygger det ur webbens rubriker,
        så att granskaren och rapportören filtreras av samma regel."""
        rubriker = {RUBRIK_ANVANDARE: self.anvandare, RUBRIK_ROLL: self.roll}
        if self.insyn is not None:
            rubriker[RUBRIK_INSYN] = json.dumps(
                {"produkter": self.insyn["produkter"], "tilldelade": self.insyn["tilldelade"],
                 "kor_iris": self.insyn["kor_iris"]}
            )
        # Utan användare (kan inte hända: rapportören är ärendets kolumn) läsaren utan insyn.
        return ur_rubriker(rubriker) or Omfang(anvandare="granskare", roll="lasare", produkter=frozenset())

    def ut(self) -> dict[str, Any]:
        """Det webbens tillstånd får: rollen och insynen, aldrig användarens id."""
        return {"roll": self.roll, "insyn": dict(self.insyn) if self.insyn is not None else None}


#: Insynen utan rad i `medlemsinsyn`: ingenting, som i webben (`INGEN_INSYN`) och i backenden.
_INGEN_INSYN = {"produkter": [], "tilldelade": False, "kor_iris": False}


async def rapportoren(storage: Any, sessionen: dict[str, Any]) -> Rapportor | None:
    """Ärendets rapportör i sessionens kund, ur ärendet och registret, aldrig ur anropet.

    - None när ärendet anmäldes under en plattformsadmins kundbesök: det finns ingen
      kundanvändares vy att låna, och sessionen gäller inte (biljetten utfärdas aldrig).
    - Står rapportören inte i ärendets arbetsyta hos sessionens kund (lämnat, flyttad, en
      annan kunds yta): läsarens roll utan insyn. Granskaren ser mindre, aldrig mer.
    - Annars rollen ur `profiles.role` och, för säljaren och läsaren, insynen ur
      `medlemsinsyn` (ingen rad: ingenting)."""
    rad = await storage.hamta_granskarens_rapportor(
        arende_id=str(sessionen["arende_id"]), tenant_id=str(sessionen["tenant_id"])
    )
    if rad is None or rad.get("besok_av_admin"):
        return None
    if rad.get("roll") is None:
        return Rapportor(anvandare=str(rad["anvandare"]), roll="lasare", insyn=dict(_INGEN_INSYN))
    roll = roll_ur(rad["roll"])
    if roll in ("agare", "admin"):
        return Rapportor(anvandare=str(rad["anvandare"]), roll=roll, insyn=None)
    rad_insyn = rad.get("insyn")
    if not isinstance(rad_insyn, dict):
        insyn = dict(_INGEN_INSYN)
    else:
        produkter = rad_insyn.get("produkter")
        insyn = {
            "produkter": None if produkter is None else [str(p) for p in produkter],
            "tilldelade": rad_insyn.get("bara_tilldelade") is True,
            "kor_iris": rad_insyn.get("far_kora_iris") is True,
        }
    return Rapportor(anvandare=str(rad["anvandare"]), roll=roll, insyn=insyn)


async def las_session(
    storage: Any, nyckel: object, *, settings: Any = None, nu: datetime | None = None
) -> dict[str, Any] | None:
    """Sessionen som nyckeln hör till, om den gäller. None annars, av vilket skäl som helst."""
    if not granskare_pa(settings) or not ar_sessionsnyckel(nyckel):
        return None
    rad = await storage.hamta_granskarsession(session_hash=_summa(str(nyckel)), nu=_nu(nu))
    return _ut(rad) if rad else None
