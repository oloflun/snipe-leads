"""Kalendervyn: det som har en tid, på samma tidslinje (planen 2026-12-04, del H).

Låg förut i app/kalender.py. Flyttad hit när kalenderkopplingen (del F) gjorde
`app/kalender/` till ett paket.

En läsande väg och inget annat. Ingenting lagras här: posterna komponeras vid
läsning ur källorna, som postens tidslinje (app/crm/tidslinje.py), och en post
leder tillbaka till den panel där den bor.

Källorna, och vad arbetsytan måste ha för att de ska läsas:

- **Leads** (produkten): mötena (`lead_moten`, del E) med en tid i intervallet,
  Iris uppgifter med förfallodag, konversationernas återkomdatum och samtalens
  återkomster i återkopplingen och ringlistan.
- **Snajp CRM** (tillägget): uppgifterna i CRM:et med förfallotid.

Webbplatsbedömningen följer aldrig med: prospektet läses bara för bolagets
namn, med en uttrycklig nyckel, och samtalslistans rader skärs ned till
id, namn och datum.

Ett möte som avbokats står inte i kalendern. Ett möte utan tid kan inte stå på
en dag; det syns i Väntar på dig som Ange tid (del E steg 15).
"""

from __future__ import annotations

import asyncio
from datetime import date, datetime, time, timedelta, timezone
from typing import Any

#: Högst så många dagar per läsning: en månadsvy med grannveckorna ryms gott.
MAX_DAGAR = 62
#: Mötena som står i kalendern. Avbokade och de som fortfarande förhandlas utan tid står inte.
KALENDERLAGEN = ("bekraftad", "inbjuden", "accepterad", "ombokas", "genomford", "uteblev")
TYPER = ("mote", "uppgift", "irisuppgift", "aterkom", "samtal")


class Intervallfel(ValueError):
    """Intervallet går inte att läsa."""


def intervall(fran: date, till: date) -> tuple[date, date]:
    """`till` är sista dagen, inräknad. Kastar Intervallfel vid fel ordning eller för långt."""
    if till < fran:
        raise Intervallfel("Slutet ligger före början.")
    if (till - fran).days + 1 > MAX_DAGAR:
        raise Intervallfel(f"Högst {MAX_DAGAR} dagar åt gången.")
    return fran, till


def _datum(varde: Any) -> date | None:
    if varde in (None, ""):
        return None
    if isinstance(varde, datetime):
        return varde.date()
    if isinstance(varde, date):
        return varde
    try:
        return date.fromisoformat(str(varde)[:10])
    except ValueError:
        return None


def _tid(varde: Any) -> datetime | None:
    if varde in (None, ""):
        return None
    if isinstance(varde, datetime):
        tid = varde
    else:
        try:
            tid = datetime.fromisoformat(str(varde).replace("Z", "+00:00"))
        except ValueError:
            return None
    return tid if tid.tzinfo else tid.replace(tzinfo=timezone.utc)


def _post(typ: str, nyckel: str, *, start: str, slut: str | None = None, heldag: bool, rubrik: str | None,
          under: str | None = None, lank: tuple[str, str] | None = None, **detalj: Any) -> dict[str, Any]:
    return {
        "id": f"{typ}:{nyckel}", "typ": typ, "start": start, "slut": slut, "heldag": heldag,
        "rubrik": rubrik or None, "under": under or None,
        "lank": {"slag": lank[0], "id": lank[1]} if lank and lank[1] else None,
        "detalj": {k: v for k, v in detalj.items() if v is not None},
    }


def _i(dag: date | None, fran: date, till: date) -> bool:
    return dag is not None and fran <= dag <= till


async def _bolagsnamn(storage: Any, tenant_id: str, prospekt_ids: set[str]) -> dict[str, str | None]:
    """Bolagets namn per lead, och inget annat ur prospektet."""
    async def ett(pid: str) -> tuple[str, str | None]:
        p = await storage.get_prospect(tenant_id, pid) or {}
        return pid, p.get("company_name")

    return dict(await asyncio.gather(*(ett(pid) for pid in sorted(prospekt_ids))))


async def _moten(storage: Any, tenant_id: str, fran: date, till: date, zon: Any) -> list[dict[str, Any]]:
    borjan = datetime.combine(fran, time.min, tzinfo=zon)
    slutet = datetime.combine(till + timedelta(days=1), time.min, tzinfo=zon)
    moten = await storage.list_moten(tenant_id, lagen=list(KALENDERLAGEN), fran=borjan, till=slutet)
    namn = await _bolagsnamn(storage, tenant_id, {str(m["prospect_id"]) for m in moten})
    ut = []
    for m in moten:
        start, slut = _tid(m.get("start_at")), _tid(m.get("slut_at"))
        if start is None:
            continue
        trad = str(m["thread_id"]) if m.get("thread_id") else None
        ut.append(_post(
            "mote", str(m["id"]), start=start.isoformat(), slut=slut.isoformat() if slut else None, heldag=False,
            rubrik=namn.get(str(m["prospect_id"])), under=m.get("deltagare_namn"),
            lank=("konversation", trad) if trad else ("lead", str(m["prospect_id"])),
            lage=m.get("lage"), form=m.get("form"), tidszon=m.get("tidszon"), lead=str(m["prospect_id"]),
        ))
    return ut


async def _irisuppgifter(storage: Any, tenant_id: str, fran: date, till: date) -> list[dict[str, Any]]:
    rader = [u for u in await storage.list_lead_tasks(tenant_id, bara_oppna=True) if _i(_datum(u.get("forfaller")), fran, till)]
    namn = await _bolagsnamn(storage, tenant_id, {str(u["prospect_id"]) for u in rader})
    return [
        _post("irisuppgift", str(u["id"]), start=_datum(u["forfaller"]).isoformat(), heldag=True, rubrik=u.get("titel"),
              under=namn.get(str(u["prospect_id"])), lank=("lead", str(u["prospect_id"])))
        for u in rader
    ]


async def _aterkom(storage: Any, tenant_id: str, fran: date, till: date) -> tuple[list[dict[str, Any]], set[tuple[str, date]]]:
    """Konversationernas återkomdatum. Returnerar också (lead, dag) så att samma
    återkomst inte står två gånger när samtalslistan bär samma datum."""
    try:
        tradar = await storage.konversationstradar(tenant_id)
    except Exception:  # noqa: BLE001 — före migration 149 i en miljö: inga återkomdatum
        return [], set()
    ut, sedda = [], set()
    for t in tradar:
        dag = _datum(t.get("aterkom_datum"))
        if not _i(dag, fran, till):
            continue
        sedda.add((str(t["prospect_id"]), dag))
        ut.append(_post("aterkom", str(t["thread_id"]), start=dag.isoformat(), heldag=True, rubrik=t.get("company_name"),
                        under=t.get("contact_name"), lank=("konversation", str(t["thread_id"])), lead=str(t["prospect_id"])))
    return ut, sedda


async def _samtal(storage: Any, tenant_id: str, fran: date, till: date, sedda: set[tuple[str, date]]) -> list[dict[str, Any]]:
    """Samtalens återkomster: återkopplingen och ringlistan, bara de där någon
    bett oss ringa en viss dag (utfallet Återkom). Raden skärs ned till id,
    namn och dag."""
    from ..api.leads_suite import _samtalsunderlag
    from ..leads import samtal

    prospekter, alla_samtal, forsta, aterkom, sparrar = await _samtalsunderlag(storage, tenant_id)
    idag = datetime.now(timezone.utc).date()
    ut = []
    for lista in ("aterkoppling", "ring"):
        for r in samtal.samtalslista(prospekter, alla_samtal, forsta, lista=lista, idag=idag, aterkom=aterkom, **sparrar):
            dag = _datum(r.get("nasta"))
            if r.get("senaste_utfall") != "aterkom" or not _i(dag, fran, till) or (r["prospect_id"], dag) in sedda:
                continue
            ut.append(_post("samtal", f"{lista}:{r['prospect_id']}", start=dag.isoformat(), heldag=True,
                            rubrik=r.get("company_name"), under=r.get("contact_name"),
                            lank=("samtal", r["prospect_id"]), lista=lista))
    return ut


async def _crmuppgifter(storage: Any, tenant_id: str, fran: date, till: date, zon: Any) -> list[dict[str, Any]]:
    from ..crm import lagring

    slutet = datetime.combine(till + timedelta(days=1), time.min, tzinfo=zon)
    rader, _ = await lagring.lista_poster(storage, tenant_id, "uppgift", limit=500, ordning="forfaller",
                                         fore={"forfaller_at": slutet.astimezone(timezone.utc).isoformat()})
    borjan = datetime.combine(fran, time.min, tzinfo=zon)
    ut = []
    for u in rader:
        tid = _tid(u.get("forfaller_at"))
        if tid is None or tid < borjan or u.get("status") == "klar":
            continue
        ut.append(_post("uppgift", str(u["id"]), start=tid.isoformat(), heldag=False, rubrik=u.get("titel"),
                        under=u.get("ansvarig"), lank=("uppgift", str(u["id"])), status=u.get("status")))
    return ut


async def poster(storage: Any, tenant_id: str, fran: date, till: date, *, leads: bool, crm: bool) -> dict[str, Any]:
    """Kalenderns poster för dagarna `fran` till och med `till`, i tidsordning
    (heldagsposter först på sin dag). `leads` och `crm` säger vilka källor
    arbetsytan har."""
    from ..leads import moten

    fran, till = intervall(fran, till)
    installningar = moten.installningar_ur(await storage.get_agent_settings(tenant_id, agent_type="leads"))
    zon = moten.zon(installningar)
    ut: list[dict[str, Any]] = []
    if leads:
        ut += await _moten(storage, tenant_id, fran, till, zon)
        ut += await _irisuppgifter(storage, tenant_id, fran, till)
        aterkom, sedda = await _aterkom(storage, tenant_id, fran, till)
        ut += aterkom
        ut += await _samtal(storage, tenant_id, fran, till, sedda)
    if crm:
        ut += await _crmuppgifter(storage, tenant_id, fran, till, zon)

    def ordning(p: dict[str, Any]) -> tuple[str, int, str, str]:
        if p["heldag"]:
            return p["start"], 0, "", p["id"]
        lokal = datetime.fromisoformat(p["start"]).astimezone(zon)
        return lokal.date().isoformat(), 1, lokal.isoformat(), p["id"]

    ut.sort(key=ordning)
    return {
        "fran": fran.isoformat(), "till": till.isoformat(), "tidszon": installningar["tidszon"],
        "kallor": {"leads": leads, "crm": crm}, "poster": ut,
    }
