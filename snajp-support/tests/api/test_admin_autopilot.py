"""Tillägg E (docs/plan-buddy/00-INSTRUKTION.md): Admin › Kunder visar vilka kunder
som har autopiloten på, så att det syns vem som får körningar innan
`LEADS_AUTOPILOT` ändras.

Läget avgörs av samma regler som autopiloten själv (app/leads/autopilot.py):
kundens `automation.autopilot.pa`, testläget och miljöns lås.
"""

from __future__ import annotations

import pytest
from fastapi.testclient import TestClient

from app.config import get_settings
from app.leads import autopilot, automation
from app.main import app


def _master() -> dict[str, str]:
    return {"X-API-Key": get_settings().snajp_master_api_key}


PA = automation.normalisera({"autopilot": {"pa": True, "leads_per_dag": 7}})
AV = automation.normalisera(None)


def test_adminlaget_foljer_autopilotens_tre_lasen():
    # Kundens autopilot av: av, vad miljön än säger.
    assert autopilot.adminlage(AV, aktiv=True, testlage=False) == {"lage": "av", "leads_per_dag": 10}
    assert autopilot.adminlage(AV, aktiv=False, testlage=True)["lage"] == "av"
    # På hos kunden och i miljön: kunden får körningar.
    assert autopilot.adminlage(PA, aktiv=True, testlage=False) == {"lage": "pa", "leads_per_dag": 7}
    # På hos kunden men miljöns lås av: startar så fort LEADS_AUTOPILOT=1.
    assert autopilot.adminlage(PA, aktiv=False, testlage=False)["lage"] == "avstangd"
    # Testläget går före miljön, som i lage(): ingen körning, och ingen när låset slås på heller.
    assert autopilot.adminlage(PA, aktiv=True, testlage=True)["lage"] == "testlage"
    assert autopilot.adminlage(PA, aktiv=False, testlage=True)["lage"] == "testlage"


@pytest.mark.parametrize(
    ("miljo", "pa", "vantat"),
    [(None, False, "av"), (None, True, "avstangd"), ("1", True, "pa"), ("1", False, "av"), ("true", True, "avstangd")],
)
def test_kundlistan_bar_autopilotens_lage(monkeypatch, miljo, pa, vantat):
    if miljo is None:
        monkeypatch.delenv("LEADS_AUTOPILOT", raising=False)
    else:
        monkeypatch.setenv("LEADS_AUTOPILOT", miljo)
    with TestClient(app) as client:
        storage = client.app.state.storage
        tenants = client.portal.call(storage.list_tenants)
        tid = tenants[0]["id"]
        client.portal.call(
            lambda: storage.set_agent_settings(
                tid, agent_type="leads", settings={"automation": {"autopilot": {"pa": pa, "leads_per_dag": 12}}}
            )
        )
        rader = client.get("/api/admin/tenants", headers=_master()).json()["tenants"]
    rad = next(r for r in rader if str(r["id"]) == str(tid))
    assert rad["autopilot"] == {"lage": vantat, "leads_per_dag": 12}


def test_ett_lasfel_ger_okant_och_faller_inte_listan(monkeypatch):
    with TestClient(app) as client:
        storage = client.app.state.storage

        async def kastar(*_a, **_k):
            raise RuntimeError("databasen svarar inte")

        monkeypatch.setattr(storage, "alla_agent_settings", kastar)
        svar = client.get("/api/admin/tenants", headers=_master())
    assert svar.status_code == 200
    assert all(r["autopilot"] == {"lage": "okant"} for r in svar.json()["tenants"])


# -- Granskningen 2026-12-06 (E): samma lås som svepet -------------------------


def test_adminlaget_tar_svepets_ovriga_las():
    # En pausad eller avstängd kund (ss_tenants.active = false) ses aldrig av svepet,
    # som läser storage.list_tenants() (bara aktiva).
    assert autopilot.adminlage(PA, aktiv=True, testlage=False, aktiv_kund=False) == {"lage": "pausad", "leads_per_dag": 7}
    # I en spegel (development) returnerar svepet innan det ser någon kund.
    assert autopilot.adminlage(PA, aktiv=True, testlage=False, spegel=True)["lage"] == "spegel"
    assert autopilot.adminlage(PA, aktiv=False, testlage=True, spegel=True)["lage"] == "spegel"
    # Kundens eget val står först: av är av, också pausad och i spegeln.
    assert autopilot.adminlage(AV, aktiv=True, testlage=False, aktiv_kund=False, spegel=True)["lage"] == "av"


def test_en_pausad_kund_far_inga_korningar_och_listan_sager_det(monkeypatch):
    monkeypatch.setenv("LEADS_AUTOPILOT", "1")
    with TestClient(app) as client:
        storage = client.app.state.storage
        tid = client.portal.call(storage.list_tenants)[0]["id"]
        client.portal.call(
            lambda: storage.set_agent_settings(tid, agent_type="leads", settings={"automation": {"autopilot": {"pa": True}}})
        )
        storage.tenants[tid]["active"] = False
        rader = client.get("/api/admin/tenants", headers=_master()).json()["tenants"]
        sedda = [t["id"] for t in client.portal.call(storage.list_tenants)]
    assert tid not in sedda  # svepets lista
    assert next(r for r in rader if str(r["id"]) == str(tid))["autopilot"]["lage"] == "pausad"


def test_i_spegeln_kor_autopiloten_inte_och_listan_sager_det(monkeypatch):
    monkeypatch.setenv("LEADS_AUTOPILOT", "1")
    with TestClient(app) as client:
        storage = client.app.state.storage

        async def spegel():
            return {"environment": "development"}

        monkeypatch.setattr(storage, "spegel_info", spegel)
        tid = client.portal.call(storage.list_tenants)[0]["id"]
        client.portal.call(
            lambda: storage.set_agent_settings(tid, agent_type="leads", settings={"automation": {"autopilot": {"pa": True}}})
        )
        svar = client.get("/api/admin/tenants", headers=_master()).json()
    assert next(r for r in svar["tenants"] if str(r["id"]) == str(tid))["autopilot"]["lage"] == "spegel"


def test_kundlistan_laser_alla_installningar_i_en_fraga(monkeypatch):
    """N+1 (granskningen): get_agent_settings per kund i följd. Listan läser alla kunders
    leads-inställningar över en anslutning (alla_agent_settings)."""
    monkeypatch.setenv("LEADS_AUTOPILOT", "1")
    with TestClient(app) as client:
        storage = client.app.state.storage
        tid = client.portal.call(storage.list_tenants)[0]["id"]
        client.portal.call(
            lambda: storage.set_agent_settings(tid, agent_type="leads", settings={"automation": {"autopilot": {"pa": True}}})
        )

        async def per_kund(*_a, **_k):
            raise AssertionError("en läsning per kund")

        monkeypatch.setattr(storage, "get_agent_settings", per_kund)
        rader = client.get("/api/admin/tenants", headers=_master()).json()["tenants"]
    assert next(r for r in rader if str(r["id"]) == str(tid))["autopilot"]["lage"] == "pa"
