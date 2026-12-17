"""`scripts/railway_hemlighet.py`: agentens, hjälpens och kopplingarnas variabler hos Railway.

Provet kör skriptet mot ett påhittat Railway utan nätanrop. Det visar att varje variabel som
DEPLOY.md hänvisar hit går att sätta, att ett hemligt värde aldrig står i utskriften eller tas
som argument, och att ett annat värde som redan är satt bara ersätts med `--byt`.

    python -m pytest tests/test_railway_hemlighet.py -q
"""

from __future__ import annotations

import re
import sys
import types
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))

import railway_hemlighet as rh  # noqa: E402

HEMLIGT = "hemligt-varde-som-aldrig-far-synas-0123456789abcdef"


class FalsktRailway:
    """Det railway_provision ger skriptet, utan nät."""

    def __init__(self, vars_per_tjanst: dict[str, dict[str, str]]):
        self.vars = vars_per_tjanst
        self.skrivet: list[tuple[str, dict[str, str]]] = []

    def modul(self) -> types.ModuleType:
        m = types.ModuleType("railway_provision")
        tjanster = {namn: {"id": f"id-{namn}", "serviceInstances": {"edges": [{"node": {"environmentId": "e-dev"}}]}}
                    for namn in ("api", "web")}
        m.state = lambda: {}
        m.envs_by_name = lambda _p: {"development": "e-dev", "main": "e-main"}
        m.services_by_name = lambda _p: tjanster
        m.instance = lambda t, e: next((i["node"] for i in t["serviceInstances"]["edges"]
                                        if i["node"]["environmentId"] == e), None)
        m.read_vars = lambda sid, _e: dict(self.vars.get(sid.removeprefix("id-"), {}))

        def set_vars(sid, _e, variabler):
            self.skrivet.append((sid.removeprefix("id-"), dict(variabler)))
        m.set_vars = set_vars
        return m


@pytest.fixture
def railway(monkeypatch):
    def gor(vars_per_tjanst=None):
        falskt = FalsktRailway(vars_per_tjanst or {})
        monkeypatch.setitem(sys.modules, "railway_provision", falskt.modul())
        return falskt
    return gor


@pytest.mark.parametrize("namn", ["HJALP_LAGESBILD_NYCKEL", "KA_KORAR_NYCKEL", "KA_RAILWAY_NYCKEL",
                                  "KA_KORAR_REPO", "KA_GITHUB_REPO", "KA_RAILWAY_PROJEKT", "KA_APPENS_URSPRUNG"])
def test_varje_variabel_ur_paslagningen_finns(namn):
    assert namn in rh.VARIABLER


def test_utan_apply_skrivs_inget_och_inget_varde_syns(railway, capsys):
    falskt = railway({"api": {"KA_KORAR_NYCKEL": HEMLIGT}})
    assert rh.main(["--namn", "KA_KORAR_NYCKEL", "--env", "development"]) == 0
    ut = capsys.readouterr().out
    assert falskt.skrivet == []
    assert HEMLIGT not in ut and "satt" in ut and "fingeravtryck" in ut


def test_hjalpens_nyckel_skapas_och_skrivs_aldrig_ut(railway, capsys, monkeypatch):
    falskt = railway()
    monkeypatch.setattr(rh.secrets, "token_urlsafe", lambda n: HEMLIGT)
    assert rh.main(["--namn", "HJALP_LAGESBILD_NYCKEL", "--env", "development", "--apply"]) == 0
    assert falskt.skrivet == [("api", {"HJALP_LAGESBILD_NYCKEL": HEMLIGT})]
    assert HEMLIGT not in capsys.readouterr().out


def test_hjalpens_nyckel_som_finns_skapas_inte_igen(railway):
    falskt = railway({"api": {"HJALP_LAGESBILD_NYCKEL": HEMLIGT}})
    assert rh.main(["--namn", "HJALP_LAGESBILD_NYCKEL", "--env", "development", "--apply"]) == 0
    assert falskt.skrivet == []


def test_en_klistrad_nyckel_lases_dolt_och_skrivs_aldrig_ut(railway, capsys, monkeypatch):
    falskt = railway()
    monkeypatch.setattr(rh.getpass, "getpass", lambda _fraga: HEMLIGT + "\n")
    assert rh.main(["--namn", "KA_RAILWAY_NYCKEL", "--env", "development", "--apply"]) == 0
    assert falskt.skrivet == [("api", {"KA_RAILWAY_NYCKEL": HEMLIGT})]
    assert HEMLIGT not in capsys.readouterr().out


def test_en_hemlighet_tas_aldrig_som_argument(railway):
    falskt = railway()
    with pytest.raises(SystemExit):
        rh.main(["--namn", "KA_KORAR_NYCKEL", "--env", "development", "--varde", HEMLIGT, "--apply"])
    assert falskt.skrivet == []


def test_ett_annat_varde_ersatts_bara_med_byt(railway, monkeypatch):
    falskt = railway({"api": {"KA_KORAR_NYCKEL": "gammalt-varde"}})
    monkeypatch.setattr(rh.getpass, "getpass", lambda _fraga: HEMLIGT)
    assert rh.main(["--namn", "KA_KORAR_NYCKEL", "--env", "development", "--apply"]) == 1
    assert falskt.skrivet == []
    assert rh.main(["--namn", "KA_KORAR_NYCKEL", "--env", "development", "--apply", "--byt"]) == 0
    assert falskt.skrivet == [("api", {"KA_KORAR_NYCKEL": HEMLIGT})]


def test_en_halv_inklistring_skrivs_inte(railway, monkeypatch):
    falskt = railway()
    monkeypatch.setattr(rh.getpass, "getpass", lambda _fraga: "forsta halvan andra halvan")
    assert rh.main(["--namn", "KA_RAILWAY_NYCKEL", "--env", "development", "--apply"]) == 1
    assert falskt.skrivet == []


def test_hemligheten_kan_lasas_ur_env_deploy(tmp_path):
    fil = tmp_path / ".env.deploy"
    fil.write_bytes(f"ANNAT=x\nKA_KORAR_NYCKEL={HEMLIGT}\n".encode("utf-8"))
    args = types.SimpleNamespace(varde=None, byt=False, fran_env_deploy=True)
    assert rh.nytt_varde("KA_KORAR_NYCKEL", args, befintligt=False, env_fil=lambda: fil) == HEMLIGT


def test_oppna_varden_far_sitt_givna_varde_och_provas(railway):
    falskt = railway()
    assert rh.main(["--namn", "KA_RAILWAY_PROJEKT", "--env", "development", "--apply"]) == 0
    assert falskt.skrivet == [("api", {"KA_RAILWAY_PROJEKT": rh.PROJEKTETS_ID})]
    assert rh.main(["--namn", "KA_APPENS_URSPRUNG", "--env", "development", "--varde", "http://x.se/a", "--apply"]) == 1
    assert rh.main(["--namn", "KA_KORAR_REPO", "--env", "development", "--apply"]) == 1


def test_kalenderns_klient_id_gar_till_api_och_web(railway):
    falskt = railway()
    assert rh.main(["--namn", "KALENDER_GOOGLE_KLIENT_ID", "--env", "development", "--varde", "abc.apps", "--apply"]) == 0
    assert sorted(t for t, _ in falskt.skrivet) == ["api", "web"]


@pytest.mark.parametrize("namn", sorted(rh.ANDRA_VAGAR))
def test_granskarens_och_hjalpens_kundnyckel_pekar_pa_sina_skript(railway, capsys, namn):
    falskt = railway()
    assert rh.main(["--namn", namn, "--env", "development", "--apply"]) == 2
    assert falskt.skrivet == [] and "scripts/" in capsys.readouterr().out


def test_deploy_hanvisar_inte_langre_till_api_key_setup_for_de_har_variablerna():
    text = (ROOT / "DEPLOY.md").read_text(encoding="utf-8")
    assert "print(secrets.token_urlsafe" not in text
    start = text.index("## Kalenderkopplingen")
    slut = text.index("### Ingångarna:")
    assert "api-key-setup" not in text[start:slut]
    assert "railway_hemlighet.py" in text[start:slut]
    assert re.search(r"SNAJP_KEY_SNAJP_HJALP.{0,300}snajps_egna_kunder\.py", text[start:slut], re.S)
