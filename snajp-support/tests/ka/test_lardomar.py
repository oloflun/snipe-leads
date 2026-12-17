"""Protokollet: lärdomen när en människa tar över (planen 2026-12-13, uppgift 6.3).

Varje varv som slutar hos en människa får ett protokoll av sig självt (`ka_lardomar`, migration
225): när varvet når ett av `lardomar.LARDOMSLAGEN` (eskalerad, aterstalld, stoppad, skuggad)
skriver lagringen raden i samma skrivning, vem som än skrev varvet. Protokollet bär agentens
första bedömning (den låsta, uppgift 6.2), agentens lösning om den hann göra en, varför en
människa tog över (en kod), och tre fält som fylls i efteråt: människans väg (uppgift 6.4),
skillnaden på fem punkter och åtgärden.

Inga kundord i protokollet: bara koder, tal, filnamn, kontrollsummor och ärendenummer. En text
med mellanslag kan aldrig stå där.

Påhittade ärenden och minneslagringen. Databasens prov: `tests/db/test_ka_lardomar_db.py`.
"""

from __future__ import annotations

import re
from datetime import datetime, timedelta
from pathlib import Path
from types import SimpleNamespace

import pytest

from app.ka import dirigent as d
from app.ka import lardomar, tillstand
from app.storage.memory import MemoryStorage
from tests.ka.test_dirigent import FALT, NU, Prov, sha
from tests.ka.test_overlamning import rapport

BEDOMNING = {"spar": ["rattning"], "skal": None, "manniska": False, "delas_av": 1, "systemarende": "F-0007",
             "lage": {"las": {"LEADS_AUTOPILOT": "av"}}}
SHA = "a" * 64


@pytest.fixture
def anyio_backend():
    return "asyncio"


async def _varv(s: MemoryStorage, **kw) -> dict:
    a = await s.skapa_plattformsarende(dict(FALT))
    return await s.skapa_ka_varv(a["id"], varv=1, **kw)


async def _protokoll(s: MemoryStorage, arende_id: str) -> list[dict]:
    return await s.list_ka_lardomar(arende_ids=[arende_id])


# -- Vilka lägen ------------------------------------------------------------------------------


def test_lardomslagen_ar_slutlagen_dar_en_manniska_tar_over():
    assert set(lardomar.LARDOMSLAGEN) == {"eskalerad", "aterstalld", "stoppad", "skuggad"}
    assert set(lardomar.LARDOMSLAGEN) <= set(tillstand.SLUTLAGEN)
    # Kunden avslutade, eller ett nytt varv tar vid: där har ingen människa tagit över.
    for lage in ("lost", "utgangen", "nytt_varv", "aterstalls"):
        assert lage not in lardomar.LARDOMSLAGEN


# -- Av sig självt, i lagringen ---------------------------------------------------------------


@pytest.mark.anyio
@pytest.mark.parametrize("lage, eskalering, skal", [
    ("eskalerad", "granskartaket", "granskartaket"),
    ("eskalerad", None, "eskalerad"),
    ("eskalerad", "Inte en kod", "eskalerad"),
    ("aterstalld", "aterstalld", "aterstalld"),
    ("stoppad", None, "stoppad"),
    ("skuggad", None, "skuggad"),
])
async def test_ett_varv_som_slutar_hos_en_manniska_far_ett_protokoll(lage, eskalering, skal):
    s = MemoryStorage()
    v = await _varv(s, bedomning=BEDOMNING)
    falt = {"lage": lage, **({"eskalering": eskalering} if eskalering else {})}
    await s.andra_ka_varv(v["id"], falt=falt)
    [p] = await _protokoll(s, v["arende_id"])
    arende = await s.hamta_plattformsarende(v["arende_id"])
    assert p["varv_id"] == v["id"] and p["arende_id"] == v["arende_id"]
    assert (p["nummer"], p["varv"], p["slutlage"], p["skal"]) == (arende["nummer"], 1, lage, skal)
    assert p["bedomning"] == BEDOMNING and p["losning"] is None and p["bortrensat"] is False
    assert p["manniskans_vag"] is None and p["skillnad"] is None and p["atgard"] is None


@pytest.mark.anyio
@pytest.mark.parametrize("lage", ["underlag", "kodar", "granskas", "hos_kunden", "lost", "utgangen", "nytt_varv"])
async def test_ett_varv_som_inte_slutar_hos_en_manniska_far_inget(lage):
    s = MemoryStorage()
    v = await _varv(s)
    await s.andra_ka_varv(v["id"], falt={"lage": lage})
    assert await _protokoll(s, v["arende_id"]) == []


@pytest.mark.anyio
async def test_ett_varv_som_skapas_stoppat_far_ett_protokoll_och_bara_ett():
    s = MemoryStorage()
    a = await s.skapa_plattformsarende(dict(FALT))
    v = await s.skapa_ka_varv(a["id"], varv=1, lage="stoppad")
    [p] = await _protokoll(s, a["id"])
    assert (p["varv_id"], p["slutlage"], p["skal"]) == (v["id"], "stoppad", "stoppad")
    # Fler skrivningar på varvet ger aldrig ett protokoll till.
    await s.andra_ka_varv(v["id"], falt={"kostnad_ore": 5})
    await s.andra_ka_varv(v["id"], falt={"lage": "stoppad"})
    assert len(await _protokoll(s, a["id"])) == 1


@pytest.mark.anyio
async def test_losningen_bar_bara_koder_och_tal_ur_varvet():
    s = MemoryStorage()
    v = await _varv(s, bedomning=BEDOMNING)
    await s.andra_ka_varv(v["id"], falt={
        "andring_sha256": SHA, "kostnad_ore": 340, "granskarvarv": 2, "forsok": 1,
        "grind_utslag": {"godkand": True, "andring_sha256": SHA, "vyer": ["oversikt", "Inte en vy"], "profil": "gransnitt",
                         "brister": [{"regel": "kundord", "var": "Knappen Spara"}]},
        "granskare_utslag": {"beslut": "nej", "skal": ["bilder_saknas", "fri text"], "vyer": ["oversikt"]},
        "lage": "eskalerad", "eskalering": "granskartaket",
    })
    [p] = await _protokoll(s, v["arende_id"])
    assert p["losning"] == {
        "andring_sha256": SHA, "profil": "gransnitt", "vyer": ["oversikt"], "grind_godkand": True,
        "granskaren": "nej", "granskarens_skal": ["bilder_saknas"], "granskarvarv": 2, "forsok": 1, "kostnad_ore": 340,
    }
    assert lardomar.bara_tillatet(p["losning"]) and lardomar.bara_tillatet(p["bedomning"])


@pytest.mark.anyio
async def test_skuggans_utfall_ar_agentens_losning_i_skugglaget():
    s = MemoryStorage()
    a = await s.skapa_plattformsarende(dict(FALT))
    v = await s.skapa_ka_varv(a["id"], varv=1, lage="skuggad", skugga=True)
    [p] = await _protokoll(s, a["id"])
    assert p["skugga"] is True and p["losning"] is None
    # Skuggans utfall skrivs efter läget (kontrollfrågan, uppgift 6.1): protokollet följer varvet.
    await s.andra_ka_varv(v["id"], falt={"skuggans_utfall": {"utfall": "kontrollfraga"}})
    [p] = await _protokoll(s, a["id"])
    assert p["losning"] == {"granskarvarv": 0, "forsok": 0, "kostnad_ore": 0,
                            "skuggans_utfall": {"utfall": "kontrollfraga"}}


@pytest.mark.anyio
async def test_en_bedomning_med_fri_text_rensas_bort_och_markeras():
    s = MemoryStorage()
    v = await _varv(s, bedomning={"spar": ["rattning"], "skal": "Kunden skrev något"})
    await s.andra_ka_varv(v["id"], falt={"lage": "eskalerad", "eskalering": "spar_oklart", "andring_sha256": SHA})
    [p] = await _protokoll(s, v["arende_id"])
    # Protokollet skrivs ändå: skälet står kvar, agentens del rensas och markeras.
    assert (p["skal"], p["bedomning"], p["losning"], p["bortrensat"]) == ("spar_oklart", None, None, True)


@pytest.mark.anyio
async def test_en_bedomning_med_fri_text_i_en_nyckel_rensas_bort_och_markeras():
    s = MemoryStorage()
    v = await _varv(s, bedomning={"spar": ["rattning"], "lage": {"las": {"Kunden skrev": "av"}}})
    await s.andra_ka_varv(v["id"], falt={"lage": "eskalerad", "eskalering": "spar_oklart"})
    [p] = await _protokoll(s, v["arende_id"])
    assert (p["bedomning"], p["bortrensat"]) == (None, True)
    assert not lardomar.bara_tillatet({"Fri nyckel": "x"}) and not lardomar.bara_tillatet({"a": {"ö": 1}})
    assert lardomar.bara_tillatet({"LEADS_AUTOPILOT": "av", "spar": ["rattning"]})


# -- Människans del ---------------------------------------------------------------------------


@pytest.mark.anyio
async def test_manniskans_vag_skillnaden_och_atgarden_skrivs_efterat():
    s = MemoryStorage()
    v = await _varv(s, bedomning=BEDOMNING)
    await s.andra_ka_varv(v["id"], falt={"lage": "eskalerad", "eskalering": "spar_miljo"})
    [p] = await _protokoll(s, v["arende_id"])
    vag = {"commits": ["0123456789abcdef0123456789abcdef01234567"],
           "filer": ["app/(app)/admin/layout.tsx", "app/epost/signatur/[id]/route.ts"],
           "lastes_forst": ["kundens_lage"], "gjordes": "rattning", "minuter": 25}
    skillnad = {"diagnosen": "annan", "sparet": "samma", "fall_eller_klass": "samma", "kontrollerat": "annan",
                "svaret": "samma"}
    ny = await s.andra_ka_lardom(p["id"], falt={"manniskans_vag": vag, "skillnad": skillnad,
                                                "atgard": "regel_i_skillen"})
    assert (ny["manniskans_vag"], ny["skillnad"], ny["atgard"]) == (vag, skillnad, "regel_i_skillen")
    assert ny["bedomning"] == BEDOMNING and ny["skal"] == "spar_miljo"
    # Agentens del står kvar när varvet skrivs igen, och människans del rörs inte av den.
    await s.andra_ka_varv(v["id"], falt={"kostnad_ore": 9})
    [p] = await _protokoll(s, v["arende_id"])
    assert p["manniskans_vag"] == vag and p["atgard"] == "regel_i_skillen"
    assert await s.andra_ka_lardom("00000000-0000-4000-8000-00000000ffff", falt={"atgard": None}) is None


@pytest.mark.parametrize("falt", [
    {"manniskans_vag": {"gjordes": "rättade knappen"}},           # fri text med mellanslag
    {"manniskans_vag": {"Fritt namn": "x"}},                       # nyckeln är ingen kod
    {"manniskans_vag": ["inte", "ett", "objekt"]},
    {"manniskans_vag": {"a": {"b": {"c": {"d": "x"}}}}},           # för djupt
    {"skillnad": {"diagnosen": "kanske"}},                         # okänt värde
    {"skillnad": {"tonen": "samma"}},                              # okänd punkt
    {"atgard": "skriv en artikel"},
    {"bedomning": {"spar": ["miljo"]}},                            # agentens del skrivs aldrig härifrån
    {"skal": "stoppad"},
])
def test_manniskans_del_tar_bara_koder_tal_och_filnamn(falt):
    with pytest.raises(ValueError):
        lardomar.kontrollera_falt(falt)


def test_atgarderna_och_de_fem_punkterna_ar_underlagets():
    assert lardomar.SKILLNADENS_PUNKTER == ("diagnosen", "sparet", "fall_eller_klass", "kontrollerat", "svaret")
    assert lardomar.ATGARDER == ("regel_i_skillen", "prov_i_facit", "andring_i_produkten", "hjalpartikel",
                                 "andring_i_grinden")
    for tillatet in ("F-0046", "spar_miljo", "app/(app)/admin/layout.tsx", SHA, 12, True, None):
        assert lardomar.bara_tillatet(tillatet), tillatet
    for otillatet in ("Kim Testsson", "ring mig", "a" * 201, "rad\n", ""):
        assert not lardomar.bara_tillatet(otillatet), otillatet


# -- Dirigenten: varje väg till en människa ---------------------------------------------------


async def _sorterad(s: MemoryStorage, kategori: str, *, skugga: bool = False) -> dict:
    from app.ka.pahittade import pahittade

    a = await s.skapa_plattformsarende(dict(FALT))
    await s.spara_granskning(arende_id=a["id"], varv=None, utfall="rapport", skal=None,
                             rapport=rapport(kategori), modell="prov", bild_bred=None, bild_telefon=None,
                             bilder_gallras_at=NU + timedelta(days=30))

    async def avisera(_a, _k):
        return None

    await d.kor(s, pahittade(), settings=SimpleNamespace(ka_pa=True, granskare_pa=True, ka_skugga=skugga),
                nu=NU, avisera=avisera, grind=d.las_grind(), modell=None)
    return a


@pytest.mark.anyio
@pytest.mark.parametrize("skugga", [False, True])
async def test_sorteringen_lamnar_till_en_manniska_och_protokollet_finns(skugga):
    s = MemoryStorage()
    a = await _sorterad(s, "sakerhet", skugga=skugga)
    [v] = await s.list_ka_varv(arende_ids=[a["id"]])
    [p] = await _protokoll(s, a["id"])
    assert v["lage"] == "eskalerad" and p["skal"] == "spar_sakerhet" == v["eskalering"]
    assert p["skugga"] is skugga and p["bedomning"] == v["bedomning"] and "sakerhet" in p["bedomning"]["spar"]
    # Ett ärende som går till den kodande agenten har inget protokoll än.
    b = await _sorterad(s, "granssnitt")
    assert await _protokoll(s, b["id"]) == []


@pytest.mark.anyio
async def test_granskartaket_ger_ett_protokoll_med_agentens_losning():
    p = Prov()
    a = await p.s.skapa_plattformsarende(FALT)
    await p.kor()
    await p.kor()
    p.koda_klart(a["nummer"], (await p.varv(a["id"]))[-1])
    for _ in range(2):
        await p.kor()  # ändringen klar -> grind
        await p.kor()  # grinden -> granskas
        v = (await p.varv(a["id"]))[-1]
        p.granska(v, bilder=(), vyer=())
        await p.kor()  # nej -> kodar, sedan eskalerad
        v = (await p.varv(a["id"]))[-1]
        if v["lage"] == "kodar":
            p.koda_klart(a["nummer"], v)
    assert (v["lage"], v["eskalering"]) == ("eskalerad", "granskartaket")
    [prot] = await p.s.list_ka_lardomar(arende_ids=[a["id"]])
    assert prot["skal"] == "granskartaket" and prot["nummer"] == a["nummer"]
    assert prot["losning"]["andring_sha256"] == sha("v1") and prot["losning"]["granskarvarv"] == 2
    assert prot["losning"]["granskaren"] == "ja" and prot["losning"]["granskarens_skal"] == ["bilder_saknas"]
    assert lardomar.bara_tillatet(prot["losning"])


@pytest.mark.anyio
async def test_tidsgransen_och_stoppet_ger_var_sitt_protokoll():
    p = Prov()
    a = await p.s.skapa_plattformsarende(FALT)
    await p.kor()
    await p.kor()
    v = (await p.varv(a["id"]))[-1]
    assert v["lage"] == "kodar"
    await p.kor(nu=datetime.fromisoformat(v["updated_at"]) + timedelta(minutes=91))
    [prot] = await p.s.list_ka_lardomar(arende_ids=[a["id"]])
    assert (prot["varv_id"], prot["skal"]) == (v["id"], "tidsgransen")
    # Stoppet efter eskaleringen är ett nytt varv, och ett eget protokoll.
    await d.stoppa(p.s, a["id"], av="plattformsadmin")
    protokollen = await p.s.list_ka_lardomar(arende_ids=[a["id"]])
    assert [(x["varv"], x["skal"]) for x in protokollen] == [(1, "tidsgransen"), (2, "stoppad")]
    # Ett ärende som stoppas innan dirigenten tagit det.
    b = await p.s.skapa_plattformsarende(FALT)
    await d.stoppa(p.s, b["id"], av="plattformsadmin")
    assert [x["skal"] for x in await p.s.list_ka_lardomar(arende_ids=[b["id"]])] == ["stoppad"]


@pytest.mark.anyio
async def test_hela_vagen_till_kunden_ger_inget_protokoll():
    from tests.ka.test_dirigent import _ett_varv_till_kunden

    p = Prov()
    a = await p.s.skapa_plattformsarende(FALT)
    await _ett_varv_till_kunden(p, a)
    assert (await p.varv(a["id"]))[-1]["lage"] == "hos_kunden"
    assert await p.s.list_ka_lardomar(arende_ids=[a["id"]]) == []


@pytest.mark.anyio
async def test_listan_tar_aldrig_kundens_ord_och_filtrerar_pa_tid():
    s = MemoryStorage()
    v = await _varv(s, bedomning=BEDOMNING)
    await s.andra_ka_varv(v["id"], falt={"lage": "stoppad"})
    alla = await s.list_ka_lardomar()
    assert len(alla) == 1 and await s.list_ka_lardomar(sedan=NU + timedelta(days=3650)) == []
    text = repr(alla)
    for ord_ in (FALT["gjorde"], FALT["hande"], FALT["vantade"], FALT["rapportor_namn"]):
        assert ord_ not in text


# -- Migrationen ------------------------------------------------------------------------------


def _migration() -> str:
    mappen = Path(__file__).resolve().parents[3] / "db" / "migrations"
    [fil] = list(mappen.glob("*_225_ka_lardomar.sql"))
    return fil.read_text(encoding="utf-8")


def test_migration_225_ar_additiv_och_idempotent_med_radskydd():
    lagt = _migration().lower()
    assert "create table if not exists public.ka_lardomar" in lagt
    assert "references public.plattformsarenden(id) on delete cascade" in lagt
    assert "references public.ka_varv(id) on delete cascade" in lagt
    assert "enable row level security" in lagt
    assert "nullif(current_setting('app.tenant_id', true), '') is null" in lagt
    assert "revoke all on table public.ka_lardomar from snajp_web" in lagt
    assert "revoke delete, truncate on table public.ka_lardomar from snajp_app" in lagt
    assert re.findall(r"create trigger (\w+)", lagt) == ["ka_lardom_av_varvet"]
    assert lagt.find("drop trigger if exists ka_lardom_av_varvet") < lagt.find("create trigger")
    for lage in lardomar.LARDOMSLAGEN:
        assert f"'{lage}'" in lagt
    for atgard in lardomar.ATGARDER:
        assert f"'{atgard}'" in lagt
    for farligt in ("drop column", "drop table", "delete from", "truncate public", "alter column"):
        assert farligt not in lagt, farligt
    mappen = Path(__file__).resolve().parents[3] / "db" / "migrations"
    assert len(list(mappen.glob("*_225_ka_lardomar.sql"))) == 1
