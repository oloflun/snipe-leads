"""Tidsmaskinsprovet (scripts/ka_tidsmaskin.py, planen 2026-12-13, uppgift 1.10).

Skriptet körs mot en påhittad lista i en tillfällig katalog. Ingenting startas hos GitHub:
torrkörningen går genom samma köraren som `--kor`, med anropen besvarade här.
"""

from __future__ import annotations

import importlib.util
import json
import sys
from pathlib import Path

import httpx
import pytest

ROOT = Path(__file__).resolve().parents[1]
SKRIPT = ROOT / "scripts" / "ka_tidsmaskin.py"


def _modul():
    spec = importlib.util.spec_from_file_location("ka_tidsmaskin", SKRIPT)
    modul = importlib.util.module_from_spec(spec)
    sys.modules["ka_tidsmaskin"] = modul
    spec.loader.exec_module(modul)
    return modul


tm = _modul()

BAS = "a" * 40
RATTNING = "b" * 40
UNDERLAG = {"steg": "1. Öppna sidan. 2. Tryck på Spara.", "vantat": "Att det sparas.", "faktiskt": "Ingenting händer.",
            "kategori": "granssnitt", "granssnitt": "Snajp CRM", "sidnamn": "Översikt"}
RADER = [
    {"arende": "F-0001", "bas": BAS, "rattning": RATTNING, "underlag": UNDERLAG,
     "prov": ["lib/crm/exempel.test.ts", "snajp-support/tests/ka/test_exempel.py"]},
    {"arende": "F-0002", "bas": "c" * 40, "rattning": "d" * 40, "underlag": UNDERLAG,
     "prov": ["tests/test_exempel.py"]},
]


def lista(tmp_path: Path, rader=RADER) -> Path:
    fil = tmp_path / "tidsmaskin.json"
    fil.write_text(json.dumps(rader, ensure_ascii=False), encoding="utf-8")
    return fil


def test_torrkorningen_skriver_uppdraget_och_kommandona_och_startar_inget(tmp_path, capsys, monkeypatch):
    monkeypatch.delenv("KA_KORAR_NYCKEL", raising=False)
    assert tm.main([str(lista(tmp_path)), "--korar-repo", "exempel/korare"]) == 0
    ut = capsys.readouterr().out
    plan = tm.planera(tm.las_lista(lista(tmp_path)), korar_repo="exempel/korare")
    forsta = plan[0]
    # Uppdraget är exakt det köraren skulle skicka till koda.yml (planens kontrakt).
    assert forsta.uppdrag == {
        "korning": forsta.korning, "arende": "F-0001", "varv": 1, "bas": BAS, "underlag": UNDERLAG,
        "svarspaket": None, "granskarens_skal": [], "tak": {"steg": 150, "kostnad_usd": 13.63},
    }
    assert forsta.indata == {"korning": forsta.korning, "uppdrag": json.dumps(forsta.uppdrag, ensure_ascii=False)}
    # Kommandot hämtar agentens ändringsfil, lägger den på basen, tar den riktiga rättningens prov
    # och kör dem.
    k = forsta.kommandon
    assert any("gh run download" in c and f"--name kodning-{forsta.korning}" in c
               and "--repo exempel/korare" in c for c in k)
    assert any(f"git worktree add --detach" in c and c.endswith(BAS) for c in k)
    assert any("apply --index" in c and "andring.patch" in c for c in k)
    assert any(f"checkout {RATTNING} -- lib/crm/exempel.test.ts snajp-support/tests/ka/test_exempel.py" in c for c in k)
    assert any("node --test lib/crm/exempel.test.ts" in c for c in k)
    assert any("snajp-support" in c and "python -m pytest" in c and "tests/ka/test_exempel.py" in c
               and "snajp-support/tests" not in c for c in k)
    andra = plan[1].kommandon
    assert any("python -m pytest" in c and "tests/test_exempel.py" in c for c in andra)
    assert not any("node --test" in c or "npm ci" in c for c in andra)
    # Allt står i utskriften, och ingenting startades.
    for text in (forsta.korning, plan[1].korning, "F-0001", "F-0002", "node --test", "skulle startas"):
        assert text in ut


def test_indata_skriver_en_fil_per_korning_som_gh_tar_pa_stdin(tmp_path, capsys):
    """`--indata` skriver exakt det köraren skulle skicka till koda.yml, med tidsmaskinens id, så
    att körningen för hand startas med `gh workflow run koda.yml --json < fil` och koda.yml:s kontroll
    att uppdragets korning är körningens id håller."""
    katalog = tmp_path / "indata"
    assert tm.main([str(lista(tmp_path)), "--korar-repo", "exempel/korare", "--indata", str(katalog)]) == 0
    ut = capsys.readouterr().out
    plan = tm.planera(tm.las_lista(lista(tmp_path)), korar_repo="exempel/korare")
    for p in plan:
        fil = katalog / f"{p.korning}.json"
        data = json.loads(fil.read_text(encoding="utf-8"))
        assert data == p.indata and set(data) == {"korning", "uppdrag"}
        assert json.loads(data["uppdrag"])["korning"] == data["korning"] == p.korning
        assert (f"gh workflow run koda.yml --repo exempel/korare --ref main --json < "
                f"{(katalog / f'{p.korning}.json').as_posix()}") in ut
    assert "Git Bash" in ut


def test_indata_far_inte_ligga_i_repot(tmp_path, capsys):
    assert tm.main([str(lista(tmp_path)), "--indata", str(ROOT / "tidsmaskin-indata")]) == 2
    assert not (ROOT / "tidsmaskin-indata").exists()


def test_korningens_id_ar_detsamma_varje_gang_sa_att_en_omstart_inte_ger_tva_korningar(tmp_path):
    rader = tm.las_lista(lista(tmp_path))
    a = [p.korning for p in tm.planera(rader, korar_repo="exempel/korare")]
    b = [p.korning for p in tm.planera(rader, korar_repo="exempel/korare")]
    assert a == b and len(set(a)) == 2
    assert all(len(k) == 32 and int(k, 16) >= 0 for k in a)


def test_kor_startar_genom_koraren_med_nyckeln_ur_miljon(tmp_path, monkeypatch, capsys):
    nyckel = "pahittad-nyckel-som-aldrig-skrivs-ut"
    monkeypatch.setenv("KA_KORAR_REPO", "exempel/korare")
    monkeypatch.setenv("KA_KORAR_NYCKEL", nyckel)
    starter: list[dict] = []

    def svara(req: httpx.Request) -> httpx.Response:
        assert req.headers["Authorization"] == f"Bearer {nyckel}"
        if req.method == "POST":
            assert req.url.path == "/repos/exempel/korare/actions/workflows/koda.yml/dispatches"
            starter.append(json.loads(req.content))
            return httpx.Response(200, json={"workflow_run_id": 7})
        return httpx.Response(200, json={"total_count": 0, "workflow_runs": []})

    assert tm.main([str(lista(tmp_path)), "--kor"], transport=httpx.MockTransport(svara)) == 0
    plan = tm.planera(tm.las_lista(lista(tmp_path)), korar_repo="exempel/korare")
    assert [s["inputs"] for s in starter] == [p.indata for p in plan]
    assert all(s["ref"] == "main" for s in starter)
    assert nyckel not in capsys.readouterr().out


def test_kor_utan_nyckel_startar_ingenting(tmp_path, monkeypatch, capsys):
    monkeypatch.setenv("KA_KORAR_REPO", "exempel/korare")
    monkeypatch.delenv("KA_KORAR_NYCKEL", raising=False)

    def svara(req: httpx.Request) -> httpx.Response:  # pragma: no cover - får aldrig anropas
        raise AssertionError("inget anrop utan nyckel")

    assert tm.main([str(lista(tmp_path)), "--kor"], transport=httpx.MockTransport(svara)) == 2
    assert "KA_KORAR_NYCKEL" in capsys.readouterr().err


def test_kor_vagrar_hela_listan_om_en_rad_saknar_underlag(tmp_path, monkeypatch, capsys):
    monkeypatch.setenv("KA_KORAR_REPO", "exempel/korare")
    monkeypatch.setenv("KA_KORAR_NYCKEL", "k")
    rader = [RADER[0], {k: v for k, v in RADER[1].items() if k != "underlag"}]

    def svara(req: httpx.Request) -> httpx.Response:  # pragma: no cover - får aldrig anropas
        raise AssertionError("inget startas när en rad saknar underlag")

    assert tm.main([str(lista(tmp_path, rader)), "--kor"], transport=httpx.MockTransport(svara)) == 2
    assert "F-0002" in capsys.readouterr().err


def test_ett_underlag_som_bar_kunddata_vagras(tmp_path, monkeypatch, capsys):
    """Agenten får bara ett maskat underlag: samma kontroll som dirigentens underlag."""
    monkeypatch.setenv("KA_KORAR_REPO", "exempel/korare")
    monkeypatch.setenv("KA_KORAR_NYCKEL", "k")
    smutsigt = {**UNDERLAG, "faktiskt": "Mejlet till kontakt@exempel.se kom aldrig fram."}

    def svara(req: httpx.Request) -> httpx.Response:  # pragma: no cover - får aldrig anropas
        raise AssertionError("inget startas med kunddata i underlaget")

    rader = [{**RADER[0], "underlag": smutsigt}]
    assert tm.main([str(lista(tmp_path, rader)), "--kor"], transport=httpx.MockTransport(svara)) == 2
    assert "mejladress" in capsys.readouterr().err


@pytest.mark.parametrize("fel", [
    {"arende": "F-0001", "bas": BAS, "rattning": RATTNING},                                     # prov saknas
    {"arende": "F-0001", "bas": BAS, "rattning": RATTNING, "prov": []},                         # inga prov
    {"arende": "F-0001", "bas": "main", "rattning": RATTNING, "prov": ["tests/test_a.py"]},     # basen ingen hash
    {"arende": "F-0001", "bas": BAS, "rattning": BAS, "prov": ["tests/test_a.py"]},             # samma commit
    {"arende": "kund", "bas": BAS, "rattning": RATTNING, "prov": ["tests/test_a.py"]},          # inget ärendenummer
    {"arende": "F-0001", "bas": BAS, "rattning": RATTNING, "prov": ["../ut/test_a.py"]},        # utanför repot
    {"arende": "F-0001", "bas": BAS, "rattning": RATTNING, "prov": ["/tmp/test_a.py"]},         # absolut sökväg
    {"arende": "F-0001", "bas": BAS, "rattning": RATTNING, "prov": ["-rf"]},                    # en flagga
    {"arende": "F-0001", "bas": BAS, "rattning": RATTNING, "prov": ["lib/crm/kalender.ts"]},    # inget prov
    {"arende": "F-0001", "bas": BAS, "rattning": RATTNING, "prov": ["tests/a b.py"]},           # mellanslag
    {"arende": "F-0001", "bas": BAS, "rattning": RATTNING, "prov": ["tests/test_a.py"], "x": 1},  # okänt fält
])
def test_en_rad_utanfor_formen_vagras(tmp_path, fel):
    with pytest.raises(tm.OgiltigLista):
        tm.las_lista(lista(tmp_path, [fel]))


def test_listan_maste_ligga_utanfor_repot():
    """Listan bär veckans riktiga ärenden: den får aldrig hamna i det publika repot."""
    fil = ROOT / "tests" / "fixtures-tidsmaskin-finns-inte.json"
    with pytest.raises(tm.OgiltigLista, match="utanför"):
        tm.las_lista(fil)


def test_skriptet_bar_inga_kundord_och_inget_reponamn():
    text = SKRIPT.read_text(encoding="utf-8")
    # Inga exempel ur riktiga ärenden: inga ärendenummer, inga commits, inga adresser.
    import re

    assert not re.search(r"F-[0-9A-Z]{4}\b", text)
    assert not re.search(r"\b[0-9a-f]{40}\b", text)
    assert not re.search(r"https?://(?!docs\.github\.com)", text)
    assert "oloflun/" not in text
