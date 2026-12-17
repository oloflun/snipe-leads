"""Veckorapporten (planen 2026-12-13, uppgift 6.6).

Andel lösta utan människa per spår, tid, varv, kostnad och skälen till överlämning, plus
räknaren från 5.4 och kedjans facit från 6.5. Provet i planens rad: rapporten bär inga kundord.
Den bär bara koder, tal, datum och ärendenummer, och `veckorapport.kontrollera` nekar allt annat.

Påhittade varv och minneslagringen. Databasens prov: `tests/db/test_ka_veckorapport_db.py`.
"""

from __future__ import annotations

import importlib.util
import json
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path

import pytest

from app.ka import veckorapport as vr
from app.storage.memory import MemoryStorage

ROT = Path(__file__).resolve().parents[3]
SKRIPT = ROT / "scripts" / "ka_veckorapport.py"

#: Veckan 2026-W49 i svensk tid: måndag 30 november till måndag 7 december.
SEDAN = datetime(2026, 11, 29, 23, 0, tzinfo=timezone.utc)
TILL = datetime(2026, 12, 6, 23, 0, tzinfo=timezone.utc)
MITT = datetime(2026, 12, 2, 9, 0, tzinfo=timezone.utc)

#: Ord som ett ärende kan bära och som aldrig får nå rapporten.
KUNDORD = ("Vårutskick", "Kim Berg", "exempel-ab", "Knappen blev grå", "kim@exempel.se", "Spara kampanjen")


@pytest.fixture
def anyio_backend():
    return "asyncio"


def _v(arende: str, varv: int = 1, *, lage: str, start: datetime = MITT, minuter: int = 60, **falt) -> dict:
    """Ett varv som skapades `start` och ändrades sist `minuter` senare."""
    v = {
        "id": f"{arende}-{varv}", "arende_id": arende, "varv": varv, "slag": "rattning", "lage": lage,
        "granskarvarv": 0, "kostnad_ore": 0, "eskalering": None, "skugga": False, "bedomning": None,
        "grind_utslag": None, "created_at": start.isoformat(),
        "updated_at": (start + timedelta(minutes=minuter)).isoformat(),
    }
    v.update(falt)
    return v


def _bed(*spar: str) -> dict:
    return {"spar": list(spar), "skal": None, "manniska": False}


# -- Veckans gränser --------------------------------------------------------------------------


def test_forra_hela_veckan_i_svensk_tid():
    nu = datetime(2026, 12, 7, 10, 0, tzinfo=timezone.utc)  # måndag
    sedan, till, vecka = vr.veckans_granser(nu)
    assert (sedan, till, vecka) == (SEDAN, TILL, "2026-W49")


def test_en_namngiven_vecka():
    assert vr.vecka_ur_text("2026-W49") == (SEDAN, TILL, "2026-W49")
    # Sommartid: veckan börjar 22.00 i UTC.
    sedan, till, _ = vr.vecka_ur_text("2026-W27")
    assert sedan == datetime(2026, 6, 28, 22, 0, tzinfo=timezone.utc)
    assert till - sedan == timedelta(days=7)
    for fel in ("2026-49", "W49", "2026-W54", "2026-W00", "vecka 49"):
        with pytest.raises(ValueError):
            vr.vecka_ur_text(fel)


# -- Spåret ------------------------------------------------------------------------------------


@pytest.mark.parametrize("varv, spar", [
    ([_v("a", lage="lost")], "rattning"),  # utan sortering gick ärendet direkt till agenten
    ([_v("a", lage="lost", bedomning=_bed("svar", "rattning"))], "rattning"),
    ([_v("a", lage="eskalerad", bedomning=_bed("svar"))], "svar"),
    ([_v("a", lage="eskalerad", bedomning=_bed("rattning", "sakerhet"))], "sakerhet"),
    ([_v("a", lage="eskalerad", bedomning=_bed("data", "beslut"))], "data"),
    ([_v("a", lage="lost", bedomning=_bed("rattning", "backend"))], "backend"),
    ([_v("a", lage="lost", grind_utslag={"profil": "backend"})], "backend"),
    # Bedömningen sitter på första varvet och är låst; ett senare varv utan bedömning ärver.
    ([_v("a", lage="nytt_varv", bedomning=_bed("kundens_atgard")), _v("a", 2, lage="eskalerad")],
     "kundens_atgard"),
    ([_v("a", lage="eskalerad", bedomning=_bed("Inte ett spår", "rattning"))], "rattning"),
    # Ett ord i kodens form som inte är ett spår följer inte med.
    ([_v("a", lage="eskalerad", bedomning=_bed("kalle"))], "rattning"),
])
def test_arendets_spar(varv, spar):
    assert vr.arendets_spar(varv) == spar


# -- Talen per spår ----------------------------------------------------------------------------


def _veckan() -> list[dict]:
    return [
        # Två rättningar lösta utan människa, en i två varv.
        _v("r1", lage="lost", minuter=120, kostnad_ore=300, granskarvarv=1),
        _v("r2", lage="nytt_varv", minuter=60, kostnad_ore=200),
        _v("r2", 2, lage="lost", start=MITT + timedelta(hours=2), minuter=180, kostnad_ore=100, granskarvarv=2),
        # En rättning till en människa efter granskartaket.
        _v("r3", lage="eskalerad", eskalering="granskartaket", minuter=30, kostnad_ore=400, granskarvarv=2),
        # En rättning där kunden aldrig svarade.
        _v("r4", lage="utgangen", minuter=10_080, start=SEDAN - timedelta(days=5)),
        # En rättning som pågår.
        _v("r5", lage="kodar", minuter=5, kostnad_ore=50),
        # Ett svar till en människa (tills fas 7), och ett säkerhetsärende.
        _v("s1", lage="eskalerad", eskalering="spar_svar", minuter=1, bedomning=_bed("svar")),
        _v("k1", lage="eskalerad", eskalering="spar_sakerhet", minuter=2, bedomning=_bed("rattning", "sakerhet")),
        # En backendändring som en människa slog ihop utan att ändra.
        _v("b1", lage="lost", minuter=600, kostnad_ore=900, grind_utslag={"profil": "backend"},
           version="c1", ihopslagen_version="c1", ihopslagen_at=(MITT + timedelta(hours=3)).isoformat()),
    ]


def test_andel_losta_tid_varv_och_kostnad_per_spar():
    r = vr.bygg(_veckan(), sedan=SEDAN, till=TILL)
    ratt = r["spar"]["rattning"]
    assert {k: ratt[k] for k in ("arenden", "losta", "till_manniska", "utgangna", "pagar")} == {
        "arenden": 5, "losta": 2, "till_manniska": 1, "utgangna": 1, "pagar": 1}
    # Två av fyra avgjorda.
    assert ratt["andel_losta"] == 50
    # Tid från första varvets start till sista varvets slut, i minuter, över de avgjorda.
    assert ratt["tid_min"] == {"median": 120, "max": 10_080}
    assert ratt["varv"] == {"summa": 6, "max": 2}
    assert ratt["granskarvarv"] == 5
    assert ratt["kostnad_ore"] == 1050
    assert r["spar"]["svar"]["till_manniska"] == 1 and r["spar"]["svar"]["andel_losta"] == 0
    assert r["spar"]["sakerhet"]["till_manniska"] == 1
    assert r["spar"]["backend"]["losta"] == 1 and r["spar"]["backend"]["andel_losta"] == 100
    # Spåren står i planens ordning, och bara de som haft ärenden.
    assert list(r["spar"]) == ["svar", "rattning", "backend", "sakerhet"]
    tot = r["totalt"]
    assert (tot["arenden"], tot["losta"], tot["till_manniska"], tot["kostnad_ore"]) == (8, 3, 3, 1950)
    assert tot["andel_losta"] == 43  # 3 av 7 avgjorda
    assert r["arenden"] == 8


def test_skalen_till_overlamning_med_arendenummer():
    protokoll = [{"arende_id": "r3", "varv_id": "r3-1", "nummer": "F-AC3D"},
                 {"arende_id": "s1", "varv_id": "s1-1", "nummer": "F-7HJK"},
                 {"arende_id": "k1", "varv_id": "k1-1", "nummer": "Kim Berg"}]
    r = vr.bygg(_veckan(), sedan=SEDAN, till=TILL, lardomar=protokoll)
    assert r["overlamningar"] == {
        "granskartaket": {"antal": 1, "arenden": ["F-AC3D"]},
        "spar_sakerhet": {"antal": 1, "arenden": []},  # ett nummer i fel form följer inte med
        "spar_svar": {"antal": 1, "arenden": ["F-7HJK"]},
    }


def test_en_eskalering_utan_kod_och_en_stoppad():
    varv = [_v("a", lage="eskalerad", eskalering="Kunden skrev så här"), _v("b", lage="stoppad"),
            _v("c", lage="aterstalld", eskalering="aterstalld"),
            # Ett ord i kodens form som inte är ett skäl blir okant.
            _v("d", lage="eskalerad", eskalering="kalle")]
    r = vr.bygg(varv, sedan=SEDAN, till=TILL)
    assert r["overlamningar"] == {"aterstalld": {"antal": 1, "arenden": []},
                                  "eskalerad": {"antal": 1, "arenden": []},
                                  "okant": {"antal": 1, "arenden": []},
                                  "stoppad": {"antal": 1, "arenden": []}}


def test_bara_arenden_som_rorts_i_veckan_och_utfallet_vid_veckans_slut():
    varv = [
        _v("fore", lage="lost", start=SEDAN - timedelta(days=3)),  # avgjort före veckan
        _v("efter", lage="lost", start=TILL + timedelta(hours=1)),  # skapat efter veckan
        # Skapat i veckan och löst efter den: vid veckans slut pågick det.
        _v("over", lage="lost", start=TILL - timedelta(hours=1), minuter=240),
    ]
    r = vr.bygg(varv, sedan=SEDAN, till=TILL)
    assert r["arenden"] == 1
    assert r["spar"]["rattning"]["pagar"] == 1 and r["spar"]["rattning"]["losta"] == 0
    assert r["spar"]["rattning"]["andel_losta"] is None and r["spar"]["rattning"]["tid_min"] is None


def test_tiden_gar_fran_forsta_varvets_start():
    varv = [_v("a", lage="nytt_varv", minuter=60), _v("a", 2, lage="lost", start=MITT + timedelta(hours=2), minuter=180)]
    assert vr.bygg(varv, sedan=SEDAN, till=TILL)["spar"]["rattning"]["tid_min"] == {"median": 300, "max": 300}


def test_ett_varv_skapat_efter_veckan_raknas_inte():
    """Ärendet gick till en människa i veckan; varvet efter det hör till nästa vecka."""
    varv = [_v("a", lage="eskalerad", eskalering="granskartaket", kostnad_ore=100),
            _v("a", 2, lage="lost", start=TILL + timedelta(hours=1), kostnad_ore=900)]
    rad = vr.bygg(varv, sedan=SEDAN, till=TILL)["spar"]["rattning"]
    assert (rad["till_manniska"], rad["losta"], rad["varv"]["summa"], rad["kostnad_ore"]) == (1, 0, 1, 100)


def test_skugglaget_star_for_sig_och_racknas_inte_som_lost():
    varv = [
        _v("g1", lage="skuggad", skugga=True),
        _v("g2", lage="eskalerad", eskalering="granskartaket", skugga=True),
        _v("g3", lage="granskas", skugga=True, bedomning=_bed("backend")),
        _v("r1", lage="lost"),
    ]
    r = vr.bygg(varv, sedan=SEDAN, till=TILL)
    assert r["skugga"] == {
        "rattning": {"arenden": 2, "granskarens_ja": 1, "till_manniska": 1, "pagar": 0,
                     "skal": {"granskartaket": 1}},
        "backend": {"arenden": 1, "granskarens_ja": 0, "till_manniska": 0, "pagar": 1, "skal": {}},
    }
    assert r["totalt"]["arenden"] == 1 and r["overlamningar"] == {}


def test_raknaren_och_kunskapsfilen_och_facit_foljer_med():
    kunskap = [_v("x", lage="lost", kunskap={"lage": "ihopslagen", "version": "k1", "ihopslagen_version": "k1",
                                              "ihopslagen_at": MITT.isoformat()})]
    facit = {"rader": 40, "ratt": 39, "fel": ["V07"], "formen_hel": True, "utskrift": ["FEL V07: spar"]}
    r = vr.bygg(_veckan(), sedan=SEDAN, till=TILL, kunskapsvarv=kunskap, facit=facit)
    assert r["raknaren"] == {"backend": {"ihopslagna": 1, "utan_andring": 1},
                             "kunskap": {"ihopslagna": 1, "utan_andring": 1}}
    # Utskriftens rader följer inte med: bara id och tal.
    assert r["facit"] == {"rader": 40, "ratt": 39, "fel": ["V07"], "formen_hel": True}
    assert vr.bygg([], sedan=SEDAN, till=TILL)["facit"] is None


def test_en_ihopslagning_vid_veckans_slut_racknas_till_nasta_vecka():
    varv = [_v("b", lage="lost", grind_utslag={"profil": "backend"}, version="c", ihopslagen_version="c",
               ihopslagen_at=TILL.isoformat(), start=TILL - timedelta(hours=2))]
    assert vr.bygg(varv, sedan=SEDAN, till=TILL)["raknaren"]["backend"] == {"ihopslagna": 0, "utan_andring": 0}


# -- Inga kundord -------------------------------------------------------------------------------


def _med_kundord() -> list[dict]:
    """Varv där varje fritt fält bär kundens ord: underlaget, utslagen, eskaleringen, bedömningen."""
    fritt = {
        "underlag": {"steg": KUNDORD[3], "vantat": KUNDORD[5], "faktiskt": KUNDORD[0]},
        "granskare_utslag": {"beslut": "nej", "skal": [KUNDORD[1]]},
        "gren": KUNDORD[2], "forhandsvisning_url": "https://exempel.se/" + KUNDORD[2],
        "bilder": [KUNDORD[4]],
    }
    return [
        _v("a", lage="eskalerad", eskalering=KUNDORD[3], bedomning={"spar": [KUNDORD[0]], "skal": KUNDORD[1],
                                                                    "lage": {"las": {KUNDORD[2]: "av"}}},
           grind_utslag={"profil": KUNDORD[0], "brister": [{"regel": "kundord", "var": KUNDORD[5]}]}, **fritt),
        _v("b", lage="lost", **fritt),
        _v("c", lage="skuggad", skugga=True, eskalering=KUNDORD[1], **fritt),
        _v(KUNDORD[1], lage="eskalerad", eskalering="granskartaket", **fritt),
    ]


def _all_text(rapport: dict) -> str:
    return "\n".join([json.dumps(rapport, ensure_ascii=False), vr.som_text(rapport, "sv"), vr.som_text(rapport, "en")])


def test_rapporten_bar_inga_kundord():
    protokoll = [{"arende_id": "a", "varv_id": "a-1", "nummer": KUNDORD[1]},
                 {"arende_id": KUNDORD[1], "varv_id": "x", "nummer": "F-AC3D"}]
    facit = {"rader": 40, "ratt": 40, "fel": [KUNDORD[0], "V03"], "formen_hel": True,
             "utskrift": [f"FEL {KUNDORD[0]}"]}
    r = vr.bygg(_med_kundord(), sedan=SEDAN, till=TILL, lardomar=protokoll, facit=facit)
    vr.kontrollera(r)
    text = _all_text(r)
    for ord_ in KUNDORD:
        for del_ in ord_.split():
            assert del_.lower() not in text.lower(), del_
    # Ärendets id (en uuid i drift) står aldrig i rapporten: bara numret.
    assert "F-AC3D" in text and r["facit"]["fel"] == ["V03"]
    assert r["overlamningar"]["eskalerad"]["antal"] == 1


@pytest.mark.parametrize("plats", ["varde", "nyckel", "lista", "flyttal"])
def test_kontrollen_nekar_allt_som_inte_ar_kod_tal_eller_nummer(plats):
    r = vr.bygg(_veckan(), sedan=SEDAN, till=TILL)
    vr.kontrollera(r)
    if plats == "varde":
        r["spar"]["rattning"]["losta"] = KUNDORD[0]
    elif plats == "nyckel":
        r["overlamningar"][KUNDORD[0]] = {"antal": 1, "arenden": []}
    elif plats == "lista":
        r["overlamningar"]["granskartaket"]["arenden"].append("kalle")
    else:
        r["totalt"]["kostnad_ore"] = 1.5
    with pytest.raises(ValueError):
        vr.kontrollera(r)


def test_bygg_kontrollerar_sig_sjalv(monkeypatch):
    """En rapport som inte går igenom kontrollen lämnas aldrig ut."""
    monkeypatch.setattr(vr, "_overlamningens_kod", lambda v: KUNDORD[0])
    with pytest.raises(ValueError):
        vr.bygg([_v("a", lage="eskalerad")], sedan=SEDAN, till=TILL)


def test_texten_ar_tvasprakig():
    r = vr.bygg(_veckan(), sedan=SEDAN, till=TILL, facit={"rader": 40, "ratt": 40, "fel": [], "formen_hel": True})
    sv, en = vr.som_text(r, "sv"), vr.som_text(r, "en")
    assert "Veckorapport" in sv and "Weekly report" in en
    assert "Rättning" in sv and "Fix" in en
    assert "lösta" in sv and "solved" in en
    assert "lösta" not in en
    with pytest.raises(ValueError):
        vr.som_text(r, "de")


# -- Ur lagringen -------------------------------------------------------------------------------


FALT = {
    "rapportor_user_id": "00000000-0000-4000-8000-000000000001", "rapportor_namn": KUNDORD[1],
    "kund_workspace_id": "00000000-0000-4000-8000-0000000000aa", "kund_tenant_slug": KUNDORD[2],
    "vy": "egen", "roll": "owner", "sida": "/dashboard/leads/kampanjer",
    "gjorde": KUNDORD[5], "hande": KUNDORD[3], "vantade": KUNDORD[0],
}


async def _lagret() -> tuple[MemoryStorage, list[dict]]:
    s = MemoryStorage()
    arenden = [await s.skapa_plattformsarende(dict(FALT)) for _ in range(3)]
    v = await s.skapa_ka_varv(arenden[0]["id"], varv=1, bedomning=_bed("rattning"))
    await s.andra_ka_varv(v["id"], falt={"lage": "eskalerad", "eskalering": "granskartaket", "kostnad_ore": 120})
    v = await s.skapa_ka_varv(arenden[1]["id"], varv=1)
    await s.andra_ka_varv(v["id"], falt={"lage": "nytt_varv", "kostnad_ore": 80})
    v = await s.skapa_ka_varv(arenden[1]["id"], varv=2)
    await s.andra_ka_varv(v["id"], falt={"lage": "lost", "kostnad_ore": 40})
    await s.skapa_ka_varv(arenden[2]["id"], varv=1, skugga=True, lage="skuggad")
    return s, arenden


@pytest.mark.anyio
async def test_hamta_ur_lagringen():
    s, arenden = await _lagret()
    nu = datetime.now(timezone.utc)
    r = await vr.hamta(s, sedan=nu - timedelta(hours=1), till=nu + timedelta(hours=1))
    ratt = r["spar"]["rattning"]
    assert (ratt["arenden"], ratt["losta"], ratt["till_manniska"], ratt["varv"]["summa"], ratt["kostnad_ore"]) == (
        2, 1, 1, 3, 240)
    assert r["overlamningar"] == {"granskartaket": {"antal": 1, "arenden": [arenden[0]["nummer"]]}}
    assert r["skugga"]["rattning"]["granskarens_ja"] == 1
    text = _all_text(r)
    for ord_ in KUNDORD:
        assert ord_ not in text
    for a in arenden:
        assert a["id"] not in text


@pytest.mark.anyio
async def test_hamta_laser_hela_arendets_varv():
    """Ett varv som slutade före veckan hör till ärendet: dess kostnad och tid räknas med."""
    s, arenden = await _lagret()
    nu = datetime.now(timezone.utc)
    forsta = next(v for v in s._ka_varv().values() if v["arende_id"] == arenden[1]["id"] and v["varv"] == 1)
    forsta["created_at"] = forsta["updated_at"] = nu - timedelta(days=2)
    r = await vr.hamta(s, sedan=nu - timedelta(hours=1), till=nu + timedelta(hours=1))
    ratt = r["spar"]["rattning"]
    assert (ratt["arenden"], ratt["varv"]["summa"], ratt["kostnad_ore"]) == (2, 3, 240)
    assert ratt["tid_min"]["max"] >= 2 * 24 * 60 - 5


@pytest.mark.anyio
async def test_hamta_en_tom_vecka():
    s, _ = await _lagret()
    nu = datetime.now(timezone.utc)
    r = await vr.hamta(s, sedan=nu + timedelta(days=1), till=nu + timedelta(days=8))
    assert r["arenden"] == 0 and r["spar"] == {} and r["overlamningar"] == {}
    assert r["totalt"]["andel_losta"] is None
    vr.som_text(r, "sv")


# -- Skriptet och facit ------------------------------------------------------------------------


@pytest.fixture(scope="module")
def skript():
    spec = importlib.util.spec_from_file_location("ka_veckorapport", SKRIPT)
    assert spec and spec.loader
    modul = importlib.util.module_from_spec(spec)
    sys.modules["ka_veckorapport"] = modul
    spec.loader.exec_module(modul)
    return modul


@pytest.mark.anyio
async def test_skriptet_kor_facit_och_rapporten(skript):
    s, _ = await _lagret()
    nu = datetime.now(timezone.utc)
    r = await skript.kor(s, sedan=nu - timedelta(hours=1), till=nu + timedelta(hours=1))
    assert r["facit"]["rader"] == r["facit"]["ratt"] and r["facit"]["fel"] == []
    assert r["facit"]["formen_hel"] is True
    utan = await skript.kor(s, sedan=nu - timedelta(hours=1), till=nu + timedelta(hours=1), med_facit=False)
    assert utan["facit"] is None


def test_skriptets_val(skript):
    a = skript.tolka(["--env", "development"])
    assert (a.env, a.vecka, a.json, a.sprak, a.utan_facit) == ("development", None, False, "sv", False)
    a = skript.tolka(["--env", "lokal", "--vecka", "2026-W49", "--json", "--sprak", "en", "--utan-facit"])
    assert (a.env, a.vecka, a.json, a.sprak, a.utan_facit) == ("lokal", "2026-W49", True, "en", True)
    with pytest.raises(SystemExit):
        skript.tolka(["--env", "produktion"])


def test_sedan_ger_tiden_fram_till_nu_inte_forra_veckan(skript):
    """Mellan påslagningens steg mäts tiden sedan förra steget, inte förra hela veckan."""
    nu = datetime(2026, 12, 18, 15, 0, tzinfo=timezone.utc)
    assert skript.tolka(["--env", "development", "--sedan"]).sedan == "24h"
    assert skript.granser(skript.tolka(["--env", "development", "--sedan"]), nu) == (nu - timedelta(hours=24), nu)
    assert skript.granser(skript.tolka(["--env", "development", "--sedan", "6h"]), nu) == (nu - timedelta(hours=6), nu)
    # En tid utan zon är svensk tid (vintertid, UTC+1).
    sedan, till = skript.granser(skript.tolka(["--env", "development", "--sedan", "2026-12-18T09:30"]), nu)
    assert (sedan, till) == (datetime(2026, 12, 18, 8, 30, tzinfo=timezone.utc), nu)
    sedan, _ = skript.granser(skript.tolka(["--env", "development", "--sedan", "2026-12-18T09:30+00:00"]), nu)
    assert sedan == datetime(2026, 12, 18, 9, 30, tzinfo=timezone.utc)
    # Utan --sedan och --vecka: förra hela veckan, som förut.
    assert skript.granser(skript.tolka(["--env", "development"]), nu) == vr.veckans_granser(nu)[:2]
    for fel in (["--sedan", "igar"], ["--sedan", "2026-12-19T09:00"], ["--sedan", "0h"]):
        with pytest.raises(SystemExit):
            skript.granser(skript.tolka(["--env", "development", *fel]), nu)
    with pytest.raises(SystemExit):
        skript.tolka(["--env", "development", "--sedan", "--vecka", "2026-W49"])


def test_lokalt_kraver_en_uttrycklig_adress(skript, monkeypatch):
    """Lokalt läses bara den databas LOKAL_DSN pekar ut: aldrig en standardadress."""
    monkeypatch.delenv("LOKAL_DSN", raising=False)
    with pytest.raises(SystemExit):
        skript.adress("lokal")
    monkeypatch.setenv("LOKAL_DSN", "postgresql://postgres:x@127.0.0.1:5432/ka_prov")
    assert skript.adress("lokal").endswith("/ka_prov")


def test_facits_sammanstallning_namner_bara_raden(skript):
    import ka_facit

    hel = ka_facit.sammanstall()
    assert hel["ratt"] == hel["rader"] == len(ka_facit.FACIT) and hel["fel"] == [] and hel["formen_hel"]
    rad = dict(ka_facit.FACIT[2])
    rad["vantat"] = {**rad["vantat"], "atgard": "systemarende"}
    utfall = ka_facit.sammanstall((*ka_facit.FACIT[:2], rad, *ka_facit.FACIT[3:]))
    assert utfall["fel"] == [rad["id"]] and utfall["ratt"] == utfall["rader"] - 1
