"""Tenant-specifik kunskapsbas: varje kundföretag läser och fyller sin egen.

Embeddings beräknas vid inläggning om en riktig OpenAI-nyckel finns; annars
lämnas kolumnen tom och sökningen faller tillbaka på fulltext/nyckelord.
"""

import asyncio
import base64
import logging
import os
import re
from collections.abc import Iterable
from datetime import datetime, timedelta, timezone
from urllib.parse import urlparse

from fastapi import APIRouter, Depends, HTTPException, Request

from ..config import get_settings
from ..kunskapsluckor import titelnyckel
from . import rate_limit_db
from .deps import require_tenant
from .schemas import (
    KbArticleRequest,
    KbExtraheraRequest,
    KbForslagBeslutRequest,
    KbForslagChattRequest,
    KbSaljProduktRequest,
    KbSkannaRequest,
    KbStartfelRequest,
)
from .. import omfang

router = APIRouter()
logger = logging.getLogger(__name__)

#: Skanningar per tenant och timme (rate_limit_db:s fönster). En skanning är
#: högst MAX_LLM_ANROP modellanrop plus tjugo sidhämtningar — taket är till för
#: en kund som trycker om och om igen, inte för normal användning.
SKANNINGAR_PER_TIMME = 5
SKANNING = "kb_skanning"

#: Enskilda sidor per tenant och timme (P7: Lägg till sida och Hämta om). Varje
#: adress räknas, och taket prövas mot det som redan hämtats plus det som begärs.
SIDOR_PER_TIMME = 30
SIDA = "kb_sida"

#: JavaScript-reservens anrop per tenant och dygn (kb_skanning.KB_JS_PER_DYGN).
KB_JS = "kb_js"

#: Referenser till pågående skanningar, så att skräpsamlaren inte tar en
#: uppgift som bara event-loopen håller i (asyncio.create_task är svag).
_pagaende: set[asyncio.Task] = set()

#: Taket är på de AVKODADE bytesen, ~8 MB enligt planen (Fas 5.5). Schemat
#: begränsar redan den råa strängen (base64-påslaget är ~4/3), det här är den
#: exakta kontrollen efter avkodning.
MAX_PDF_BYTES = 8 * 1024 * 1024

#: Under den här snittlängden per sida räknas textlagret som glest — typiskt
#: en skannad eller bildbaserad PDF där pypdf bara fångar enstaka artefakter
#: i stället för löptext. Talet är inte en exakt vetenskap, men en riktig
#: brödtext ligger på hundratals tecken per sida, en tom sida på noll.
GLEST_TROSKEL_TECKEN_PER_SIDA = 20


def _fel(status: int, kod: str, sv: str, en: str, **falt) -> HTTPException:
    """Ett nekande med en stabil kod bredvid meningen (granskningen 2026-12-05,
    2.8). Gränssnittet väljer text på `kod`; meningen är reserven. Värden som
    annars bakats in i meningen (värden, adresser, tak) står som egna fält.
    Samma form som de nyare vägarna (app/api/kalenderkoppling.py)."""
    return HTTPException(
        status_code=status,
        detail={"kod": kod, "code": kod, "message": sv, "message_en": en, "meddelande": sv, **falt},
    )


def _dekoda_data_url(data_url: str) -> tuple[str, bytes]:
    """`data:<mimetyp>;base64,<data>` till (mimetyp, bytes).

    Kastar ValueError på allt som inte har den formen, i stället för att
    krascha djupare i base64-avkodningen med ett meddelande ingen förstår.
    """
    if not data_url.startswith("data:") or "," not in data_url:
        raise ValueError("filen är inte en data-URL")
    header, _, encoded = data_url.partition(",")
    if ";base64" not in header:
        raise ValueError("data-URL:en saknar base64-kodning")
    mimetyp = header[len("data:") :].split(";", 1)[0] or "application/octet-stream"
    try:
        data = base64.b64decode(encoded, validate=True)
    except Exception as orsak:  # noqa: BLE001 — base64 kastar flera olika typer
        raise ValueError("filens innehåll gick inte att avkoda") from orsak
    return mimetyp, data


@router.get("/api/kb")
async def list_kb(request: Request, tenant: dict = Depends(require_tenant)) -> dict:
    articles = await request.app.state.storage.list_kb(tenant["tenant_id"])
    return {"tenant_name": tenant["tenant_name"], "articles": articles}


@router.post("/api/kb", status_code=201)
async def add_kb_articles(
    request: Request, payload: KbArticleRequest, tenant: dict = Depends(require_tenant)
) -> dict:
    settings = get_settings()
    storage = request.app.state.storage
    created = []
    vektorer = 0
    for article in payload.articles:
        embedding = None
        if not settings.is_simulation():
            from ..agent.embeddings import embed_text

            embedding = await embed_text(f"{article.title}\n{article.content}")
        if embedding is not None:
            vektorer += 1
        created.append(
            await storage.add_kb_article(
                tenant["tenant_id"],
                title=article.title,
                content=article.content,
                category=article.category,
                embedding=embedding,
                source_url=article.source_url,
                giltig_till=article.giltig_till,
                # Skriv själv (P7): kundens egen säljuppgift. `ursprung` sätts
                # aldrig härifrån: den är kundens, och en hämtning rör den inte.
                slag=article.slag,
                produkt=article.produkt,
            )
        )
    if created:
        # Fas R2 (INV-CACHE-001): en ny/ändrad KB-artikel kan ändra svaret på
        # en fråga som redan har en cachad post. Bumpa KB-versionen så att
        # varenda gammal svarscachepost för den här tenanten blir omatchbar
        # — se app/cache/versioner.py.
        from ..cache import versioner

        await versioner.bumpa_kb(tenant["tenant_id"])

    # `embeddings` sägs ut, den antas inte. Artiklarna sparas även när vektorn
    # inte gick att räkna ut (se agent/embeddings.py), och skillnaden syns
    # annars först som att sökningen blivit sämre utan att något felat.
    return {"created": created, "embeddings": vektorer, "utan_vektor": len(created) - vektorer}


@router.delete("/api/kb/{artikel_id}")
async def ta_bort_kb_artikel(
    request: Request, artikel_id: str, tenant: dict = Depends(require_tenant)
) -> dict:
    """En artikel som inte längre stämmer ska kunna tas bort — annars citerar
    agenten den för alltid. Samma KB-versionsbump som vid inläggning."""
    if not await request.app.state.storage.delete_kb_article(tenant["tenant_id"], artikel_id):
        raise HTTPException(status_code=404, detail="Artikeln finns inte.")
    from ..cache import versioner

    await versioner.bumpa_kb(tenant["tenant_id"])
    return {"deleted": artikel_id}


#: Jobbets klocka (rättning 2.7): hela hämtningen, från första sidan till
#: sista modellanropet, får ta så här länge. Sedan avslutas den som `fel`
#: med koden `tiden_ute`. Hämtningen av sidor har en egen, kortare klocka
#: (kb_skanning.HAMTNING_MAX_SEKUNDER).
JOBB_MAX_SEKUNDER = 720.0

#: En skanning som står som pågående längre än så räknas som avbruten, och en
#: ny får starta. Jobbets klocka plus marginal: en äldre rad kan ingen process
#: hålla i. En omstart av api-tjänsten avslutar dessutom raderna direkt
#: (avbryt_vid_uppstart). Före rättningen: 30 minuter.
SKANNING_HANGER_MINUTER = 15


def nya_forslag(utkast: list[dict], befintliga_titlar: Iterable[str]) -> tuple[list[dict], int]:
    """Utkasten som kompletterar kunskapsbasen, och antalet som redan fanns.

    Ett utkast hoppas över när kunden redan har en artikel med samma rubrik,
    när det föreslagits förut (även avvisat), eller när samma skanning gav det
    två gånger. Kundens egna artiklar ändras aldrig härifrån: förslagen blir
    nya artiklar, och bara när kunden lägger till dem.
    """
    sedda = {titelnyckel(t) for t in befintliga_titlar}
    sedda.discard("")
    nya: list[dict] = []
    for artikel in utkast:
        nyckel = titelnyckel(artikel.get("title", ""))
        if not nyckel or nyckel in sedda or not (artikel.get("content") or "").strip():
            continue
        sedda.add(nyckel)
        nya.append(artikel)
    return nya, len(utkast) - len(nya)


async def _egna_titlar(storage, tenant_id: str) -> list[str]:
    """Rubrikerna på kundens EGNA artiklar. Exempelraderna (`is_placeholder`)
    räknas inte: de försvinner när eget innehåll kommer in, och en
    exempelrubrik får aldrig hindra kundens egen artikel med samma rubrik."""
    return [a.get("title", "") for a in await storage.list_kb(tenant_id) if not a.get("is_placeholder")]


def _citat(rad: dict) -> frozenset[str]:
    """Beläggens citat i jämförbar form. Ett säljfaktum är sitt citat: två
    förslag med samma citat säger samma sak, hur modellen än skrev texten."""
    from ..kb_skanning import _for_citat

    return frozenset(
        _for_citat(str(post.get("citat") or "")) for post in (rad.get("belagg") or []) if isinstance(post, dict)
    )


async def _spara_saljfakta(storage, tenant_id: str, skanning_id: str, salj: dict, *, direkt: bool) -> dict:
    """Sparar hämtningens säljartiklar: direkt i kunskapsbasen (onboardingens
    första hämtning) eller som förslag. Lämnar räkningen till utfallet.

    Direkt läggs bara NYA artiklar till. En ändring av en artikel som redan
    finns är alltid ett förslag, med det gamla bredvid (`ersatter_artikel_id`).
    Det senaste förslaget för samma produkt och slag avgör: väntar det med
    samma citat läggs inget nytt till, väntar det med andra citat ersätts det,
    och avvisade kunden det kommer samma uppgifter inte tillbaka.
    """
    from ..cache import versioner
    from ..leads.produktkalla import produktnyckel

    artiklar = await storage.list_kb(tenant_id)
    titlar = {titelnyckel(a.get("title", "")) for a in artiklar if not a.get("is_placeholder")}

    def nyckel(rad: dict) -> tuple[str, str, str]:
        return (str(rad.get("ersatter_artikel_id") or ""), produktnyckel(rad.get("produkt")), str(rad.get("slag")))

    senaste: dict[tuple[str, str, str], dict] = {}
    for forslag in await storage.list_kb_forslag(tenant_id):
        if forslag.get("slag"):
            senaste[nyckel(forslag)] = forslag  # listan är äldst först: det sista vinner

    utfall = {"tillagda": 0, "forslag": 0, "andrade": 0, "redan_fanns": 0}
    nya: list[dict] = []
    settings = get_settings()
    for artikel in salj.get("artiklar") or []:
        ersatter = artikel.get("ersatter_artikel_id")
        if not ersatter and titelnyckel(artikel.get("title", "")) in titlar:
            # Kunden har en egen artikel med den rubriken. Den rörs inte.
            utfall["redan_fanns"] += 1
            continue
        if direkt and not ersatter:
            embedding = None
            if not settings.is_simulation():
                from ..agent.embeddings import embed_text

                embedding = await embed_text(f"{artikel['title']}\n{artikel['content']}")
            tillagd = await storage.add_kb_article(
                tenant_id,
                title=artikel["title"],
                content=artikel["content"],
                category=artikel["category"],
                embedding=embedding,
                source_url=artikel.get("source_url"),
                slag=artikel.get("slag"),
                produkt=artikel.get("produkt"),
                belagg=artikel.get("belagg"),
                ursprung="webbplats",
            )
            titlar.add(titelnyckel(artikel["title"]))
            # None: kunden har redan en artikel ur webbplatsen för samma
            # produkt och slag (lagrets dubblettskydd, migration 192). En
            # annan hämtning hann före läsningen ovan.
            utfall["tillagda" if tillagd is not None else "redan_fanns"] += 1
            continue
        tidigare = senaste.get(nyckel(artikel))
        if tidigare is not None and tidigare.get("status") == "avvisad" and _citat(artikel) <= _citat(tidigare):
            utfall["redan_fanns"] += 1
            continue
        if tidigare is not None and tidigare.get("status") == "vantar":
            if _citat(artikel) == _citat(tidigare):
                utfall["redan_fanns"] += 1
                continue
            # Ett nyare förslag för samma artikel: det äldre lämnar listan.
            await storage.besluta_kb_forslag(tenant_id, tidigare["id"], status="avvisad")
        nya.append(artikel)
        utfall["andrade" if ersatter else "forslag"] += 1
    await storage.add_kb_forslag(tenant_id, skanning_id, nya)
    if utfall["tillagda"]:
        await versioner.bumpa_kb(tenant_id)
    return utfall


async def _spara_utfall(
    storage, tenant_id: str, skanning_id: str, resultat: dict, *, direkt: bool = False, adresser: list[str] | None = None
) -> None:
    """Sparar skanningens utkast som förslag, utan dubbletter, och avslutar raden.

    Supportutkasten blir alltid förslag. Säljfakta (P7) läggs till direkt när
    `direkt` är satt (onboardingens första hämtning), annars som förslag.
    Hämtningens utfall sparas på raden, så att det finns kvar efter en omladdning.
    """
    befintliga = await _egna_titlar(storage, tenant_id)
    befintliga += [f.get("title", "") for f in await storage.list_kb_forslag(tenant_id)]
    nya, redan_fanns = nya_forslag(resultat.get("artiklar") or [], befintliga)
    await storage.add_kb_forslag(tenant_id, skanning_id, nya)
    salj = resultat.get("salj")
    saljutfall = None
    if salj:
        sparat = await _spara_saljfakta(storage, tenant_id, skanning_id, salj, direkt=direkt)
        saljutfall = {
            **{k: salj.get(k) for k in ("fakta", "per_slag", "kasserade_antal", "kasserade", "oforandrade", "foraldrade")},
            "foreslagna_produkter": salj.get("foreslagna_produkter") or [],
            # Sant när hämtningen fick lägga till direkt (onboardingens första).
            "direkt": bool(direkt),
            **sparat,
        }
    ej_lasta = resultat.get("ej_lasta") or {}
    utfall = {
        "profiler": resultat.get("profiler") or ["support"],
        "adresser": list(adresser or []),
        "sidor": {
            "lasta": resultat.get("lasta_sidor") or [],
            "blockerade": ej_lasta.get("blockerade") or [],
            "fel": ej_lasta.get("fel") or [],
            "over_sidtaket": ej_lasta.get("over_sidtaket") or [],
            # Sidor som inte hanns med innan hämtningens klocka gick ut.
            "tiden_ute": ej_lasta.get("tiden_ute") or [],
            "over_anropstaket": ej_lasta.get("over_anropstaket") or [],
        },
        "js": resultat.get("js"),
        "support": {"forslag": len(nya), "redan_fanns": redan_fanns},
        "salj": saljutfall,
    }
    await storage.avsluta_kb_skanning(
        tenant_id,
        skanning_id,
        status="klar",
        sidor=resultat.get("sidor"),
        lasbara_sidor=resultat.get("lasbara_sidor"),
        forslag=len(nya) + (saljutfall["forslag"] + saljutfall["andrade"] if saljutfall else 0),
        redan_fanns=redan_fanns + (saljutfall["redan_fanns"] if saljutfall else 0),
        utfall=utfall,
    )


class _Forlopp:
    """Skriver hämtningens förlopp på dess rad, i ordning och utan att köa upp
    skrivningar: bara det senaste läget skrivs när lagret är ledigt.

    Anropas både från händelseloopen och från hämtningens tråd, därav
    `call_soon_threadsafe`. Ett fel i skrivningen loggas och fäller ingenting.
    """

    def __init__(self, storage, tenant_id: str, skanning_id: str) -> None:
        self._storage = storage
        self._tenant_id = tenant_id
        self._skanning_id = skanning_id
        self._loop = asyncio.get_running_loop()
        self._senaste: dict | None = None
        self._uppgift: asyncio.Task | None = None

    def __call__(self, forlopp: dict) -> None:
        self._loop.call_soon_threadsafe(self._ta_emot, dict(forlopp))

    def _ta_emot(self, forlopp: dict) -> None:
        self._senaste = forlopp
        if self._uppgift is None or self._uppgift.done():
            self._uppgift = self._loop.create_task(omfang.bakgrund(self._skriv()))

    async def _skriv(self) -> None:
        while self._senaste is not None:
            forlopp, self._senaste = self._senaste, None
            try:
                await self._storage.satt_kb_skanning_forlopp(self._tenant_id, self._skanning_id, forlopp)
            except Exception:  # noqa: BLE001 — förloppet får aldrig fälla hämtningen
                logger.exception("kb-skanningens förlopp kunde inte skrivas")

    async def klart(self) -> None:
        # Låt det som ligger i kö från tråden landa, och vänta ut skrivningen.
        await asyncio.sleep(0)
        if self._uppgift is not None:
            await self._uppgift


#: Skälen en hämtning slutar som `fel` av, med sin stabila kod (rättning 2.8).
#: Gränssnittet väljer text på koden (`skanning.fel_kod`); meningen är reserven.
FEL_UTKAST = ("utkast_fel", "Sidorna lästes, men utkasten gick inte att skriva. Försök igen om en stund.")
FEL_AVBRUTEN = ("avbruten", "Skanningen avbröts. Försök igen om en stund.")
FEL_TIDEN_UTE = ("tiden_ute", "Hämtningen tog för lång tid och avbröts. Försök igen om en stund.")
FEL_OMSTART = ("omstart", "Hämtningen avbröts när tjänsten startades om. Starta den igen.")
FEL_START = ("start_fel", "Hämtningen av er webbplats kunde inte startas. Försök igen.")

#: Koderna för ett startförsök som aldrig kom igång: backendens egna nej till
#: adressen, och onboardingens sparade försök (POST /api/kb/skanna/startfel).
#: En sådan rad är ingen hämtning: den förbrukar inte onboardingens direkta
#: tillägg (beslut 3.3) och gör ingen webbplats till kundens (rättning 2.5).
STARTFORSOK_KODER = frozenset(
    {"start_fel", "webbplats_saknas", "adress_olaslig", "inte_egen_webbplats", "annan_webbplats", "webbplats_hittades_inte"}
)

#: Sparade startförsök per kund och timme (POST /api/kb/skanna/startfel).
STARTFEL_PER_TIMME = 10
STARTFEL = "kb_startfel"

#: Kunder med en hämtning igång i den här processen, med hämtningens märke.
#: "En i taget" gäller också utan `spara`, där ingen rad finns att läsa
#: (rättning 2.2), och märket tas innan något väntas in, så att två samtidiga
#: starter aldrig båda ser "ingen pågår". Mellan processer är det databasens
#: unika index som avgör (migration 192).
_aktiva: dict[str, object] = {}


def _slapp(tenant_id: str | None, marke: object | None) -> None:
    if tenant_id and marke is not None and _aktiva.get(tenant_id) is marke:
        del _aktiva[tenant_id]


def direkt_tillagg_pa() -> bool:
    """Avstängningen för onboardingens direkta tillägg (rättning 1.2).

    `KB_SALJ_DIREKT_TILLAGG` är på när den inte är satt, eftersom tillägg B
    beställer det. Satt till `0` (eller tom) blir allt förslag som kunden
    godkänner, också i onboardingens första hämtning. Läses vid varje start av
    en hämtning, så att en ändrad variabel gäller utan ny kod."""
    return os.environ.get("KB_SALJ_DIREKT_TILLAGG", "1").strip().lower() not in ("", "0", "false", "nej", "av", "off")


class _RaknandeLasare:
    """JavaScript-läsaren, med räkning av anropen som faktiskt gick ut. Det är
    den räkningen som avgör hur mycket av reservationen som lämnas tillbaka,
    också när hämtningen avbryts mitt i."""

    def __init__(self, lasare) -> None:
        self._lasare = lasare
        self.anrop = 0

    def stangt(self) -> str | None:
        return self._lasare.stangt()

    async def las(self, url: str):
        self.anrop += 1
        return await self._lasare.las(url)


async def _reservera_js(storage, tenant_id: str) -> tuple[int, str | None]:
    """Reserverar hämtningens andel av dygnstaket för JavaScript INNAN något
    anrop går ut, och lämnar (antal, stängt läge).

    Före rättningen (2.2) lästes saldot när hämtningen startade och bokfördes
    när den var klar: samtidiga hämtningar läste samma saldo. Nu räknas och
    bokförs det i en sats (storage.reservera_rate_events), och det som inte
    användes lämnas tillbaka efteråt. Går bokföringen inte att föra går inget
    anrop ut, och läget säger det (`raknare_fel`) i stället för att påstå att
    taket är nått."""
    from ..kb_skanning import KB_JS_PER_DYGN, KB_JS_PER_SKANNING

    try:
        antal = await storage.reservera_rate_events(
            scope_kind="tenant", scope_id=tenant_id, kind=KB_JS, count=KB_JS_PER_SKANNING,
            cap=KB_JS_PER_DYGN, since=datetime.now(timezone.utc) - rate_limit_db.DAY,
        )
    except Exception:  # noqa: BLE001 — ett tak för något som kostar är stängt när det inte går att räkna
        logger.warning("kb-skanning: dygnstaket för JavaScript gick inte att räkna, reserven stängs")
        return 0, "raknare_fel"
    antal = max(0, min(int(antal or 0), KB_JS_PER_SKANNING))
    return antal, (None if antal else "tak")


async def _aterlamna_js(storage, tenant_id: str | None, antal: int) -> None:
    if not tenant_id or antal <= 0:
        return
    try:
        await storage.aterlamna_rate_events(scope_kind="tenant", scope_id=tenant_id, kind=KB_JS, count=antal)
    except Exception:  # noqa: BLE001 — då står reservationen kvar: för högt räknat, aldrig för lågt
        logger.warning("kb-skanning: oanvänd JavaScript-reserv gick inte att lämna tillbaka")


async def _kor_skanning(
    app_state,
    job_id: str,
    webbplats: str,
    bolagsnamn: str,
    scopes,
    *,
    tenant_id: str | None = None,
    skanning_id: str | None = None,
    profiler: tuple[str, ...] = ("support",),
    adresser: list[str] | None = None,
    bara_adresser: bool = False,
    direkt: bool = False,
    marke: object | None = None,
    js_tillaten: bool = True,
) -> None:
    from .. import kb_skanning
    from ..leads import produktkalla

    storage = app_state.storage
    klocka: asyncio.Timeout | None = None

    async def sluta_som_fel(skal: tuple[str, str], **falt) -> None:
        kod, mening = skal
        if skanning_id:
            try:
                await storage.avsluta_kb_skanning(tenant_id, skanning_id, status="fel", fel=mening, fel_kod=kod, **falt)
            except Exception:  # noqa: BLE001 — raden får inte fälla jobbets slutläge
                logger.exception("kb-skanningens rad kunde inte avslutas")
        await app_state.jobs.fail(job_id, mening)

    try:
        await app_state.jobs.start(job_id)
        salj = "salj" in profiler
        produkter = await produktkalla.kundens_produkter(storage, tenant_id) if salj and tenant_id else []
        befintliga = await storage.list_kb(tenant_id) if salj and tenant_id else []
        lasare = _RaknandeLasare(kb_skanning.SidhamtningJs())
        reserverat, js_stangt = 0, None
        if not js_tillaten or not tenant_id:
            js_stangt = "avstangt"
        elif lasare.stangt() is None:
            # Bara en öppen reserv reserverar: utan nyckel går ändå inget anrop ut.
            reserverat, js_stangt = await _reservera_js(storage, tenant_id)
        forlopp = _Forlopp(storage, tenant_id, skanning_id) if skanning_id else None
        try:
            # Jobbets klocka (rättning 2.7): hämtningen av sidor har sin egen
            # (kb_skanning.HAMTNING_MAX_SEKUNDER), den här gäller allt, också
            # modellens anrop. Ett jobb får alltid ett slut.
            async with asyncio.timeout(JOBB_MAX_SEKUNDER) as klocka:
                resultat = await kb_skanning.skanna(
                    webbplats,
                    bolagsnamn,
                    kb_skanning.bygg_anropare(),
                    fordrojning=kb_skanning.STANDARD_FORDROJNING,
                    js_lasare=lasare,
                    js_tak=reserverat,
                    js_stangt=js_stangt,
                    profiler=profiler,
                    produkter=produkter,
                    befintliga=befintliga,
                    adresser=adresser or [],
                    bara_adresser=bara_adresser,
                    pa_forlopp=forlopp,
                )
        finally:
            # Det som reserverades men inte gick ut lämnas tillbaka, också när
            # hämtningen avbröts. Anropen som gick står kvar, också de som inte
            # gav text.
            await _aterlamna_js(storage, tenant_id, reserverat - lasare.anrop)
            # Sidorna och modellen är klara: nästa hämtning får starta. Raden
            # avslutas efter det, så den som följer raden och ser den klar
            # aldrig möts av "en hämtning pågår redan".
            _slapp(tenant_id, marke)
        if forlopp is not None:
            await forlopp.klart()
        # Modellanropen räknas mot tenantens vanliga LLM-tak, som allt annat.
        await rate_limit_db.record(app_state.storage, scopes, resultat["anrop"])
        if resultat["anrop"] and len(resultat["fel"]) == resultat["anrop"]:
            await sluta_som_fel(FEL_UTKAST, sidor=resultat.get("sidor"), lasbara_sidor=resultat.get("lasbara_sidor"))
            return
        if skanning_id:
            await _spara_utfall(
                storage, tenant_id, skanning_id, resultat, direkt=direkt,
                adresser=adresser if bara_adresser else None,
            )
        await app_state.jobs.complete(job_id, resultat)
    except Exception as fel:  # noqa: BLE001 — jobbet ska alltid landa i ett slutläge
        # Feltypen ("TypeError") står i loggen; kunden får samma mening som raden.
        ute = klocka is not None and klocka.expired()
        if ute:
            logger.warning("kb-skanning av %s avbröts av jobbets klocka (%s s)", webbplats, JOBB_MAX_SEKUNDER)
        else:
            logger.exception("kb-skanning föll för %s", webbplats)
        await sluta_som_fel(FEL_TIDEN_UTE if ute else FEL_AVBRUTEN)
    finally:
        _slapp(tenant_id, marke)


async def _pagaende_skanning(storage, tenant_id: str) -> dict | None:
    """Den pågående skanningen, om den inte har hängt sig."""
    senaste = await storage.senaste_kb_skanning(tenant_id)
    if not senaste or senaste.get("status") != "pagar":
        return None
    try:
        startad = datetime.fromisoformat(str(senaste["startad_at"]))
    except (KeyError, ValueError):
        return None
    if startad.tzinfo is None:
        startad = startad.replace(tzinfo=timezone.utc)
    if datetime.now(timezone.utc) - startad > timedelta(minutes=SKANNING_HANGER_MINUTER):
        await storage.avsluta_kb_skanning(
            tenant_id, senaste["id"], status="fel", fel="Skanningen avbröts. Försök igen.", fel_kod=FEL_AVBRUTEN[0]
        )
        return None
    return senaste


async def avbryt_vid_uppstart(storage) -> int:
    """Avslutar varje pågående hämtning som `fel` med skälet när tjänsten
    startar (rättning 2.7), och lämnar antalet.

    Hämtningen körs som en uppgift i api-processen och överlever ingen
    omstart: en rad som står som pågående när processen startar hålls inte av
    någon. Före rättningen stod den kvar och spärrade nya hämtningar i en
    halvtimme, och blev `fel` först när någon råkade läsa den. Körs fler än en
    api-process och en av dem startar om medan en annan hämtar, märks den
    hämtningens rad som avbruten tills hämtningen är klar och skriver sitt
    utfall: raden rättar sig själv."""
    antal = 0
    for kund in await storage.list_tenants():
        try:
            antal += await storage.avbryt_pagaende_kb_skanningar(str(kund["id"]), fel=FEL_OMSTART[1], fel_kod=FEL_OMSTART[0])
        except Exception:  # noqa: BLE001 — en kund som inte går att läsa får inte hindra de andra
            logger.exception("kb-skanning: pågående hämtningar kunde inte avslutas för en kund")
    return antal


def _normalisera_webbplats(angiven: str) -> str:
    """Webbplatsen som `scheme://värd/sökväg`. ValueError på en adress som
    inte går att läsa, och på inloggning eller egen port i adressen (rättning
    2.5): en publik webbplats har ingetdera, och de vidgar vad vår server kan
    fås att hämta. Samma regel som för enskilda sidor (normalisera_adress)."""
    raw = (angiven or "").strip()
    if not raw or any(t.isspace() for t in raw):
        raise ValueError("adressen går inte att läsa")
    if not raw.startswith(("http://", "https://")):
        raw = "https://" + raw
    delar = urlparse(raw)
    port = delar.port  # ValueError på en port som inte är ett tal
    vard = (delar.hostname or "").lower()
    if not vard or delar.username or delar.password or port not in (None, 80, 443):
        raise ValueError("adressen går inte att läsa")
    return f"{delar.scheme}://{vard}{delar.path.rstrip('/')}"


def _utan_inloggning(adress: str) -> str:
    """Adressen som den får sparas på en rad: aldrig med inloggning eller port."""
    raw = (adress or "").strip()
    try:
        delar = urlparse(raw if "://" in raw else "https://" + raw)
        vard = delar.hostname or ""
    except ValueError:
        vard = ""
    if not vard:
        return raw.rsplit("@", 1)[-1][:300]
    return f"{delar.scheme}://{vard}{delar.path.rstrip('/')}"[:300]


_WEBBPLATSRAD = re.compile(r"^[ \t]*(?:webbplats|hemsida|website)[ \t]*:[ \t]*(\S+)", re.IGNORECASE | re.MULTILINE)


async def _registrerad_webbplats(storage, tenant_id: str) -> str | None:
    """Webbplatsen som står på kunden: raden `Webbplats:` i företagsprofilen,
    som onboardingen skriver den (lib/actions/onboarding.ts) och kunden ändrar
    i sin företagsprofil. Backendens kundregister har inget eget fält för den.
    None när raden saknas eller inte är en webbplats som går att hämta."""
    from ..leads.discovery import webbplats_ar_bolagets

    try:
        dokument = await storage.get_latest_context_doc(tenant_id, kind="product_marketing")
    except Exception:  # noqa: BLE001 — då gäller regeln för en kund utan registrerad webbplats
        return None
    traff = _WEBBPLATSRAD.search(str((dokument or {}).get("content") or ""))
    if not traff:
        return None
    try:
        webbplats = _normalisera_webbplats(traff.group(1))
    except ValueError:
        return None
    if "." not in (urlparse(webbplats).hostname or "") or not webbplats_ar_bolagets(webbplats):
        return None
    return webbplats


def _kom_igang(rad: dict) -> bool:
    """Sant för en hämtning som faktiskt startade, vad utfallet än blev. Ett
    sparat startförsök (STARTFORSOK_KODER) är ingen hämtning."""
    return not (rad.get("status") == "fel" and rad.get("fel_kod") in STARTFORSOK_KODER)


async def _kundens_webbplats(storage, tenant_id: str) -> str | None:
    """Kundens egen webbplats (rättning 2.5): den som står på kunden, annars
    den i kundens senaste avslutade hämtning. Aldrig den i ett anrop, och
    aldrig den i en hämtning som inte blev klar."""
    registrerad = await _registrerad_webbplats(storage, tenant_id)
    if registrerad:
        return registrerad
    for rad in await storage.list_kb_skanningar(tenant_id, limit=20):
        if rad.get("status") == "klar" and rad.get("webbplats"):
            return rad["webbplats"]
    return None


async def _svar_pagar(storage, tenant_id: str, webbplats: str) -> dict:
    """Svaret när kunden redan har en hämtning igång: samma form, vem som än
    upptäckte det (processens märke, läsningen eller databasens index)."""
    senaste = await storage.senaste_kb_skanning(tenant_id)
    pagar = senaste if senaste and senaste.get("status") == "pagar" else None
    return {
        "job_id": None,
        "status": "pagar",
        "kod": "pagar",
        "webbplats": (pagar or {}).get("webbplats") or webbplats,
        "skanning": pagar,
    }


@router.post("/api/kb/skanna", status_code=202)
async def skanna_webbplats(
    request: Request, payload: KbSkannaRequest, tenant: dict = Depends(require_tenant)
) -> dict:
    """Skannar kundens EGEN webbplats till artikelutkast (app/kb_skanning.py).

    Svarar 202 med ett jobb-id; resultatet pollas via GET /api/jobs/{id}.
    Kunskapsbasen rörs aldrig. Med `spara` blir utkasten förslag som kunden
    lägger till eller avvisar (GET /api/kb/forslag), och skanningens läge
    sparas så att den går att följa efter en omladdning. Onboardingen startar
    den så. Utan `spara` finns utkasten bara i jobbsvaret.

    Varje nej bär en stabil kod bredvid meningen (`detail.kod`), och värdena
    som egna fält (`vard`, `adress`, `tak`). Koderna står i docs/plan-buddy/p7.md.
    """
    from .. import kb_skanning
    from ..config import DEFAULT_TENANT_ID, KB_SALJ
    from ..leads.discovery import webbplats_ar_bolagets

    storage = request.app.state.storage
    tenant_id = tenant["tenant_id"]
    profiler = kb_skanning.normalisera_profiler(payload.profiler)
    bara_adresser = bool(payload.adresser)
    demo = tenant_id == DEFAULT_TENANT_ID
    if demo and ("salj" in profiler or payload.adresser or payload.hamta_om):
        # Demonyckeln står i källkoden. Den får visa supporthämtningen, aldrig
        # säljprofilen, enskilda sidor eller Hämta om (beslut 3.4). JavaScript-
        # reserven är dessutom alltid stängd för den, se nedan.
        raise _fel(
            403, "demo",
            "Det här går inte att göra i demon. Skapa ett konto för att hämta säljfakta och enskilda sidor.",
            "This cannot be done in the demo. Create an account to fetch sales facts and single pages.",
        )

    async def neka(kod: str, sv: str, en: str, adress: str, **falt) -> HTTPException:
        # En sparad skanning som inte kunde starta syns ändå för kunden, med
        # skälet, i stället för att onboardingen tyst inte gav något.
        if payload.spara:
            await storage.skapa_kb_skanning(
                tenant_id, webbplats=_utan_inloggning(adress), startad_av=payload.startad_av, status="fel",
                fel=sv, fel_kod=kod, profiler=list(profiler),
            )
        return _fel(422, kod, sv, en, **falt)

    # Kundens egen webbplats är den som står på kunden, inte den anropet säger
    # (rättning 2.5). Demon har ingen egen: den visar hämtningen på besökarens sajt.
    egen = None if demo else await _kundens_webbplats(storage, tenant_id)
    angiven = (payload.webbplats or "").strip()
    if not angiven:
        # Ingen webbplats i anropet (Lägg till sida, Hämta om): kundens gäller.
        angiven = egen or ""
        if not angiven:
            raise _fel(422, "webbplats_saknas", "Ange er webbplats först.", "Enter your website first.")
    try:
        webbplats = _normalisera_webbplats(angiven)
    except ValueError as fel:
        raise await neka("adress_olaslig", "Adressen går inte att läsa.", "The address cannot be read.", angiven) from fel
    if not webbplats_ar_bolagets(webbplats):
        raise await neka(
            "inte_egen_webbplats",
            "Ange er egen webbplats. Register, annonsplattformar och exempeldomäner skannas inte.",
            "Enter your own website. Registers, ad platforms and example domains are not scanned.",
            webbplats,
        )
    if egen and not kb_skanning.samma_sajt(webbplats, egen):
        raise await neka(
            "annan_webbplats",
            "Hämtningen gäller er egen webbplats. Har ni bytt webbplats, ändra den i företagsprofilen först.",
            "The fetch applies to your own website. If you have changed website, update it in the company profile first.",
            webbplats,
            vard=urlparse(egen).hostname,
        )
    if not await asyncio.to_thread(kb_skanning.ar_publik_vard, webbplats):
        raise await neka("webbplats_hittades_inte", "Webbplatsen hittades inte.", "The website was not found.", webbplats)

    # Sidor kunden lägger till eller hämtar om (P7). Varje adress prövas innan
    # något hämtas: en vanlig http-adress, på kundens egen webbplats, med en
    # värd som löser upp till publika adresser. Hämtaren prövar sedan varje
    # steg i en omdirigering en gång till (PublikHamtare).
    adresser: list[str] = []
    for adress in payload.adresser:
        try:
            url = kb_skanning.normalisera_adress(adress)
        except ValueError as fel:
            raise _fel(
                422, "sida_olaslig", "Adressen går inte att läsa.", "The address cannot be read.",
                adress=str(adress)[:120],
            ) from fel
        if not kb_skanning.samma_sajt(url, webbplats):
            raise _fel(
                422, "sida_annan_webbplats",
                "Sidan måste ligga på er egen webbplats.", "The page must be on your own website.",
                vard=urlparse(webbplats).hostname, adress=url[:300],
            )
        if url not in adresser:
            adresser.append(url)
    provade: set[str] = set()
    for url in adresser:
        vard = urlparse(url).hostname or ""
        if vard in provade:
            continue
        provade.add(vard)
        if not await asyncio.to_thread(kb_skanning.ar_publik_vard, f"https://{vard}"):
            raise _fel(422, "sida_hittades_inte", "Sidan hittades inte.", "The page was not found.", adress=url[:300])

    # En hämtning i taget per kund, med eller utan `spara`. Märket tas här,
    # utan någon väntan mellan prövningen och tillägget, så att två samtidiga
    # starter aldrig båda går vidare (rättning 2.1 och 2.2).
    if tenant_id in _aktiva:
        return await _svar_pagar(storage, tenant_id, webbplats)
    marke = object()
    _aktiva[tenant_id] = marke
    try:
        if payload.spara:
            # En hämtning en annan process håller i (eller en rad som blev kvar):
            # startas den igen medan en pågår svarar vi med den som pågår.
            if await _pagaende_skanning(storage, tenant_id):
                _slapp(tenant_id, marke)
                return await _svar_pagar(storage, tenant_id, webbplats)
        scopes = rate_limit_db.scopes_for(tenant["tenant_id"], request.headers.get("x-snajp-user"))
        try:
            await rate_limit_db.enforce(storage, scopes)
        except rate_limit_db.RateLimitDbExceededError as fel:
            raise _fel(
                429, "for_manga_anrop",
                "Ni har nått taket för anrop den senaste timmen. Försök igen senare.",
                "You have reached the limit for calls in the last hour. Try again later.",
            ) from fel
        # Hela hämtningar och enskilda sidor har var sitt tak, och det ena
        # stoppar inte det andra. Taket räknas och bokförs i en sats
        # (reservera_rate_events), när hämtningen STARTAR: fem snabba klick
        # blir aldrig tio, och två samtidiga anrop får aldrig samma plats.
        if bara_adresser:
            slag_av_tak, tak, antal = SIDA, SIDOR_PER_TIMME, len(adresser)
            over = _fel(
                429, "for_manga_sidor",
                "För många sidor den senaste timmen. Försök igen senare.",
                "Too many pages in the last hour. Try again later.", tak=SIDOR_PER_TIMME,
            )
        else:
            slag_av_tak, tak, antal = SKANNING, SKANNINGAR_PER_TIMME, 1
            over = _fel(
                429, "for_manga_hamtningar",
                "För många skanningar den senaste timmen. Försök igen senare.",
                "Too many scans in the last hour. Try again later.", tak=SKANNINGAR_PER_TIMME,
            )
        try:
            bokforda = await storage.reservera_rate_events(
                scope_kind="tenant", scope_id=tenant_id, kind=slag_av_tak, count=antal, cap=tak,
                since=datetime.now(timezone.utc) - rate_limit_db.WINDOW, hela=True,
            )
        except Exception:  # noqa: BLE001 — samma fail-open som rate_limit_db.enforce: takten, inte kostnaden
            logger.warning("kb-skanning: timtaket gick inte att räkna, hämtningen släpps igenom")
            bokforda = antal
        if bokforda < antal:
            raise over

        tidigare = await storage.list_kb_skanningar(tenant_id, limit=50)
        # Säljfakta läggs till direkt bara i onboardingens FÖRSTA hämtning
        # (beslut 3.3): kunden har aldrig haft en hämtning med säljprofilen
        # som kom igång, vad utfallet än blev, och saknar säljartiklar.
        # `startad_av` kommer ur anropet och räcker inte ensamt. Flaggan
        # (rättning 1.2) stänger det helt. Aldrig under ett kundbesök
        # (`is_test`) och aldrig för demon.
        direkt = (
            direkt_tillagg_pa()
            and payload.spara
            and payload.startad_av == "onboarding"
            and "salj" in profiler
            and not bara_adresser
            and not payload.is_test
            and not demo
            and not any(_kom_igang(rad) and "salj" in (rad.get("profiler") or []) for rad in tidigare)
            and not any(
                a.get("category") == KB_SALJ and not a.get("is_placeholder") for a in await storage.list_kb(tenant_id)
            )
        )
        if not bara_adresser:
            # En hel hämtning tar med sidorna kunden lagt till förut.
            adresser = _tillagda_adresser(tidigare, webbplats)

        skanning = None
        if payload.spara:
            skanning = await storage.skapa_kb_skanning(
                tenant_id,
                webbplats=webbplats,
                startad_av=payload.startad_av,
                profiler=list(profiler),
                # Raden bär adresserna kunden LADE TILL. En omhämtning av en källa
                # som redan finns lägger inte till den.
                adresser=adresser if bara_adresser and not payload.hamta_om else None,
            )
            if skanning is None:
                # Lagret nekade: en annan process hann före (det unika indexet
                # i migration 192). Försöket förbrukar ingenting av taket.
                try:
                    await storage.aterlamna_rate_events(
                        scope_kind="tenant", scope_id=tenant_id, kind=slag_av_tak, count=antal
                    )
                except Exception:  # noqa: BLE001
                    logger.warning("kb-skanning: timtaket gick inte att lämna tillbaka")
                _slapp(tenant_id, marke)
                return await _svar_pagar(storage, tenant_id, webbplats)
        job_id = await request.app.state.jobs.create(tenant_id=tenant_id, status="queued")
        uppgift = asyncio.create_task(
            omfang.bakgrund(_kor_skanning(
                request.app.state,
                job_id,
                webbplats,
                tenant.get("tenant_name") or "",
                scopes,
                tenant_id=tenant_id,
                skanning_id=skanning["id"] if skanning else None,
                profiler=profiler,
                adresser=adresser,
                bara_adresser=bara_adresser,
                direkt=direkt,
                marke=marke,
                js_tillaten=not demo,
            ))
        )
    except BaseException:
        _slapp(tenant_id, marke)
        raise
    _pagaende.add(uppgift)
    uppgift.add_done_callback(_pagaende.discard)
    uppgift.add_done_callback(lambda _uppgift: _slapp(tenant_id, marke))
    return {
        "job_id": job_id,
        "status": "queued",
        "webbplats": webbplats,
        "skanning": skanning,
        "profiler": list(profiler),
        "adresser": adresser if bara_adresser else [],
        "direkt": direkt,
    }


@router.post("/api/kb/skanna/startfel", status_code=201)
async def spara_startforsok(
    request: Request, payload: KbStartfelRequest, tenant: dict = Depends(require_tenant)
) -> dict:
    """Sparar ett startförsök som aldrig nådde fram (rättning 2.9).

    Onboardingen startar hämtningen åt kunden (lib/snajp/webbplatsskanning.ts).
    Föll det anropet (tjänsten svarade inte i tid, ett 5xx, ett tak) loggades
    det bara, och kunden såg ingenting. Nu sparas försöket som en rad med
    skälet, så att kunden ser att hämtningen inte startade och kan försöka
    igen. Raden är ingen hämtning: den förbrukar inte onboardingens direkta
    tillägg och gör ingen webbplats till kundens (STARTFORSOK_KODER).

    Kom hämtningen igång ändå (anropet gick fram men svaret kom för sent)
    sparas ingenting: svaret bär då den hämtningens rad.
    """
    from .. import kb_skanning
    from ..config import DEFAULT_TENANT_ID

    storage = request.app.state.storage
    tenant_id = tenant["tenant_id"]
    if payload.is_test:
        raise _fel(
            403, "kundbesok",
            "Under ett kundbesök ändras inte kundens kunskapsbas.",
            "The customer's knowledge base is not changed during a customer visit.",
        )
    if tenant_id == DEFAULT_TENANT_ID:
        raise _fel(403, "demo", "Det här går inte att göra i demon.", "This cannot be done in the demo.")
    senaste = await storage.senaste_kb_skanning(tenant_id)
    if senaste:
        try:
            startad = datetime.fromisoformat(str(senaste["startad_at"]))
            if startad.tzinfo is None:
                startad = startad.replace(tzinfo=timezone.utc)
        except (KeyError, ValueError):
            startad = None
        # En hämtning som kom igång alldeles nyss är det här försöket: anropet
        # gick fram, fast svaret inte hann tillbaka. Ett nej som sparades nyss
        # är det inte (då fick onboardingen sitt svar).
        nyss = (
            _kom_igang(senaste)
            and startad is not None
            and datetime.now(timezone.utc) - startad < timedelta(seconds=90)
        )
        if senaste.get("status") == "pagar" or nyss:
            return {"skanning": senaste}
    try:
        fick = await storage.reservera_rate_events(
            scope_kind="tenant", scope_id=tenant_id, kind=STARTFEL, count=1, cap=STARTFEL_PER_TIMME,
            since=datetime.now(timezone.utc) - rate_limit_db.WINDOW, hela=True,
        )
    except Exception:  # noqa: BLE001 — takten, inte kostnaden
        fick = 1
    if not fick:
        raise _fel(
            429, "for_manga_hamtningar",
            "För många skanningar den senaste timmen. Försök igen senare.",
            "Too many scans in the last hour. Try again later.", tak=STARTFEL_PER_TIMME,
        )
    skanning = await storage.skapa_kb_skanning(
        tenant_id, webbplats=_utan_inloggning(payload.webbplats or ""), startad_av=payload.startad_av,
        status="fel", fel=FEL_START[1], fel_kod=FEL_START[0],
        profiler=list(kb_skanning.normalisera_profiler(payload.profiler)),
    )
    return {"skanning": skanning}


def _tillagda_adresser(skanningar: list[dict], webbplats: str | None) -> list[str]:
    """Sidorna kunden lagt till, senast tillagda först, högst tio. De står på
    hämtningarnas rader (`adresser`). Med `webbplats` bara de som ligger där."""
    from ..kb_skanning import MAX_ADRESSER, samma_sajt

    ut: list[str] = []
    for rad in skanningar:  # nyast först
        for adress in rad.get("adresser") or []:
            if isinstance(adress, str) and adress not in ut and (not webbplats or samma_sajt(adress, webbplats)):
                ut.append(adress)
    return ut[:MAX_ADRESSER]


_ERSATTER_FALT = ("id", "title", "content", "source_url", "slag", "produkt", "belagg", "ursprung", "created_at", "uppdaterad_at")


@router.get("/api/kb/forslag")
async def kb_forslag(request: Request, tenant: dict = Depends(require_tenant)) -> dict:
    """Senaste skanningen och de utkast som väntar på kundens beslut.

    Ett förslag som ändrar en artikel ur webbplatsen (P7) bär den gamla
    artikeln i `ersatter`, så att det gamla kan visas bredvid det nya. Bara
    kundens egen artikel: ett id som inte är kundens ger `ersatter: null`.
    """
    storage = request.app.state.storage
    skanning = await _pagaende_skanning(storage, tenant["tenant_id"]) or await storage.senaste_kb_skanning(
        tenant["tenant_id"]
    )
    forslag = await storage.list_kb_forslag(tenant["tenant_id"], status="vantar")
    artiklar: dict[str, dict] = {}
    if any(rad.get("ersatter_artikel_id") for rad in forslag):
        artiklar = {str(a["id"]): a for a in await storage.list_kb(tenant["tenant_id"])}
    for rad in forslag:
        # Rader från före migration 157 (och minneslagrets skanningsrader)
        # saknar kolumnen; de kom alla ur skanningen.
        rad.setdefault("kalla", "skanning")
        gammal = artiklar.get(str(rad.get("ersatter_artikel_id") or ""))
        rad["ersatter"] = {falt: gammal.get(falt) for falt in _ERSATTER_FALT} if gammal else None
    return {"skanning": skanning, "forslag": forslag}


@router.get("/api/kb/salj/luckor")
async def kb_saljluckor(request: Request, tenant: dict = Depends(require_tenant)) -> dict:
    """Vilka av de sex slagen säljfakta som finns och saknas, för hela
    företaget och per produkt (P7, tillägg B punkt 8).

    Produkterna är kundens egna, i deras ordning, och efter dem de tjänster
    som står på webbplatsen men inte bland kundens produkter (`kand: false`):
    de är förslag på nya produkter. `finns` räknar artiklar per slag, `vantar`
    förslag som väntar på kundens beslut. En lucka fylls med Lägg till sida
    (POST /api/kb/skanna med `adresser`) eller Skriv själv (POST /api/kb med
    `slag` och `produkt`).
    """
    from ..config import KB_SALJ, SALJSLAG, SALJSLAG_RUBRIK
    from ..leads import produktkalla

    storage = request.app.state.storage
    tenant_id = tenant["tenant_id"]
    egna = await produktkalla.kundens_produkter(storage, tenant_id)
    artiklar = [
        a for a in await storage.list_kb(tenant_id) if a.get("category") == KB_SALJ and not a.get("is_placeholder")
    ]
    forslag = [f for f in await storage.list_kb_forslag(tenant_id, status="vantar") if f.get("slag") in SALJSLAG]

    foretaget: dict = {"produkt": None, "kand": True, "finns": {}, "vantar": {}}
    per_produkt: dict[str, dict] = {
        produktkalla.produktnyckel(p["namn"]): {"produkt": p["namn"], "kand": True, "finns": {}, "vantar": {}} for p in egna
    }

    def rad_for(produkt: str | None) -> dict:
        if not produktkalla.produktnyckel(produkt):
            return foretaget
        kand = produktkalla.matcha(produkt, egna)
        nyckel = produktkalla.produktnyckel(kand or produkt)
        return per_produkt.setdefault(nyckel, {"produkt": kand or produkt, "kand": bool(kand), "finns": {}, "vantar": {}})

    utan_slag = 0
    for artikel in artiklar:
        if artikel.get("slag") not in SALJSLAG:
            utan_slag += 1
            continue
        finns = rad_for(artikel.get("produkt"))["finns"]
        finns[artikel["slag"]] = finns.get(artikel["slag"], 0) + 1
    for rad in forslag:
        vantar = rad_for(rad.get("produkt"))["vantar"]
        vantar[rad["slag"]] = vantar.get(rad["slag"], 0) + 1

    def klar(rad: dict) -> dict:
        return {
            "produkt": rad["produkt"],
            "kand": rad["kand"],
            "finns": {slag: rad["finns"][slag] for slag in SALJSLAG if slag in rad["finns"]},
            "vantar": {slag: rad["vantar"][slag] for slag in SALJSLAG if slag in rad["vantar"]},
            "saknas": [slag for slag in SALJSLAG if slag not in rad["finns"]],
        }

    return {
        "slag": [{"slag": slag, "rubrik": SALJSLAG_RUBRIK[slag]} for slag in SALJSLAG],
        "foretaget": klar(foretaget),
        "produkter": [klar(rad) for rad in per_produkt.values()],
        # Fakta som står under ett namn som inte är en av kundens produkter:
        # en tjänst på webbplatsen som kunden inte lagt upp, eller en produkt
        # kunden döpt om. De når inget lead förrän kunden lagt upp produkten
        # eller flyttat faktan (POST /api/kb/salj/produkt). Granskningen
        # 2026-12-05, 2.11: en omdöpt produkt tappade annars sina fakta tyst.
        "fakta_utan_produkt": [
            {
                "produkt": rad["produkt"],
                "artiklar": sum(rad["finns"].values()),
                "forslag": sum(rad["vantar"].values()),
            }
            for rad in per_produkt.values()
            if not rad["kand"] and (rad["finns"] or rad["vantar"])
        ],
        # Säljartiklar utan slag: kundens egna från före P7, och den gamla
        # formens förslag. De räknas inte i luckorna.
        "utan_slag": utan_slag,
    }


def _flyttad_titel(titel: str, gammal_produkt: str, ny_rubrikdel: str) -> str:
    """Rubriken efter flytten: "Mobil växel: Pris" blir "Växeln i fickan:
    Pris". En rubrik som inte börjar med det gamla produktnamnet står kvar."""
    forled = f"{gammal_produkt}: "
    if gammal_produkt and titel.lower().startswith(forled.lower()):
        return f"{ny_rubrikdel}: {titel[len(forled):]}"[:200]
    return titel


@router.post("/api/kb/salj/produkt")
async def flytta_saljfakta(
    payload: KbSaljProduktRequest, request: Request, tenant: dict = Depends(require_tenant)
) -> dict:
    """Flyttar säljfakta från ett namn som inte längre är en av kundens
    produkter till en som är det, eller till hela företaget (P7, rättning 2.11).

    Kundens produkter har inget id (P6 är inte byggt), så fakta bär produktens
    namn som det hette när sidan hämtades. Faktan följer inte med av sig själv
    när kunden byter namn: ett namnbyte går inte att skilja från att en
    produkt byts mot en annan, och då hade den gamla produktens pris stått i
    mejlet om den nya. Luckorna visar namnet (`fakta_utan_produkt`) och kunden
    flyttar själv.

    Flytten skriver aldrig över: har målet redan en artikel ur webbplatsen för
    samma slag, eller en artikel med samma rubrik, står den flyttade kvar och
    redovisas i `krockar`.
    """
    from ..cache import versioner
    from ..config import KB_SALJ, SALJSLAG
    from ..leads import produktkalla

    if payload.is_test:
        raise _fel(
            403, "kundbesok",
            "Under ett kundbesök ändras inte kundens kunskapsbas.",
            "The customer's knowledge base is not changed during a customer visit.",
        )
    storage = request.app.state.storage
    tenant_id = tenant["tenant_id"]
    egna = await produktkalla.kundens_produkter(storage, tenant_id)
    nyckel = produktkalla.produktnyckel
    fran = nyckel(payload.fran)
    if not fran or produktkalla.matcha(payload.fran, egna):
        raise _fel(
            422, "produkten_finns",
            "Produkten finns bland era produkter. Dess fakta behöver inte flyttas.",
            "The product is one of your products. Its facts do not need to be moved.",
        )
    till: str | None = None
    if nyckel(payload.till):
        till = next((p["namn"] for p in egna if nyckel(p["namn"]) == nyckel(payload.till)), None)
        if till is None:
            raise _fel(
                422, "okand_produkt",
                "Välj en av era produkter, eller hela företaget.",
                "Choose one of your products, or the whole company.",
                produkter=[p["namn"] for p in egna],
            )
    rubrikdel = till or tenant.get("tenant_name") or "Företaget"

    artiklar = [a for a in await storage.list_kb(tenant_id) if not a.get("is_placeholder")]
    titlar = {titelnyckel(a.get("title", "")) for a in artiklar}
    # Artiklarna ur webbplatsen är en per produkt och slag (sammanfoga_saljfakta).
    upptagna = {
        a["slag"] for a in artiklar
        if a.get("category") == KB_SALJ and a.get("ursprung") and nyckel(a.get("produkt")) == nyckel(till)
    }
    flyttade: set[str] = set()
    krockar: list[dict] = []
    for artikel in artiklar:
        if artikel.get("category") != KB_SALJ or artikel.get("slag") not in SALJSLAG:
            continue
        if nyckel(artikel.get("produkt")) != fran:
            continue
        titel = _flyttad_titel(artikel.get("title", ""), str(artikel.get("produkt") or ""), rubrikdel)
        krock = None
        if artikel.get("ursprung") and artikel["slag"] in upptagna:
            krock = "slag_finns"
        elif titel != artikel.get("title") and titelnyckel(titel) in titlar:
            krock = "rubrik_finns"
        if krock is None and not await storage.satt_kb_produkt(
            tenant_id, str(artikel["id"]), produkt=till, title=titel
        ):
            krock = "slag_finns"
        if krock:
            krockar.append(
                {"artikel_id": str(artikel["id"]), "title": artikel.get("title", ""), "slag": artikel["slag"], "kod": krock}
            )
            continue
        flyttade.add(str(artikel["id"]))
        titlar.add(titelnyckel(titel))
        if artikel.get("ursprung"):
            upptagna.add(artikel["slag"])

    # Förslagen som väntar följer med. Ett som ändrar en artikel följer sin
    # artikel; ett nytt får inte bli den andra artikeln för samma slag.
    vantar = [f for f in await storage.list_kb_forslag(tenant_id, status="vantar") if f.get("slag") in SALJSLAG]
    vantande_slag = {f["slag"] for f in vantar if not f.get("ersatter_artikel_id") and nyckel(f.get("produkt")) == nyckel(till)}
    forslag = 0
    for rad in vantar:
        if nyckel(rad.get("produkt")) != fran:
            continue
        ersatter = str(rad.get("ersatter_artikel_id") or "")
        if ersatter:
            if ersatter not in flyttade:
                continue  # artikeln stod kvar (redovisad ovan): förslaget står kvar hos den
        elif rad["slag"] in upptagna or rad["slag"] in vantande_slag:
            krockar.append({"forslag_id": str(rad["id"]), "title": rad.get("title", ""), "slag": rad["slag"], "kod": "slag_finns"})
            continue
        titel = _flyttad_titel(rad.get("title", ""), str(rad.get("produkt") or ""), rubrikdel)
        if await storage.satt_kb_forslag_produkt(tenant_id, str(rad["id"]), produkt=till, title=titel):
            forslag += 1
            if not ersatter:
                vantande_slag.add(rad["slag"])
    if flyttade:
        await versioner.bumpa_kb(tenant_id)
    return {"fran": payload.fran.strip(), "till": till, "flyttade": len(flyttade), "forslag": forslag, "krockar": krockar}


@router.get("/api/kb/kallor")
async def kb_kallor(request: Request, tenant: dict = Depends(require_tenant)) -> dict:
    """Källorna i kundens kunskapsbas: varje sida med antal artiklar och
    väntande förslag, om kunden lagt till den själv, och när och hur den
    senast hämtades (P7: Lägg till sida och Hämta om per källa).

    En källa hämtas om med POST /api/kb/skanna, `adresser: [url]` och
    `hamta_om: true`.
    """
    from ..kb_skanning import MAX_ADRESSER

    storage = request.app.state.storage
    tenant_id = tenant["tenant_id"]
    skanningar = await storage.list_kb_skanningar(tenant_id, limit=50)
    tillagda = _tillagda_adresser(skanningar, None)
    kallor: dict[str, dict] = {}

    def kalla(url: str | None) -> dict | None:
        if not url or not isinstance(url, str):
            return None
        return kallor.setdefault(
            url,
            {"url": url, "artiklar": 0, "forslag": 0, "tillagd_av_kund": url in tillagda,
             "senast_hamtad": None, "via": None, "lasbar": None},
        )

    def adresser_i(rad: dict) -> list[str]:
        ur_belagg = [post.get("source_url") for post in (rad.get("belagg") or []) if isinstance(post, dict)]
        return list(dict.fromkeys(u for u in [*ur_belagg, rad.get("source_url")] if u))

    for artikel in await storage.list_kb(tenant_id):
        if artikel.get("is_placeholder"):
            continue
        for url in adresser_i(artikel):
            kalla(url)["artiklar"] += 1
    for forslag in await storage.list_kb_forslag(tenant_id, status="vantar"):
        for url in adresser_i(forslag):
            kalla(url)["forslag"] += 1
    for url in tillagda:
        kalla(url)
    # Senaste hämtningen per källa: raderna är nyast först, den första vinner.
    for rad in skanningar:
        for sida in ((rad.get("utfall") or {}).get("sidor") or {}).get("lasta") or []:
            post = kallor.get(sida.get("url")) if isinstance(sida, dict) else None
            if post is not None and post["senast_hamtad"] is None:
                post.update(
                    senast_hamtad=rad.get("klar_at") or rad.get("startad_at"),
                    via=sida.get("via"),
                    lasbar=sida.get("lasbar"),
                )
    ordnade = sorted(kallor.values(), key=lambda k: (not k["tillagd_av_kund"], -k["artiklar"], -k["forslag"], k["url"]))
    return {
        "webbplats": await _kundens_webbplats(storage, tenant_id),
        "kallor": ordnade,
        "tillagda": len(tillagda),
        "tillagda_tak": MAX_ADRESSER,
    }


@router.post("/api/kb/forslag", status_code=201)
async def skapa_kb_forslag(
    request: Request, payload: KbForslagChattRequest, tenant: dict = Depends(require_tenant)
) -> dict:
    """Text ur Hjälprutans samtal som ett VÄNTANDE förslag i nyckelns egen
    kunskapsbas (docs/PLAN-HJALPRUTAN-2026-11-25.md, del 3).

    Kundens nyckel, kundens tenant: Snajps agent skriver aldrig över gränsen
    mellan kunder. Förslaget blir en artikel först när kunden lägger till det
    på den vanliga beslutsvägen (INV-LEARN-001). Samma kontroller som övriga
    skrivningar här: längderna i schemat, kategorin mot kunskapsbasens fack,
    och ingen dubblett av en artikel eller ett väntande förslag med samma
    rubrik (`titelnyckel`).
    """
    from uuid import UUID

    from ..config import KB_CATEGORIES

    storage = request.app.state.storage
    tenant_id = tenant["tenant_id"]
    kategori = (payload.category or "ovrigt").strip() or "ovrigt"
    if kategori not in KB_CATEGORIES:
        raise HTTPException(status_code=422, detail="Okänd kategori för kunskapsbasen.")
    titel = payload.title.strip()
    innehall = payload.content.strip()
    if len(titel) < 3 or len(innehall) < 10:
        raise HTTPException(status_code=422, detail="Rubriken eller texten är för kort.")
    nyckel = titelnyckel(titel)
    if not nyckel:
        raise HTTPException(status_code=422, detail="Rubriken behöver minst ett ord.")
    if nyckel in {titelnyckel(t) for t in await _egna_titlar(storage, tenant_id)}:
        raise HTTPException(status_code=409, detail="Det finns redan en artikel med den rubriken.")
    if nyckel in {titelnyckel(f.get("title", "")) for f in await storage.list_kb_forslag(tenant_id, status="vantar")}:
        raise HTTPException(status_code=409, detail="Ett förslag med den rubriken väntar redan.")
    # Vem som lade förslaget: X-Snajp-User sätts av Next-proxyn ur sessionen.
    # Ett värde som inte är ett uuid sparas inte.
    skapad_av = None
    try:
        skapad_av = str(UUID(request.headers.get("x-snajp-user") or ""))
    except ValueError:
        skapad_av = None
    forslag = await storage.skapa_kb_forslag(
        tenant_id,
        title=titel,
        content=innehall,
        category=kategori,
        kalla=payload.kalla,
        skapad_av=skapad_av,
    )
    forslag.setdefault("kalla", payload.kalla)
    return forslag


@router.post("/api/kb/forslag/beslut")
async def besluta_kb_forslag(
    request: Request, payload: KbForslagBeslutRequest, tenant: dict = Depends(require_tenant)
) -> dict:
    """Lägger till eller avvisar utkast. Ett tillagt utkast blir en NY artikel,
    med samma väg som en handskriven (inbäddning, KB-versionen bumpas). Finns
    rubriken redan i basen när kunden trycker, hoppas utkastet över och räknas
    som `fanns_redan`: kundens egna artiklar ändras aldrig.

    Ett undantag (P7): ett förslag som bär `ersatter_artikel_id` byter texten
    på den artikeln, på samma id, och bara när artikeln själv kom ur kundens
    webbplats (`ursprung` satt). Det är det ändrade faktumet kunden såg
    bredvid det gamla och godkände."""
    from ..cache import versioner

    settings = get_settings()
    storage = request.app.state.storage
    tenant_id = tenant["tenant_id"]
    tillagda: list[str] = []
    avvisade: list[str] = []
    fanns_redan: list[str] = []
    artiklar = [a for a in await storage.list_kb(tenant_id) if not a.get("is_placeholder")]
    titlar = {titelnyckel(a.get("title", "")) for a in artiklar}
    # Artiklar ur webbplatsen: bara de kan ersättas av ett förslag (P7).
    ur_webbplatsen = {str(a["id"]) for a in artiklar if a.get("ursprung")}

    for forslag_id in dict.fromkeys(payload.ids):
        if payload.beslut == "avvisa":
            if await storage.besluta_kb_forslag(tenant_id, forslag_id, status="avvisad"):
                avvisade.append(forslag_id)
            continue
        # Läses utan anspråk. Inbäddningen (ett nätanrop) räknas först, och
        # artikeln och beslutet skrivs sedan i EN transaktion
        # (lagg_till_kb_forslag). Förut märktes utkastet tillagt och
        # committades före artikeln, så att ett avbrott däremellan lämnade
        # utkastet tillagt utan artikel och borta ur listan (Codex 2026-11-19).
        forslag = await storage.hamta_vantande_kb_forslag(tenant_id, forslag_id)
        if not forslag:
            continue
        nyckel = titelnyckel(forslag["title"])
        # Ett förslag som ersätter kundens artikel ur webbplatsen bär samma
        # rubrik som den: det är artikeln som ändras, ingen dubblett.
        ersatter = str(forslag.get("ersatter_artikel_id") or "") in ur_webbplatsen
        if nyckel in titlar and not ersatter:
            # Kunden har redan en artikel med den rubriken. Den rörs inte;
            # utkastet lämnar listan som avvisat.
            if await storage.besluta_kb_forslag(tenant_id, forslag_id, status="avvisad"):
                fanns_redan.append(forslag_id)
            continue
        embedding = None
        if not settings.is_simulation():
            from ..agent.embeddings import embed_text

            embedding = await embed_text(f"{forslag['title']}\n{forslag['content']}")
        if not await storage.lagg_till_kb_forslag(tenant_id, forslag_id, embedding=embedding):
            continue  # ett annat klick hann före
        # Svarscachen ogiltigförklaras direkt efter varje sparad artikel, inte
        # efter hela loopen: faller nästa utkast står den här artikeln kvar,
        # och då får gamla svar inte leva vidare i 21 dagar (Codex runda 2).
        await versioner.bumpa_kb(tenant_id)
        titlar.add(nyckel)
        tillagda.append(forslag_id)

    return {"tillagda": tillagda, "avvisade": avvisade, "fanns_redan": fanns_redan}


@router.post("/api/kb/extrahera")
async def extrahera_pdf(
    payload: KbExtraheraRequest, tenant: dict = Depends(require_tenant)
) -> dict:
    """PDF till text, för en SYNLIG förhandsvisning innan något sparas.

    Kunskapsbasens egen invändning mot att göra om PDF (components/settings/
    Kunskapsbas.tsx: "en halvläst PDF ger tyst sönderhackad text som agenten
    sedan citerar som om den vore korrekt") gäller det TYSTA. Den invändningen
    besvaras inte genom att fortsätta låta bli, den besvaras genom att göra
    extraktionen SYNLIG: den här endpointen extraherar och returnerar texten
    plus en varning när textlagret ser tunt eller tomt ut, men skriver
    ingenting. Kunden läser förhandsvisningen och godkänner den, precis som
    den skrivna texten i textrutan, genom samma POST /api/kb som resten av
    kunskapsbasen redan använder. Ingenting skrivs härifrån, och filen sparas
    aldrig, bara textlagret som extraherades ur den.

    tenant-beroendet finns bara för att stänga ytan för oinloggad trafik —
    extraktionen är beräkning utan sidoeffekt och rör inte tenantens data.
    """
    try:
        mimetyp, data = _dekoda_data_url(payload.data_url)
    except ValueError as fel:
        raise HTTPException(status_code=422, detail=f"Ogiltig fil: {fel}") from fel

    if mimetyp != "application/pdf":
        raise HTTPException(
            status_code=422, detail=f"Bara PDF stöds här, filen är {mimetyp}."
        )
    if not data:
        raise HTTPException(status_code=422, detail="Filen är tom.")
    if len(data) > MAX_PDF_BYTES:
        raise HTTPException(
            status_code=422,
            detail=(
                f"Filen är {len(data) // 1024 // 1024} MB, taket är "
                f"{MAX_PDF_BYTES // 1024 // 1024} MB."
            ),
        )

    import io

    from pypdf import PdfReader

    try:
        reader = PdfReader(io.BytesIO(data))
        sidor = len(reader.pages)
        text = "\n".join(sida.extract_text() or "" for sida in reader.pages).strip()
    except Exception as orsak:  # noqa: BLE001 — pypdf kastar flera olika typer
        # pypdf:s egen text ("EOF marker not found") säger kunden ingenting.
        logger.warning("PDF gick inte att läsa: %s", orsak)
        raise HTTPException(
            status_code=422,
            detail="PDF:en gick inte att läsa. Den kan vara skadad eller "
            "lösenordsskyddad. Prova en annan fil, eller klistra in texten.",
        ) from orsak

    if sidor == 0:
        raise HTTPException(status_code=422, detail="PDF:en har inga sidor.")

    varning = None
    if not text:
        varning = (
            "Textlagret är tomt. Det här är troligen en skannad PDF utan "
            "maskinläsbar text. Klistra in texten för hand i stället."
        )
    elif len(text) / sidor < GLEST_TROSKEL_TECKEN_PER_SIDA:
        varning = (
            "Textlagret är mycket glest i förhållande till sidantalet. Läs "
            "igenom förhandsvisningen noga innan du lägger till den, det kan "
            "vara en delvis skannad eller bildbaserad PDF."
        )

    return {"text": text, "sidor": sidor, "varning": varning}
