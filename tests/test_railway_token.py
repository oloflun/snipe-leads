"""scripts/railway_token.py — tokenen hamnar på raden som hör till dess slag, och syns aldrig.

Railway har projekttoken, kontotoken och teamtoken, och de ser likadana ut. På fel
rad avvisas en gällande token på varje fråga. Här hålls att skriptet frågar Railway
först, väljer raden efter svaret, aldrig skriver en token som Railway sagt nej till
(det gjorde `set_railway_token.py`), aldrig rör en annan rad i filen och aldrig
skriver ut värdet.

    python -m pytest tests/test_railway_token.py
"""

from __future__ import annotations

import io
import json
import os
import stat
import sys
import urllib.error
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))

import railway  # noqa: E402
import railway_token  # noqa: E402

PROJEKT = "projekttoken-exempel-0000"
KONTO = "kontotoken-exempel-1111"
TEAM = "teamtoken-exempel-2222"
DOD = "utgangen-token-exempel-3333"
MAIN = "47bc7047-a458-404b-a1de-ccec612cb96e"
DEVELOPMENT = "02c39616-1b8e-47b7-beea-d8c6cfba1acd"
NEJ = {"errors": [{"message": "Not Authorized"}]}


class _Svar(io.BytesIO):
    def __enter__(self):
        return self

    def __exit__(self, *_):
        return False


class _Railway:
    """Svarar som Railways API för de token den känner. Minns varje anrop."""

    def __init__(self) -> None:
        self.token: dict[str, dict] = {
            PROJEKT: {"slag": "projekt", "projekt": railway_token.PROJEKT_ID, "miljo": MAIN},
            KONTO: {"slag": "konto", "listar": ["ett-eget-projekt"], "nar": True},
            TEAM: {"slag": "team", "listar": [railway_token.PROJEKT_ID], "nar": True},
        }
        self.anrop: list[tuple[dict, str]] = []
        self.cloudflare = False
        #: HTTP-status Railway svarar med i stället för 200 när tokenen inte är en projekttoken.
        self.nej_som_http: int | None = None
        #: Token som nätet tappar anropet för.
        self.natfel_for: set[str] = set()

    def __call__(self, req, timeout=None):
        huvud = {k.lower(): v for k, v in req.header_items()}
        fraga = json.loads(req.data)["query"]
        self.anrop.append((huvud, fraga))
        if {huvud.get("project-access-token", ""), huvud.get("authorization", "").removeprefix("Bearer ")} & self.natfel_for:
            raise urllib.error.URLError("anslutningen bröts")
        if self.cloudflare:
            raise urllib.error.HTTPError(req.full_url, 403, "Forbidden", {}, io.BytesIO(b"error code: 1010"))
        if "projectToken" in fraga:
            t = self.token.get(huvud.get("project-access-token", ""))
            if t and t["slag"] == "projekt":
                return _Svar(json.dumps({"data": {"projectToken": {
                    "projectId": t["projekt"], "environmentId": t["miljo"]}}}).encode())
            if self.nej_som_http:
                raise urllib.error.HTTPError(req.full_url, self.nej_som_http, "Nej", {}, io.BytesIO(b"Unauthorized"))
            return _Svar(json.dumps({"errors": [{"message": "Project Token not found"}]}).encode())
        t = self.token.get(huvud.get("authorization", "").removeprefix("Bearer "))
        if not t or t["slag"] == "projekt":
            return _Svar(json.dumps(NEJ).encode())
        if "me {" in fraga:
            svar = {"data": {"me": {"id": "anvandare-1"}}} if t["slag"] == "konto" else NEJ
        elif "projects {" in fraga:
            svar = {"data": {"projects": {"edges": [{"node": {"id": i}} for i in t["listar"]]}}}
        else:
            svar = {"data": {"project": {"id": railway_token.PROJEKT_ID} if t["nar"] else None}}
        return _Svar(json.dumps(svar).encode())


@pytest.fixture
def api(monkeypatch):
    monkeypatch.delenv("RAILWAY_TOKEN", raising=False)
    monkeypatch.delenv("RAILWAY_PROJECT_TOKEN", raising=False)
    falskt = _Railway()
    monkeypatch.setattr(railway_token.urllib.request, "urlopen", falskt)
    return falskt


@pytest.fixture
def fil(tmp_path):
    """En .env.deploy som den riktiga: CRLF, ett flerradigt värde och andra hemligheter."""
    f = tmp_path / ".env.deploy"
    f.write_bytes(
        b"# Drift- och speglingsvariabler\r\n"
        b"RAILWAY_MAIN_PG_PASSWORD=l\xc3\xb6sen=med=likhetstecken\r\n"
        b'GOOGLE_SERVICE_ACCOUNT_JSON={\r\n  "private_key": "rad1\\nrad2"\r\n}\r\n'
        b"SIST=utan-radslut"
    )
    return f


def _terminal(monkeypatch, inklistrat: str) -> None:
    class _Tangentbord:
        def isatty(self) -> bool:
            return True

    monkeypatch.setattr(railway_token.sys, "stdin", _Tangentbord())
    monkeypatch.setattr(railway_token.getpass, "getpass", lambda _fraga="": inklistrat)


# --- mätningen -------------------------------------------------------------
def test_projekttokenen_kanns_igen_pa_sitt_eget_huvud(api):
    m = railway_token.mat(PROJEKT)
    assert (m.slag, m.rad, m.miljo, m.ratt_projekt) == ("projekt", "RAILWAY_PROJECT_TOKEN", "main", True)
    # Ett godkänt svar räcker: den avgränsade tokenen prövas aldrig som Bearer.
    assert len(api.anrop) == 1
    assert api.anrop[0][0]["project-access-token"] == PROJEKT
    assert "authorization" not in api.anrop[0][0]


def test_projekttoken_for_en_annan_miljo_sager_vilken(api):
    api.token[PROJEKT]["miljo"] = DEVELOPMENT
    assert railway_token.mat(PROJEKT).miljo == "development"
    api.token[PROJEKT]["miljo"] = "en-miljo-skripten-inte-kanner"
    m = railway_token.mat(PROJEKT)
    assert m.miljo == "" and "en-miljo-skripten-inte-kanner" in railway_token.beskriv(m)


def test_kontotokenen_hor_hemma_pa_kontoraden(api):
    m = railway_token.mat(KONTO)
    assert (m.slag, m.rad) == ("konto", "RAILWAY_TOKEN")
    # Kontot listar bara sitt eget projekt; vårt nås genom arbetsytan och frågas direkt.
    assert m.ser_projektet is True and m.antal_projekt == 1
    assert "inte avgränsad" in railway_token.beskriv(m)


def test_teamtokenen_far_nej_pa_me_men_duger(api):
    """Uppmätt 2026-08-20: en teamtoken hör inte till ett konto, men läser projekten."""
    m = railway_token.mat(TEAM)
    assert (m.slag, m.rad, m.ser_projektet) == ("team", "RAILWAY_TOKEN", True)


def test_en_utgangen_token_ar_avvisad_och_forklaringen_bar_den_inte(api):
    m = railway_token.mat(DOD)
    assert (m.slag, m.godkand, m.rad) == ("avvisad", False, None)
    assert "Not Authorized" in m.forklaring
    assert DOD not in railway_token.beskriv(m)


def test_cloudflares_403_ar_ett_fel_i_anropet_inte_ett_nej_till_tokenen(api):
    api.cloudflare = True
    m = railway_token.mat(PROJEKT)
    assert m.slag == "fel" and not m.godkand
    assert "1010" in m.forklaring and "inte i tokenen" in m.forklaring
    assert PROJEKT not in m.forklaring


@pytest.mark.parametrize("status", [400, 401, 403])
def test_ett_http_nej_pa_projektfragan_ar_inte_slutet(api, status):
    """I dag svarar Railway 200 med "Project Token not found" (uppmätt 2026-11-30). Skulle det bli
    en 401 är det fortfarande bara ett nej till projekttoken: konto- och teamtoken prövas ändå."""
    api.nej_som_http = status
    assert railway_token.mat(KONTO).slag == "konto"
    assert railway_token.mat(TEAM).slag == "team"
    assert railway_token.mat(DOD).slag == "avvisad"
    assert railway_token.mat(PROJEKT).slag == "projekt"


# --- filen -----------------------------------------------------------------
def test_ny_rad_laggs_sist_och_resten_ar_orort_byte_for_byte(fil):
    fore = fil.read_bytes()
    assert railway_token.skriv_rad(fil, "RAILWAY_PROJECT_TOKEN", PROJEKT) == "tillagd"
    assert fil.read_bytes() == fore + b"\r\n" + f"RAILWAY_PROJECT_TOKEN={PROJEKT}\r\n".encode()
    assert railway_token.las_rad(fil, "RAILWAY_PROJECT_TOKEN") == PROJEKT
    assert not fil.with_name(".env.deploy.ny").exists()


def test_befintlig_rad_byts_pa_plats_med_sitt_radslut(fil):
    fil.write_bytes(b"A=1\r\nRAILWAY_TOKEN=gammal\r\nB=2\n")
    assert railway_token.skriv_rad(fil, "RAILWAY_TOKEN", KONTO) == "ersatt"
    assert fil.read_bytes() == b"A=1\r\nRAILWAY_TOKEN=" + KONTO.encode() + b"\r\nB=2\n"


@pytest.mark.skipif(os.name == "nt", reason="Windows har inga POSIX-rättigheter att tappa.")
def test_filens_rattigheter_foljer_med(tmp_path):
    """Filen byts in via en ny fil. Utan det här fick den umaskens standard och blev läsbar för alla."""
    f = tmp_path / ".env.deploy"
    f.write_bytes(b"A=1\n")
    os.chmod(f, 0o600)
    railway_token.skriv_rad(f, "RAILWAY_PROJECT_TOKEN", PROJEKT)
    assert stat.S_IMODE(f.stat().st_mode) == 0o600
    ny = tmp_path / "ny" / ".env.deploy"
    ny.parent.mkdir()
    railway_token.skriv_rad(ny, "RAILWAY_PROJECT_TOKEN", PROJEKT)
    assert stat.S_IMODE(ny.stat().st_mode) == 0o600


def test_fil_med_lf_far_lf(tmp_path):
    f = tmp_path / ".env.deploy"
    f.write_bytes(b"A=1\n")
    railway_token.skriv_rad(f, "RAILWAY_PROJECT_TOKEN", PROJEKT)
    assert f.read_bytes() == b"A=1\n" + f"RAILWAY_PROJECT_TOKEN={PROJEKT}\n".encode()


def test_radens_varde_lases_som_railway_laser_det(fil, monkeypatch):
    railway_token.skriv_rad(fil, "RAILWAY_PROJECT_TOKEN", f'"{PROJEKT}"')
    monkeypatch.setattr(railway, "REPO_ROOT", fil.parent)
    assert railway_token.las_rad(fil, "RAILWAY_PROJECT_TOKEN") == PROJEKT == railway._hemlighet("RAILWAY_PROJECT_TOKEN")
    assert railway_token.las_rad(fil, "FINNS_INTE") is None


# --- mät det som står i filen ----------------------------------------------
def test_saknad_rad_laggs_dit_tom_och_inget_skickas(api, fil, capsys):
    assert railway_token.visa(fil) == 1
    assert railway_token.las_rad(fil, "RAILWAY_PROJECT_TOKEN") == ""
    assert api.anrop == []
    ut = capsys.readouterr().out
    assert "saknades och är tillagd" in ut and "--satt" in ut


def test_gallande_projekttoken_ger_gront_utan_att_synas(api, fil, capsys):
    railway_token.skriv_rad(fil, "RAILWAY_PROJECT_TOKEN", PROJEKT)
    assert railway_token.visa(fil) == 0
    ut = capsys.readouterr().out
    assert "projekttoken, projektet brave-passion, miljön main" in ut
    assert PROJEKT not in ut and "sha256" in ut


def test_token_pa_fel_rad_pekas_ut(api, fil, capsys):
    """En kontotoken på projektraden avvisas på varje fråga och ser ut som en död token."""
    railway_token.skriv_rad(fil, "RAILWAY_PROJECT_TOKEN", KONTO)
    assert railway_token.visa(fil) == 1
    ut = capsys.readouterr().out
    assert "FEL RAD" in ut and "RAILWAY_TOKEN" in ut and KONTO not in ut


def test_projekttoken_for_ett_annat_projekt_ar_inte_gron(api, fil, capsys):
    api.token[PROJEKT]["projekt"] = "ett-annat-projekt"
    railway_token.skriv_rad(fil, "RAILWAY_PROJECT_TOKEN", PROJEKT)
    assert railway_token.visa(fil) == 1
    assert "ETT ANNAT PROJEKT" in capsys.readouterr().out


def test_skrap_pa_raden_skickas_aldrig_till_railway(api, fil, capsys):
    railway_token.skriv_rad(fil, "RAILWAY_PROJECT_TOKEN", "klistrade in en hel mening")
    assert railway_token.visa(fil) == 1
    assert api.anrop == []
    assert "hel mening" not in capsys.readouterr().out


# --- läs dolt, mät, skriv --------------------------------------------------
def test_projekttokenen_skrivs_pa_projektraden(api, fil, monkeypatch, capsys):
    _terminal(monkeypatch, f"  {PROJEKT}\n")
    fore = fil.read_bytes()
    assert railway_token.satt(fil, ersatt=False) == 0
    assert railway_token.las_rad(fil, "RAILWAY_PROJECT_TOKEN") == PROJEKT
    assert railway_token.las_rad(fil, "RAILWAY_TOKEN") is None
    assert fil.read_bytes().startswith(fore)
    ut = capsys.readouterr().out
    assert "KLART: RAILWAY_PROJECT_TOKEN tillagd" in ut and PROJEKT not in ut


def test_avvisad_token_skrivs_aldrig(api, fil, monkeypatch, capsys):
    """Det gamla skriptet skrev den, med raden "OK: token verifierad"."""
    _terminal(monkeypatch, DOD)
    fore = fil.read_bytes()
    assert railway_token.satt(fil, ersatt=False) == 1
    assert fil.read_bytes() == fore
    ut = capsys.readouterr().out
    assert "Inget skrevs" in ut and DOD not in ut


def test_kontotokenen_skrivs_pa_kontoraden_och_byter_ut_en_dod(api, fil, monkeypatch, capsys):
    railway_token.skriv_rad(fil, "RAILWAY_TOKEN", DOD)
    _terminal(monkeypatch, KONTO)
    assert railway_token.satt(fil, ersatt=False) == 0
    assert railway_token.las_rad(fil, "RAILWAY_TOKEN") == KONTO
    assert railway_token.las_rad(fil, "RAILWAY_PROJECT_TOKEN") is None
    ut = capsys.readouterr().out
    assert "inte längre godkänner" in ut and "når mer än main" in ut
    assert KONTO not in ut and DOD not in ut


def test_en_dod_projekttoken_far_inte_skugga_den_nya_kontotokenen(api, fil, monkeypatch, capsys):
    """Skripten tar projektraden före kontoraden. En död token där skickas ändå, och den nya används aldrig."""
    railway_token.skriv_rad(fil, "RAILWAY_PROJECT_TOKEN", DOD)
    _terminal(monkeypatch, KONTO)
    assert railway_token.satt(fil, ersatt=False) == 0
    assert railway_token.las_rad(fil, "RAILWAY_TOKEN") == KONTO
    assert railway_token.las_rad(fil, "RAILWAY_PROJECT_TOKEN") == ""
    monkeypatch.setattr(railway, "REPO_ROOT", fil.parent)
    assert railway.auktorisering() == ("RAILWAY_TOKEN", {"Authorization": f"Bearer {KONTO}"})
    ut = capsys.readouterr().out
    assert "är tömd" in ut and DOD not in ut and KONTO not in ut


def test_en_token_som_inte_gick_att_mata_ar_inte_en_dod_token(api, fil, monkeypatch, capsys):
    """Ett nätfel är inget nej. En token som kanske gäller varken töms eller skrivs över på en gissning."""
    api.token[DOD] = {"slag": "projekt", "projekt": railway_token.PROJEKT_ID, "miljo": MAIN}  # gäller, men nätet strular
    api.natfel_for = {DOD}
    railway_token.skriv_rad(fil, "RAILWAY_PROJECT_TOKEN", DOD)
    _terminal(monkeypatch, KONTO)
    assert railway_token.satt(fil, ersatt=False) == 0
    assert railway_token.las_rad(fil, "RAILWAY_PROJECT_TOKEN") == DOD, "en omätt token tömdes"
    assert "inte gick att mäta" in capsys.readouterr().out

    # Samma sak på raden som den nya tokenen själv ska till.
    railway_token.skriv_rad(fil, "RAILWAY_TOKEN", TEAM)
    api.natfel_for = {TEAM}
    fore = fil.read_bytes()
    assert railway_token.satt(fil, ersatt=False) == 1
    assert fil.read_bytes() == fore
    ut = capsys.readouterr().out
    assert "gick inte att mäta" in ut and TEAM not in ut and KONTO not in ut


def test_en_gallande_projekttoken_ror_inte_och_det_sags_ut(api, fil, monkeypatch, capsys):
    railway_token.skriv_rad(fil, "RAILWAY_PROJECT_TOKEN", PROJEKT)
    _terminal(monkeypatch, KONTO)
    assert railway_token.satt(fil, ersatt=False) == 0
    assert railway_token.las_rad(fil, "RAILWAY_PROJECT_TOKEN") == PROJEKT
    assert "Skripten använder den" in capsys.readouterr().out


def test_en_miljovariabel_som_gar_fore_filen_sags_ut(api, fil, monkeypatch, capsys):
    railway_token.skriv_rad(fil, "RAILWAY_PROJECT_TOKEN", PROJEKT)
    monkeypatch.setenv("RAILWAY_PROJECT_TOKEN", KONTO)
    railway_token.visa(fil)
    ut = capsys.readouterr().out
    assert "miljövariabeln med samma namn är satt" in ut and KONTO not in ut and PROJEKT not in ut


def test_en_gallande_token_skrivs_inte_over_utan_ersatt(api, fil, monkeypatch, capsys):
    railway_token.skriv_rad(fil, "RAILWAY_TOKEN", TEAM)
    _terminal(monkeypatch, KONTO)
    assert railway_token.satt(fil, ersatt=False) == 1
    assert railway_token.las_rad(fil, "RAILWAY_TOKEN") == TEAM
    assert "--ersatt" in capsys.readouterr().out
    assert railway_token.satt(fil, ersatt=True) == 0
    assert railway_token.las_rad(fil, "RAILWAY_TOKEN") == KONTO


def test_projekttoken_for_fel_projekt_eller_miljo(api, fil, monkeypatch, capsys):
    _terminal(monkeypatch, PROJEKT)
    api.token[PROJEKT]["miljo"] = DEVELOPMENT
    assert railway_token.satt(fil, ersatt=False) == 0
    assert "inte main" in capsys.readouterr().out
    api.token[PROJEKT]["projekt"] = "ett-annat-projekt"
    fore = fil.read_bytes()
    assert railway_token.satt(fil, ersatt=True) == 1
    assert fil.read_bytes() == fore


@pytest.mark.parametrize("inklistrat", ["", "   ", "två ord", "rad1\nrad2", "kort", "x" * 201, "tecken<>som-inte-hör-dit"])
def test_det_som_inte_ser_ut_som_en_token_skickas_aldrig(api, fil, monkeypatch, capsys, inklistrat):
    _terminal(monkeypatch, inklistrat)
    fore = fil.read_bytes()
    assert railway_token.satt(fil, ersatt=False) == 2
    assert api.anrop == [] and fil.read_bytes() == fore
    ut = capsys.readouterr().out
    assert inklistrat.strip() == "" or inklistrat.strip() not in ut


def test_utan_terminal_lases_ingenting(api, fil, monkeypatch, capsys):
    """Utan terminal läser getpass MED eko. Då hellre ingen läsning alls."""

    class _Ror:
        def isatty(self) -> bool:
            return False

    def _far_inte_anropas(_fraga=""):
        raise AssertionError("getpass anropades utan terminal")

    monkeypatch.setattr(railway_token.sys, "stdin", _Ror())
    monkeypatch.setattr(railway_token.getpass, "getpass", _far_inte_anropas)
    fore = fil.read_bytes()
    assert railway_token.satt(fil, ersatt=False) == 2
    assert fil.read_bytes() == fore and api.anrop == []
    assert "eget terminalfönster" in capsys.readouterr().out


# --- var filen ligger ------------------------------------------------------
def test_i_en_worktree_galler_huvudkatalogens_fil(tmp_path, monkeypatch):
    """Filen är gitignorerad och följer inte med. En nyckel som skrivs i worktreen
    försvinner när den städas bort, och ingen annan katalog ser den."""
    huvud = tmp_path / "repo"
    worktree = huvud / ".claude" / "worktrees" / "k1"
    (huvud / ".git" / "worktrees" / "k1").mkdir(parents=True)
    worktree.mkdir(parents=True)
    (worktree / ".git").write_text(f"gitdir: {(huvud / '.git' / 'worktrees' / 'k1').as_posix()}\n", encoding="utf-8")
    monkeypatch.setattr(railway, "REPO_ROOT", worktree)
    assert railway.env_deploy() == huvud / ".env.deploy"

    (huvud / ".env.deploy").write_text(f"RAILWAY_PROJECT_TOKEN={PROJEKT}\n", encoding="utf-8")
    monkeypatch.delenv("RAILWAY_PROJECT_TOKEN", raising=False)
    assert railway._hemlighet("RAILWAY_PROJECT_TOKEN") == PROJEKT

    # En egen fil i worktreen gäller om den finns.
    (worktree / ".env.deploy").write_text("RAILWAY_PROJECT_TOKEN=\n", encoding="utf-8")
    assert railway.env_deploy() == worktree / ".env.deploy"


def test_i_ett_vanligt_repo_galler_repots_egen_fil(tmp_path, monkeypatch):
    (tmp_path / ".git").mkdir()
    monkeypatch.setattr(railway, "REPO_ROOT", tmp_path)
    assert railway.env_deploy() == tmp_path / ".env.deploy"
    (tmp_path / ".git").rmdir()
    assert railway.env_deploy() == tmp_path / ".env.deploy"


def test_det_gamla_namnet_gar_till_det_nya_skriptet():
    """`keys.py --set-railway-token` kör filen. Den får inte bära en egen, avvikande väg."""
    kalla = (ROOT / "scripts" / "set_railway_token.py").read_text(encoding="utf-8")
    assert 'railway_token.main(["--satt", *sys.argv[1:]])' in kalla
    assert "getpass" not in kalla and "urlopen" not in kalla
