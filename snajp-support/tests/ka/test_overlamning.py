"""Överlämningskortet (planen 2026-12-13, uppgift 2.9, `app/ka/overlamning.py`).

Det en människa får när ärendet lämnas över: frågan först när ärendet kräver ett ja,
granskarens rapport, agentens bedömning, vad som provats, de tre lägena och nästa steg.
Kundens ord står aldrig på kortet: de står bara där panelen redan visar dem. Kortet
räknas ur det som är sparat, så det står kvar efter en omladdning. Brytaren är
`GRANSKARE_PA`, av som standard: av ger inget kort.

Påhittade ärenden och minneslagringen. Alla namn är påhittade.
"""

from __future__ import annotations

from datetime import datetime, timedelta, timezone
from types import SimpleNamespace

import pytest

from app.granskare import spar
from app.ka import overlamning as o
from app.ka import tillstand
from app.storage.memory import MemoryStorage

NU = datetime.now(timezone.utc)
PA = SimpleNamespace(granskare_pa=True)
AV = SimpleNamespace(granskare_pa=False)

#: Kundens ord i ärendet och i rapporten. Inget av dem får stå på kortet.
KUNDORD = ("Tryckte på Spara hos Provbolaget", "Knappen blev grå för Anna", "Att det sparas till Bertil",
           "Kunden säger att Ceasar inte syns", "Ser du knappen, Doris?")

FALT = {
    "rapportor_user_id": "00000000-0000-4000-8000-000000000002", "rapportor_namn": "Test Person",
    "kund_workspace_id": "00000000-0000-4000-8000-0000000000bb", "kund_tenant_slug": "provbolag-ab",
    "vy": "egen", "roll": "owner", "sida": "/dashboard/leads/kampanjer",
    "gjorde": KUNDORD[0], "hande": KUNDORD[1], "vantade": KUNDORD[2],
}


def rapport(kategori: str = "granssnitt", **ovrigt) -> dict:
    """En rapport i 2.3:s form, med kundens ord i de två fälten som bär dem."""
    return {
        "arende": "F-0001", "sida": "/dashboard/leads/kampanjer", "adress": "/dashboard/leads/kampanjer",
        "status": {"bred": 200, "telefon": 200}, "bilder": ["bred", "telefon"], "konsolfel": 1, "sidfel": 0,
        "svarsfel": [], "nekade": 0, "styrforsok_i_fangsten": False,
        "kategori": kategori, "slag": "fel", "kunden_sager": KUNDORD[3],
        "granskaren_sag": "Knappen Spara är grå på båda bilderna.", "stammer_med_kunden": "ja",
        "kontrollfraga": KUNDORD[4], "besked_utan_nasta_steg": False, "ror": [], "visshet": "hog",
        **ovrigt,
    }


def varv(lage: str, nummer: int = 1, **falt) -> dict:
    return {"id": f"v{nummer}", "varv": nummer, "slag": "rattning", "lage": lage, "granskarvarv": 0,
            "grind_utslag": None, "granskare_utslag": None, "bilder": [], "forsok": 0, "kodkorning": None,
            "eskalering": None, "bedomning": None, "created_at": NU, "updated_at": NU, **falt}


def granskning(rad: dict | None = None, *, utfall: str = "rapport", skal: str | None = None) -> dict:
    return {"id": "g1", "varv": None, "utfall": utfall, "skal": skal, "rapport": rad or rapport(),
            "modell": "prov", "har_bilder": True, "created_at": NU}


def arende(**ovrigt) -> dict:
    return {"id": "a1", "nummer": "F-0001", "status": "undersoks", "kalla": "kund", "handelser": [], **FALT,
            **ovrigt}


# -- Varje skäl har ett nästa steg ---------------------------------------------


def test_varje_skal_till_overlamning_har_ett_nasta_steg():
    assert set(o.NASTA_STEG) == set(tillstand.ESKALERINGSSKAL)
    assert set(o.NASTA_STEG.values()) <= set(o.STEG)
    # Och varje steg används: ett steg utan skäl är ett steg ingen ser.
    assert set(o.NASTA_STEG.values()) == set(o.STEG)


@pytest.mark.parametrize("skal", tillstand.ESKALERINGSSKAL)
def test_varje_skal_ger_ett_kort_med_sitt_steg(skal):
    kort = o.kort(arende(), [varv("eskalerad", eskalering=skal)], [granskning()], settings=PA)
    assert kort is not None and kort["skal"] == skal and kort["steg"] == o.NASTA_STEG[skal]


def test_fragan_star_bara_nar_arendet_kraver_ett_ja():
    # Miljö, data och beslut i produktion kräver ditt ja (planens tabell, steg 5, och uppgift 2.4).
    assert set(o.KRAVER_JA) == {"spar_miljo", "spar_data", "spar_beslut"}
    assert set(o.KRAVER_JA.values()) == set(o.FRAGOR)
    for skal in tillstand.ESKALERINGSSKAL:
        kort = o.kort(arende(), [varv("eskalerad", eskalering=skal)], [], settings=PA)
        assert kort["fraga"] == o.KRAVER_JA.get(skal), skal


# -- Kundens ord och brytaren ----------------------------------------------------


def test_kortet_bar_aldrig_kundens_ord():
    bedomning = o.bedomning(spar.sortera(rapport("miljo"), {"las": {"LEADS_AUTOPILOT": "av"}}),
                            {"las": {"LEADS_AUTOPILOT": "av"}, "ko_sparrar": ["policylank"], "konto": "kund"})
    kort = o.kort(arende(), [varv("eskalerad", eskalering="spar_miljo", bedomning=bedomning)], [granskning()],
                  settings=PA)
    text = str(kort)
    for ord_ in KUNDORD:
        assert ord_ not in text
    assert "kunden_sager" not in kort["rapport"] and "kontrollfraga" not in kort["rapport"]
    # Granskarens egen bild följer med: den är rapporten.
    assert kort["rapport"]["granskaren_sag"] == "Knappen Spara är grå på båda bilderna."


def test_brytaren_av_ger_inget_kort():
    assert o.kort(arende(), [varv("eskalerad", eskalering="spar_miljo")], [granskning()], settings=AV) is None


@pytest.mark.parametrize("lage", ["kodar", "granskas", "hos_kunden", "lost", "stoppad", "utgangen"])
def test_bara_ett_overlamnat_arende_har_ett_kort(lage):
    assert o.kort(arende(), [varv(lage)], [granskning()], settings=PA) is None
    assert o.kort(arende(), [], [granskning()], settings=PA) is None


def test_en_aterstallning_som_slagits_ihop_ar_en_overlamning():
    varven = [varv("aterstalls", 1), {**varv("aterstalld", 2, eskalering="aterstalld"), "slag": "aterstallning"}]
    kort = o.kort(arende(), varven, [], settings=PA)
    assert kort["skal"] == "aterstalld" and kort["steg"] == "las_kundens_svar"
    # Ändringen var ute i development men är återställd: den ligger inte där längre.
    assert kort["lagen"]["byggt_i_development"] is False


def test_ett_okant_skal_ger_ingen_gissning():
    kort = o.kort(arende(), [varv("eskalerad", eskalering="nagot_nytt")], [], settings=PA)
    assert kort["skal"] == "nagot_nytt" and kort["steg"] == "valj_spar" and kort["fraga"] is None


# -- Rapporten, bedömningen och vad som provats ------------------------------------


def test_rapporten_ur_den_senaste_granskningen_och_overlamningens_skal():
    aldre = {**granskning(rapport("backend")), "id": "g0", "created_at": NU - timedelta(hours=1)}
    kort = o.kort(arende(), [varv("eskalerad", eskalering="spar_oklart")], [granskning(), aldre], settings=PA)
    assert kort["rapport"]["kategori"] == "granssnitt" and kort["rapport"]["utfall"] == "rapport"
    over = granskning({"arende": "F-0001", "bilder": []}, utfall="overlamning", skal="fel_form")
    kort = o.kort(arende(), [varv("eskalerad", eskalering="spar_oklart")], [over], settings=PA)
    assert kort["rapport"]["utfall"] == "overlamning" and kort["rapport"]["skal"] == "fel_form"
    assert kort["rapport"]["kategori"] is None and kort["rapport"]["granskaren_sag"] is None


def test_utan_granskning_star_rapporten_tom_och_en_som_inte_gick_att_lasa_sags():
    kort = o.kort(arende(), [varv("eskalerad", eskalering="kodningen_foll")], [], settings=PA)
    assert kort["rapport"] is None and kort["rapport_kunde_inte_lasas"] is False
    kort = o.kort(arende(), [varv("eskalerad", eskalering="kodningen_foll")], None, settings=PA)
    assert kort["rapport"] is None and kort["rapport_kunde_inte_lasas"] is True


def test_bedomningen_bar_bara_koder_och_tal():
    lage = {
        "las": {"LEADS_AUTOPILOT": "av", "Fritt namn med mellanslag": "av"},
        "inloggning": {"google": "inte_mojlig"}, "ko_sparrar": ["policylank", "Anna Andersson"],
        "konto": "provkund", "utskick_star": True, "tjanst_kraschad": "ja", "delas_av": 2,
        "kunde_inte_lasas": ["tidigare"], "policylank": "saknas", "avsandare": [{"slag": "x"}],
    }
    s = spar.sortera(rapport("miljo"), lage)
    b = o.bedomning(s, lage, systemarende="F-0099")
    assert b["skal"] == "spar_miljo" and "miljo" in b["spar"] and b["manniska"] is True
    assert b["lage"]["las"] == {"LEADS_AUTOPILOT": "av"}
    assert b["lage"]["ko_sparrar"] == ["policylank"]
    assert b["lage"]["utskick_star"] is True and "tjanst_kraschad" not in b["lage"]
    assert b["lage"]["konto"] == "provkund" and b["delas_av"] == 2 and b["systemarende"] == "F-0099"
    assert "avsandare" not in b["lage"] and "Anna" not in str(b)
    assert o.bedomning(s, lage, systemarende="inte ett nummer")["systemarende"] is None


def test_vad_som_provats_raknas_ur_varven():
    varven = [
        varv("nytt_varv", 1, kodkorning="k1", forsok=1, grind_utslag={"godkand": True, "brister": []},
             granskare_utslag={"beslut": "ja", "skal": []}, bilder=["a", "b"]),
        varv("eskalerad", 2, kodkorning="k2", granskarvarv=2, eskalering="granskartaket",
             grind_utslag={"godkand": True, "brister": []},
             granskare_utslag={"beslut": "nej", "skal": ["fel_lage", "Fri text från någon"]}, bilder=["c"]),
    ]
    kort = o.kort(arende(), varven, [granskning()], settings=PA)
    assert kort["provat"] == {
        "varv": 2, "kodningar": 3, "grind": "godkand", "granskare": "nej", "granskarens_skal": ["fel_lage"],
        "granskarvarv": 2, "bilder": 3, "hos_kunden": 1, "granskning": "rapport",
    }
    assert kort["varv"] == 2


def test_kundtaket_raknar_varvet_som_eskalerades_hos_kunden():
    # Kundtaket nås från hos_kunden i det tredje varvet: alla tre har varit hos kunden.
    varven = [varv("nytt_varv", 1), varv("nytt_varv", 2), varv("eskalerad", 3, eskalering="kundtaket")]
    kort = o.kort(arende(), varven, [], settings=PA)
    assert kort["provat"]["hos_kunden"] == tillstand.KUNDTAK == 3
    # Ett varv som eskalerades före kunden räknas inte.
    kort = o.kort(arende(), [varv("nytt_varv", 1), varv("eskalerad", 2, eskalering="granskartaket")], [], settings=PA)
    assert kort["provat"]["hos_kunden"] == 1


def test_ett_arende_som_sorterats_till_en_manniska_har_inte_provats_av_agenten():
    kort = o.kort(arende(), [varv("eskalerad", eskalering="spar_data")], [], settings=PA)
    assert kort["provat"] == {"varv": 1, "kodningar": 0, "grind": None, "granskare": None, "granskarens_skal": [],
                              "granskarvarv": 0, "bilder": 0, "hos_kunden": 0, "granskning": None}


# -- De tre lägena -------------------------------------------------------------------


def test_de_tre_lagena():
    ett = o.kort(arende(), [varv("eskalerad", eskalering="kodningen_foll")], [], settings=PA)
    assert ett["lagen"] == {"byggt_i_development": False, "slappt_i_main": False, "sett_i_kundens_vy": False}
    varven = [varv("nytt_varv", 1), varv("eskalerad", 2, eskalering="kundtaket")]
    tva = o.kort(arende(), varven, [], settings=PA)
    assert tva["lagen"]["byggt_i_development"] is True and tva["lagen"]["slappt_i_main"] is False
    ute = o.kort(arende(handelser=[{"status": "i_main", "typ": "status"}]), varven, [], settings=PA)
    assert ute["lagen"]["slappt_i_main"] is True
    # Sett i kundens vy sätts först av slutkontrollen (uppgift 8.1b), aldrig av att något släppts.
    assert ute["lagen"]["sett_i_kundens_vy"] is False


# -- Regler och spärrar ------------------------------------------------------------------


def test_varje_sparr_med_ett_krav_har_en_bedomning_av_om_kravet_behovs():
    from app.leads.beredskap import SPARR_KRAV

    assert set(o.REGLER) == {p.krav for p in SPARR_KRAV}
    assert set(o.REGLER.values()) <= set(o.GRUNDER)


def test_kortet_bar_regeln_bara_nar_arendet_galler_en_sparr():
    lage = {"ko_sparrar": ["policylank", "mejlval", "okand"]}
    b = o.bedomning(spar.sortera(rapport("kundens_atgard"), lage), lage)
    kort = o.kort(arende(), [varv("eskalerad", eskalering="spar_svar", bedomning=b)], [], settings=PA)
    assert kort["regler"] == [{"krav": "policylank", "grund": "lag_och_snajps_val"},
                              {"krav": "mejlval", "grund": "snajps_val"}]
    utan = o.kort(arende(), [varv("eskalerad", eskalering="kodningen_foll")], [], settings=PA)
    assert utan["regler"] == []


def test_samma_lage_pekar_pa_systemarendet():
    lage = {"las": {"LEADS_AUTOPILOT": "av"}, "delas_av": 2}
    b = o.bedomning(spar.sortera(rapport("granssnitt"), lage), lage, systemarende="F-0099")
    kort = o.kort(arende(), [varv("eskalerad", eskalering="samma_lage", bedomning=b)], [], settings=PA)
    assert kort["steg"] == "systemarendet" and kort["systemarende"] == "F-0099"


# -- I dirigenten och i adminens API ----------------------------------------------------


@pytest.fixture
def anyio_backend():
    return "asyncio"


@pytest.mark.anyio
async def test_dirigenten_sparar_bedomningen_nar_sorteringen_lamnar_over():
    from app.ka import dirigent as d
    from app.ka.pahittade import pahittade

    s = MemoryStorage()
    a = await s.skapa_plattformsarende({**FALT, "lage": {"las": {"LEADS_AUTOPILOT": "av"}}})
    await s.spara_granskning(arende_id=a["id"], varv=None, utfall="rapport", skal=None, rapport=rapport("miljo"),
                             modell="prov", bild_bred=None, bild_telefon=None,
                             bilder_gallras_at=NU + timedelta(days=30))

    async def avisera(_a, _k):
        return None

    for _ in range(2):
        await d.kor(s, pahittade(), settings=SimpleNamespace(ka_pa=True, granskare_pa=True), nu=NU,
                    avisera=avisera, grind=d.las_grind(), modell=None)
    [v] = await s.list_ka_varv(arende_ids=[a["id"]])
    assert v["eskalering"] == "spar_miljo"
    assert v["bedomning"]["skal"] == "spar_miljo" and "miljo" in v["bedomning"]["spar"]
    assert v["bedomning"]["lage"]["las"] == {"LEADS_AUTOPILOT": "av"}
    kort = o.kort(await s.hamta_plattformsarende(a["id"]), [v], await s.list_granskningar(a["id"]), settings=PA)
    assert kort["fraga"] == "fraga_miljo" and kort["steg"] == "miljon"


@pytest.mark.anyio
async def test_kortet_star_kvar_efter_en_omladdning_och_bara_med_brytaren_pa(monkeypatch):
    from app.api import plattformsarenden
    from app.main import app
    from tests.api.test_plattformsarenden import ANNA, MASTER, _klient, hjalpnyckel
    from tests.api.test_plattformsarenden import rapport as felrapport

    async def falsk(**kw):
        return True

    monkeypatch.setattr(plattformsarenden, "skicka_felrapport", falsk)
    pa = {"varde": True}
    monkeypatch.setattr(o, "granskare_pa", lambda settings=None: pa["varde"])
    async with app.router.lifespan_context(app):
        async with _klient() as c:
            hjalp = await hjalpnyckel(c)
            skapad = (await c.post("/api/plattformsarenden", headers=hjalp, json=felrapport())).json()
            storage = app.state.storage
            await storage.spara_granskning(
                arende_id=skapad["id"], varv=None, utfall="rapport", skal=None, rapport=rapport("beslut"),
                modell="prov", bild_bred=None, bild_telefon=None, bilder_gallras_at=NU + timedelta(days=30))
            v = await storage.skapa_ka_varv(skapad["id"], varv=1)
            b = o.bedomning(spar.sortera(rapport("beslut"), {}), {})
            await storage.andra_ka_varv(v["id"], falt={"lage": "eskalerad", "eskalering": "spar_beslut",
                                                        "bedomning": b})

            def kortet(svar):
                return next(x for x in svar.json()["arenden"] if x["id"] == skapad["id"])["overlamning"]

            forsta = kortet(await c.get("/api/admin/plattformsarenden", headers=MASTER))
            andra = kortet(await c.get("/api/admin/plattformsarenden", headers=MASTER))
            assert forsta == andra and forsta["fraga"] == "fraga_beslut" and forsta["steg"] == "beslut"
            assert forsta["rapport"]["kategori"] == "beslut"
            # Svaret på ett lägesbyte bär samma kort.
            bytt = await c.post(f"/api/admin/plattformsarenden/{skapad['id']}/status", headers=MASTER,
                                json={"status": "undersoks"})
            assert bytt.status_code == 200, bytt.text
            assert bytt.json()["overlamning"]["steg"] == "beslut"
            # Kunden ser aldrig kortet.
            kund = (await c.get(f"/api/plattformsarenden?rapportor={ANNA}", headers=hjalp)).text
            assert "overlamning" not in kund and "fraga_beslut" not in kund

            pa["varde"] = False
            assert kortet(await c.get("/api/admin/plattformsarenden", headers=MASTER)) is None



def test_migration_215_lagger_till_bedomningen_additivt_och_postgres_laser_den():
    """Migrationen är additiv och idempotent, och Postgres läser och skriver samma fält som minnet."""
    import re
    from pathlib import Path

    from app.storage.base import KA_VARV_FALT, KA_VARV_JSONB
    from app.storage.postgres import PostgresStorage

    sql = next((Path(__file__).resolve().parents[3] / "db" / "migrations").glob("*_215_ka_varv_bedomning.sql")).read_text(encoding="utf-8")
    assert "add column if not exists bedomning jsonb" in sql
    assert "bedomning" in KA_VARV_FALT and "bedomning" in KA_VARV_JSONB
    assert "bedomning" in PostgresStorage._KA_VARV_KOLUMNER
    for namn in re.findall(r"add constraint (\w+)", sql):
        assert sql.find(f"drop constraint if exists {namn};") < sql.find(f"add constraint {namn}"), namn
    assert "create table" not in sql.lower() and "drop column" not in sql.lower()
