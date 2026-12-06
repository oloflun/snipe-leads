"""Iris autopilot: en schemalagd leadskörning per vardag och kund (Anton
2026-10-10, docs/BESLUT.md).

Före 2026-10-10 startade ingenting en körning av sig själv; varje körning var
ett klick. Autopiloten startar EN Iris-körning (research och utkast) per vardag
från klockan KORTIMME, med kundens `automation.autopilot.leads_per_dag` leads
(standard 10, tak 50). Allt därefter går som en vanlig körning: utkasten,
uppföljningssvepet och svarshanteringen finns redan.

Vad som SKICKAS styrs av kontots spärr (`autonomy`, leads/autonomy.py) och av
utskicksloopen (`SEND_QUEUE_POLL_SECONDS`). Är den av, vilket den är i båda
miljöerna 2026-10-10, väntar varje utkast på en människas ja oavsett spärr.

Två lås, båda måste vara på:
  * miljöns `LEADS_AUTOPILOT=1` (av som standard, så att development, som
    speglar produktionen, aldrig startar körningar åt riktiga kunder av sig
    själv),
  * kundens `automation.autopilot.pa`.

En körning per dag, också när den står i kö (2026-11-30): körningens rad bär
ingen autopilotmärkning förrän motorn tagit den (`korning` är null i kön), så
nästa minutsvep såg den inte och startade en till. Dagens start skrivs därför
som en egen markörrad i liggaren (`markor_id`, scope 'autopilot'), i ett steg
som bara en kan vinna, också över flera processer.

Uppföljningarna går först (Antons beslut 2026-11-30, leads/dagstak.py):
`leads_per_dag` är dagens antal för autopiloten, uppföljningar och nya leads
tillsammans. Dagens körning beställer det som är kvar när dagens uppföljningar
är räknade, och startar inte alls om de tagit hela antalet.

Körs varje minut från leads-städaren (jobs/stadare.py). Kastar aldrig."""
from __future__ import annotations

import asyncio
import logging
import os
from datetime import datetime, timezone
from typing import Any

from . import automation, dagstak
from .timing_gate import STOCKHOLM, is_blocked_day
from .. import omfang

logger = logging.getLogger("snajp-support.leads.autopilot")

#: Körningen startar tidigast så här dags (svensk tid), så att utkasten är
#: klara när sändfönstret öppnar 08:00.
KORTIMME = 6


#: Liggarens scope för markören på dagens autopilotkörning.
MARKOR = "autopilot"


def aktiv() -> bool:
    return os.environ.get("LEADS_AUTOPILOT", "").strip() == "1"


def markor_id(tenant_id: str, nu: datetime) -> str:
    """Liggarens id för kundens autopilotkörning den svenska dagen `nu` ligger i."""
    return f"autopilot:{tenant_id}:{nu.astimezone(STOCKHOLM).date().isoformat()}"


def ska_kora(regler: dict[str, Any], korningar: list[dict[str, Any]], nu: datetime) -> bool:
    """Ren funktion: ska kunden få dagens autopilotkörning nu?"""
    if not regler["autopilot"]["pa"]:
        return False
    lokal = nu.astimezone(STOCKHOLM)
    if is_blocked_day(lokal) or lokal.hour < KORTIMME:
        return False
    idag = lokal.date()
    for rad in korningar:
        k = rad.get("korning") or {}
        skapad = rad.get("created_at")
        if isinstance(skapad, str):
            try:
                skapad = datetime.fromisoformat(skapad)
            except ValueError:
                continue
        if k.get("autopilot") and isinstance(skapad, datetime) and skapad.astimezone(STOCKHOLM).date() == idag:
            return False
        # En vilande körning (korning.vila) står kvar i processing tills den
        # når målet, och väcks en gång per dygn: den ÄR kundens dagliga försök.
        # Autopiloten startar därför ingen ny bredvid den. Annars samlas en
        # vilande körning per dag på hög i en målgrupp som inte räcker, och var
        # och en kostar en väckning om dygnet (beslut 2026-11-25, BESLUT.md).
        if rad.get("status") in ("queued", "processing") and k.get("autopilot"):
            return False
    return True


async def svep(app_state: Any, *, nu: datetime | None = None) -> list[str]:
    """Startar dagens körning hos varje kund där autopiloten är på.
    Returnerar de startade körningarnas job_id."""
    if not aktiv():
        return []
    nu = nu or datetime.now(timezone.utc)
    storage = app_state.storage
    if await storage.spegel_info():
        # Bara main kör autopiloten; en spegel får körningarna via synken.
        return []
    startade: list[str] = []
    for tenant in await storage.list_tenants():
        tid = tenant["id"]
        try:
            regler = automation.normalisera(
                (await storage.get_agent_settings(tid, agent_type="leads")).get("automation")
            )
            if not ska_kora(regler, await storage.list_leads_korningar(tid, limit=20), nu):
                continue
            # Testläget (app/testlage.py): autopiloten startar inga körningar
            # hos en kund i testläge. Kunden startar sina tio själv.
            from .. import testlage

            if await testlage.ar_testlage(storage, tid, slug=tenant.get("slug")):
                continue
            markor = markor_id(tid, nu)
            if await storage.get_leads_job_status(tid, markor) == "completed":
                continue  # dagens körning är startad, också om den står i kö
            # Uppföljningarna först: dagens körning beställer det som är kvar
            # av kundens antal per dag.
            idag = await storage.autopilot_idag(tid, sedan=dagstak.dagens_start(nu))
            antal = regler["autopilot"]["leads_per_dag"] - int(idag["uppfoljningar"] or 0)
            if antal < 1:
                _logga_en_gang("uppfoljningar", tid, nu, regler["autopilot"]["leads_per_dag"], 0)
                continue
            # Dagstaket (leads/dagstak.py, Anton 2026-11-29) räknar kundens egna
            # körningar och autopilotens tillsammans. Ryms inte dagens körning
            # startas den inte, och sänks aldrig (regel 23): ett nytt försök
            # varje minut, till midnatt eller tills en körning fallit.
            kvar = await dagstak.kvar_idag(storage, tid, nu=nu)
            if kvar is not None and antal > kvar:
                _logga_en_gang("dagstak", tid, nu, antal, kvar)
                continue
            if not await storage.ledger_reservera(tid, job_id=markor, scope=MARKOR, bestallt=antal):
                continue  # en annan process hann före
            try:
                startade.append(await _starta(app_state, tenant, antal, struktur=regler["struktur"], nu=nu))
            except BaseException:
                # Starten föll (budgeten, ett avvisat tak): markören släpps, så
                # att nästa varv får försöka igen.
                await storage.ledger_slapp(tid, markor)
                raise
        except Exception:  # noqa: BLE001 — en kund stoppar inte de andra
            logger.exception("Autopiloten kunde inte starta en körning för %s.", tid)
    return startade


#: (skäl, kund, svensk dag) som redan loggat att autopilotens körning inte
#: startade, så att minutsvepet inte skriver samma rad hela dagen.
_DAGSTAK_LOGGAT: set[tuple[str, str, str]] = set()


def _logga_en_gang(skal: str, tid: str, nu: datetime, antal: int, kvar: int) -> None:
    dag = nu.astimezone(STOCKHOLM).date().isoformat()
    if (skal, tid, dag) in _DAGSTAK_LOGGAT:
        return
    if len(_DAGSTAK_LOGGAT) > 10_000:
        _DAGSTAK_LOGGAT.clear()
    _DAGSTAK_LOGGAT.add((skal, tid, dag))
    if skal == "uppfoljningar":
        logger.info(
            "Autopiloten: dagens uppföljningar för %s har tagit hela antalet (%s per dag); ingen körning i dag.",
            tid, antal,
        )
        return
    logger.info(
        "Dagstaket: autopilotens körning för %s (%s leads) startas inte i dag, %s kvar under taket.",
        tid, antal, kvar,
    )


def adminlage(
    regler: dict[str, Any], *, aktiv: bool, testlage: bool, aktiv_kund: bool = True, spegel: bool = False
) -> dict[str, Any]:
    """Ren funktion: autopilotens läge för Admin › Kunder (tillägg E i
    docs/plan-buddy/00-INSTRUKTION.md), så att det syns vem som får körningar
    innan `LEADS_AUTOPILOT` ändras. Samma lås som `svep()`, utan dagens detaljer
    (granskningen 2026-12-06: listan sa "på" om kunder svepet aldrig ser):

      av        kundens autopilot är av
      pausad    kunden är pausad eller avstängd (ss_tenants.active = false): svepet
                läser bara aktiva kunder (storage.list_tenants)
      spegel    miljön är en spegel (development): svepet startar inget här, main
                kör och synken för över körningarna
      testlage  kunden är i testläge: ingen körning, inte heller när låset slås på
      avstangd  på hos kunden, men miljöns lås är av: startar när LEADS_AUTOPILOT=1
      pa        på hos kunden och i miljön: kunden får dagens körning
    """
    per_dag = regler["autopilot"]["leads_per_dag"]
    if not regler["autopilot"]["pa"]:
        return {"lage": "av", "leads_per_dag": per_dag}
    if not aktiv_kund:
        return {"lage": "pausad", "leads_per_dag": per_dag}
    if spegel:
        return {"lage": "spegel", "leads_per_dag": per_dag}
    if testlage:
        return {"lage": "testlage", "leads_per_dag": per_dag}
    return {"lage": "pa" if aktiv else "avstangd", "leads_per_dag": per_dag}


async def lage(
    storage: Any, tenant_id: str, *, nu: datetime | None = None, slug: str | None = None
) -> dict[str, Any]:
    """Autopilotens läge i dag, för ytan där körningarna visas (projektregeln
    om förlopp och utfall): vad som startats, eller varför inget startats.

    `utfall`:
      av             kundens autopilot är av
      avstangd       miljöns lås (LEADS_AUTOPILOT) är av: ingen körning startas
      helg           helg eller svensk helgdag
      vantar         vardag, före klockan KORTIMME
      startad        dagens körning är startad (`korning` = beställda leads)
      pagar          en tidigare autopilotkörning arbetar eller vilar fortfarande
      uppfoljningar  dagens uppföljningar har tagit hela antalet
      dagstak        körningen ryms inte under dagens tak (`kvar`)
      testlage       kunden är i testläge (app/testlage.py): ingen körning startas
      strax          inget hindrar: körningen startar i nästa varv
    """
    nu = nu or datetime.now(timezone.utc)
    regler = automation.normalisera(
        (await storage.get_agent_settings(tenant_id, agent_type="leads")).get("automation")
    )
    per_dag = regler["autopilot"]["leads_per_dag"]
    if not regler["autopilot"]["pa"]:
        # Av: inga fler läsningar. Ytan hämtar läget med varje körningslista.
        return {"pa": False, "utfall": "av", "leads_per_dag": per_dag}
    idag = await storage.autopilot_idag(tenant_id, sedan=dagstak.dagens_start(nu))
    ut: dict[str, Any] = {
        "pa": bool(regler["autopilot"]["pa"]),
        "leads_per_dag": per_dag,
        "korning": idag["korning"],
        "uppfoljningar": int(idag["uppfoljningar"] or 0),
        "kvar": await dagstak.kvar_idag(storage, tenant_id, nu=nu),
        "starttimme": KORTIMME,
    }
    lokal = nu.astimezone(STOCKHOLM)
    from .. import testlage

    if idag["korning"] is not None:
        utfall = "startad"
    elif await testlage.ar_testlage(storage, tenant_id, slug=slug):
        # Kunden är i testläge (app/testlage.py): autopiloten startar inget.
        utfall = "testlage"
    elif not aktiv():
        utfall = "avstangd"
    elif is_blocked_day(lokal):
        utfall = "helg"
    elif lokal.hour < KORTIMME:
        utfall = "vantar"
    elif not ska_kora(regler, await storage.list_leads_korningar(tenant_id, limit=20), nu):
        utfall = "pagar"
    elif per_dag - ut["uppfoljningar"] < 1:
        utfall = "uppfoljningar"
    elif ut["kvar"] is not None and per_dag - ut["uppfoljningar"] > ut["kvar"]:
        utfall = "dagstak"
    else:
        utfall = "strax"
    ut["utfall"] = utfall
    return ut


async def _starta(
    app_state: Any, tenant: dict[str, Any], antal: int, *, struktur: str | None = None, nu: datetime | None = None
) -> str:
    """Samma väg som POST /api/leads/runs/batch, märkt `autopilot`."""
    from ..api.leads import _run_batch
    from .budget import kontrollera_leads_budget

    tid = tenant["id"]
    await kontrollera_leads_budget(app_state.storage, tid)
    job_id = await app_state.jobs.create(tenant_id=tid, status="queued")
    # Köad liggarrad med det beställda antalet, under dagstaket (samma som
    # kundens start). Avvisas den (422) fångar svep() felet.
    await dagstak.boka(app_state, tid, job_id=job_id, scope="research_and_draft", limit=antal, is_test=False, nu=nu)
    post = {
        "kind": "batch", "job_id": job_id, "tenant_id": tid, "tenant_name": tenant.get("name") or "",
        "scope": "research_and_draft", "overrides": None, "is_test": False, "limit": antal,
        "company_names": [], "autopilot": True,
        # Kundens val för automatiska körningar (automation.struktur): A, B
        # eller "produkt", som går vidare som None = produkten avgör.
        "struktur": struktur if struktur in ("a", "b") else None,
    }
    strom = getattr(app_state, "leadsstrom", None)
    if strom is not None:
        await strom.enqueue(post)
    else:
        asyncio.create_task(omfang.bakgrund(_run_batch(app_state, post)))
    logger.info("Autopiloten startade körning %s för %s (%s leads).", job_id, tid, antal)
    return job_id
