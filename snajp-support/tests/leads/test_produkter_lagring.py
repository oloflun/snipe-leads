"""Produkter, upplägg och test i lagringen (migration 195, planen P6 steg 1).

`scenario` är samma följd av anrop som tests/db/test_produkter_db.py kör mot
Postgres: minnet och databasen ska svara likadant. Signaturerna prövas av
INV-STORE-001."""

from __future__ import annotations

import uuid
from datetime import datetime, timezone

import pytest

from app.storage.memory import MemoryStorage

pytestmark = pytest.mark.anyio


@pytest.fixture
def anyio_backend():
    return "asyncio"


def _ny_kund(storage: MemoryStorage) -> str:
    tid = str(uuid.uuid4())
    storage.tenants[tid] = {"id": tid, "name": "Prov AB", "slug": f"prov-{tid[:8]}"}
    return tid


async def scenario(storage, a: str, b: str) -> dict:
    """Följden båda lagringarna ska klara. Lämnar id:n till den som vill pröva mer."""
    # -- Produkter ------------------------------------------------------------
    assert await storage.lista_produkter(a) == []
    p1 = await storage.skapa_produkt(a, namn="Golvläggning", nytta="Nya golv på en vecka.")
    p2 = await storage.skapa_produkt(
        a, namn="Serviceavtal", malgrupp={"segment": [{"bransch": "Fastighetsbolag", "varfor": "Många ytor"}]},
        lankar=[{"etikett": "Prislista", "url": "https://exempel.se/pris"}],
    )
    assert [p["namn"] for p in await storage.lista_produkter(a)] == ["Golvläggning", "Serviceavtal"]
    assert p1["ordning"] == 0 and p2["ordning"] == 1
    assert p2["malgrupp"]["segment"][0]["bransch"] == "Fastighetsbolag"
    assert p2["lankar"] == [{"etikett": "Prislista", "url": "https://exempel.se/pris"}]
    assert p1["arkiverad"] is False and p1["instruktion"] == "" and p1["lankar"] == [] and p1["malgrupp"] == {}

    # Samma namn, också med andra versaler, nekas hos samma kund men inte hos en annan.
    with pytest.raises(ValueError, match="namn_upptaget"):
        await storage.skapa_produkt(a, namn="golvläggning")
    annan = await storage.skapa_produkt(b, namn="Golvläggning")
    assert [p["id"] for p in await storage.lista_produkter(b)] == [annan["id"]]

    # En annan kund ser aldrig raden och kan aldrig ändra den.
    assert await storage.hamta_produkt(b, p1["id"]) is None
    assert await storage.uppdatera_produkt(b, p1["id"], namn="Kapad") is None
    assert (await storage.hamta_produkt(a, p1["id"]))["namn"] == "Golvläggning"

    andrad = await storage.uppdatera_produkt(a, p1["id"], nytta="Nya golv på fem dagar.", instruktion="Nämn garantin.")
    assert andrad["nytta"] == "Nya golv på fem dagar." and andrad["instruktion"] == "Nämn garantin."
    assert andrad["namn"] == "Golvläggning"
    with pytest.raises(ValueError, match="namn_upptaget"):
        await storage.uppdatera_produkt(a, p1["id"], namn="SERVICEAVTAL")

    await storage.ordna_produkter(a, [p2["id"], p1["id"]])
    assert [p["namn"] for p in await storage.lista_produkter(a)] == ["Serviceavtal", "Golvläggning"]

    # -- Upplägg --------------------------------------------------------------
    ua = await storage.skapa_upplagg(a, produkt_id=p1["id"], namn="A, utförlig", bas="a", last=True, standard=True)
    ub = await storage.skapa_upplagg(a, produkt_id=p1["id"], namn="B, kort och rakt på", bas="b", last=True)
    eget = await storage.skapa_upplagg(
        a, produkt_id=p1["id"], namn="Kort med fråga", falt={"langd": "kort", "avslut": "fraga"}
    )
    assert eget["bas"] == "eget" and eget["last"] is False and eget["falt"]["langd"] == "kort"
    assert eget["exempel"] is None and eget["standard"] is False
    # Ett låst upplägg per bas och produkt, och ett eget är aldrig låst.
    with pytest.raises(ValueError):
        await storage.skapa_upplagg(a, produkt_id=p1["id"], namn="A igen", bas="a", last=True)
    with pytest.raises(ValueError):
        await storage.skapa_upplagg(a, produkt_id=p1["id"], namn="Fel", bas="eget", last=True)
    # Produkten måste vara kundens egen.
    with pytest.raises(ValueError, match="produkt_saknas"):
        await storage.skapa_upplagg(b, produkt_id=p1["id"], namn="Smyg")

    assert [u["id"] for u in await storage.lista_upplagg(a, p1["id"])] == [ua["id"], ub["id"], eget["id"]]
    assert await storage.lista_upplagg(b, p1["id"]) == []
    assert await storage.hamta_upplagg(b, eget["id"]) is None
    assert await storage.uppdatera_upplagg(b, eget["id"], namn="Kapad") is None

    await storage.satt_standardupplagg(a, p1["id"], eget["id"])
    standard = [u["id"] for u in await storage.lista_upplagg(a, p1["id"]) if u["standard"]]
    assert standard == [eget["id"]]

    med_exempel = await storage.uppdatera_upplagg(
        a, eget["id"], namn="Kort med en fråga", exempel={"status": "pagar", "startad_at": "2026-12-05T10:00:00+00:00"}
    )
    assert med_exempel["namn"] == "Kort med en fråga" and med_exempel["exempel"]["status"] == "pagar"
    assert med_exempel["falt"] == {"langd": "kort", "avslut": "fraga"}

    # -- Test -----------------------------------------------------------------
    armar = [
        {"nyckel": "arm1", "upplagg_id": ua["id"], "erbjudande": None, "vikt": 1},
        {"nyckel": "arm2", "upplagg_id": eget["id"], "erbjudande": "pilot", "vikt": 2},
    ]
    assert await storage.aktivt_test(a, p1["id"]) is None
    test = await storage.skapa_test(a, produkt_id=p1["id"], armar=armar)
    assert test["status"] == "aktivt" and test["armar"] == armar
    # Ett oavslutat test per produkt.
    with pytest.raises(ValueError, match="test_finns"):
        await storage.skapa_test(a, produkt_id=p1["id"], armar=armar)
    with pytest.raises(ValueError, match="produkt_saknas"):
        await storage.skapa_test(b, produkt_id=p1["id"], armar=armar)
    assert (await storage.aktivt_test(a, p1["id"]))["id"] == test["id"]
    assert await storage.aktivt_test(b, p1["id"]) is None
    assert await storage.satt_teststatus(b, test["id"], "avslutat") is None

    pausat = await storage.satt_teststatus(a, test["id"], "pausat")
    assert pausat["status"] == "pausat"
    # Ett pausat test är inte aktivt, men spärrar fortfarande ett nytt.
    assert await storage.aktivt_test(a, p1["id"]) is None
    assert (await storage.oavslutat_test(a, p1["id"]))["id"] == test["id"]
    avslutat = await storage.satt_teststatus(a, test["id"], "avslutat")
    assert avslutat["status"] == "avslutat" and avslutat["avslutat_at"]
    nytt = await storage.skapa_test(a, produkt_id=p1["id"], armar=armar)
    assert [t["id"] for t in await storage.lista_tester(a, p1["id"])] == [nytt["id"], test["id"]]

    # -- Arkivering -----------------------------------------------------------
    await storage.uppdatera_upplagg(a, eget["id"], arkiverad=True)
    assert eget["id"] not in [u["id"] for u in await storage.lista_upplagg(a, p1["id"])]
    assert eget["id"] in [u["id"] for u in await storage.lista_upplagg(a, p1["id"], med_arkiverade=True)]

    await storage.uppdatera_produkt(a, p2["id"], arkiverad=True)
    assert [p["namn"] for p in await storage.lista_produkter(a)] == ["Golvläggning"]
    assert len(await storage.lista_produkter(a, med_arkiverade=True)) == 2
    # Ett arkiverat namn får användas igen.
    igen = await storage.skapa_produkt(a, namn="Serviceavtal")
    assert igen["id"] != p2["id"]

    return {"p1": p1["id"], "ua": ua["id"], "ub": ub["id"], "eget": eget["id"], "test": nytt["id"]}


async def test_produkter_upplagg_och_test_i_minnet():
    storage = MemoryStorage()
    a, b = _ny_kund(storage), _ny_kund(storage)
    await scenario(storage, a, b)


async def tradscenario(storage, a: str, b: str, ids: dict) -> None:
    """Trådens upplägg sätts en gång, och prospektet får sin produkt."""
    prospekt = await storage.create_prospect(a, company_name="Låtsas AB", contact_email="info@latsas.se")
    trad = await storage.ensure_outreach_thread(a, prospect_id=prospekt["id"])

    await storage.satt_trad_upplagg(a, trad["id"], upplagg_id=ids["ua"], test_id=ids["test"], test_arm="arm1")
    # Ett omskrivet första mejl byter inte arm.
    await storage.satt_trad_upplagg(a, trad["id"], upplagg_id=ids["ub"], test_id=None, test_arm=None)
    sparad = await storage.get_outreach_thread(a, trad["id"])
    assert (sparad["upplagg_id"], sparad["test_id"], sparad["test_arm"]) == (ids["ua"], ids["test"], "arm1")
    # En annan kund når inte tråden.
    await storage.satt_trad_upplagg(b, trad["id"], upplagg_id=ids["ub"])
    assert (await storage.get_outreach_thread(a, trad["id"]))["upplagg_id"] == ids["ua"]

    await storage.satt_prospekt_produkt(a, prospekt["id"], ids["p1"])
    assert (await storage.get_prospect(a, prospekt["id"]))["produkt_id"] == ids["p1"]
    # `bara_tom`: ett prospekt som redan har en produkt behåller den.
    annan = await storage.skapa_produkt(a, namn="En tredje")
    await storage.satt_prospekt_produkt(a, prospekt["id"], annan["id"], bara_tom=True)
    assert (await storage.get_prospect(a, prospekt["id"]))["produkt_id"] == ids["p1"]
    # En annan kund flyttar inte leadet.
    await storage.satt_prospekt_produkt(b, prospekt["id"], annan["id"])
    assert (await storage.get_prospect(a, prospekt["id"]))["produkt_id"] == ids["p1"]


async def utfallsscenario(storage, a: str, b: str, ids: dict) -> None:
    """Armens utfall räknar bara trådarna i testet."""
    nu = datetime.now(timezone.utc)

    async def trad(arm: str | None, *, skickat: bool, svar: str | None = None) -> str:
        p = await storage.create_prospect(
            a, company_name=f"Bolag {uuid.uuid4().hex[:6]}", contact_email=f"{uuid.uuid4().hex[:8]}@exempel.se"
        )
        t = await storage.ensure_outreach_thread(a, prospect_id=p["id"])
        if arm:
            await storage.satt_trad_upplagg(a, t["id"], upplagg_id=ids["ua"], test_id=ids["test"], test_arm=arm)
        m = await storage.queue_outreach_message(
            a, thread_id=t["id"], body="Text", subject="Hej", humanizer_variant="v1", scheduled_at=nu
        )
        if skickat:
            await storage.mark_outreach_message_sent(a, m["message"]["id"], nu)
        if svar:
            await storage.satt_svarsklass(a, t["id"], svar)
        return t["id"]

    await trad("arm1", skickat=True, svar="positivt")
    await trad("arm1", skickat=True)
    await trad("arm1", skickat=False)
    await trad("arm2", skickat=True, svar="negativt")
    await trad(None, skickat=True, svar="positivt")  # utanför testet

    utfall = {r["nyckel"]: r for r in await storage.testarm_utfall(a, ids["test"])}
    assert set(utfall) == {"arm1", "arm2"}
    assert (utfall["arm1"]["utkast"], utfall["arm1"]["skickade"], utfall["arm1"]["svar"], utfall["arm1"]["ja"]) == (3, 2, 1, 1)
    assert (utfall["arm2"]["skickade"], utfall["arm2"]["nej"]) == (1, 1)
    # En annan kund får ingenting, också med rätt test-id.
    assert await storage.testarm_utfall(b, ids["test"]) == []


async def test_tradens_upplagg_satts_en_gang_och_prospektet_far_sin_produkt():
    storage = MemoryStorage()
    a, b = _ny_kund(storage), _ny_kund(storage)
    await tradscenario(storage, a, b, await scenario(storage, a, b))


async def test_testarmens_utfall_raknar_bara_tradar_i_testet():
    storage = MemoryStorage()
    a, b = _ny_kund(storage), _ny_kund(storage)
    await utfallsscenario(storage, a, b, await scenario(storage, a, b))


async def test_ett_bokat_mote_raknas_i_utfallet():
    """Mötesregistret (lead_moten) räknas bredvid samtalsutfallet och statusloggen,
    i testets mätning, för trådens eget möte efter första utskicket (granskningen
    av P6, S2; tests/leads/test_upplaggstest.py prövar gränserna)."""
    storage = MemoryStorage()
    a, b = _ny_kund(storage), _ny_kund(storage)
    ids = await scenario(storage, a, b)
    p = await storage.create_prospect(a, company_name="Möte AB", contact_email="vd@mote.se")
    t = await storage.ensure_outreach_thread(a, prospect_id=p["id"])
    await storage.satt_trad_upplagg(a, t["id"], upplagg_id=ids["ua"], test_id=ids["test"], test_arm="arm1")
    m = await storage.queue_outreach_message(
        a, thread_id=t["id"], body="Text", subject="Hej", humanizer_variant="v1", scheduled_at=None
    )
    await storage.mark_outreach_message_sent(a, m["message"]["id"], "2026-12-05T10:00:00+00:00")
    assert (await storage.testarm_utfall(a, ids["test"]))[0]["moten"] == 0
    storage.lead_moten.append({
        "id": "m1", "tenant_id": a, "prospect_id": p["id"], "thread_id": t["id"], "lage": "bekraftad",
        "created_at": "2026-12-05T11:00:00+00:00",
    })
    assert (await storage.testarm_utfall(a, ids["test"]))[0]["moten"] == 1
