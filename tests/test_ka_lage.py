"""`scripts/ka_lage.py`: vad som återstår i en miljö, utan att något värde syns.

Provet kör skriptets bedömning mot påhittade variabler, och hela skriptet mot ett påhittat
Railway utan nätanrop.

    python -m pytest tests/test_ka_lage.py -q
"""

from __future__ import annotations

import sys
import types
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))

import ka_lage as kl  # noqa: E402

HEMLIGT = "hemligt-varde-som-aldrig-far-synas-0123456789abcdef"

API = {
    "KA_KORAR_REPO": "exempel/korare", "KA_KORAR_NYCKEL": HEMLIGT, "KA_GITHUB_REPO": "exempel/snajp",
    "KA_RAILWAY_PROJEKT": "00000000-0000-0000-0000-000000000000", "KA_RAILWAY_NYCKEL": HEMLIGT + "r",
    "KA_APPENS_URSPRUNG": "https://app.exempel.se", "KA_POLL_SEKUNDER": "60",
    "GRANSKARE_URL": "http://granskare.railway.internal:8080", "GRANSKARE_NYCKEL": HEMLIGT + "g",
    "HJALP_LAGESBILD_NYCKEL": HEMLIGT + "h", "KA_PA": "true",
}
WEB = {"SNAJP_KEY_SNAJP_HJALP": HEMLIGT + "w"}
FANGST = {"GRANSKARE_VARD": "https://app.exempel.se", "GRANSKARE_NYCKEL": HEMLIGT + "g", "PORT": "8080"}


def _text(rader) -> str:
    return "\n".join(f"{r.avsnitt} {r.namn} {r.lage}" for r in rader)


def test_allt_satt_lamnar_inget_som_kravs():
    rader = kl.bedom_variabler(API, WEB, FANGST, kl.AVBILD)
    assert [r for r in rader if r.kravs and not r.ok] == []
    assert HEMLIGT not in _text(rader)


@pytest.mark.parametrize("namn", kl.MOTPARTER)
def test_en_saknad_motpart_namnges(namn):
    rader = kl.bedom_variabler({**API, namn: ""}, WEB, FANGST, kl.AVBILD)
    assert [r.namn for r in rader if r.kravs and not r.ok] == [namn]


@pytest.mark.parametrize("poll", ["", "0", "-5", "tre"])
def test_poll_maste_vara_ett_heltal_over_noll(poll):
    rader = kl.bedom_variabler({**API, "KA_POLL_SEKUNDER": poll}, WEB, FANGST, kl.AVBILD)
    assert [r.namn for r in rader if r.kravs and not r.ok] == ["KA_POLL_SEKUNDER"]


def test_brytarna_visas_pa_eller_av_och_faller_inget():
    rader = {(r.avsnitt, r.namn): r for r in kl.bedom_variabler({**API, "KA_SKUGGA": "ja"}, WEB, FANGST, kl.AVBILD)}
    assert rader[("api, dirigenten", "KA_PA")].lage == "på"
    assert rader[("api, dirigenten", "KA_SKUGGA")].lage == "av"  # bara 1 och true är på
    assert not rader[("api, dirigenten", "KA_SKUGGA")].kravs


def test_fangsttjansten_som_saknas_eller_bygger_fel_avbild_eller_har_annan_nyckel():
    saknad = kl.bedom_variabler(API, WEB, None, None)
    assert any(r.namn == "tjänsten finns" and not r.ok for r in saknad)
    fel_avbild = kl.bedom_variabler(API, WEB, FANGST, None)
    assert any(r.namn.startswith("bygger ") and not r.ok for r in fel_avbild)
    annan = kl.bedom_variabler(API, WEB, {**FANGST, "GRANSKARE_NYCKEL": "annan"}, kl.AVBILD)
    assert [r.namn for r in annan if r.kravs and not r.ok] == ["GRANSKARE_NYCKEL samma som api:s"]


def test_en_for_kort_lagesbildsnyckel_raknas_som_saknad():
    rader = kl.bedom_variabler({**API, "HJALP_LAGESBILD_NYCKEL": "kort"}, WEB, FANGST, kl.AVBILD)
    assert [r.namn for r in rader if r.kravs and not r.ok] == ["HJALP_LAGESBILD_NYCKEL (api, minst 32 tecken)"]


def test_migrationerna():
    planerade = ["20261213000000_210_x", "20261214100000_211_ka_korningar", "20261215130000_227_ka_varv_slutkontroll",
                 "20261216210000_212_y"]
    alla = kl.bedom_migrationer(set(planerade), planerade)
    assert all(r.ok for r in alla)
    okorda = kl.bedom_migrationer({planerade[0], planerade[3]}, planerade)
    assert not okorda[0].ok and "20261214100000_211_ka_korningar" in okorda[0].lage and okorda[1].ok
    andra = kl.bedom_migrationer(set(planerade[:3]), planerade)
    assert andra[0].ok and not andra[1].ok and "20261216210000_212_y" in andra[1].lage


def test_en_projektnyckel_hos_railway_racker_inte_och_nyckeln_syns_aldrig(monkeypatch):
    """En projektnyckel läser projektet men är bunden till en miljö, och dirigenten skapar en miljö
    per ärende. En nyckel för arbetsytan går som Authorization: Bearer och ger ja."""
    import httpx

    def svarare(sort):
        def post(adress, *, timeout, headers, json):
            assert headers["User-Agent"] == "snajp-railway-client/1.0"
            if "projectToken" in json["query"]:
                assert headers.get("Project-Access-Token") == HEMLIGT
                kropp = ({"data": {"projectToken": {"projectId": "p", "environmentId": "e"}}} if sort == "projekt"
                         else {"errors": [{"message": "Not Authorized"}], "data": None})
                return httpx.Response(200, json=kropp)
            if sort == "projekt":
                assert headers.get("Project-Access-Token") == HEMLIGT and "Authorization" not in headers
            else:
                assert headers.get("Authorization") == f"Bearer {HEMLIGT}" and "Project-Access-Token" not in headers
            return httpx.Response(200, json={"data": {"project": {"id": "p"}}})
        return post

    monkeypatch.setattr(httpx, "post", svarare("konto"))
    assert kl._railway_status(HEMLIGT, "p") == "ja"
    monkeypatch.setattr(httpx, "post", svarare("projekt"))
    svar = kl._railway_status(HEMLIGT, "p")
    assert svar == kl.PROJEKTNYCKEL and svar.startswith("nej") and HEMLIGT not in svar


def test_motparterna_fragas_med_api_nycklarna_och_svaret_syns_inte(monkeypatch):
    fragor: list[tuple[str, str]] = []

    def github(nyckel, vag):
        fragor.append((nyckel, vag))
        return 404 if vag.endswith("/actions/workflows/slaihop.yml") else 200

    monkeypatch.setattr(kl, "_github_status", github)
    monkeypatch.setattr(kl, "_railway_status", lambda nyckel, projekt: "nej, HTTP 403")
    rader = kl.motparternas_rader(API)
    assert all(n == HEMLIGT for n, _ in fragor)
    assert {v for _, v in fragor} >= {f"repos/exempel/korare/actions/workflows/{f}"
                                      for f in kl.KORAR_FLODEN} | {"repos/exempel/snajp"}
    fallna = [r.namn for r in rader if not r.ok]
    assert fallna == ["körar-repots slaihop.yml på main", "KA_RAILWAY_NYCKEL läser projektet"]
    assert HEMLIGT not in _text(rader)


def test_hela_skriptet_mot_ett_pahittat_railway(monkeypatch, capsys):
    tjanster = {n: {"id": f"id-{n}", "serviceInstances": {"edges": [{"node": {"environmentId": "e"}}]}}
                for n in ("api", "web", "granskare")}
    varden = {"api": API, "web": WEB, "granskare": FANGST}
    prov = types.ModuleType("railway_provision")
    prov.state = lambda: {}
    prov.envs_by_name = lambda _p: {"development": "e"}
    prov.services_by_name = lambda _p: tjanster
    prov.instance = lambda t, e: t["serviceInstances"]["edges"][0]["node"]
    prov.read_vars = lambda sid, _e: dict(varden[sid.removeprefix("id-")])
    rw = types.ModuleType("railway")
    rw.gql = lambda q, v=None: {"serviceInstance": {"dockerfilePath": kl.AVBILD}}
    monkeypatch.setitem(sys.modules, "railway_provision", prov)
    monkeypatch.setitem(sys.modules, "railway", rw)
    kod = kl.main(["--env", "development", "--utan-motparter", "--utan-github", "--utan-databas"])
    ut = capsys.readouterr().out
    assert kod == 0 and "Inget återstår" in ut
    assert HEMLIGT not in ut and "exempel/korare" not in ut and "app.exempel.se" not in ut


def test_motparterna_ar_samma_sex_som_dirigenten_kraver():
    import ast

    kalla = (ROOT / "snajp-support" / "app" / "ka" / "motparter.py").read_text(encoding="utf-8")
    trad = ast.parse(kalla)
    [falt] = [ast.literal_eval(n.value) for n in trad.body
              if isinstance(n, ast.Assign) and any(getattr(t, "id", "") == "MOTPARTERNAS_FALT" for t in n.targets)]
    assert tuple(f.upper() for f in falt) == kl.MOTPARTER
