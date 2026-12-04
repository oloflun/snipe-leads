"""Kunskaps-API:t, version 1 (/api/knowledge/v1).

Det versionerade API:t mot supportagentens kunskapsbas: läs in en kunds
webbplats, följ inläsningen, granska utkasten, och läs och skriv artiklar,
företagsprofil och kunskapsluckor. Planen och faserna står i
docs/PLAN-KUNSKAPS-API-2026-12-01.md.

Fas 1 är EN YTA ovanpå det som redan finns, inte ett andra system:
inläsningen är webbplatsskanningen (app/kb_skanning.py), utkasten är
förslagen (migration 121), luckorna är agentens förslag (migration 051) och
profilen är affärskontexten. Varje endpoint här anropar samma kod som den
interna ytan under /api/kb, så de två kan inte glida isär.

Fyra regler i kodbasen styr formen, och API:t följer dem:

1. **Nyckeln avgör kunden.** Ingen kund-id i sökvägen (app/api/deps.py). En
   nyckel når sin egen kunskapsbas och ingen annans, och ett id som tillhör
   en annan kund svarar 404 som om det inte fanns.
2. **Inläsningen skriver utkast, aldrig artiklar** (INV-LEARN-001, beslutet
   2026-11-18). En människa lägger till dem: `POST /suggestions/decision`.
3. **Profilen är underlag, inte instruktion.** Den går in i agentens samtal i
   användarposition, inramad och kapad till 4 000 tecken (INV-SEC-009), och
   är uttryckligen ingen faktakälla.
4. **Löpande omläsning är tillägget `kb_autoingest`** och finns inte här.

Formen är CRM-API:ts (app/api/crm_v1.py): engelska fältnamn, fel på engelska
och svenska i `{"detail": {"code", "message", "meddelande"}}`, valfri
`Idempotency-Key` på POST, 429 med `Retry-After`.

    X-API-Key          kundens egen nyckel. Nycklar med omfång når bara CRM-API:t.
    Idempotency-Key    valfri på POST /ingest: samma nyckel ger samma svar i ett dygn
    429 + Retry-After  600 anrop per minut och kund
"""

from __future__ import annotations

import hashlib
from datetime import date
from typing import Any, Literal

from fastapi import APIRouter, Depends, HTTPException, Query, Request, Response
from fastapi.openapi.utils import get_openapi
from fastapi.responses import JSONResponse
from pydantic import BaseModel, ConfigDict, Field

from .. import kunskapsluckor
from ..config import KB_CATEGORIES
from .deps import kraev_uuid, require_tenant
from .rate_limit import RateLimitExceededError, RateLimitRule, SlidingWindowRateLimiter

router = APIRouter(prefix="/api/knowledge/v1", tags=["Snajp Knowledge"])

VERSION = "1.0.0"
#: Kontextdokumentets slag för företagsprofilen (affärskontexten).
PROFIL = "product_marketing"
#: Så mycket av profilen når agenten (app/agent/support_agent.py).
PROFIL_NAR_AGENTEN = 4000
_TAK = RateLimitRule(max_requests=600, window_seconds=60)
_begransare = SlidingWindowRateLimiter()


def nollstall_tak() -> None:
    """Bara för tester."""
    _begransare._hits.clear()


def fel(status: int, kod: str, en: str, sv: str, **mer: Any) -> HTTPException:
    return HTTPException(status_code=status, detail={"code": kod, "message": en, "meddelande": sv, **mer})


async def kund(request: Request, response: Response, tenant: dict = Depends(require_tenant)) -> dict:
    """Dependency: kundens egen nyckel, inom taket."""
    nyckel = f"kunskap:{tenant['tenant_id']}"
    try:
        _begransare.check(nyckel, _TAK)
    except RateLimitExceededError:
        raise HTTPException(
            status_code=429,
            detail={"code": "rate_limited", "message": "Too many requests. Retry in a minute.",
                    "meddelande": "För många anrop. Försök igen om en minut."},
            headers={"Retry-After": "60", "X-RateLimit-Limit": str(_TAK.max_requests),
                     "X-RateLimit-Remaining": "0"},
        ) from None
    response.headers["X-RateLimit-Limit"] = str(_TAK.max_requests)
    response.headers["X-RateLimit-Remaining"] = str(max(_TAK.max_requests - len(_begransare._hits[nyckel]), 0))
    return tenant


def _iso(varde: Any) -> str | None:
    if varde is None:
        return None
    return varde.isoformat() if hasattr(varde, "isoformat") else str(varde)


# -- Formerna ut -------------------------------------------------------------


def artikel_ut(rad: dict[str, Any]) -> dict[str, Any]:
    return {
        "id": str(rad.get("id")),
        "title": rad.get("title"),
        "content": rad.get("content"),
        "category": rad.get("category"),
        "source_url": rad.get("source_url"),
        "valid_until": _iso(rad.get("giltig_till")),
        # Exempelrader som följde med en testarbetsyta. De försvinner när
        # kundens eget innehåll kommer in.
        "placeholder": bool(rad.get("is_placeholder")),
        "created_at": _iso(rad.get("created_at")),
    }


def utkast_ut(rad: dict[str, Any]) -> dict[str, Any]:
    return {
        "id": str(rad.get("id")),
        "title": rad.get("title"),
        "content": rad.get("content"),
        "category": rad.get("category"),
        "source_url": rad.get("source_url"),
        "confidence": rad.get("confidence"),
        "warnings": list(rad.get("varningar") or []),
        "origin": {"skanning": "website", "chatt": "chat", "agent": "agent"}.get(
            rad.get("kalla") or "skanning", "website"
        ),
        "created_at": _iso(rad.get("created_at")),
    }


def inlasning_ut(rad: dict[str, Any] | None) -> dict[str, Any] | None:
    if not rad:
        return None
    return {
        "id": str(rad.get("id")),
        "url": rad.get("webbplats"),
        "status": {"pagar": "running", "klar": "completed", "fel": "failed"}.get(rad.get("status") or "", "failed"),
        "started_at": _iso(rad.get("startad_at")),
        "finished_at": _iso(rad.get("avslutad_at")),
        "pages_read": rad.get("sidor"),
        "pages_readable": rad.get("lasbara_sidor"),
        "suggestions_created": rad.get("forslag"),
        "already_known": rad.get("redan_fanns"),
        "error": rad.get("fel"),
    }


def lucka_ut(rad: dict[str, Any]) -> dict[str, Any]:
    innehall = rad.get("content") or {}
    if isinstance(innehall, str):
        import json

        try:
            innehall = json.loads(innehall)
        except ValueError:
            innehall = {}
    return {
        "id": str(rad.get("id")),
        "title": innehall.get("title") or rad.get("title"),
        "suggested_answer": innehall.get("content"),
        "category": innehall.get("category") or "ovrigt",
        "times_asked": kunskapsluckor.antal(rad),
        "status": {"ny": "open", "godkand": "answered", "avfard": "dismissed"}.get(rad.get("status") or "", "open"),
        "created_at": _iso(rad.get("created_at")),
    }


# -- Formerna in -------------------------------------------------------------


class _Kropp(BaseModel):
    model_config = ConfigDict(extra="forbid")


class IngestIn(_Kropp):
    url: str = Field(..., min_length=4, max_length=300, description="The customer's own website.")


class ArticleIn(_Kropp):
    title: str = Field(..., min_length=3, max_length=200)
    content: str = Field(..., min_length=10, max_length=8000)
    category: str = Field(default="ovrigt", max_length=40)
    source_url: str | None = Field(default=None, max_length=2048)
    valid_until: date | None = Field(default=None, description="After this date the agent no longer uses the article.")


class ArticlesIn(_Kropp):
    articles: list[ArticleIn] = Field(..., min_length=1, max_length=50)


class DecisionIn(_Kropp):
    ids: list[str] = Field(..., min_length=1, max_length=50)
    decision: Literal["add", "reject"]


class ProfileIn(_Kropp):
    content: str = Field(..., min_length=1, max_length=50000)


class AnswerIn(_Kropp):
    gap_id: str = Field(..., description="The gap being answered.")
    title: str | None = Field(default=None, min_length=3, max_length=200)
    content: str | None = Field(
        default=None, min_length=10, max_length=8000,
        description="Your own answer. Leave out to accept the suggested answer as it is.",
    )
    category: str | None = Field(default=None, max_length=40)


def _kategori(varde: str | None) -> str:
    kategori = (varde or "ovrigt").strip() or "ovrigt"
    if kategori not in KB_CATEGORIES:
        raise fel(422, "unknown_category", "Unknown category.", "Okänd kategori för kunskapsbasen.",
                  categories=list(KB_CATEGORIES))
    return kategori


# -- Idempotens --------------------------------------------------------------


async def _idempotent(request: Request, tenant: dict, arbete) -> Response:
    """Kör `arbete` (→ (statuskod, svar)) högst en gång per Idempotency-Key.

    Samma lagring och samma regler som CRM-API:t (crm_v1._idempotent): samma
    nyckel med samma kropp ger det sparade svaret, samma nyckel med en annan
    kropp avvisas."""
    from ..crm import lagring

    nyckel = (request.headers.get("Idempotency-Key") or "").strip()
    if len(nyckel) > 200:
        raise fel(422, "idempotency_key_too_long", "Idempotency-Key is at most 200 characters.",
                  "Idempotency-Key får vara högst 200 tecken.")
    if not nyckel:
        status, svar = await arbete()
        return JSONResponse(svar, status_code=status)
    storage = request.app.state.storage
    kroppshash = hashlib.sha256(await request.body()).hexdigest()
    vag = f"{request.method} {request.url.path}"
    sparad = await lagring.las_idempotens(storage, tenant["tenant_id"], nyckel)
    if sparad:
        if sparad["vag"] != vag or sparad["kroppshash"] != kroppshash:
            raise fel(422, "idempotency_key_reused", "This Idempotency-Key was used for a different request.",
                      "Den här Idempotency-Key har använts för ett annat anrop.")
        return JSONResponse(sparad["svar"], status_code=sparad["statuskod"], headers={"Idempotent-Replayed": "true"})
    status, svar = await arbete()
    try:
        await lagring.spara_idempotens(storage, tenant["tenant_id"], nyckel, vag=vag, kroppshash=kroppshash,
                                       statuskod=status, svar=svar)
    except Exception:  # noqa: BLE001 — ett sparat svar är en bekvämlighet, inte ett villkor
        pass
    return JSONResponse(svar, status_code=status)


# -- Läget -------------------------------------------------------------------


@router.get("/status", summary="Where the knowledge base stands")
async def lage(request: Request, tenant: dict = Depends(kund)) -> dict:
    """Counts of articles, suggestions waiting for a decision and open gaps, the
    latest website ingest, and whether a company profile exists."""
    from . import kb

    storage = request.app.state.storage
    tenant_id = tenant["tenant_id"]
    artiklar = await storage.list_kb(tenant_id)
    vantande = await storage.list_kb_forslag(tenant_id, status="vantar")
    luckor = [r for r in await storage.list_agent_suggestions(tenant_id, status="ny", limit=200)
              if r.get("kind") == "kb_article"]
    senaste = await kb._pagaende_skanning(storage, tenant_id) or await storage.senaste_kb_skanning(tenant_id)
    profil = await storage.get_latest_context_doc(tenant_id, kind=PROFIL)
    return {
        "tenant": tenant["tenant_name"],
        "articles": len([a for a in artiklar if not a.get("is_placeholder")]),
        "placeholder_articles": len([a for a in artiklar if a.get("is_placeholder")]),
        "suggestions_waiting": len(vantande),
        "gaps_open": len(luckor),
        "latest_ingest": inlasning_ut(senaste),
        "profile": bool(profil and (profil.get("content") or "").strip()),
    }


# -- Inläsning ---------------------------------------------------------------


@router.post("/ingest", status_code=202, summary="Read the customer's website into suggestions")
async def las_in(request: Request, kropp: IngestIn, tenant: dict = Depends(kund)) -> Response:
    """Starts reading the website. Answers at once with a `job_id`; follow it with
    `GET /jobs/{job_id}`.

    The read respects robots.txt, starts from the sitemap and the start page, and
    stays on the customer's own domain. It never writes articles: the result is
    suggestions that a person adds or rejects (`GET /suggestions`). One read at a
    time per customer: starting again while one is running returns the running one.
    """
    from . import kb
    from .schemas import KbSkannaRequest

    async def arbete() -> tuple[int, dict]:
        try:
            svar = await kb.skanna_webbplats(
                request, KbSkannaRequest(webbplats=kropp.url, spara=True, startad_av="kund"), tenant
            )
        except HTTPException as orsak:
            sv = orsak.detail if isinstance(orsak.detail, str) else "Inläsningen kunde inte starta."
            if orsak.status_code == 429:
                raise fel(429, "ingest_rate_limited", "Too many ingests in the last hour. Try again later.", sv) from None
            raise fel(422, "invalid_url",
                      "The address cannot be read. Give the customer's own public website.", sv) from None
        pagar = svar.get("status") == "pagar"
        return 202, {
            "job_id": svar.get("job_id"),
            "status": "running" if pagar else "queued",
            "url": svar.get("webbplats"),
            # Sant när en inläsning redan pågick: då startades ingen ny.
            "already_running": pagar,
            "ingest": inlasning_ut(svar.get("skanning")),
        }

    return await _idempotent(request, tenant, arbete)


@router.get("/jobs/{job_id}", summary="Follow an ingest")
async def jobb(request: Request, job_id: str, tenant: dict = Depends(kund)) -> dict:
    """`queued`, `running`, `completed` or `failed`, with page and draft counts when
    done. A job is kept for an hour; after that, read `GET /status`."""
    kraev_uuid(job_id, "Jobbet")
    job = await request.app.state.jobs.get(job_id)
    # Ett jobb som tillhör en annan kund svarar som ett som inte finns.
    if not job or job.get("tenant_id") != tenant["tenant_id"]:
        raise fel(404, "job_not_found", "The job does not exist or has expired.",
                  "Jobbet finns inte eller har städats bort.")
    resultat = job.get("result") if isinstance(job.get("result"), dict) else {}
    status = {"queued": "queued", "processing": "running", "completed": "completed", "failed": "failed"}.get(
        job.get("status") or "", "running"
    )
    return {
        "job_id": job_id,
        "status": status,
        "url": resultat.get("webbplats"),
        "pages_read": resultat.get("sidor"),
        "pages_readable": resultat.get("lasbara_sidor"),
        "pages_blocked_by_robots": resultat.get("blockerade"),
        "sitemap_urls": resultat.get("sitemap_adresser"),
        "drafts": len(resultat.get("artiklar") or []) if status == "completed" else None,
        "missing_topics": list(resultat.get("saknas") or []),
        "errors": list(resultat.get("fel") or []),
        "error": job.get("error"),
    }


# -- Utkasten ----------------------------------------------------------------


@router.get("/suggestions", summary="Suggestions waiting for a decision")
async def utkast(request: Request, tenant: dict = Depends(kund)) -> dict:
    """Drafts from the website ingest and from conversations. Nothing here is used by
    the agent until a person adds it."""
    rader = await request.app.state.storage.list_kb_forslag(tenant["tenant_id"], status="vantar")
    return {"suggestions": [utkast_ut(r) for r in rader]}


@router.post("/suggestions/decision", summary="Add or reject suggestions")
async def besluta(request: Request, kropp: DecisionIn, tenant: dict = Depends(kund)) -> dict:
    """`add` turns each suggestion into a new article. An existing article is never
    changed: a suggestion whose title already exists is skipped and reported under
    `already_existed`."""
    from . import kb
    from .schemas import KbForslagBeslutRequest

    for varde in kropp.ids:
        kraev_uuid(varde, "Förslaget")
    svar = await kb.besluta_kb_forslag(
        request,
        KbForslagBeslutRequest(ids=kropp.ids, beslut="lagg_till" if kropp.decision == "add" else "avvisa"),
        tenant,
    )
    return {"added": svar["tillagda"], "rejected": svar["avvisade"], "already_existed": svar["fanns_redan"]}


# -- Artiklarna --------------------------------------------------------------


@router.get("/articles", summary="List articles")
async def artiklar(request: Request, tenant: dict = Depends(kund)) -> dict:
    """Every article, also expired ones (`valid_until` passed), which the agent no
    longer uses."""
    rader = await request.app.state.storage.list_kb(tenant["tenant_id"])
    return {"articles": [artikel_ut(r) for r in rader]}


@router.post("/articles", status_code=201, summary="Add articles written by a person")
async def skapa_artiklar(request: Request, kropp: ArticlesIn, tenant: dict = Depends(kund)) -> dict:
    """For text a person has written or checked: a policy, a price list, an FAQ. One
    article per question works best. `without_embedding` counts articles saved
    without a search vector; they are found by keyword only until re-indexed."""
    from . import kb
    from .schemas import KbArticle, KbArticleRequest

    inne = [
        KbArticle(title=a.title.strip(), content=a.content.strip(), category=_kategori(a.category),
                  source_url=a.source_url, giltig_till=a.valid_until)
        for a in kropp.articles
    ]
    svar = await kb.add_kb_articles(request, KbArticleRequest(articles=inne), tenant)
    return {
        # Lagringen svarar med artikelns huvud, inte dess text. Texten är den
        # som nyss skickades in, och läggs till så att svaret är hela artikeln.
        "created": [artikel_ut({**r, "content": r.get("content") or a.content})
                    for r, a in zip(svar["created"], inne, strict=True)],
        "with_embedding": svar["embeddings"],
        "without_embedding": svar["utan_vektor"],
    }


@router.delete("/articles/{article_id}", status_code=204, summary="Delete an article")
async def radera_artikel(request: Request, article_id: str, tenant: dict = Depends(kund)) -> Response:
    from ..cache import versioner

    kraev_uuid(article_id, "Artikeln")
    if not await request.app.state.storage.delete_kb_article(tenant["tenant_id"], article_id):
        raise fel(404, "article_not_found", "The article does not exist.", "Artikeln finns inte.")
    await versioner.bumpa_kb(tenant["tenant_id"])
    return Response(status_code=204)


# -- Företagsprofilen --------------------------------------------------------


def profil_ut(rad: dict[str, Any] | None) -> dict[str, Any] | None:
    if not rad or not (rad.get("content") or "").strip():
        return None
    text = rad["content"]
    return {
        "content": text,
        "source": rad.get("source") or None,
        "updated_at": _iso(rad.get("created_at")),
        # Agenten får de första 4 000 tecknen. Resten sparas men når den inte.
        "reaches_agent": min(len(text), PROFIL_NAR_AGENTEN),
        "truncated_for_agent": len(text) > PROFIL_NAR_AGENTEN,
    }


@router.get("/profile", summary="The company profile")
async def profil(request: Request, tenant: dict = Depends(kund)) -> dict:
    """What the company sells, to whom and in what tone. The agent gets it with
    every conversation as background, clearly marked as written by the customer.
    It is not a source of facts: prices and terms belong in articles."""
    rad = await request.app.state.storage.get_latest_context_doc(tenant["tenant_id"], kind=PROFIL)
    return {"profile": profil_ut(rad)}


@router.put("/profile", summary="Replace the company profile")
async def spara_profil(request: Request, kropp: ProfileIn, tenant: dict = Depends(kund)) -> dict:
    """The same document as the workspace's business context, so the Leads agent
    reads it too. The earlier version is kept in history."""
    from .leads import materialize_product_marketing

    storage = request.app.state.storage
    text = kropp.content.strip()
    if not text:
        raise fel(422, "profile_empty", "The profile is empty.", "Profilen är tom.")
    rad = await storage.save_context_doc(tenant["tenant_id"], kind=PROFIL, content=text, source="api")
    materialize_product_marketing(tenant["tenant_id"], text)
    return {"profile": profil_ut(rad)}


# -- Kunskapsluckorna --------------------------------------------------------


@router.get("/gaps", summary="Questions the knowledge base could not answer")
async def luckor(request: Request, limit: int = Query(50, ge=1, le=200), tenant: dict = Depends(kund)) -> dict:
    """Topics the agent met in a conversation and found no article for, each with the
    answer it would suggest. One entry per topic, the most asked first
    (`times_asked`), then the newest."""
    rader = await request.app.state.storage.list_agent_suggestions(tenant["tenant_id"], status="ny", limit=200)
    ut = [lucka_ut(r) for r in rader if r.get("kind") == "kb_article"]
    ut.sort(key=lambda r: r["times_asked"], reverse=True)
    return {"gaps": ut[:limit]}


@router.post("/answers", status_code=201, summary="Answer a gap")
async def svara(request: Request, kropp: AnswerIn, tenant: dict = Depends(kund)) -> dict:
    """Accepts the suggested answer, or replaces it with your own `content`. Either
    way the answer becomes an article, written by this call and never by the agent,
    and the gap is closed."""
    from . import kb
    from .schemas import KbArticle, KbArticleRequest

    kraev_uuid(kropp.gap_id, "Luckan")
    storage = request.app.state.storage
    tenant_id = tenant["tenant_id"]
    oppna = {str(r.get("id")): r for r in await storage.list_agent_suggestions(tenant_id, status="ny", limit=200)
             if r.get("kind") == "kb_article"}
    rad = oppna.get(kropp.gap_id)
    if rad is None:
        raise fel(404, "gap_not_found", "The gap does not exist or is already answered.",
                  "Luckan finns inte eller är redan besvarad.")
    forslag = lucka_ut(rad)
    titel = (kropp.title or forslag["title"] or "").strip()
    text = (kropp.content or forslag["suggested_answer"] or "").strip()
    if len(titel) < 3 or len(text) < 10:
        raise fel(422, "answer_too_short", "The answer needs a title and at least ten characters of text.",
                  "Svaret behöver en rubrik och minst tio tecken text.")
    kategori = _kategori(kropp.category or forslag["category"])
    # Artikeln först, luckan sedan: faller artikeln står luckan kvar öppen och
    # går att besvara igen, i stället för att vara stängd utan svar.
    svar = await kb.add_kb_articles(
        request,
        KbArticleRequest(articles=[KbArticle(title=titel[:200], content=text[:8000], category=kategori)]),
        tenant,
    )
    await storage.update_agent_suggestion_status(tenant_id, kropp.gap_id, status="godkand")
    return {
        "article": artikel_ut({**svar["created"][0], "content": text[:8000]}),
        "gap_id": kropp.gap_id,
        "used_suggested_answer": kropp.content is None,
    }


# -- Specifikationen ---------------------------------------------------------

_BESKRIVNING = """
The knowledge base behind the Snajp support agent.

**Authentication.** `X-API-Key` with the customer's own key. The key decides which customer the
call concerns; there is no customer id in the path, and an id belonging to another customer
answers 404.

**How knowledge gets in.** `POST /ingest` reads the customer's website and produces
*suggestions*. Nothing reaches the agent until a person adds it with
`POST /suggestions/decision`. Text a person has written goes in directly with `POST /articles`.

**Rate limit.** 600 requests per minute and customer, and five ingests per hour. A 429 carries
`Retry-After`.

**Errors.** `{"detail": {"code", "message", "meddelande"}}`. `code` is stable, `message` is
English, `meddelande` is Swedish.

**Idempotency.** `POST /ingest` accepts `Idempotency-Key`: the same key gives the same answer
for a day.

**Not in this version.** Registered sources with scheduled re-reading, change detection per
page, and webhooks.
"""


def specifikation() -> dict[str, Any]:
    spec = get_openapi(title="Snajp Knowledge API", version=VERSION, description=_BESKRIVNING, routes=router.routes)
    spec.setdefault("components", {}).setdefault("securitySchemes", {})["ApiKey"] = {
        "type": "apiKey", "in": "header", "name": "X-API-Key",
    }
    spec["security"] = [{"ApiKey": []}]
    return spec


@router.get("/openapi.json", summary="This specification", include_in_schema=False)
async def openapi(tenant: dict = Depends(kund)) -> dict:
    return specifikation()
