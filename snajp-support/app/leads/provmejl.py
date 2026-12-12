"""Provmejl: ett leadsutkast eller skickat leadsmejl skickat till kunden själv.

## Varför

Sebbe 2026-10-09: "vi vill se hur utskicken ser ut", från kundens håll.
Granskningsvyn visar texten, men inte vad mottagaren får i sin mejlklient:
HTML-delen med signaturens logotyp, avsändarnamnet och svarsadressen. Ett
provmejl går genom samma rendering som det riktiga utskicket
(scheduler._process_due_item): samma text, samma `bygg_html`, samma
avsändaridentitet.

## Det här är INTE ett utskick

- Mottagaren är alltid en av kundens EGNA adresser (`tillatna_mottagare`):
  kopplade brevlådor, signaturens e-post, faktureringsmejlet och
  sändningsdomänens svarsadress. Annars hade knappen varit en väg förbi
  sändspärrarna (send_guard), sändfönstret och spärrlistan till en
  godtycklig adress.
- Ingenting skrivs: köpostens status, meddelandets sent_at, prospektets
  status och kundens Skickat-kopia rörs inte. Utkastet kan godkännas
  efteråt som om provet aldrig skickats.
- Mejlet bär `Auto-Submitted: auto-generated`. Kundens brevlåda är ofta
  synkad till Snajps inkorg, och utan headern hade provet blivit ett ärende
  som supportagenten svarar på (klassning.py: automatutskick är aldrig ett
  ärende).

Saknar utkastet den lagstadgade foten (kundregistret saknar org.nr eller
adress) skickas provet ändå, men svaret säger det: det riktiga utskicket
stoppas av send_guard regel 1 tills uppgifterna finns.
"""

from __future__ import annotations

import inspect
import logging

from ..storage.base import Storage
from .send_provider import SendProvider
from .signatur import HALSNING, bygg_html, med_aktuell_signatur
from .signatur import normalisera as normalisera_signatur
from .utskicksfot import har_fot

logger = logging.getLogger(__name__)

#: Headrarna som skiljer ett provmejl från ett utskick hos mottagaren.
PROVHEADRAR = {"Auto-Submitted": "auto-generated", "X-Snajp-Provmejl": "1"}


class ProvmejlFel(Exception):
    """Ett provmejl som inte gick att skicka: HTTP-status och kundens text."""

    def __init__(self, status: int, text: str) -> None:
        super().__init__(text)
        self.status = status
        self.text = text


def _adress(varde: object) -> str:
    text = str(varde or "").strip().casefold()
    return text if "@" in text and " " not in text else ""


async def tillatna_mottagare(storage: Storage, tenant_id: str) -> list[str]:
    """Kundens egna adresser, i ordningen knappen föreslår dem."""
    adresser: list[str] = []

    def lagg_till(varde: object) -> None:
        adress = _adress(varde)
        if adress and adress not in adresser:
            adresser.append(adress)

    try:
        sig = (await storage.get_agent_settings(tenant_id, agent_type="leads")).get("signatur") or {}
        if isinstance(sig, dict):
            lagg_till(sig.get("epost"))
    except Exception:  # noqa: BLE001 — en adresskälla som faller ska inte fälla de andra
        logger.exception("Signaturen kunde inte läsas för provmejl (%s)", tenant_id)
    try:
        for m in await storage.list_mailboxes(tenant_id):
            if m.get("provider") != "mock":
                lagg_till(m.get("address"))
    except Exception:  # noqa: BLE001
        logger.exception("Brevlådorna kunde inte läsas för provmejl (%s)", tenant_id)
    try:
        lagg_till(((await storage.get_customer_details(tenant_id)) or {}).get("faktureringsmejl"))
    except Exception:  # noqa: BLE001
        logger.exception("Kundregistret kunde inte läsas för provmejl (%s)", tenant_id)
    try:
        from ..sending_domains import get_config

        lagg_till(((await get_config(storage, tenant_id)) or {}).get("reply_to"))
    except Exception:  # noqa: BLE001
        logger.exception("Sändningsdomänen kunde inte läsas för provmejl (%s)", tenant_id)
    return adresser


async def _meddelande(
    storage: Storage, tenant_id: str, *, queue_item_id: str | None, message_id: str | None
) -> tuple[dict, dict | None]:
    """(meddelandet, tråden) för ett utkast i kön eller ett skickat mejl."""
    if queue_item_id:
        item = await storage.get_send_queue_item(tenant_id, queue_item_id)
        if item is None:
            raise ProvmejlFel(404, "Utkastet finns inte.")
        thread = await storage.get_outreach_thread(tenant_id, item["thread_id"])
        message = await storage.get_pending_outreach_message(tenant_id, item["thread_id"]) if thread else None
        if not message:
            raise ProvmejlFel(404, "Utkastet har ingen text längre.")
        return message, thread
    for rad in await storage.list_skickade(tenant_id, limit=500):
        if str(rad.get("id")) == str(message_id):
            thread = await storage.get_outreach_thread(tenant_id, rad["thread_id"])
            return rad, thread
    raise ProvmejlFel(404, "Mejlet finns inte.")


async def skicka_provmejl(
    storage: Storage,
    tenant_id: str,
    provider: SendProvider,
    *,
    till: str,
    queue_item_id: str | None = None,
    message_id: str | None = None,
) -> dict:
    """Skickar provet. Returnerar {till, saknar_fot}; kastar ProvmejlFel."""
    # Testläget (app/testlage.py): provmejlet går till en adress kunden själv
    # anger (signaturens e-post bland annat), och den kan vara någon annans.
    # I testläge skickas därför inte heller det.
    from .. import testlage

    try:
        i_testlage = await testlage.ar_testlage(storage, tenant_id)
    except Exception as fel:  # noqa: BLE001 — läget går inte att avgöra: inget skickas, och inget 500
        raise ProvmejlFel(503, "Provmejlet gick inte att skicka just nu. Försök igen om en stund.") from fel
    if i_testlage:
        raise ProvmejlFel(403, testlage.detalj())
    if bool(queue_item_id) == bool(message_id):
        raise ProvmejlFel(422, "Ange antingen ett utkast eller ett skickat mejl.")
    adress = _adress(till)
    if not adress or adress not in await tillatna_mottagare(storage, tenant_id):
        raise ProvmejlFel(
            403,
            "Provmejl går bara till era egna adresser: en kopplad brevlåda, signaturens "
            "e-post eller faktureringsmejlet.",
        )
    if not getattr(provider, "levererar", False):
        raise ProvmejlFel(503, "Utskick är inte påslagna i den här miljön, så provmejlet kan inte levereras.")

    message, thread = await _meddelande(
        storage, tenant_id, queue_item_id=queue_item_id, message_id=message_id
    )
    body = message.get("body") or ""
    from .signatur import for_trad_id

    sig = await for_trad_id(
        storage, tenant_id, (thread or {}).get("id"),
        await storage.get_agent_settings(tenant_id, agent_type="leads"), trad=thread or {},
    )
    if sig and not message.get("sent_at"):
        # Ett utkast köat före signaturen får den vid godkännandet, och en
        # föråldrad signatur byts mot den aktuella
        # (scheduler._fot_vid_godkannande); provet visar texten så som den då
        # skickas. Ett redan skickat mejl visas som det gick ut.
        sprak = "en" if (thread or {}).get("language_state") == "en_confirmed" else "sv"
        body = med_aktuell_signatur(body, sig, halsning=HALSNING[sprak])

    saknar_fot = not har_fot(body)
    # Provet går till kundens egen adress men bär leadets fot. Länken med
    # leadets kod byts mot provlänken (granskningen 2026-12-06, M1): annars
    # hade ett klick i kundens prov avregistrerat leadet. Ingen sändare lägger
    # List-Unsubscribe på provet (bara utskicket till leadet bär det).
    from ..config import get_settings
    from .utskicksfot import med_provlank

    body = med_provlank(body, get_settings().publik_bas_url)

    from .scheduler import AvsandareSaknas, _avsandaridentitet

    # Avsändaren först: går den genom kundens inkorg (Buddy 2026-12-08) skickas
    # provet därifrån, som utskicket (inkorg_sandning.sandare_for).
    try:
        identitet = await _avsandaridentitet(storage, tenant_id, None)
    except AvsandareSaknas as fel:
        raise ProvmejlFel(409, str(fel)) from fel
    inkorg_id = identitet.pop("inkorg_id", None)
    if inkorg_id:
        from .inkorg_sandning import sandare_for

        try:
            provider = await sandare_for(storage, tenant_id, inkorg_id, provider)
        except RuntimeError as fel:
            raise ProvmejlFel(409, "Inkorgen ni skickar från går inte att nå just nu. Koppla om den under Inställningar › Mejl.") from fel

    params = inspect.signature(provider.send).parameters
    har_kwargs = any(p.kind == inspect.Parameter.VAR_KEYWORD for p in params.values())
    extra: dict = {}

    # Samma regel som utskicket (scheduler._process_due_item): varje mejl bär
    # HTML-delen med signaturen och logotypen, också trådens första
    # (Anton 2026-11-23).
    if "html" in params or har_kwargs:
        extra["html"] = bygg_html(body, sig)
    # Provet går från kundens avsändare, som utskicket (P2): mottagaren ska se
    # det prospektet ser. Utan avsändare skickas inget prov, och aldrig från
    # plattformens adress. Provet bär aldrig trådens svarskod: kundens svar på
    # sitt eget prov hade annars tagits emot som prospektets svar i tråden
    # (granskningen av P2 2026-12-05, fynd 5). Utan tråd får svarsadressen
    # ingen kod, och ett svar på provet går till vidare-adressen eller inkorgen.
    if not ("from_email" in params or har_kwargs):
        # Samma regel som utskicket (scheduler._process_due_item, INV-AVS-001):
        # en sändare som inte tar avsändaren hade skickat provet från
        # plattformens adress (granskningen av P2 2026-12-05).
        logger.error("Sändaren tar ingen avsändare: provmejlet skickas inte (%s)", tenant_id)
        raise ProvmejlFel(503, "Utskick är inte rätt inställda i den här miljön, så provmejlet kan inte skickas.")
    extra.update({k: v for k, v in identitet.items() if k in params or har_kwargs})
    if "headers" in params or har_kwargs:
        extra["headers"] = dict(PROVHEADRAR)

    try:
        await provider.send(to=adress, subject=message.get("subject") or "", body=body, **extra)
    except Exception as error:  # noqa: BLE001 — loggas, kunden får en fast mening
        logger.exception("Provmejl misslyckades för %s", tenant_id)
        # Leverantörens råa svar (Resends JSON) hör hemma i loggen ovan, inte i
        # kundens ruta.
        raise ProvmejlFel(
            502, "Provmejlet kunde inte skickas just nu. Försök igen om en stund."
        ) from error
    logger.info("Provmejl skickat för %s (%s)", tenant_id, "utkast" if queue_item_id else "skickat mejl")
    return {"till": adress, "saknar_fot": saknar_fot}


#: Brödtexten i signaturens testmejl (Inställningar › Mejl › Signatur).
_SIGNATURPROV = {
    "sv": (
        "Testmejl: din signatur",
        "Hej!\n\nDet här är ett testmejl från Snajp. Det går från er avsändaradress, "
        "så att du ser signaturen precis som mottagaren av ett utskick ser den.\n\n"
        "Inget lead har fått det här mejlet.",
    ),
    "en": (
        "Test email: your signature",
        "Hi!\n\nThis is a test email from Snajp. It is sent from your sender address, "
        "so that you see the signature exactly as the recipient of an outreach email sees it.\n\n"
        "No lead has received this email.",
    ),
}


async def skicka_signaturprov(
    storage: Storage,
    tenant_id: str,
    provider: SendProvider,
    *,
    till: str,
    signatur: dict | None,
    sprak: str = "sv",
) -> dict:
    """Skickar ett testmejl med `signatur` (osparad går bra) till användarens
    egen adress, från kundens avsändare, så som ett utskick går. Rör inget
    lead, ingen kö och inget Skickat. Returnerar {till, avsandare}."""
    from .. import testlage

    try:
        i_testlage = await testlage.ar_testlage(storage, tenant_id)
    except Exception as fel:  # noqa: BLE001 — läget går inte att avgöra: inget skickas
        raise ProvmejlFel(503, "Testmejlet gick inte att skicka just nu. Försök igen om en stund.") from fel
    if i_testlage:
        raise ProvmejlFel(403, testlage.detalj())
    adress = _adress(till)
    if not adress:
        raise ProvmejlFel(422, "Din adress gick inte att läsa. Logga in igen och försök på nytt.")
    if not getattr(provider, "levererar", False):
        raise ProvmejlFel(503, "Utskick är inte påslagna i den här miljön, så testmejlet kan inte levereras.")
    sig = normalisera_signatur(signatur)
    if not sig:
        raise ProvmejlFel(422, "Signaturen är tom eller avstängd. Skriv något i den först.")

    sprak = "en" if sprak == "en" else "sv"
    amne, brodtext = _SIGNATURPROV[sprak]
    from .signatur import med_signatur

    body = med_signatur(f"{brodtext}\n\n{HALSNING[sprak]}", sig, halsning=HALSNING[sprak])
    # Foten som i ett utskick, med provlänken (Anton 2026-12-11: testmejlet
    # saknade den, och kunden kunde inte se vad mottagaren får). Utan underlag
    # i kundregistret går testmejlet utan fot, som ett utkast då gör.
    from ..agent.leads_tools import provfot

    try:
        fot = await provfot(storage, tenant_id, sprak=sprak)
    except Exception:  # noqa: BLE001 — foten får aldrig fälla testmejlet
        logger.exception("Provfoten gick inte att bygga för %s", tenant_id)
        fot = ""
    if fot:
        body = f"{body.rstrip()}\n\n{fot}"

    from .scheduler import AvsandareSaknas, _avsandaridentitet

    try:
        identitet = await _avsandaridentitet(storage, tenant_id, None)
    except AvsandareSaknas as fel:
        raise ProvmejlFel(409, str(fel)) from fel
    inkorg_id = identitet.pop("inkorg_id", None)
    if inkorg_id:
        from .inkorg_sandning import sandare_for

        try:
            provider = await sandare_for(storage, tenant_id, inkorg_id, provider)
        except RuntimeError as fel:
            raise ProvmejlFel(409, "Inkorgen ni skickar från går inte att nå just nu. Koppla om den under Inställningar › Mejl.") from fel

    params = inspect.signature(provider.send).parameters
    har_kwargs = any(p.kind == inspect.Parameter.VAR_KEYWORD for p in params.values())
    if not ("from_email" in params or har_kwargs):
        logger.error("Sändaren tar ingen avsändare: signaturens testmejl skickas inte (%s)", tenant_id)
        raise ProvmejlFel(503, "Utskick är inte rätt inställda i den här miljön, så testmejlet kan inte skickas.")
    extra: dict = {}
    if "html" in params or har_kwargs:
        extra["html"] = bygg_html(body, sig)
    extra.update({k: v for k, v in identitet.items() if k in params or har_kwargs})
    if "headers" in params or har_kwargs:
        extra["headers"] = dict(PROVHEADRAR)
    try:
        await provider.send(to=adress, subject=amne, body=body, **extra)
    except Exception as error:  # noqa: BLE001 — loggas, kunden får en fast mening
        logger.exception("Signaturens testmejl misslyckades för %s", tenant_id)
        raise ProvmejlFel(502, "Testmejlet kunde inte skickas just nu. Försök igen om en stund.") from error
    logger.info("Signaturens testmejl skickat för %s", tenant_id)
    return {"till": adress, "avsandare": identitet.get("from_email")}
