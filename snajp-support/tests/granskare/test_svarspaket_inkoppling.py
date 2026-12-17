"""Svarspaketet i flödet (den autonoma supportagenten, uppgift 3.4, inkopplingen).

Med `GRANSKARE_PA` och `KA_MASKNING_PA` på byggs svarspaketet i samma steg som rapporten, ur
samma fångst, och bara paketet sparas med granskningen (migration 218). Fångstens svar är
kundens data och sparas aldrig. Dirigenten lägger paketet i uppdraget till den kodande
agenten (`svarspaket` i planens kontrakt för `uppdrag.json`), och köraren skickar så mycket
av det som ryms i arbetsflödets indata. Utan någon av brytarna är fältet `null` som förut.

Påhittade motparter, påhittad fångst, påhittad modell och minneslagringen: inget når nätet.
Alla namn och värden är påhittade.
"""

from __future__ import annotations

import json

import httpx
import pytest

from app.granskare import granskning as g
from app.granskare import svarspaket as sp
from app.ka.korare import STORSTA_INDATA_TECKEN, _med_svarspaket
from app.ka.motparter import FangstenFoll
from app.ka.pahittade import PahittadFangst, pahittad_fangst
from tests.granskare.test_granskningens_start import BAS_URL, Prov, instaellningar
from tests.ka.test_korare import BAS, KODA, KORNING, Natet, _korare, _korningar

pytestmark = pytest.mark.anyio

HEMLIGT = ("Bertil Exempelsson", "bertil@exempel-hemlig.se", "Hemligbolaget Norr AB", "4737")
BADA = instaellningar(ka_maskning_pa=True)


@pytest.fixture
def anyio_backend():
    return "asyncio"


def _fangst() -> PahittadFangst:
    rader = [{"id": f"0000000{i}-1111-4222-8333-444455556666", "name": HEMLIGT[2], "email": HEMLIGT[1],
              "owner": HEMLIGT[0], "employees": int(HEMLIGT[3]), "relation": "customer"} for i in range(3)]
    return PahittadFangst(svar=pahittad_fangst(adress=f"{BAS_URL}/dashboard/bolag", svar=[
        {"vy": "bred", "metod": "GET", "url": f"{BAS_URL}/api/snajp-support/crm/v1/companies?limit=50&sort=-updated",
         "typ": "fetch", "status": 200, "innehallstyp": "application/json",
         "kropp": json.dumps({"data": rader, "next_cursor": None})},
    ]))


def _hemligt_i(varde) -> list[str]:
    text = json.dumps(varde, ensure_ascii=False, default=str)
    return [h for h in HEMLIGT if h in text]


async def _kodningens_paket(p: Prov, settings) -> list:
    await p.kund()
    await p.arende()
    for _ in range(3):
        await p.kor(settings)
    return [k.get("svarspaket") for k in p.kodningar()]


async def test_med_bada_brytarna_bar_uppdraget_paketet_ur_granskningens_fangst():
    p = Prov(fangst=_fangst())
    paket = await _kodningens_paket(p, BADA)
    assert len(paket) == 1 and paket[0] is not None
    sparat = await p.s.hamta_svarspaket(next(iter(p.s._plattformsarenden())))
    # Uppdraget bär paketet som det sparades, och paketet är det svarspaket.py bygger ur fångsten.
    assert paket[0] == sparat == sp.bygg_svarspaket(p.fangst.svar, settings=BADA)
    assert sparat["svar"][0]["url"] == "/api/snajp-support/crm/v1/companies?limit=&sort=-updated"
    assert len(json.loads(sparat["svar"][0]["kropp"])["data"]) == 3
    assert _hemligt_i(sparat) == []


async def test_fangstens_svar_sparas_aldrig_bara_paketet():
    p = Prov(fangst=_fangst())
    await _kodningens_paket(p, BADA)
    arende_id = next(iter(p.s._plattformsarenden()))
    [granskningen] = await p.s.list_granskningar(arende_id)
    # Raden bär varken paketet eller svaren, och inget i lagret bär ett värde ur fångsten.
    assert "svarspaket" not in granskningen
    assert _hemligt_i(p.s._granskningar()) == []
    assert _hemligt_i(await p.varv(arende_id)) == []


@pytest.mark.parametrize("settings", [instaellningar(ka_maskning_pa=False), instaellningar()])
async def test_utan_maskningen_byggs_inget_paket_och_uppdraget_bar_null(settings):
    p = Prov(fangst=_fangst())
    paket = await _kodningens_paket(p, settings)
    assert paket == [None]
    assert await p.s.hamta_svarspaket(next(iter(p.s._plattformsarenden()))) is None


async def test_en_fangst_som_foll_ger_inget_paket():
    p = Prov(fangst=PahittadFangst(svar=FangstenFoll("tidsgrans")))
    await p.kund()
    a = await p.arende()
    await p.kor(BADA)
    [granskningen] = await p.s.list_granskningar(a["id"])
    assert granskningen["utfall"] == "overlamning"
    assert await p.s.hamta_svarspaket(a["id"]) is None


async def test_ett_paket_som_inte_gar_att_bygga_hindrar_aldrig_rapporten(monkeypatch):
    def faller(*_a, **_k):
        raise RuntimeError("påhittat fel")

    monkeypatch.setattr(g, "bygg_svarspaket", faller)
    p = Prov(fangst=_fangst())
    await p.kund()
    a = await p.arende()
    await p.kor(BADA)
    [granskningen] = await p.s.list_granskningar(a["id"])
    assert granskningen["utfall"] == "rapport"
    assert await p.s.hamta_svarspaket(a["id"]) is None


def test_bara_bada_brytarna_slar_pa_paketet():
    assert g.svarspaket_pa(BADA) is True
    assert g.svarspaket_pa(instaellningar(ka_maskning_pa=False)) is False
    assert g.svarspaket_pa(instaellningar(granskare_pa=False, ka_maskning_pa=True)) is False
    assert g.svarspaket_pa(instaellningar(ka_maskning_pa="true")) is False


# -- Köraren -----------------------------------------------------------------------------------


def _startande(satt: list):
    def starta(request: httpx.Request) -> httpx.Response:
        satt.append(json.loads(request.content))
        return httpx.Response(200, json={"workflow_run_id": 77})
    return starta


def _paket(antal: int, storlek: int = 10) -> dict:
    return {"version": 1, "adress": "/dashboard/bolag", "status": {"bred": 200},
            "svar": [{"vy": "bred", "metod": "GET", "url": f"/api/snajp-support/crm/oversikt?x={i}", "typ": "fetch",
                      "status": 200, "innehallstyp": "application/json", "kropp": "x" * storlek}
                     for i in range(antal)]}


async def test_koraren_skickar_paketet_i_uppdraget():
    satt: list = []
    natet = Natet({("GET", "api.github.com", f"{KODA}/runs"): _korningar(),
                   ("POST", "api.github.com", f"{KODA}/dispatches"): _startande(satt)})
    await _korare(natet).starta_kodning(korning=KORNING, arendenummer="F-AC3K", varv=1, bas=BAS, underlag={},
                                        svarspaket=_paket(3))
    [start] = satt
    assert json.loads(start["inputs"]["uppdrag"])["svarspaket"] == _paket(3)


async def test_ett_for_stort_paket_kapas_bakifran_sa_att_starten_ryms():
    satt: list = []
    natet = Natet({("GET", "api.github.com", f"{KODA}/runs"): _korningar(),
                   ("POST", "api.github.com", f"{KODA}/dispatches"): _startande(satt)})
    stort = _paket(200, storlek=600)
    await _korare(natet).starta_kodning(korning=KORNING, arendenummer="F-AC3K", varv=1, bas=BAS, underlag={},
                                        svarspaket=stort)
    [start] = satt
    assert sum(len(k) + len(v) for k, v in start["inputs"].items()) <= STORSTA_INDATA_TECKEN
    skickat = json.loads(start["inputs"]["uppdrag"])["svarspaket"]
    assert 0 < len(skickat["svar"]) < 200
    assert skickat["svar"] == stort["svar"][:len(skickat["svar"])]


#: Linux största sträng i en miljövariabel (MAX_ARG_STRLEN): köraren får uppdraget i UPPDRAG.
LINUX_STRANG_BYTE = 131_072


def test_uppdragets_tak_i_byte_ryms_i_en_miljovariabel_med_god_marginal():
    """Namnet, likhetstecknet och nollbyten räknas också; taket lämnar minst en femtedel fri."""
    from app.ka.korare import UPPDRAGETS_TAK_BYTE

    assert UPPDRAGETS_TAK_BYTE + len(b"UPPDRAG=") + 1 <= LINUX_STRANG_BYTE * 0.8


async def test_ett_paket_med_mycket_aao_kapas_i_byte_och_inte_bara_i_tecken():
    """GitHub räknar tecken, men köraren bär uppdraget i en miljövariabel som räknas i byte. Ett
    paket där nästan allt är åäö (två byte var, tre för €) ryms i tecknen men inte i byten."""
    from app.ka.korare import UPPDRAGETS_TAK_BYTE

    for tecken in ("å", "€"):
        satt: list = []
        natet = Natet({("GET", "api.github.com", f"{KODA}/runs"): _korningar(),
                       ("POST", "api.github.com", f"{KODA}/dispatches"): _startande(satt)})
        stort = _paket(200, storlek=300)
        for svar in stort["svar"]:
            svar["kropp"] = tecken * 300
        await _korare(natet).starta_kodning(korning=KORNING, arendenummer="F-AC3K", varv=1, bas=BAS, underlag={},
                                            svarspaket=stort)
        [start] = satt
        uppdrag = start["inputs"]["uppdrag"]
        assert len(uppdrag.encode("utf-8")) <= UPPDRAGETS_TAK_BYTE, tecken
        assert sum(len(k) + len(v) for k, v in start["inputs"].items()) <= STORSTA_INDATA_TECKEN
        skickat = json.loads(uppdrag)["svarspaket"]
        assert 0 < len(skickat["svar"]) < 200 and skickat["svar"] == stort["svar"][:len(skickat["svar"])]
        # Flest möjliga: ett svar till hade inte rymts i byten.
        med_ett_till = {**json.loads(uppdrag), "svarspaket": {**stort, "svar": stort["svar"][:len(skickat["svar"]) + 1]}}
        assert len(json.dumps(med_ett_till, ensure_ascii=False).encode("utf-8")) > UPPDRAGETS_TAK_BYTE


def test_kapningen_raknar_byte_och_ger_null_nar_inget_ryms_i_byten():
    uppdrag = {"korning": KORNING, "svarspaket": None}
    paket = _paket(50, storlek=100)
    for svar in paket["svar"]:
        svar["kropp"] = "ö" * 100
    hela = json.dumps({**uppdrag, "svarspaket": paket}, ensure_ascii=False)
    assert len(hela.encode("utf-8")) > len(hela)
    text = _med_svarspaket(uppdrag, paket, tak=len(hela), tak_byte=len(hela.encode("utf-8")) - 1)
    assert len(json.loads(text)["svarspaket"]["svar"]) == 49
    assert json.loads(_med_svarspaket(uppdrag, paket, tak=len(hela), tak_byte=len(hela.encode("utf-8"))))[
        "svarspaket"] == paket
    assert json.loads(_med_svarspaket(uppdrag, paket, tak=len(hela), tak_byte=60))["svarspaket"] is None


def test_kapningen_tar_flest_mojliga_svar_och_null_nar_inget_ryms():
    uppdrag = {"korning": KORNING, "svarspaket": None}
    paket = _paket(50, storlek=100)
    hela = len(json.dumps({**uppdrag, "svarspaket": paket}))
    text = _med_svarspaket(uppdrag, paket, tak=hela - 1)
    assert len(json.loads(text)["svarspaket"]["svar"]) == 49
    assert json.loads(_med_svarspaket(uppdrag, paket, tak=hela))["svarspaket"] == paket
    assert json.loads(_med_svarspaket(uppdrag, paket, tak=60))["svarspaket"] is None
