"""upplagg.for_trad: vilket upplägg ett utkast skrivs i (planen P6 steg 4).

Ordningen: uttryckligt val, trådens tidigare, produktens pågående test,
produktens standard, och A för en kund utan produktrad."""

from __future__ import annotations

import uuid
from collections import Counter

import pytest

from app.leads import erbjudanden, produkter, upplagg
from app.storage.memory import MemoryStorage

pytestmark = pytest.mark.anyio


@pytest.fixture
def anyio_backend():
    return "asyncio"


async def _kund(storage: MemoryStorage | None = None) -> tuple[MemoryStorage, str]:
    storage = storage or MemoryStorage()
    tid = str(uuid.uuid4())
    storage.tenants[tid] = {"id": tid, "name": "Prov AB", "slug": f"prov-{tid[:8]}"}
    return storage, tid


async def _trad(storage, tid: str, produkt_id: str | None = None) -> dict:
    prospekt = await storage.create_prospect(tid, company_name=f"Bolag {uuid.uuid4().hex[:6]}", contact_email="vd@exempel.se")
    if produkt_id:
        await storage.satt_prospekt_produkt(tid, prospekt["id"], produkt_id)
    return await storage.ensure_outreach_thread(tid, prospect_id=prospekt["id"])


async def _upplaggen(storage, tid: str, produkt_id: str) -> dict[str, dict]:
    return {u["bas"]: u for u in await storage.lista_upplagg(tid, produkt_id)}


async def _med_test(storage, tid: str, golv: dict, vikter=(1, 1), erbjudande=None) -> tuple[dict, dict, dict]:
    lasta = await _upplaggen(storage, tid, golv["id"])
    eget = await storage.skapa_upplagg(tid, produkt_id=golv["id"], namn="Kort", falt={"langd": "kort"})
    test = await storage.skapa_test(tid, produkt_id=golv["id"], armar=[
        {"nyckel": "arm1", "upplagg_id": lasta["a"]["id"], "erbjudande": None, "vikt": vikter[0]},
        {"nyckel": "arm2", "upplagg_id": eget["id"], "erbjudande": erbjudande, "vikt": vikter[1]},
    ])
    return lasta, eget, test


def test_onskat_tolkas_strikt():
    assert upplagg.onskat("a") == "a" and upplagg.onskat(" B ") == "b"
    uid = str(uuid.uuid4())
    assert upplagg.onskat(uid) == uid
    for skrap in (None, "", "eget", "c", "inte-ett-uuid", 7, {"a": 1}):
        assert upplagg.onskat(skrap) is None


async def test_utan_produktrad_ar_det_a_som_forut():
    storage, tid = await _kund()
    trad = await _trad(storage, tid)
    val = await upplagg.for_trad(storage, tid, trad, produktnamn="Okänd produkt")
    assert val.upplagg is upplagg.A and val.produkt is None and val.test_id is None and val.kalla == "a"
    # Ett uttryckligt B gäller också utan rad.
    assert (await upplagg.for_trad(storage, tid, trad, onskat="b")).upplagg is upplagg.B


async def test_produktens_standard_galler_utan_test():
    storage, tid = await _kund()
    golv = await produkter.skapa(storage, tid, namn="Golv")
    lasta = await _upplaggen(storage, tid, golv["id"])
    trad = await _trad(storage, tid)
    # Produkten hittas på namnet researchen valde, utan hänsyn till versaler.
    val = await upplagg.for_trad(storage, tid, trad, produktnamn="GOLV")
    assert (val.upplagg.id, val.upplagg.struktur, val.kalla) == (lasta["a"]["id"], "a", "standard")
    assert val.produkt["id"] == golv["id"]
    eget = await storage.skapa_upplagg(tid, produkt_id=golv["id"], namn="Kort", falt={"langd": "kort"})
    await storage.satt_standardupplagg(tid, golv["id"], eget["id"])
    val = await upplagg.for_trad(storage, tid, trad, produktnamn="Golv")
    assert (val.upplagg.id, val.upplagg.struktur, val.upplagg.ordtak) == (eget["id"], "eget", 90)


async def test_prospektets_produkt_gar_fore_namnet():
    storage, tid = await _kund()
    golv = await produkter.skapa(storage, tid, namn="Golv")
    tak = await produkter.skapa(storage, tid, namn="Tak")
    b = (await _upplaggen(storage, tid, tak["id"]))["b"]
    await storage.satt_standardupplagg(tid, tak["id"], b["id"])
    trad = await _trad(storage, tid, produkt_id=tak["id"])
    val = await upplagg.for_trad(storage, tid, trad, produktnamn="Golv")
    assert val.produkt["id"] == tak["id"] and val.upplagg.id == b["id"]
    assert golv["id"] != tak["id"]


async def test_testet_valjer_arm_och_samma_lead_far_samma_arm():
    storage, tid = await _kund()
    golv = await produkter.skapa(storage, tid, namn="Golv")
    lasta, eget, test = await _med_test(storage, tid, golv, erbjudande="pilot")
    sedda = Counter()
    for _ in range(40):
        trad = await _trad(storage, tid)
        val = await upplagg.for_trad(storage, tid, trad, produktnamn="Golv")
        igen = await upplagg.for_trad(storage, tid, trad, produktnamn="Golv")
        assert (val.test_id, val.kalla) == (test["id"], "test")
        assert (igen.test_arm, igen.upplagg.id) == (val.test_arm, val.upplagg.id)
        assert val.upplagg.id == {"arm1": lasta["a"]["id"], "arm2": eget["id"]}[val.test_arm]
        # Armens erbjudande följer med, och en arm utan erbjudande lämnar kundens viktning.
        assert val.erbjudande == {"arm1": None, "arm2": "pilot"}[val.test_arm]
        sedda[val.test_arm] += 1
    assert set(sedda) == {"arm1", "arm2"}


async def test_vikterna_styr_fordelningen_och_saltet_skiljer_armen_fran_erbjudandet():
    storage, tid = await _kund()
    golv = await produkter.skapa(storage, tid, namn="Golv")
    _, _, test = await _med_test(storage, tid, golv, vikter=(3, 1))
    antal = Counter()
    lika_som_osaltad = 0
    for n in range(400):
        pid = f"prospekt-{n}"
        val = await upplagg.for_trad(storage, tid, {"id": f"t{n}", "prospect_id": pid}, produktnamn="Golv")
        antal[val.test_arm] += 1
        lika_som_osaltad += val.test_arm == erbjudanden.tilldela(tid, pid, [("arm1", 1), ("arm2", 1)])
    assert 260 <= antal["arm1"] <= 340, antal
    # Med testets id i nyckeln följer armen inte erbjudandearmen för samma lead.
    assert 100 < lika_som_osaltad < 300
    assert test["status"] == "aktivt"


async def test_ett_pausat_eller_avslutat_test_valjer_inte():
    storage, tid = await _kund()
    golv = await produkter.skapa(storage, tid, namn="Golv")
    lasta, _, test = await _med_test(storage, tid, golv)
    trad = await _trad(storage, tid)
    await storage.satt_teststatus(tid, test["id"], "pausat")
    val = await upplagg.for_trad(storage, tid, trad, produktnamn="Golv")
    assert (val.test_id, val.upplagg.id, val.kalla) == (None, lasta["a"]["id"], "standard")


async def test_tradens_tidigare_upplagg_gar_fore_testet_och_standarden():
    storage, tid = await _kund()
    golv = await produkter.skapa(storage, tid, namn="Golv")
    lasta, eget, test = await _med_test(storage, tid, golv)
    trad = await _trad(storage, tid)
    forsta = await upplagg.for_trad(storage, tid, trad, produktnamn="Golv")
    await upplagg.spara_val(storage, tid, trad["id"], forsta)
    sparad = await storage.get_outreach_thread(tid, trad["id"])
    assert (sparad["upplagg_id"], sparad["test_id"], sparad["test_arm"]) == (forsta.upplagg.id, test["id"], forsta.test_arm)

    # Testet avslutas och standarden byts: ett omskrivet utkast behåller sitt upplägg och sin arm.
    await storage.satt_teststatus(tid, test["id"], "avslutat")
    await storage.satt_standardupplagg(tid, golv["id"], lasta["b"]["id"])
    igen = await upplagg.for_trad(storage, tid, sparad, produktnamn="Golv")
    assert (igen.upplagg.id, igen.test_id, igen.test_arm, igen.kalla) == (
        forsta.upplagg.id, test["id"], forsta.test_arm, "trad"
    )
    # En ny tråd följer den nya standarden.
    ny = await upplagg.for_trad(storage, tid, await _trad(storage, tid), produktnamn="Golv")
    assert ny.upplagg.id == lasta["b"]["id"] and ny.test_id is None
    assert eget["id"] != lasta["b"]["id"]


async def test_en_trad_fran_fore_upplaggen_behaller_sin_struktur():
    storage, tid = await _kund()
    golv = await produkter.skapa(storage, tid, namn="Golv")
    lasta = await _upplaggen(storage, tid, golv["id"])
    trad = await _trad(storage, tid)
    await storage.satt_trad_struktur(tid, trad["id"], "b")
    sparad = await storage.get_outreach_thread(tid, trad["id"])
    val = await upplagg.for_trad(storage, tid, sparad, produktnamn="Golv")
    assert (val.upplagg.id, val.upplagg.struktur, val.kalla) == (lasta["b"]["id"], "b", "trad")


async def test_ett_uttryckligt_val_gar_fore_allt():
    storage, tid = await _kund()
    golv = await produkter.skapa(storage, tid, namn="Golv")
    lasta, eget, _ = await _med_test(storage, tid, golv)
    trad = await _trad(storage, tid)
    await upplagg.spara_val(storage, tid, trad["id"], await upplagg.for_trad(storage, tid, trad, produktnamn="Golv"))
    sparad = await storage.get_outreach_thread(tid, trad["id"])

    b = await upplagg.for_trad(storage, tid, sparad, produktnamn="Golv", onskat="b")
    assert (b.upplagg.id, b.test_id, b.kalla) == (lasta["b"]["id"], None, "onskat")
    valt = await upplagg.for_trad(storage, tid, sparad, produktnamn="Golv", onskat=eget["id"])
    assert (valt.upplagg.id, valt.upplagg.struktur, valt.test_id) == (eget["id"], "eget", None)


async def test_en_annan_kunds_upplagg_gar_inte_att_valja():
    storage, a = await _kund()
    _, b = await _kund(storage)
    golv_a = await produkter.skapa(storage, a, namn="Golv")
    golv_b = await produkter.skapa(storage, b, namn="Golv")
    framling = await storage.skapa_upplagg(b, produkt_id=golv_b["id"], namn="Grannens", falt={"instruktion": "Hemligt."})
    trad = await _trad(storage, a)
    val = await upplagg.for_trad(storage, a, trad, produktnamn="Golv", onskat=framling["id"])
    # Valet faller tillbaka på kundens eget: grannens text når aldrig prompten.
    assert val.upplagg.id == (await _upplaggen(storage, a, golv_a["id"]))["a"]["id"] and val.kalla == "standard"


async def test_ett_arkiverat_upplagg_valjs_inte_for_en_ny_trad():
    storage, tid = await _kund()
    golv = await produkter.skapa(storage, tid, namn="Golv")
    lasta, eget, test = await _med_test(storage, tid, golv, vikter=(0, 1))
    await storage.satt_teststatus(tid, test["id"], "avslutat")
    await storage.uppdatera_upplagg(tid, eget["id"], arkiverad=True)
    trad = await _trad(storage, tid)
    assert (await upplagg.for_trad(storage, tid, trad, produktnamn="Golv", onskat=eget["id"])).upplagg.id == lasta["a"]["id"]


async def test_ett_lasfel_ger_a_och_faller_aldrig_utkastet(monkeypatch):
    storage, tid = await _kund()
    await produkter.skapa(storage, tid, namn="Golv")
    trad = await _trad(storage, tid)

    async def trasig(*a, **k):
        raise RuntimeError("relation leads_produkter does not exist")

    monkeypatch.setattr(storage, "lista_produkter", trasig)
    monkeypatch.setattr(storage, "hamta_produkt", trasig)
    val = await upplagg.for_trad(storage, tid, trad, produktnamn="Golv")
    assert val.upplagg is upplagg.A and val.kalla == "a"


async def test_valet_sparas_bara_for_ett_upplagg_med_rad():
    storage, tid = await _kund()
    trad = await _trad(storage, tid)
    await upplagg.spara_val(storage, tid, trad["id"], await upplagg.for_trad(storage, tid, trad))
    assert (await storage.get_outreach_thread(tid, trad["id"])).get("upplagg_id") is None


async def test_ett_uttryckligt_val_pa_en_trad_i_testet_lamnar_testet():
    """Granskningen av P6 (M2, beslutet i rättningsrundan): ett uttryckligt A
    eller B vid Skriv om / Skapa om skriver mejlet i det upplägget. Tråden får
    uppläggets verkliga värden och lämnar testet, så att armen inte räknar ett
    mejl som inte är skrivet i den. Ingen 409: användaren bad om omskrivningen."""
    storage, tid = await _kund()
    golv = await produkter.skapa(storage, tid, namn="Golv")
    lasta = await _upplaggen(storage, tid, golv["id"])
    eget = await storage.skapa_upplagg(tid, produkt_id=golv["id"], namn="Kort", falt={"langd": "kort"})
    test = await storage.skapa_test(tid, produkt_id=golv["id"], armar=[
        {"nyckel": "arm1", "upplagg_id": lasta["b"]["id"], "erbjudande": None, "vikt": 1},
        {"nyckel": "arm2", "upplagg_id": eget["id"], "erbjudande": None, "vikt": 1},
    ])
    trad = await _trad(storage, tid, golv["id"])

    forsta = await upplagg.for_trad(storage, tid, trad, produktnamn="Golv")
    assert forsta.kalla == "test"
    await storage.satt_trad_struktur(tid, trad["id"], forsta.upplagg.struktur)
    await upplagg.spara_val(storage, tid, trad["id"], forsta)
    i_testet = await storage.get_outreach_thread(tid, trad["id"])
    assert i_testet["test_id"] == test["id"]
    assert await upplagg.i_test(storage, tid, i_testet)

    trad = await storage.get_outreach_thread(tid, trad["id"])
    omskriven = await upplagg.for_trad(storage, tid, trad, produktnamn="Golv", onskat="a")
    assert omskriven.kalla == "onskat" and omskriven.upplagg.id == lasta["a"]["id"]
    await storage.satt_trad_struktur(tid, trad["id"], omskriven.upplagg.struktur)
    await upplagg.spara_val(storage, tid, trad["id"], omskriven)

    efter = await storage.get_outreach_thread(tid, trad["id"])
    assert efter["upplagg_id"] == lasta["a"]["id"] and efter["struktur"] == "a"
    assert efter["test_id"] is None and efter["test_arm"] is None
    assert not await upplagg.i_test(storage, tid, efter)
    # Nästa utkast på tråden följer upplägget den nu är skriven i (regel 2).
    nasta = await upplagg.for_trad(storage, tid, efter, produktnamn="Golv")
    assert nasta.upplagg.id == lasta["a"]["id"] and nasta.kalla == "trad"
    # Och armen räknar den inte.
    assert all(r["utkast"] == 0 for r in await storage.testarm_utfall(tid, test["id"]))


async def test_produktens_upplagg_ar_inget_uttryckligt_val_och_traden_stannar_i_testet():
    storage, tid = await _kund()
    golv = await produkter.skapa(storage, tid, namn="Golv")
    lasta = await _upplaggen(storage, tid, golv["id"])
    eget = await storage.skapa_upplagg(tid, produkt_id=golv["id"], namn="Kort", falt={"langd": "kort"})
    test = await storage.skapa_test(tid, produkt_id=golv["id"], armar=[
        {"nyckel": "arm1", "upplagg_id": lasta["b"]["id"], "erbjudande": None, "vikt": 1},
        {"nyckel": "arm2", "upplagg_id": eget["id"], "erbjudande": None, "vikt": 1},
    ])
    trad = await _trad(storage, tid, golv["id"])
    forsta = await upplagg.for_trad(storage, tid, trad, produktnamn="Golv")
    await upplagg.spara_val(storage, tid, trad["id"], forsta)
    trad = await storage.get_outreach_thread(tid, trad["id"])
    igen = await upplagg.for_trad(storage, tid, trad, produktnamn="Golv", onskat=None)
    await upplagg.spara_val(storage, tid, trad["id"], igen)
    efter = await storage.get_outreach_thread(tid, trad["id"])
    assert efter["test_id"] == test["id"] and efter["upplagg_id"] == forsta.upplagg.id
