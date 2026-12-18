"""Uppföljningsgeneratorn — kedjan som var designad men aldrig inkopplad.

## Vad som inte fanns förrän 2026-08-26

`follow_up.py` har sedan Del H burit HELA uppföljningslogiken — spakordning,
breakup-mejl, sekvensnummer — och anropades enbart från tester (snipe-3dx).
Skickades ett första mejl hände sedan ingenting: ingen kodväg tittade på
tysta trådar, och "uppföljningar" fanns som datastruktur men inte som
beteende.

## Formen

Två halvor, medvetet isärhållna:

  * `trad_som_ar_forfallna` — REN policy, testbar utan databas och utan
    modell: vilka trådar är förfallna, givet aggregat som lagringen räknat.
  * `generate_due_follow_ups` — I/O och LLM: skriver utkast för de förfallna
    och köar dem genom SAMMA väg som första mejlet (`_queue_outreach_draft_impl`
    -> finalize, lagstadgad fot, språkgrind, autonomi). Autonominivån avgör
    status: `draft`/`first_contact` ger awaiting_review, `meeting`/`auto_send`
    skickar självt (allowed_action, sequence > 0; Anton 2026-12-04).

## Vinklarna och antalet (Sebbe 2026-12-13)

Varje uppföljning ger något nytt och är kortare än den förra: en ny konkret sak
om bolaget, sedan en detalj i en eller två meningar. Alla slutar med en lätt
fråga. Antalet väljer kunden (`automation.max_uppfoljningar`, standard 2);
därefter skrivs inget mer. Tonfiltret (`svarston.granska`) prövar längden,
frågan och de förbjudna fraserna, och ett fällt utkast skrivs om en gång.

## Självbegränsningen

En genererad uppföljning ligger som osänt utkast/köpost i tråden, och
`has_pending_item` gör då tråden icke-förfallen — generatorn kan inte spamma
samma tråd hur ofta den än körs. En uppföljning som INTE köas (en grind
stoppade den, eller kedjan föll) lämnar ingen sådan post, så tråden minns
stoppet i stället (migration 160): nästa försök väntar STOPP_PAUS, och efter
MAX_STOPP stopp på samma steg ger svepet upp (serverloggen säger det). Utan det skrevs samma uppföljning om var tionde minut (2026-11-29).
Ett inkommet svar sätter `last_inbound_at`
(app/leads/svar.py) och tar tråden ur svepet permanent: svarade trådar ägs
av svarshanteringen, inte av sekvensen.

## Erbjudandet, ämnesraden och stilgrinden (Sebbe 2026-10-31)

Kedjan läste bara de tidigare mejlen, så uppföljningarna bar första mejlets
erbjudande ("svara 'pilot'", "era fem vanligaste kundfrågor") efter att
kunden bytt det, och ämnesraden med bolagets namn. Nu bär uppföljningen
kundens erbjudande för produkten (`erbjudanden.uppfoljningsblock`, villkoren
i faktagrindens underlag), ämnesraden ur kundens lista och samma stilgrind
som första mejlet, utom fynden som bara gäller ett första mejl.
`skriv_om_uppfoljning` skriver om leadets väntande uppföljning (Skapa om
utkast), och det gamla utkastet ställs in först när det nya är klart att köas.
"""

from __future__ import annotations

import json
import logging
import re
import time
from datetime import datetime, timedelta
from typing import Any

from ..agent.leads_agent import sign_off
from ..agent.leads_context import OutreachContext
from ..agent.leads_research_v2 import las_produkter
from ..agent.leads_tools import _queue_outreach_draft_impl
from ..agent.step_runner import RunTrace, run_step
from ..agent.tools import strip_markdown
from ..agentcore.instruktioner import las_instruktioner
from ..agentcore.overlays import pack_version
from ..agentcore.packs import Playbook, PlaybookStep, RunLedger
from ..config import get_settings
from . import automation as automationsregler
from . import context_pack as kontextpaket
from . import dagstak
from . import erbjudanden, sparad_research
from . import stilkontroll as stil
from . import svarston
from .gissnings_gate import check_gissningar
from .grounding_gate import build_permitted_facts, check_grounding
from .language_gate import last_humanizer_variant
from .signatur import dela_utkast, normalisera as normalisera_signatur
from .timing_gate import is_blocked_day
from .tilltal import amne_utan_namn, ett_bolagsnamn, fornamn, ratta_tilltal
from .vilande import namner_vilande_produkt
from .research_playbook import THINKING

logger = logging.getLogger("snajp-support.follow-up-generator")

_ROLL = "en svensk playbook för en lågmäld uppföljning i en pågående mejltråd"

#: VARDAGAR sedan senast skickade mejl innan nästa steg är förfallet, per
#: sekvensnummer (1 = första uppföljningen; kundens val per lead-typ går före
#: där). Stigande avstånd: varje tyst varv är en svagare köpsignal, och tätare
#: tryck läser som desperation. Vardagar sedan 2026-12-13 (Sebbe): fyra
#: kalenderdagar över en helg är bara två dagar för mottagaren.
FOLLOW_UP_DELAYS: dict[int, int] = {1: 4, 2: 6, 3: 8, 4: 10}

#: Det längsta en sekvens kan bli, första mejlet inräknat. Hur många
#: uppföljningar kunden faktiskt har styrs av automation.max_uppfoljningar
#: (standard 2, Sebbe 2026-12-13); sedan står leadet som Inget svar.
MAX_OUTBOUND = automationsregler.MAX_UPPFOLJNINGAR + 1


def forfaller(senast: datetime, sekvens: int, *, dagar: int | None = None) -> datetime:
    """När uppföljning `sekvens` är förfallen: så många vardagar efter det
    senast skickade, samma klockslag. `dagar` är kundens val före den första."""
    kvar = dagar if sekvens == 1 and dagar is not None else FOLLOW_UP_DELAYS[sekvens]
    dag = senast
    while kvar > 0:
        dag += timedelta(days=1)
        if not is_blocked_day(dag):
            kvar -= 1
    return dag


#: En uppföljning som inte blev köad (stoppad av en grind, eller fel i
#: kedjan) prövas igen först efter STOPP_PAUS, och efter MAX_STOPP stopp på
#: samma steg inte alls: då är det en människas sak (Skapa om utkast).
#: Förut prövades den om i varje svep, var tionde minut, och drog omkring
#: 50 M inputtokens per dygn i main (Anton 2026-11-29, migration 160).
STOPP_PAUS = timedelta(hours=24)
MAX_STOPP = 3

#: Vinkeln per sekvensnummer: nytt värde varje gång, kortare för varje steg.
#: Texten går in i stegets task — modellen får veta VAD uppföljningen ska
#: trycka på, koden bestämmer VILKEN.
_VINKLAR: dict[int, str] = {
    1: (
        "Vinkel: en NY, konkret sak om dem som inte stod i förra mejlet, ur \"Nytt om bolaget\", och "
        "sedan i en egen mening vad produkten gör åt den. Saknas det avsnittet: börja i deras arbete ur \"Om "
        "bolaget (vad de gör)\" (\"När ni …\") och vad produkten gör åt dem då; saknas båda, ett konkret exempel på vad produkten gör "
        "och inget om bolaget. Säg vem som skriver (\"Vi på <avsändaren> …\"): mottagaren minns sällan förra "
        "mejlet. Skriv till dem, aldrig om dem: bolagets namn är aldrig subjekt. Erbjudandet kort, och en lätt "
        "fråga sist. Två till fyra meningar."
    ),
    2: (
        "Vinkel: EN ny sak till, en detalj om hur det går till eller vad de slipper. En eller två korta meningar och "
        "en lätt fråga som går att svara ja eller nej på. Inget om att de inte svarat."
    ),
    3: (
        "Vinkel: hur lite som krävs av dem för att prova, ur underlaget. En eller två korta meningar och en lätt "
        "fråga. Inga datumlöften som inte står i underlaget."
    ),
}
_SISTA = (
    "Det här är SISTA mejlet. En eller två korta meningar: säg att du slutar höra av dig och att de gärna får höra av "
    "sig om det blir aktuellt. Vänligt, inga förebråelser och ingen sista säljpuff."
)


def _vinkel(sekvens: int, max_uppfoljningar: int) -> str:
    return _SISTA if _ar_avsked(sekvens, max_uppfoljningar) else _VINKLAR[min(sekvens, 3)]


def _ar_avsked(sekvens: int, max_uppfoljningar: int) -> bool:
    """Ett avskedsmejl först efter tre försök eller fler: två korta mejl som
    sedan tystnar läser naturligare än ett uttalat farväl."""
    return sekvens >= 3 and sekvens >= max_uppfoljningar


def _krav(sekvens: int, max_uppfoljningar: int) -> svarston.Krav:
    """Tonfiltrets gränser. Dagar prövas inte: uppföljningen föreslår ingen tid."""
    fraga = None if _ar_avsked(sekvens, max_uppfoljningar) else True
    if sekvens == 1:
        return svarston.Krav(max_ord=90, max_meningar=5, fraga=fraga, dagar=None)
    return svarston.Krav(max_ord=70, max_meningar=3, fraga=fraga, dagar=None)


FOLLOWUP_V1 = Playbook(
    name="leads/followup-v1",
    steps=(
        PlaybookStep(
            skill="sa:draft-outreach",
            requires=("context_pack",),
            # Komposition: hårdreglerna + uppföljningsformens egna (kort,
            # ingen förebråelse, tillför det NYA, breakup-reglerna).
            overlay=("leads-hard-rules", "leads-followup"),
            thinking=THINKING,
            temperature=0.5,
        ),
        PlaybookStep(
            skill="snajp:humanizer-svenska",
            requires=("skill:sa:draft-outreach",),
            overlay=("leads-hard-rules", "leads-followup"),
            thinking=THINKING,
            temperature=0.7,
        ),
    ),
)


#: Prospektstatusar som aldrig får en uppföljning: svarat, möte, vunnen,
#: ej intresserad och spärrad. Svaret flyttar statusen (app/leads/svar.py),
#: samtalsutfallen likaså (app/leads/samtal.py).
_AVSLUTADE = frozenset({"replied", "meeting", "won", "lost", "suppressed"})


def _tidpunkt(varde: Any) -> datetime | None:
    if isinstance(varde, datetime):
        return varde
    if isinstance(varde, str) and varde:
        try:
            return datetime.fromisoformat(varde)
        except ValueError:
            return None
    return None


def skickad_efter_spegling(thread: dict[str, Any], seedad: Any) -> bool:
    """Gick trådens FÖRSTA utskick efter speglingen? Utan spegel: alltid sant.
    Okänd tid åt det försiktiga hållet: falskt."""
    if not seedad:
        return True
    forst, grans = _tidpunkt(thread.get("first_outbound_sent_at")), _tidpunkt(seedad)
    if forst is None or grans is None:
        return False
    if forst.tzinfo is None:
        forst = forst.replace(tzinfo=grans.tzinfo)
    if grans.tzinfo is None:
        grans = grans.replace(tzinfo=forst.tzinfo)
    return forst > grans


def trad_som_ar_forfallna(
    threads: list[dict[str, Any]], *, now: datetime, automation: dict[str, Any] | None = None
) -> list[tuple[dict[str, Any], int]]:
    """Vilka trådar som är förfallna för nästa steg, och vilket steget är.

    Ren funktion över aggregaten från `storage.list_outreach_threads` —
    policyn ska gå att falsifiera i ett test utan databas.

    `automation` (app/leads/automation.py) styr väntan före FÖRSTA
    uppföljningen per lead-typ; 0 dagar = tråden får inga uppföljningar alls.
    Steg 2–4 följer FOLLOW_UP_DELAYS, i vardagar, och sekvensen slutar efter
    kundens `max_uppfoljningar`. None = standardreglerna.
    """
    regler = automationsregler.normalisera(automation)
    forfallna: list[tuple[dict[str, Any], int]] = []
    for thread in threads:
        if thread.get("arkiverad_at") or thread.get("prospect_status") in _AVSLUTADE:
            continue  # arkiverat, eller leadet har redan sagt sitt
        dagar = regler["per_typ"][automationsregler.typ_av(thread.get("origin"))]["uppfoljning_dagar"]
        if dagar == 0:
            continue  # kunden har stängt av uppföljningar för typen
        sent = int(thread.get("outbound_sent_count") or 0)
        if sent < 1 or sent > regler["max_uppfoljningar"]:
            continue  # inget initialt skickat än, eller sekvensen färdig
        if thread.get("last_inbound_at"):
            continue  # svarade trådar ägs av svarshanteringen
        if thread.get("has_pending_item"):
            continue  # nästa steg finns redan (utkast eller köpost)
        senast = thread.get("last_outbound_sent_at")
        if not senast:
            continue
        if isinstance(senast, str):
            senast = datetime.fromisoformat(senast)
        if senast.tzinfo is None:
            senast = senast.replace(tzinfo=now.tzinfo)
        if now < forfaller(senast, sent, dagar=dagar):
            continue
        if _vilar_efter_stopp(thread, sent, now=now):
            continue  # stegets uppföljning stoppades nyss, eller för många gånger
        forfallna.append((thread, sent))
    return forfallna


def _vilar_efter_stopp(thread: dict[str, Any], sekvens: int, *, now: datetime) -> bool:
    """Sant när steget `sekvens` stoppats MAX_STOPP gånger, eller senast för
    mindre än STOPP_PAUS sedan (migration 160). Ett stopp i ett tidigare steg
    räknas inte."""
    if thread.get("uppfoljning_stopp_sekvens") != sekvens:
        return False
    if int(thread.get("uppfoljning_stopp_antal") or 0) >= MAX_STOPP:
        return True
    stoppad = _tidpunkt(thread.get("uppfoljning_stoppad_at"))
    if stoppad is None:
        return False
    if stoppad.tzinfo is None:
        stoppad = stoppad.replace(tzinfo=now.tzinfo)
    return now - stoppad < STOPP_PAUS


async def generate_due_follow_ups(
    storage,
    tenant_id: str,
    *,
    now: datetime,
    tenant_name: str,
    context_pack: str,
    forst_skickad_efter: Any = None,
) -> list[dict[str, Any]]:
    """Skriver och köar uppföljningsutkast för tenantens förfallna trådar.

    Returnerar en rad per behandlad tråd. Ett trasigt utkast fäller inte de
    andra trådarna — samma princip som batchkörningen.

    `forst_skickad_efter` (spegelns seeded_at): bara trådar vars första
    utskick gick efter den tidpunkten följs upp. Se scheduler.sweep_follow_ups.
    """
    # Ett lead vars utkast skrivs om just nu (skriv_om_uppfoljning) hoppas
    # över: jobbet ställer in den gamla uppföljningen strax innan det köar den
    # nya, och svepet hade hunnit skriva en andra i samma tråd däremellan.
    skrivs = {
        pid for pid, jobb in (await storage.utkastjobb_lage(tenant_id)).items()
        if jobb.get("status") in ("queued", "processing")
    }
    # Trådar där kunden själv skapat en uppföljning lämnar autopiloten i fred
    # (Antons beslut 2026-11-30, leads/dagstak.py).
    manuella = await storage.manuellt_uppfoljda(tenant_id)
    threads = [
        t for t in await storage.list_outreach_threads(tenant_id)
        if skickad_efter_spegling(t, forst_skickad_efter) and str(t.get("prospect_id")) not in skrivs
        and str(t.get("id")) not in manuella
    ]
    settings = await storage.get_agent_settings(tenant_id, agent_type="leads")
    forfallna = trad_som_ar_forfallna(threads, now=now, automation=settings.get("automation"))
    if not forfallna:
        return []

    # Autopilotens uppföljningar dras av kvoten: var och en bokas mot dagens
    # tak, och mot kundens antal per dag när autopiloten är på. Ryms den inte
    # skrivs den inte nu, och tråden prövas igen i nästa svep.
    regler = automationsregler.normalisera(settings.get("automation"))
    dagsmal = regler["autopilot"]["leads_per_dag"] if regler["autopilot"]["pa"] else None

    lager = await las_instruktioner(storage, tenant_id, agent_type="leads", tenant_namn=tenant_name)
    resultat: list[dict[str, Any]] = []
    for thread, sekvens in forfallna:
        thread_id = str(thread.get("id") or "")
        bokning = await dagstak.boka_uppfoljning(
            storage, tenant_id, thread_id=thread_id, sekvens=sekvens,
            prospect_id=str(thread["prospect_id"]) if thread.get("prospect_id") else None,
            dagsmal=dagsmal, nu=now,
        )
        if not bokning["bokad"]:
            # Inget stopp bokförs: tråden är inte trasig, dagens kvot är slut.
            resultat.append({
                "thread_id": thread_id, "sekvens": sekvens, "queued": False,
                "hoppad": "kvoten_slut", "kvot": bokning["skal"],
            })
            continue
        try:
            rad = await _en_uppfoljning(
                storage,
                tenant_id,
                thread=thread,
                sekvens=sekvens,
                tenant_name=tenant_name,
                context_pack=context_pack,
                lager=lager,
            )
        except Exception as error:  # noqa: BLE001 — en tråd fäller inte svepet
            logger.exception("Uppföljning för tråd %s misslyckades.", thread.get("id"))
            rad = {"thread_id": thread.get("id"), "sekvens": sekvens, "queued": False, "fel": str(error)}
        if not rad.get("queued"):
            # Inget utkast blev skrivet: uppföljningen ska inte äta av kvoten.
            try:
                await dagstak.slapp_uppfoljning(storage, tenant_id, thread_id=thread_id, sekvens=sekvens)
            except Exception:  # noqa: BLE001
                logger.exception("Kunde inte släppa uppföljningens bokning för tråd %s.", thread_id)
        await _bokfor_utfall(storage, tenant_id, thread, sekvens, rad, now=now)
        resultat.append(rad)
    return resultat


async def _bokfor_utfall(
    storage, tenant_id: str, thread: dict[str, Any], sekvens: int, rad: dict[str, Any], *, now: datetime
) -> None:
    """Svepets minne per tråd (migration 160). En köad uppföljning nollställer
    stoppen; allt annat räknas som ett stopp, så att nästa försök väntar
    STOPP_PAUS. Det sista tillåtna stoppet skrivs i serverloggen.
    Kastar aldrig: står kolumnerna inte där än är svepet som förut."""
    thread_id = str(thread.get("id") or "")
    if not thread_id or rad.get("hoppad"):
        return
    try:
        if rad.get("queued"):
            if thread.get("uppfoljning_stopp_antal"):
                await storage.nollstall_uppfoljningsstopp(tenant_id, thread_id)
            return
        antal = await storage.markera_uppfoljningsstopp(tenant_id, thread_id, sekvens, nar=now)
    except Exception:  # noqa: BLE001
        logger.exception("Kunde inte bokföra uppföljningens utfall för tråd %s.", thread_id)
        return
    rad["stopp_antal"] = antal
    if antal >= MAX_STOPP:
        # ponytail: bara serverloggen; att visa uppgivandet i konversationen
        # kräver en egen tvåspråkig händelsetext i lib/leads/konversationer.ts.
        logger.warning(
            "Uppföljning %s i tråd %s stoppades %s gånger; svepet skriver den inte igen.",
            sekvens, thread_id, antal,
        )


async def uppfoljningstrad(storage, tenant_id: str, prospect_id: str) -> dict[str, Any] | None:
    """Leadets tråd i svepets form (`storage.list_outreach_threads`), eller
    None om leadet inte har fått något mejl: då är nästa utkast ett första
    mejl, inte en uppföljning."""
    trad = await storage.find_outreach_thread(tenant_id, prospect_id=prospect_id)
    if not trad:
        return None
    meddelanden = await storage.list_outreach_messages(tenant_id, str(trad["id"]))
    skickade = [m for m in meddelanden if m.get("direction") == "outbound" and m.get("sent_at")]
    if not skickade:
        return None
    prospekt = await storage.get_prospect(tenant_id, prospect_id) or {}
    svar = next((m.get("created_at") or True for m in meddelanden if m.get("direction") == "inbound"), None)
    return {
        **trad,
        "prospect_id": prospect_id,
        "company_name": prospekt.get("company_name"),
        "contact_email": prospekt.get("contact_email"),
        "origin": prospekt.get("origin"),
        "prospect_status": prospekt.get("status"),
        "arkiverad_at": prospekt.get("arkiverad_at") or trad.get("arkiverad_at"),
        "outbound_sent_count": len(skickade),
        "last_inbound_at": trad.get("last_inbound_at") or svar,
    }


async def skriv_om_uppfoljning(
    storage, tenant_id: str, thread: dict[str, Any], *, tenant_name: str, context_pack: str
) -> dict[str, Any]:
    """Skriver om leadets väntande uppföljning (Skapa om utkast, Sebbe
    2026-10-31). Det gamla utkastet ställs in först när det nya passerat
    grindarna, så ett stoppat nytt utkast lämnar det gamla kvar.

    `thread` är `uppfoljningstrad`. Ett svarat, avslutat eller arkiverat lead,
    och en tråd vars sekvens är slut, får ingen ny uppföljning."""
    sekvens = int(thread.get("outbound_sent_count") or 0)
    if thread.get("last_inbound_at") or thread.get("prospect_status") in _AVSLUTADE or thread.get("arkiverad_at"):
        return {"thread_id": str(thread["id"]), "sekvens": sekvens, "queued": False, "hoppad": "avslutad"}
    installningar = await storage.get_agent_settings(tenant_id, agent_type="leads")
    if not 1 <= sekvens <= automationsregler.normalisera(installningar.get("automation"))["max_uppfoljningar"]:
        return {"thread_id": str(thread["id"]), "sekvens": sekvens, "queued": False, "hoppad": "sekvensen_klar"}
    lager = await las_instruktioner(storage, tenant_id, agent_type="leads", tenant_namn=tenant_name)
    rad = await _en_uppfoljning(
        storage,
        tenant_id,
        thread=thread,
        sekvens=sekvens,
        tenant_name=tenant_name,
        context_pack=context_pack,
        lager=lager,
        ersatt=True,
    )
    if rad.get("queued") and thread.get("uppfoljning_stopp_antal"):
        # En människa fick fram uppföljningen: svepets stopp gäller inte längre.
        try:
            await storage.nollstall_uppfoljningsstopp(tenant_id, str(thread["id"]))
        except Exception:  # noqa: BLE001
            logger.exception("Kunde inte nollställa uppföljningens stopp för tråd %s.", thread.get("id"))
    return rad


#: Det som är värt att höra av sig om: något som händer hos dem, eller när
#: deras kunder hör av sig. Ort, antal anställda, sortiment och grundningsår är
#: ingen nyhet för den som läser.
_NYHET = re.compile(
    r"\b(?:öppna(?:r|t|de)|flyttar|flyttat|flyttade|rekryter\w+|anställer|expander\w+|växer|vuxit|lanser\w+|nyligen|"
    r"förvärva\w*|söker\s+(?:\w+\s+){0,2}\w*(?:säljare|medarbetare|personal|montör|snickare|tekniker|konsult)\w*|"
    r"(?:ny|nya|nytt)\s+(?:\w*butik|\w*lokal|\w*kontor|\w*sajt|\w*webbplats|\w*anläggning)\w*|"
    r"\w*jour|\w*bokning\w*|dygnet\s+runt|kvällar|helger)\b",
    re.IGNORECASE,
)


def _om_bolaget(lage: str, citat: list[str]) -> str:
    """Promptens avsnitt om bolaget: bara meningarna med något nytt i.

    Omskrivningen av 14 riktiga första uppföljningar 2026-12-14 pressade in
    registerfakta när det inte fanns något nytt ("Postadressen i Göteborg är
    417 07, och därifrån kan Iris …"). Utan nyhet handlar mejlet om produkten.
    Citaten är bara deras egna sidor: webbplatsbedömningens mätvärden ligger i
    ett eget fält och hör inte hemma här."""
    rader = [m.strip() for t in (lage, *citat) for m in re.split(r"(?<=[.!?])\s+|\n", t) if _NYHET.search(m)]
    if rader:
        return "## Nytt om bolaget\n" + "\n".join(f"- {r}" for r in dict.fromkeys(rader)) + "\n\n"
    # Sebbe 2026-12-18: "Personliga mail ska det vara, inte allmänna." Utan
    # nyhet får mejlet ändå säga vad de gör (verksamheten ur researchen),
    # aldrig registrets siffror, adress eller "matchar kriterierna".
    verksamhet = [
        m.strip() for m in re.split(r"(?<=[.!?])\s+|\n", lage)
        if _VERKSAMHET.search(m) and not _REGISTERFAKTA.search(m)
    ][:2]
    if verksamhet:
        return (
            "## Om bolaget (vad de gör)\n" + "\n".join(f"- {r}" for r in verksamhet) + "\n"
            "Inget nytt om dem. Konstatera inte vad de gör (det vet de) och skriv aldrig om dem i tredje person "
            "(aldrig bolagets eller en persons namn som subjekt, Sebbe 2026-12-18). Börja i deras arbete och knyt "
            "produkten till det, med andra ord än förra mejlet: \"När ni …\" eller \"Medan ni …\" och vad "
            "produkten gör åt dem då. Inga siffror, ingen adress, inget om anställda, omsättning eller "
            "register.\n\n"
        )
    return (
        "## Om bolaget\nVi vet inget nytt om dem. Skriv ingenting om bolaget, branschen eller orten: "
        "börja med produkten och vad den gör.\n\n"
    )


#: En mening om vad bolaget gör ("erbjuder relining åt fastighetsbolag").
_VERKSAMHET = re.compile(
    r"\b(?:erbjuder|säljer|tillverkar|bygger|utför|levererar|driver|arbetar\s+med|specialiserar|"
    r"är\s+verksam\w*|verksamt?\s+inom|hjälper|installerar|renoverar|konsult\w*\s+inom)\b",
    re.IGNORECASE,
)
#: Registrets fakta och researchens egna omdömen hör inte hemma i ett mejl.
_REGISTERFAKTA = re.compile(
    r"\d|\b(?:anställd\w*|omsättning\w*|allabolag|merinfo|register\w*|kriteri\w*|matchar|snajp|"
    r"postadress|org\.?\s*nr|organisationsnummer|enligt)\b",
    re.IGNORECASE,
)


#: Gissad arbetsbelastning ("med nio anställda är det fullt upp").
_FULLT_UPP = re.compile(
    r"\b(?:fullt upp|mycket att (?:göra|stå i|hålla reda på)|går det åt (?:mycket )?tid|har (?:ni|du) knappt tid)\b", re.IGNORECASE
)

#: Gemen först efter hälsningsraden.
_GEMEN_FORST = re.compile(r"\A(Hej\b[^\n]*\n+)([a-zåäö])")

#: "Hon" först i en mening (stilkontroll: iris_hon).
_HON_FORST = re.compile(r"((?:^|[.!?]\s+))Hon\b", re.MULTILINE)


def _stilfynd(
    utkast: dict[str, Any],
    *,
    villkor: str | None,
    produkt: str | None,
    bolag: str,
    amne_i_kod: bool,
    andra: list[str],
    sekvens: int = 1,
    max_uppfoljningar: int = 2,
    underlag: str | None = None,
) -> list[str]:
    """Ton- och stilgrindens fynd på en uppföljning, som text till omskrivningen.
    Samma markörer som första mejlet (app/leads/stilkontroll.py), erbjudandet
    intakt och inte byggd som de andra utkasten i kön (alla sex i provet
    började "Om ni hann se mitt förra mejl"); ämnesraden prövas bara när
    modellens rad står kvar."""
    body = str(utkast.get("body") or "")
    if not body.strip():
        return []
    erbjudandet = stil.erbjudande_fynd(body, villkor=villkor, produkt=produkt)
    if sekvens > 1:
        # En eller två meningar: villkoren och produktens namn ryms inte.
        erbjudandet = [a for a in erbjudandet if a.kod not in ("erbjudande_siffror", "erbjudande_produkt")]
    fynd = (
        stil.kontrollera(body, regler=stil.UPPFOLJNINGSREGLER).anmarkningar
        + erbjudandet
        + stil.mot_andra(body, andra)
    )
    if not amne_i_kod:
        fynd += stil.amne_fynd(str(utkast.get("subject") or ""), bolag=bolag, produkt=produkt)
    # Ämnesraden lovar bara det mejlet säger (Sebbe 2026-12-18). En uppföljning
    # är kort och svarar ofta på tråden, så förankringen prövas inte här.
    from . import amnesrad

    amnet = [
        f"Stil: {f.beskrivning}"
        for f in amnesrad.fynd(str(utkast.get("subject") or ""), brodtext=body)
        if f.kod not in ("amne_utan_ankare", "amne_saknas")
    ]
    return amnet + [a.beskrivning for a in stil.i_uppfoljning(fynd)] + [
        f.text for f in _tonfynd(body, sekvens, max_uppfoljningar, underlag)
    ]


def _tonfynd(text: str, sekvens: int, max_uppfoljningar: int, underlag: str | None) -> list[svarston.Fynd]:
    """Tonfiltret, och påståenden som inte står i underlaget. Provet med
    Geminis text 2026-12-14: tre av sex uppföljningar lovade något ingen
    angett (uppstart på en kvart, exempel från en påhittad ort, godkännande
    "i efterhand")."""
    fynd = svarston.granska(text, _krav(sekvens, max_uppfoljningar))
    if gissat := _FULLT_UPP.search(text):
        fynd.append(svarston.Fynd(
            f"\"{gissat.group(0)}\" är en gissning om hur mycket de har att göra: stryk den", True
        ))
    if svarston.brodtext(text).startswith("Med "):
        fynd.append(svarston.Fynd(
            "ingången börjar med \"Med …\" (\"Med nio anställda kan Iris …\"): säg rakt ut vem som gör vad", False
        ))
    if underlag is not None:
        fynd += svarston.loften_utan_stod(text, underlag) + svarston.namn_utan_stod(text, underlag)
    return fynd


async def _en_uppfoljning(
    storage,
    tenant_id: str,
    *,
    thread: dict[str, Any],
    sekvens: int,
    tenant_name: str,
    context_pack: str,
    lager,
    ersatt: bool = False,
) -> dict[str, Any]:
    started = time.monotonic()
    settings = get_settings()
    thread_id = str(thread["id"])
    company_name = thread.get("company_name") or "prospektet"
    prospect_email = thread.get("prospect_email") or thread.get("contact_email") or ""

    meddelanden = await storage.list_outreach_messages(tenant_id, thread_id)
    # En tråd som sålde en vilande produkt (Kvittohanteraren sedan 2026-10-17,
    # app/leads/vilande.py) följs inte upp: uppföljningen hade sålt samma
    # produkt igen. Före modellanropen, så att svepet inte betalar för den.
    if any(
        m.get("direction") == "outbound"
        and namner_vilande_produkt(f"{m.get('subject') or ''}\n{m.get('body') or ''}")
        for m in meddelanden
    ):
        return {"thread_id": thread_id, "sekvens": sekvens, "queued": False, "hoppad": "vilande_produkt"}
    historik = "\n\n".join(
        f"{'Prospektet' if m['direction'] == 'inbound' else 'Vi'}: {(m.get('body') or '').strip()}"
        for m in meddelanden[-4:]
        if (m.get("body") or "").strip()
    )

    # Kundens erbjudande för trådens produkt: den researchen valde, annars den
    # de skickade mejlen nämner först (signaturen bortskalad, den nämner
    # kundens alla agenter).
    installningar = await storage.get_agent_settings(tenant_id, agent_type="leads")
    from .signatur import for_trad_id

    max_uppf = automationsregler.normalisera(installningar.get("automation"))["max_uppfoljningar"]
    ton = svarston.normalisera(installningar.get("svarston"))
    sig = await for_trad_id(storage, tenant_id, thread_id, installningar, trad=thread)
    skickat = "\n\n".join(
        f"{m.get('subject') or ''}\n{dela_utkast(m.get('body') or '', sig)[0]}"
        for m in meddelanden
        if m.get("direction") == "outbound" and m.get("sent_at")
    )
    prospect_id = str(thread.get("prospect_id") or "")
    prospekt = (await storage.get_prospect(tenant_id, prospect_id) or {}) if prospect_id else {}
    sparad = (await sparad_research.las(storage, tenant_id, prospect_id) or {}) if prospect_id else {}
    citat = [str(c).strip()[:300] for c in sparad.get("citat") or [] if str(c).strip()][:6]
    ur_research = sparad.get("produkt")
    vald = erbjudanden.produkt_nu(
        str((ur_research.get("namn") if isinstance(ur_research, dict) else ur_research) or "") or None,
        skickat,
        las_produkter(installningar),
    )
    produktnamn = vald["namn"] if vald else None
    # P7 (bilaga B punkt 9): bara leadets produkts säljfakta och företagets,
    # i prompten och i grundningsgrindens underlag.
    context_pack = await kontextpaket.for_produkt(storage, tenant_id, context_pack, produktnamn)
    erbjudande = await erbjudanden.for_trad(storage, tenant_id, thread, produktnamn)
    villkor = erbjudande.villkor if erbjudande else None
    # Sebbe 2026-12-18: inte längre en rad ur kundens lista (app/leads/amnesrad.py).
    amne_i_kod = False
    produkttext = f"{vald['namn']}: {vald['nytta']}" if vald else ""

    # Tilltalet som i första mejlet (leads_research_v2): kontaktens förnamn ger
    # du-form rakt igenom, annars "Hej," och ni-form.
    mottagare = prospekt.get("contact_name")
    namn = fornamn(mottagare, prospect_email) if mottagare else ""
    tilltalsblock = (
        f"## Tilltal i det här mejlet\nMottagaren är {namn}. Hälsa \"Hej {namn},\" och skriv i du-form "
        "rakt igenom, även villkoren och handlingen.\n\n"
        if namn
        else "## Tilltal i det här mejlet\nIngen namngiven mottagare. Hälsa \"Hej,\" och skriv i ni-form "
        "rakt igenom.\n\n"
    )

    base = (
        f"## Uppdrag\nDu skriver uppföljning nr {sekvens} till {company_name} åt {tenant_name}. "
        f"Prospektet har inte svarat på tidigare mejl.\n\n"
        f"{tilltalsblock}"
        + (
            f"## Produkten\n{produkttext}\nMejlet handlar bara om den här produkten, med just det namnet; "
            "nämn ingen annan av kundens produkter.\n\n"
            if produkttext else ""
        )
        + (f"{erbjudanden.uppfoljningsblock(villkor, kort=sekvens > 1)}\n\n" if erbjudande else "")
        + _om_bolaget(str(prospekt.get("lagesbeskrivning") or ""), citat)
        + f"## Tonen\n{svarston.tontext(ton)}\n\n"
        + f"{context_pack}\n\n"
        f"## Tidigare mejl i tråden (skriv INTE om dem, upprepa inte innehållet)\n{historik}\n\n"
        f"## Uppdraget i det här mejlet\n{_vinkel(sekvens, max_uppf)}"
    )

    ledger = RunLedger(satisfied={"context_pack"})
    trace = RunTrace()
    steps = FOLLOWUP_V1.steps
    uppgift = (
        f"Skriv uppföljningsmejlet enligt uppdraget ovan, högst {_krav(sekvens, max_uppf).max_ord} ord och kortare än "
        "det förra mejlet. Skriv som en människa som kom att tänka på en sak, inte som en påminnelse: nämn inte att de "
        "inte svarat. Påstå ingenting som inte står i underlaget, och gissa aldrig hur deras vardag ser ut (ingen "
        "arbetsbelastning, inget \"fullt upp\"). Börja inte med hur många anställda de har: det vet de. Korta "
        "meningar, högst tjugo ord var, med ord man säger högt: \"hittar nya kunder åt er\", inte \"effektiviserar "
        "prospekteringen\". Ämnesraden är två till fem ord, utan bolagets namn och utan "
        "produkten. Skriv ingen hälsningsfras sist: signaturen läggs på automatiskt. "
        "Returnera JSON: subject (svenska, ren text), body (svenska, ren text)."
    )

    draft = await run_step(
        steps[0],
        ledger,
        trace,
        task=uppgift,
        case_context=base,
        playbook_role=_ROLL,
        instruktioner=lager,
    )

    async def skriv_om(utkast: dict[str, Any], fynd: list[str]) -> dict[str, Any]:
        return await run_step(
            steps[0],
            ledger,
            trace,
            task=uppgift
            + "\n\nDITT FÖRRA UTKAST FÄLLDES AV STILGRINDEN. Skriv om uppföljningen så att varje "
            "punkt nedan är åtgärdad; erbjudandets villkor och produktens namn står kvar i sak.\n\n"
            "## Fynd att åtgärda\n"
            + "\n".join(f"- {f}" for f in fynd)
            + f"\n\n## Förra utkastet\nÄmne: {utkast.get('subject', '')}\n\n{utkast.get('body', '')}",
            case_context=base,
            playbook_role=_ROLL,
            instruktioner=lager,
        )

    async def humanisera(utkast: dict[str, Any]) -> dict[str, Any]:
        return await run_step(
            steps[1],
            ledger,
            trace,
            task=(
                "Gör texten till naturlig svenska enligt skillen. Behåll all "
                "sakinformation, erbjudandet och dess siffror, lägg inte till nya påståenden. "
                "Returnera JSON: final_subject (svenska), final_body (svenska, ren text)."
            ),
            case_context=(
                f"{base}\n\n## Text att humanisera\n"
                f"Ämne: {utkast.get('subject', '')}\n\n{utkast.get('body', '')}"
            ),
            playbook_role=_ROLL,
            instruktioner=lager,
        )

    def version(h: dict[str, Any], d: dict[str, Any]) -> dict[str, Any]:
        return {"subject": h.get("final_subject") or d.get("subject"), "body": h.get("final_body") or d.get("body")}

    andra = [
        str(r.get("body") or "") for r in await storage.list_review_queue(tenant_id, limit=200)
        if r.get("thread_id") != thread_id
    ]

    # Allt uppföljningen får hämta fakta ur: samma sak som prompten visar.
    underlag = "\n".join([
        context_pack, skickat, str(prospekt.get("lagesbeskrivning") or ""), *citat, produkttext, str(villkor or ""),
        *(erbjudande.amnen if erbjudande else ()), tenant_name, company_name, str(mottagare or ""), namn,
        str(installningar.get("profil") or ""),
    ])

    def fynd_i(utkast: dict[str, Any]) -> list[str]:
        return _stilfynd(utkast, villkor=villkor, produkt=produktnamn, bolag=company_name,
                         amne_i_kod=amne_i_kod, andra=andra, sekvens=sekvens, max_uppfoljningar=max_uppf,
                         underlag=underlag)

    # Högst EN omskrivning (Sebbe 2026-12-13; förut upp till tre): versionen med
    # minst fynd köas, vid lika den senaste, och kvarvarande fynd tvingar
    # granskning.
    basta = version(await humanisera(draft), draft)
    basta_fynd = fynd_i(basta)
    if basta_fynd:
        draft = await skriv_om(basta, basta_fynd)
        nytt = version(await humanisera(draft), draft)
        kvar = fynd_i(nytt)
        if len(kvar) <= len(basta_fynd):
            basta, basta_fynd = nytt, kvar

    subject = strip_markdown(basta.get("subject") or "").strip()
    body = sign_off(strip_markdown(basta.get("body") or "").strip(), tenant_name)
    body = ratta_tilltal(body, mottagare, prospect_email)
    # "Hej Johan,\n\nni har jour": ny rad efter hälsningen börjar med versal.
    body = _GEMEN_FORST.sub(lambda m: m.group(1) + m.group(2).upper(), body)
    subject, body = ett_bolagsnamn(amne_utan_namn(subject, company_name), body, company_name)
    if stil.produktslag(produktnamn):
        # Snajps agenter är aldrig "hon" (Snajps instruktion): humanizern förde
        # in det efter grinden i två av tolv i provet 2026-10-31, och i tre av
        # 382 i omskrivningen samma dag, två av dem om Supportagenten. Sista
        # nätet i kod, samma igenkänning som fyndet iris_hon.
        body = _HON_FORST.sub(lambda m: f"{m.group(1)}Den", body)

    if erbjudande:
        # En rad ur kundens lista som tråden inte redan burit, i mejlets
        # tilltal; och villkorens "upp till" står kvar. FÖRE faktagrinden
        # (Antons beställning 2026-11-16): det som köas ska vara exakt det som
        # grindats. Ämnesraderna är kundens egen text och står därför i
        # faktaunderlaget nedan ("Support 24/7 för dina kunder" fälldes förut
        # på 24 och 7, och valdes därför efter grinden utan kontroll).
        # Ämnesraden väljs inte längre ur listan (Sebbe 2026-12-18): modellens
        # rad står kvar och har prövats av stilgrinden och amnesrad.py.
        body = erbjudanden.behall_upp_till(body, erbjudande.villkor)

    # INV-GROUND-001 gäller uppföljningar precis som första mejlet. Villkorens
    # siffror är kundens egna och får stå i mejlet, liksom lägesbeskrivningen
    # och researchens belägg om bolaget.
    facts = build_permitted_facts(
        context_pack=context_pack,
        research_evidence=tuple(sparad.get("research_evidence") or ()),
        offer_summary="\n".join([produkttext, str(villkor or "")]) if erbjudande else produkttext,
        brief=str(prospekt.get("lagesbeskrivning") or ""),
        tenant_name=tenant_name,
        company_name=company_name,
    )
    verdict = check_grounding(f"{subject}\n\n{body}", facts)
    # En ämnesrad ur kundens egen lista är kundens ord och ingen gissning:
    # "Hur vet ni vilka bolag ni borde ringa i dag?" stoppade annars samma
    # leads varje gång, eftersom raden väljs ur leadets id.
    egen_rad = bool(erbjudande) and subject.casefold() in {
        x.casefold() for r in erbjudande.amnen for x in (r, erbjudanden.till_ni(r))
    }
    gissningar = check_gissningar(body if egen_rad else f"{subject}\n\n{body}")
    eskalerade = [s.skill for s in trace.steps if s.escalated]
    # En platshållare, en punktlista eller en tidszon når aldrig kön.
    # Prövas på modellens råa text: strip_markdown tar bort "[namn]" och lämnar
    # en trasig mening efter sig.
    ratext = str(basta.get("body") or "")
    tonstopp = [f.text for f in _tonfynd(ratext, sekvens, max_uppf, underlag) if f.hart] if body else []

    utfall: dict[str, Any] = {
        "thread_id": thread_id,
        "sekvens": sekvens,
        "queued": False,
        "subject": subject,
        "produkt": produktnamn,
        "erbjudande": erbjudande.nyckel if erbjudande else None,
    }

    if not body or not verdict.ok or gissningar or eskalerade or tonstopp:
        utfall["stoppad"] = {
            "tom": not body,
            "grounding": verdict.as_report(),
            "gissningar": list(gissningar),
            "eskalerade_steg": eskalerade,
            "ton": tonstopp,
        }
    else:
        if ersatt:
            # Den gamla uppföljningen ställs in först nu, när den nya ska köas.
            await storage.cancel_pending_sends(tenant_id, thread_id)
        # sequence_index avgör autonomifrågan: uppföljningar (index > 0) går
        # utan granskning på `meeting` och `auto_send` (allowed_action).
        # Antons regel 2026-10-07 (alltid utkast) är struken 2026-12-04:
        # uppföljningarna följer arbetsytans nivå igen. Testläget, saknad
        # schemaläggare och kvalitets-/stilfynd tvingar fortfarande granskning
        # i _queue_outreach_draft_impl.
        context = OutreachContext(
            storage=storage,
            tenant_id=tenant_id,
            thread_id=thread_id,
            prospect_email=prospect_email,
            sequence_index=int(thread.get("outbound_sent_count") or sekvens),
        )
        svar = json.loads(
            await _queue_outreach_draft_impl(
                context,
                subject=subject or f"Uppföljning — {company_name}",
                body=body,
                language_state=str(thread.get("language_state") or "sv"),
                humanizer_variant=last_humanizer_variant(trace.skills_used),
                # Kvarvarande stilfynd syns för granskaren som "Stil: …".
                stilkontroll=True,
                force_review=bool(basta_fynd),
                avslutning=svarston.avslutning(ton, "sv"),
            )
        )
        utfall["queued"] = bool(svar.get("queued"))
        utfall["status"] = "awaiting_review" if svar.get("awaiting_review") else "queued"
        utfall["queue_item_id"] = svar.get("queue_item_id")

    await storage.log_agent_run(
        tenant_id,
        agent_type="leads_followup",
        pack_version=pack_version(FOLLOWUP_V1.name, lager.hash),
        skills_used=trace.skills_used,
        input_text=f"uppföljning {sekvens} till {company_name}",
        output_text=f"{subject}\n\n{body}",
        step_log=trace.as_log(),
        prompt_lager=trace.lagertexter(),
        tokens_in=trace.total_tokens_in,
        tokens_out=trace.total_tokens_out,
        latency_ms=int((time.monotonic() - started) * 1000),
        model=f"{settings.llm_provider}:{settings.model}",
    )
    return utfall
