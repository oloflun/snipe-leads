"""Sorteringen i dirigenten (`dirigent._ta`, planen 2026-12-13 uppgift 2.4).

Med `GRANSKARE_PA` på avgör sorteringen om ett nytt ärende når den kodande agenten. Ett
miljöärende, ett fel som rör säkerhet och ett oklart ärende går till en människa och
startar aldrig en kodning. Med brytaren av tas ärendet som förut.

Påhittade motparter och minneslagringen: inget talar med GitHub, Claude eller en modell.
"""

from __future__ import annotations

import json
from datetime import datetime, timedelta, timezone
from types import SimpleNamespace

import pytest

from app.ka import dirigent as d
from app.ka.pahittade import pahittade
from app.storage.memory import MemoryStorage

from .test_spar import rapport

#: Minneslagringen stämplar raderna med klockan: rundorna körs vid samma tid, så att
#: lägenas tidsgränser inte passeras och dygnets tak räknas på samma dag.
NU = datetime.now(timezone.utc)
PA = SimpleNamespace(ka_pa=True, granskare_pa=True)
UTAN_GRANSKARE = SimpleNamespace(ka_pa=True, granskare_pa=False)

FALT = {
    "rapportor_user_id": "00000000-0000-4000-8000-000000000002", "rapportor_namn": "Test Person",
    "kund_workspace_id": "00000000-0000-4000-8000-0000000000bb", "kund_tenant_slug": "provbolag-ab",
    "vy": "egen", "roll": "owner", "sida": "/dashboard/leads/kampanjer",
    "gjorde": "Tryckte på Spara.", "hande": "Knappen blev grå.", "vantade": "Att det sparas.",
}


async def modell(_):
    return json.dumps({"steg": "1. Öppna Leads › Kampanjer. 2. Tryck Spara.", "vantat": "Att det sparas.",
                       "faktiskt": "Knappen blir grå.", "kategori": "granssnitt"})


@pytest.fixture
def anyio_backend():
    return "asyncio"


class Prov:
    def __init__(self):
        self.s = MemoryStorage()
        self.m = pahittade()
        self.aviseringar: list[tuple[str, str]] = []

    async def avisera(self, arende, kod):
        self.aviseringar.append((arende["nummer"], kod))

    async def kor(self, settings=PA, nu=NU):
        return await d.kor(self.s, self.m, settings=settings, nu=nu, avisera=self.avisera, grind=d.las_grind(),
                           modell=modell)

    async def arende(self, rad=None, lage=None) -> dict:
        a = await self.s.skapa_plattformsarende({**FALT, **({"lage": lage} if lage else {})})
        if rad is not None:
            await self.s.spara_granskning(
                arende_id=a["id"], varv=None, utfall="rapport", skal=None, rapport=rad, modell="prov",
                bild_bred=None, bild_telefon=None, bilder_gallras_at=NU + timedelta(days=30))
        return a

    async def varv(self, arende_id):
        return await self.s.list_ka_varv(arende_ids=[arende_id])

    def kodningar(self):
        return [k for namn, k in self.m.claude.anrop if namn == "starta_kodning"]


async def _tva_rundor(p: Prov, settings=PA):
    await p.kor(settings=settings)
    await p.kor(settings=settings)


@pytest.mark.anyio
async def test_ett_miljoarende_nar_aldrig_den_kodande_agenten():
    p = Prov()
    a = await p.arende(rapport("miljo"), lage={"las": {"LEADS_AUTOPILOT": "av"}})
    await _tva_rundor(p)
    [v] = await p.varv(a["id"])
    assert v["lage"] == "eskalerad" and v["eskalering"] == "spar_miljo"
    assert p.kodningar() == [] and p.m.claude.anrop == []
    assert p.aviseringar == [(a["nummer"], "spar_miljo")]
    arende = await p.s.hamta_plattformsarende(a["id"])
    assert arende["status"] == "undersoks"
    # Händelsen är intern och bär bara koden.
    sista = arende["handelser"][-1]
    assert sista["synlig_for_kund"] is False and "spar_miljo" in sista["meddelande"]


@pytest.mark.anyio
@pytest.mark.parametrize("rad", [
    rapport("granssnitt", ror=["sakerhet"]),
    rapport("granssnitt", ror=["behorighet"]),
    rapport("sakerhet"),
    rapport("annan_kund"),
])
async def test_ett_fel_som_ror_sakerhet_nar_aldrig_den_kodande_agenten(rad):
    p = Prov()
    a = await p.arende(rad)
    await _tva_rundor(p)
    [v] = await p.varv(a["id"])
    assert v["lage"] == "eskalerad" and v["eskalering"] == "spar_sakerhet"
    assert p.kodningar() == []


@pytest.mark.anyio
async def test_ett_oklart_arende_gar_till_en_manniska():
    p = Prov()
    a = await p.arende(rapport("oklart"))
    await _tva_rundor(p)
    [v] = await p.varv(a["id"])
    assert v["lage"] == "eskalerad" and v["eskalering"] == "spar_oklart"
    assert p.kodningar() == []


@pytest.mark.anyio
async def test_en_overlamning_fran_granskaren_gar_till_en_manniska():
    p = Prov()
    a = await p.arende()
    await p.s.spara_granskning(
        arende_id=a["id"], varv=None, utfall="overlamning", skal="fel_form", rapport={"arende": a["nummer"]},
        modell=None, bild_bred=None, bild_telefon=None, bilder_gallras_at=NU + timedelta(days=30))
    await _tva_rundor(p)
    [v] = await p.varv(a["id"])
    assert v["eskalering"] == "spar_oklart" and p.kodningar() == []


@pytest.mark.anyio
async def test_backend_gar_till_en_manniska_tills_uppgift_5_1():
    p = Prov()
    a = await p.arende(rapport("backend"))
    await _tva_rundor(p)
    [v] = await p.varv(a["id"])
    assert v["eskalering"] == "kraver_backenden" and p.kodningar() == []


@pytest.mark.anyio
async def test_ett_svar_nar_aldrig_den_kodande_agenten():
    p = Prov()
    a = await p.arende(rapport("sakerhet", "fraga"))
    await _tva_rundor(p)
    [v] = await p.varv(a["id"])
    assert v["eskalering"] == "spar_svar" and p.kodningar() == []


@pytest.mark.anyio
async def test_en_rattning_i_granssnittet_tas_som_forut():
    p = Prov()
    a = await p.arende(rapport("granssnitt"))
    await _tva_rundor(p)
    [v] = await p.varv(a["id"])
    assert v["lage"] == "kodar" and v["eskalering"] is None
    assert len(p.kodningar()) == 1


@pytest.mark.anyio
async def test_utan_fangst_blir_granskningen_en_overlamning_och_dirigenten_vantar_inte():
    """K3: förut väntade dirigenten för evigt på en granskning som ingen skapade. Utan fångst
    (GRANSKARE_URL saknas) sparar dirigenten själv en överlämning, och en människa tar ärendet."""
    p = Prov()
    a = await p.arende()
    await p.kor()
    [g] = await p.s.list_granskningar(a["id"])
    assert g["utfall"] == "overlamning" and g["skal"] == "fangsten_foll"
    [v] = await p.varv(a["id"])
    assert v["lage"] == "eskalerad" and v["eskalering"] == "spar_oklart" and p.kodningar() == []


@pytest.mark.anyio
async def test_brytaren_av_tar_arendet_som_forut_aven_med_en_rapport():
    from app.config import Settings

    assert Settings().granskare_pa is False
    p = Prov()
    a = await p.arende(rapport("miljo"), lage={"las": {"LEADS_AUTOPILOT": "av"}})
    await _tva_rundor(p, settings=UTAN_GRANSKARE)
    [v] = await p.varv(a["id"])
    assert v["lage"] == "kodar" and len(p.kodningar()) == 1


@pytest.mark.anyio
async def test_kontrollfragan_satter_behover_mer_en_gang():
    fraga = "Var såg du texten: i mejlet du fick, i utkastet eller i ett testmejl?"
    p = Prov()
    a = await p.arende(rapport("granssnitt", stammer_med_kunden="nej", kontrollfraga=fraga))
    await p.kor()
    arende = await p.s.hamta_plattformsarende(a["id"])
    assert arende["status"] == "behover_mer"
    sista = arende["handelser"][-1]
    assert sista["meddelande"] == fraga and sista["synlig_for_kund"] is True
    assert await p.varv(a["id"]) == [] and p.kodningar() == []
    # Ärendet väntar på kunden: dirigenten frågar inte igen.
    await p.kor()
    assert len([h for h in (await p.s.hamta_plattformsarende(a["id"]))["handelser"]
                if h.get("status") == "behover_mer"]) == 1


@pytest.mark.anyio
async def test_kontrollfragan_stalls_inte_igen_nar_arendet_ar_tillbaka_i_mottagen():
    """Flyttar en admin ärendet tillbaka till mottagen efter frågan, frågar dirigenten inte
    igen: en rättning i gränssnittet tas då som förut."""
    fraga = "Var såg du texten: i mejlet du fick, i utkastet eller i ett testmejl?"
    p = Prov()
    a = await p.arende(rapport("granssnitt", stammer_med_kunden="nej", kontrollfraga=fraga))
    await p.kor()
    assert (await p.s.hamta_plattformsarende(a["id"]))["status"] == "behover_mer"
    await p.s.andra_plattformsarende(
        a["id"], status="mottagen",
        handelse={"typ": "status", "meddelande": None, "synlig_for_kund": False, "aktor": "admin"})
    await _tva_rundor(p)
    arende = await p.s.hamta_plattformsarende(a["id"])
    assert len([h for h in arende["handelser"] if h.get("status") == "behover_mer"]) == 1
    [v] = await p.varv(a["id"])
    assert v["lage"] == "kodar" and len(p.kodningar()) == 1


@pytest.mark.anyio
async def test_en_kontrollfraga_stoppar_inte_ett_arende_som_gar_till_en_manniska():
    p = Prov()
    a = await p.arende(rapport("miljo", stammer_med_kunden="nej", kontrollfraga="Vilken sida står du på?"))
    await p.kor()
    [v] = await p.varv(a["id"])
    assert v["eskalering"] == "spar_miljo"
    assert (await p.s.hamta_plattformsarende(a["id"]))["status"] == "undersoks"


@pytest.mark.anyio
async def test_ett_arende_till_en_manniska_raknas_inte_mot_kundens_tak():
    p = Prov()
    for _ in range(d.TAK_PER_KUND_DYGN):
        await p.arende(rapport("miljo"))
    await p.kor()
    # Nästa runda räknar dygnets varv igen: de som gick till en människa räknas inte.
    rattning = await p.arende(rapport("granssnitt"))
    await p.kor()
    assert len(await p.varv(rattning["id"])) == 1
