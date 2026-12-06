"""app/leads/produkter.py: tabellen först, listan som reserv, och spegeln
tillbaka till inställningarna (planen P6 steg 2)."""

from __future__ import annotations

import uuid

import pytest

from app.agent.leads_research_v2 import las_produkter
from app.leads import produkter
from app.storage.memory import MemoryStorage

pytestmark = pytest.mark.anyio


@pytest.fixture
def anyio_backend():
    return "asyncio"


async def _kund(installningar: dict | None = None) -> tuple[MemoryStorage, str]:
    storage = MemoryStorage()
    tid = str(uuid.uuid4())
    storage.tenants[tid] = {"id": tid, "name": "Prov AB", "slug": f"prov-{tid[:8]}"}
    if installningar is not None:
        await storage.set_agent_settings(tid, agent_type="leads", settings=installningar)
    return storage, tid


async def _sparat(storage, tid: str) -> dict:
    return await storage.get_agent_settings(tid, agent_type="leads")


GAMLA = {
    "produkter": [
        {"namn": "Städ", "nytta": "Rent på en dag."},
        {"namn": "städ", "nytta": "Samma namn igen."},
        {"namn": "Fönsterputs", "nytta": ""},
    ],
    "segment": [{"bransch": "Kontor", "varfor": "Stora ytor"}],
    "offentlig_sektor": True,
    "automation": {"struktur": "b"},
    "autonomy": "draft",
}


async def test_reserven_laser_listan_utan_att_skriva():
    storage, tid = await _kund(GAMLA)
    rader = await produkter.lista(storage, tid)
    assert [(r["id"], r["namn"]) for r in rader] == [(None, "Städ"), (None, "Fönsterputs")]
    # Kundens segment står på den första produkten, som i migrationen.
    assert rader[0]["malgrupp"] == {"segment": [{"bransch": "Kontor", "varfor": "Stora ytor"}], "offentlig_sektor": True}
    assert rader[1]["malgrupp"] == {"segment": [], "offentlig_sektor": False}
    assert await storage.lista_produkter(tid, med_arkiverade=True) == []


async def test_flytten_ger_rader_med_a_och_b_och_gar_att_gora_om():
    storage, tid = await _kund(GAMLA)
    rader = await produkter.lista(storage, tid, flytta=True)
    assert [r["namn"] for r in rader] == ["Städ", "Fönsterputs"] and all(r["id"] for r in rader)
    for r in rader:
        upplagg = await storage.lista_upplagg(tid, r["id"])
        assert [(u["bas"], u["last"], u["standard"]) for u in upplagg] == [("a", True, False), ("b", True, True)]
    igen = await produkter.lista(storage, tid, flytta=True)
    assert [r["id"] for r in igen] == [r["id"] for r in rader]
    assert len(await storage.lista_produkter(tid, med_arkiverade=True)) == 2


async def test_en_arkiverad_produkt_kommer_inte_tillbaka_ur_listan():
    storage, tid = await _kund(GAMLA)
    rader = await produkter.lista(storage, tid, flytta=True)
    for r in rader:
        await produkter.arkivera(storage, tid, r["id"])
    # Alla arkiverade: tabellen gäller fortfarande, listan flyttas inte en gång till.
    assert await produkter.sakra(storage, tid, GAMLA) != []
    assert len(await storage.lista_produkter(tid, med_arkiverade=True)) == 2
    assert (await _sparat(storage, tid))["produkter"] == []


async def test_tabellen_som_faller_lamnar_listan(monkeypatch):
    storage, tid = await _kund(GAMLA)

    async def trasig(*a, **k):
        raise RuntimeError("relation leads_produkter does not exist")

    monkeypatch.setattr(storage, "lista_produkter", trasig)
    rader = await produkter.lista(storage, tid, flytta=True)
    assert [r["namn"] for r in rader] == ["Städ", "Fönsterputs"] and rader[0]["id"] is None


async def test_spegeln_skriver_listan_och_segmenten_och_ror_inget_annat():
    storage, tid = await _kund({"autonomy": "draft", "segment": [{"bransch": "Gamla", "varfor": ""}]})
    forsta = await produkter.skapa(storage, tid, namn="Golv", nytta="Nya golv.")
    # Kundens segment från före produkterna följer med till den första.
    assert forsta["malgrupp"]["segment"] == [{"bransch": "Gamla", "varfor": ""}]
    await produkter.skapa(
        storage, tid, namn="Tak", nytta="Täta tak.",
        malgrupp={"segment": [{"bransch": "Brf", "varfor": "Äldre hus"}, {"bransch": "gamla"}], "offentlig_sektor": True},
    )
    sparat = await _sparat(storage, tid)
    assert las_produkter(sparat) == [{"namn": "Golv", "nytta": "Nya golv."}, {"namn": "Tak", "nytta": "Täta tak."}]
    # I produktordning, utan dubbletter (versaler räknas inte).
    assert [s["bransch"] for s in sparat["segment"]] == ["Gamla", "Brf"]
    assert sparat["offentlig_sektor"] is True and sparat["autonomy"] == "draft"


async def test_namnbytet_foljer_med_i_erbjudandena():
    storage, tid = await _kund({
        "erbjudanden": {
            "aktiva": [{"nyckel": "pilot", "vikt": 1}],
            "villkor": {"pilot": {"golv": "20 platser.", "Tak": "10 platser."}, "garanti": "Samma för alla."},
            "amnen": {"Golv": ["Nya golv?"]},
            "kort_utfall": {"Golv": "nya golv på en vecka"},
            "demo": {"Golv": "https://exempel.se/demo"},
            "webbplats": "https://exempel.se",
        }
    })
    golv = await produkter.skapa(storage, tid, namn="Golv")
    await produkter.skapa(storage, tid, namn="Tak")
    await produkter.andra(storage, tid, golv["id"], namn="Golvläggning")
    val = (await _sparat(storage, tid))["erbjudanden"]
    assert val["villkor"] == {"pilot": {"Golvläggning": "20 platser.", "Tak": "10 platser."}, "garanti": "Samma för alla."}
    assert val["amnen"] == {"Golvläggning": ["Nya golv?"]}
    assert val["kort_utfall"] == {"Golvläggning": "nya golv på en vecka"}
    assert val["demo"] == {"Golvläggning": "https://exempel.se/demo"}
    assert val["webbplats"] == "https://exempel.se" and val["aktiva"] == [{"nyckel": "pilot", "vikt": 1}]
    assert [p["namn"] for p in las_produkter(await _sparat(storage, tid))] == ["Golvläggning", "Tak"]


async def test_valideringen_svarar_pa_tva_sprak():
    storage, tid = await _kund({})
    with pytest.raises(produkter.Produktfel) as fel:
        await produkter.skapa(storage, tid, namn="  ")
    assert fel.value.kod == "namn" and fel.value.sv and fel.value.en and fel.value.sv != fel.value.en
    await produkter.skapa(storage, tid, namn="Golv")
    with pytest.raises(produkter.Produktfel) as fel:
        await produkter.skapa(storage, tid, namn="GOLV")
    assert (fel.value.kod, fel.value.status) == ("namn_upptaget", 409)
    with pytest.raises(produkter.Produktfel) as fel:
        await produkter.skapa(storage, tid, namn="Tak", lankar=[{"etikett": "Fel", "url": "javascript:alert(1)"}])
    assert fel.value.kod == "lank_ogiltig"
    for n in range(produkter.MAX_PRODUKTER - 1):
        await produkter.skapa(storage, tid, namn=f"Produkt {n}")
    with pytest.raises(produkter.Produktfel) as fel:
        await produkter.skapa(storage, tid, namn="En för mycket")
    assert (fel.value.kod, fel.value.status) == ("for_manga", 409)


async def test_arkivering_avslutar_testet_och_tar_produkten_ur_listan():
    storage, tid = await _kund({})
    golv = await produkter.skapa(storage, tid, namn="Golv")
    upplagg = await storage.lista_upplagg(tid, golv["id"])
    assert [u["bas"] for u in upplagg] == ["a", "b"] and upplagg[0]["standard"]
    test = await storage.skapa_test(tid, produkt_id=golv["id"], armar=[
        {"nyckel": "arm1", "upplagg_id": upplagg[0]["id"], "erbjudande": None, "vikt": 1},
        {"nyckel": "arm2", "upplagg_id": upplagg[1]["id"], "erbjudande": None, "vikt": 1},
    ])
    arkiverad = await produkter.arkivera(storage, tid, golv["id"])
    assert arkiverad["arkiverad"] is True
    assert (await storage.hamta_test(tid, test["id"]))["status"] == "avslutat"
    assert await produkter.lista(storage, tid) == []
    assert (await _sparat(storage, tid))["produkter"] == []
    # Raden står kvar och går att ta tillbaka.
    tillbaka = await produkter.andra(storage, tid, golv["id"], arkiverad=False)
    assert tillbaka["arkiverad"] is False
    assert [p["namn"] for p in las_produkter(await _sparat(storage, tid))] == ["Golv"]


async def test_en_annan_kund_nar_inte_produkten():
    storage, a = await _kund({})
    b = str(uuid.uuid4())
    golv = await produkter.skapa(storage, a, namn="Golv")
    assert await produkter.hamta(storage, b, golv["id"]) is None
    assert await produkter.andra(storage, b, golv["id"], namn="Kapad") is None
    assert await produkter.arkivera(storage, b, golv["id"]) is None
    assert (await produkter.hamta(storage, a, golv["id"]))["namn"] == "Golv"


async def test_den_gamla_skrivvagen_uppdaterar_lagger_till_och_arkiverar():
    storage, tid = await _kund(GAMLA)
    fore = await produkter.lista(storage, tid, flytta=True)
    await produkter.fran_lista(storage, tid, [
        {"namn": "Golvvård", "nytta": "Ny."},
        {"namn": "STÄD", "nytta": "Rent på en förmiddag."},
    ])
    efter = await produkter.lista(storage, tid)
    assert [(r["namn"], r["nytta"]) for r in efter] == [("Golvvård", "Ny."), ("STÄD", "Rent på en förmiddag.")]
    # Samma rad, inte en ny: uppläggen och målgruppen sitter kvar.
    assert efter[1]["id"] == fore[0]["id"] and efter[1]["malgrupp"]["offentlig_sektor"] is True
    alla = await storage.lista_produkter(tid, med_arkiverade=True)
    assert {r["namn"] for r in alla if r["arkiverad"]} == {"Fönsterputs"}
    assert len(await storage.lista_upplagg(tid, efter[0]["id"])) == 2


async def test_kundnivans_segment_hamnar_pa_forsta_produkten():
    storage, tid = await _kund({})
    assert await produkter.satt_kundniva(storage, tid, segment=[{"bransch": "Kontor"}]) is False
    golv = await produkter.skapa(storage, tid, namn="Golv")
    tak = await produkter.skapa(storage, tid, namn="Tak", malgrupp={"segment": [{"bransch": "Brf"}]})
    assert await produkter.satt_kundniva(
        storage, tid, segment=[{"bransch": "Kontor"}, {"bransch": "Brf"}, {"bransch": "Skolor"}], offentlig_sektor=True
    )
    assert [s["bransch"] for s in (await produkter.hamta(storage, tid, golv["id"]))["malgrupp"]["segment"]] == [
        "Kontor", "Skolor"
    ]
    assert [s["bransch"] for s in (await produkter.hamta(storage, tid, tak["id"]))["malgrupp"]["segment"]] == ["Brf"]
    sparat = await _sparat(storage, tid)
    assert [s["bransch"] for s in sparat["segment"]] == ["Kontor", "Skolor", "Brf"] and sparat["offentlig_sektor"] is True
