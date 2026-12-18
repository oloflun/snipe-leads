"""Del J / Genomförandeordning steg 11: bakgrundskö och schemaläggare.

Speglar app/email_pipeline/poller.py:s mönster exakt (samma
asyncio.create_task-loop, samma "aldrig krascha tjänsten"-princip) i
stället för att lägga till APScheduler som ett nytt beroende för samma
jobb — kodbasen har redan en beprövad periodisk bakgrundsloop.

INV-SEC-004: modellen kan bara köa. process_due_item() är den ENDA
kodvägen i hela tjänsten som får sätta ett send_queue-item till 'sent'.
Grindarna körs igen här (app/leads/send_decision.decide_send_action) —
en köad tid kan ha passerat fönstret sedan den köades.
"""

from __future__ import annotations

import asyncio
import logging
import os
from contextvars import ContextVar
from datetime import datetime, timedelta, timezone

from ..config import get_settings
from ..crm import lagring as crm_lagring
from ..storage.base import Storage
from . import avsandare as avsandarval
from . import svarsadress
from .autonomy import allowed_action, normalize
from .provperiod import KUNDER_STANDARD as PROVPERIOD_KUNDER_STANDARD
from .provperiod import namner_tre_manaders_provperiod
from .send_decision import decide_send_action
from .send_guard import BLOCKERA as SG_BLOCKERA
from .send_guard import GRANSKA as SG_GRANSKA
from .send_guard import KOLA_OM as SG_KOLA_OM
from .send_guard import SKICKA as SG_SKICKA
from .send_guard import (
    LEVERANS_FONSTER_DAGAR,
    SENAST_TIMME,
    TIDIGAST_TIMME,
    UPPTRAPPNING_FONSTER_DAGAR,
    Avsandare,
    GuardBeslut,
    Leveransutfall,
    TenantHistorik,
    Utskick,
    check_send_guard,
    foretagsnyckel,
    kundens_volymgrind,
)
from .send_provider import SandningAvvisad, SendProvider, get_send_provider
from .signatur import halsning_i, med_aktuell_signatur
from .signatur import bygg_html as bygg_signatur_html
from .signatur import for_trad, for_trad_id
from .signatur import normalisera as normalisera_signatur
from .timing_gate import STOCKHOLM, check_cold_outreach_gate, is_blocked_day

logger = logging.getLogger("snajp-support.leads-scheduler")


async def _outbound_sent_count(storage: Storage, tenant_id: str, thread_id: str) -> int:
    """Hur många utgående meddelanden som redan gått iväg i tråden.

    Det är sekvensindexet för nästa: har inget skickats är nästa nr 0, alltså
    första kontakten. Räknas ur faktiskt skickade rader i stället för ur en
    räknarkolumn — en räknare hade kunnat glida isär med verkligheten, och
    det här är fältet som avgör om ett mejl går ut utan mänsklig granskning.
    """
    thread_messages = await storage.list_outreach_messages(tenant_id, thread_id)
    return sum(
        1
        for message in thread_messages
        if message.get("direction") == "outbound" and message.get("sent_at")
    )


async def _kundens_volym(storage, tenant_id: str, tenant: dict, *, now) -> dict:
    """Den del av historiken som gäller hela kunden: underlaget för regel 5
    (send_guard.kundens_volymgrind). Ett ställe, så att sändarens prövning per
    kund och spärrens prövning per mejl läser exakt samma tal."""
    dygnets_start = now.replace(hour=0, minute=0, second=0, microsecond=0)
    return {
        "skickade_totalt": await storage.count_sent_outreach(tenant_id),
        "skickade_idag": await storage.count_sent_outreach(tenant_id, since=dygnets_start),
        "tenant_alder_dagar": _alder_i_dagar(tenant.get("created_at"), now),
        # Underlaget för upptrappningstaket (regel 5d): största dagsvolymen i
        # upptrappningsfönstret. Sju dagar, samma som send_guard-konstanten.
        "storsta_dagsvolym": await storage.storsta_dagsvolym(tenant_id, dagar=UPPTRAPPNING_FONSTER_DAGAR),
        # Studsar och klagomål ur Resends webhook (regel 5e).
        "leverans": Leveransutfall(**await storage.leveransutfall(tenant_id, dagar=LEVERANS_FONSTER_DAGAR)),
    }


async def kundens_historik(storage, tenant_id: str, *, now) -> TenantHistorik:
    """Historiken utan det som gäller ett enskilt mejl (karens, suppression,
    kundregister): nog för `kundens_volymgrind` och `dagens_tak`."""
    tenant = await storage.get_tenant(tenant_id) or {}
    return TenantHistorik(
        **await _kundens_volym(storage, tenant_id, tenant, now=now),
        senaste_kontakt_med_foretaget=None,
        suppressions=frozenset(),
        tidigare_kontaktade=frozenset(),
        egna_kunder=frozenset(),
    )


async def _kor_send_guard(storage, tenant_id: str, thread: dict, message: dict, *, now, direkt: bool = False):
    """Samlar ihop fakta och låter `send_guard` döma.

    Uppdelningen är avsiktlig: den här funktionen gör I/O och ingen bedömning,
    `send_guard` gör bedömning och ingen I/O. Det är därför de sex reglerna
    går att testa utan databas, klocka eller mejlserver.

    Avsändaridentiteten kommer från tenantens konfiguration. Saknas något av
    de tre fälten faller regel 1 — vilket är rätt utfall: ett utskick utan
    lagstadgad avsändarinformation ska inte gå iväg bara för att vi glömt
    fylla i kunduppgifterna.
    """
    noll = await mottagarens_sparrar(storage, tenant_id, thread)
    if noll is not None:
        return noll
    # Kundens uppladdade kundlista (P10, app/leads/upptagna.py): ett bolag som
    # står där får inget säljmejl, inte heller ett utkast som godkändes före
    # uppladdningen. Här och inte i mottagarens_sparrar: en kalenderinbjudan
    # till ett bokat möte ska inte stoppas av att bolaget blivit kund. Går
    # listan inte att läsa väntar utskicket, som för behandlingsbegränsningen.
    from . import upptagna

    try:
        ar_kund = await upptagna.kund_enligt_listan(storage, tenant_id, thread)
    except Exception:  # noqa: BLE001
        logger.exception("Kunde inte läsa kundlistan för %s", tenant_id)
        return GuardBeslut(SG_KOLA_OM, "kundlista_okand", "Kundlistan gick inte att läsa; utskicket väntar.")
    if ar_kund:
        return GuardBeslut(
            SG_BLOCKERA,
            "kundlista",
            "Bolaget står i er kundlista och får inga utskick.",
        )
    return await _sex_reglerna(storage, tenant_id, thread, message, now=now, direkt=direkt)


async def mottagarens_sparrar(storage, tenant_id: str, thread: dict) -> GuardBeslut | None:
    """Spärrarna som gäller mottagaren och leadet, oavsett vad som skickas:
    begränsad behandling, spärrad domän och organisationsnummer, exempelbolag
    och provkörningar, ej styrkta, arkiverade och avslutade leads. Delas av
    mejlutskicket (`_kor_send_guard`) och kalenderinbjudan
    (kalender/utskick.py), så att en inbjudan aldrig når någon ett mejl inte
    hade fått nå. None när ingen spärr säger nej."""
    # Spärr noll: exempelbolag och egna provkörningar lämnar aldrig huset.
    #
    # Ett exempelbolag är påhittat (`leads/exempelbolag.py`) och finns för att
    # visa hur agenten arbetar innan kunden har en egen lista. Ett prospekt
    # med origin='test' (migration 054) är på samma sätt vårt EGET provande —
    # inte kundens data — och ska aldrig kunna leda till ett utskick bara för
    # att någon glömde växla tillbaka testläget. Kontrollen sitter HÄR och
    # inte i UI:t, av samma skäl som de sex reglerna gör det: det här är den
    # enda punkt där allt är känt samtidigt, och den enda som varje utskick
    # måste passera. Ett påhittat bolagsnamn kan råka vara ett riktigt bolag
    # — då är mejlet inte ofarligt, det är fel mottagare.
    #
    # Begränsad behandling (GDPR art. 18, migration 124) går före allt: den
    # registrerade har begärt att uppgifterna bara får lagras, och det gäller
    # hos varje kund. Går listan inte att läsa köas mejlet om i stället för
    # att skickas: en spärr som inte går att pröva får inte släppa igenom.
    # Mottagaren är trådens svarsadress när någon annan än kontakten svarat
    # (fel 4, migration 175), annars kontaktadressen: svarsadress.mottagare.
    mottagare = svarsadress.mottagare(thread).casefold()
    if mottagare:
        try:
            begransade = await storage.list_begransade(tenant_id)
        except Exception:  # noqa: BLE001
            logger.exception("Kunde inte läsa behandlingsbegränsningarna för %s", tenant_id)
            return GuardBeslut(
                SG_KOLA_OM,
                "begransning_okand",
                "Begränsningarna av behandling (art. 18) gick inte att läsa; utskicket väntar.",
            )
        if mottagare in begransade:
            return GuardBeslut(
                SG_BLOCKERA,
                "begransad_behandling",
                "Mottagaren har begärt begränsning av behandlingen (GDPR art. 18). "
                "Inget utskick förrän begränsningen hävts.",
            )
        # Den gemensamma spärren (migration 166): en spärrad domän stoppar
        # varje adress på den och på domänerna under den (`kund.se` stoppar
        # `vd@mail.kund.se`), skriven som punycode eller inte (P10, granskningen
        # 2026-12-06). Spärrlistans enskilda adresser följer med
        # kontakta_inte_adresser in i regel 3 nedan.
        if "@" in mottagare:
            from ..crm import sparr as crm_sparr
            from .upptagna import doman_listad

            if doman_listad(mottagare, await crm_sparr.sparrade_domaner(storage, tenant_id)):
                return GuardBeslut(
                    SG_BLOCKERA,
                    "sparrad_doman",
                    "Mottagarens domän står i kundens spärrlista för mejl.",
                )
    prospect_id = thread.get("prospect_id")
    if prospect_id:
        prospect = await storage.get_prospect(tenant_id, prospect_id) or {}
        origin = prospect.get("origin")
        if origin in ("example", "test"):
            return GuardBeslut(
                SG_BLOCKERA,
                "exempelbolag" if origin == "example" else "testkorning",
                "Bolaget är ett exempelbolag och kan aldrig kontaktas."
                if origin == "example"
                else "Prospektet kommer från en egen provkörning och kan aldrig kontaktas.",
            )
        # Ett bolag som Iris själv hittat får bara kontaktas när det bedömts
        # mot hämtat källmaterial och klarat bedömningen (nivå A eller B).
        # Provkörningen 2026-10-05: tre påhittade bolag hade origin='iris',
        # ett färdigt utkast och ingenting som hindrade ett godkännande från
        # att bli ett utskick. Kundens egna bolag (origin 'manual', listor)
        # berörs inte: där har kunden själv pekat ut mottagaren.
        # Ett påfyllt lead (Antons regel 2026-11-24, korning.py § Påfyllnaden)
        # är bedömt mot källmaterialet och behåller sin nivå; flaggan är det
        # uttryckliga, märkta undantaget (INV-LEADS-EXIST-001).
        if origin == "iris" and prospect.get("niva") not in ("A", "B") and not prospect.get("pafylld"):
            return GuardBeslut(
                SG_BLOCKERA,
                "ej_styrkt",
                "Bolaget är inte bedömt mot hämtat källmaterial och kan inte kontaktas.",
            )
        # Ett avslutat eller arkiverat lead (2026-10-08): "ej intresserad",
        # "kontakta inte" (samtal eller svar) och Arkivera är beslut som ett
        # godkännande från i går inte får gå förbi. Utkasten ställs in när
        # beslutet tas; spärren här fångar det som ändå hann bli liggande.
        if prospect.get("arkiverad_at"):
            return GuardBeslut(SG_BLOCKERA, "arkiverad", "Leadet är arkiverat och kontaktas inte.")
        if prospect.get("status") in ("lost", "suppressed"):
            return GuardBeslut(
                SG_BLOCKERA,
                "avslutad",
                "Leadet har avböjt eller bett att inte bli kontaktat."
                if prospect.get("status") == "suppressed"
                else "Leadet är markerat som ej intresserat.",
            )
    else:
        prospect = {}

    # Den gemensamma spärren på organisationsnummer (migration 166): en spärr
    # i kanalen mejl eller alla, och ett CRM-bolag märkt kontakta inte, gäller
    # bolaget, vilken adress leadet än bär. Utfallet kontakta inte lägger en
    # sådan spärr, så ett nytt lead på samma bolag med en annan adress stoppas här.
    orgnr_ra = prospect.get("orgnr") or thread.get("prospect_orgnr")
    if orgnr_ra:
        from ..crm import falt as crm_falt
        from ..crm import sparr as crm_sparr

        try:
            orgnr_nyckel = crm_falt.orgnr(orgnr_ra)[1]
        except crm_falt.FaltFel:
            orgnr_nyckel = None
        if orgnr_nyckel and orgnr_nyckel in await crm_sparr.sparrade_orgnr(storage, tenant_id, kanal="mejl"):
            return GuardBeslut(
                SG_BLOCKERA,
                "sparrat_orgnr",
                "Bolagets organisationsnummer står i kundens spärrlista för mejl.",
            )
    return None


async def _sex_reglerna(storage, tenant_id: str, thread: dict, message: dict, *, now, direkt: bool = False):
    """Historiken och de sex reglerna i `send_guard` (efter spärr noll)."""
    tenant = await storage.get_tenant(tenant_id) or {}
    nyckel = thread.get("foretagsnyckel") or foretagsnyckel(
        orgnr=thread.get("prospect_orgnr"),
        epost=thread.get("prospect_email"),
        hemsida=thread.get("prospect_website"),
    )

    historik = TenantHistorik(
        **await _kundens_volym(storage, tenant_id, tenant, now=now),
        # Leadets egen tråd räknas inte: 90-dagarsspärren gäller ett NYTT
        # kallmejl, inte uppföljningen eller svaret i samma samtal.
        senaste_kontakt_med_foretaget=await storage.last_contact_with_company(
            tenant_id, nyckel, utom_trad=thread.get("id")
        ),
        # Också det CRM:et märkt kontakta inte, dit varje privatperson hör
        # (app/crm/lagring.py). De ligger här och inte bland egna kunder, så
        # att de gäller också kampanjutskick.
        suppressions=frozenset(await storage.list_suppressions(tenant_id))
        | frozenset(await crm_lagring.kontakta_inte_adresser(storage, tenant_id)),
        # Trådens egna tidigare kontakter räknas inte som "tidigare kontaktad" —
        # det är hela poängen med en uppföljning. Regel 3 gäller nya trådar.
        tidigare_kontaktade=frozenset(),
        # Supportens kundregister ÄR kundens kundlista: den som har ett ärende
        # hos tenantens support är en befintlig kund och ska inte kallmejlas.
        # Var frozenset() fram till 2026-09-20 — spärren fanns utan data.
        # Sedan migration 160 också kunderna i Snajp CRM: bolagets egen adress
        # och personerna hos bolag med relationen kund (app/crm/lagring.py).
        egna_kunder=frozenset(await storage.list_customer_emails(tenant_id))
        | frozenset(await crm_lagring.kundadresser(storage, tenant_id)),
    )

    return check_send_guard(
        avsandare=Avsandare(
            foretagsnamn=str(tenant.get("juridiskt_namn") or tenant.get("company_name") or tenant.get("name") or ""),
            orgnr=str(tenant.get("orgnr") or ""),
            postadress=str(tenant.get("postal_address") or ""),
            minimal_fot=await _minimal_fot(storage, tenant_id),
        ),
        utskick=Utskick(
            mottagare=svarsadress.mottagare(thread),
            amne=message.get("subject") or "",
            brodtext=message.get("body") or "",
            foretagsnyckel=nyckel,
            personlig_adress=_ar_personlig(svarsadress.mottagare(thread)),
            direkt=direkt,
            kampanj=bool(message.get("kampanj_id")),
        ),
        historik=historik,
        nu=now,
    )


def _alder_i_dagar(created_at, now) -> int:
    """Tenantens ålder styr domänuppvärmningen (regel 5c).

    Okänt skapandedatum behandlas som NY, inte som gammal. Fail-closed: en
    tenant vi inte vet åldern på ska få det försiktigare taket, inte det
    generösare.

    Postgres-lagret (_row) gör datetime till ISO-sträng, så `created_at` är i
    drift en STRÄNG. Utan parsningen föll subtraktionen på TypeError och varje
    tenant var evigt "0 dagar gammal": uppvärmningstaket (20/dag) släppte
    aldrig, och main skickade exakt 20 mejl om dagen med 200 godkända i kö
    (uppmätt 2026-10-20, tenant skapad 2026-08-16).
    """
    if not created_at:
        return 0
    if isinstance(created_at, str):
        try:
            created_at = datetime.fromisoformat(created_at)
        except ValueError:
            return 0
    try:
        return max((now - created_at).days, 0)
    except TypeError:
        return 0


async def _minimal_fot(storage, tenant_id: str) -> bool:
    """Kundens val av den minimala foten, för regel 4. Går det inte att läsa
    gäller den vanliga regeln: spärren ska hellre stoppa än släppa."""
    from .utskicksfot import egen_fot, minimalfot

    try:
        installningar = await storage.get_agent_settings(tenant_id, agent_type="leads")
        # Kundens egen fot är samma val: policyn bär upplysningarna.
        return minimalfot(installningar) or egen_fot(installningar) is not None
    except Exception:  # noqa: BLE001
        return False


def _ar_personlig(epost) -> bool:
    """Samma bedömning som `Prospect.epost_ar_personlig`, mot en lös adress."""
    from .sources.base import Prospect

    return Prospect(company_name="", contact_email=epost).epost_ar_personlig


#: Ett lås per send_queue-post. "Godkänn och skicka" skickar i requesten
#: medan `run_godkand_sandare` plockar samma post (queued + approved_by=human)
#: varje minut; inget i sändvägen gör anspråk på posten atomärt, så ett varv
#: mitt i requestens Resend-anrop hade skickat mejlet en gång till. Samma sak
#: vid ett dubbelklick. Låset gäller inom processen — api kör EN replika; fler
#: repliker kräver ett delat lås (se _korningslas och Redis).
_sandlas: dict[str, asyncio.Lock] = {}


def sandlas(nyckel: str) -> asyncio.Lock:
    """Postens sändlås i den här processen. Delas med supportens Godkänn
    (api/drafts.py, nyckeln "utkast:<id>"), så att båda sändvägarna skyddas på
    samma sätt. Låsen städas inte, se process_due_item."""
    return _sandlas.setdefault(nyckel, asyncio.Lock())


#: Statusar en post kan skickas från. Allt annat är redan hanterat.
_SANDBARA = ("queued", "awaiting_review")

#: Godkänn och skicka tar också ett stoppat utkast (2026-10-09): en spärr som
#: sa nej (sidfoten saknades, leadet kom från en provkörning) kan vara
#: åtgärdad sedan dess, och alla spärrar prövas ändå om vid sändningen. Förut
#: var 'blocked' en slutstatus och utkastet måste skrivas om från början.
_GODKANNBARA = _SANDBARA + ("blocked",)


async def _fot_vid_godkannande(storage: Storage, tenant_id: str, item: dict) -> None:
    """Lägger på den lagstadgade foten om utkastet saknar den och
    kundregistret nu har underlaget. Foten är kodens text (utskicksfot.py),
    inte en ändring av det granskaren sagt ja till."""
    from ..agent.leads_tools import lagstadgad_fot
    from .halsning import normalisera_utkast

    thread = await storage.get_outreach_thread(tenant_id, item["thread_id"])
    message = await storage.get_pending_outreach_message(tenant_id, item["thread_id"]) if thread else None
    if not message:
        return
    # Kodens textputs (hälsningsraden, tilltalet, tankstrecken) även på utkast
    # skrivna innan passet fanns (2026-10-09 "Hej Verkstad,"; 2026-10-11
    # utkast utan hälsningsrad). Rör bara hälsningen och tilltalet, aldrig
    # innehållet granskaren sagt ja till. Se app/leads/halsning.py.
    prospekt = (
        await storage.get_prospect(tenant_id, str(thread["prospect_id"]))
        if thread.get("prospect_id")
        else None
    ) or {}
    sprak_h = "en" if thread.get("language_state") == "en_confirmed" else "sv"
    ny = normalisera_utkast(
        message["body"],
        kontakt=prospekt.get("contact_name"),
        bolag=prospekt.get("company_name"),
        sprak=sprak_h,
        epost=prospekt.get("contact_email"),
        svar=bool(thread.get("last_inbound_at")),
    )
    # Signaturen även på utkast köade innan tenanten satte den (Sebbe
    # 2026-10-09: alla utkast och mejl ska bära den), och en FÖRÅLDRAD
    # signatur byts mot den aktuella (Sebbe 2026-10-12: mejlet gick annars
    # ut med gamla blocket som rå text och loggan ensam längst ner). Före
    # foten, som alltid är sist.
    installningar = await storage.get_agent_settings(tenant_id, agent_type="leads")
    sig = for_trad(installningar, prospekt=prospekt, trad=thread, tenant_id=tenant_id)
    if sig:
        ny = med_aktuell_signatur(ny, sig, halsning=halsning_i(installningar, thread))
    # Demolänken (Anton 2026-11-15) även på utkast skrivna innan den fanns,
    # eller där en omskrivning i granskningen strök raden. Idempotent; aldrig
    # i ett svar till någon som redan svarat (svar.py).
    if not thread.get("last_inbound_at"):
        from . import demolank

        ny = await demolank.lagg_till(
            storage, tenant_id, item["thread_id"], ny, sprak=sprak_h, installningar=installningar
        )
    # Alltid, inte bara när foten saknas: lagstadgad_fot byter en föråldrad
    # fot (byggd innan kundregistret fylldes, utan policyrad) mot den
    # aktuella. Idempotent — samma underlag ger samma text.
    ny = await lagstadgad_fot(
        storage,
        tenant_id,
        svarsadress.mottagare(thread),
        ny,
        sprak=sprak_h,
        kontakt_kalla=prospekt.get("kontakt_kalla"),
    )
    if ny != message["body"]:
        await storage.update_outreach_message_text(
            tenant_id, message["id"], subject=message.get("subject") or "", body=ny
        )


#: Sändfel (Fas 0, 2026-11-09). Före: ett utskick som mejltjänsten inte tog
#: emot kastade ut ur sändvägen, stod kvar som godkänt och försöktes om varje
#: minut utan slut. Nu bokförs felet på köposten (`sandfel_*` i gate_checks).
#:
#: Ett mejl tjänsten AVVISAR stoppas direkt: samma mejl ger samma svar nästa
#: minut. Allt annat (tidsgräns, 5xx, 429, nyckel eller domän vi rättar)
#: försöks om med växande paus och stoppas efter MAX_SANDFORSOK, vilket med
#: pausens tak är omkring en arbetsdag i sändfönstret. Ett stoppat utkast syns
#: som Stoppat med skälet, och Godkänn och skicka prövar det igen från noll.
MAX_SANDFORSOK = 20
_PAUS_TAK_MINUTER = 30
_AVVISANDE_STATUS = (400, 422)

SANDFEL_AVVISAT = (
    "Mejltjänsten tog inte emot mejlet. Kontrollera mottagarens adress och "
    "välj Godkänn och skicka för att försöka igen."
)
SANDFEL_GETT_UPP = (
    f"Mejltjänsten har inte gått att nå på {MAX_SANDFORSOK} försök. "
    "Välj Godkänn och skicka för att försöka igen."
)
SANDFEL_TILLFALLIGT = (
    "Mejltjänsten svarade inte. Utkastet ligger kvar som godkänt och försöks igen automatiskt."
)
SANDFEL_TILLFALLIGT_EN = (
    "The email service did not respond. The draft stays approved and is tried again automatically."
)


#: Spärren före svaret (Antons regel 2026-11-29: "Om man fått ett positivt
#: svar och en påbörjad konversation gör vi inga ytterligare utskick eller
#: uppföljningar"). Ett utkast skrivet före leadets senaste svar går inte ut
#: av sig självt, hur det än hann bli godkänt: posten går till granskning med
#: skälet. Svenska och engelska; listorna visar `send_guard_skal`.
FORE_SVARET_REGEL = "fore_svaret"
FORE_SVARET_SKAL = (
    "Utkastet skrevs före leadets svar och skickas inte automatiskt. Läs svaret "
    "och välj Godkänn och skicka om utkastet fortfarande ska gå ut."
)
FORE_SVARET_SKAL_EN = (
    "The draft was written before the lead replied and is not sent automatically. "
    "Read the reply and choose Approve and send if the draft should still go out."
)

#: Avsändarens spärrar (planen 2026-12-04 P2 och tillägg A). Ett kundutskick
#: går aldrig från plattformens adress: är mejlvalet inte gjort eller finns
#: ingen avsändare stoppas det. Paren står i beredskap.SPARR_KRAV
#: (INV-SPARR-001), så att ytan kan peka på sidan som åtgärdar stoppet.
MEJLVAL_SKAL = (
    "Ni har inte valt hur ni skickar mejl. Välj under Inställningar › Mejl, sedan går utskicken."
)
MEJLVAL_SKAL_EN = "You have not chosen how you send email. Choose under Settings › Email, then your emails go out."
AVSANDARE_SKAL = (
    "Avsändare saknas. Sättet ni valt att skicka på är inte klart än. "
    "Gör klart det eller välj ett annat under Inställningar › Mejl."
)
AVSANDARE_SKAL_EN = (
    "No sender. The way you chose to send is not ready yet. "
    "Finish it or choose another under Settings › Email."
)
SVARSVAG_SKAL = (
    "Svaren har ingenstans att ta vägen. Koppla en inkorg eller ange en adress för svaren "
    "under Inställningar › Mejl."
)
SVARSVAG_SKAL_EN = (
    "Replies have nowhere to go. Connect a mailbox or give an address for replies under Settings › Email."
)
AVSANDARE_OKAND_SKAL = "Avsändaren gick inte att läsa just nu. Utskicket prövas igen."
AVSANDARE_OKAND_SKAL_EN = "The sender could not be read right now. The email will be tried again."
#: Så länge prövas en post vars avsändare inte går att läsa innan den stoppas,
#: räknat från det första misslyckade försöket. Förut köades den om utan slut
#: (granskningen av P2 2026-12-05, fynd 9), sedan stoppades den efter 30 varv,
#: alltså efter en halvtimmes databasavbrott (andra rättningsrundan 2026-12-06).
AVSANDARE_OKAND_TIMMAR = 24
AVSANDARE_OKAND_STOPP_SKAL = (
    "Avsändaren har inte gått att läsa på länge, så utskicket är stoppat. "
    "Kontrollera Inställningar › Mejl och godkänn utkastet igen."
)
AVSANDARE_OKAND_STOPP_SKAL_EN = (
    "The sender could not be read for a long time, so the email is stopped. "
    "Check Settings › Email and approve the draft again."
)
SNAJPADRESS_TAK_SKAL = (
    "Dagens gemensamma tak för utskick från Snajp-adresser är nått. Mejlet går i tur och ordning nästa vardag."
)
SNAJPADRESS_TAK_SKAL_EN = (
    "Today's shared limit for emails from Snajp addresses is reached. The email goes out in turn the next weekday."
)
#: Avsändarens spärrar som gäller kunden och inte posten: håller en av dem en
#: post håller den varje post i kundens kö. Sändaren för godkända utkast
#: stannar kundens varv vid den första (granskningen av P2 2026-12-05, fynd 11),
#: och listan visar skälet på det godkända utkastet (utkaststatus.harled).
AVSANDARE_HALLER = frozenset({"snajpadress_dagstak", "mejlval", "avsandare", "avsandare_okand"})

#: Spärren som höll den senaste posten i det här anropet (process_godkanda läser den).
_SENASTE_REGEL: ContextVar[str | None] = ContextVar("senaste_sparr", default=None)
#: Har posten som behandlas just nu en plats under dagstaket? None utanför
#: _process_due_item, vars ram lämnar tillbaka platsen: utanför ramen tas ingen.
_RESERVERAD: ContextVar[bool | None] = ContextVar("snajptak_reserverad", default=None)
_SNAJPTAK_LAS = asyncio.Lock()
_snajp_reserverade = 0


async def _reservera_snajputskick(storage: Storage, now: datetime) -> bool:
    """Tar en plats under dagens gemensamma tak för Snajp-adresser, eller
    svarar False när taket är nått. Kontrollen och uppräkningen sker under
    samma lås, och platser som tagits men ännu inte skickats räknas med: två
    samtidiga utskick kan inte båda ta dagens sista plats (fynd 11). Platsen
    lämnas tillbaka av `_process_due_item` när posten är behandlad: skickad
    räknas den sedan i databasen, annars är den fri igen. Gäller en process;
    fler repliker kräver ett delat lås (samma som _korningslas)."""
    global _snajp_reserverade
    midnatt = now.astimezone(STOCKHOLM).replace(hour=0, minute=0, second=0, microsecond=0)
    async with _SNAJPTAK_LAS:
        skickade = await storage.snajpadress_skickade(avsandarval.avsandardoman() or "", midnatt)
        if skickade + _snajp_reserverade >= avsandarval.dagstak():
            return False
        _snajp_reserverade += 1
    _RESERVERAD.set(True)
    return True


def _slapp_snajputskick() -> None:
    global _snajp_reserverade
    _snajp_reserverade = max(0, _snajp_reserverade - 1)
    _RESERVERAD.set(False)


_AVSANDARSKAL_EN = {
    MEJLVAL_SKAL: MEJLVAL_SKAL_EN,
    AVSANDARE_SKAL: AVSANDARE_SKAL_EN,
    SVARSVAG_SKAL: SVARSVAG_SKAL_EN,
    AVSANDARE_OKAND_SKAL: AVSANDARE_OKAND_SKAL_EN,
    SNAJPADRESS_TAK_SKAL: SNAJPADRESS_TAK_SKAL_EN,
}


async def _anmal_stopp(
    storage: Storage, tenant_id: str, item: dict, regel: object, orsak: object, now: datetime
) -> dict:
    """Ett stopp vars skäl står i beredskap.SPARR_KRAV når Snajp som ett
    plattformsärende (planen 2026-12-04, P4; app/leads/stoppat_utskick.py).
    Högst en gång per köpost och dygn: en post som köas om varje varv bär
    `stopp_anmalt` (dagen och kravet) och räknar inte upp ärendet varje
    minut. Anteckningen returneras för köpostens gate_checks. Kastar aldrig."""
    from . import stoppat_utskick
    from .beredskap import krav_for

    par = krav_for(regel, orsak)
    if par is None:
        return {}
    marke = stoppat_utskick.markning(now, par.krav)
    # _grindar och inte item["gate_checks"]: Postgres ger jsonb som text, och en
    # anropare med en rad direkt ur kön hade fått AttributeError (granskningen 2026-12-06).
    if _grindar(item).get("stopp_anmalt") != marke:
        await stoppat_utskick.anmal(storage, tenant_id, regel, orsak, now=now)
    return {"stopp_anmalt": marke}


def _tid_ur(varde: object) -> datetime | None:
    """En tidpunkt ur köpostens anteckningar (ISO-text eller datetime), med tidszon."""
    if isinstance(varde, datetime):
        return varde if varde.tzinfo else varde.replace(tzinfo=timezone.utc)
    try:
        tid = datetime.fromisoformat(str(varde))
    except (TypeError, ValueError):
        return None
    return tid if tid.tzinfo else tid.replace(tzinfo=timezone.utc)


async def avsandarens_sparr(
    storage: Storage, tenant_id: str, trad_id: str | None = None, *, now: datetime | None = None,
    reservera: bool = False,
) -> tuple[GuardBeslut | None, avsandarval.Val | None]:
    """Spärren som gäller avsändaren, och avsändaren själv.

    Prövas på varje väg ett utskick kan ta: sändaren, Godkänn och skicka (innan
    något skrivs) och köläggningen. Går avsändaren inte att läsa köas mejlet om:
    en spärr som inte går att pröva får inte släppa igenom, och aldrig till
    plattformens adress."""
    try:
        val = await avsandarval.valj(storage, tenant_id, trad_id=trad_id)
    except Exception:  # noqa: BLE001
        logger.exception("Avsändaren gick inte att läsa för %s", tenant_id)
        return GuardBeslut(SG_KOLA_OM, "avsandare_okand", AVSANDARE_OKAND_SKAL), None
    if val.hinder == avsandarval.HINDER_MEJLVAL:
        return GuardBeslut(SG_BLOCKERA, "mejlval", MEJLVAL_SKAL), val
    if val.hinder == avsandarval.HINDER_SVARSVAG:
        return GuardBeslut(SG_BLOCKERA, "avsandare", SVARSVAG_SKAL, orsak="svarsvag"), val
    if val.hinder is not None or not val.fran_adress:
        return GuardBeslut(SG_BLOCKERA, "avsandare", AVSANDARE_SKAL, orsak="saknas"), val
    if val.fran_snajpdoman:
        # Det gemensamma taket för Snajp-adresser (tillägg A punkt 8).
        nu = now or datetime.now(timezone.utc)
        midnatt = nu.astimezone(STOCKHOLM).replace(hour=0, minute=0, second=0, microsecond=0)
        try:
            if reservera and _RESERVERAD.get() is not None:
                # Sändaren: platsen tas här och lämnas tillbaka när posten är behandlad.
                inom = await _reservera_snajputskick(storage, nu)
            else:
                inom = await storage.snajpadress_skickade(avsandarval.avsandardoman() or "", midnatt) < avsandarval.dagstak()
        except Exception:  # noqa: BLE001
            logger.exception("Taket för Snajp-adresser gick inte att läsa")
            return GuardBeslut(SG_KOLA_OM, "avsandare_okand", AVSANDARE_OKAND_SKAL), val
        if not inom:
            return GuardBeslut(SG_KOLA_OM, "snajpadress_dagstak", SNAJPADRESS_TAK_SKAL), val
    return None, val


#: Mötets bekräftelse som inte längre håller (planen 2026-12-04, del E): tiden
#: har passerat, mötet är avbokat eller deltagaren saknas. Mejlet lovar en
#: kalenderinbjudan och går därför inte ut utan den.
MOTE_REGEL = "mote_bekraftelse"
MOTE_SKAL = (
    "Mötestiden i utkastet går inte längre att bekräfta, så kalenderinbjudan skickas inte. "
    "Läs konversationen och skriv om svaret."
)
MOTE_SKAL_EN = (
    "The meeting time in the draft can no longer be confirmed, so no calendar invitation is sent. "
    "Read the conversation and rewrite the reply."
)


#: Dagen utkastet föreslår har passerat eller pekar på fel vecka (Sebbe
#: 2026-12-13): "på tisdag nästa vecka" skrevs i en annan vecka än den här.
DAG_REGEL = "inaktuell_dag"
DAG_SKAL = (
    "Utkastet föreslår en dag som inte längre stämmer. Ändra dagen eller välj Skriv om, och skicka sedan."
)
DAG_SKAL_EN = "The draft suggests a day that is no longer right. Change the day or choose Rewrite, then send."


def skrivet_fore_svaret(thread: dict | None, message: dict | None, godkant: dict | None) -> bool:
    """Skrevs det väntande utkastet före leadets senaste svar, utan att en
    människa godkänt det efter svaret?

    Granskningen 2026-11-29 (luckorna A, B och D): en godkänd uppföljning gick
    ut efter ett svar när svaret fick inget svarsutkast (fråga, invändning,
    grundningsgrinden), när klassningen föll, eller när svaret kom medan
    uppföljningen skrevs. Varje sådan väg slutar här, i sändvägen, oavsett var
    luckan uppströms sitter.

    Släpps igenom: ett utkast skapat efter svaret (svaret på svaret, Skriv om)
    och ett godkännande gjort efter svaret (en människa har sett svaret och
    sagt ja igen, till exempel efter ett autosvar). Utan skapandetid är det
    inte visat att utkastet skrevs efter svaret: då hålls det (fail-closed)."""
    from .utkaststatus import _tid

    svarat = _tid((thread or {}).get("last_inbound_at"))
    if svarat is None:
        return False
    skapat = _tid((message or {}).get("created_at"))
    if skapat is not None and skapat > svarat:
        return False
    godkant_at = _tid((godkant or {}).get("godkand_at"))
    return not (godkant_at is not None and godkant_at > svarat)


#: Provperioden är två månader (Anton 2026-11-30). Ett utkast som nämner en
#: provperiod på tre månader skickas inte förrän texten ändrats, inte heller
#: med ett godkännande: utkasten i kön skrevs medan erbjudandet löd tre
#: månader, och inget av dem får gå ut som det står.
PROVPERIOD_REGEL = "provperiod_tre_manader"
PROVPERIOD_SKAL = (
    "Utkastet nämner en provperiod på tre månader. Provperioden är två månader: "
    "ändra texten, så går utkastet att skicka."
)
PROVPERIOD_SKAL_EN = (
    "The draft mentions a three-month trial. The trial is two months: "
    "change the text and the draft can be sent."
)


def provperiodens_kunder() -> frozenset[str]:
    ra = os.environ.get("PROVPERIOD_SPARR_KUNDER", PROVPERIOD_KUNDER_STANDARD)
    return frozenset(del_.strip() for del_ in ra.split(",") if del_.strip())


async def haller_gammal_provperiod(storage: Storage, tenant_id: str, message: dict | None) -> bool:
    """Ska utkastet hållas för att det nämner tre månaders provperiod?
    Texten prövas först, så att kunden bara slås upp när det behövs."""
    if not message or not namner_tre_manaders_provperiod(message.get("subject"), message.get("body")):
        return False
    kunder = provperiodens_kunder()
    if "*" in kunder:
        return True
    tenant = await storage.get_tenant(tenant_id) or {}
    return bool(tenant.get("slug")) and tenant["slug"] in kunder


#: Utskicken 2026-12-11 och 2026-12-18 (Sebbe): ämnesrader ur den fasta
#: listan till bolag de inte stämde för, och B-mejl som bara var frågan, utan
#: ett ord om vad Iris är. Utkasten i kön skrevs så, och inget av dem får gå
#: ut som det står, inte heller med ett godkännande: skapa om utkastet.
AMNE_REGEL = "gammal_amnesrad_eller_form"
AMNE_SKAL = (
    "Utkastet skrevs med en ämnesrad ur den gamla listan eller utan att förklara vad agenten är. "
    "Skapa om utkastet, eller ändra ämnesraden och texten, så går det att skicka."
)
AMNE_SKAL_EN = (
    "The draft was written with a subject line from the old list or without explaining what the agent is. "
    "Recreate the draft, or change the subject and text, and it can be sent."
)


def amnesparrens_kunder() -> frozenset[str]:
    ra = os.environ.get("AMNESPARR_KUNDER", PROVPERIOD_KUNDER_STANDARD)
    return frozenset(del_.strip() for del_ in ra.split(",") if del_.strip())


def gammal_amnesrad_eller_form(message: dict | None, *, forsta: bool) -> bool:
    """Är utkastets ämnesrad en ur den gamla listan, talar mejlet om
    mottagaren i tredje person, eller är det ett första B-mejl utan stycket om
    vad agenten är? Bara texten; kunden prövas av
    anroparen. `forsta`: inget utgående mejl har skickats i tråden än (en
    uppföljning är kort med flit och prövas bara på ämnesraden)."""
    from . import amnesrad, utkaststruktur

    if not message or message.get("kampanj_id"):
        return False
    if amnesrad.ar_utfasat(str(message.get("subject") or "")):
        return True
    body = str(message.get("body") or "")
    # Sebbe 2026-12-18 (Björkö Bygg): mottagaren i tredje person ("X arbetar
    # med …") går aldrig ut, inte heller i en uppföljning.
    from . import stilkontroll

    if stilkontroll.tredje_person(body):
        return True
    if not forsta or not utkaststruktur.ar_b(body):
        return False
    return not any(utkaststruktur.har_presentation(body, p) for p in ("Iris", "Supportagenten"))


async def haller_gammal_amnesrad(storage: Storage, tenant_id: str, message: dict | None) -> bool:
    """Ska utkastet hållas för att det skrevs i den gamla formen? Texten prövas
    först utan databasen; kunden och trådens skickade mejl slås bara upp när
    texten kan vara den gamla formen."""
    from . import utkaststruktur

    if not message or message.get("kampanj_id"):
        return False
    body = str(message.get("body") or "")
    gammal_b = utkaststruktur.ar_b(body) and not any(
        utkaststruktur.har_presentation(body, p) for p in ("Iris", "Supportagenten")
    )
    if not gammal_amnesrad_eller_form(message, forsta=gammal_b):
        return False
    kunder = amnesparrens_kunder()
    if "*" not in kunder:
        tenant = await storage.get_tenant(tenant_id) or {}
        if not (tenant.get("slug") and tenant["slug"] in kunder):
            return False
    if gammal_amnesrad_eller_form(message, forsta=False):
        return True  # ämnesraden ensam räcker, också i en uppföljning
    return await _outbound_sent_count(storage, tenant_id, str(message.get("thread_id") or "")) == 0


async def haller_fore_snajpform(storage: Storage, tenant_id: str, message: dict | None) -> bool:
    """Ska Snajps första mejl hållas för att det inte är skrivet i Snajps egna
    form (Sebbe 2026-12-18, kväll: "Alla utskick som Iris … har gjort ska
    ändras")? Bara Snajps egna avsändare, bara ett första mejl till någon som
    inte skrivit till oss (ett svar i ett samtal har sin egen form), aldrig en
    kampanj. Texten prövas först; databasen bara när den kan hållas."""
    from . import utkaststruktur

    if not message or message.get("kampanj_id"):
        return False
    if utkaststruktur.ar_snajpform(str(message.get("body") or "")):
        return False
    if not await utkaststruktur.ar_snajps(storage, tenant_id):
        return False
    thread_id = str(message.get("thread_id") or "")
    trad = await storage.get_outreach_thread(tenant_id, thread_id) if thread_id else None
    # Bara struktur A (Sebbe 2026-12-18, kväll): B och egna upplägg rörs inte.
    if not trad or trad.get("last_inbound_at") or trad.get("struktur") not in (None, "a"):
        return False
    return await _outbound_sent_count(storage, tenant_id, thread_id) == 0


def _grindar(item: dict | None) -> dict:
    """Köpostens gate_checks som dict (Postgres ger jsonb som sträng)."""
    from .utkaststatus import _grind

    return _grind((item or {}).get("gate_checks"))


def _sandfel_ur(item: dict | None) -> dict:
    return {k: v for k, v in _grindar(item).items() if k.startswith("sandfel_")}


def nasta_forsok(gate_checks: dict) -> datetime | None:
    """När en köpost med bokförda sändfel tidigast prövas igen: 1, 2, 4, 8,
    16 och sedan 30 minuter efter det senaste felet. None utan sändfel."""
    from .utkaststatus import _tid

    antal = int(gate_checks.get("sandfel_antal") or 0)
    tid = _tid(gate_checks.get("sandfel_senast"))
    if antal < 1 or tid is None:
        return None
    # 2 ** 5 är redan över taket; större exponenter räknas aldrig ut.
    return tid + timedelta(minutes=min(2 ** min(antal - 1, 5), _PAUS_TAK_MINUTER))


def _ar_avvisat(fel: Exception) -> bool:
    if isinstance(fel, SandningAvvisad):
        return fel.status_code in _AVVISANDE_STATUS
    # Sändarnas egen adresskontroll (ResendMailer, SmtpMailer) kastar ValueError.
    return isinstance(fel, ValueError)


async def process_due_item(
    storage: Storage,
    tenant_id: str,
    item: dict,
    provider: SendProvider,
    *,
    now: datetime,
    godkant: dict | None = None,
) -> str:
    """Kör `_process_due_item` under postens sändlås, och bara om posten
    fortfarande väntar när låset är taget ('redan_hanterad' annars)."""
    nyckel = str(item.get("id"))
    # Låsen städas inte: ett lås per skickad post och process är bytes, och
    # en städning mellan släpp och nästa väntares tag hade öppnat luckan igen.
    async with sandlas(nyckel):
        farsk = await storage.get_send_queue_item(tenant_id, nyckel) if item.get("id") else None
        if farsk is not None and farsk.get("status") not in _SANDBARA:
            return "redan_hanterad"
        aktuell = farsk or item
        # Ett utskick som nyss misslyckats väntar ut sin paus (nasta_forsok).
        paus_till = nasta_forsok(_grindar(aktuell))
        if paus_till is not None and now < paus_till:
            return "requeued"
        return await _process_due_item(
            storage, tenant_id, {**item, "gate_checks": aktuell.get("gate_checks")},
            provider, now=now, godkant=godkant,
        )


async def _process_due_item(
    storage: Storage,
    tenant_id: str,
    item: dict,
    provider: SendProvider,
    *,
    now: datetime,
    godkant: dict | None = None,
    direkt: bool = False,
    takt: bool = False,
) -> str:
    """Behandlar posten med en egen ram för dagstaket (andra rättningsrundan
    2026-12-06): varje sändväg går hit (sändaren genom process_due_item,
    Godkänn och skicka, Skicka nu, körningens och kampanjens utskick och
    konversationens svar genom skicka_godkant), och en plats under dagstaket
    som posten tagit lämnas alltid tillbaka här. Skickad räknas den i
    databasen, stoppad eller fallen är den fri igen."""
    reserverad = _RESERVERAD.set(False)
    try:
        return await _behandla_post(
            storage, tenant_id, item, provider, now=now, godkant=godkant, direkt=direkt, takt=takt,
        )
    finally:
        if _RESERVERAD.get():
            _slapp_snajputskick()
        _RESERVERAD.reset(reserverad)


async def _behandla_post(
    storage: Storage,
    tenant_id: str,
    item: dict,
    provider: SendProvider,
    *,
    now: datetime,
    godkant: dict | None = None,
    direkt: bool = False,
    takt: bool = False,
) -> str:
    """Returnerar 'sent' | 'requeued' | 'blocked' | 'awaiting_review' | 'sandfel'.

    `takt` (Godkänn och skicka, 2026-11-16): har kunden skickat för mindre än
    TAKT_SEKUNDER sedan står utkastet kvar som godkänt, och sändaren tar det i
    tur och ordning. Prövas sist, när alla spärrar sagt ja, så att ett stopp
    eller ett nått tak alltid är det granskaren får höra.

    'sandfel': mejltjänsten tog inte emot utskicket just nu. Posten står kvar
    som köad och prövas igen efter en paus (se MAX_SANDFORSOK).

    `direkt` (Skicka nu ur kön, Anton 2026-10-10): sändfönstret (tidsgrinden
    och regel 5a) gäller inte; språkgrinden och övriga spärrar gör det.

    `godkant` (2026-10-07): en människa har godkänt just det här utkastet i
    granskningskön. Då är autonominivån redan besvarad — det är människan
    nivån lämnar över till — men tidsgrinden (INV-TIME-001), språkgrinden
    och alla sex sändspärrarna körs som vanligt. Godkännandet följer med i
    varje statusskrivning, så att ett utkast som väntar på sändfönstret
    fortfarande är godkänt när fönstret öppnar."""

    # Bokförda sändfel följer med varje statusskrivning utom 'sent': ett
    # stängt sändfönster däremellan får inte börja om räkningen.
    tidigare_sandfel = _sandfel_ur(item)

    async def satt_status(*, status: str, gate_checks: dict, behall_sandfel: bool = True) -> None:
        await storage.update_send_queue_status(
            tenant_id, item["id"], status=status,
            gate_checks={**(tidigare_sandfel if behall_sandfel else {}), **gate_checks, **(godkant or {})},
        )
    thread = await storage.get_outreach_thread(tenant_id, item["thread_id"])
    message = (
        await storage.get_pending_outreach_message(tenant_id, item["thread_id"]) if thread else None
    )
    decision = decide_send_action(now=now, thread=thread, message=message)
    # Möteslogistik som Iris köat utan granskning (del G1): slaget, annars None.
    from . import motesautomatik

    automatiskt = None if godkant else motesautomatik.slag_for(message)
    if direkt and decision.action == "requeue":
        # Bara tidsgrinden ger requeue; språkgrinden prövas här i stället.
        from .send_decision import LanguageGateError, SendDecision, check_send_gate

        try:
            check_send_gate(
                language_state=thread.get("language_state", "sv"),
                humanizer_variant=message.get("humanizer_variant"),
            )
            decision = SendDecision("send", "Skicka nu: en människa valde att skicka utanför sändfönstret")
        except LanguageGateError as fel:
            decision = SendDecision("block", str(fel))

    # Testläget (app/testlage.py, Anton 2026-12-03): en kund i testläge
    # skickar ingenting, vem eller vad som än köat utkastet (kön,
    # autopiloten, ett godkännande). Ett utkast som skrevs under testläget går
    # inte heller ut av sig självt när läget lyfts. Posten går till granskning
    # och godkännandet följer inte med: efter ett lyft krävs ett nytt ja.
    if decision.action in ("send", "requeue"):
        from .. import testlage

        hall = await testlage.halls_vid_sandning(storage, tenant_id, message=message, godkant=godkant)
        if hall is not None:
            regel, skal, skal_en = hall
            # Testläget är ett krav i SPARR_KRAV och når Snajp (granskningen
            # 2026-12-06, S1); ett utkast från före lyftet är inget krav.
            anmalt = await _anmal_stopp(storage, tenant_id, item, regel, None, now)
            await storage.update_send_queue_status(
                tenant_id, item["id"], status="awaiting_review",
                gate_checks={
                    "decision": decision.reason,
                    "send_guard_regel": regel,
                    "send_guard_skal": skal,
                    "send_guard_skal_en": skal_en,
                    **anmalt,
                },
            )
            logger.info("Utkast %s hålls av testläget (%s).", item.get("id"), regel)
            if automatiskt:
                await motesautomatik.lamna_over(storage, tenant_id, thread=thread, skal=[f"sparr:{regel}"])
            return "awaiting_review"

    # Avsändaren (planen 2026-12-04 P2, tillägg A): utan gjort mejlval eller
    # utan avsändare går ingenting ut, och aldrig från plattformens adress.
    # Posten står kvar i kön med skälet och går ut när valet är gjort
    # (stegspecens Agentens val 3): inget försvinner, och ett ja från en
    # människa tappas inte. Iris egen möteslogistik väntar aldrig ut en
    # spärr (del G1): den blir ett utkast för en människa.
    avsandaren: avsandarval.Val | None = None
    if decision.action in ("send", "requeue"):
        sparr, avsandaren = await avsandarens_sparr(
            storage, tenant_id, item["thread_id"], now=now, reservera=decision.action == "send"
        )
        forsok: dict = {}
        if sparr is not None and sparr.regel == "avsandare_okand" and sparr.atgard == SG_KOLA_OM:
            # Räknas per post i tid från det första misslyckade försöket; efter
            # AVSANDARE_OKAND_TIMMAR stoppas posten med ett skäl som syns.
            sedan = _tid_ur((item.get("gate_checks") or {}).get("avsandare_okand_sedan")) or now
            forsok = {"avsandare_okand_sedan": sedan.isoformat()}
            if now - sedan >= timedelta(hours=AVSANDARE_OKAND_TIMMAR):
                sparr = GuardBeslut(
                    SG_BLOCKERA, "avsandare_okand", AVSANDARE_OKAND_STOPP_SKAL, skal_en=AVSANDARE_OKAND_STOPP_SKAL_EN
                )
        if sparr is not None and (sparr.atgard == SG_BLOCKERA or decision.action == "send"):
            status = "blocked" if forsok and sparr.atgard == SG_BLOCKERA else "queued"
            anmalt = await _anmal_stopp(storage, tenant_id, item, sparr.regel, sparr.orsak, now)
            if automatiskt:
                status = "awaiting_review"
                await motesautomatik.lamna_over(storage, tenant_id, thread=thread, skal=[f"sparr:{sparr.regel}"])
            await satt_status(
                status=status,
                gate_checks={
                    "decision": decision.reason,
                    "send_guard_regel": sparr.regel,
                    "send_guard_skal": sparr.skal,
                    "send_guard_skal_en": sparr.skal_en or _AVSANDARSKAL_EN.get(sparr.skal, sparr.skal),
                    **({"send_guard_orsak": sparr.orsak} if sparr.orsak else {}),
                    **forsok,
                    **anmalt,
                },
            )
            logger.info("Avsändarens spärr %s höll %s: %s", sparr.regel, item.get("id"), sparr.skal)
            _SENASTE_REGEL.set(sparr.regel)
            return {"awaiting_review": "awaiting_review", "blocked": "blocked"}.get(status, "requeued")

    # Spärren före svaret (Anton 2026-11-29): har leadet svarat efter att
    # utkastet skrevs går det inte ut automatiskt. Före autonomin och de sex
    # spärrarna, och också när tidsgrinden bara skjuter upp, så att kunden ser
    # skälet direkt. Godkännandet följer inte med: ett nytt ja krävs, och
    # Godkänn och skicka ger det (skicka_godkant sätter godkand_at nu).
    if decision.action in ("send", "requeue") and skrivet_fore_svaret(thread, message, godkant):
        await storage.update_send_queue_status(
            tenant_id, item["id"], status="awaiting_review",
            gate_checks={
                "decision": decision.reason,
                "send_guard_regel": FORE_SVARET_REGEL,
                "send_guard_skal": FORE_SVARET_SKAL,
                "send_guard_skal_en": FORE_SVARET_SKAL_EN,
            },
        )
        logger.info("Utkast %s skrevs före leadets svar; till granskning.", item.get("id"))
        return "awaiting_review"

    # Provperioden är två månader (Anton 2026-11-30): ett utkast som nämner tre
    # går inte ut, vare sig det är godkänt eller inte, förrän texten ändrats.
    # Godkännandet följer inte med, så att den som ändrat texten säger ja till
    # den nya lydelsen.
    if decision.action in ("send", "requeue") and await haller_gammal_provperiod(storage, tenant_id, message):
        await storage.update_send_queue_status(
            tenant_id, item["id"], status="awaiting_review",
            gate_checks={
                "decision": decision.reason,
                "send_guard_regel": PROVPERIOD_REGEL,
                "send_guard_skal": PROVPERIOD_SKAL,
                "send_guard_skal_en": PROVPERIOD_SKAL_EN,
            },
        )
        logger.info("Utkast %s nämner tre månaders provperiod; till granskning.", item.get("id"))
        return "awaiting_review"

    # Den gamla ämnesraden och B-formen utan presentation (Sebbe 2026-12-18):
    # samma väg som provperioden, och godkännandet följer inte med.
    if decision.action in ("send", "requeue") and (
        await haller_gammal_amnesrad(storage, tenant_id, message)
        or await haller_fore_snajpform(storage, tenant_id, message)
    ):
        await storage.update_send_queue_status(
            tenant_id, item["id"], status="awaiting_review",
            gate_checks={
                "decision": decision.reason,
                "send_guard_regel": AMNE_REGEL,
                "send_guard_skal": AMNE_SKAL,
                "send_guard_skal_en": AMNE_SKAL_EN,
            },
        )
        logger.info("Utkast %s har gammal ämnesrad eller form; till granskning.", item.get("id"))
        return "awaiting_review"

    # Andra anropsplatsen för autonomiregeln. Grinden vid köningen räcker inte:
    # ett item kan ha köats innan kunden sänkte sin nivå, och det som ligger i
    # kön ska då stoppas — inte skickas för att det hann bli godkänt av en
    # regel som gällde igår.
    #
    # sequence_index räknas ur trådens redan skickade utgående meddelanden.
    if decision.action == "send" and not godkant:
        sent_before = await _outbound_sent_count(storage, tenant_id, item["thread_id"])
        settings = await storage.get_agent_settings(tenant_id, agent_type="leads")
        if allowed_action(settings.get("autonomy"), sent_before) != "send":
            await satt_status(status="awaiting_review",
                gate_checks={
                    "decision": decision.reason,
                    "autonomy": normalize(settings.get("autonomy")),
                    "held": "autonominivån tillåter inte utskick av det här steget",
                },
            )
            return "awaiting_review"

    # Möteslogistik som Iris köat själv (del G1): regeln prövas igen här,
    # eftersom brytaren, nivån eller värdens kalender kan ha ändrats medan
    # utkastet låg i kön. Ett nej gör det till ett utkast med en notis.
    if decision.action == "send" and automatiskt:
        motesbeslut = await motesautomatik.vid_utskick(storage, tenant_id, thread=thread, message=message)
        if not motesbeslut.skickas:
            sv, en = motesautomatik.SKAL["motesautomatik"]
            await satt_status(status="awaiting_review",
                gate_checks={
                    "decision": decision.reason,
                    "send_guard_regel": "motesautomatik",
                    "send_guard_skal": sv,
                    "send_guard_skal_en": en,
                    "motesautomatik": list(motesbeslut.skal),
                },
            )
            await motesautomatik.lamna_over(storage, tenant_id, thread=thread, skal=motesbeslut.skal)
            return "awaiting_review"

    if decision.action == "send":
        # DEL 2.3: de sex spärrarna. De körs SIST, direkt före provider.send(),
        # därför att det är den enda punkt där allt är känt samtidigt —
        # mottagaren, den färdiga texten, klockan och tenantens historik.
        #
        # En guard som körts vid köningen hade dömt på gårdagens sanning: en
        # mottagare kan ha avregistrerat sig medan utkastet låg i kön.
        guard = await _kor_send_guard(storage, tenant_id, thread, message, now=now, direkt=direkt)
        # Regel 6 kräver att en människa granskar de tre första utskicken. Ett
        # godkänt utkast ÄR den granskningen; alla andra spärrar gäller.
        granskat = godkant and guard.regel == "6_granskningsko"
        if guard.atgard != SG_SKICKA and not granskat:
            status = {
                SG_BLOCKERA: "blocked",
                SG_GRANSKA: "awaiting_review",
                SG_KOLA_OM: "queued",
            }[guard.atgard]
            if automatiskt:
                # Del G1: en spärr (sändtaket, takten, Kontakta inte …) gör
                # Iris egen möteslogistik till ett utkast för en människa, med
                # notis. Den väntar aldrig ut ett tak för att gå senare.
                status = "awaiting_review"
                await motesautomatik.lamna_over(
                    storage, tenant_id, thread=thread, skal=[f"sparr:{guard.regel}"]
                )
            await satt_status(status=status,
                gate_checks={
                    "decision": decision.reason,
                    "send_guard_regel": guard.regel,
                    "send_guard_skal": guard.skal,
                    # Skälet på engelska, som de nyare spärrarna: de sex
                    # spärrarna bär det (send_guard.py), schemaläggarens egna
                    # äldre spärrar ännu inte.
                    **({"send_guard_skal_en": guard.skal_en} if guard.skal_en else {}),
                    # Underorsaken (regel 1 och 2): paret slås upp i
                    # beredskap.SPARR_KRAV, så att ytan kan peka på fältet
                    # som åtgärdar stoppet (P1) och P4 vet vad som blir ärende.
                    **({"send_guard_orsak": guard.orsak} if guard.orsak else {}),
                    # P4: ett stopp som beror på kundens uppgifter når Snajp.
                    **(await _anmal_stopp(storage, tenant_id, item, guard.regel, guard.orsak, now)),
                },
            )
            logger.info(
                "send_guard %s stoppade %s: %s", guard.regel, item.get("id"), guard.skal
            )
            return {
                "blocked": "blocked",
                "awaiting_review": "awaiting_review",
                "queued": "requeued",
            }[status]
        if takt and await for_tatt(storage, tenant_id, now=now):
            await satt_status(
                status="queued",
                gate_checks={"decision": decision.reason, "send_guard_regel": "takt", "send_guard_skal": TAKT_SKAL},
            )
            return "requeued"

        # HTML-delen renderas ur den GRANSKADE texten i sändögonblicket —
        # signaturens logotyp finns bara där (app/leads/signatur.py). Mjukt
        # kontrakt som i email_pipeline/sender.py: bara providers som tar
        # `html` får den; testernas fejkproviders med smala signaturer berörs
        # inte, och textdelen är alltid exakt send_queue.body.
        import inspect

        # Avsändaren är kundens kopplade inkorg och inkorgen kan själv skicka
        # (Buddy 2026-12-08): mejlet går genom den, från dess egen adress
        # (inkorg_sandning.py). Utan inkorg är sändaren den vanliga.
        if avsandaren is not None and avsandaren.inkorg_id:
            from . import inkorg_sandning

            try:
                provider = await inkorg_sandning.sandare_for(storage, tenant_id, avsandaren.inkorg_id, provider)
            except RuntimeError as fel:
                await satt_status(status="queued", gate_checks={"decision": decision.reason, "sandfel_skal": str(fel)[:300]})
                return "sandfel"

        extra: dict = {}
        params = inspect.signature(provider.send).parameters
        har_kwargs = any(p.kind == inspect.Parameter.VAR_KEYWORD for p in params.values())
        sig = await for_trad_id(
            storage, tenant_id, item["thread_id"],
            await storage.get_agent_settings(tenant_id, agent_type="leads"), trad=thread,
        )
        # Varje mejl bär HTML-delen med signaturen och logotypen, också trådens
        # första (Anton 2026-11-23). Mellan 2026-10-24 och dess gick det första
        # som ren text, på antagandet att bild och HTML skickade kalla mejl
        # till skräpposten. Antagandet mättes aldrig: diagnosen den dagen
        # säger själv "en slutsats, inte en mätning", och det den pekade ut
        # som huvudorsak var volymdubbleringen. Beslutet: docs/BESLUT.md.
        # Också ett mejl utan signatur bär HTML-delen (Anton 2026-12-11): där
        # står foten finstilt med länktext. Som ren text gick den ut med nakna
        # adresser, lika stor som brödtexten.
        if "html" in params or har_kwargs:
            extra["html"] = bygg_signatur_html(message["body"], sig)
        # Taggarna kommer tillbaka i Resends webhook och pekar ut meddelandet
        # vars studs eller klagomål det gäller (api/sending_domains_api.py).
        if "tags" in params or har_kwargs:
            extra["tags"] = [
                {"name": "tenant", "value": str(tenant_id)},
                {"name": "meddelande", "value": str(message["id"])},
            ]
        # Avsändare och svarsadress (Sebbe 2026-10-07: svaren ska synas i
        # Leads › Inkorg). Förut gick utskicket från plattformens adress utan
        # Reply-To, så prospektets svar hamnade där och aldrig i kundens
        # synkade brevlåda — den inkorgen läser. Samma mjuka kontrakt som
        # email_pipeline/sender.py: bara providers som tar parametrarna.
        #
        # Sedan P2 (2026-12-05) är avsändaren alltid kundens egen, uttalad i
        # ss_avsandare och prövad ovan: en sändare som inte kan ta `from_email`
        # får aldrig ett kundutskick (INV-AVS-001). Testernas smala
        # fejksändare lämnar ingenting och får därför gå utan.
        assert avsandaren is not None and avsandaren.fran_adress, "avsändaren prövas före sändspärrarna"
        tar_avsandare = "from_email" in params or har_kwargs
        if getattr(provider, "levererar", False) and not tar_avsandare:
            raise RuntimeError("Sändaren tar ingen avsändare: ett kundutskick går aldrig från plattformens adress.")
        if tar_avsandare:
            extra.update({k: v for k, v in avsandaren.identitet().items() if k in params or har_kwargs})
        # Sändning, markering och status är tre steg. Ett avbrott mellan dem
        # får inte ge prospektet samma mejl två gånger (K5, 2026-11-09):
        # sändaren får meddelandets id att känna igen ett omtag på.
        if "idempotensnyckel" in params or har_kwargs:
            extra["idempotensnyckel"] = f"utskick-{message['id']}"
        # Trådningen (planen 2026-12-04, del E steg 1): ett mejl som svarar på
        # prospektet bär In-Reply-To och References ur svarets Message-ID, så
        # att det hamnar i samma tråd hos mottagaren. Ett första mejl eller en
        # uppföljning utan svar i tråden bär inga.
        if "headers" in params or har_kwargs:
            tradning = tradningsheaders(await storage.list_outreach_messages(tenant_id, item["thread_id"]))
            if tradning:
                extra["headers"] = tradning
            # List-Unsubscribe (RFC 8058, P3) bara här, där mottagaren är
            # leadet: ur den publika adressen och koden för samma mottagare,
            # aldrig ur mejlets text (granskningen 2026-12-06, M1).
            avregistrering = await _avregistreringshuvuden(storage, tenant_id, svarsadress.mottagare(thread))
            if avregistrering:
                extra["headers"] = {**(extra.get("headers") or {}), **avregistrering}
        # Mötets bekräftelse bär kalenderfilen (planen 2026-12-04, del E steg
        # 10). Bekräftelsen prövas igen precis före utskicket: håller den inte
        # (tiden har passerat, mötet är avbokat) går mejlet till granskning i
        # stället för att lova en inbjudan som inte finns.
        from . import moten

        if moten.inaktuell_dag(message, nu=now):
            await satt_status(
                status="awaiting_review",
                gate_checks={
                    "decision": decision.reason,
                    "send_guard_regel": DAG_REGEL,
                    "send_guard_skal": DAG_SKAL,
                    "send_guard_skal_en": DAG_SKAL_EN,
                },
            )
            return "awaiting_review"

        # Med värdens kalender kopplad (planen 2026-12-04, del F steg 7) går
        # inbjudan från värdens kalender i stället för som fil: utkastet säger
        # då att inbjudan kommer i ett eget mejl. Händelsen skapas FÖRE mejlet,
        # bakom samma spärrar (kalender/utskick.py), så att bekräftelsen bara
        # går ut när inbjudan faktiskt gått. Går den inte väntar mejlet på en
        # människa med skälet.
        kalenderinbjudan = None
        if moten.ar_motesutskick(message) and (message.get("mote_data") or {}).get("inbjudan") == "kalender":
            from ..kalender import utskick as kalenderutskick

            kalenderinbjudan = await kalenderutskick.fore_bekraftelse(
                storage, tenant_id, thread=thread, message=message, nu=now
            )
            if not kalenderinbjudan.ok:
                if automatiskt:
                    await motesautomatik.lamna_over(
                        storage, tenant_id, thread=thread, skal=[f"inbjudan:{kalenderinbjudan.regel}"]
                    )
                await satt_status(
                    status="awaiting_review",
                    gate_checks={
                        "decision": decision.reason,
                        "send_guard_regel": kalenderinbjudan.regel,
                        "send_guard_skal": kalenderinbjudan.skal,
                        "send_guard_skal_en": kalenderinbjudan.skal_en,
                    },
                )
                return "awaiting_review"
        elif moten.ar_motesutskick(message):
            kalenderfil = await moten.kalenderfil_for_utskick(
                storage, tenant_id, message=message,
                # Arrangören är avsändaren; en provider utan egen adress
                # (torrkörning, loggning) faller tillbaka på plattformens.
                # Arrangören är avsändaren: kundens egen adress, aldrig plattformens.
                arrangor_epost=str(avsandaren.fran_adress),
                arrangor_namn=str(avsandaren.fran_namn or ""),
                nu=now,
            )
            if kalenderfil is False or (kalenderfil is not None and not ("bilagor" in params or har_kwargs)):
                await satt_status(
                    status="awaiting_review",
                    gate_checks={
                        "decision": decision.reason,
                        "send_guard_regel": MOTE_REGEL,
                        "send_guard_skal": MOTE_SKAL,
                        "send_guard_skal_en": MOTE_SKAL_EN,
                    },
                )
                return "awaiting_review"
            if kalenderfil is not None:
                extra["bilagor"] = [kalenderfil]

        try:
            leverantorens_id = await provider.send(
                to=svarsadress.mottagare(thread) or "okänd",
                subject=message.get("subject", ""),
                body=message["body"],
                **extra,
            )
        except Exception as fel:  # noqa: BLE001 — ett sändfel bokförs, det fäller inte de andra
            antal = int(tidigare_sandfel.get("sandfel_antal") or 0) + 1
            avvisat = _ar_avvisat(fel)
            bokfort = {
                "decision": decision.reason,
                "sandfel_antal": antal,
                "sandfel_senast": now.isoformat(),
                "sandfel_teknik": f"{type(fel).__name__}: {str(fel)[:300]}",
            }
            logger.warning(
                "Utskick %s gick inte att skicka (försök %s, %s): %s",
                item.get("id"), antal, "avvisat" if avvisat else "tillfälligt",
                bokfort["sandfel_teknik"],
            )
            if avvisat or antal >= MAX_SANDFORSOK:
                await satt_status(
                    status="blocked",
                    gate_checks={
                        **bokfort,
                        "send_guard_regel": "leverans",
                        "send_guard_skal": SANDFEL_AVVISAT if avvisat else SANDFEL_GETT_UPP,
                    },
                )
                return "blocked"
            await satt_status(status="queued", gate_checks={**bokfort, "sandfel_skal": SANDFEL_TILLFALLIGT})
            return "sandfel"
        # Avsändaren mejlet faktiskt gick med och leverantörens id sparas på
        # meddelandet (migration 186): leadpanelen visar "Skickat från", och
        # id:t pekar ut mejlet hos leverantören vid en fråga om leveransen.
        await storage.mark_outreach_message_sent(
            tenant_id, message["id"], now, avsandare=avsandaren.sparas(leverantorens_id)
        )
        await satt_status(status="sent", gate_checks={"decision": decision.reason}, behall_sandfel=False)
        # Ett utskick som gått ut visar att kraven som stoppar alla utskick är
        # uppfyllda (och policylänken vid en personlig adress): kundens öppna
        # ärenden om stoppade utskick för dem stängs (P4, granskningen 2026-12-06 A3).
        from . import stoppat_utskick

        await stoppat_utskick.stang_uppfyllda(
            storage, tenant_id,
            [k for k in stoppat_utskick.STOPPKRAV if k != "policylank" or _ar_personlig(svarsadress.mottagare(thread))],
        )
        # Våra tidsförslag sparas och en bekräftelse gör mötet bekräftat först
        # när mejlet gått ut (del E steg 7 och 8). Kastar aldrig.
        if moten.ar_motesutskick(message):
            if automatiskt:
                # Händelsen i tråden: Iris skickade möteslogistiken själv (del G1).
                await motesautomatik.logga_skickat(storage, tenant_id, thread=thread, message=message, slag=automatiskt)
            await moten.vid_utskick(storage, tenant_id, thread=thread, message=message, nu=now)
            if kalenderinbjudan is not None:
                # Händelsens id och länk på mötet, efter bekräftelsen (moten.py skriver mötet).
                from ..kalender import utskick as kalenderutskick

                await kalenderutskick.efter_bekraftelse(storage, tenant_id, kalenderinbjudan)
        # Ett skickat första mejl gör bolaget Kontaktat — statusen sattes förut
        # bara för hand, och fliken Kontaktad stod tom fast mejlen gått ut.
        # Bara framåt: ett bolag som redan svarat eller bokat möte flyttas inte
        # tillbaka.
        if thread.get("prospect_id"):
            prospekt = await storage.get_prospect(tenant_id, thread["prospect_id"]) or {}
            if prospekt and (prospekt.get("status") or "new") in ("new", "researching", "ready"):
                await storage.update_prospect(tenant_id, thread["prospect_id"], status="contacted")
        if getattr(provider, "levererar", False) and not getattr(provider, "sparar_i_skickat", False):
            # Riktiga utskick passerar aldrig kundens eget mejlkonto (Resend/
            # SMTP) — kopian är det som gör att de syns i kundens "Skickat".
            # Efter statusskrivningarna med flit: kopian får aldrig påverka
            # eller fördröja 'sent', och kopiera_till_skickat kastar aldrig.
            from ..email_pipeline import skickatkopia

            await skickatkopia.kopiera_till_skickat(
                storage,
                tenant_id,
                till=svarsadress.mottagare(thread),
                amne=message.get("subject", ""),
                brodtext=message["body"],
                fran=avsandaren.fran_adress,
                syfte="leads",
                # Samma HTML-del och avsändarnamn som gick ut: utan dem visade
                # Skickat ett textmejl utan logga (Anton 2026-11-23).
                html=extra.get("html"),
                fran_namn=avsandaren.fran_namn or "",
            )
        return "sent"

    if decision.action == "block":
        await satt_status(status="blocked", gate_checks={"decision": decision.reason}
        )
        return "blocked"

    # requeue: status förblir 'queued' — fångas upp igen nästa gång fönstret är öppet.
    await satt_status(status="queued", gate_checks={"decision": decision.reason}
    )
    return "requeued"


async def _avregistreringshuvuden(storage: Storage, tenant_id: str, mottagare: str) -> dict[str, str]:
    """List-Unsubscribe för ett utskick till leadet: den publika adressen och
    avregistreringskoden för mottagaren (idempotent per kund och adress, samma
    kod som fotens länk när foten byggdes för samma adress). Inga huvuden utan
    adress eller när koden inte går att läsa: foten bär länken ändå, och ett
    huvud får aldrig stoppa utskicket."""
    from ..config import get_settings
    from .send_provider import avregistreringshuvuden

    bas = get_settings().publik_bas_url
    if not bas or "@" not in (mottagare or ""):
        return {}
    try:
        kod = await storage.avregistreringstoken(tenant_id, email=mottagare)
    except Exception:  # noqa: BLE001 — huvudet är ett tillägg till fotens länk
        logger.warning("Avregistreringskoden gick inte att läsa för %s; utskicket går utan List-Unsubscribe.", tenant_id)
        return {}
    return avregistreringshuvuden(bas, kod)


async def avbryt_utskick_for_prospekt(storage: Storage, tenant_id: str, prospect_id: str) -> int:
    """Ställer in leadets väntande utskick och kasserar osända utkast.

    Arkivera, ett avslutande samtalsutfall (ej intresserad, kontakta inte,
    möte) och Skapa om utkast går hit: inget som skrevs före beslutet får gå
    ut efter det. Returnerar antalet inställda köposter."""
    trad = await storage.find_outreach_thread(tenant_id, prospect_id=prospect_id)
    return await storage.cancel_pending_sends(tenant_id, trad["id"]) if trad else 0


#: Högst så många id:n i References. RFC 5322 sätter ingen gräns, men en
#: header som växer med varje svar i en lång tråd hjälper ingen mejlklient.
TRADNING_MAX_REFERENSER = 10


def tradningsheaders(meddelanden: list[dict]) -> dict[str, str] | None:
    """In-Reply-To och References för ett utgående mejl i tråden, eller None.

    In-Reply-To är det senaste inkomna svarets Message-ID (migration 178),
    References alla inkomna svars id:n i ordning (de senaste tio). Bara id:n i
    giltig form räknas; ett svar som registrerats utan Message-ID hoppas över.
    Finns inget svar med id är mejlet inte ett svar i en tråd hos mottagaren,
    och inga headers sätts."""
    from ..storage.base import giltigt_message_id

    idn = [
        mid
        for m in meddelanden
        if m.get("direction") == "inbound" and not m.get("autosvar")
        and (mid := giltigt_message_id(m.get("rfc_message_id")))
    ]
    if not idn:
        return None
    unika = list(dict.fromkeys(idn))[-TRADNING_MAX_REFERENSER:]
    return {"In-Reply-To": unika[-1], "References": " ".join(unika)}


def godkannande(item: dict) -> dict | None:
    """Godkännandet ur postens grindanteckningar, eller None."""
    gc = item.get("gate_checks") or {}
    if isinstance(gc, str):
        import json

        try:
            gc = json.loads(gc)
        except ValueError:
            return None
    if gc.get("approved_by") != "human":
        return None
    return {k: gc[k] for k in ("approved_by", "via", "godkand_at", "godkand_i") if k in gc}


def miljo(spegel: dict | None) -> str:
    """Den här miljöns namn: spegelns ('development') eller 'main'."""
    return str((spegel or {}).get("environment") or "main")


def skickas_har(item: dict, spegel: dict | None) -> bool:
    """Skickas posten från den här miljön? Den miljö där en människa godkände
    utkastet skickar det. Utan godkännande (autonoma utskick) och för
    godkännanden från före 2026-10-10, som saknar `godkand_i`, är det main.

    Sedan 2026-10-17 (Anton) är main sanningen och speglas till development
    (`lage = 'envags'`): development skickar då ingenting, för en spegelrad
    den skickade hade fått tillbaka main:s status vid nästa synk och kunnat
    gå ut igen. Körningar gjorda i development flyttas till main först."""
    if utskick_bara_i_main(spegel):
        return False
    godkant = godkannande(item) or {}
    return (godkant.get("godkand_i") or "main") == miljo(spegel)


def utskick_bara_i_main(spegel: dict | None) -> bool:
    """Development speglas från main (railway_synk.py efter första synken)."""
    return bool(spegel) and (spegel or {}).get("lage") == "envags"


async def _avsandaridentitet(storage: Storage, tenant_id: str, trad_id: str | None = None) -> dict:
    """from_email, from_name och reply_to för ett leadsutskick hos kunden.

    Avgörs av app/leads/avsandare.py (planen P2): produktens avsändare,
    annars kundens standard, annars kundens Snajp-adress. Finns ingen kastas
    `AvsandareSaknas`: ett kundutskick går aldrig från plattformens adress
    (INV-AVS-001). Sändaren själv prövar spärren före (`avsandarens_sparr`);
    den här är till för provmejlet och andra som behöver identiteten."""
    sparr, val = await avsandarens_sparr(storage, tenant_id, trad_id)
    if val is None or val.hinder is not None or not val.fran_adress:
        raise AvsandareSaknas(sparr.skal if sparr else AVSANDARE_SKAL, sparr)
    return val.identitet()


class AvsandareSaknas(RuntimeError):
    """Kunden har ingen avsändare att skicka från. `sparr` bär regel och orsak."""

    def __init__(self, skal: str, sparr: GuardBeslut | None = None) -> None:
        super().__init__(skal)
        self.sparr = sparr


class Godkannande(tuple):
    """Utfallet av Godkänn och skicka: `(utfall, skäl)`, och i `krav` paret ur
    beredskap.SPARR_KRAV för stoppet som fattades I ANROPET. Läses aldrig ur
    köpostens äldre anteckning: efter att kunden åtgärdat ett krav kunde nästa
    Godkänn annars svara med det gamla (granskningen av P1, 2026-12-05)."""

    krav: object = None
    #: Skälet på engelska när spärren bär ett (`send_guard_skal_en`), annars None.
    skal_en: str | None = None
    #: Spärren som höll posten (`send_guard_regel`), när en gjorde det.
    regel: str | None = None

    def __new__(
        cls, utfall: str, skal: str | None = None, krav: object = None, skal_en: str | None = None
    ) -> "Godkannande":
        obj = super().__new__(cls, (utfall, skal))
        obj.krav = krav
        obj.skal_en = skal_en
        return obj


async def skicka_godkant(
    storage: Storage, tenant_id: str, item_id: str, provider: SendProvider, *, now: datetime,
    direkt: bool = False,
) -> tuple[str, str | None]:
    """Granskarens "Godkänn och skicka" (2026-10-07): (utfall, skäl).

    Utfall: 'sent', 'requeued' (godkänt, väntar på sändfönstret 08–16
    vardagar), 'blocked'/'awaiting_review' (en sändspärr sa nej, skälet
    följer med), 'saknas' eller 'redan_hanterad'.

    En kund i testläge får 403 `testlage` (app/testlage.py) innan något läses
    eller skrivs: varje Godkänn och skicka, enskilt eller i mängd, går hit."""
    from fastapi import HTTPException

    from .. import testlage

    try:
        await testlage.kraev_ej_testlage(storage, tenant_id)
    except HTTPException as fel:
        # Testläget når Snajp som ett ärende (granskningen 2026-12-06, S1). Per
        # klick, som de andra nekade godkännandena: köposten skrivs inte här.
        if fel.status_code == 403:
            from . import stoppat_utskick

            await stoppat_utskick.anmal(storage, tenant_id, testlage.REGEL, None, now=now)
        raise
    # Hela läs-godkänn-skicka under postens sändlås: ett dubbelklick hade
    # annars läst 'awaiting_review', väntat ut det första anropet och sedan
    # skrivit tillbaka 'queued' över 'sent'.
    async with sandlas(str(item_id)):
        item = await storage.get_send_queue_item(tenant_id, item_id)
        if item is None:
            return Godkannande("saknas")
        if item.get("status") not in _GODKANNBARA:
            return Godkannande("redan_hanterad")
        if utskick_bara_i_main(await storage.spegel_info()):
            return Godkannande("blocked", (
                "Utskick görs i main. Flytta körningen till main med Byt kund → Flytta till main "
                "och godkänn utkastet där."
            ))
        # Ett stoppat utkast skickas bara om det är trådens enda: finns ett
        # nyare väntande utkast är det det som gäller (sändaren tar trådens
        # senaste osända text).
        if item.get("status") == "blocked" and await storage.list_pending_sends(tenant_id, item["thread_id"]):
            return Godkannande("redan_hanterad")
        if item.get("status") == "blocked" and not await storage.get_pending_outreach_message(
            tenant_id, item["thread_id"]
        ):
            return Godkannande("blocked", "Utkastet finns inte längre. Välj Skapa utkast för att skriva ett nytt.")
        # Mejlvalet och avsändaren (tillägg A punkt 5): utan dem vägras
        # godkännandet INNAN något skrivs. Utkastet står kvar som det var, och
        # svaret bär kravet så att ytan kan peka på Inställningar › Mejl.
        sparr, _ = await avsandarens_sparr(storage, tenant_id, item["thread_id"], now=now)
        if sparr is not None and sparr.atgard == SG_BLOCKERA:
            from .beredskap import krav_for

            # P4: också ett nekat godkännande når Snajp. Inget skrivs på
            # köposten här (utkastet står kvar som det var), så ärendet räknas
            # upp per klick; ett per kund, krav och dygn ändå.
            from . import stoppat_utskick

            await stoppat_utskick.anmal(storage, tenant_id, sparr.regel, sparr.orsak, now=now)
            return Godkannande(
                "blocked", sparr.skal, krav_for(sparr.regel, sparr.orsak), _AVSANDARSKAL_EN.get(sparr.skal),
            )
        await _fot_vid_godkannande(storage, tenant_id, item)
        godkant = {
            "approved_by": "human", "via": "granskningskön", "godkand_at": now.isoformat(),
            "godkand_i": miljo(await storage.spegel_info()),
        }
        await storage.update_send_queue_status(tenant_id, item_id, status="queued", gate_checks=godkant)
        # gate_checks=godkant: ett nytt ja från en människa börjar om
        # räkningen av sändfel.
        utfall = await _process_due_item(
            storage, tenant_id, {**item, "status": "queued", "gate_checks": godkant},
            provider, now=now, godkant=godkant, direkt=direkt, takt=not direkt,
        )
    efter = await storage.get_send_queue_item(tenant_id, item_id) or {}
    gc = efter.get("gate_checks") or {}
    if isinstance(gc, str):
        import json

        gc = json.loads(gc)
    skal = (
        gc.get("sandfel_skal") if utfall == "sandfel"
        else gc.get("send_guard_skal") or gc.get("held") or gc.get("decision")
    )
    # Kravet ur beslutet som nyss fattades: sändaren skrev postens
    # anteckningar i det här anropet, och bara ett stopp bär ett krav.
    krav = None
    if utfall in ("blocked", "awaiting_review", "requeued"):
        from .beredskap import krav_ur_grindar

        krav = krav_ur_grindar(gc)
    # Det engelska skälet hör till samma stopp som det svenska: bara när
    # skälet som visas ÄR spärrens (`send_guard_skal`), aldrig bredvid ett sändfel.
    skal_en = gc.get("send_guard_skal_en") if skal and skal == gc.get("send_guard_skal") else None
    svar = Godkannande(utfall, None if utfall == "sent" else skal, krav, None if utfall == "sent" else skal_en)
    svar.regel = None if utfall == "sent" else gc.get("send_guard_regel")
    return svar


#: Minsta tid mellan två utskick från samma kund (Sebbe 2026-11-16: "se till
#: att inget hamnar i skräpposten"). Hundra kallmejl samma sekund är ett
#: maskinmönster som mottagarnas filter reagerar på oavsett text; ett i
#: minuten är en människas takt. Gäller sändaren och Godkänn och skicka, så
#: att hundra godkännanden i listan inte heller blir hundra mejl på en gång.
#: Skicka nu gäller inte: där har en människa valt det enskilda mejlet och
#: tiden. Under varvtiden (60 s) med marginal, så att varje varv får skicka.
TAKT_SEKUNDER = 45

#: Högst så här många köposter prövas per kund och varv. Stoppade poster
#: (karens, suppression) släpper fram nästa, men ett varv ska aldrig bli en
#: genomläsning av hela kön.
PROVADE_PER_VARV = 25

TAKT_SKAL = (
    "Mejlen går ut ett i taget, ungefär ett i minuten, så att mottagarnas "
    "filter inte reagerar på volymen. Utkastet står kvar som godkänt och skickas "
    "i tur och ordning från kön."
)


def sandfonster_oppet(now: datetime) -> bool:
    """Kan ett godkänt utkast gå ut nu? Vardag (inte helgdag) mellan
    TIDIGAST_TIMME och SENAST_TIMME svensk tid, regel 5a. Kallmejl stänger
    redan 16 (tidsgrinden); svar i en tråd där leadet svarat går till 17."""
    lokal = now.astimezone(STOCKHOLM)
    return not is_blocked_day(lokal) and TIDIGAST_TIMME <= lokal.hour < SENAST_TIMME


async def for_tatt(storage: Storage, tenant_id: str, *, now: datetime) -> bool:
    """Skickade kunden ett mejl för mindre än TAKT_SEKUNDER sedan?"""
    return await storage.count_sent_outreach(tenant_id, since=now - timedelta(seconds=TAKT_SEKUNDER)) > 0


def _efter(tidpunkt, seedad: str) -> bool:
    """Ligger tidpunkten (ISO-sträng eller datetime) efter speglingen?"""
    if hasattr(tidpunkt, "isoformat"):
        tidpunkt = tidpunkt.isoformat()
    return bool(tidpunkt) and str(tidpunkt) > seedad


def tvavags(spegel: dict | None) -> bool:
    """Development synkas med main (scripts/railway_synk.py: tvåvägs
    2026-10-10, main → development sedan 2026-10-17). Main följer upp, läser
    inkorgarna och kör autopiloten, och synken för över utfallet; development
    gör det inte, annars blev varje uppföljning och varje inkommande mejl två.
    Utskicken: skickas_har."""
    return bool(spegel) and (spegel or {}).get("lage") in ("tvavags", "envags")


async def process_godkanda(storage: Storage, provider: SendProvider) -> list[dict]:
    """Skickar BARA utkast en människa har godkänt och som väntat på
    sändfönstret. Autonomt köade utkast rörs inte — den vägen är
    schemaläggaren (SEND_QUEUE_POLL_SECONDS), som är avstängd.

    I en spegel (development, mirror_meta) räknas bara godkännanden gjorda
    EFTER speglingen: ett godkännande som kopierats in från produktionen
    skickas av produktionen, och hade annars gått ut två gånger.

    En köpost som SKAPATS efter speglingen finns bara i spegeln, så dess
    godkännande kan inte vara produktionens (2026-10-08). Godkännanden gjorda
    före 2026-10-07 saknar godkand_at och stod annars kvar i kön för evigt,
    medan listan lovade att de skickas när fönstret öppnar."""
    now = datetime.now(timezone.utc)
    spegel = None
    try:
        spegel = await storage.spegel_info()
    except Exception:  # noqa: BLE001 — en trasig markörläsning ska fela åt det försiktiga hållet
        logger.exception("Kunde inte läsa spegelmarkören — hoppar över godkända utskick.")
        return []
    seedad = str((spegel or {}).get("seeded_at") or "")
    results: list[dict] = []
    # Stängt fönster (kväll, natt, helg, helgdag): inget kan gå ut, och ingen
    # köpost behöver läsas. Förut prövades varje post var för sig varje minut,
    # dygnet runt: 3 868 godkända utkast blev ~40 000 databasfrågor i minuten
    # i samma process som svarar sidorna (uppmätt 2026-11-16).
    if not sandfonster_oppet(now):
        return results
    # Kallmejl 08–16 (tidsgrinden), svar i en tråd där leadet svarat till 17.
    kallt_oppet = check_cold_outreach_gate(now).allowed
    for tenant in await storage.list_tenants():
        kandidater: list[tuple[dict, dict]] = []
        for item in await storage.list_due_send_queue(tenant["id"], now):
            godkant = godkannande(item)
            if not godkant:
                continue
            if tvavags(spegel) or not spegel:
                if not skickas_har(item, spegel):
                    continue
            elif not (_efter(godkant.get("godkand_at"), seedad) or _efter(item.get("created_at"), seedad)):
                continue
            if not kallt_oppet and not item.get("trad_svarad_at"):
                continue
            paus_till = nasta_forsok(_grindar(item))
            if paus_till is not None and now < paus_till:
                continue
            kandidater.append((item, godkant))
        if not kandidater:
            continue
        # Kundens egna spärrar en gång per varv, inte per köpost: takten (ett
        # mejl i taget), dagens tak och leveransstoppet säger samma sak om
        # varje mejl i kön.
        if await for_tatt(storage, tenant["id"], now=now):
            continue
        vantan = kundens_volymgrind(await kundens_historik(storage, tenant["id"], now=now))
        if vantan is not None:
            continue
        # Äldst först (list_due_send_queue), ett mejl per kund och varv: med
        # varvet på en minut sprids dagens utskick över morgonen i stället
        # för att gå ut samma sekund 08:00. En post som stoppas (karens,
        # suppression, språk) släpper fram nästa; högst PROVADE_PER_VARV.
        for item, godkant in kandidater[:PROVADE_PER_VARV]:
            try:
                # Samma textputs som klickvägen (skicka_godkant): ett utkast
                # godkänt FÖRE en regeländring och skickat av fönstret EFTER
                # den gick annars ut i gammal form — utan hälsningsrad eller
                # signatur (Sebbe 2026-10-12). Idempotent.
                await _fot_vid_godkannande(storage, tenant["id"], item)
                _SENASTE_REGEL.set(None)
                outcome = await process_due_item(storage, tenant["id"], item, provider, now=now, godkant=godkant)
            except Exception:  # noqa: BLE001
                logger.exception("Godkänt utkast %s misslyckades oväntat", item.get("id"))
                outcome = "error"
            results.append({"tenant": tenant.get("slug"), "item_id": item.get("id"), "outcome": outcome})
            # Skickat: nästa mejl nästa varv. Sändfel: mejltjänsten svarar
            # inte, och nästa post hade fått samma svar.
            if outcome in ("sent", "sandfel"):
                break
            # Dagstaket, mejlvalet och avsändaren gäller kunden, inte posten: nästa
            # post hade hållits av samma skäl. Prövas en gång per varv (fynd 11).
            if outcome == "requeued" and _SENASTE_REGEL.get() in AVSANDARE_HALLER:
                break
    return results


#: Bevakningen i sändaren för godkända utkast: uppföljningssvepet körs högst
#: så här ofta. Förfallodagarna räknas i dygn, men ett svar som kommer in ska
#: inte hinna mötas av en uppföljning skriven en timme tidigare — och svepet är
#: billigt när inget är förfallet (en fråga per tenant, ingen modell).
BEVAKNING_SEKUNDER = 600


async def run_godkand_sandare(app_state) -> None:
    """Bakgrundsloopen för godkända utkast som väntar på sändfönstret.

    Sedan 2026-10-08 kör den också bevakningen: uppföljningssvepet, högst var
    tionde minut. Före det startade svepet bara med SEND_QUEUE_POLL_SECONDS>0,
    osatt i båda miljöerna, och ingen uppföljning skrevs någonsin. Svepet
    skriver BARA utkast till granskning (force_review i
    follow_up_generator), aldrig autonoma utskick."""
    import time as _time

    interval = max(get_settings().godkanda_utskick_sekunder, 30)
    provider = get_send_provider()
    logger.info("Sändare för godkända utkast aktiv: var %s sekund.", interval)
    senaste_svep = 0.0
    senaste_avlasning = 0.0
    while True:
        try:
            for result in await process_godkanda(app_state.storage, provider):
                if result["outcome"] != "requeued":
                    logger.info("godkänt utkast %s (%s): %s", result["item_id"], result["tenant"], result["outcome"])
        except Exception:  # noqa: BLE001 — loopen får aldrig dö
            logger.exception("Oväntat fel i sändaren för godkända utkast — fortsätter nästa varv.")
        try:
            if _time.monotonic() - senaste_svep >= BEVAKNING_SEKUNDER:
                senaste_svep = _time.monotonic()
                for rad in await sweep_follow_ups(app_state.storage):
                    logger.info("uppföljning (%s): %s", rad.get("tenant"), rad)
        except Exception:  # noqa: BLE001 — svepet får inte döda sändaren
            logger.exception("Oväntat fel i bevakningen — fortsätter nästa varv.")
        # Kalendern (planen 2026-12-04, del F steg 7 och 8): köade avbokningar
        # varje varv, och avläsningen av Snajps egna händelser var femtonde minut.
        try:
            from ..kalender import avlasning
            from ..kalender import utskick as kalenderutskick

            for rad in await kalenderutskick.behandla_kon(app_state.storage):
                logger.info("kalenderutskick (%s): %s", rad.get("tenant"), rad.get("utfall"))
            if _time.monotonic() - senaste_avlasning >= avlasning.INTERVALL_SEKUNDER:
                senaste_avlasning = _time.monotonic()
                for rad in await avlasning.las_av(app_state.storage):
                    logger.info("kalenderavläsning (%s): %s", rad.get("tenant"), rad.get("andrat"))
        except Exception:  # noqa: BLE001 — kalendern får inte döda sändaren
            logger.exception("Oväntat fel i kalenderns varv — fortsätter nästa varv.")
        await asyncio.sleep(interval)


async def process_all_due(storage: Storage, provider: SendProvider) -> list[dict]:
    now = datetime.now(timezone.utc)
    results: list[dict] = []
    spegel = await storage.spegel_info()
    for tenant in await storage.list_tenants():
        for item in await storage.list_due_send_queue(tenant["id"], now):
            # Autonoma utskick sker bara i main; ett godkänt utkast skickas av
            # miljön där det godkändes (skickas_har).
            if not skickas_har(item, spegel):
                continue
            try:
                outcome = await process_due_item(
                    storage, tenant["id"], item, provider, now=now, godkant=godkannande(item)
                )
            except Exception:  # noqa: BLE001 — en trasig post stoppar inte de andra
                logger.exception("send_queue-post %s misslyckades oväntat", item.get("id"))
                outcome = "error"
            results.append({"tenant": tenant["slug"], "item_id": item.get("id"), "outcome": outcome})
    return results


#: Uppföljningssvepet körs högst så här ofta. Send-loopen tickar var ~30:e
#: sekund; att LLM-generera i den takten vore fel växel — förfallodagarna
#: räknas i dygn (FOLLOW_UP_DELAYS), så en timme är gott och väl tätt nog.
FOLLOW_UP_SWEEP_SECONDS = 3600


#: Ett svep i taget per process: sändaren för godkända utkast och den gamla
#: schemaläggaren (SEND_QUEUE_POLL_SECONDS) kan båda köra det, och två svep
#: samtidigt hade hunnit skriva två uppföljningar i samma tråd innan
#: has_pending_item såg den första.
_svepslas = asyncio.Lock()


async def sweep_follow_ups(storage: Storage) -> list[dict]:
    """Ett uppföljningssvep över alla tenants. Del av schemaläggarloopen och
    av bevakningen i run_godkand_sandare.

    Hoppar över simulering (inga LLM-anrop utan modell) och tenants utan
    affärskontext (utan den finns inget att grunda ett mejl i — och inget
    initialt mejl kan ha gått ut den vägen heller). Ett trasigt tenantsvep
    fäller inte de andras, samma princip som process_all_due.

    Spegelvakten (2026-10-08): i en spegel (development, mirror_meta) får bara
    trådar vars FÖRSTA utskick gick efter speglingen följas upp. Trådarna som
    kopierats från produktionen följs upp av produktionen; development hade
    annars skrivit en andra uppföljning till samma riktiga bolag. Går
    markören inte att läsa körs inget svep alls — åt det försiktiga hållet,
    samma princip som process_godkanda.
    """
    from datetime import datetime, timezone as _tz

    from .context_pack import build_context_pack
    from .follow_up_generator import generate_due_follow_ups

    if get_settings().is_simulation():
        return []
    try:
        spegel = await storage.spegel_info()
    except Exception:  # noqa: BLE001
        logger.exception("Kunde inte läsa spegelmarkören — hoppar över uppföljningssvepet.")
        return []
    if tvavags(spegel):
        return []
    seedad = (spegel or {}).get("seeded_at")
    if spegel and not seedad:
        logger.warning("Spegel utan seeded_at — hoppar över uppföljningssvepet.")
        return []

    async with _svepslas:
        now = datetime.now(_tz.utc)
        resultat: list[dict] = []
        for tenant in await storage.list_tenants():
            try:
                context_pack, missing = await build_context_pack(storage, tenant["id"])
                if "product_marketing" in missing:
                    continue
                for rad in await generate_due_follow_ups(
                    storage,
                    tenant["id"],
                    now=now,
                    tenant_name=tenant.get("name") or tenant.get("slug") or "",
                    context_pack=context_pack,
                    forst_skickad_efter=seedad,
                ):
                    resultat.append({"tenant": tenant.get("slug"), **rad})
            except Exception:  # noqa: BLE001 — en tenant fäller inte svepet
                logger.exception("Uppföljningssvepet för %s misslyckades.", tenant.get("slug"))
        return resultat


async def run_send_scheduler(app_state) -> None:
    settings = get_settings()
    interval = max(settings.send_queue_poll_seconds, 30)
    provider = get_send_provider()
    logger.info("send_queue-schemaläggare aktiv: var %s sekund.", interval)
    senaste_svep = 0.0
    while True:
        try:
            for result in await process_all_due(app_state.storage, provider):
                if result["outcome"] != "requeued":
                    logger.info(
                        "send_queue %s (%s): %s",
                        result["item_id"],
                        result["tenant"],
                        result["outcome"],
                    )
        except Exception:  # noqa: BLE001 — schemaläggaren får aldrig dö
            logger.exception("Oväntat fel i send_queue-schemaläggaren — fortsätter nästa varv.")
        try:
            import time as _time

            if _time.monotonic() - senaste_svep >= FOLLOW_UP_SWEEP_SECONDS:
                senaste_svep = _time.monotonic()
                for rad in await sweep_follow_ups(app_state.storage):
                    logger.info("uppföljning (%s): %s", rad.get("tenant"), rad)
        except Exception:  # noqa: BLE001 — svepet får inte döda send-loopen
            logger.exception("Oväntat fel i uppföljningssvepet — fortsätter nästa varv.")
        await asyncio.sleep(interval)
