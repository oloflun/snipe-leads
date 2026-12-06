"""Inlägg på bolagets egen LinkedIn-sida via Apify (planen P9, tillägg D punkt 3–5).

BYGGT MEN AVSLAGET. Brytaren är kundens riktade inställning `linkedin_inlagg`
(`storage.base.RIKTADE_INSTALLNINGAR`): kundens egen sparning kan inte slå på den, och
ingen kod i appen sätter den. Den kräver också miljöns `APIFY_API_TOKEN`, som inte finns.
Underlaget och det som måste ändras innan den slås på: `docs/plan-buddy/apify.md`.

Det adaptern gör, och inget annat:

* hittar bolagets LinkedIn-bolagssida i det material researchen REDAN har hämtat från
  bolagets egen sajt (`linkedin_sida`). Ingen sökning, ingen ny hämtning, och bara en
  bolagssida (`/company/`); personprofiler (`/in/`) godtas aldrig;
* frågar Apifys skrapare om sidans senaste inlägg, ett anrop per bolag, med ett tak för
  det som debiteras (`maxItems`, `maxTotalChargeUsd`);
* behåller bara bolagets egna inlägg (inga delningar) från de senaste 90 dagarna, som
  rubrik (första meningen, högst 160 tecken), datum och länk. Text i övrigt, författare,
  omnämnanden, kommentarer och reaktioner sparas aldrig.

Taken: en fråga per bolag och svar (cachen i `handelser`, 30 dagar), `TAK_PER_KORNING`
frågor per körning och `TAK_PER_DYGN` per kund och dygn (räknaren i `leads_sidcache`).
Anropet räknas i skrapkontexten som en betald källa.

Adaptern anropar ALDRIG LinkedIn själv och använder aldrig ScrapeGraph. Det enda den
anropar är Apifys API (`APIFY_BAS`), och bara från `_natet`, som testerna ersätter.
"""

from __future__ import annotations

import logging
import os
import re
from datetime import date, datetime, timedelta, timezone
from typing import Any, Awaitable, Callable
from urllib.parse import urlsplit

logger = logging.getLogger("snajp-support.leads.apify")

#: Kundens riktade inställning (RIKTADE_INSTALLNINGAR). Av som standard.
BRYTARE = "linkedin_inlagg"
NYCKEL_ENV = "APIFY_API_TOKEN"
AKTOR_ENV = "APIFY_LINKEDIN_AKTOR"
#: Förvalet (docs/plan-buddy/apify.md avsnitt 1): billigast per inlägg, tar bara bolagssidor.
STANDARDAKTOR = "curly/linkedin-company-posts-scraper"
APIFY_BAS = "https://api.apify.com/v2/actors"

MAX_INLAGG = 10
#: Högst så här mycket debiteras per anrop (MAX_INLAGG à 0,0005 USD, med marginal).
MAX_KOSTNAD_USD = 0.01
MAX_ALDER = timedelta(days=90)
RUBRIK_TECKEN = 160
TAK_PER_KORNING = 10
TAK_PER_DYGN = 25
#: Skrapkontextens fas för taket per körning.
FAS = "apify"
_DYGNSNYCKEL = "apify-dygn#"

Klient = Callable[[str, dict[str, str], dict[str, Any]], Awaitable[tuple[int, Any]]]

_BOLAGSSIDA = re.compile(
    r"https?://(?:[a-z]{2,3}\.)?(?:www\.)?linkedin\.com/company/([A-Za-z0-9\-_%.]+)", re.I
)


def nyckel() -> str:
    return os.environ.get(NYCKEL_ENV, "").strip()


def aktor() -> str:
    return os.environ.get(AKTOR_ENV, "").strip() or STANDARDAKTOR


async def saknas(storage: Any, tenant_id: str) -> list[str]:
    """De krav som inte är uppfyllda, i ordningen brytare, nyckel. Tom lista = Apify får
    frågas för kunden."""
    installningar = await storage.get_agent_settings(tenant_id, agent_type="leads") or {}
    ut = []
    if installningar.get(BRYTARE) is not True:
        ut.append("brytare")
    if not nyckel():
        ut.append("nyckel")
    return ut


def linkedin_sida(material: str | None) -> str | None:
    """Bolagets LinkedIn-bolagssida ur sajtens redan hämtade material, eller None. Bara
    `/company/<namn>`, och bara när sajten länkar till EN sådan sida (en koncern som länkar
    till flera väljer ingen)."""
    if not material:
        return None
    namn = {m.group(1).rstrip(".").lower() for m in _BOLAGSSIDA.finditer(material)}
    namn.discard("")
    if len(namn) != 1:
        return None
    return f"https://www.linkedin.com/company/{namn.pop()}/"


def anrop(sida: str, *, aktor_namn: str, nyckel: str) -> tuple[str, dict[str, str], dict[str, Any]]:
    """Adressen, huvudena och kroppen för en synkron körning av skraparen
    (`run-sync-get-dataset-items`). Kroppen följer skraparens egen indata; båda de kända
    formaten (docs/plan-buddy/apify.md avsnitt 1)."""
    agare, _, namn = aktor_namn.partition("/")
    url = (
        f"{APIFY_BAS}/{agare}~{namn}/run-sync-get-dataset-items"
        f"?maxItems={MAX_INLAGG}&maxTotalChargeUsd={MAX_KOSTNAD_USD}"
    )
    huvuden = {"Authorization": f"Bearer {nyckel}", "Content-Type": "application/json"}
    if agare == "harvestapi":
        kropp: dict[str, Any] = {
            "targetUrls": [sida], "maxPosts": MAX_INLAGG, "includeReposts": False,
            "includeQuotePosts": False, "scrapeReactions": False, "scrapeComments": False,
        }
    else:
        kropp = {"companies": [sida], "maxResultsPerUrl": MAX_INLAGG}
    return url, huvuden, kropp


def _forsta_mening(text: str) -> str:
    ren = " ".join(text.split())
    m = re.match(r"(.+?[.!?])(\s|$)", ren)
    mening = m.group(1) if m else ren
    if len(mening) > RUBRIK_TECKEN:
        mening = mening[: RUBRIK_TECKEN - 1].rstrip() + "…"
    return mening


def _ar_linkedin_adress(url: str) -> bool:
    host = (urlsplit(url).hostname or "").lower()
    return host == "linkedin.com" or host.endswith(".linkedin.com")


def _datum(varde: Any) -> str | None:
    if isinstance(varde, dict):
        varde = varde.get("date") or varde.get("timestamp")
    if isinstance(varde, (int, float)):
        try:
            return datetime.fromtimestamp(varde / (1000 if varde > 1e11 else 1), tz=timezone.utc).date().isoformat()
        except (OverflowError, OSError, ValueError):
            return None
    if isinstance(varde, str) and len(varde) >= 10:
        try:
            return date.fromisoformat(varde[:10]).isoformat()
        except ValueError:
            return None
    return None


def tolka(svar: Any, *, idag: date | None = None) -> list[Any]:
    """Bolagets egna inlägg ur skraparens svar, som händelser. Läser båda formaten:
    `text`/`published_at`/`post_url`/`is_repost` och `content`/`postedAt`/`linkedinUrl`.
    En delning, ett inlägg utan länk eller datum, eller äldre än 90 dagar kastas."""
    from .handelser import Handelse

    if not isinstance(svar, list):
        return []
    idag = idag or date.today()
    ut = []
    for post in svar:
        if not isinstance(post, dict):
            continue
        if post.get("is_repost") or post.get("isRepost") or post.get("original_author") or post.get("repostedBy"):
            continue
        text = post.get("text") or post.get("content")
        lank = post.get("post_url") or post.get("linkedinUrl") or post.get("url")
        datum = _datum(post.get("published_at") or post.get("postedAt"))
        if not (isinstance(text, str) and text.strip() and isinstance(lank, str) and _ar_linkedin_adress(lank)):
            continue
        if not datum or date.fromisoformat(datum) < idag - MAX_ALDER:
            continue
        ut.append(Handelse(typ="linkedin", rubrik=_forsta_mening(text), datum=datum, adress=lank, kalla="apify"))
    return ut


async def _dygnets_anrop(storage: Any, tenant_id: str, idag: date) -> int:
    rad = await storage.get_sidcache(tenant_id, f"{_DYGNSNYCKEL}{idag.isoformat()}")
    try:
        return int((rad or {}).get("innehall") or 0)
    except ValueError:
        return 0


class LinkedinInlagg:
    """Händelsekällan (handelser.Kalla). Betald: räknas mot körningens tak."""

    namn = "apify"
    betald = True
    #: Skrapkontextens fas: körningens tak räknas för sig (TAK_PER_KORNING).
    fas = FAS

    def __init__(self, sida: str, storage: Any, tenant_id: str, *, klient: Klient | None = None, idag: date | None = None):
        self.sida = sida
        self.storage = storage
        self.tenant_id = tenant_id
        self.klient = klient
        self.idag = idag or date.today()

    async def hamta(self, bolag: dict[str, Any]) -> list[Any]:
        from .. import sidhamtning
        from .handelser import HoppaOver

        if await saknas(self.storage, self.tenant_id):
            raise HoppaOver("brytaren eller nyckeln saknas")
        # handelser._fran_kalla har redan räknat det här anropet i fasen FAS.
        kontext = sidhamtning.aktuell()
        if kontext is not None and kontext.anrop.get(FAS, 0) > TAK_PER_KORNING:
            raise HoppaOver("körningens tak")
        anropade = await _dygnets_anrop(self.storage, self.tenant_id, self.idag)
        if anropade >= TAK_PER_DYGN:
            raise HoppaOver("dygnets tak")
        # Räknas före anropet: ett anrop som faller kan ändå ha debiterats.
        await self.storage.put_sidcache(
            self.tenant_id, f"{_DYGNSNYCKEL}{self.idag.isoformat()}", innehall=str(anropade + 1), fel=None
        )
        url, huvuden, kropp = anrop(self.sida, aktor_namn=aktor(), nyckel=nyckel())
        status, svar = await (self.klient or _natet)(url, huvuden, kropp)
        if status not in (200, 201):
            # 402 (planens gräns), 408 (300 sekunder), 429: inget sparas.
            logger.info("Apify svarade %s för ett bolag hos %s.", status, self.tenant_id)
            raise RuntimeError(f"Apify {status}")
        return tolka(svar, idag=self.idag)


async def _natet(url: str, huvuden: dict[str, str], kropp: dict[str, Any]) -> tuple[int, Any]:
    """Det riktiga anropet. Används inte förrän brytaren slås på; testerna ersätter det."""
    import httpx

    if not url.startswith(APIFY_BAS + "/"):
        raise ValueError("Adaptern anropar bara Apifys API.")
    async with httpx.AsyncClient(timeout=310) as http:
        svar = await http.post(url, headers=huvuden, json=kropp)
    try:
        return svar.status_code, svar.json()
    except ValueError:
        return svar.status_code, None
