"""scripts/railway.py — en projekttoken bärs av Project-Access-Token, inte av Authorization.

Antons beslut 2026-11-30 (handoffen § 2.1): Sebbes åtkomst till main är en
Railway-projekttoken, som bara gäller projektet och miljön `main`. Som
`Authorization: Bearer` avvisas den. Här hålls att rätt huvud bär den, att den
går före en kontotoken, att en avvisad projekttoken inte går vidare till
CLI:ts bredare session, och att tokenen aldrig skrivs ut.

    python -m pytest tests/test_railway_projekttoken.py
"""

from __future__ import annotations

import io
import json
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))

import railway  # noqa: E402

PROJEKT = "projekttoken-exempel-0000"
KONTO = "kontotoken-exempel-1111"


class _Svar(io.BytesIO):
    def __enter__(self):
        return self

    def __exit__(self, *_):
        return False


@pytest.fixture
def anrop(monkeypatch, tmp_path):
    """Fångar frågan mot Railway och svarar som API:t. Ingen token i miljön eller i en fil."""
    monkeypatch.delenv("RAILWAY_TOKEN", raising=False)
    monkeypatch.delenv("RAILWAY_PROJECT_TOKEN", raising=False)
    monkeypatch.setattr(railway, "REPO_ROOT", tmp_path)
    fangat: dict = {"svar": {"data": {"ok": True}}, "cli": 0}

    def urlopen(req, timeout=None):
        fangat["huvud"] = {k.lower(): v for k, v in req.header_items()}
        return _Svar(json.dumps(fangat["svar"]).encode())

    def cli(query, variables):
        fangat["cli"] += 1
        return {"data": {"via": "cli"}}

    monkeypatch.setattr(railway.urllib.request, "urlopen", urlopen)
    monkeypatch.setattr(railway, "_gql_cli", cli)
    return fangat


def test_projekttokenen_gar_i_sitt_eget_huvud(anrop, monkeypatch):
    monkeypatch.setenv("RAILWAY_PROJECT_TOKEN", PROJEKT)
    assert railway.gql("query { ok }") == {"ok": True}
    assert anrop["huvud"]["project-access-token"] == PROJEKT
    assert "authorization" not in anrop["huvud"]
    assert anrop["cli"] == 0


def test_kontotokenen_gar_som_bearer_som_forut(anrop, monkeypatch):
    monkeypatch.setenv("RAILWAY_TOKEN", KONTO)
    assert railway.gql("query { ok }") == {"ok": True}
    assert anrop["huvud"]["authorization"] == f"Bearer {KONTO}"
    assert "project-access-token" not in anrop["huvud"]


def test_projekttokenen_gar_fore_kontotokenen(anrop, monkeypatch):
    """Den som fått en avgränsad åtkomst ska inte råka använda en bredare som ligger kvar."""
    monkeypatch.setenv("RAILWAY_TOKEN", KONTO)
    monkeypatch.setenv("RAILWAY_PROJECT_TOKEN", PROJEKT)
    railway.gql("query { ok }")
    assert anrop["huvud"]["project-access-token"] == PROJEKT
    assert "authorization" not in anrop["huvud"]


def test_projekttokenen_lases_ur_env_deploy(anrop, tmp_path):
    (tmp_path / ".env.deploy").write_text(
        f'ANNAT=x\nRAILWAY_PROJECT_TOKEN="{PROJEKT}"\nRAILWAY_TOKEN={KONTO}\n', encoding="utf-8"
    )
    railway.gql("query { ok }")
    assert anrop["huvud"]["project-access-token"] == PROJEKT
    assert railway.load_token() == KONTO


def test_avvisad_projekttoken_gar_aldrig_vidare_till_cli(anrop, monkeypatch, capsys):
    """Projekttokenen är avgränsad till main med flit. CLI:ts session kan nå
    fler miljöer, så en avvisad fråga stannar här, och tokenen skrivs inte ut."""
    monkeypatch.setenv("RAILWAY_PROJECT_TOKEN", PROJEKT)
    anrop["svar"] = {"errors": [{"message": "Not Authorized"}]}
    with pytest.raises(SystemExit) as fel:
        railway.gql("query { ok }")
    assert anrop["cli"] == 0
    utskrift = str(fel.value) + "".join(capsys.readouterr())
    assert "RAILWAY_PROJECT_TOKEN avvisades" in utskrift
    assert PROJEKT not in utskrift


def test_en_aterkallad_projekttoken_far_samma_besked(anrop, monkeypatch, capsys):
    """Railway säger "Project Token not found" om en projekttoken som inte finns (uppmätt
    2026-11-30), inte "Not Authorized". Också det är ett nej till tokenen, inte ett fel i frågan."""
    monkeypatch.setenv("RAILWAY_PROJECT_TOKEN", PROJEKT)
    anrop["svar"] = {"errors": [{"message": "Project Token not found"}]}
    with pytest.raises(SystemExit) as fel:
        railway.gql("query { ok }")
    assert anrop["cli"] == 0
    assert "RAILWAY_PROJECT_TOKEN avvisades" in str(fel.value) and PROJEKT not in str(fel.value)


def test_avvisad_kontotoken_gar_genom_cli_som_forut(anrop, monkeypatch, capsys):
    monkeypatch.setenv("RAILWAY_TOKEN", KONTO)
    anrop["svar"] = {"errors": [{"message": "Not Authorized"}]}
    assert railway.gql("query { ok }") == {"via": "cli"}
    assert anrop["cli"] == 1
    assert KONTO not in "".join(capsys.readouterr())


def test_utan_token_gar_fragan_genom_cli(anrop):
    assert railway.auktorisering() is None
    assert railway.gql("query { ok }") == {"via": "cli"}
    assert anrop["cli"] == 1
