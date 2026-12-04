"""Demolänkens klick och besök bara för plattformsadmin (SEC-08).

Antons beslut 2026-11-29 (docs/BESLUT.md): "Demolänkdatan är jättebra, men det
får ENDAST vara synligt från Admin-översikten." Backenden kan bara känna igen
plattformsadmin på master-nyckeln, så datan lämnar bara master-vägen
GET /api/admin/tenants/{id}/demolank. En kundnyckel får varken besökslistan
eller måtten per erbjudande.
"""

from __future__ import annotations

import pytest
from httpx import ASGITransport, AsyncClient

from app.config import DEFAULT_TENANT_ID, get_settings
from app.leads import erbjudanden
from app.main import app

KUND = {"X-API-Key": get_settings().snajp_demo_api_key}
MASTER = {"X-API-Key": get_settings().snajp_master_api_key}
T = DEFAULT_TENANT_ID

pytestmark = pytest.mark.anyio


@pytest.fixture
def anyio_backend():
    return "asyncio"


async def _besokt_trad(storage) -> None:
    prospekt = await storage.create_prospect(
        T, company_name="Besökarbolaget AB", contact_name="Anna", contact_email="Anna@besokarbolaget.test"
    )
    trad = await storage.ensure_outreach_thread(T, prospect_id=prospekt["id"])
    await storage.tilldela_erbjudande(T, trad["id"], nyckel="pilot")
    await storage.satt_trad_struktur(T, trad["id"], "a")
    koat = await storage.queue_outreach_message(
        T, thread_id=trad["id"], body="Hej", subject="Ä", humanizer_variant="snajp:humanizer-svenska",
        scheduled_at=None, status="awaiting_review",
    )
    await storage.mark_outreach_message_sent(T, koat["message"]["id"], "2026-11-15T09:00:00+00:00")
    token = await storage.demolanktoken(T, thread_id=trad["id"], mal_url="https://snajp.test/demo")
    await storage.registrera_demolank(token, typ="klick", user_agent="Mozilla/5.0 Chrome")
    await storage.registrera_demolank(token, typ="besok", user_agent="Mozilla/5.0 Chrome")


async def test_kundnyckeln_far_ingen_demolanksdata_men_master_far_den():
    async with app.router.lifespan_context(app):
        await _besokt_trad(app.state.storage)
        async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as klient:
            kund_besok = await klient.get("/api/leads/demobesok", headers=KUND)
            kund_erbj = await klient.get("/api/leads/erbjudanden", headers=KUND)
            kund_admin = await klient.get(f"/api/admin/tenants/{T}/demolank", headers=KUND)
            admin = await klient.get(f"/api/admin/tenants/{T}/demolank", headers=MASTER)

    # Kundens väg finns inte längre, och adminvägen nekar kundnyckeln.
    assert kund_besok.status_code == 404
    assert kund_admin.status_code == 403
    # Erbjudandena svarar som förut, utan demolänkens mått.
    assert kund_erbj.status_code == 200, kund_erbj.text
    resultat = kund_erbj.json()["resultat"]
    armar = resultat["armar"] + resultat["strukturer"]
    assert armar and all(not set(erbjudanden.DEMOLANKSFALT) & a.keys() for a in armar)
    assert next(a for a in resultat["armar"] if a["nyckel"] == "pilot")["skickade"] == 1

    assert admin.status_code == 200, admin.text
    svar = admin.json()
    # Inget konto än: talet är noll, inte okänt.
    assert svar["totalt"] == {"lankar": 1, "klickade": 1, "besokta": 1, "konton": 0}
    assert [(b["foretag"], b["konto"]) for b in svar["besokare"]] == [("Besökarbolaget AB", False)]
    pilot = next(a for a in svar["resultat"]["armar"] if a["nyckel"] == "pilot")
    assert (pilot["klick"], pilot["besok"], pilot["klick_andel"]) == (1, 1, 1.0)


async def test_skapat_konto_raknas_nar_mottagarens_adress_har_ett_konto_efter_lanken(monkeypatch):
    async with app.router.lifespan_context(app):
        storage = app.state.storage
        await _besokt_trad(storage)
        # Ett konto som fanns före länken räknas inte (våra egna testadresser), ett som kom efter räknas.
        storage.konton["anna@besokarbolaget.test"] = "2020-01-01T00:00:00+00:00"
        async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as klient:
            fore = (await klient.get(f"/api/admin/tenants/{T}/demolank", headers=MASTER)).json()
            storage.konton["anna@besokarbolaget.test"] = "2999-01-01T00:00:00+00:00"
            efter = (await klient.get(f"/api/admin/tenants/{T}/demolank", headers=MASTER)).json()

            # Går frågan om konton inte att ställa visas klicken och besöken ändå, och talet är okänt.
            async def faller(_tenant_id):
                raise RuntimeError("auth.users går inte att läsa")

            monkeypatch.setattr(storage, "demolank_konton", faller)
            utan = await klient.get(f"/api/admin/tenants/{T}/demolank", headers=MASTER)

    assert fore["totalt"]["konton"] == 0 and fore["besokare"][0]["konto"] is False
    assert efter["totalt"]["konton"] == 1 and efter["besokare"][0]["konto"] is True
    assert utan.status_code == 200, utan.text
    assert utan.json()["totalt"] == {"lankar": 1, "klickade": 1, "besokta": 1, "konton": None}
    assert utan.json()["besokare"][0]["konto"] is None


async def test_adminvagen_svarar_404_pa_ett_felformat_id():
    async with app.router.lifespan_context(app):
        async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as klient:
            svar = await klient.get("/api/admin/tenants/inte-ett-id/demolank", headers=MASTER)
    assert svar.status_code == 404
