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

logger = logging.getLogger("snajp-support.leads.upplaggsexempel")

AVBRUTET_EFTER = timedelta(minutes=5)
#: Så många körningar och bolag som söks igenom efter ett med research.
_KORNINGAR = 5
_BOLAG = 25
TEXT_MAX = 6000

#: Bakgrundsjobben som pågår, så att de inte städas bort mitt i provet.
_PAGAENDE: set[asyncio.Task] = set()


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
            {"kod": str(f.get("kod") or ""), "beskrivning": str(f.get("beskrivning") or "")}
            for f in exempel.get("fynd") or []
            if isinstance(f, dict)
        ],
        "fel": exempel.get("fel") or None,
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


async def markera_start(storage, tenant_id: str, upplagg_id: str, bolag: str) -> dict[str, Any]:
    exempel = {
        "status": "pagar", "startad_at": _nu().isoformat(), "klar_at": None, "bolag": bolag,
        "amne": "", "text": "", "fynd": [], "fel": None,
    }
    await _spara(storage, tenant_id, upplagg_id, exempel)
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
            {"kod": a.kod, "beskrivning": a.beskrivning}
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
            fynd.insert(0, {"kod": "stoppat", "beskrivning": str(utkast["escalation_reason"])})
        exempel = {
            **grund, "status": "klar", "klar_at": _nu().isoformat(),
            "amne": str(utkast.get("subject") or "")[:300], "text": text, "fynd": fynd, "fel": None,
        }
    except Exception as fel:  # noqa: BLE001 - provet ska sluta i ett besked, inte i tystnad
        logger.exception("Provutkastet för upplägg %s misslyckades", rad.get("id"))
        exempel = {
            **grund, "status": "fel", "klar_at": _nu().isoformat(), "amne": "", "text": "", "fynd": [],
            # Feltypen, inte meddelandet: ett leverantörsfel kan bära en adress eller en nyckel.
            "fel": type(fel).__name__,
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
    uppgift = asyncio.create_task(coro)
    _PAGAENDE.add(uppgift)
    uppgift.add_done_callback(_PAGAENDE.discard)
