"""`scripts/ka_forkontroll.py`: vad som återstår innan agenten slås på, utan att något värde syns.

Alla anrop utåt är ersatta: Railway, gh, git, api:s hälsa och schemaväg, databasen och
motparternas läsprov går mot en påhittad värld i minnet. Inget nätanrop görs.

    python -m pytest tests/test_ka_forkontroll.py -q
"""

from __future__ import annotations

import json
import re
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))

import ka_forkontroll as kf  # noqa: E402
import ka_lage as kl  # noqa: E402
from releasens_migrationer import repots_versioner  # noqa: E402

REPO = kf.REPO
KORAR = "hemlig-agare/hemligt-korar-repo"
API_URL = "https://api-hemlig-adress.exempel.test"


def _hemligt(namn: str) -> str:
    return f"VARDE-{namn}-0123456789abcdef0123456789abcdef"


def api_vars() -> dict[str, str]:
    return {
        "KA_KORAR_REPO": KORAR,
        "KA_KORAR_NYCKEL": _hemligt("korarnyckel"),
        "KA_GITHUB_REPO": "hemlig-agare/hemligt-publikt-repo",
        "KA_RAILWAY_PROJEKT": "12345678-90ab-cdef-1234-567890abcdef",
        "KA_RAILWAY_NYCKEL": _hemligt("railwaynyckel"),
        "KA_APPENS_URSPRUNG": "https://app.hemlig-ursprung.exempel.test",
        "GRANSKARE_URL": "http://hemlig-granskare.railway.internal:8080",
        "GRANSKARE_NYCKEL": _hemligt("granskarnyckel"),
        "HJALP_LAGESBILD_NYCKEL": _hemligt("lagesbild"),
        "SCHEMA_LASNYCKEL": _hemligt("schemanyckel"),
        "MEJLINGANG_BETRODDA": "hemlig-server.exempel.test",
        "SNAJP_SUPPORTADRESS": "Hemlig <hemlig-support@exempel.test>",
    }


def web_vars() -> dict[str, str]:
    return {"SNAJP_KEY_SNAJP_HJALP": _hemligt("hjalpnyckel"),
            "NEXT_PUBLIC_KA_FORHANDS_MONSTER": "https://hemligt-monster-[0-9a-f]{12}"}


def fangst_vars() -> dict[str, str]:
    return {"GRANSKARE_VARD": "https://app.hemlig-vard.exempel.test",
            "GRANSKARE_NYCKEL": _hemligt("granskarnyckel"), "PORT": "8080"}


class Varld(kf.Kallor):
    """En påhittad omvärld där allt är klart. Proven ändrar det de prövar."""

    def __init__(self) -> None:
        self.api, self.web, self.fangst = api_vars(), web_vars(), fangst_vars()
        self.avbild = kl.AVBILD
        self.railway_fel: BaseException | None = None
        self.env_deploy = True
        self.gh_inloggad = True
        self.korar_finns = True
        self.korar_miljoer = True
        self.korar_repohemligheter: set[str] = set()
        self.markorer_finns = True
        self.compare = {"status": "behind", "ahead": 0}
        self.korda = set(repots_versioner())
        self.halsa = (200, json.dumps({"storage": "postgres"}))
        self.publika_miljoer = True
        self.skydd = True
        self.motparter_ok = True
        self.anrop: list[list[str]] = []

    # Railway, api och git
    def railway(self, env):
        if self.railway_fel:
            raise self.railway_fel
        return kf.RailwayLage(api=dict(self.api), web=dict(self.web),
                              fangst=None if self.fangst is None else dict(self.fangst),
                              fangst_namn=kl.FANGSTTJANST[env], avbild=self.avbild, api_url=API_URL)

    def env_deploy_finns(self):
        return self.env_deploy

    def env_url(self, env):
        return None

    def http(self, url):
        assert url == API_URL + "/health/ready"
        return self.halsa

    def schema(self, bas, nyckel):
        assert bas == API_URL and nyckel == _hemligt("schemanyckel")
        return set(self.korda)

    def databas(self, env):
        return kl.bedom_migrationer(set(self.korda), sorted(repots_versioner()))

    def motparter(self, api):
        return [kl.Rad("m", "körar-repots koda.yml på main", "ja" if self.motparter_ok else "nej, 401",
                       self.motparter_ok)]

    def git(self, *args):
        if args == ("rev-parse", "HEAD"):
            return 0, "a" * 40
        if args == ("rev-parse", "--abbrev-ref", "HEAD"):
            return 0, "ka/bygget"
        return 1, "okänt"

    # gh
    def gh(self, args):
        self.anrop.append(list(args))
        if args[:2] == ["auth", "status"]:
            return (0, "", "") if self.gh_inloggad else (1, "", "You are not logged into any GitHub hosts.")
        assert self.gh_inloggad, f"gh anropades utan inloggning: {args}"
        if args[0] == "pr":
            return 0, json.dumps([{"number": 149}]), ""
        if args[0] == "secret":
            repo = args[args.index("--repo") + 1]
            miljo = args[args.index("--env") + 1] if "--env" in args else None
            return 0, json.dumps([{"name": n} for n in sorted(self._hemligheter(repo, miljo))]), ""
        vag = args[1]
        if vag.startswith(f"repos/{REPO}/contents/"):
            return (0, "sha", "") if self.markorer_finns else (1, "", "gh: Not Found (HTTP 404)")
        if vag.startswith(f"repos/{REPO}/compare/"):
            return 0, json.dumps(self.compare), ""
        if vag == f"repos/{REPO}/rules/branches/development":
            return 0, json.dumps(self._skyddet()), ""
        if vag.startswith(f"repos/{REPO}/environments/"):
            return self._miljo(vag.removeprefix(f"repos/{REPO}/environments/"), self.publika_miljoer,
                               dict(kf.cih.MILJOER))
        if vag == f"repos/{KORAR}":
            if not self.korar_finns:
                return 1, "", f"gh: Not Found (HTTP 404) https://api.github.com/repos/{KORAR}"
            return 0, json.dumps({"privat": True, "gren": "main"}), ""
        if vag.startswith(f"repos/{KORAR}/contents/"):
            return 0, "sha", ""
        if vag.startswith(f"repos/{KORAR}/environments/"):
            return self._miljo(vag.removeprefix(f"repos/{KORAR}/environments/"), self.korar_miljoer,
                               {m: "main" for m in kf.KORAR_MILJOER})
        raise AssertionError(f"oväntat anrop: {args}")

    def _miljo(self, rest, finns, grenar):
        namn, _, policyer = rest.partition("/")
        if not finns or namn not in grenar:
            return 1, "", "gh: Not Found (HTTP 404)"
        if policyer:
            return 0, json.dumps({"branch_policies": [{"name": grenar[namn], "type": "branch"}]}), ""
        return 0, json.dumps({"deployment_branch_policy": {"custom_branch_policies": True}}), ""

    def _hemligheter(self, repo, miljo):
        if repo == KORAR:
            if miljo is None:
                return self.korar_repohemligheter
            return {kf.KORAR_MILJOER[miljo]} if self.korar_miljoer else set()
        alla = set(kf.cih.FORDELNING)
        if miljo is None:
            return alla
        plan, _ = kf.cih.fordelning(alla)
        return set(plan[miljo]) if self.publika_miljoer else set()

    def _skyddet(self):
        if not self.skydd:
            return []
        return [{"type": t} for t in ("deletion", "non_fast_forward", "pull_request")] + [
            {"type": "required_status_checks",
             "parameters": {"required_status_checks": [{"context": c} for c in kf.SKYDDETS_KONTROLLER]}}]


def kor(varld: Varld, capsys, *flaggor: str, env: str = "development") -> tuple[int, str]:
    kod = kf.main(["--env", env, *flaggor], varld)
    ut = capsys.readouterr()
    text = ut.out + ut.err
    hemliga = [v for v in [*varld.api.values(), *varld.web.values(), *(varld.fangst or {}).values(),
                           KORAR, API_URL] if len(v) >= 6]
    for v in hemliga:
        assert v not in text, "ett värde syns i utskriften"
    assert not re.search(r"VARDE-|hemlig-|hemligt-|-hemlig", text), "ett värde syns i utskriften"
    return kod, text


def rader(text: str, utfall: str) -> list[str]:
    return [r for r in text.splitlines() if r.startswith(utfall + " ")]


def test_allt_klart_ger_slutkod_noll(capsys):
    kod, text = kor(Varld(), capsys)
    assert kod == 0
    assert rader(text, kf.SAKNAS) == [] and rader(text, kf.OLAST) == []
    assert len(rader(text, kf.KLART)) == 13
    assert "Det här återstår, i ordning:\n  Inget." in text
    assert "Redo för påslagningens första steg" in text


def test_inget_klart(capsys):
    v = Varld()
    v.api, v.web, v.fangst = {"SCHEMA_LASNYCKEL": _hemligt("schemanyckel")}, {}, None
    v.markorer_finns, v.compare, v.korda = False, {"status": "ahead", "ahead": 7}, set()
    v.halsa = (503, "")
    v.korar_finns, v.publika_miljoer, v.skydd = False, False, False
    kod, text = kor(v, capsys, "--korar-repo", KORAR)
    assert kod == 1
    assert rader(text, kf.KLART) == ["KLART              (c) Brytarna"]
    assert rader(text, kf.OLAST) == []
    for kod_ in "abcdef":
        assert any(f"({kod_})" in r for r in rader(text, kf.SAKNAS)), kod_
    assert "Inte redo för påslagningens första steg" in text
    # Listan står i påslagningens ordning: miljöerna och migrationerna före ihopslagningen.
    lista = text.split("Det här återstår, i ordning:")[1].split("Läses inte härifrån")[0]
    assert lista.index("driftmiljöer") < lista.index("migrationerna") < lista.index("Slå ihop")
    assert "7 commits i den lokala grenen saknas i development" in text


def test_korar_repot_saknas_fäller_inte_slutkoden(capsys):
    v = Varld()
    v.korar_finns = False
    kod, text = kor(v, capsys)
    assert kod == 0
    [rad] = rader(text, kf.SAKNAS)
    assert "(d)" in rad and "finns inte hos GitHub" in text
    assert 'gh repo create "$KORAR_REPOT" --private' in text
    assert not any(a[1].startswith(f"repos/{KORAR}/") for a in v.anrop if len(a) > 1 and a[0] == "api")


def test_korar_repots_reserv_raknas_som_klar(capsys):
    v = Varld()
    v.korar_miljoer, v.korar_repohemligheter = False, set(kf.KORAR_MILJOER.values())
    kod, text = kor(v, capsys)
    assert kod == 0 and rader(text, kf.SAKNAS) == []
    assert "ka-agent: reserven, ANTHROPIC_API_KEY satt på reponivå" in text
    assert "reserven är oprövad" in text


def test_korar_repots_miljo_utan_hemlighet(capsys):
    v = Varld()
    v.korar_miljoer = False
    kod, text = kor(v, capsys)
    assert kod == 0
    assert "Skapa miljön ka-agent med grenregeln main" in text


def test_en_for_kort_nyckel(capsys):
    v = Varld()
    v.api["HJALP_LAGESBILD_NYCKEL"] = "VARDE-kort"
    kod, text = kor(v, capsys)
    assert kod == 0
    assert "api: HJALP_LAGESBILD_NYCKEL satt, för kort (minst 32 tecken)" in text
    [rad] = rader(text, kf.SAKNAS)
    assert "Hjälpen och lägesbilden" in rad
    assert "python scripts/railway_hemlighet.py --namn HJALP_LAGESBILD_NYCKEL --env development --apply" in text


def test_en_felformad_oppen_variabel_namnges_utan_varde(capsys):
    v = Varld()
    v.api["KA_KORAR_REPO"] = "VARDE-utan-snedstreck"
    kod, text = kor(v, capsys, "--korar-repo", KORAR)
    assert "api: KA_KORAR_REPO satt, men ska vara ägare/namn" in text


def test_kallor_som_inte_gar_att_na(capsys):
    v = Varld()
    v.railway_fel = SystemExit("RAILWAY_TOKEN saknas eller avvisades, och Railways CLI finns inte.")
    v.env_deploy, v.gh_inloggad = False, False
    kod, text = kor(v, capsys)
    assert kod == 1
    olasta = rader(text, kf.OLAST)
    assert {r.split("(")[1][0] for r in olasta} == set("abcdef")
    assert "ingen .env.deploy" in text and "gh är inte inloggad" in text
    assert "--korar-repo" in text and "--api-url" in text
    assert [a for a in v.anrop if a[:2] != ["auth", "status"]] == []


def test_ett_undantag_hos_railway_kraschar_inte(capsys):
    v = Varld()
    v.railway_fel = RuntimeError("GraphQL-fel")
    kod, text = kor(v, capsys, "--api-url", API_URL, "--korar-repo", KORAR)
    assert kod == 1  # migrationerna går inte att läsa utan api:s schemanyckel
    assert "Railway gick inte att läsa (RuntimeError)" in text
    assert "(b) Migrationerna" in [r for r in rader(text, kf.OLAST) if "(b)" in r][0]


def test_okorda_migrationer_faller_slutkoden(capsys):
    v = Varld()
    v.korda = {x for x in v.korda if not x.startswith("20261215130000")}
    kod, text = kor(v, capsys)
    assert kod == 1
    assert "20261215130000_227_ka_varv_slutkontroll" in text
    assert "python scripts/railway_migrate.py --env development" in text


def test_databasen_lases_bara_med_flaggan(capsys):
    v = Varld()
    v.api.pop("SCHEMA_LASNYCKEL")
    kod, text = kor(v, capsys)
    assert kod == 1 and "SCHEMA_LASNYCKEL är inte satt på api" in text
    kod, text = kor(v, capsys, "--databas")
    assert kod == 0


def test_lokal_commit_som_inte_ar_pushad(capsys, monkeypatch):
    v = Varld()
    orig = v.gh

    def gh(args):
        if len(args) > 1 and args[1].startswith(f"repos/{REPO}/compare/"):
            return 1, "", "gh: Not Found (HTTP 404)"
        return orig(args)

    monkeypatch.setattr(v, "gh", gh)
    kod, text = kor(v, capsys)
    assert kod == 1
    assert "finns inte hos GitHub (inte pushad)" in text
    assert "git push origin ka/bygget, och slå sedan ihop ändringsbegäran #149" in text


def test_en_ihopslagning_med_squash_faller_inte_kontrollen(capsys, monkeypatch):
    """Efter en squash finns den lokala grenens commit aldrig i grenen. Markörfilerna avgör då,
    så länge ingen ändringsbegäran från grenen står öppen. Med en öppen ändringsbegäran saknas koden."""
    v = Varld()
    v.compare = {"status": "diverged", "ahead": 190}
    kod, text = kor(v, capsys)
    assert kod == 1 and "190 commits i den lokala grenen saknas" in text
    orig = v.gh
    monkeypatch.setattr(v, "gh", lambda args: (0, "[]", "") if args[0] == "pr" else orig(args))
    kod, text = kor(v, capsys)
    assert kod == 0 and "väntat efter en ihopslagning med squash" in text


def test_halv_paslagning_syns(capsys):
    v = Varld()
    v.api["KA_PA"] = "true"
    v.web["GRANSKARE_PA"] = "1"
    kod, text = kor(v, capsys)
    assert kod == 0
    [rad] = rader(text, kf.SAKNAS)
    assert "halv påslagning" in rad
    assert "KA_PA är på men KA_POLL_SEKUNDER" in text and "GRANSKARE_PA är på i en tjänst" in text
    assert "på: api KA_PA, web GRANSKARE_PA" in text


def test_ett_varde_skrivs_aldrig_ut(capsys, monkeypatch):
    """Fäller skriptet om ett värde någonsin når utskriften, också i felvägarna: varje rad som
    skrivs ut prövas mot alla påhittade värden, och mot värdenas gemensamma märke."""
    v = Varld()
    v.api.update({"KA_PA": "true", "KA_POLL_SEKUNDER": "60", "HJALP_LAGESBILD_NYCKEL": "VARDE-kort"})
    v.fangst["GRANSKARE_NYCKEL"] = _hemligt("annan")
    v.motparter_ok = False
    v.korar_finns = False
    v.halsa = (500, json.dumps({"storage": _hemligt("lagring")}))
    kor(v, capsys)
    v.railway_fel = SystemExit("Railway avvisade")
    kor(v, capsys, "--korar-repo", KORAR)

    # Provet självt fäller ett skript som skriver ett värde.
    monkeypatch.setattr(kf, "_rad", lambda tjanst, namn, vars_: (True, f"{tjanst}: {namn} {(vars_ or {}).get(namn)}"))
    v.railway_fel = None
    with pytest.raises(AssertionError, match="ett värde syns"):
        kor(v, capsys)


def test_main_laser_drift_main_och_release_som_steg(capsys):
    v = Varld()
    v.publika_miljoer = False
    kod, text = kor(v, capsys, env="main")
    assert kod == 1
    assert "Release-PR:en development till main" not in text  # koden finns, bara miljön saknas
    assert "drift-main: finns inte" in text
    assert "python scripts/ci_hemligheter_till_miljoer.py --apply" in text
