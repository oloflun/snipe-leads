"""Processorn: triage → klassificering → ärende → utkast/autosvar/eskalering.

Säkerhetsordning (hårdast först):
1. Triagen säger eskalera (pengar/juridik/GDPR/argt) → alltid människa.
2. Ingen KB-träff → grundningsregeln tvingar eskalering.
3. Fackets regel är 'escalate' → människa.
4. Fackets regel är 'auto' OCH konfidens ≥ tröskeln OCH sentiment ej negativt
   → autosvar (skickas/simuleras + loggas).
5. Annars → utkast som väntar på mänskligt godkännande (default).

Varje steg loggas i ss_decision_log med motivering.
"""

import logging
import re
from collections.abc import Mapping
from datetime import datetime, timezone
from typing import Any

from ..avtalsgrind import avtal_saknas
from ..budget import SupportBudgetExceededError, kontrollera_support_budget
from ..config import CATEGORY_LABELS, get_settings
from ..leads.untrusted_content import wrap_untrusted_content
from ..simulation.sim_agent import article_in_category
from ..simulation.sim_triage import classify
from ..storage.base import Storage
from .flaggor import ar_offertforfragan, ar_utbildningsintresse
from .klassning import jev_lage, klassa

logger = logging.getLogger("snajp-support.processor")

#: Hälsning och avslutning per svarsspråk (planen 2026-12-04, del D). Svaret
#: följer kundens språk som i chatten, med kundens val "alltid svenska" först
#: (_svarsprak nedan). Allt utom engelska får svenska.
_HALSNING = {"sv": "Hej{name}!\n\n", "en": "Hi{name},\n\n"}
_AVSLUTNING = {"sv": "Vänliga hälsningar,", "en": "Kind regards,"}
_SIGNATURE = "\n\n{avslutning}\n{avsandare}"

#: Hälsningar modellen kan ha skrivit själv, på båda språken. De tas bort så
#: att svaret får exakt en hälsning, kodens.
_HALSNINGSRAD = re.compile(r"^(hej|hejsan|hi|hello|dear)\b", re.IGNORECASE)

#: Avslutningar modellen kan ha skrivit själv, på båda språken.
_AVSLUTNINGAR = frozenset({
    "vänliga hälsningar,", "med vänliga hälsningar,", "vänlig hälsning,", "med vänlig hälsning,",
    "kind regards,", "best regards,", "regards,", "best wishes,", "sincerely,", "yours sincerely,",
})


def _sprakkod(sprak: str | None) -> str:
    return "en" if sprak == "en" else "sv"

#: Signaturen när tenanten saknar bolagsnamn — beteendet före per-tenant-
#: signaturen (2026-09-21), och det testsviten mot MemoryStorage utan
#: tenantrad förväntar sig.
_STANDARD_AVSANDARE = "Snajp Support"

#: AI-upplysningen på autosvar (INV-AI-001, AI-förordningen art. 50.1). Kod,
#: inte modell: en upplysning som hänger på promptens goda vilja är ingen.
#: Bara mejl som går ut UTAN mänsklig granskning får den; ett godkänt utkast
#: är människans svar. Den svenska raden ger kunden just de ord som
#: support_regler.ber_om_manniska känner igen; därför tvättas raden bort ur
#: ett inkommande svar som citerar den (_utan_upplysning) innan regexen körs.
AI_UPPLYSNING = {
    "sv": (
        "Det här svaret är skrivet av en AI-assistent. Vill du hellre ha svar "
        "från en människa? Svara på mejlet och skriv att du vill prata med en "
        "medarbetare, så tar en av oss över."
    ),
    "en": (
        "This reply was written by an AI assistant. Would you rather hear from "
        "a person? Reply to this email and ask for a member of our team, and "
        "one of us will take over."
    ),
}


def med_ai_upplysning(content: str, sprak: str | None = "sv") -> str:
    """Lägg AI-upplysningen sist, efter signaturen, utan att röra den.
    Bär texten redan en upplysning (på något språk) läggs ingen till."""
    if any(rad in content for rad in AI_UPPLYSNING.values()):
        return content
    rad = AI_UPPLYSNING["en" if sprak == "en" else "sv"]
    return f"{content.rstrip()}\n\n{rad}"


def _utan_upplysning(text: str) -> str:
    """Kundens text utan citerade AI-upplysningar. Citattecken och
    radbrytningar från kundens mejlklient tas bort först, så att en
    ombruten och "> "-citerad rad också känns igen."""
    platt = " ".join(re.sub(r"(?m)^[ \t>]+", "", text or "").split())
    for rad in AI_UPPLYSNING.values():
        platt = platt.replace(rad, " ")
    return platt


def _wrap_reply(
    body: str, recipient_name: str | None, avsandare: str = _STANDARD_AVSANDARE, sprak: str | None = "sv"
) -> str:
    """Lägg på exakt en hälsning och en signatur från AVSÄNDARENS företag.

    Signaturen bär tenantens bolagsnamn, inte "Snajp Support": svaret går ut i
    kundens namn från kundens supportadress, och en mottagare som får "Vänliga
    hälsningar, Snajp Support" från sin cykelbutik undrar med rätta vem Snajp
    är. Powered by Snajp hör hemma i widgeten, inte i mejlsignaturen.

    `sprak` väljer hälsningen och avslutningen ("en" eller svenska).
    """
    sprak = _sprakkod(sprak)
    lines = body.strip().splitlines()
    if lines and _HALSNINGSRAD.match(lines[0].strip()):
        lines.pop(0)
        while lines and not lines[0].strip():
            lines.pop(0)
    while lines and not lines[-1].strip():
        lines.pop()
    if len(lines) >= 2 and lines[-2].strip().casefold() in _AVSLUTNINGAR and lines[
        -1
    ].strip().casefold() in {"snajp support", "snajp-support", avsandare.casefold()}:
        lines = lines[:-2]
        while lines and not lines[-1].strip():
            lines.pop()
    clean_body = "\n".join(lines).strip()
    return (
        _HALSNING[sprak].format(name=_first_name(recipient_name))
        + clean_body
        + _SIGNATURE.format(avslutning=_AVSLUTNING[sprak], avsandare=avsandare)
    ).strip()


async def _foretagsprofil(storage: Storage, tenant_id: str, tenant: dict[str, Any]) -> str:
    """Avsändarprofilen till utkastprompten: tenantens bolagsuppgifter plus
    affärskontexten.

    Bolagsuppgifterna (namn, orgnr, adress — kundregistret, migration 053/073)
    är strukturerad data vi själva förvaltar och skrivs som rader. Affärs-
    kontexten är KUNDSKRIVEN text (samma dokument som chattagenten läser) och
    wrappas som opålitligt innehåll — den bär ofta hemsida, erbjudande och
    tonalitet, vilket är precis vad ett offertsvar behöver, men den får inte
    kunna omdefiniera reglerna i prompten (INV-SEC-003).
    """
    rader: list[str] = []
    namn = str(tenant.get("company_name") or tenant.get("name") or "").strip()
    if namn:
        rader.append(f"Företagsnamn: {namn}")
    for etikett, falt in (
        ("Organisationsnummer", "orgnr"),
        ("Postadress", "postal_address"),
        ("Kontaktmejl", "contact_email"),
        ("Integritetspolicy", "policy_url"),
    ):
        varde = str(tenant.get(falt) or "").strip()
        if varde:
            rader.append(f"{etikett}: {varde}")

    profil = "\n".join(rader)
    try:
        doc = await storage.get_latest_context_doc(tenant_id, kind="product_marketing")
    except Exception:  # noqa: BLE001 — profilen är en förbättring, utkastet är jobbet
        doc = None
    kontext = ((doc or {}).get("content") or "").strip()
    if kontext:
        profil += ("\n\n" if profil else "") + (
            "Affärskontext (kundens egen beskrivning av verksamheten — hemsida, "
            "erbjudande, målgrupp):\n"
            + wrap_untrusted_content(kontext[:2500], source="tenant:product_marketing")
        )
    return profil

#: De fasta texterna vid eskalering och utan träff, per svarsspråk.
_ESKALERINGSTEXT = {
    "sv": (
        "Tack för ditt meddelande. Jag förstår att det här är viktigt, och den här typen "
        "av ärende hanteras alltid av en av våra medarbetare. Ärendet har fått hög "
        "prioritet och all information är vidarebefordrad — du får svar från vår "
        "kundtjänst så snart som möjligt."
    ),
    "en": (
        "Thank you for your message. I understand that this is important, and this kind "
        "of matter is always handled by one of our staff. Your case has been given high "
        "priority and all the information has been passed on — you will hear from our "
        "customer service as soon as possible."
    ),
}
_UTAN_TRAFF_TEXT = {
    "sv": (
        "Tack för att du hör av dig. Jag hittar inget säkert svar på din fråga i vår "
        "kunskapsbas och gissar aldrig — därför tar en kollega över ärendet och "
        "återkommer till dig så snart som möjligt."
    ),
    "en": (
        "Thank you for getting in touch. I can't find a reliable answer to your question "
        "and I never guess — so a colleague will take over your case and get back to you "
        "as soon as possible."
    ),
}

_BILDNOTERINGAR = {
    "sv": {
        "teknisk_support": "Jag har tittat på din bifogade skärmdump och tagit med felet i bedömningen. ",
        "retur_reklamation": "Jag har tittat på din bifogade bild av varan/förpackningen. ",
        "default": "Jag har tittat på din bifogade bild och tagit med den i bedömningen. ",
    },
    "en": {
        "teknisk_support": "I have looked at the screenshot you attached and taken the error into account. ",
        "retur_reklamation": "I have looked at the picture you attached of the item/packaging. ",
        "default": "I have looked at the picture you attached and taken it into account. ",
    },
}

#: Simuleringens utkasttext (ingen modell): inledning och avslutning runt
#: artikeln, per svarsspråk. Artikeln själv står som den står i kunskapsbasen.
_SIMULERAT_UTKAST = {
    "sv": ("Tack för att du hör av dig. ", "Så här fungerar det hos oss:", "Hör gärna av dig om något är oklart!"),
    "en": ("Thank you for getting in touch. ", "Here is how it works:", "Just let us know if anything is unclear!"),
}


async def _svarsprak(storage: Storage, tenant_id: str, email: dict[str, Any]) -> str:
    """Svarsspråket för mejlet, med chattens regel (planen 2026-12-04, del D).

    Samma funktioner som chatten: kundens sparade val (support_regler.normalisera,
    "alltid svenska" går före allt), och `signal_med_ordkontroll` på ämne och
    text, där bara tydlig engelska slår om från svenska. Mejlvägen har ingen
    triage före utkastet, så signalen är ordkontrollen ensam. Citerade
    AI-upplysningar tvättas bort först: vår egen rad i kundens svar säger
    ingenting om kundens språk. Svenska i varje tveksamhet, och om
    inställningarna inte går att läsa."""
    from ..agent import support_regler

    try:
        installningar = support_regler.normalisera(
            await storage.get_agent_settings(tenant_id, agent_type="support")
        )
    except Exception:  # noqa: BLE001 — svenska hellre än ett fel i hela flödet
        return "sv"
    text = f"{email.get('subject') or ''}\n{_utan_upplysning(email.get('body_text') or '')}"
    return support_regler.svarsprak(installningar, support_regler.signal_med_ordkontroll(None, text))


def _first_name(name: str | None) -> str:
    return " " + name.strip().split()[0] if name else ""


def _sim_confidence(category: str, articles: list[dict[str, Any]]) -> float:
    if category == "ovrigt":
        return 0.4
    return 0.9 if articles else 0.55


#: En fråga i mejlets brödtext: en mening som slutar på "?", eller en
#: numrerad/punktad rad. Korta fragment ("ok?") är inte sökbara frågor.
_FRAGA = re.compile(r"[^.!?\n]*\?")
_LISTRAD = re.compile(r"(?m)^\s*(?:\d{1,2}[.)]|[-•*])\s+(.+)$")


#: Högst så många artiklar i mejlets underlag. 7 sedan 2026-10-06 (chattens
#: dåvarande tak 5 plus två). Eget värde sedan chattens tak höjdes till 8
#: 2026-12-03: mejlflödet ändrades inte då.
KB_TAK_MEJL = 7


def _fragor_i(text: str, tak: int = 5) -> list[str]:
    """Mejlets frågor, var för sig, i den ordning de står."""
    kandidater = [m.group(1) for m in _LISTRAD.finditer(text or "")]
    kandidater += [m.group(0) for m in _FRAGA.finditer(text or "")]
    ut: list[str] = []
    for k in kandidater:
        k = " ".join(k.split()).strip(" -•*")
        if len(k) >= 12 and k.casefold() not in {u.casefold() for u in ut}:
            ut.append(k)
    return ut[:tak]


def _nyckel(artikel: dict[str, Any]) -> str:
    return str(artikel.get("id") or artikel.get("title") or "")


async def _bred_sokning(
    storage: Storage, tenant_id: str, artiklar: list[dict[str, Any]], fragor: list[str]
) -> list[dict[str, Any]]:
    """`artiklar` plus de bästa NYA träffarna för varje fråga, i frågornas
    ordning: högst två per fråga och högst KB_TAK_MEJL totalt. Varje fråga får
    alltså sin egen plats i underlaget — förut fyllde hela mejlet och
    ämnesraden platserna innan frågorna ens söktes (dev-testet 2026-10-06:
    Gmail-frågan kom aldrig fram). Fulltext utan embedding: varje embedding
    är ett API-anrop, och sökningen på hela mejlet har redan den semantiska
    vägen."""
    from ..agent.support_agent import _rattvis_ihopslagning

    per_fraga: list[list[dict[str, Any]]] = []
    for fraga in fragor:
        fraga = (fraga or "").strip()
        if not fraga:
            continue
        try:
            per_fraga.append(await storage.search_kb(tenant_id, fraga, embedding=None))
        except Exception:  # noqa: BLE001 — en extra sökning får aldrig fälla mejlet
            logger.exception("Bredare KB-sökning misslyckades (tenant %s).", tenant_id)

    # Samma ordning som chattens delfrågor (support_agent._rattvis_ihopslagning).
    return _rattvis_ihopslagning(artiklar, per_fraga, KB_TAK_MEJL)


async def _faktakontroll(
    storage: Storage,
    tenant_id: str,
    utkast: str,
    *,
    articles: list[dict[str, Any]],
    email: dict[str, Any],
    profil: str,
    avsandare: str,
):
    """support_faktagrind på mejlutkastet, på kundens valda nivå. Underlaget
    är kunskapsbasens träffar, kundens eget mejl och avsändarprofilen
    (bolagsuppgifterna hör hemma i ett kostnadsförslag)."""
    from ..agent import support_faktagrind, support_regler

    try:
        niva = support_regler.normalisera(
            await storage.get_agent_settings(tenant_id, agent_type="support")
        )["faktakontroll"]
    except Exception:  # noqa: BLE001 — standardnivån hellre än ingen kontroll
        niva = "forsiktig"
    # Namngivna källor (INV-GROUND-002): kundens eget mejl får bära ett eko,
    # aldrig ett pris, en procentsats, en frist eller en webbadress.
    # Mejlvägen DÖMER bara (kontrollera), den bygger inte om utkastet som
    # chatten gör i citatläget (support_faktagrind.grinda). På nivån ordagrant
    # fälls därför varje utkast som inte redan är rena citat och går till
    # granskning. Det är valt: ett mejl har hälsning och signatur runt sig
    # och en språkkorrektur efter sig, och ett byggt mejl är en egen uppgift.
    kallor = support_faktagrind.kb_kallor(articles) + [
        support_faktagrind.kundtext(email.get("subject")),
        support_faktagrind.kundtext(email.get("body_text")),
        support_faktagrind.Kalla("PROFIL", profil or "", "profil"),
    ]
    return support_faktagrind.kontrollera(
        utkast, niva=niva, kallor=kallor, tenant_namn=avsandare
    )


async def _triage_email(
    storage: Storage,
    tenant_id: str,
    email: dict[str, Any],
    image_urls: list[str],
    foretagsprofil: str = "",
    foretagsnamn: str = "",
    *,
    sprak: str = "sv",
) -> tuple[dict[str, Any], list[dict[str, Any]]]:
    """Returnerar (triage-resultat med confidence/reasoning/draft_body, KB-träffar).

    `sprak` är svarsspråket (_svarsprak). Utkastet skrivs på det, och ett
    engelskt mejl söks i kunskapsbasen med en svensk sökfråga, som i chatten."""
    settings = get_settings()
    sprak = _sprakkod(sprak)
    query = f"{email['subject']} {email['body_text']}".strip()

    if settings.is_simulation():
        triage = classify(email["subject"], email["body_text"])
        articles = await storage.search_kb(tenant_id, query)
        triage["confidence"] = _sim_confidence(triage["category"], articles)
        triage["reasoning"] = (
            f"Nyckelordsmatchning gav facket {CATEGORY_LABELS[triage['category']]} "
            f"(sentiment {triage['sentiment']} via tonhetsheuristik, "
            f"{len(articles)} träffar i kunskapsbasen"
            + (", bild bifogad" if image_urls else "")
            + "). Simuleringsläge — deterministisk regelpipeline."
        )
        vision_note = ""
        if image_urls:
            noteringar = _BILDNOTERINGAR[sprak]
            vision_note = noteringar.get(triage["category"], noteringar["default"])
        # Samma krav som i chatten: underlaget måste höra till ärendets fack.
        # Nyckelordssökningen rankar gärna en allmän artikel högst bara för att
        # den delar många ord, och då blir utkastet ett svar på en annan fråga
        # än den kunden ställde.
        grounded = article_in_category(articles, triage["category"])
        if grounded is not None and not triage["escalate"]:
            inledning, overgang, avslut = _SIMULERAT_UTKAST[sprak]
            triage["draft_body"] = (
                f"{inledning}{vision_note}{overgang}\n\n{grounded['content']}\n\n{avslut}"
            )
        else:
            triage["draft_body"] = None
        triage["model"] = "simulation"
        # Träffar i fel fack är inget underlag. Att returnera dem hade fått
        # grundningsgrinden nedan att tro att ärendet var täckt.
        return triage, ([] if grounded is None else articles)

    # Riktigt läge: embeddings + Gemini-vision (bilderna skickas med, se agent/vision.py).
    from ..agent.embeddings import embed_text
    from ..agent.triage import triage_email_llm

    # Kunskapsbasen är svensk (planen 2026-12-04, del D steg 5). Ett mejl som
    # ska få ett engelskt svar söks med en svensk sökfråga i stället för
    # mejlets egna ord, och dess frågor med svenska delfrågor: samma steg som
    # chatten (support_agent, sokfraga_sv). Ett extra litet anrop, bara för
    # de mejlen. Ger det inget söks mejlets egna ord som förut.
    fragor = [*_fragor_i(email["body_text"]), email.get("subject") or ""]
    if sprak != "sv":
        from ..agent.triage import svenska_sokfragor

        svenska = await svenska_sokfragor(subject=email.get("subject") or "", body=email["body_text"] or "")
        if svenska["sokfraga_sv"]:
            query = svenska["sokfraga_sv"]
            fragor = [*svenska["delfragor"], svenska["sokfraga_sv"]]

    embedding = await embed_text(query)
    articles = await storage.search_kb(tenant_id, query, embedding=embedding)
    # Bredare sökning (2026-10-06, samma princip som chatten): i ett mejl med
    # flera frågor dränks varje frågas ord av de andras, och sökningen gav tre
    # träffar för hela mejlet. Dev-testet: "Hur kopplar vi in vår Gmail?"
    # stod som fråga 2 av 3 och artikeln om arbetsytan kom aldrig med.
    # Ämnesraden och varje fråga söks för sig, med fulltext — inga LLM-anrop.
    articles = await _bred_sokning(
        # Frågorna FÖRE ämnesraden: de bär det kunden faktiskt frågar om.
        storage, tenant_id, articles, fragor
    )
    from ..agentcore.instruktioner import las_agent_mall

    grundprompt_mall = await las_agent_mall(storage, "support") or None
    from ..leads.onskemal import load as load_onskemal

    onskemal = await load_onskemal(storage, tenant_id, "support")
    from ..agent import support_regler

    try:
        installningar = support_regler.normalisera(
            await storage.get_agent_settings(tenant_id, agent_type="support")
        )
    except Exception:  # noqa: BLE001 — standardinställningarna hellre än inget utkast
        installningar = support_regler.STANDARD

    async def _skriv(underlag: list[dict[str, Any]]) -> dict[str, Any]:
        return await triage_email_llm(
            sender=email["from_email"],
            subject=email["subject"],
            body=email["body_text"],
            kb_articles=underlag,
            image_urls=image_urls,
            foretagsprofil=foretagsprofil,
            foretagsnamn=foretagsnamn,
            grundprompt_mall=grundprompt_mall,
            onskemal=onskemal,
            sprak=sprak,
            installningar=installningar,
        )

    result = await _skriv(articles)
    # "Researcha om så måste": frågorna modellen själv markerat som obesvarade
    # söks för sig. Hittas artiklar som inte redan låg i underlaget skrivs
    # utkastet om EN gång — ett extra anrop, bara på en miss, och billigare
    # än att kunden får "det vet jag inte" på något kunskapsbasen bär.
    obesvarade = result.get("obesvarade") or []
    if obesvarade and not result.get("escalate"):
        # De nya träffarna LÄGGS TILL (två platser utöver taket) i stället för
        # att konkurrera om platserna: underlaget är ofta redan fullt, och det
        # är just de obesvarade frågornas artiklar som saknas i det.
        kanda = {_nyckel(a) for a in articles}
        nya = [
            a for a in await _bred_sokning(storage, tenant_id, [], obesvarade)
            if _nyckel(a) not in kanda
        ]
        if nya:
            # De nya träffarna läggs FÖRST och listan kapas bakifrån: där
            # ligger hela mejlets allmänna träffar (se _bred_sokning), inte
            # någon frågas egen artikel.
            articles = [*nya[:2], *articles][:KB_TAK_MEJL]
            result = await _skriv(articles)
            result["reasoning"] = (
                f"{result.get('reasoning') or ''} (Utkastet skrevs om efter en bredare "
                f"sökning på: {'; '.join(obesvarade)[:200]}.)"
            ).strip()
    result["draft_body"] = result.pop("draft_reply", None)
    result.setdefault("reasoning", "LLM-klassificering.")
    result["model"] = get_settings().model
    return result, articles


async def _klassa_och_styr(storage: Storage, tenant_id: str, email: dict[str, Any]) -> dict[str, Any] | None:
    """Skriver klassen på raden och styr lead/ej relaterat bort från
    supportkedjan. None = support, fortsätt som vanligt. Kastar aldrig."""
    email_id = email["id"]
    try:
        syfte = "support"
        if email.get("mailbox_id"):
            for m in await storage.list_mailboxes(tenant_id):
                if str(m.get("id")) == str(email["mailbox_id"]):
                    syfte = str(m.get("syfte") or "support")
                    break
        utfall = await klassa(storage, tenant_id, email, syfte=syfte, med_jev=jev_lage() == "auto")
        await storage.update_email(tenant_id, email_id, klass=utfall["klass"], klass_kalla=utfall["kalla"])
        await storage.log_decision(
            tenant_id, email_id=email_id, event="klassning",
            detail={"klass": utfall["klass"], "kalla": utfall["kalla"], "stodrad": utfall.get("stodrad")},
        )
    except Exception:  # noqa: BLE001 — klassningen får aldrig stoppa supportkedjan
        logger.exception("Klassningen av %s föll; mejlet går supportvägen.", email_id)
        return None
    if utfall["klass"] == "ej_relaterat":
        await storage.update_email(tenant_id, email_id, status="ej_relaterat")
        return {"action": "ej_relaterat"}
    if utfall["klass"] == "lead":
        return await _hantera_lead(storage, tenant_id, email, utfall)
    if utfall["klass"] == "kontomejl":
        return await _hantera_kontomejl(storage, tenant_id, email, utfall)
    return None


#: Skälet på mejlet i Att hantera. Webben visar det som "Rör ert konto hos en
#: leverantör" (lib/crm/arenden.ts, KLASSER).
KONTOMEJL_SKAL = "Rör ert konto hos en leverantör."


async def _hantera_kontomejl(storage: Storage, tenant_id: str, email: dict[str, Any], utfall: dict[str, Any]) -> dict[str, Any]:
    """En leverantör skriver om kundens eget konto (planen 2026-12-04, del C,
    beslut 2): faktura, påminnelse, förfallodag, provperiod, uppsägning,
    misslyckad dragning, inkasso, ett konto som stängs. Ingen modell läser
    det och inget utkast skrivs: mejlet går till Att hantera med hög
    prioritet, och både kundens användare (händelsen account_mail) och Snajp
    får notis. Kastar aldrig efter att statusen satts."""
    from ..notifications.kundnotis import skicka_kundnotis
    from ..notifications.prioriterat_mejl import skicka_prioriterat

    email_id = str(email["id"])
    await storage.update_email(tenant_id, email_id, status="att_hantera")
    try:
        await storage.save_classification(
            tenant_id, email_id=email_id, category="betalning", priority="high", sentiment=None,
            confidence=1.0, escalate=True, escalation_reason=KONTOMEJL_SKAL,
            reasoning=str(utfall.get("stodrad") or KONTOMEJL_SKAL), kb_sources=[], model="regel",
        )
    except Exception:  # noqa: BLE001 — prioriteten är en upplysning, statusen är det som räknas
        logger.exception("Kontomejlet %s fick ingen klassning", email_id)
    await storage.log_decision(
        tenant_id, email_id=email_id, event="kontomejl",
        detail={"reason": KONTOMEJL_SKAL, "note": "Till Att hantera med hög prioritet, inget utkast."},
    )
    if not email.get("is_test"):
        try:
            await skicka_prioriterat(
                "Mejl om kundens konto hos en leverantör",
                tenant_id=tenant_id,
                vad="Ett eller flera mejl rör kundens eget konto och ligger i Att hantera "
                f"(senast {email_id}).",
                varfor="Kodregeln för kontomejl (faktura, påminnelse, provperiod, uppsägning med mera). "
                "Larmet går högst var sjätte timme per kund; resten står i Att hantera.",
                lank="",
                # Per kund och dygn, med dubblettfönstret på sex timmar (Anton 2026-12-08: nio larm på en eftermiddag
                # för samma kund). Nyckeln per mejl gav ett larm för varje kontomejl.
                nyckel=f"kontomejl:{tenant_id}:{datetime.now(timezone.utc).date().isoformat()}",
            )
        except Exception:  # noqa: BLE001
            logger.exception("Snajps mejl om kontomejlet %s gick inte att skicka", email_id)
    await skicka_kundnotis(
        storage, tenant_id, handelse="account_mail", objekt=email_id,
        vag=f"/dashboard/support/arenden?status=att_hantera&arende={email_id}",
    )
    return {"action": "att_hantera", "klass": "kontomejl"}


async def _hantera_lead(storage: Storage, tenant_id: str, email: dict[str, Any], utfall: dict[str, Any]) -> dict[str, Any]:
    """Ett lead i inkorgen: svar till en befintlig tråd går genom
    leads/svar.py (klassning, kön, utkast till granskning); ett nytt
    inkommande lead blir ett prospekt med origin 'inkorg'. Mejlet får status
    'lead' och bor i leads-inkorgen under Iris — aldrig ett supportutkast."""
    email_id = email["id"]
    await storage.update_email(tenant_id, email_id, status="lead")
    prospect_id = utfall.get("prospect_id")
    thread_id = utfall.get("thread_id")
    # Öppnat i brevlådan (migration 150): Iris sköter konversationen som
    # vanligt, också när någon råkat öppna svaret. Bara ett svar som redan
    # besvarats från brevlådan lämnas utan utkast; det sparas och klassas
    # ändå, så att steget, kön och en avregistrering följer med.
    oppnat = bool(email.get("last_i_brevladan"))
    besvarat = bool(email.get("besvarat_i_brevladan"))
    if not prospect_id:
        fran = str(email.get("from_email") or "").strip().lower()
        namn = str(email.get("from_name") or "").strip() or fran.rsplit("@", 1)[-1]
        try:
            prospekt = await storage.create_prospect(
                tenant_id, company_name=namn, contact_name=email.get("from_name") or None,
                contact_email=fran or None, origin="inkorg",
                profil={"contact_level": "named_other" if email.get("from_name") else "role_address"},
            )
            prospect_id = prospekt["id"]
        except Exception:  # noqa: BLE001 — ett prospekt som inte gick att skapa stoppar inte leadet
            logger.exception("Kunde inte skapa prospekt ur inkommande lead %s", email_id)
        else:
            if not besvarat:
                await _utkast_for_inkorgslead(storage, tenant_id, prospekt)
    svar: dict[str, Any] | None = None
    if thread_id and not get_settings().is_simulation():
        inkommet_fore = None
        try:
            from ..api.leads import build_context_pack
            from ..leads.svar import hantera_prospektsvar

            inkommet_fore = ((await storage.get_outreach_thread(tenant_id, thread_id)) or {}).get("last_inbound_at")
            tenant = await storage.get_tenant(tenant_id) or {}
            context_pack, _ = await build_context_pack(storage, tenant_id)
            # Prospektets kalenderinbjudan (del E steg 11): inkorgen sparar
            # kalenderdelen som en bilaga, och koden läser tiden ur den.
            from ..leads import kalenderinbjudan

            inbjudningar = kalenderinbjudan.ur_bilagor(
                ((await storage.get_email(tenant_id, email_id)) or {}).get("attachments")
            )
            svar = await hantera_prospektsvar(
                storage, tenant_id, thread_id=thread_id,
                body=str(email.get("body_text") or ""),
                tenant_name=str(tenant.get("company_name") or tenant.get("name") or ""),
                context_pack=context_pack,
                publik_bas_url=get_settings().publik_bas_url,
                oppnat=oppnat,
                utan_utkast=besvarat,
                # Den som svarade, som inte alltid är kontakten (fel 4, migration 175).
                avsandare_epost=str(email.get("from_email") or "").strip() or None,
                avsandare_namn=str(email.get("from_name") or "").strip() or None,
                # Mejlets Message-ID (migration 178): Iris svar trådas mot det.
                rfc_message_id=email.get("provider_message_id"),
                inbjudningar=inbjudningar,
            )
        except Exception:  # noqa: BLE001 — svarshanteringen får inte fälla inkorgen
            logger.exception("Prospektsvaret %s gick inte att hantera", email_id)
            # Svaret finns, och Antons regel (2026-11-29) gäller oavsett om
            # hanteringen gick: svaret sparas om det inte hann det och kön
            # ställs in, så att ingen uppföljning går ut till någon som svarat.
            try:
                from ..leads.svar import sakra_ohanterat_svar

                await sakra_ohanterat_svar(
                    storage, tenant_id, thread_id, body=str(email.get("body_text") or ""),
                    inkommet_fore=inkommet_fore,
                    avsandare_epost=str(email.get("from_email") or "").strip() or None,
                    avsandare_namn=str(email.get("from_name") or "").strip() or None,
                    rfc_message_id=email.get("provider_message_id"),
                )
            except Exception:  # noqa: BLE001
                logger.exception("Kön kunde inte ställas in efter prospektsvaret %s", email_id)
    await storage.log_decision(
        tenant_id, email_id=email_id, event="lead",
        detail={
            "prospect_id": prospect_id, "thread_id": thread_id, "svar": (svar or {}).get("klass"),
            **({"last_i_brevladan": True} if oppnat else {}),
            **({"besvarat_i_brevladan": True} if besvarat else {}),
        },
    )
    return {"action": "lead", "prospect_id": prospect_id, "thread_id": thread_id}


async def _utkast_for_inkorgslead(storage: Storage, tenant_id: str, prospekt: dict[str, Any]) -> None:
    """Köar research och utkast för ett NYTT inkorgslead när kunden slagit på
    `inkorg.utkast_auto` (app/leads/automation.py). Standard av: då gör
    inkorgen exakt det den gjorde innan reglerna fanns. Fäller aldrig leadet."""
    from ..leads import automation

    try:
        regler = automation.normalisera(
            (await storage.get_agent_settings(tenant_id, agent_type="leads")).get("automation")
        )
        if not regler["per_typ"]["inkorg"]["utkast_auto"] or get_settings().is_simulation():
            return
        from ..api.leads import _lagg_prospektjobb
        from ..main import app

        if getattr(app.state, "jobs", None) is None:
            logger.warning("Jobbstoret saknas; inget utkast köat för inkorgsleadet %s.", prospekt.get("id"))
            return
        tenant = await storage.get_tenant(tenant_id) or {}
        await _lagg_prospektjobb(
            app.state,
            {
                "tenant_id": tenant_id,
                "tenant_name": str(tenant.get("company_name") or tenant.get("name") or ""),
            },
            [prospekt],
            scope="research_and_draft",
            overrides=None,
            is_test=False,
            limit=1,
        )
    except Exception:  # noqa: BLE001 — automationen får inte fälla inkorgen
        logger.exception("Kunde inte köa utkast för inkorgsleadet %s", prospekt.get("id"))


async def _notifiera_eskalering(
    tenant_id: str, email: dict[str, Any], *, ticket_id: str, category: str, reason: str, storage: Storage
) -> None:
    """Snajps prioriterade mejl och kundens notis när ett mejl eskalerat.

    Snajps mejl går inte för testmejl (knappen Hämta testmail läser in flera
    åt gången); kundens notis går, eftersom den bara når arbetsytans egna
    användare och har ett eget tak (kundnotis.TAK_PER_TIMME). Kastar aldrig."""
    from ..notifications.kundnotis import skicka_kundnotis
    from ..notifications.prioriterat_mejl import arendelank, skicka_prioriterat

    email_id = str(email["id"])
    if not email.get("is_test"):
        try:
            await skicka_prioriterat(
                f"Supportärende eskalerat — {CATEGORY_LABELS.get(category, 'Övrigt')}",
                tenant_id=tenant_id,
                vad=f"Ärende {ticket_id} (email) lämnades över till människa.",
                varfor=reason or "okänd",
                lank=arendelank(get_settings().publik_bas_url, ticket_id),
                nyckel=f"support:{tenant_id}:{ticket_id}",
            )
        except Exception:  # noqa: BLE001
            logger.exception("Snajps mejl om eskaleringen av %s gick inte att skicka", email_id)
    await skicka_kundnotis(
        storage, tenant_id, handelse="escalation", objekt=email_id,
        vag=f"/dashboard/support/arenden?arende={email_id}",
    )


def ar_snajp_notis(subject: str | None, body: str | None, headers: Mapping[str, Any] | None = None) -> bool:
    """Är mejlet ett eskaleringslarm eller en notis från Snajp självt?

    Tre vägar, var och en säker:
    - headern `X-Snajp-Notis` (notifications/kundnotis.py), när anroparen har
      mejlets headers;
    - Snajps larm: ämnet börjar med prioritetsmarkören OCH brödtexten bär
      Snajps avsändarrad;
    - kundens notis (del B, migration 176): ämnet börjar med `[Snajp]` OCH
      texten bär avsändarraden (kundnotis.ar_kundnotis).
    Båda villkoren krävs i de två sista: en kund som råkar skriva
    "[PRIORITERAT]" eller "[Snajp]" i sitt ämne ska fortfarande få ett svar.
    Texterna är kontrakt med notifications/prioriterat_mejl.py och
    kundnotis.py: ändras de där måste de ändras här.
    """
    from ..notifications.kundnotis import NOTISHEADER, ar_kundnotis
    from ..notifications.prioriterat_mejl import PRIORITETSMARKOR

    if headers and any(str(k).casefold() == NOTISHEADER.casefold() for k in headers):
        return True
    if (subject or "").strip().startswith(PRIORITETSMARKOR) and (
        "Det här mejlet kommer från Snajp" in (body or "")
    ):
        return True
    return ar_kundnotis(subject, body)


async def process_email(
    storage: Storage, tenant_id: str, email: dict[str, Any]
) -> dict[str, Any]:
    """Kör hela flödet för ett sparat mail. Kastar aldrig — fel ger status failed."""
    settings = get_settings()
    email_id = email["id"]

    # Snajps egna larm (migration 078) FÖRE allt annat: de ska varken
    # triageras, kosta LLM-budget eller få ett AI-utkast som svarar Snajp på
    # sitt eget larm. De hamnar i fliken Att hantera, där en människa läser dem.
    if ar_snajp_notis(email.get("subject"), email.get("body_text"), email.get("headers")):
        await storage.update_email(tenant_id, email_id, status="att_hantera")
        await storage.log_decision(
            tenant_id, email_id=email_id, event="notis",
            detail={"note": "Eskaleringslarm från Snajp — till Att hantera, inget utkast."},
        )
        return {"action": "att_hantera"}

    # Begränsad behandling (GDPR art. 18, migration 124): mejlet är sparat,
    # men varken klassning, Jev, triage eller AI-utkast får röra det. Det går
    # till Att hantera, där en människa läser det. Går listan inte att läsa
    # gäller samma sak: hellre ett mejl för mycket hos en människa än ett
    # behandlat mot personens begäran.
    fran = str(email.get("from_email") or "").strip().casefold()
    if fran:
        try:
            begransad = fran in await storage.list_begransade(tenant_id)
            okand = False
        except Exception:  # noqa: BLE001
            logger.exception("Kunde inte läsa behandlingsbegränsningarna för %s", tenant_id)
            begransad, okand = True, True
        if begransad:
            await storage.update_email(tenant_id, email_id, status="att_hantera")
            await storage.log_decision(
                tenant_id, email_id=email_id, event="begransad_behandling",
                detail={"note": "Begränsningarna kunde inte läsas — till Att hantera, ingen AI."
                        if okand else
                        "Avsändaren har begärt begränsning av behandlingen (art. 18) — "
                        "till Att hantera, ingen AI."},
            )
            return {"action": "att_hantera"}

    # Klassningen (migration 084, plan del D): support, lead eller ej
    # relaterat, FÖRE avtalsgrinden och triagen. Kodregler och Jev kostar
    # ingen modellbudget; bara support går vidare till LLM-triagen.
    klass = await _klassa_och_styr(storage, tenant_id, email)
    if klass is not None:
        return klass

    # Mejl som någon redan öppnat i brevlådan (Anton 2026-11-23, migration
    # 150). Efter klassningen, så att ett svar från ett lead når sin
    # konversation (_hantera_lead) och ett nyhetsbrev göms som förut.
    #
    #   besvarat  Någon har svarat från brevlådan. Ett utkast ovanpå det ger
    #             dubbla svar: mejlet går till Att hantera, avbockat, så att
    #             det syns men inte väntar på någon.
    #   öppnat    Öppnat men obesvarat. Att någon råkat öppna mejlet får inte
    #             göra att det tappas: det kvalificeras och får utkast som
    #             vanligt. Enda skillnaden är att svaret aldrig skickas av
    #             sig självt (auto_ok nedan), för den som öppnade det kan
    #             vara på väg att svara.
    if email.get("besvarat_i_brevladan"):
        await storage.update_email(tenant_id, email_id, status="att_hantera", hanterad=True)
        await storage.log_decision(
            tenant_id, email_id=email_id, event="besvarat_i_brevladan",
            detail={"till": "att_hantera", "utkast": False},
        )
        return {"action": "att_hantera"}
    oppnat = bool(email.get("last_i_brevladan"))
    if oppnat:
        await storage.log_decision(
            tenant_id, email_id=email_id, event="last_i_brevladan",
            detail={"utkast": True, "autosvar": False},
        )

    # Avtalsgrinden FÖRE allt annat: ingen kundtext får gå till modell-
    # leverantören för en tenant utan registrerat avtal (migration 070).
    # Mejlet är redan sparat och listbart — det som skjuts upp är LLM-
    # bearbetningen. Status lämnas som 'new' så att processa-om (och nästa
    # synk av nya mejl) tar det när avtalet är registrerat.
    if await avtal_saknas(storage, tenant_id):
        await storage.log_decision(
            tenant_id, email_id=email_id, event="vantar_avtal",
            detail={"note": "Avtalet är inte registrerat — mejlet väntar obehandlat."},
        )
        return {"action": "vantar_avtal"}

    # Supportbudgeten (app/budget.py): samma tak som chatten. Ett stoppat
    # mejl blir kvar som 'new' och kan processas om när fönstret rullat.
    try:
        await kontrollera_support_budget(storage, tenant_id)
    except SupportBudgetExceededError:
        await storage.log_decision(
            tenant_id, email_id=email_id, event="budget",
            detail={"note": "Dygnsbudgeten för support är förbrukad — mejlet väntar obehandlat."},
        )
        return {"action": "budget"}

    try:
        await storage.update_email(tenant_id, email_id, status="processing")

        detail = await storage.get_email(tenant_id, email_id)
        image_urls = [
            a["data_url"] for a in detail.get("attachments", [])
            if a["is_image"] and a.get("data_url")
        ][:3]

        # Avsändarprofilen (bolagsuppgifter + affärskontext) läses en gång och
        # driver både utkastpromptens skärpa och mejlsignaturen nedan.
        tenant = await storage.get_tenant(tenant_id) or {}
        profil = await _foretagsprofil(storage, tenant_id, tenant)
        avsandare = (
            str(tenant.get("company_name") or tenant.get("name") or "").strip()
            or _STANDARD_AVSANDARE
        )

        # Svarsspråket (planen 2026-12-04, del D): chattens regel, och det bärs
        # genom hela vägen — utkastet, hälsningen, signaturen, de fasta
        # texterna, språkkontrollen, AI-upplysningen och ämnesraden.
        sprak = await _svarsprak(storage, tenant_id, email)

        triage, articles = await _triage_email(
            storage, tenant_id, email, image_urls, profil, foretagsnamn=avsandare, sprak=sprak
        )
        kb_sources = [
            {"title": a["title"], "similarity": a["similarity"]} for a in articles
        ]

        # Pilotflaggorna (migration 071): vokabulär ELLER modellbedömning,
        # se email_pipeline/flaggor.py för varför båda vägarna finns.
        offert = ar_offertforfragan(email["subject"], email["body_text"], triage)
        utbildning = ar_utbildningsintresse(email["subject"], email["body_text"], triage)

        await storage.save_classification(
            tenant_id,
            email_id=email_id,
            category=triage["category"],
            priority=triage.get("priority", "normal"),
            sentiment=triage.get("sentiment"),
            confidence=round(float(triage.get("confidence", 0.5)), 2),
            escalate=bool(triage.get("escalate")),
            escalation_reason=triage.get("escalation_reason"),
            reasoning=triage.get("reasoning", ""),
            kb_sources=kb_sources,
            model=triage.get("model", "simulation"),
            offertforfragan=offert,
            utbildningsintresse=utbildning,
        )
        await storage.log_decision(
            tenant_id,
            email_id=email_id,
            event="classified",
            detail={
                "category": triage["category"],
                "confidence": triage.get("confidence"),
                "sentiment": triage.get("sentiment"),
                "reasoning": triage.get("reasoning", ""),
                "offertforfragan": offert,
                "utbildningsintresse": utbildning,
                "svarsprak": sprak,
            },
        )

        # CRM: kund + ärende + konversation, precis som chatt-flödet.
        customer = await storage.find_or_create_customer(
            tenant_id, email=email["from_email"], phone=None, name=email["from_name"]
        )
        ticket = await storage.create_ticket(
            tenant_id,
            customer_id=customer["id"],
            subject=email["subject"] or email["body_text"][:80],
            category=triage["category"],
            channel="email",
            priority=triage.get("priority", "normal"),
            is_test=bool(email.get("is_test")),
        )
        await storage.save_message(
            tenant_id,
            conversation_id=ticket["conversation_id"],
            direction="inbound",
            content=email["body_text"],
            sentiment=triage.get("sentiment"),
            has_image=bool(image_urls),
        )
        await storage.update_email(tenant_id, email_id, ticket_id=ticket["id"])

        rules = await storage.get_category_rules(tenant_id)
        rule = rules.get(triage["category"], "draft")
        confidence = float(triage.get("confidence", 0.5))
        sentiment = triage.get("sentiment")

        # 1–2: obligatorisk eskalering (triage eller tom KB).
        must_escalate = bool(triage.get("escalate"))
        escalation_reason = triage.get("escalation_reason")
        if not must_escalate and not articles:
            must_escalate = True
            escalation_reason = "Ingen träff i kunskapsbasen — grundningsregeln kräver att en människa tar ärendet."

        # En uttrycklig begäran om en människa eskalerar i kod, samma regex
        # som chatten (INV-ESC-001). Det är löftet i AI-upplysningen ovan.
        if not must_escalate:
            from ..agent.support_regler import ber_om_manniska

            # Ämnesraden med, som chatten (subject + message).
            if ber_om_manniska(
                _utan_upplysning(f"{email.get('subject') or ''}\n{email.get('body_text') or ''}")
            ):
                must_escalate = True
                escalation_reason = "Kunden bad om att få prata med en människa."

        if must_escalate or rule == "escalate":
            reason = escalation_reason or f"Regeln för facket {CATEGORY_LABELS[triage['category']]} kräver mänsklig granskning."
            body = _ESKALERINGSTEXT[sprak] if articles else _UTAN_TRAFF_TEXT[sprak]
            # Grundprompten (2026-10-05): vid DELVIS/ESKALERA skriver modellen
            # själv svaret enligt mall 6/7 — delsvaret på det kunskapsbasen
            # bär, och ärligt om resten. Det är bättre än den fasta texten,
            # som dessutom inte kan svara på något alls. Den fasta texten
            # gäller fortfarande utan KB-träffar (ingen källa = inget delsvar)
            # och när modellen inte gav något utkast. Utkastet går ALLTID till
            # granskning här, aldrig ut automatiskt.
            # Delsvaret går genom samma faktagrind som ett vanligt utkast
            # (2026-11-16). Det granskas visserligen av en människa, men den
            # som granskar ska inte behöva hitta en påhittad uppgift själv:
            # håller det inte används den fasta texten, och det ostödda står
            # i beslutsloggen.
            if articles and triage.get("beslut") in ("DELVIS", "ESKALERA") and triage.get("draft_body"):
                delsvar = await _faktakontroll(
                    storage, tenant_id, triage["draft_body"],
                    articles=articles, email=email, profil=profil, avsandare=avsandare,
                )
                if delsvar.ok:
                    body = triage["draft_body"]
                else:
                    await storage.log_decision(
                        tenant_id, email_id=email_id, event="faktagrind",
                        detail={
                            "note": "Delsvaret innehöll uppgifter som inte står i "
                            "underlaget. Den fasta texten används i stället.",
                            "ostodda": list(delsvar.ostodda)[:10],
                        },
                    )
            content = _wrap_reply(body, email["from_name"], avsandare, sprak)
            await storage.update_ticket(
                tenant_id, ticket["id"], status="escalated", priority="high",
                escalation_reason=reason,
            )
            draft = await storage.create_draft(
                tenant_id, email_id=email_id, ticket_id=ticket["id"],
                content=content, status="pending", auto=False, confidence=confidence,
            )
            await storage.update_email(tenant_id, email_id, status="escalated")
            await storage.log_decision(
                tenant_id, email_id=email_id, event="escalated",
                detail={"reason": reason, "rule": rule},
            )
            # Notiserna (planen 2026-12-04, del B steg 6): mejlvägen gör som
            # chatten och knuffar Snajp, och kundens användare får sin notis.
            # Efter loggningen, med flit: databasen är sanningen om att
            # ärendet eskalerat, mejlen är bara knuffar. Ingen av dem kastar.
            await _notifiera_eskalering(
                tenant_id, email, ticket_id=ticket["id"], category=triage["category"], reason=reason,
                storage=storage,
            )
            return {"action": "escalated", "draft_id": draft["id"], "ticket_id": ticket["id"]}

        content = _wrap_reply(
            triage.get("draft_body") or _UTAN_TRAFF_TEXT[sprak], email["from_name"], avsandare, sprak
        )

        # Textkvalitetslagret (app/textkvalitet.py): putsar utkastet och
        # flaggar språkrisker. Ett flaggat utkast får ALDRIG autoskickas —
        # det degraderar till granskningskön, samma fail-mot-människa som
        # misslyckad sändning nedan.
        from ..textkvalitet import sakra_utgaende_text

        # Språket med (del D): en engelsk text är ingen svensk text med
        # "engelska inslag", och flaggas inte som en. Modellkorrekturen har en
        # svensk instruktion och kan översätta ett engelskt utkast: den körs
        # bara på svenska, och ett engelskt utkast med allvarliga anmärkningar
        # går till granskning.
        kvalitet = await sakra_utgaende_text(content, sprak=sprak, bara_svensk_korrektur=True)
        content = kvalitet.text

        # Faktagrinden, samma som chatten (2026-10-06). Mejlvägen hade ingen:
        # dev-testet fick "inkluderar meddelanden från Facebook Messenger" i
        # ett utkast fast ingen artikel nämner Messenger. Ett utkast som inte
        # håller mot underlaget på kundens nivå skickas ALDRIG automatiskt —
        # det går till granskningskön, och det ostödda står i beslutsloggen.
        faktadom = await _faktakontroll(
            storage, tenant_id, triage.get("draft_body") or "",
            articles=articles, email=email, profil=profil, avsandare=avsandare,
        )
        if not faktadom.ok:
            await storage.log_decision(
                tenant_id, email_id=email_id, event="faktagrind",
                detail={
                    "note": "Utkastet innehåller uppgifter som inte står i underlaget — "
                    "kräver granskning, skickas aldrig automatiskt.",
                    "ostodda": list(faktadom.ostodda)[:10],
                },
            )

        # 4: autosvar — bara om regeln säger auto OCH säkerhetsvillkoren håller.
        auto_ok = (
            rule == "auto"
            and confidence >= settings.auto_send_min_confidence
            and (sentiment is None or sentiment >= 0.4)
            and not kvalitet.kraver_granskning
            and faktadom.ok
            # Öppnat i brevlådan: den som öppnade mejlet kan vara på väg att
            # svara. Utkastet väntar på ett ja, aldrig ett autosvar.
            and not oppnat
        )
        if auto_ok:
            # Ingen människa läser det här svaret före utskick: upplysningen
            # läggs på i kod (INV-AI-001), på svarets språk (planen
            # 2026-12-04, del D: förut alltid svenska). Det sparade utkastet bär samma text som det skickade, så ett
            # omtag dubblerar varken raden eller idempotensnyckeln. `content`
            # själv rörs inte: faller sändningen blir det ett utkast som en
            # människa granskar, och då är svaret hennes.
            autosvar = med_ai_upplysning(content, sprak)
            # Sändningen sker FÖRE varje statusskrivning, samma kontrakt som
            # godkännandevägen (api/drafts.py). Misslyckas den degraderar
            # ärendet till ett vanligt utkast i granskningskön — fail mot
            # människa, aldrig mot en 'auto_sent'-rad utan mejl bakom sig.
            from .sender import SandningsFel, skicka_supportsvar

            try:
                sandnotering = await skicka_supportsvar(
                    email, content=autosvar, tenant_id=tenant_id, storage=storage, sprak=sprak
                )
            except SandningsFel as fel:
                await storage.log_decision(
                    tenant_id, email_id=email_id, event="auto_send_failed",
                    detail={"rule": rule, "note": str(fel)},
                )
                auto_ok = False

        if auto_ok:
            draft = await storage.create_draft(
                tenant_id, email_id=email_id, ticket_id=ticket["id"],
                content=autosvar, status="auto_sent", auto=True, confidence=confidence,
            )
            await storage.save_message(
                tenant_id, conversation_id=ticket["conversation_id"],
                direction="outbound", content=autosvar,
            )
            await storage.update_ticket(tenant_id, ticket["id"], status="resolved")
            await storage.update_email(tenant_id, email_id, status="auto_sent")
            await storage.log_decision(
                tenant_id, email_id=email_id, event="auto_sent",
                detail={
                    "rule": rule, "confidence": confidence,
                    # Sanningen för just det här mejlet: SMTP, simulerat
                    # eller testmejl — se email_pipeline/sender.py.
                    "note": sandnotering,
                },
            )
            return {"action": "auto_sent", "draft_id": draft["id"], "ticket_id": ticket["id"]}

        # 5: default — utkast som väntar på godkännande.
        draft = await storage.create_draft(
            tenant_id, email_id=email_id, ticket_id=ticket["id"],
            content=content, status="pending", auto=False, confidence=confidence,
        )
        await storage.update_email(tenant_id, email_id, status="awaiting_approval")
        await storage.log_decision(
            tenant_id, email_id=email_id, event="draft_created",
            detail={
                "rule": rule, "confidence": confidence,
                "why_not_auto": (
                    "Regeln är 'draft'" if rule != "auto"
                    else "Mejlet var redan öppnat i brevlådan" if oppnat
                    else f"Konfidensen {confidence} ligger under tröskeln {settings.auto_send_min_confidence}"
                    if confidence < settings.auto_send_min_confidence
                    else f"Textkvalitetskontrollen flaggade utkastet: {kvalitet.sammanfattning()}"
                    if kvalitet.kraver_granskning
                    else "Negativt sentiment"
                ),
            },
        )
        return {"action": "draft_created", "draft_id": draft["id"], "ticket_id": ticket["id"]}

    except Exception as error:  # noqa: BLE001 — ett trasigt mail får inte stoppa kön
        logger.exception("Processering av mail %s misslyckades", email_id)
        # Beslutsloggen är KUNDENS yta. Ett 429 från leverantören bar tidigare
        # hela råtexten — inklusive "Your prepayment credits are depleted" och
        # en länk till VÅR fakturering — rakt in i kundens ärendevy. Kvotfel
        # får samma svenska besked som chatten; rådatan finns redan i
        # serverloggen via logger.exception ovan. Se test_kvotfel.py för
        # varför detekteringen läser statuskod och typnamn, inte text.
        from ..api.events import _ar_kvotfel

        if _ar_kvotfel(error):
            beskrivning = (
                "AI-leverantörens kvot är slut just nu. Mejlet är sparat och "
                "kan köras om när kvoten har fyllts på — inget är förlorat."
            )
        else:
            beskrivning = str(error)
        await storage.update_email(tenant_id, email_id, status="failed")
        await storage.log_decision(
            tenant_id, email_id=email_id, event="failed", detail={"error": beskrivning},
        )
        return {"action": "failed", "error": beskrivning}
