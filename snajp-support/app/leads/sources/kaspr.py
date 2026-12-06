"""Kaspr: en kontaktperson till ett lead ur en profiladress (planen P12).

Byggd men AV. Antons ord 2026-12-04: "Bygg ut infrastrukturen och förbered raderna i
integritetspolicyn, men vänta med att lägga till Kaspr som källa tills det är driftsatt
och provat i development." Underlaget, med källor och det som kan stoppa bygget, står
i docs/plan-buddy/p12.md.

## Vad modulen gör, och inte gör

* `anrop` bygger frågan exakt som Kasprs dokumentation säger (Stoplight, projektet
  "KASPR API", grenen main = version 2, `POST /profile/linkedin`), och ber bara om
  jobbadressen: `dataToGet` och `requiredData` är `["workEmail"]`. Telefon och direkt
  (privat) adress begärs aldrig, och kostar alltså inga krediter.
* `tolka` läser bara `professionalEmails` och `starryProfessionalEmail`. Kommer
  `personalEmails` eller `phones` med ändå läses de inte. En adress godtas bara när den
  ligger på bolagets egen domän (`discovery.ar_arbetsmejl`): bara jobbadresser, aldrig
  privata, och aldrig ett annat bolags.
* `berika` frågar bara när leadet saknar mejladress: bolagets egen sajt har företräde.
  Det som sparas är namn, roll och adress, plus källan `kaspr`, datumet och profilens
  adress (migration 203). Det gallras med prospektet.
* Profiladressen är bara ett värde som skickas till Kaspr. Modulen hämtar ingenting från
  LinkedIn, och ScrapeGraph används aldrig mot LinkedIn (sources/__init__.py: LinkedIn-
  profiler skrapas inte). VAR adressen ska komma ifrån är inte avgjort: frågan står
  överst i p12.md.

## Brytaren

Tre krav, alla måste vara uppfyllda (`saknas` säger vilka som inte är det):

* `brytare`: kundens `kaspr` i leadsinställningarna är exakt True. Av som standard.
* `nyckel`: miljöns `KASPR_API_KEY` finns.
* `policy`: kundens `kaspr_policy_bekraftad` är exakt True, alltså att kundens
  integritetspolicy nämner leverantörer av kontaktuppgifter (det nya kravet i
  beredskapen, se `BEREDSKAPSKRAV`).

Båda kundnycklarna står i `storage.base.RIKTADE_INSTALLNINGAR`: kundens egen sparning av
inställningarna skriver dem aldrig. Ingen väg i appen skriver dem i den här omgången
(tests/leads/test_kaspr.py håller det sant), så brytaren går inte att slå på i
gränssnittet.

Ingenting i leadskedjan anropar `berika` ännu. Det kopplas in när Anton sagt ja och
frågorna i p12.md är besvarade.
"""

from __future__ import annotations

import logging
import os
import re
from dataclasses import dataclass
from datetime import datetime, timezone
from typing import Any, Awaitable, Callable
from urllib.parse import urlsplit

logger = logging.getLogger("snajp-support.leads.kaspr")

#: Källans namn på prospektet (`prospects.kontakt_kalla`, migration 203).
KALLA = "kaspr"

#: Kundens brytare och policykravet: riktade inställningar (storage.base.RIKTADE_INSTALLNINGAR).
BRYTARE = "kaspr"
POLICYKRAV = "kaspr_policy_bekraftad"

#: Miljöns nyckel. Läses vid varje fråga och skrivs aldrig ut.
NYCKEL_MILJO = "KASPR_API_KEY"

# Ur dokumentationen (docs/plan-buddy/p12.md § 1, läst 2026-12-06).
_BAS = "https://api.developers.kaspr.io"
_PROFILVAG = "/profile/linkedin"
_VERSION = "v2.0"
_DATA = ["workEmail"]

#: Kravet i beredskapen (P1, spår A: app/leads/beredskap.py:KRAV) i samma form som de andra,
#: så att det läggs in där när grenarna möts (p12.md, krav vid sammanslagningen).
BEREDSKAPSKRAV: dict[str, Any] = {
    "nyckel": "policy_kontaktleverantor",
    "slag": "krav",
    "stoppar": None,
    "rubrik": (
        "Integritetspolicyn nämner leverantörer av kontaktuppgifter",
        "The privacy policy names providers of contact details",
    ),
    "atgard": (
        "Lägg till raden om leverantörer av kontaktuppgifter i er policy",
        "Add the line about providers of contact details to your policy",
    ),
    "sektion": "foretaget",
    "atgardas_av": "kund",
    "falt": "policy_url",
}


@dataclass(frozen=True)
class Kontakt:
    namn: str | None
    roll: str | None
    epost: str


#: Ett anrop mot nätet: (url, huvuden, kropp) → (status, json eller None). Testerna ger en stubbe.
Klient = Callable[[str, dict[str, str], dict[str, Any]], Awaitable[tuple[int, Any]]]


def nyckel() -> str:
    return os.environ.get(NYCKEL_MILJO, "").strip()


_PROFIL = re.compile(r"^/in/[^/?#]+/?$")


def giltig_profil(adress: str) -> bool:
    """En personprofil på LinkedIn (`/in/<namn>`). Kaspr tar varken Sales Navigator eller
    bolagssidor. Adressen öppnas aldrig, den skickas bara vidare."""
    try:
        delar = urlsplit(str(adress or "").strip())
    except ValueError:
        return False
    vard = (delar.hostname or "").lower()
    return (
        delar.scheme == "https"
        and (vard == "linkedin.com" or vard.endswith(".linkedin.com"))
        and bool(_PROFIL.match(delar.path))
    )


def anrop(profil_url: str, namn: str, *, nyckel: str) -> tuple[str, dict[str, str], dict[str, Any]]:
    """Frågan till `POST /profile/linkedin`, version 2. Bara jobbadressen begärs, och bara
    ett svar som har en kostar något (`requiredData`)."""
    if not giltig_profil(profil_url):
        raise ValueError("Kaspr tar bara en personprofil på LinkedIn (/in/…).")
    huvuden = {
        "authorization": f"Bearer {nyckel}",
        "accept-version": _VERSION,
        "Content-Type": "application/json",
    }
    kropp = {"id": profil_url.strip(), "name": namn.strip(), "dataToGet": list(_DATA), "requiredData": list(_DATA)}
    return _BAS + _PROFILVAG, huvuden, kropp


def _strang(v: Any) -> str | None:
    return v.strip() if isinstance(v, str) and v.strip() else None


#: Webbhotell och byggare som ger bolaget en underdomän. En sådan sajt säger inget om
#: vilken domän bolagets adresser har, och ar_arbetsmejl godtar en adress på
#: överdomänen (kim@wixsite.com för bolaget.wixsite.com).
_WEBBHOTELL = (
    "wixsite.com", "squarespace.com", "business.site", "webnode.se", "webnode.com", "wordpress.com",
    "blogspot.com", "weebly.com", "jimdosite.com", "netlify.app", "vercel.app", "github.io", "one.com",
)


def tolka(svar: Any, *, webb: str | None) -> Kontakt | None:
    """Kontakten ur svaret, eller None. Bara `professionalEmails` och
    `starryProfessionalEmail` läses, och bara en personlig jobbadress på bolagets egen
    domän godtas. Utan känd webbplats går en adress inte att knyta till bolaget, och då
    används den inte.

    Granskningen 2026-12-06 (K3): en funktionsadress (info@, kontakt@), en HR-,
    ekonomi-, jobb- eller robotadress (discovery.ar_saljadress, regel 10 och 13) och en
    katalog- eller plattformsdomän som "bolagets webbplats" (webbrevision.ar_katalog,
    sociala medier) godtas aldrig: Kaspr ska ge en person, inget annat."""
    from ..discovery import _SKRAPDOMANER, ar_arbetsmejl, ar_saljadress
    from ..webbrevision import ar_katalog, doman
    from .base import Prospect

    if not webb or not isinstance(svar, dict) or not isinstance(svar.get("profile"), dict):
        return None
    plattformar = (*_SKRAPDOMANER, *_WEBBHOTELL)
    if ar_katalog(webb) or any(doman(webb) == d or doman(webb).endswith("." + d) for d in plattformar):
        return None
    profil = svar["profile"]
    lista = profil.get("professionalEmails")
    if lista is not None and not isinstance(lista, list):
        return None
    # Kasprs egen rangordning först (`starry…`), sedan listan i ordning.
    kandidater = [_strang(profil.get("starryProfessionalEmail")), *[_strang(v) for v in (lista or [])]]
    for epost in kandidater:
        if (
            epost
            and ar_arbetsmejl(epost, webb=webb)
            and ar_saljadress(epost)
            and Prospect(company_name="", contact_email=epost).epost_ar_personlig
        ):
            return Kontakt(namn=_strang(profil.get("name")), roll=_strang(profil.get("title")), epost=epost.lower())
    return None


async def saknas(storage: Any, tenant_id: str) -> list[str]:
    """De krav som inte är uppfyllda, i ordningen brytare, nyckel, policy. Tom lista =
    Kaspr får frågas för kunden."""
    installningar = await storage.get_agent_settings(tenant_id, agent_type="leads") or {}
    ut = []
    if installningar.get(BRYTARE) is not True:
        ut.append("brytare")
    if not nyckel():
        ut.append("nyckel")
    if installningar.get(POLICYKRAV) is not True:
        ut.append("policy")
    return ut


async def berika(
    storage: Any,
    tenant_id: str,
    prospect_id: str,
    *,
    profil_url: str,
    namn: str,
    klient: Klient | None = None,
    nu: datetime | None = None,
) -> dict[str, Any] | None:
    """Frågar Kaspr om leadets kontakt och sparar den med källan. None när inget frågades
    eller inget användbart kom tillbaka; då är prospektet orört."""
    from ... import testlage
    from ..forfilter import ar_enskild_firma

    prospekt = await storage.get_prospect(tenant_id, prospect_id)
    if not prospekt or prospekt.get("contact_email"):
        return None  # bolagets egen sajt (eller registret) har företräde
    # Varje fråga kostar en kredit, och ett lead som inte får kontaktas ska inte
    # frågas om (granskningen 2026-12-06): testleads och exempel, spärrade leads
    # och enskilda firmor (marknadsföringslagen 19 §, forfilter.ar_enskild_firma).
    if prospekt.get("origin") in ("test", "example") or prospekt.get("is_test"):
        return None
    if prospekt.get("status") == "suppressed" or ar_enskild_firma(prospekt.get("orgnr")):
        return None
    if await saknas(storage, tenant_id):
        return None
    if await testlage.ar_testlage(storage, tenant_id):
        return None  # testläget (app/testlage.py) startar inget som kostar
    url, huvuden, kropp = anrop(profil_url, namn, nyckel=nyckel())
    status, svar = await (klient or _natet)(url, huvuden, kropp)
    if status != 200:
        # 402 (krediterna slut), 429 (för många frågor), 404: inget sparas, inget görs om.
        logger.info("Kaspr svarade %s för ett lead hos %s; ingen kontakt sparad.", status, tenant_id)
        return None
    kontakt = tolka(svar, webb=prospekt.get("website"))
    if kontakt is None:
        return None
    if kontakt.epost.casefold() in await storage.list_suppressions(tenant_id):
        return None  # adressen har avregistrerat sig hos kunden: sparas inte
    return await storage.update_prospect(
        tenant_id,
        prospect_id,
        contact_email=kontakt.epost,
        contact_name=kontakt.namn,
        contact_role=kontakt.roll,
        kontakt_kalla=KALLA,
        kontakt_hamtad_at=nu or datetime.now(timezone.utc),
        kontakt_profil_url=profil_url.strip(),
    )


async def _natet(url: str, huvuden: dict[str, str], kropp: dict[str, Any]) -> tuple[int, Any]:
    """Det riktiga anropet. Används inte förrän brytaren slås på; provas i development
    med ett fåtal profiler när nyckeln finns (instruktionen, tillägg C)."""
    import httpx

    async with httpx.AsyncClient(timeout=20) as http:
        svar = await http.post(url, headers=huvuden, json=kropp)
    try:
        return svar.status_code, svar.json()
    except ValueError:
        return svar.status_code, None
