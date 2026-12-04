"""scripts/pr_granskning.py undantar inte längre varje bot (planen 2026-12-04 del L3).

Den kodande agenten får en app-identitet som slutar på `[bot]`. Dess ändringsbegäran
ska svara på säkerhets- och AI-frågan som alla andras, och en gren med agentens
prefix undantas aldrig, oavsett vem som öppnat den. Dependabot står kvar som undantag.
"""

from __future__ import annotations

import importlib.util
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SKRIPT = ROOT / "scripts" / "pr_granskning.py"


def _modul():
    spec = importlib.util.spec_from_file_location("pr_granskning", SKRIPT)
    modul = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(modul)
    return modul


def _pr(login: str, gren: str = "fix-x", bas: str = "development", body: str = "Fixar något.") -> dict:
    return {"pull_request": {"user": {"login": login}, "head": {"ref": gren}, "base": {"ref": bas}, "body": body}}


def test_agentens_identitet_undantas_inte():
    pg = _modul()
    for login in ("snajp-kodande-agent[bot]", "claude[bot]", "github-actions[bot]"):
        assert pg.undantag(_pr(login)) is None, login


def test_dependabot_undantas_fortfarande():
    pg = _modul()
    assert pg.undantag(_pr("dependabot[bot]", gren="dependabot/npm_and_yarn/x"))


def test_agentens_gren_undantas_aldrig_inte_ens_av_dependabot_eller_mot_main():
    pg = _modul()
    assert pg.undantag(_pr("dependabot[bot]", gren="ka/f-acde-v1")) is None
    assert pg.undantag(_pr("oloflun", gren="ka/f-acde-v1", bas="main")) is None


def test_agentens_pr_utan_svar_faller_jobbet(tmp_path, monkeypatch):
    pg = _modul()
    handelse = tmp_path / "event.json"
    handelse.write_text(json.dumps(_pr("snajp-kodande-agent[bot]", gren="ka/f-acde-v1")), encoding="utf-8")
    monkeypatch.setenv("GITHUB_EVENT_PATH", str(handelse))
    assert pg.main([]) == 1
