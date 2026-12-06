"""Varje väg, mekaniskt (planen P11 steg 4): roller och insyn prövas mot VARJE
registrerad väg som tar `require_tenant`, hämtade ur appen
(app/vagregister.py:kundvagar). En väg som läggs till i morgon prövas utan att
testet ändras.

* Som säljare med insyn i produkt A: varje GET svarar utan ett id, ett
  bolagsnamn eller en mejladress ur produkt B eller ett lead utan produkt, med
  adressens id fyllda med A:s rader. Med B:s id i adressen svarar vägen 404
  `finns_inte`, som för ett id som inte finns.
* Som läsare: varje skrivning svarar 403 `lasroll`, innan vägen gör något.

Kör i minne med kunddata ur tests/leads/test_omfang_lagring.py:_bygg.
"""

from __future__ import annotations

import json
import re
import uuid
from datetime import date, timedelta

import pytest
from httpx import ASGITransport, AsyncClient

from app.config import get_settings
from app.main import app
from app.vagregister import kundvagar
from tests.leads.test_omfang_lagring import B_NAMN, KIM, _bygg, mer_per_lead

MASTER = {"X-API-Key": get_settings().snajp_master_api_key}
ADRESSENS_ID = {"prospect_id": "prospekt", "thread_id": "trad", "job_id": "jobb"}
#: GET-vägar som startar något utanför processen eller väntar på en ström; de
#: prövas inte här och står med skäl. Tom i dag.
HOPPA_OVER: dict[str, str] = {}


@pytest.fixture
def anyio_backend():
    return "asyncio"


def _rubriker(roll: str, insyn: dict | None) -> dict:
    h = {"X-Snajp-User": KIM, "X-Snajp-Roll": roll}
    if insyn is not None:
        h["X-Snajp-Insyn"] = json.dumps(insyn)
    return h


def _fyll(sokvag: str, rader: dict, *, ko: bool) -> str:
    def ersatt(m: re.Match) -> str:
        namn = m.group(1)
        if namn in ADRESSENS_ID:
            return str(rader[ADRESSENS_ID[namn]])
        if namn == "item_id" and ko:
            return str(rader["ko"])
        return str(uuid.uuid4())

    return re.sub(r"\{(\w+)(?::path)?\}", ersatt, sokvag)


def _b_spar(ids: dict) -> list[str]:
    spar = list(B_NAMN) + ["info@b.test", "info@utan.test"]
    for n in ("b", "utan"):
        spar += [str(v) for v in ids[n].values()]
    return spar


def _provas_med_b(sokvag: str) -> bool:
    """Vägar vars id i adressen är ett prospekt, en tråd, en köpost eller en
    Iris-körning. Andra jobb (kunskapsbasens, kvittonas) har egna id."""
    if any(f"{{{n}}}" in sokvag for n in ("prospect_id", "thread_id")):
        return True
    if "{item_id}" in sokvag and sokvag.startswith("/api/leads/queue/"):
        return True
    return "{job_id}" in sokvag and sokvag.startswith(("/api/leads/", "/api/jobs/"))


async def _jobb_i_kon(app_state, tid: str, ids: dict) -> None:
    """Varje körning finns också i jobbkön (/api/jobs/{job_id}) med samma id."""
    for n in ("a_kim", "a_annan", "b", "utan"):
        korning = (await app_state.storage.get_leads_korning(tid, ids[n]["jobb"]))["korning"]
        jid = await app_state.jobs.create(tenant_id=tid, status="queued")
        await app_state.jobs.complete(jid, {"fase": "research", "korning": korning})
        await app_state.storage.set_leads_job_status(tid, job_id=jid, status="processing", scope="batch", korning=korning)
        ids[n]["jobb"] = jid


async def _kund(client) -> tuple[dict, str]:
    from app import avtalsgrind
    from app.crm import tillgang

    svar = await client.post("/api/keys", headers=MASTER, json={"tenant_name": f"Omfång {uuid.uuid4().hex[:6]}"})
    assert svar.status_code == 201, svar.text
    tid = svar.json()["tenant_id"]
    # CRM-tillägget på, så att svepet når CRM-API:ts vägar på riktigt (granskningen M1).
    tillgang.nollstall()
    app.state.storage.__dict__.setdefault("_crm_tillgang", {})[tid] = {"addons": ["crm"], "trial_slut": None}
    await app.state.storage.set_tenant_kraver_avtal(tid, kraver_avtal=False)
    avtalsgrind.nollstall_cache()
    return {"X-API-Key": svar.json()["api_key"]}, tid


@pytest.mark.anyio
async def test_saljaren_med_insyn_i_a_far_aldrig_nagot_ur_b_pa_nagon_vag():
    vagar = [v for v in kundvagar(app) if v.metod == "GET" and v.sokvag not in HOPPA_OVER]
    assert len(vagar) > 60
    async with app.router.lifespan_context(app):
        async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test", timeout=20) as client:
            kund, tid = await _kund(client)
            ids = await _bygg(app.state.storage, tid)
            await mer_per_lead(app.state.storage, tid, ids, dag=date.today().isoformat())
            await _jobb_i_kon(app.state, tid, ids)
            saljare = {**kund, **_rubriker("saljare", {"produkter": [ids["produkt_a"]]})}
            spar = _b_spar(ids)
            lackor, ej_404, provade_med_b = [], [], 0
            for v in vagar:
                ko = v.sokvag.startswith("/api/leads/queue/")
                svar = await client.get(_fyll(v.sokvag, ids["a_kim"], ko=ko), headers=saljare)
                funna = [s for s in spar if s in svar.text]
                if funna:
                    lackor.append((v.sokvag, svar.status_code, funna[:3]))
                if _provas_med_b(v.sokvag):
                    # Ett id utanför insynen ska inte gå att skilja från ett som inte finns.
                    saknas = {k: str(uuid.uuid4()) for k in ("prospekt", "trad", "ko", "jobb")}
                    okant = await client.get(_fyll(v.sokvag, saknas, ko=ko), headers=saljare)
                    for n in ("b", "utan"):
                        provade_med_b += 1
                        b_svar = await client.get(_fyll(v.sokvag, ids[n], ko=ko), headers=saljare)
                        if b_svar.status_code != 404 or b_svar.text != okant.text:
                            ej_404.append((v.sokvag, n, b_svar.status_code, b_svar.text[:120], okant.text[:80]))
            assert not lackor, f"B syns för säljaren med insyn i A: {lackor}"
            assert not ej_404, f"B:s id i adressen svarar inte som ett id som inte finns: {ej_404}"
            assert provade_med_b > 10


@pytest.mark.anyio
async def test_lasaren_skriver_aldrig_pa_nagon_vag():
    vagar = [v for v in kundvagar(app) if v.metod != "GET"]
    assert len(vagar) > 100
    async with app.router.lifespan_context(app):
        async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test", timeout=20) as client:
            kund, tid = await _kund(client)
            ids = await _bygg(app.state.storage, tid)
            fore = len(await app.state.storage.list_prospects(tid))
            lasare = {**kund, **_rubriker("lasare", None)}
            fel = []
            for v in vagar:
                ko = v.sokvag.startswith("/api/leads/queue/")
                svar = await client.request(v.metod, _fyll(v.sokvag, ids["a_kim"], ko=ko), headers=lasare, json={})
                detalj = svar.json().get("detail") if svar.headers.get("content-type", "").startswith("application/json") else None
                if svar.status_code != 403 or not isinstance(detalj, dict) or detalj.get("code") != "lasroll":
                    fel.append((v.metod, v.sokvag, svar.status_code, svar.text[:120]))
            assert not fel, f"Läsaren nekades inte: {fel}"
            assert len(await app.state.storage.list_prospects(tid)) == fore


@pytest.mark.anyio
async def test_uppgift_och_kalender_utanfor_insynen_finns_inte():
    """Granskningen M2: PATCH på B:s uppgift svarar 404 `finns_inte` som en
    uppgift som inte finns och lämnar den orörd; kalendern visar bara A."""
    async with app.router.lifespan_context(app):
        async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test", timeout=20) as client:
            kund, tid = await _kund(client)
            ids = await _bygg(app.state.storage, tid)
            idag = date.today()
            await mer_per_lead(app.state.storage, tid, ids, dag=idag.isoformat())
            saljare = {**kund, **_rubriker("saljare", {"produkter": [ids["produkt_a"]]})}
            okant = await client.patch(f"/api/leads/uppgifter/{uuid.uuid4()}", headers=saljare, json={"klar": True})
            for n in ("b", "utan"):
                svar = await client.patch(f"/api/leads/uppgifter/{ids[n]['uppgift']}", headers=saljare, json={"klar": True})
                assert svar.status_code == 404 and svar.text == okant.text, svar.text
                assert svar.json()["detail"]["code"] == "finns_inte"
            egen = await client.patch(f"/api/leads/uppgifter/{ids['a_kim']['uppgift']}", headers=saljare, json={"klar": True})
            assert egen.status_code == 200 and egen.json()["uppgift"]["klar"] is True
            alla = await app.state.storage.list_lead_tasks(tid)
            assert not any(u["klar"] for u in alla if u["id"] in (ids["b"]["uppgift"], ids["utan"]["uppgift"]))
            kal = await client.get(
                f"/api/kalender?fran={(idag - timedelta(days=7)).isoformat()}&till={(idag + timedelta(days=7)).isoformat()}",
                headers=saljare,
            )
            assert kal.status_code == 200, kal.text
            funna = [s for s in _b_spar(ids) if s in kal.text]
            assert not funna, funna
            assert ids["a_annan"]["uppgift"] in kal.text
