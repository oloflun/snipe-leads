"""Mottagningen av svar på Snajps svarsdomän (planen 2026-12-04, P2 "Avsändare
och svar", docs/plan-buddy/p2.md steg 6).

## Varför

En kund som skickar från sin Snajp-adress och saknar kopplad inkorg har ingen
brevlåda som Snajp läser. Svarsadressen på utskicket är då
`<trådens kod>@<svarsdomänen>` (app/leads/avsandare.py), och allt som kommer
till svarsdomänen landar i EN brevlåda hos Snajp. Den här modulen läser den.

## Regeln

**Ett svar knyts till kund och tråd genom koden i svarsadressen, aldrig genom
innehållet.** Avsändaren, ämnet och texten läses inte för att hitta kunden:
de går att förfalska och pekar ibland fel (en kollega svarar, ett bolag är
prospekt hos två kunder). Koden är 80 slumpade bitar och slås upp genom
`storage.trad_for_svarskod`, som i Postgres är en funktion som bara svarar den
som kan koden (migration 186).

## Vad som händer med ett mejl

1. **Koden känns igen:** mejlet sparas hos trådens kund och går genom samma
   leadshantering som ett svar i en kopplad inkorg (`processor._hantera_lead`:
   klassning, kön, utkast till granskning). En kopia går till adressen kunden
   angett (`vidare_till`), med prospektet som svarsadress.
2. **Adressen är en kunds Snajp-adress** (någon skrev dit i stället för att
   svara): mejlet skickas vidare till kunden. Det sparas inte, för det hör
   inte till någon tråd.
3. **Allt annat** (okänd kod, okänd mottagare): ingenting sparas hos någon
   kund. Snajp får ett plattformsärende, ett per dygn, utan mejlets ämne,
   text, avsändare eller kod.

## Av och på

Mottagningen är av tills `SNAJP_SVAR_IMAP_HOST`, `_USER` och `_PASSWORD` är
satta (`avsandare.mottagning_pa`). Av betyder två saker: brevlådan läses inte,
och ingen svarsadress med kod sätts på något utskick, så inga svar går dit.

## Märket

Brevlådan läses bara av Snajp. Olästa mejl hämtas (PEEK) och markeras lästa
först när de tagits emot; ett mejl som föll står kvar oläst och hämtas nästa
varv. Samma mejl två gånger faller som dublett hos kunden (`ingest_email`).

## Vad som aldrig får hända

Kopian går aldrig ut från en spegel (development speglar produktionen), och
ett fel i kopian tappar aldrig svaret: svaret står då redan hos kunden.
"""

from __future__ import annotations

import asyncio
import inspect
import logging
import re
import uuid
from datetime import datetime
from typing import Any
from zoneinfo import ZoneInfo

from ..config import get_settings
from .. import omfang
from ..leads import avsandare as avsandarval
from ..leads.utskicksfot import med_provlank
from ..storage.base import ar_svarskod
from . import processor
from .connectors import imap
from .ingest import ingest_email
from .models import InboundEmail

logger = logging.getLogger("snajp-support.svarsmottagning")

#: Mottagningens identitet som rapportör av plattformsärenden. Fast, samma i
#: varje miljö, och ingen användare kan ha den (samma mönster som
#: crm/supportrapport.SYSTEMRAPPORTOR).
SYSTEMRAPPORTOR = str(uuid.uuid5(uuid.NAMESPACE_URL, "https://snajp.se/mejl/svarsmottagning"))
SYSTEMRAPPORTOR_NAMN = "Snajp, svarsmottagningen"
_SIDA = "/mejl/svarsmottagning"
_KALLA = "svarsmottagning"
_TIDSTAK_SEKUNDER = 10.0
_STOCKHOLM = ZoneInfo("Europe/Stockholm")

#: Högst så många mejl om dygnet skickas vidare till en kund från dess
#: Snajp-adress (orkestratörens beslut 2026-12-05). Räknas i händelser med
#: källan `svarsmottagning_vidare`.
VIDARE_DYGNSTAK = 50

#: Mejl i svarsbrevlådan som Snajp läst men inte raderat direkt (okänd kod,
#: nekad avsändare, kopian gick inte ut, skickat vidare utan att sparas,
#: Snajps egen kopia) gallras efter så här många dagar. Brevlådan ska inte bli
#: ett andra arkiv utan gallring (orkestratörens beslut 2026-12-05); svaret
#: självt står i databasen, som har sin egen gallring. Olästa gallras aldrig.
GALLRING_DAGAR = 30
_KALLA_VIDARE = "svarsmottagning_vidare"

#: Uppgifter som går efter varvet (mejlet om ett nytt ärende). Referenserna
#: håller dem vid liv: asyncio.create_task är svag.
_pagaende: set[asyncio.Task] = set()


# -- Adresserna -----------------------------------------------------------------


def _delar(adress: object) -> tuple[str, str]:
    text = str(adress or "").strip().lower()
    if text.count("@") != 1:
        return "", ""
    lokal, doman = text.split("@")
    return lokal, doman


def koder_i(mottagare: list[str]) -> list[str]:
    """Svarskoderna bland mejlets mottagare: lokaldelen i en adress på
    svarsdomänen, när den har en kods form. Aldrig ur ämne eller text."""
    doman = avsandarval.svarsdoman()
    ut: list[str] = []
    for adress in mottagare or []:
        lokal, d = _delar(adress)
        if doman and d == doman and ar_svarskod(lokal) and lokal not in ut:
            ut.append(lokal)
    return ut


def snajpadresser_i(mottagare: list[str]) -> list[str]:
    doman = avsandarval.avsandardoman()
    ut: list[str] = []
    for adress in mottagare or []:
        lokal, d = _delar(adress)
        if doman and lokal and d == doman and f"{lokal}@{d}" not in ut:
            ut.append(f"{lokal}@{d}")
    return ut


# -- Ett mejl -------------------------------------------------------------------


def _utfall(slag: str, tenant_id: str | None = None, thread_id: str | None = None, vidare: bool = False) -> dict:
    return {"slag": slag, "tenant_id": tenant_id, "thread_id": thread_id, "vidare": vidare}


async def ta_emot(storage: Any, mejl: InboundEmail, *, provider: Any = None) -> dict[str, Any]:
    """Tar emot ett mejl ur svarsbrevlådan. Returnerar
    `{slag, tenant_id, thread_id, vidare}` där `slag` är `svar`, `dublett`,
    `vidare`, `ingen_vag`, `ej_styrkt`, `okand_avsandare`, `vidare_tak`, `testlage`,
    `slinga` eller `okand`.

    Kastar när mejlet inte gick att spara hos kunden: då ska det stå kvar
    oläst i brevlådan och hämtas igen."""
    if ar_snajps_eget(mejl):
        # Slingskyddet: Snajps kopia (eller annat Snajp skickat) som kommit
        # tillbaka blir varken ett svar eller en ny kopia (granskningen av P2
        # 2026-12-05, småsak). Räknas utan avsändare och innehåll.
        await _handelse(storage, "Svarsmottagningen stoppade ett mejl som Snajp själv skickat (slingskydd).")
        return _utfall("slinga")
    mottagare = [str(a).strip().lower() for a in (mejl.till or [])]
    for kod in koder_i(mottagare):
        traff = await storage.trad_for_svarskod(kod)
        if traff:
            return await _svar(storage, mejl, str(traff["tenant_id"]), str(traff["thread_id"]), provider)
    for adress in snajpadresser_i(mottagare):
        kund = await storage.kund_for_snajpadress(adress)
        if kund:
            return await _till_kunden(storage, mejl, str(kund["tenant_id"]), kund.get("avsandare_id"), provider)
    await _okant(storage)
    return _utfall("okand")


#: Mekanismerna som styrker From-domänen, och vilken egenskap som bär domänen.
_STYRKER = {"dmarc": "header.from", "spf": "smtp.mailfrom"}


def fran_styrkt(mejl: InboundEmail) -> bool:
    """Har mottagarservern godkänt DMARC eller SPF för From-domänen?

    Läser bara det översta Authentication-Results: det är mottagarserverns
    eget, och rader längre ner kan avsändaren ha skrivit själv. DMARC räknas
    när `header.from` är From-domänen, SPF när `smtp.mailfrom` ligger på
    From-domänen eller en domän i samma träd (studs.bolaget.se). Kommentarer
    inom parentes läses inte. Beslut 2026-12-06 (andra rättningsrundan av P2):
    From-raden går att förfalska, och prospektens adresser är ofta publika."""
    fran = avsandarval.normalisera_adress(mejl.from_email)
    if not fran or not mejl.autentisering:
        return False
    doman = fran.rsplit("@", 1)[1]
    topp = re.sub(r"\([^()]*\)", " ", str(mejl.autentisering[0]))
    delar = topp.split(";")
    if len(delar) < 2 or "=" in delar[0]:
        return False  # utan authserv-id är raden inte en servers
    for del_ in delar[1:]:
        m = re.match(r"\s*(dmarc|spf)\s*=\s*([a-z]+)(.*)$", del_, re.I | re.S)
        if not m or m.group(2).lower() != "pass":
            continue
        nyckel = _STYRKER[m.group(1).lower()]
        v = re.search(rf"(?:^|\s){re.escape(nyckel)}\s*=\s*([^\s;]+)", m.group(3), re.I)
        styrkt = avsandarval._idna(v.group(1).rsplit("@", 1)[-1]) if v else None
        if styrkt and (styrkt == doman or doman.endswith("." + styrkt) or styrkt.endswith("." + doman)):
            return True
    return False


#: Märket i Message-ID på Snajps kopior. Ett autosvar på kopian bär det i
#: In-Reply-To (imap.ar_snajp_markt läser det).
KOPIEMARKE = "snajp-kopia-"


def ar_snajps_eget(mejl: InboundEmail) -> bool:
    """Är mejlet Snajps eget: det bär Snajps märke (huvudet eller kopians
    Message-ID, `InboundEmail.snajp_markt`), eller kopians eller en notis text
    (processor.ar_snajp_notis; en vidarebefordringsregel tappar huvudena).
    From-raden läses inte: den går att förfalska (andra rättningsrundan av P2
    2026-12-06)."""
    return bool(mejl.snajp_markt) or processor.ar_snajp_notis(mejl.subject, mejl.body_text)


async def _svar(storage: Any, mejl: InboundEmail, tenant_id: str, thread_id: str, provider: Any) -> dict[str, Any]:
    from .. import testlage

    trad = await storage.get_outreach_thread(tenant_id, thread_id)
    if trad is None:
        await _okant(storage)
        return _utfall("okand")
    tenant = await storage.get_tenant(tenant_id) or {}
    # Testläget (app/testlage.py): inget inkommande mejl tas emot, som i
    # inkorgarnas varv (poller.sync_all_mailboxes).
    if testlage.ar_testkund_slug(tenant.get("slug")) and await testlage.ar_testlage(
        storage, tenant_id, slug=tenant.get("slug")
    ):
        return _utfall("testlage", tenant_id, thread_id)

    # Svarsbrevlådan är ingen av kundens inkorgar.
    mejl.mailbox_id = None
    reservid_for_svarsbrevladan(mejl)
    rad = await ingest_email(storage, tenant_id, mejl)
    if rad is None:
        return _utfall("dublett", tenant_id, thread_id)
    await storage.update_email(tenant_id, rad["id"], klass="lead", klass_kalla="regel")
    await storage.log_decision(
        tenant_id, email_id=rad["id"], event="klassning",
        detail={"klass": "lead", "kalla": "regel", "stodrad": "Svarsadressens kod pekar ut tråden."},
    )
    try:
        await processor._hantera_lead(
            storage, tenant_id, rad,
            {"klass": "lead", "prospect_id": trad.get("prospect_id"), "thread_id": thread_id},
        )
    except Exception:  # noqa: BLE001 — mejlet står hos kunden; hanteringen har sin egen sista utväg
        logger.exception("Svaret %s hos %s gick inte att hantera", rad["id"], tenant_id)
    vidare = await _skicka_vidare(storage, tenant_id, mejl, provider, trad=trad)
    return _utfall("svar", tenant_id, thread_id, vidare)


def reservid_for_svarsbrevladan(mejl: InboundEmail) -> None:
    """Ett mejl utan Message-ID får `imap-<uid>` av hämtningen, och kundens
    egen inkorg ger samma form. Med samma UID i båda föll svaret som dublett
    hos kunden (unikt per kund och id). Svarsbrevlådans reserv-id får därför
    ett eget prefix; ett riktigt Message-ID rörs inte (granskningen av P2
    2026-12-05, läst men inte provad)."""
    uid = str(mejl.imap_uid or "").strip()
    if uid and mejl.provider_message_id == f"imap-{uid}":
        mejl.provider_message_id = f"snajp-svar-{uid}"


async def _till_kunden(
    storage: Any, mejl: InboundEmail, tenant_id: str, avsandare_id: object, provider: Any
) -> dict[str, Any]:
    """Ett mejl till kundens Snajp-adress utan kod. Skickas vidare bara när
    avsändaren är en adress kunden har mejlat, och högst VIDARE_DYGNSTAK gånger
    per kund och dygn. Förut gick allt vidare: vem som helst kunde få Snajp att
    skicka godtycklig text till den vidare-adress kontot angett (orkestratörens
    beslut 2026-12-05, prov test_05 fall c). Ett nekat mejl sparas inte, skickas
    inte vidare och räknas i en händelse utan avsändare och innehåll."""
    if not fran_styrkt(mejl):
        # From-raden går att förfalska: utan mottagarserverns godkända DMARC
        # eller SPF för From-domänen går mejlet inte vidare (beslut 2026-12-06).
        await _handelse(
            storage, "Mejl till en kunds Snajp-adress skickades inte vidare: avsändaren gick inte att styrka "
            "(varken DMARC eller SPF godkänd för avsändarens domän).",
            tenant_id=tenant_id,
        )
        return _utfall("ej_styrkt", tenant_id)
    fran = str(mejl.from_email or "").strip().lower()
    if not fran or not await storage.kund_har_mejlat(tenant_id, fran):
        await _handelse(
            storage, "Mejl till en kunds Snajp-adress skickades inte vidare: avsändaren är ingen adress kunden har mejlat.",
            tenant_id=tenant_id,
        )
        return _utfall("okand_avsandare", tenant_id)
    midnatt = datetime.now(_STOCKHOLM).replace(hour=0, minute=0, second=0, microsecond=0)
    if await storage.vidarebefordringar_sedan(tenant_id, midnatt) >= VIDARE_DYGNSTAK:
        await _handelse(
            storage, f"Mejl till en kunds Snajp-adress skickades inte vidare: dygnets tak ({VIDARE_DYGNSTAK}) är nått.",
            tenant_id=tenant_id,
        )
        return _utfall("vidare_tak", tenant_id)
    till = await vidareadress(storage, tenant_id, avsandare_id=avsandare_id, med_inkorg=True)
    if not till:
        await _handelse(
            storage, "Mejl till en kunds Snajp-adress gick inte att lämna vidare: kunden har ingen adress för svar.",
            tenant_id=tenant_id,
        )
        return _utfall("ingen_vag", tenant_id)
    skickat = await _skicka_vidare(storage, tenant_id, mejl, provider, till=till)
    if skickat:
        try:
            await storage.log_platform_event(
                level="info", source=_KALLA_VIDARE, tenant_id=tenant_id,
                message="Ett mejl till kundens Snajp-adress skickades vidare till kunden.",
            )
        except Exception:  # noqa: BLE001
            logger.exception("Vidaresändningen gick inte att räkna")
    return _utfall("vidare" if skickat else "ingen_vag", tenant_id, None, skickat)


# -- Vidaresändningen -----------------------------------------------------------


async def vidareadress(
    storage: Any, tenant_id: str, *, avsandare_id: object = None, med_inkorg: bool = False
) -> str | None:
    """Adressen dit ett mottaget mejl skickas vidare: den utpekade avsändarens
    `vidare_till`, annars standardens, annars någon avsändares. Med
    `med_inkorg` duger också en aktiv inkorg (för mejl utan tråd)."""
    rader = await storage.list_avsandare(tenant_id)
    ordning = sorted(rader, key=lambda r: (str(r["id"]) != str(avsandare_id or ""), not r.get("standard")))
    for rad in ordning:
        if rad.get("vidare_till"):
            return str(rad["vidare_till"])
    if med_inkorg:
        inkorgar = await avsandarval.aktiva_inkorgar(storage, tenant_id)
        if inkorgar:
            return str(inkorgar[0]["address"]).strip().lower()
    return None


def bygg_kopia(mejl: InboundEmail, *, bolag: str | None = None) -> tuple[str, str]:
    """Ämne och text för kopian till kunden. Märkt som notiserna
    (notifications/kundnotis.py), så att en inkorg Snajp läser känner igen
    den (processor.ar_snajp_notis) och inte gör ett ärende eller ett nytt svar
    av den."""
    from ..notifications.kundnotis import AMNESMARKOR, AVSANDARRAD

    # Ämnet och namnet görs till en rad: ett vikt ämne bär CR/LF kvar, och en
    # kodad radbrytning kan bära in en egen rubrik (granskningen av P2
    # 2026-12-05, fynd 6). Vikningen sker före klippningen.
    fran = " ".join(str(mejl.from_name or "").split())
    amne = " ".join(str(mejl.subject or "").split())
    adress = " ".join(str(mejl.from_email or "").split())
    vem = f"{fran} <{adress}>" if fran else adress
    om = f" från {bolag}" if bolag else ""
    rader = [
        AVSANDARRAD["sv"],
        "",
        f"Ett svar{om} har kommit till er svarsadress hos Snajp. Det finns också i Snajp under Leads.",
        "Svara på det här mejlet så går svaret direkt till avsändaren. Bilagor följer inte med.",
        "",
        "A reply to one of your outreach emails. Reply to this email to answer the sender directly.",
        "",
        f"Från / From: {vem}",
        f"Ämne / Subject: {amne}",
        "",
        "-----",
        "",
        # Leadets svar citerar nästan alltid vårt mejl, foten med. Kopian går
        # till kunden: länken med leadets kod byts mot provlänken, så att ett
        # klick i kopian aldrig avregistrerar leadet (granskningen 2026-12-06, M1).
        med_provlank(str(mejl.body_text or ""), get_settings().publik_bas_url),
    ]
    return f"{AMNESMARKOR} Svar: {amne[:150]}".rstrip(), "\n".join(rader)


async def _skicka_vidare(
    storage: Any, tenant_id: str, mejl: InboundEmail, provider: Any, *,
    trad: dict | None = None, till: str | None = None,
) -> bool:
    """Skickar kopian. Aldrig från en spegel. Kastar aldrig."""
    try:
        if await storage.spegel_info():
            return False
        till = till or await vidareadress(storage, tenant_id)
        if not till:
            return False
        if provider is None:
            from ..leads.send_provider import get_send_provider

            provider = get_send_provider()
        amne, text = bygg_kopia(mejl, bolag=(trad or {}).get("company_name"))
        extra: dict[str, Any] = {}
        try:
            params = inspect.signature(provider.send).parameters
        except (TypeError, ValueError):
            params = {}
        har_kwargs = any(p.kind == inspect.Parameter.VAR_KEYWORD for p in params.values())
        if "reply_to" in params or har_kwargs:
            extra["reply_to"] = str(mejl.from_email)
        if "headers" in params or har_kwargs:
            from ..notifications.kundnotis import NOTISHEADER

            doman = avsandarval.svarsdoman() or avsandarval.avsandardoman() or "snajp.invalid"
            extra["headers"] = {
                "Auto-Submitted": "auto-generated", NOTISHEADER: "svar",
                # Märket ett autosvar på kopian bär i In-Reply-To (slingskyddet).
                "Message-ID": f"<{KOPIEMARKE}{uuid.uuid4().hex}@{doman}>",
            }
        await asyncio.wait_for(provider.send(to=till, subject=amne, body=text, **extra), timeout=_TIDSTAK_SEKUNDER)
        return True
    except Exception as fel:  # noqa: BLE001 — kopian får aldrig tappa svaret
        logger.warning("Kopian av ett mottaget svar gick inte att skicka (%s, kund %s).", type(fel).__name__, tenant_id)
        return False


# -- Okänt ----------------------------------------------------------------------


async def _handelse(storage: Any, meddelande: str, *, tenant_id: str | None = None) -> None:
    try:
        await storage.log_platform_event(level="warning", source=_KALLA, message=meddelande, tenant_id=tenant_id)
    except Exception:  # noqa: BLE001
        logger.exception("Svarsmottagningens händelse gick inte att logga")


async def _mejla_om_arende(storage: Any, nummer: str, arende_id: str) -> None:
    from ..crm import supportrapport
    from ..notifications.prioriterat_mejl import skicka_felrapport

    try:
        hjalp = await supportrapport._hjalpens_tenant(storage)
        if hjalp:
            await skicka_felrapport(nummer=nummer, arende_id=arende_id, tenant_id=hjalp)
    except Exception:  # noqa: BLE001 — mejlet får aldrig fälla ärendet
        logger.warning("Mejlet om ärende %s kunde inte skickas.", nummer, exc_info=True)


async def _okant(storage: Any) -> None:
    """Ett mejl som inte gick att knyta till någon kund. Ett plattformsärende
    per svensk kalenderdag: fler samma dag blir en intern händelse på det
    öppna. Ärendet bär aldrig mejlets ämne, text, avsändare eller kod. Går
    ärendet inte att skapa (hjälpens kund saknas) loggas en plattformshändelse.
    Kastar aldrig."""
    from ..crm import supportrapport

    dag = datetime.now(_STOCKHOLM).date().isoformat()
    gjorde = f"Svarsmottagningen tog emot mejl som inte gick att knyta till en kund ({dag})."
    try:
        hjalp = await supportrapport._hjalpens_tenant(storage)
        arbetsyta = await supportrapport._arbetsyta(storage, hjalp) if hjalp else None
        if not arbetsyta:
            await _handelse(storage, gjorde)
            return
        slug = get_settings().hjalp_tenant_slug
        for _ in range(3):
            oppet = await storage.hitta_oppet_plattformsarende(
                rapportor_user_id=SYSTEMRAPPORTOR, kund_workspace_id=arbetsyta, kund_tenant_slug=slug, gjorde=gjorde)
            if oppet is None:
                break
            andrat = await storage.andra_plattformsarende(
                oppet["id"], status=oppet["status"], kraver_status=(oppet["status"],),
                handelse={"typ": "svarsmottagning", "synlig_for_kund": False, "aktor": "system",
                          "meddelande": "Ännu ett mejl utan känd kod eller mottagare."})
            if andrat is not None:
                return
        else:
            await _handelse(storage, gjorde)
            return

        from ..api.schemas import PlattformsarendeRequest

        falt = PlattformsarendeRequest(
            rapportor_user_id=SYSTEMRAPPORTOR, rapportor_namn=SYSTEMRAPPORTOR_NAMN, kund_workspace_id=arbetsyta,
            kund_tenant_slug=slug, vy="plattform", roll="system", besok_av_admin=False, sida=_SIDA, gjorde=gjorde,
            hande=(
                "Ett mejl kom till svarsbrevlådan utan att mottagaradressen bar en känd svarskod eller en kunds "
                "Snajp-adress. Mejlet är inte sparat hos någon kund och står kvar som läst i brevlådan. "
                "Ämne, text, avsändare och kod står med flit inte här."
            ),
            vantade="Att varje svar bär en kod som pekar ut en tråd.",
        ).model_dump()
        arende = await storage.skapa_plattformsarende(falt, aktor="system", synlig_for_kund=False)
        uppgift = asyncio.create_task(omfang.bakgrund(_mejla_om_arende(storage, arende["nummer"], arende["id"])))
        _pagaende.add(uppgift)
        uppgift.add_done_callback(_pagaende.discard)
    except Exception as fel:  # noqa: BLE001 — ärendet får aldrig fälla mottagningen
        logger.warning("Ärendet om ett okänt svar kunde inte skapas (%s).", type(fel).__name__)
        await _handelse(storage, gjorde)


# -- Varvet mot brevlådan --------------------------------------------------------


async def hamta(storage: Any, *, provider: Any = None) -> dict[str, Any]:
    """Ett varv mot svarsbrevlådan. `{pa: False}` när mottagningen är av.
    Kastar aldrig: ett mejl som föll står kvar oläst och räknas i `fel`. Ett mejl
    som brevläsaren inte kan läsa alls (`olasbara`) märks läst och räknas, så att
    det inte stoppar resten (granskningen av P2 2026-12-05, fynd 4)."""
    if not avsandarval.mottagning_pa():
        return {"pa": False}
    s = get_settings()
    host, user, losen = s.snajp_svar_imap_host, s.snajp_svar_imap_user, s.snajp_svar_imap_password
    tillstand: dict[str, Any] = {}
    mejlen, error = await imap.fetch_new(host, user, losen, s.imap_folder, tillstand=tillstand)
    olasbara = [str(u) for u in tillstand.get("olasbara") or []]
    ut: dict[str, Any] = {
        "pa": True, "hamtade": len(mejlen), "svar": 0, "vidare": 0, "okanda": 0, "nekade": 0, "fel": 0,
        "olasbara": len(olasbara), "error": error, "raderade": 0, "gallrade": 0,
    }
    # Raderas direkt: ett svar som är sparat och vars kopia gått ut, och en
    # dublett (redan sparad). Allt annat står kvar som läst och gallras efter
    # GALLRING_DAGAR, också ett mejl som skickats vidare: det sparas aldrig, och
    # studsar kopian finns det kvar (andra rättningsrundan 2026-12-06).
    raderas: list[str] = []
    if olasbara:
        logger.warning("%d mejl i svarsbrevlådan gick inte att läsa och märks lästa.", len(olasbara))
    klara: list[str] = list(olasbara)
    for mejl in mejlen:
        try:
            utfall = await ta_emot(storage, mejl, provider=provider)
        except Exception:  # noqa: BLE001 — resten av mejlen ska tas emot
            logger.exception("Ett mejl i svarsbrevlådan gick inte att ta emot")
            ut["fel"] += 1
            continue
        if mejl.imap_uid:
            klara.append(mejl.imap_uid)
            if (utfall["slag"] == "svar" and utfall.get("vidare")) or utfall["slag"] == "dublett":
                raderas.append(mejl.imap_uid)
        if utfall["slag"] == "svar":
            ut["svar"] += 1
        elif utfall["slag"] == "vidare":
            ut["vidare"] += 1
        elif utfall["slag"] in ("okand_avsandare", "ej_styrkt", "vidare_tak", "slinga"):
            ut["nekade"] += 1
        elif utfall["slag"] == "okand":
            ut["okanda"] += 1
    markfel = await imap.mark_seen(host, user, losen, s.imap_folder, klara)
    ut["error"] = ut["error"] or markfel
    if error is None:
        raderfel = await imap.radera(host, user, losen, s.imap_folder, raderas)
        ut["raderade"] = 0 if raderfel else len(raderas)
        gallrfel = None
        # Gallringen väntar tills varvet hämtat varje oläst (aterstar): ett
        # varv tar högst MAX_MESSAGES_PER_SYNC. Gallringen själv tar bara lästa.
        if not tillstand.get("aterstar"):
            ut["gallrade"], gallrfel = await imap.gallra(host, user, losen, s.imap_folder, dagar=GALLRING_DAGAR)
        ut["error"] = ut["error"] or raderfel or gallrfel
    return ut
