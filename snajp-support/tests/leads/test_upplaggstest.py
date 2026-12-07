"""Produktens test (planen P6 steg 5): armarnas regler och sammanställningen
med samma ledarregel som erbjudandena. Kör i minne, ingen modell."""

from __future__ import annotations

import pytest

from app.leads import erbjudanden, produkter, upplaggstest
from app.storage.memory import MemoryStorage

TID = "kund-test"


@pytest.fixture
def anyio_backend():
    return "asyncio"


async def _miljo():
    storage = MemoryStorage()
    await storage.set_agent_settings(TID, agent_type="leads", settings={})
    golv = await produkter.skapa(storage, TID, namn="Golv", nytta="Nya golv.")
    upplagg = {u["bas"]: u for u in await storage.lista_upplagg(TID, golv["id"])}
    eget = await storage.skapa_upplagg(TID, produkt_id=golv["id"], namn="Kort", bas="eget", falt={})
    return storage, golv, upplagg["a"], upplagg["b"], eget


async def _fel(storage, produkt, armar) -> str:
    with pytest.raises(upplaggstest.Testfel) as fangat:
        await upplaggstest.validera_armar(storage, TID, produkt, armar)
    assert fangat.value.sv != fangat.value.en and fangat.value.status == 422
    return fangat.value.kod


@pytest.mark.anyio
async def test_armarna_far_nycklar_och_vikten_ett_som_standard():
    storage, golv, a, b, eget = await _miljo()
    armar = await upplaggstest.validera_armar(
        storage, TID, golv, [{"upplagg_id": a["id"]}, {"upplagg_id": b["id"], "vikt": 3}, {"upplagg_id": eget["id"]}]
    )
    assert armar == [
        {"nyckel": "arm1", "upplagg_id": a["id"], "erbjudande": None, "vikt": 1},
        {"nyckel": "arm2", "upplagg_id": b["id"], "erbjudande": None, "vikt": 3},
        {"nyckel": "arm3", "upplagg_id": eget["id"], "erbjudande": None, "vikt": 1},
    ]


@pytest.mark.anyio
async def test_tva_till_fyra_armar_och_vikt_ett_till_tio():
    storage, golv, a, b, eget = await _miljo()
    assert await _fel(storage, golv, [{"upplagg_id": a["id"]}]) == "antal_armar"
    assert await _fel(storage, golv, [{"upplagg_id": a["id"]}] * 5) == "antal_armar"
    assert await _fel(storage, golv, "inte en lista") == "antal_armar"
    for vikt in (0, 11, True, "3", 2.5):
        assert await _fel(storage, golv, [{"upplagg_id": a["id"], "vikt": vikt}, {"upplagg_id": b["id"]}]) == "vikt"
    assert await _fel(storage, golv, [{"upplagg_id": a["id"]}, "arm"]) == "arm"


@pytest.mark.anyio
async def test_upplagget_ska_vara_produktens_och_inte_arkiverat():
    storage, golv, a, b, eget = await _miljo()
    tak = await produkter.skapa(storage, TID, namn="Tak", nytta="Nya tak.")
    annans = (await storage.lista_upplagg(TID, tak["id"]))[0]
    assert await _fel(storage, golv, [{"upplagg_id": a["id"]}, {"upplagg_id": annans["id"]}]) == "upplagg_saknas"
    assert await _fel(storage, golv, [{"upplagg_id": a["id"]}, {"upplagg_id": "inte-ett-id"}]) == "upplagg_saknas"
    await storage.uppdatera_upplagg(TID, eget["id"], arkiverad=True)
    assert await _fel(storage, golv, [{"upplagg_id": a["id"]}, {"upplagg_id": eget["id"]}]) == "upplagg_saknas"


@pytest.mark.anyio
async def test_erbjudandet_ska_ha_villkor_for_produkten_och_armarna_ska_skilja_sig():
    storage, golv, a, b, eget = await _miljo()
    assert await upplaggstest.valbara_erbjudanden(storage, TID, "Golv") == []
    nyckel = next(iter(erbjudanden.katalog()))
    assert await _fel(storage, golv, [{"upplagg_id": a["id"], "erbjudande": nyckel}, {"upplagg_id": b["id"]}]) == "erbjudande_saknas"
    await storage.set_agent_settings(
        TID, agent_type="leads",
        settings={
            **await storage.get_agent_settings(TID, agent_type="leads"),
            # Villkor per produkt är {produktnamn: text} (erbjudanden._villkoret).
            "erbjudanden": {"villkor": {nyckel: {"Golv": "Fem leads utan kostnad."}}},
        },
    )
    valbara = await upplaggstest.valbara_erbjudanden(storage, TID, "Golv")
    assert [e["nyckel"] for e in valbara] == [nyckel] and valbara[0]["namn"]
    # Samma upplägg med och utan erbjudande är två olika armar.
    armar = await upplaggstest.validera_armar(
        storage, TID, golv, [{"upplagg_id": a["id"], "erbjudande": nyckel}, {"upplagg_id": a["id"]}]
    )
    assert [arm["erbjudande"] for arm in armar] == [nyckel, None]
    assert await _fel(storage, golv, [{"upplagg_id": a["id"]}, {"upplagg_id": a["id"], "erbjudande": ""}]) == "dubbel_arm"


def _test(armar=3):
    return {
        "id": "t1", "produkt_id": "p1", "status": "aktivt", "created_at": "2026-12-01T08:00:00+00:00",
        "avslutat_at": None,
        "armar": [
            {"nyckel": f"arm{n}", "upplagg_id": f"u{n}", "erbjudande": "gratis" if n == 2 else None, "vikt": n}
            for n in range(1, armar + 1)
        ],
    }


def test_for_tidigt_tills_tva_armar_har_trettio_skickade():
    ut = upplaggstest.sammanstall(
        _test(),
        [
            {"nyckel": "arm1", "skickade": 29, "svar": 9, "positiva": 9},
            {"nyckel": "arm2", "skickade": 40, "svar": 1, "positiva": 0},
        ],
        upplaggsnamn={"u1": "A, utförlig", "u2": "Kort"}, erbjudandenamn={"gratis": "Gratis prov"},
    )
    assert ut["ledare"] is None and ut["p_varde"] is None and ut["min_skickade"] == 30
    assert [a["lage"] for a in ut["armar"]] == ["for_tidigt"] * 3
    forsta, andra, tredje = ut["armar"]
    assert forsta["namn"] == "A, utförlig" and forsta["skickade"] == 29 and forsta["vikt"] == 1
    assert andra["erbjudande"] == "gratis" and andra["erbjudande_namn"] == "Gratis prov"
    # En arm utan trådar står med nollor, inte borta.
    assert tredje["skickade"] == 0 and tredje["svarsfrekvens"] is None and tredje["namn"] == ""
    assert ut["status"] == "aktivt" and ut["startat"] and ut["avslutat"] is None


def test_en_arm_leder_nar_skillnaden_haller():
    ut = upplaggstest.sammanstall(
        _test(2),
        [
            {"nyckel": "arm1", "skickade": 100, "svar": 30, "positiva": 25},
            {"nyckel": "arm2", "skickade": 100, "svar": 6, "positiva": 4},
        ],
    )
    assert ut["ledare"] == "arm1" and ut["p_varde"] < 0.05
    assert [a["lage"] for a in ut["armar"]] == ["leder", "for_tidigt"]
    assert ut["armar"][0]["positiv_andel"] == 0.25
    # Lika bra armar: ingen leder, hur många som än skickats.
    jamnt = upplaggstest.sammanstall(
        _test(2),
        [
            {"nyckel": "arm1", "skickade": 200, "svar": 20, "positiva": 11},
            {"nyckel": "arm2", "skickade": 200, "svar": 20, "positiva": 10},
        ],
    )
    assert jamnt["ledare"] is None and jamnt["p_varde"] > 0.05


def test_demolankens_matt_lamnas_inte_ut():
    ut = upplaggstest.sammanstall(_test(2), [{"nyckel": "arm1", "skickade": 40, "klick": 7, "besok": 5}])
    for arm in ut["armar"]:
        assert not set(arm) & set(erbjudanden.DEMOLANKSFALT)


@pytest.mark.anyio
async def test_for_kunden_raknar_tradarna_i_testet_och_behaller_arkiverade_namn():
    storage, golv, a, b, eget = await _miljo()
    armar = await upplaggstest.validera_armar(storage, TID, golv, [{"upplagg_id": a["id"]}, {"upplagg_id": eget["id"]}])
    test = await storage.skapa_test(TID, produkt_id=golv["id"], armar=armar)
    ut = await upplaggstest.for_kunden(storage, TID, test)
    assert [(arm["nyckel"], arm["namn"], arm["skickade"]) for arm in ut["armar"]] == [
        ("arm1", "A, utförlig", 0), ("arm2", "Kort", 0),
    ]
    await storage.satt_teststatus(TID, test["id"], "avslutat")
    await storage.uppdatera_upplagg(TID, eget["id"], arkiverad=True)
    efter = await upplaggstest.for_kunden(storage, TID, await storage.hamta_test(TID, test["id"]))
    assert efter["status"] == "avslutat" and efter["avslutat"] and efter["armar"][1]["namn"] == "Kort"


@pytest.mark.anyio
async def test_en_arm_med_erbjudande_maste_ha_ett_upplagg_som_bar_det():
    """Granskningen av P6 (S3): ett eget upplägg med delen Erbjudande avslagen
    skriver inget erbjudande, så armarna (X, erbjudande) och (X, inget) skrev samma
    mejl och testet mätte slumpen."""
    from app.leads import upplagg

    storage, golv, a, b, eget = await _miljo()
    falt = upplagg.validera_falt({
        "delar": [{"del": d, "pa": d not in ("erbjudande", "bevis")} for d in upplagg.DELAR],
    })
    utan = await storage.skapa_upplagg(TID, produkt_id=golv["id"], namn="Utan erbjudande", falt=falt)
    assert not upplagg.fran_rad(utan)._pa("erbjudande")
    nyckel = next(iter(erbjudanden.katalog()))
    await storage.set_agent_settings(TID, agent_type="leads", settings={
        **await storage.get_agent_settings(TID, agent_type="leads"),
        "erbjudanden": {"villkor": {nyckel: {"Golv": "Fem leads utan kostnad."}}},
    })
    assert await _fel(storage, golv, [{"upplagg_id": utan["id"], "erbjudande": nyckel}, {"upplagg_id": utan["id"]}]) == "erbjudande_utan_del"
    assert await _fel(storage, golv, [{"upplagg_id": utan["id"], "erbjudande": nyckel}, {"upplagg_id": a["id"]}]) == "erbjudande_utan_del"
    # Utan erbjudande går upplägget bra, och A och B bär alltid sitt erbjudande.
    armar = await upplaggstest.validera_armar(
        storage, TID, golv, [{"upplagg_id": utan["id"]}, {"upplagg_id": a["id"], "erbjudande": nyckel}, {"upplagg_id": b["id"], "erbjudande": nyckel}]
    )
    assert [arm["erbjudande"] for arm in armar] == [None, nyckel, nyckel]


@pytest.mark.anyio
async def test_ett_mote_raknas_for_traden_och_efter_forsta_utskicket_och_bara_i_testet():
    """Granskningen av P6 (S2): ett möte i lead_moten räknas bara för tråden det
    bokades i och efter trådens första utskick, och bara i produkttestets mätning.
    Mätningen av erbjudanden och A/B är den den var före P6."""
    import uuid
    from datetime import datetime, timedelta, timezone

    storage, golv, a, b, eget = await _miljo()
    test = await storage.skapa_test(TID, produkt_id=golv["id"], armar=[
        {"nyckel": "arm1", "upplagg_id": a["id"], "erbjudande": None, "vikt": 1},
        {"nyckel": "arm2", "upplagg_id": eget["id"], "erbjudande": None, "vikt": 1},
    ])
    nu = datetime.now(timezone.utc)

    async def _trad(arm: str, skickat: datetime) -> dict:
        prospekt = await storage.create_prospect(TID, company_name=f"Bolag {uuid.uuid4().hex[:6]}", contact_email="kim@exempel.test")
        trad = await storage.ensure_outreach_thread(TID, prospect_id=prospekt["id"])
        await storage.satt_trad_struktur(TID, trad["id"], "a")
        await storage.satt_trad_upplagg(TID, trad["id"], upplagg_id=a["id"], test_id=test["id"], test_arm=arm)
        storage.outreach_messages.setdefault(TID, []).append({
            "id": str(uuid.uuid4()), "tenant_id": TID, "thread_id": trad["id"], "direction": "outbound",
            "sent_at": skickat, "created_at": skickat,
        })
        return trad

    def _mote(trad: dict | None, prospect_id: str, nar: datetime) -> None:
        storage.lead_moten.append({
            "id": str(uuid.uuid4()), "tenant_id": TID, "prospect_id": prospect_id,
            "thread_id": trad["id"] if trad else None, "lage": "bekraftad", "created_at": nar, "start_at": nar,
        })

    efter = await _trad("arm1", nu - timedelta(days=5))
    _mote(efter, efter["prospect_id"], nu - timedelta(days=1))          # räknas
    fore = await _trad("arm1", nu - timedelta(days=5))
    _mote(fore, fore["prospect_id"], nu - timedelta(days=30))           # före mejlet
    annan = await _trad("arm2", nu - timedelta(days=5))
    _mote(None, annan["prospect_id"], nu - timedelta(days=1))           # inte trådens

    armar = {r["nyckel"]: r for r in await storage.testarm_utfall(TID, test["id"])}
    assert (armar["arm1"]["skickade"], armar["arm1"]["moten"]) == (2, 1)
    assert (armar["arm2"]["skickade"], armar["arm2"]["moten"]) == (1, 0)
    assert all(r["moten"] == 0 for r in await storage.struktur_utfall(TID))
