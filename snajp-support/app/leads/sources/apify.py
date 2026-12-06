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
frågor per körning och `TAK_PER_DYGN` per kund och dygn, tagna atomiskt i `leads_sidcache`
av händelsekedjan (granskningen S3). Anropet räknas i kontextens fas `apify`, utanför
ScrapeGraphs tak.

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
#: Högst så här länge väntar researchjobbet på Apify (granskningen P9, småsak 4); skraparen
#: får själv stanna strax före (`timeout` i anropet), så att inget debiteras efter svaret.
TIDSGRANS_S = 60
APIFY_TIDSGRANS_S = 50
RUBRIK_TECKEN = 160
TAK_PER_KORNING = 10
TAK_PER_DYGN = 25
#: Skrapkontextens fas (räknaren i körningens liggare och i taknycklarna).
FAS = "apify"

Klient = Callable[[str, dict[str, str], dict[str, Any]], Awaitable[tuple[int, Any]]]

#: En bolagssida: namnet är LinkedIns sidnamn (bokstäver, siffror, bindestreck) och slutar
#: där adressen slutar. Ett namn med %-kodning eller punkter (en kodad väg, t.ex. till
#: /in/) matchar inte alls (granskningen P9, småsak 2).
_BOLAGSSIDA = re.compile(
    r"https?://(?:[a-z]{2,3}\.)?(?:www\.)?linkedin\.com/company/([A-Za-z0-9-]+)(?=[/?#\s\"'<>),;\]]|\.(?:\s|$)|$)", re.I
)
_TRANSLIT = str.maketrans({"å": "a", "ä": "a", "ö": "o", "é": "e", "ü": "u"})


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


def _kompakt(text: str | None) -> str:
    return re.sub(r"[^a-z0-9]", "", str(text or "").casefold().translate(_TRANSLIT))


def _liknar_bolaget(sidnamn: str, bolag: dict[str, Any]) -> bool:
    """Liknar sidnamnet bolagets namn eller domän? En webbyrås sida i sajtens fot ("Byggd
    av Byrån") gör det inte, och väljs aldrig (granskningen P9, småsak 3)."""
    from ..tilltal import kortnamn

    sida = _kompakt(sidnamn)
    vard = (urlsplit(str(bolag.get("website") or "")).hostname or "").lower().removeprefix("www.")
    kandidater = {_kompakt(kortnamn(bolag.get("company_name"))), _kompakt(vard.rsplit(".", 1)[0] if "." in vard else "")}
    return any(len(k) >= 3 and len(sida) >= 3 and (k in sida or sida in k) for k in kandidater if k)


def linkedin_sida(material: str | None, bolag: dict[str, Any]) -> str | None:
    """Bolagets LinkedIn-bolagssida ur sajtens redan hämtade material, eller None. Bara
    `/company/<namn>`, bara en sida vars namn liknar bolagets namn eller domän, och bara
    när det är EN sådan sida (en koncern som länkar till flera väljer ingen)."""
    if not material:
        return None
    namn = {m.group(1).lower() for m in _BOLAGSSIDA.finditer(material)}
    namn = {n for n in namn if n and _liknar_bolaget(n, bolag)}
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
        f"?maxItems={MAX_INLAGG}&maxTotalChargeUsd={MAX_KOSTNAD_USD}&timeout={APIFY_TIDSGRANS_S}"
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


class LinkedinInlagg:
    """Händelsekällan (handelser.Kalla). Betald: egna tak per körning och per kund och
    dygn, som händelsekedjan tar atomiskt före anropet (handelser._ta_platser), och en
    grind (brytare, nyckel) som prövas före cachen."""

    namn = "apify"
    betald = True
    #: Kontextens räknare, utanför ScrapeGraphs tak (sidhamtning.UTANFOR_SCRAPEGRAPH).
    fas = FAS
    tak_per_korning = TAK_PER_KORNING
    tak_per_dygn = TAK_PER_DYGN

    def __init__(self, sida: str, *, klient: Klient | None = None, idag: date | None = None):
        self.sida = sida
        self.klient = klient
        self.idag = idag or date.today()

    async def grind(self, storage: Any, tenant_id: str) -> str | None:
        saknade = await saknas(storage, tenant_id)
        if "brytare" in saknade:
            return "avstangt"
        return "nyckel_saknas" if saknade else None

    async def hamta(self, bolag: dict[str, Any]) -> list[Any]:
        url, huvuden, kropp = anrop(self.sida, aktor_namn=aktor(), nyckel=nyckel())
        status, svar = await (self.klient or _natet)(url, huvuden, kropp)
        if status not in (200, 201):
            # 402 (planens gräns), 408 (tidsgränsen), 429: inget sparas.
            from .handelser import Kallfel

            logger.info("Apify svarade %s för ett bolag.", status)
            raise Kallfel("kredit_slut" if status == 402 else "fel", f"Apify {status}")
        return tolka(svar, idag=self.idag)


async def _natet(url: str, huvuden: dict[str, str], kropp: dict[str, Any]) -> tuple[int, Any]:
    """Det riktiga anropet. Används inte förrän brytaren slås på; testerna ersätter det."""
    import httpx

    if not url.startswith(APIFY_BAS + "/"):
        raise ValueError("Adaptern anropar bara Apifys API.")
    async with httpx.AsyncClient(timeout=TIDSGRANS_S) as http:
        svar = await http.post(url, headers=huvuden, json=kropp)
    try:
        return svar.status_code, svar.json()
    except ValueError:
        return svar.status_code, None
