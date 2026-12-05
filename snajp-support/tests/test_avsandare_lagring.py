"""Lagringen av avsändare, mejlval och svarskod (migration 186, P2).

Mot minneslagringen. Samma följd körs mot Postgres i
tests/db/test_avsandare_db.py (CI), så att lagren svarar lika.
"""

from __future__ import annotations

from datetime import datetime, timedelta, timezone

import pytest

from app.storage.base import ar_svarskod, ny_svarskod
from app.storage.memory import MemoryStorage

A = "00000000-0000-4000-a000-0000000a5a01"
B = "00000000-0000-4000-a000-0000000a5a02"


@pytest.fixture
def anyio_backend():
    return "asyncio"


async def _lager() -> MemoryStorage:
    storage = MemoryStorage()
    for kund, slug in ((A, "exempelbolaget"), (B, "andra-bolaget")):
        # Valet står uttryckligen som inte gjort: testsvitens genväg
        # (conftest) fyller annars i ett val åt kunder som saknar nyckeln.
        storage.tenants[kund] = {"id": kund, "slug": slug, "name": slug, "active": True, "mejlval": None}
    return storage


@pytest.mark.anyio
async def test_spara_lagger_till_och_andrar_pa_adressen():
    storage = await _lager()
    rad = await storage.spara_avsandare(A, {"adress": "Sara@Exempel.test", "slag": "egen", "namn": "  Sara   Lind "})
    assert rad["adress"] == "sara@exempel.test" and rad["namn"] == "Sara Lind"
    assert rad["svarslage"] == "direkt" and rad["standard"] is False
    igen = await storage.spara_avsandare(A, {"adress": "sara@exempel.test", "namn": "Sara"})
    assert igen["id"] == rad["id"] and igen["namn"] == "Sara" and igen["slag"] == "egen"
    assert len(await storage.list_avsandare(A)) == 1
    assert await storage.list_avsandare(B) == []


@pytest.mark.anyio
@pytest.mark.parametrize(
    "falt",
    [
        {"adress": "inte en adress", "slag": "egen"},
        {"adress": "a@b.test", "slag": "annat"},
        {"adress": "a@b.test"},
        {"adress": "a@b.test", "slag": "egen", "svarslage": "nagot"},
        {"adress": "a\x00@b.test", "slag": "egen"},
        {"adress": "a@b.test", "slag": "egen", "vidare_till": "ingen adress"},
        {"adress": "a@b.test", "slag": "egen", "okant": 1},
        {"adress": "a@b.test", "slag": "egen", "namn": "n" * 121},
    ],
)
async def test_fel_falt_vagras(falt):
    storage = await _lager()
    with pytest.raises(ValueError):
        await storage.spara_avsandare(A, falt)


@pytest.mark.anyio
async def test_hogst_en_standard_och_bara_egna_rader():
    storage = await _lager()
    ett = await storage.spara_avsandare(A, {"adress": "ett@exempel.test", "slag": "egen"})
    tva = await storage.spara_avsandare(A, {"adress": "tva@exempel.test", "slag": "inkorg"})
    assert await storage.satt_standardavsandare(A, ett["id"]) is True
    assert await storage.satt_standardavsandare(A, tva["id"]) is True
    rader = await storage.list_avsandare(A)
    assert [r["standard"] for r in rader] == [True, False] and rader[0]["id"] == tva["id"]
    # En annan kund når inte raden, och ett id i fel form är som en rad som saknas.
    assert await storage.satt_standardavsandare(B, ett["id"]) is False
    assert await storage.satt_standardavsandare(A, "inte-ett-id") is False
    assert await storage.andra_avsandare(B, ett["id"], {"namn": "x"}) is None
    assert await storage.ta_bort_avsandare(B, ett["id"]) is False
    assert await storage.ta_bort_avsandare(A, ett["id"]) is True
    assert [r["id"] for r in await storage.list_avsandare(A)] == [tva["id"]]


@pytest.mark.anyio
async def test_andra_namn_svarslage_och_vidare():
    storage = await _lager()
    rad = await storage.spara_avsandare(A, {"adress": "ett@exempel.test", "slag": "snajp"})
    andrad = await storage.andra_avsandare(
        A, rad["id"], {"namn": "Exempelbolaget", "svarslage": "via_snajp", "vidare_till": "Svar@Exempel.test"}
    )
    assert andrad["svarslage"] == "via_snajp" and andrad["vidare_till"] == "svar@exempel.test"
    assert (await storage.andra_avsandare(A, rad["id"], {"vidare_till": None}))["vidare_till"] is None


@pytest.mark.anyio
async def test_mejlvalet():
    storage = await _lager()
    assert (await storage.get_tenant(A)).get("mejlval") is None
    await storage.satt_mejlval(A, "snajp_adress")
    assert (await storage.get_tenant(A))["mejlval"] == "snajp_adress"
    assert (await storage.get_tenant(B)).get("mejlval") is None
    await storage.satt_mejlval(A, None)
    assert (await storage.get_tenant(A))["mejlval"] is None
    with pytest.raises(ValueError):
        await storage.satt_mejlval(A, "brevduva")


def test_svarskoden_gar_inte_att_gissa():
    koder = {ny_svarskod() for _ in range(500)}
    assert len(koder) == 500
    assert all(ar_svarskod(k) for k in koder)
    assert not ar_svarskod("kort") and not ar_svarskod("A" * 16) and not ar_svarskod(None)


@pytest.mark.anyio
async def test_svarskoden_pekar_ut_tradens_kund_och_bara_den():
    storage = await _lager()
    pa = await storage.create_prospect(A, company_name="Exempelbolaget AB", contact_email="vd@a.test")
    pb = await storage.create_prospect(B, company_name="Andra AB", contact_email="vd@b.test")
    ta = await storage.ensure_outreach_thread(A, prospect_id=pa["id"])
    tb = await storage.ensure_outreach_thread(B, prospect_id=pb["id"])
    ka = await storage.sakra_svarskod(A, ta["id"])
    kb = await storage.sakra_svarskod(B, tb["id"])
    assert ka != kb and ar_svarskod(ka)
    assert await storage.sakra_svarskod(A, ta["id"]) == ka, "Koden är densamma andra gången."
    assert await storage.trad_for_svarskod(ka) == {"tenant_id": A, "thread_id": ta["id"]}
    assert await storage.trad_for_svarskod(kb) == {"tenant_id": B, "thread_id": tb["id"]}
    # Kund B kan inte ge A:s tråd en kod, och okända koder ger ingenting.
    assert await storage.sakra_svarskod(B, ta["id"]) is None
    assert await storage.trad_for_svarskod("a" * 16) is None
    assert await storage.trad_for_svarskod("' or 1=1 --") is None


@pytest.mark.anyio
async def test_snajpadressen_pekar_ut_en_kund():
    storage = await _lager()
    rad = await storage.spara_avsandare(A, {"adress": "exempelbolaget@avs.test", "slag": "snajp"})
    assert await storage.kund_for_snajpadress("Exempelbolaget@AVS.test") == {"tenant_id": A, "avsandare_id": rad["id"]}
    assert await storage.kund_for_snajpadress("okand@avs.test") is None
    with pytest.raises(ValueError):
        await storage.spara_avsandare(B, {"adress": "exempelbolaget@avs.test", "slag": "snajp"})


@pytest.mark.anyio
async def test_skickat_bar_avsandaren_och_taket_raknar_over_kunderna():
    storage = await _lager()
    nu = datetime.now(timezone.utc)
    for kund, fran in ((A, "a@avs.test"), (B, "b@avs.test"), (B, "b@egen.test")):
        p = await storage.create_prospect(kund, company_name="Bolag", contact_email=f"vd@{fran.split('@')[0]}{len(fran)}.test")
        t = await storage.ensure_outreach_thread(kund, prospect_id=p["id"])
        k = await storage.queue_outreach_message(
            kund, thread_id=t["id"], body="Hej.", subject="Fråga", humanizer_variant="snajp:humanizer-svenska",
            scheduled_at=nu,
        )
        await storage.mark_outreach_message_sent(
            kund, k["message"]["id"], nu,
            avsandare={"fran_adress": fran.upper(), "fran_namn": "Bolag", "svar_till": "svar@x.test", "leverantor_id": "re_1"},
        )
        m = (await storage.list_outreach_messages(kund, t["id"]))[-1]
        assert m["fran_adress"] == fran and m["leverantor_id"] == "re_1" and m["svar_till"] == "svar@x.test"
    assert await storage.snajpadress_skickade("avs.test", nu - timedelta(hours=1)) == 2
    assert await storage.snajpadress_skickade("avs.test", nu + timedelta(hours=1)) == 0
    assert await storage.snajpadress_skickade("", nu - timedelta(hours=1)) == 0
