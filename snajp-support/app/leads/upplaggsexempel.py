"""Visa exempel: ett provutkast i ett sparat upplägg (planen P6 steg 6).

Samma kedja som ett riktigt utkast (`run_outreach_draft_v2` med
`torr_prospekt`), mot ett bolag ur kundens senaste körning som har sparad
research. Inget köas, ingen tråd skapas, inget erbjudande eller upplägg sparas
på någon tråd och inget mejl går ut. Kostar två till sex modellanrop, som ett
riktigt utkast.

Förlopp och utfall skrivs på upplägget (`leads_upplagg.exempel`), så att de
finns kvar efter en omladdning (projektregeln om förlopp, 2026-10-10):

    {status: pagar|klar|fel, startad_at, klar_at, bolag, amne, text,
     fynd: [{kod, beskrivning}], fel}

Ett prov som stått som pågående längre än `AVBRUTET_EFTER` visas som avbrutet:
processen som skrev det finns inte längre (en deploy mitt i provet).
"""

from __future__ import annotations

import asyncio
import json
import logging
from datetime import datetime, timedelta, timezone
from typing import Any

from . import sparad_research
from . import stilkontroll as stil
from . import upplagg as upplagg_modul
from .. import omfang

logger = logging.getLogger("snajp-support.leads.upplaggsexempel")

AVBRUTET_EFTER = timedelta(minutes=5)
#: Så många körningar och bolag som söks igenom efter ett med research.
_KORNINGAR = 5
_BOLAG = 25
TEXT_MAX = 6000

#: Bakgrundsjobben som pågår, så att de inte städas bort mitt i provet.
_PAGAENDE: set[asyncio.Task] = set()


#: Provets fynd på engelska, per kod (granskningen av P6, S4). Stilkontrollens
#: `beskrivning` är svensk och bär ibland mejlets egna ord; gränssnittet visar
#: den här texten när språket är engelska. En okänd kod får `FYND_EN_ANNAT`.
FYND_EN: dict[str, str] = {
    "stoppat": "A real draft would have gone to a person for review instead of the queue.",
    "halsningsfras": "The greeting or sign-off does not follow the rules for the email.",
    "tankstreck": "The body text has a dash between words.",
    "smicker": "The email flatters or judges the recipient.",
    "jag_ser_att": "The email opens with our own observation (\"I see that ...\").",
    "vi_har_skapat": "The email says \"we have created/developed\".",
    "ar_en_ai_agent": "The email says \"X is an AI agent that ...\".",
    "effektivisera": "The email uses empty words about efficiency or optimising.",
    "i_dagens": "The email says \"in today's ...\".",
    "utropstecken": "The email has an exclamation mark.",
    "halv_inbjudan": "The ending is half a sentence, neither a question nor an invitation.",
    "antagande_om_dem": "The email makes an assumption about the recipient.",
    "superlativ": "The email uses a superlative.",
    "mall_ingang": "The opening reads like a template for the industry.",
    "generell_ingang": "The opening is general and could be sent to anyone.",
    "registerfakta_i_ingangen": "The opening is built on facts from the company register.",
    "slentrian_ingang": "The opening is a routine phrase.",
    "uppraknad_ingang": "The opening lists things instead of saying one.",
    "mallord_i_ingangen": "The opening has a template word.",
    "kopierat_exempel": "The email copies an example from the instructions.",
    "kritisk_ingang": "The opening criticises the recipient.",
    "du_och_ni": "The email mixes the singular and plural you.",
    "ni_till_person": "The email uses the plural you to a named person.",
    "samma_start": "Several sentences start the same way.",
    "b_utan_fraga": "A short email of type B does not end with a question.",
    "b_kravande_ingang": "The opening of the short email is demanding.",
    "slutar_utan_fraga": "The email should end with a question but does not.",
    "slutar_med_fraga": "The email should not end with a question but does.",
    "kravande_ingang": "The opening is demanding.",
    "bolagsbeskrivning": "The email describes the recipient's own company back to them.",
    "tredje_person": "The email talks about the recipient in the third person.",
    "b_konstaterande_ingang": "The opening states what the recipient already knows about their own work.",
    "svara_sa_avslut": "The ending asks the recipient to just reply.",
    "for_langt": "The email is longer than the format allows.",
    "lang_mening": "A sentence is too long.",
    "kolonlista": "The email has a list after a colon.",
    "namn_i_amnet": "The company's name is in the subject line.",
    "produkt_i_amnet": "The product is in the subject line.",
    "samma_amne": "The subject line starts like another email's.",
    "langt_amne": "The subject line is longer than eight words.",
    "erbjudande_siffror": "The numbers in the offer's terms are missing from the email.",
    "erbjudande_produkt": "The product is not named.",
    "agent_efter_loftet": "The agent is named only after the promise; say what it does before the numbers.",
    "fel_moment": "The email talks about the wrong part of the work for the agent.",
    "fel_sak": "The email promises something the agent does not do.",
    "iris_hon": "Iris is called \"she\"; write \"Iris\" or \"it\".",
    "fel_agent": "The email names the wrong agent.",
    "snajp_produkt_hos_kund": "The email names Snajp's own products instead of the customer's.",
    "samma_ingang": "The opening is the same as another email's in the run.",
    "samma_argument": "The argument for the industry repeats the wording of another email.",
    "samma_konstruktion": "The opening is built like another email's in the run.",
    "samma_fras": "The opening shares a phrase with another email in the run.",
    "samma_uppmaning": "The call to action is the same as another email's in the run.",
    "samma_grepp": "Several openings in the run use the same device.",
    "kopierad_forebild": "The email copies the customer's model email.",
}
FYND_EN_ANNAT = "The style check made a note on the email."

#: Felet när provet inte gick att skriva, som en kod (granskningen av P6, S4):
#: aldrig felklassens namn, som bara går till loggen. Gränssnittet översätter.
FELKODER = ("tidsgrans", "leverantor", "okant")


def fynd_en(kod: str) -> str:
    return FYND_EN.get(kod, FYND_EN_ANNAT)


def felkod(fel: BaseException) -> str:
    """Felets kategori: en tidsgräns, ett fel hos modelleverantören, eller okänt."""
    if isinstance(fel, (TimeoutError, asyncio.TimeoutError)):
        return "tidsgrans"
    namn = type(fel).__name__
    modul = (type(fel).__module__ or "").split(".")[0]
    if modul in ("httpx", "httpcore", "aiohttp", "google", "openai", "anthropic", "vertexai") or any(
        ord_ in namn for ord_ in ("Quota", "RateLimit", "Provider", "Leverantor", "LLM", "Llm")
    ):
        return "leverantor"
    return "okant"


def _nu() -> datetime:
    return datetime.now(timezone.utc)


def _tid(varde: Any) -> datetime | None:
    if isinstance(varde, datetime):
        return varde if varde.tzinfo else varde.replace(tzinfo=timezone.utc)
    try:
        tid = datetime.fromisoformat(str(varde).replace("Z", "+00:00"))
    except (TypeError, ValueError):
        return None
    return tid if tid.tzinfo else tid.replace(tzinfo=timezone.utc)


def for_kunden(exempel: Any, *, nu: datetime | None = None) -> dict[str, Any] | None:
    """Exemplet som API:t lämnar det. Ett pågående prov äldre än fem minuter
    är avbrutet. Tolerant läst: ett oläsbart värde är inget exempel."""
    if isinstance(exempel, str):
        try:
            exempel = json.loads(exempel)
        except ValueError:
            return None
    if not isinstance(exempel, dict) or exempel.get("status") not in ("pagar", "klar", "fel"):
        return None
    ut = {
        "status": exempel["status"],
        "startad_at": exempel.get("startad_at"),
        "klar_at": exempel.get("klar_at"),
        "bolag": exempel.get("bolag") or "",
        "amne": exempel.get("amne") or "",
        "text": exempel.get("text") or "",
        "fynd": [
            {
                "kod": str(f.get("kod") or ""),
                "beskrivning": str(f.get("beskrivning") or ""),
                # Ett prov sparat före rättningen har ingen engelsk text: den tas ur koden.
                "beskrivning_en": str(f.get("beskrivning_en") or fynd_en(str(f.get("kod") or ""))),
            }
            for f in exempel.get("fynd") or []
            if isinstance(f, dict)
        ],
        # Ett äldre prov bar felklassens namn: det blir okänt.
        "fel": (exempel.get("fel") if exempel.get("fel") in FELKODER else "okant") if exempel.get("fel") else None,
    }
    if ut["status"] == "pagar":
        startad = _tid(ut["startad_at"])
        if startad is None or (nu or _nu()) - startad > AVBRUTET_EFTER:
            ut["status"] = "avbrutet"
    return ut


def pagar(exempel: Any, *, nu: datetime | None = None) -> bool:
    return (for_kunden(exempel, nu=nu) or {}).get("status") == "pagar"


async def valj_bolag(
    storage, tenant_id: str, produkt_id: str | None = None
) -> tuple[dict[str, Any], dict[str, Any]] | None:
    """Bolaget provet skrivs mot: ur kundens senaste körningar, det första som
    har sparad research med citat och en mejladress. Ett lead som hör till en
    annan produkt hoppas över. None när kunden inte har något sådant."""
    kandidater: list[str] = []
    for rad in await storage.list_leads_korningar(tenant_id, limit=_KORNINGAR):
        korning = rad.get("korning") if isinstance(rad.get("korning"), dict) else {}
        for jobb in korning.get("jobs") or []:
            pid = str((jobb or {}).get("prospect_id") or "")
            if pid and pid not in kandidater:
                kandidater.append(pid)
    for prospect_id in kandidater[:_BOLAG]:
        prospekt = await storage.get_prospect(tenant_id, prospect_id)
        if not prospekt or not prospekt.get("contact_email"):
            continue
        if produkt_id and prospekt.get("produkt_id") and str(prospekt["produkt_id"]) != str(produkt_id):
            continue
        sparad = await sparad_research.las(storage, tenant_id, prospect_id)
        if sparad and sparad.get("citat"):
            return prospekt, sparad
    return None


def _underlag(sparad: dict[str, Any], prospekt: dict[str, Any], produktnamn: str) -> str:
    """Researchsammanfattningen utkastet läser. Samma fält som det riktiga
    utkastet får (api/leads.py, `_run_batch_prospect`), utom mottagarens namn:
    provet skrivs utan namngiven mottagare."""
    return json.dumps(
        {
            "company_summary": sparad.get("company_summary"),
            "qualified": sparad.get("qualified"),
            "likely_pains": sparad.get("likely_pains"),
            "trigger_events": sparad.get("trigger_events"),
            "motivering": sparad.get("motivering"),
            "vinklar": sparad.get("vinklar"),
            "uppfyllda_kriterier": sparad.get("uppfyllda_kriterier"),
            "webbsignaler": sparad.get("webbsignaler"),
            "citat": (sparad.get("citat") or [])[:6],
            "lagesbeskrivning": sparad.get("lagesbeskrivning"),
            "mottagare": {"namn": None, "roll": prospekt.get("contact_role")},
            "vald_produkt": produktnamn,
            "tar_mest_tid": sparad.get("tar_mest_tid"),
        },
        ensure_ascii=False,
        default=str,
    )


async def _spara(storage, tenant_id: str, upplagg_id: str, exempel: dict[str, Any]) -> None:
    await storage.uppdatera_upplagg(tenant_id, upplagg_id, exempel=exempel)


async def markera_start(storage, tenant_id: str, upplagg_id: str, bolag: str) -> dict[str, Any] | None:
    """Markerar provet som pågående, eller None när ett annat prov hann före
    (en villkorad skrivning i lagringen, så att två snabba klick inte startar
    två modellkörningar)."""
    nu = _nu()
    exempel = {
        "status": "pagar", "startad_at": nu.isoformat(), "klar_at": None, "bolag": bolag,
        "amne": "", "text": "", "fynd": [], "fel": None,
    }
    if not await storage.borja_upplaggsexempel(tenant_id, upplagg_id, exempel, pagar_sedan=nu - AVBRUTET_EFTER):
        return None
    return exempel


async def kor(
    storage,
    tenant: dict[str, Any],
    rad: dict[str, Any],
    prospekt: dict[str, Any],
    sparad: dict[str, Any],
    *,
    startad_at: str,
    skriv_utkast: Any = None,
) -> dict[str, Any]:
    """Skriver provet och sparar utfallet på upplägget. Kastar aldrig: ett fel
    blir `fel` med skäl, så att den som startade provet ser vad som hände."""
    tenant_id = tenant["tenant_id"]
    bolag = prospekt.get("company_name") or ""
    grund = {"startad_at": startad_at, "bolag": bolag}
    try:
        from ..agent.leads_research_v2 import run_outreach_draft_v2
        from .context_pack import build_context_pack
        from .discovery import mottagare

        produkt = await storage.hamta_produkt(tenant_id, str(rad["produkt_id"])) or {}
        produktnamn = str(produkt.get("namn") or "")
        context_pack, _saknas = await build_context_pack(storage, tenant_id)
        utkast = await (skriv_utkast or run_outreach_draft_v2)(
            storage,
            tenant_id,
            thread_id=f"exempel-{rad['id']}",
            prospect_email=mottagare(prospekt) or str(prospekt.get("contact_email") or ""),
            tenant_name=tenant.get("tenant_name") or "",
            company_name=bolag,
            offer_summary=f"{produktnamn}: {produkt.get('nytta') or ''}".strip(),
            context_pack=context_pack,
            brief="",
            research_summary=_underlag(sparad, prospekt, produktnamn),
            research_evidence=tuple(sparad.get("research_evidence") or ()),
            is_test=True,
            struktur=str(rad["id"]),
            torr_prospekt=str(prospekt["id"]),
        )
        text = str(utkast.get("body") or "")[:TEXT_MAX]
        upplagg = upplagg_modul.fran_rad(rad)
        fynd = [
            {"kod": a.kod, "beskrivning": a.beskrivning, "beskrivning_en": fynd_en(a.kod)}
            for a in (
                stil.kontrollera(
                    text, struktur=upplagg.struktur, tak=upplagg.ordtak, bolag=bolag,
                    regler=upplagg.grindregler(upplagg.ordtak) if upplagg.eget else None,
                ).anmarkningar
                + upplagg_modul.fynd_mot_upplagg(text, upplagg)
                if text.strip()
                else []
            )
        ]
        if utkast.get("escalated") and utkast.get("escalation_reason"):
            # Ett riktigt utkast hade gått till en människa i stället för kön.
            fynd.insert(0, {
                "kod": "stoppat", "beskrivning": str(utkast["escalation_reason"]), "beskrivning_en": fynd_en("stoppat"),
            })
        exempel = {
            **grund, "status": "klar", "klar_at": _nu().isoformat(),
            "amne": str(utkast.get("subject") or "")[:300], "text": text, "fynd": fynd, "fel": None,
        }
    except Exception as fel:  # noqa: BLE001 - provet ska sluta i ett besked, inte i tystnad
        logger.exception("Provutkastet för upplägg %s misslyckades", rad.get("id"))
        exempel = {
            **grund, "status": "fel", "klar_at": _nu().isoformat(), "amne": "", "text": "", "fynd": [],
            # En kod, inte meddelandet och inte klassens namn: ett leverantörsfel kan
            # bära en adress eller en nyckel, och klassen säger ingenting till kunden.
            # Klassen står i loggen ovan.
            "fel": felkod(fel),
        }
    try:
        # Har fälten ändrats under provet (PUT tömmer exemplet) visar utfallet
        # ett upplägg som inte längre finns: det sparas inte.
        nu_rad = await storage.hamta_upplagg(tenant_id, str(rad["id"])) or {}
        nu_ex = for_kunden(nu_rad.get("exempel")) or {}
        if nu_ex.get("startad_at") == startad_at:
            await _spara(storage, tenant_id, str(rad["id"]), exempel)
    except Exception:  # noqa: BLE001
        logger.exception("Kunde inte spara provutkastet för upplägg %s", rad.get("id"))
    return exempel


def starta_i_bakgrunden(coro) -> None:
    uppgift = asyncio.create_task(omfang.bakgrund(coro))
    _PAGAENDE.add(uppgift)
    uppgift.add_done_callback(_PAGAENDE.discard)
