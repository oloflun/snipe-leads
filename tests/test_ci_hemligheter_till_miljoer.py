"""CI:s hemligheter i miljöer, och läsrätt när en ändringsbegäran körs (planen 2026-12-13, steg S3).

Två halvor:

1. `scripts/ci_hemligheter_till_miljoer.py`: skriptet som skapar miljöerna hos GitHub och säger
   vilka hemligheter Anton sätter var. Provet kör det mot ett påhittat `gh` utan nätanrop: utan
   `--apply` ändras ingenting, ett värde finns aldrig i ett kommando, och en repohemlighet tas
   aldrig bort förrän varje miljö den ska till har den.
2. Arbetsflödena under `.github/workflows/`: varje hemlighet de läser står i skriptets fördelning,
   varje jobb som läser en hemlighet ligger i en miljö och bara på grenarna som deployar, och ett
   jobb som kör en ändringsbegärans kod har varken en hemlighet eller skrivrätt.

    python -m pytest tests/test_ci_hemligheter_till_miljoer.py -q
"""

from __future__ import annotations

import json
import re
import sys
from pathlib import Path

import pytest
import yaml

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))

import ci_hemligheter_till_miljoer as ci  # noqa: E402

FLODEN = ROOT / ".github" / "workflows"
HEMLIGHET = re.compile(r"secrets\.([A-Za-z0-9_]+)")

ALLA_I_REPOT = {
    "ENV_DEPLOY", "SCHEMA_LASNYCKEL",
    *(f"RAILWAY_{m}_PG_{f}" for m in ("MAIN", "DEVELOPMENT") for f in ("PASSWORD", "HOST", "PORT")),
}


class FalskGh:
    """Svarar som `gh` på de frågor skriptet ställer och skriver upp varje anrop. Inget nät."""

    def __init__(self, repo: set[str], miljoer: dict[str, dict] | None = None):
        self.repo = set(repo)
        # miljö -> {"regler": set[str] | None (ingen grenregel), "hemligheter": set[str]}
        self.miljoer = miljoer if miljoer is not None else {}
        self.anrop: list[tuple[list[str], str | None]] = []

    def __call__(self, args: list[str], stdin: str | None = None) -> tuple[int, str, str]:
        self.anrop.append((list(args), stdin))
        if args[:2] == ["secret", "list"]:
            if "--env" in args:
                m = args[args.index("--env") + 1]
                if m not in self.miljoer:
                    return 1, "", "HTTP 404: Not Found"
                return 0, json.dumps([{"name": n} for n in sorted(self.miljoer[m]["hemligheter"])]), ""
            return 0, json.dumps([{"name": n} for n in sorted(self.repo)]), ""
        if args[:2] == ["secret", "delete"]:
            self.repo.discard(args[2])
            return 0, "", ""
        if args and args[0] == "api":
            metod = args[args.index("-X") + 1] if "-X" in args else "GET"
            vag = next(a for a in args[1:] if a.startswith("repos/"))
            delar = vag.split("/")
            miljo = delar[4]
            if vag.endswith("/deployment-branch-policies"):
                if miljo not in self.miljoer:
                    return 1, "", "HTTP 404: Not Found"
                if metod == "POST":
                    kropp = json.loads(stdin or "{}")
                    self.miljoer[miljo]["regler"] = (self.miljoer[miljo]["regler"] or set()) | {kropp["name"]}
                    return 0, "{}", ""
                regler = sorted(self.miljoer[miljo]["regler"] or ())
                return 0, json.dumps({"branch_policies": [{"name": r, "type": "branch"} for r in regler]}), ""
            if metod == "PUT":
                m = self.miljoer.setdefault(miljo, {"regler": None, "hemligheter": set()})
                if m["regler"] is None:
                    m["regler"] = set()
                return 0, "{}", ""
            if miljo not in self.miljoer:
                return 1, "", "HTTP 404: Not Found"
            regler = self.miljoer[miljo]["regler"]
            policy = None if regler is None else {"protected_branches": False, "custom_branch_policies": True}
            return 0, json.dumps({"name": miljo, "deployment_branch_policy": policy}), ""
        raise AssertionError(f"oväntat gh-anrop: {args}")

    def andrande(self) -> list[list[str]]:
        """Anropen som ändrar något hos GitHub."""
        ut = []
        for args, _ in self.anrop:
            if args[:2] in (["secret", "delete"], ["secret", "set"]):
                ut.append(args)
            elif args and args[0] == "api" and "-X" in args and args[args.index("-X") + 1] != "GET":
                ut.append(args)
        return ut


def _kor(gh: FalskGh, *flaggor: str, capsys=None) -> tuple[int, str]:
    kod = ci.main(list(flaggor), gh=gh)
    ut = capsys.readouterr().out if capsys else ""
    return kod, ut


# -- fördelningen -------------------------------------------------------------


def test_mains_losenord_bara_i_drift_main():
    plan, _ = ci.fordelning(ALLA_I_REPOT)
    for falt in ("PASSWORD", "HOST", "PORT"):
        assert f"RAILWAY_MAIN_PG_{falt}" in plan["drift-main"]
        assert f"RAILWAY_MAIN_PG_{falt}" not in plan["drift-development"]
        # synk.yml läser båda databaserna och körs bara på main.
        assert f"RAILWAY_DEVELOPMENT_PG_{falt}" in plan["drift-development"]
        assert f"RAILWAY_DEVELOPMENT_PG_{falt}" in plan["drift-main"]
    assert "SCHEMA_LASNYCKEL" in plan["drift-development"]


def test_den_breda_reserven_bara_i_main_nar_de_smala_finns():
    plan, varningar = ci.fordelning(ALLA_I_REPOT)
    assert "ENV_DEPLOY" in plan["drift-main"]
    assert "ENV_DEPLOY" not in plan["drift-development"]
    assert not any("ENV_DEPLOY" in v for v in varningar)


def test_den_breda_reserven_till_development_med_varning_nar_de_smala_saknas():
    plan, varningar = ci.fordelning(ALLA_I_REPOT - {"RAILWAY_DEVELOPMENT_PG_PORT"})
    assert "ENV_DEPLOY" in plan["drift-development"]
    assert any("ENV_DEPLOY" in v for v in varningar)


def test_utan_schemanyckeln_behover_releaskontrollen_mains_losenord_i_development():
    """Releasens kontroll körs på development. Utan SCHEMA_LASNYCKEL går den över databaserna,
    och då måste mains anslutning ligga i drift-development. Skriptet säger det i en varning."""
    plan, varningar = ci.fordelning(ALLA_I_REPOT - {"SCHEMA_LASNYCKEL"})
    assert "RAILWAY_MAIN_PG_PASSWORD" in plan["drift-development"]
    assert any("SCHEMA_LASNYCKEL" in v for v in varningar)
    # De smala finns, så den breda reserven behövs inte i development ens då.
    assert "ENV_DEPLOY" not in plan["drift-development"]


def test_okand_repohemlighet_lamnas_orord_med_varning():
    plan, varningar = ci.fordelning(ALLA_I_REPOT | {"NAGOT_ANNAT"})
    assert all("NAGOT_ANNAT" not in namn for namn in plan.values())
    assert any("NAGOT_ANNAT" in v for v in varningar)


# -- körningen utan --apply ----------------------------------------------------


def test_utan_apply_andras_ingenting(capsys):
    gh = FalskGh(ALLA_I_REPOT)
    kod, ut = _kor(gh, capsys=capsys)
    assert kod == 0
    assert gh.andrande() == []
    assert "drift-development" in ut and "drift-main" in ut
    assert "inget är ändrat" in ut.lower()


def test_kommandona_tar_vardet_pa_stdin_aldrig_som_argument(capsys):
    gh = FalskGh(ALLA_I_REPOT)
    _, ut = _kor(gh, capsys=capsys)
    rader = [r.strip() for r in ut.splitlines() if r.strip().startswith("gh secret set")]
    plan, _ = ci.fordelning(ALLA_I_REPOT)
    assert len(rader) == sum(len(v) for v in plan.values())
    for rad in rader:
        assert re.fullmatch(r"gh secret set [A-Z0-9_]+ --repo \S+ --env drift-(development|main)( < \.env\.deploy)?",
                            rad), rad
        assert "--body" not in rad and " -b" not in rad


@pytest.mark.parametrize("repo", [{"ENV_DEPLOY"}, ALLA_I_REPOT])
def test_env_deploy_ar_en_fil_som_laeses_och_aldrig_klistras_in(capsys, repo):
    """ENV_DEPLOY är hela .env.deploy, många rader. gh:s dolda fråga tar en rad, så filen går in
    med omdirigering i Git Bash. De andra kommandona är enradiga och frågar som förut."""
    _, ut = _kor(FalskGh(repo), capsys=capsys)
    rader = [r.strip() for r in ut.splitlines() if r.strip().startswith("gh secret set")]
    env_rader = [r for r in rader if r.startswith("gh secret set ENV_DEPLOY ")]
    assert env_rader and all(r.endswith(" < .env.deploy") for r in env_rader)
    assert all(not r.endswith("< .env.deploy") for r in rader if r not in env_rader)
    assert "Git Bash" in ut and "aldrig in" in ut


def test_utan_de_smala_sags_att_de_satts_i_repot_forst(capsys):
    _, ut = _kor(FalskGh({"ENV_DEPLOY"}), capsys=capsys)
    assert "gh secret set RAILWAY_DEVELOPMENT_PG_PASSWORD --repo" in ut
    assert "gh secret set SCHEMA_LASNYCKEL --repo" in ut


def test_utan_gh_skrivs_hela_planen_anda(capsys):
    def trasig(args, stdin=None):
        return 1, "", "gh: To get started with GitHub CLI, please run: gh auth login"

    kod = ci.main([], gh=trasig)
    ut = capsys.readouterr().out
    assert kod == 0
    assert "gh secret set RAILWAY_MAIN_PG_PASSWORD" in ut
    assert "gh auth login" in ut


# -- --apply: miljöerna --------------------------------------------------------


def test_apply_skapar_miljoerna_med_sin_enda_gren(capsys):
    gh = FalskGh(ALLA_I_REPOT)
    kod, _ = _kor(gh, "--apply", capsys=capsys)
    assert kod == 0
    assert gh.miljoer["drift-development"]["regler"] == {"development"}
    assert gh.miljoer["drift-main"]["regler"] == {"main"}
    # Värdena sätter Anton själv; skriptet sätter aldrig en hemlighet.
    assert not any(a[:2] == ["secret", "set"] for a in gh.andrande())
    # Ingen repohemlighet tas bort i det här steget.
    assert gh.repo == ALLA_I_REPOT
    # PUT-kroppen går på stdin och slår på grenreglerna.
    put = next(s for a, s in gh.anrop if "-X" in a and a[a.index("-X") + 1] == "PUT")
    assert json.loads(put)["deployment_branch_policy"] == {"protected_branches": False, "custom_branch_policies": True}


def test_apply_tva_ganger_lagger_inte_till_regeln_igen(capsys):
    gh = FalskGh(ALLA_I_REPOT)
    _kor(gh, "--apply", capsys=capsys)
    forsta = len(gh.andrande())
    _kor(gh, "--apply", capsys=capsys)
    assert len(gh.andrande()) == forsta, "andra körningen ska inte ändra något"


def test_en_miljo_som_slapper_in_fler_grenar_fäller(capsys):
    gh = FalskGh(ALLA_I_REPOT, {
        "drift-main": {"regler": {"main", "refs/pull/*/merge"}, "hemligheter": set()},
    })
    kod, ut = _kor(gh, "--apply", capsys=capsys)
    assert kod == 1
    assert "refs/pull/*/merge" in ut


# -- borttagningen av repohemligheterna ---------------------------------------


def test_borttagningen_vagrar_nar_en_miljo_saknar_hemligheten(capsys):
    plan, _ = ci.fordelning(ALLA_I_REPOT)
    miljoer = {m: {"regler": {ci.MILJOER[m]}, "hemligheter": set(n)} for m, n in plan.items()}
    miljoer["drift-main"]["hemligheter"].discard("RAILWAY_MAIN_PG_PASSWORD")
    gh = FalskGh(ALLA_I_REPOT, miljoer)
    kod, ut = _kor(gh, "--ta-bort-repohemligheter", "--apply", capsys=capsys)
    assert kod == 1
    assert "RAILWAY_MAIN_PG_PASSWORD" in gh.repo
    # De som finns i varje sin miljö tas bort.
    assert "RAILWAY_DEVELOPMENT_PG_PASSWORD" not in gh.repo
    assert "RAILWAY_MAIN_PG_PASSWORD" in ut


def test_borttagningen_utan_apply_tar_inte_bort_nagot(capsys):
    plan, _ = ci.fordelning(ALLA_I_REPOT)
    miljoer = {m: {"regler": {ci.MILJOER[m]}, "hemligheter": set(n)} for m, n in plan.items()}
    gh = FalskGh(ALLA_I_REPOT, miljoer)
    kod, ut = _kor(gh, "--ta-bort-repohemligheter", capsys=capsys)
    assert kod == 0
    assert gh.andrande() == []
    assert "gh secret delete ENV_DEPLOY --repo" in ut


def test_borttagningen_vagrar_om_miljons_grenregel_saknas(capsys):
    plan, _ = ci.fordelning(ALLA_I_REPOT)
    miljoer = {m: {"regler": {ci.MILJOER[m]}, "hemligheter": set(n)} for m, n in plan.items()}
    miljoer["drift-development"]["regler"] = None
    gh = FalskGh(ALLA_I_REPOT, miljoer)
    kod, _ = _kor(gh, "--ta-bort-repohemligheter", "--apply", capsys=capsys)
    assert kod == 1
    assert gh.repo == ALLA_I_REPOT


# -- arbetsflödena -------------------------------------------------------------


def _floden() -> dict[str, dict]:
    ut = {}
    for fil in sorted(FLODEN.glob("*.yml")):
        data = yaml.safe_load(fil.read_text(encoding="utf-8"))
        # PyYAML läser nyckeln `on` som True (YAML 1.1).
        data["on"] = data.pop(True, data.get("on"))
        ut[fil.name] = data
    return ut


def _utlosare(flode: dict) -> set[str]:
    on = flode["on"]
    if isinstance(on, str):
        return {on}
    if isinstance(on, list):
        return set(on)
    return set(on)


def _skrivratt(permissions) -> list[str]:
    if permissions in ("write-all",):
        return ["write-all"]
    if not isinstance(permissions, dict):
        return []
    return [k for k, v in permissions.items() if v == "write"]


def test_varje_hemlighet_i_floden_star_i_fordelningen():
    lasta = set()
    for fil in FLODEN.glob("*.yml"):
        lasta |= set(HEMLIGHET.findall(fil.read_text(encoding="utf-8")))
    lasta.discard("GITHUB_TOKEN")
    assert lasta, "inga hemligheter hittade: provet mäter ingenting"
    saknas = sorted(lasta - set(ci.FORDELNING))
    assert not saknas, f"{saknas} läses av ett arbetsflöde men saknas i skriptets fördelning"


def test_varje_jobb_med_hemlighet_ligger_i_en_miljo_och_bara_pa_driftgrenarna():
    for namn, flode in _floden().items():
        for jobb_id, jobb in flode["jobs"].items():
            text = yaml.safe_dump(jobb, allow_unicode=True)
            hemligheter = set(HEMLIGHET.findall(text)) - {"GITHUB_TOKEN"}
            if not hemligheter:
                continue
            miljo = jobb.get("environment")
            assert miljo, f"{namn}:{jobb_id} läser {sorted(hemligheter)} utan att ligga i en miljö"
            villkor = str(jobb.get("if", ""))
            assert "refs/heads/" in villkor, f"{namn}:{jobb_id} saknar villkoret på grenen"
            kandidater = [m for m in ci.MILJOER if m == miljo] or [
                m for m in ci.MILJOER if "${{" in str(miljo) and m.startswith(str(miljo).split("${{")[0])
            ]
            assert kandidater, f"{namn}:{jobb_id} har miljön {miljo!r}, som skriptet inte skapar"
            for h in hemligheter:
                mojliga = ci.mojliga_miljoer(h)
                assert any(m in mojliga for m in kandidater), (
                    f"{namn}:{jobb_id} läser {h} i {kandidater}, men skriptet lägger den i {mojliga}"
                )


def test_inget_jobb_pa_en_andringsbegaran_har_hemlighet_eller_skrivratt():
    for namn, flode in _floden().items():
        utlosare = _utlosare(flode)
        assert "pull_request_target" not in utlosare, f"{namn} körs på pull_request_target"
        if "pull_request" not in utlosare:
            continue
        assert not _skrivratt(flode.get("permissions")), f"{namn} ger skrivrätt på arbetsflödesnivå"
        for jobb_id, jobb in flode["jobs"].items():
            bara_push = "github.event_name == 'push'" in str(jobb.get("if", ""))
            if bara_push:
                continue
            assert not _skrivratt(jobb.get("permissions")), (
                f"{namn}:{jobb_id} kan köras på en ändringsbegäran och har skrivrätt"
            )
            text = yaml.safe_dump(jobb, allow_unicode=True)
            assert not (set(HEMLIGHET.findall(text)) - {"GITHUB_TOKEN"}), (
                f"{namn}:{jobb_id} kan köras på en ändringsbegäran och läser en hemlighet"
            )
            assert "environment" not in jobb, f"{namn}:{jobb_id} ligger i en miljö på en ändringsbegäran"


def test_jobb_med_skrivratt_kors_bara_pa_driftgrenarna():
    for namn, flode in _floden().items():
        for jobb_id, jobb in flode["jobs"].items():
            if not (_skrivratt(jobb.get("permissions")) or _skrivratt(flode.get("permissions"))):
                continue
            villkor = str(jobb.get("if", ""))
            assert "refs/heads/" in villkor or "github.event_name == 'push'" in villkor, (
                f"{namn}:{jobb_id} har skrivrätt men kan startas på vilken gren som helst"
            )


def test_migrera_har_ingen_andringsbegaran_kvar_och_releaskontrollen_finns():
    flode = _floden()["migrera.yml"]
    assert "pull_request" not in _utlosare(flode)
    granska = flode["jobs"]["granska"]
    # Kontrollens namn är det GitHub visar på release-PR:en (samma commit som developments topp).
    assert granska["name"] == "releasens migrationer"
    assert granska["environment"] == "drift-development"
    assert "refs/heads/development" in granska["if"]


def test_synk_ligger_i_drift_main():
    jobb = _floden()["synk.yml"]["jobs"]["synk"]
    assert jobb["environment"] == "drift-main"
    assert "refs/heads/main" in jobb["if"]


def test_verify_ger_lasratt_och_bevakningen_bara_pa_push():
    jobb = _floden()["verify.yml"]["jobs"]
    assert _skrivratt(jobb["verify"]["permissions"]) == []
    bevakning = jobb["bevakning"]
    assert bevakning["if"] == "github.event_name == 'push'"
    assert set(_skrivratt(bevakning["permissions"])) == {"actions", "issues"}
    stegnamn = [s.get("name", "") for s in bevakning["steps"]]
    for namn in ("dödman - har övervakningen gått?", "säkerhetsbevakningens reserv",
                 "dödman - har säkerhetsbevakningen gått?"):
        assert namn in stegnamn
        assert namn not in [s.get("name", "") for s in jobb["verify"]["steps"]]


@pytest.mark.parametrize("fil", ["overvakning.yml", "sakerhetsbevakning.yml"])
def test_bevakningarna_med_arendeskrivning_bara_pa_driftgrenarna(fil):
    flode = _floden()[fil]
    for jobb in flode["jobs"].values():
        assert "refs/heads/development" in jobb["if"] and "refs/heads/main" in jobb["if"]
