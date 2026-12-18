#!/usr/bin/env python3
"""CI:s hemligheter från repot till miljöer hos GitHub (planen 2026-12-13, steg S3).

    python scripts/ci_hemligheter_till_miljoer.py                    # vad som skulle göras, inget ändras
    python scripts/ci_hemligheter_till_miljoer.py --apply            # skapar miljöerna med sin enda gren
    python scripts/ci_hemligheter_till_miljoer.py --ta-bort-repohemligheter            # vad som skulle tas bort
    python scripts/ci_hemligheter_till_miljoer.py --ta-bort-repohemligheter --apply    # efter ihopslagningen

En miljöhemlighet lämnas bara till ett jobb som anger miljön, och miljön tar bara emot grenen i sin
grenregel:

  drift-development   grenen development   migrera.yml (kör, releasens migrationer)
  drift-main          grenen main          migrera.yml (kör), synk.yml

Skriptet kan inte läsa en hemlighets värde (GitHub lämnar aldrig ut det), så det flyttar NAMNEN:
det skapar miljöerna och skriver ett kommando per hemlighet och miljö. Kommandot tar värdet på stdin,
aldrig som argument, och värdet skrivs aldrig ut: en enradig hemlighet genom `gh secret set`:s dolda
fråga, och ENV_DEPLOY, som är hela filen .env.deploy, med `< .env.deploy` i Git Bash. Anton kör dem.
Ordningen står i DEPLOY.md, "CI:s hemligheter i miljöer".

`--ta-bort-repohemligheter` tar bort en repohemlighet först när varje miljö den ska till har den och
miljöns grenregel är den rätta. Annars lämnas den, och skriptet säger vilken som saknas.

Ingen fråga skickar ett värde, och inget värde finns i skriptets utskrift.
"""

from __future__ import annotations

import argparse
import json
import subprocess
import sys
from typing import Callable

REPO = "oloflun/snipe-leads"

# Miljö -> den enda gren som får använda den.
MILJOER: dict[str, str] = {"drift-development": "development", "drift-main": "main"}

UTV_PG = [f"RAILWAY_DEVELOPMENT_PG_{f}" for f in ("PASSWORD", "HOST", "PORT")]
MAIN_PG = [f"RAILWAY_MAIN_PG_{f}" for f in ("PASSWORD", "HOST", "PORT")]

# Hemlighet -> miljöerna den alltid ska till. Varje `secrets.X` i .github/workflows/ står här
# (tests/test_ci_hemligheter_till_miljoer.py håller det).
FORDELNING: dict[str, tuple[str, ...]] = {
    # migrera.yml kör mot development; synk.yml läser båda databaserna och körs bara på main.
    **{n: ("drift-development", "drift-main") for n in UTV_PG},
    **{n: ("drift-main",) for n in MAIN_PG},
    # Releasens migrationer (migrera.yml, körs på development) frågar båda api:erna över HTTPS.
    "SCHEMA_LASNYCKEL": ("drift-development",),
    # Den breda reserven, som bär allt. Bara main, så länge de smala finns.
    "ENV_DEPLOY": ("drift-main",),
}

# Hemlighet -> miljöer den bara behövs i när något annat saknas (se fordelning()).
RESERV: dict[str, tuple[str, ...]] = {
    **{n: ("drift-development",) for n in MAIN_PG},
    "ENV_DEPLOY": ("drift-development",),
}

Gh = Callable[..., tuple[int, str, str]]


def gh_kor(args: list[str], stdin: str | None = None) -> tuple[int, str, str]:
    """Kör `gh` och lämnar tillbaka (kod, stdout, stderr). Saknas gh blir det kod 127."""
    try:
        r = subprocess.run(["gh", *args], input=stdin, capture_output=True, text=True,
                           encoding="utf-8", timeout=60)
    except FileNotFoundError:
        return 127, "", "gh saknas (installera GitHub CLI och kör `gh auth login`)"
    except subprocess.TimeoutExpired:
        return 124, "", "gh svarade inte på 60 sekunder"
    return r.returncode, r.stdout, r.stderr


def mojliga_miljoer(namn: str) -> tuple[str, ...]:
    """Varje miljö hemligheten kan hamna i, också genom en reserv."""
    return tuple(dict.fromkeys(FORDELNING.get(namn, ()) + RESERV.get(namn, ())))


def fordelning(repo: set[str]) -> tuple[dict[str, list[str]], list[str]]:
    """Vilka av repots hemligheter som ska till vilken miljö, och det Anton behöver veta.

    `repo` är namnen på repots hemligheter i dag. En hemlighet som inte finns i repot finns inte
    i planen: det finns inget värde att flytta."""
    plan: dict[str, list[str]] = {m: [] for m in MILJOER}
    varningar: list[str] = []

    def lagg(namn: str, miljo: str) -> None:
        if namn not in plan[miljo]:
            plan[miljo].append(namn)

    for namn, miljoer in FORDELNING.items():
        if namn in repo:
            for miljo in miljoer:
                lagg(namn, miljo)

    utv_smala = all(n in repo for n in UTV_PG)
    main_smala = all(n in repo for n in MAIN_PG)
    schemanyckel = "SCHEMA_LASNYCKEL" in repo

    if not schemanyckel:
        varningar.append(
            "SCHEMA_LASNYCKEL finns inte i repot. Releasens migrationer körs på development och går "
            "då över databaserna, så mains anslutning (RAILWAY_MAIN_PG_*) måste ligga också i "
            "drift-development. Sätt hellre SCHEMA_LASNYCKEL (docs/compliance/synkflytt-runbook.md, "
            "steg 10b) och kör skriptet igen: då stannar mains lösenord i drift-main."
        )
        for namn in MAIN_PG:
            if namn in repo:
                lagg(namn, "drift-development")

    behover_bred = not utv_smala or (not schemanyckel and not main_smala)
    if "ENV_DEPLOY" in repo and behover_bred:
        lagg("ENV_DEPLOY", "drift-development")
        varningar.append(
            "De smala anslutningarna saknas, så den breda ENV_DEPLOY (som bär allt) måste ligga också "
            "i drift-development. Sätt RAILWAY_DEVELOPMENT_PG_{PASSWORD,HOST,PORT} (och mains, om "
            "SCHEMA_LASNYCKEL saknas) och kör skriptet igen."
        )

    for namn in sorted(repo - set(FORDELNING)):
        varningar.append(f"{namn} läses inte av något arbetsflöde. Den lämnas orörd i repot.")

    for miljo in plan:
        plan[miljo].sort()
    return plan, varningar


def _json(kod: int, ut: str):
    if kod != 0:
        return None
    try:
        return json.loads(ut or "null")
    except json.JSONDecodeError:
        return None


def repohemligheter(gh: Gh, repo: str = REPO) -> tuple[set[str] | None, str]:
    kod, ut, fel = gh(["secret", "list", "--repo", repo, "--json", "name"])
    data = _json(kod, ut)
    if data is None:
        return None, fel.strip() or f"gh gav kod {kod}"
    return {s["name"] for s in data}, ""


def miljons_hemligheter(gh: Gh, miljo: str, repo: str = REPO) -> set[str] | None:
    data = _json(*gh(["secret", "list", "--repo", repo, "--env", miljo, "--json", "name"])[:2])
    return None if data is None else {s["name"] for s in data}


def miljons_lage(gh: Gh, miljo: str, repo: str = REPO) -> tuple[bool, set[str] | None]:
    """(finns miljön, grenreglerna). Grenreglerna är None när miljön tar emot alla grenar.
    `repo` är det publika repot om inget annat ges (scripts/ka_forkontroll.py läser körar-repot)."""
    data = _json(*gh(["api", f"repos/{repo}/environments/{miljo}"])[:2])
    if data is None:
        return False, None
    policy = data.get("deployment_branch_policy")
    if not policy or not policy.get("custom_branch_policies"):
        return True, None
    regler = _json(*gh(["api", f"repos/{repo}/environments/{miljo}/deployment-branch-policies"])[:2])
    if regler is None:
        return True, None
    return True, {r["name"] for r in regler.get("branch_policies", []) if r.get("type", "branch") == "branch"}


def skapa_miljo(gh: Gh, miljo: str, gren: str, apply: bool) -> tuple[bool, list[str]]:
    """Ser till att miljön finns och bara tar emot sin gren. (ok, rader att skriva ut)."""
    rader: list[str] = []
    finns, regler = miljons_lage(gh, miljo)
    if finns and regler == {gren}:
        return True, [f"  {miljo}: finns, tar bara emot grenen {gren}."]
    if regler and regler - {gren}:
        extra = ", ".join(sorted(regler - {gren}))
        return False, [f"  {miljo}: tar emot fler grenar än {gren}: {extra}. Ta bort dem under "
                       f"Settings > Environments > {miljo} > Deployment branches och kör igen."]

    if not finns or regler is None:
        gora = "skapas" if not finns else "får grenregler (tar i dag emot alla grenar)"
        rader.append(f"  {miljo}: {gora}.")
        if apply:
            kropp = json.dumps({"deployment_branch_policy": {"protected_branches": False,
                                                             "custom_branch_policies": True}})
            kod, _, fel = gh(["api", "-X", "PUT", f"repos/{REPO}/environments/{miljo}", "--input", "-"],
                             stdin=kropp)
            if kod != 0:
                return False, rader + [f"    misslyckades: {fel.strip()}"]
    rader.append(f"  {miljo}: grenregeln {gren} läggs till.")
    if apply:
        kropp = json.dumps({"name": gren, "type": "branch"})
        kod, _, fel = gh(["api", "-X", "POST", f"repos/{REPO}/environments/{miljo}/deployment-branch-policies",
                          "--input", "-"], stdin=kropp)
        if kod != 0:
            return False, rader + [f"    misslyckades: {fel.strip()}"]
    return True, rader


#: Hemligheter vars värde är en hel fil med många rader. gh:s dolda fråga tar bara en rad, så
#: filen går in med omdirigering (`gh secret set --help`: `gh secret set MYSECRET < myfile.txt`).
FILER: dict[str, str] = {"ENV_DEPLOY": ".env.deploy"}


def satt_kommandon(plan: dict[str, list[str]]) -> list[str]:
    """Ett kommando per hemlighet och miljö. Värdet går på stdin, aldrig som argument: en fil med
    omdirigering, en enradig hemlighet genom gh:s dolda fråga."""
    return [f"gh secret set {namn} --repo {REPO} --env {miljo}" + (f" < {FILER[namn]}" if namn in FILER else "")
            for miljo in MILJOER for namn in plan.get(miljo, [])]


def smala_kommandon(repo: set[str]) -> list[str]:
    """Repohemligheterna som saknas för att ENV_DEPLOY bara ska behövas i drift-main."""
    return [f"gh secret set {namn} --repo {REPO}" for namn in [*UTV_PG, *MAIN_PG, "SCHEMA_LASNYCKEL"]
            if namn not in repo]


def flytta(gh: Gh, apply: bool) -> int:
    repo, fel = repohemligheter(gh)
    print(f"CI:s hemligheter till miljöer ({REPO})")
    if repo is None:
        print(f"Repots hemligheter gick inte att läsa ({fel}). Kör `gh auth login`.")
        print("Planen nedan antar att alla hemligheter arbetsflödena läser finns i repot.\n")
        repo = set(FORDELNING)
    else:
        print(f"I repot i dag: {', '.join(sorted(repo)) or 'inga'}\n")

    plan, varningar = fordelning(repo)

    print("1. Miljöerna" + ("" if apply else " (skulle göras)") + ":")
    ok = True
    for miljo, gren in MILJOER.items():
        lyckat, rader = skapa_miljo(gh, miljo, gren, apply)
        ok = ok and lyckat
        print("\n".join(rader))

    print("\n2. Hemligheterna, per miljö:")
    for miljo in MILJOER:
        print(f"  {miljo}: {', '.join(plan[miljo]) or 'inga'}")
    saknas = sorted(set(FORDELNING) - repo)
    if saknas:
        print(f"  Finns inte i repot och flyttas inte: {', '.join(saknas)}")

    smala = smala_kommandon(repo) if "ENV_DEPLOY" in plan["drift-development"] else []
    if smala:
        print("\n   Helst först: sätt de smala hemligheterna i repot och kör skriptet igen. Då behövs "
              "ENV_DEPLOY, som bär mains lösenord, bara i drift-main. Ett värde per rad, dold inmatning:")
        for rad in smala:
            print(f"    {rad}")

    print("\n3. Värdena sätter du själv, ett kommando i taget och aldrig som argument. En enradig "
          "hemlighet klistrar du in när gh frågar (dold inmatning).")
    if any(namn in FILER for namen in plan.values() for namn in namen):
        print("   ENV_DEPLOY är hela filen .env.deploy, med många rader, och klistras aldrig in: gh:s "
              "fråga tar bara första raden. Kör kommandot med `< .env.deploy` i Git Bash, i katalogen "
              "där .env.deploy ligger. Inte i Windows PowerShell 5.1: där finns ingen <-omdirigering, "
              "och en pipe kodar om filen och lägger till en radbrytning.")
    for rad in satt_kommandon(plan):
        print(f"    {rad}")

    if varningar:
        print("\nAtt veta:")
        for v in varningar:
            print(f"  - {v}")

    print("\n4. Därefter: slå ihop ändringen i .github/workflows/, se att migrera går grönt, och kör")
    print("    python scripts/ci_hemligheter_till_miljoer.py --ta-bort-repohemligheter --apply")
    if not apply:
        print("\nInget är ändrat. Kör med --apply för att skapa miljöerna.")
    return 0 if ok else 1


def ta_bort(gh: Gh, apply: bool) -> int:
    repo, fel = repohemligheter(gh)
    if repo is None:
        print(f"Repots hemligheter gick inte att läsa ({fel}). Kör `gh auth login`.")
        return 1
    plan, _ = fordelning(repo)

    ok = True
    i_miljo: dict[str, set[str]] = {}
    for miljo, gren in MILJOER.items():
        finns, regler = miljons_lage(gh, miljo)
        if not finns or regler != {gren}:
            print(f"{miljo} {'finns inte' if not finns else 'tar inte bara emot grenen ' + gren}. "
                  "Kör skriptet med --apply först. Ingenting tas bort.")
            return 1
        i_miljo[miljo] = miljons_hemligheter(gh, miljo) or set()

    att_ta_bort: list[str] = []
    for namn in sorted(n for n in repo if n in FORDELNING):
        mal = [m for m, namnen in plan.items() if namn in namnen]
        saknar = [m for m in mal if namn not in i_miljo[m]]
        if saknar:
            ok = False
            print(f"  {namn}: lämnas i repot, saknas i {', '.join(saknar)}.")
        else:
            att_ta_bort.append(namn)

    for namn in att_ta_bort:
        print(f"  {'tas bort' if apply else 'skulle tas bort'}: gh secret delete {namn} --repo {REPO}")
        if apply:
            kod, _, fel = gh(["secret", "delete", namn, "--repo", REPO])
            if kod != 0:
                ok = False
                print(f"    misslyckades: {fel.strip()}")
    if not att_ta_bort:
        print("  Inget att ta bort.")
    if not apply:
        print("\nInget är ändrat. Kör med --apply för att ta bort dem.")
    return 0 if ok else 1


def main(argv: list[str] | None = None, gh: Gh = gh_kor) -> int:
    p = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    p.add_argument("--apply", action="store_true", help="gör ändringen hos GitHub (annars bara planen)")
    p.add_argument("--ta-bort-repohemligheter", action="store_true",
                   help="ta bort repohemligheterna som finns i varje miljö de ska till")
    a = p.parse_args(argv)
    if a.ta_bort_repohemligheter:
        return ta_bort(gh, a.apply)
    return flytta(gh, a.apply)


if __name__ == "__main__":
    sys.exit(main())
