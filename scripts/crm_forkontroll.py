"""Förkontroll för allt gränssnittsarbete i Snajp CRM (Antons krav 2026-11-29).

Kör från repo-roten innan NÅGOT arbete i CRM:et påbörjas, och igen före varje commit:

    python scripts/crm_forkontroll.py

Faller en enda kontroll avslutas skriptet med kod 1 och inget arbete får påbörjas.
Kravet får inte arbetas runt: rätta det kontrollen säger (installera Astryx, hämta grenen
med referenserna, installera Playwright) och kör skriptet igen. Ändra aldrig skriptet för
att få det grönt; en ändring av gränserna kräver Antons ord i docs/BESLUT.md.

Kontrollerna:
  1. Grenen: inte development eller main, och grenen bär paketet (den är byggd på crm).
  2. Astryx: paketen installerade i exakt den version package.json låser, CLI:t svarar,
     och Astryx projektskill (`npx astryx init --features agents --to skills`) finns.
  3. Referenserna: designkontraktet och referensbilderna finns, är versionerade och finns
     på origin/crm (uppladdade till grenen på GitHub).
  4. Verktygen: Node 20 eller senare, Python-Playwright med Chromium, skillen
     bygg-om-app-efter-forlaga i repot.
  5. Typsnitten: Google Fonts går att nå (utan Geist och Fraunces är en bild ingen bild).
  6. Maskinen: gsap och lenis är riktiga mappar, och ingen lokal miljö pekar mot Railway.
"""

from __future__ import annotations

import json
import os
import re
import shutil
import subprocess
import sys
import urllib.request
from pathlib import Path

ROT = Path(__file__).resolve().parent.parent

# Antal filer som minst ska finnas i varje referensmapp (2026-11-29).
REFERENSER = {
    "docs/crm/bilder/referens/v2": 62,
    "docs/crm/bilder/referens/v3": 12,
    "docs/crm/bilder/referens/v4": 66,
    "docs/crm/bilder/referens/v5": 21,
    "docs/crm/bilder/referens/v1-underkand": 15,
    "docs/crm/bilder/twenty": 17,
    "docs/crm/bilder/app": 13,
    "docs/crm/bilder/genomgang1": 25,
    "docs/crm/bilder/referens/oversikter": 15,
}
DOKUMENT = [
    "docs/crm/DESIGN-CRM.md",
    "docs/crm/PAKET-PARALLELLT-ARBETE.md",
    "docs/crm/bilder/referens/README.md",
    "docs/crm/bestallningar/ui-gemensamt.md",
    "docs/crm/bestallningar/crm-ui-steg.workflow.js",
    "docs/crm/MIGRERING-FUNKTIONSLISTA.md",
    "docs/crm/STATUS-MIGRERING.md",
    "components/crm/app/kit.tsx",
    ".claude/skills/bygg-om-app-efter-forlaga/SKILL.md",
]
ASTRYX_PAKET = ["@astryxdesign/core", "@astryxdesign/cli", "@astryxdesign/theme-neutral"]

fel: list[str] = []


def ok(text: str) -> None:
    print(f"  OK   {text}")


def fall(text: str, atgard: str) -> None:
    print(f"  FEL  {text}\n       Gör så här: {atgard}")
    fel.append(text)


def kor(*cmd: str, timeout: int = 60) -> tuple[int, str]:
    try:
        r = subprocess.run(cmd, cwd=ROT, capture_output=True, text=True, timeout=timeout,
                           encoding="utf-8", errors="replace", shell=(os.name == "nt" and cmd[0] == "npx"))
        return r.returncode, (r.stdout or "") + (r.stderr or "")
    except (OSError, subprocess.TimeoutExpired) as e:
        return 1, str(e)


def grenen() -> None:
    print("1. Grenen")
    kod, gren = kor("git", "branch", "--show-current")
    gren = gren.strip()
    if kod != 0 or not gren:
        fall("ingen gren utcheckad", "checka ut en egen gren från origin/crm")
    elif gren in ("development", "main", "railway-main", "railway-development"):
        fall(f"grenen är {gren}", "arbetet sker ALDRIG på development eller main: `git switch -c crm-<namn> origin/crm`")
    else:
        ok(f"grenen är {gren}")
    kod, _ = kor("git", "rev-parse", "--verify", "--quiet", "origin/crm")
    if kod != 0:
        fall("origin/crm saknas lokalt", "`git fetch origin crm`")
        return
    kod2, utv = kor("git", "merge-base", "--is-ancestor", "origin/crm", "HEAD")
    if kor("git", "cat-file", "-e", "HEAD:docs/crm/PAKET-PARALLELLT-ARBETE.md")[0] != 0:
        fall("grenen bär inte paketet", "bygg grenen på origin/crm: `git merge --ff-only origin/crm` eller en ny gren från origin/crm")
    else:
        ok("grenen bär paketet")
    if kod2 != 0:
        print("  OBS  origin/crm har commits som din gren saknar: `git fetch origin crm` och `git merge origin/crm` (aldrig rebase)")


def astryx() -> None:
    print("2. Astryx")
    try:
        pkg = json.loads((ROT / "package.json").read_text(encoding="utf-8"))
    except (OSError, ValueError) as e:
        fall(f"package.json går inte att läsa ({e})", "kör från repo-roten")
        return
    beroenden = {**pkg.get("dependencies", {}), **pkg.get("devDependencies", {})}
    versioner = set()
    for namn in ASTRYX_PAKET:
        last = beroenden.get(namn)
        if not last:
            fall(f"{namn} saknas i package.json", "package.json ska inte ändras: hämta origin/crm igen")
            continue
        if not re.fullmatch(r"\d+\.\d+\.\d+", last):
            fall(f"{namn} är inte låst till en exakt version ({last})", "låset ska vara exakt, som på origin/crm")
        versioner.add(last)
        fil = ROT / "node_modules" / namn / "package.json"
        if not fil.exists():
            fall(f"{namn} är inte installerat", "`npm ci` i repo-roten (inte `npm install`, som kan flytta versionerna)")
            continue
        installerad = json.loads(fil.read_text(encoding="utf-8")).get("version")
        if installerad != last:
            fall(f"{namn} {installerad} installerat, package.json låser {last}", "`npm ci`")
        else:
            ok(f"{namn} {installerad}")
    if len(versioner) > 1:
        fall(f"Astryx-paketen har olika versioner: {sorted(versioner)}", "alla @astryxdesign-paket ska ha samma version")
    version = next(iter(versioner), "")
    kod, ut = kor("npx", "astryx", "--version", timeout=120)
    if kod != 0 or version not in ut:
        fall(f"Astryx CLI svarar inte med {version} ({ut.strip()[:80]})", "`npm ci`; CLI:t körs som `npx astryx`")
    else:
        ok(f"npx astryx svarar {ut.strip()}")
    skill = ROT / ".claude/skills/astryx-project/SKILL.md"
    if not skill.exists():
        fall("Astryx projektskill saknas", "`npx astryx init --features agents --to skills` och committa .claude/skills/astryx-project")
    elif f"Astryx v{version}" not in skill.read_text(encoding="utf-8"):
        fall("Astryx projektskill är för en annan version", "`npx astryx init --features agents --to skills`")
    else:
        ok("Astryx projektskill för samma version (.claude/skills/astryx-project)")
    if not (ROT / "astryx.config.mjs").exists():
        fall("astryx.config.mjs saknas", "`npx astryx init --features agents --to skills`")


def referenserna() -> None:
    print("3. Referenserna")
    saknade = [dok for dok in DOKUMENT if not (ROT / dok).exists()]
    for dok in saknade:
        fall(f"{dok} saknas", "hämta origin/crm")
    if not saknade:
        ok(f"{len(DOKUMENT)} styrande dokument och filer finns")
    kod, sparade = kor("git", "ls-files", "docs/crm/bilder")
    kod2, pa_github = kor("git", "ls-tree", "-r", "--name-only", "origin/crm", "--", "docs/crm/bilder")
    sparade_set = set(sparade.splitlines())
    github_set = set(pa_github.splitlines()) if kod2 == 0 else set()
    for mapp, minst in REFERENSER.items():
        mapp_p = ROT / mapp
        lokalt = [p for p in mapp_p.glob("*") if p.is_file() and p.suffix.lower() in (".png", ".jpg", ".jpeg")]
        versionerade = [p for p in lokalt if p.relative_to(ROT).as_posix() in sparade_set]
        pa_grenen = [p for p in lokalt if p.relative_to(ROT).as_posix() in github_set]
        if len(lokalt) < minst:
            fall(f"{mapp}: {len(lokalt)} bilder, minst {minst} krävs", "hämta origin/crm igen")
        elif len(versionerade) < minst:
            fall(f"{mapp}: bara {len(versionerade)} av bilderna är versionerade", "committa dem på grenen")
        elif len(pa_grenen) < minst:
            fall(f"{mapp}: bara {len(pa_grenen)} finns på origin/crm", "referenserna ska vara uppladdade till grenen på GitHub")
        else:
            ok(f"{mapp}: {len(lokalt)} bilder, alla på origin/crm")


def verktygen() -> None:
    print("4. Verktygen")
    kod, ut = kor("node", "--version")
    m = re.match(r"v(\d+)", ut.strip())
    if kod != 0 or not m or int(m.group(1)) < 20:
        fall(f"Node 20 eller senare krävs ({ut.strip()[:40]})", "installera Node 22 LTS")
    else:
        ok(f"node {ut.strip()}")
    kod, ut = kor(sys.executable, "-c",
                  "from playwright.sync_api import sync_playwright\n"
                  "with sync_playwright() as p: print(p.chromium.executable_path)", timeout=120)
    vag = ut.strip().splitlines()[-1] if ut.strip() else ""
    if kod != 0 or not vag or not Path(vag).exists():
        fall("Python-Playwright med Chromium saknas", "`python -m pip install playwright` och `python -m playwright install chromium`")
    else:
        ok("Playwright med Chromium")
    if shutil.which("git") is None:
        fall("git saknas", "installera git")


def typsnitten() -> None:
    print("5. Typsnitten")
    try:
        req = urllib.request.Request("https://fonts.googleapis.com/css2?family=Fraunces&family=Geist",
                                     headers={"User-Agent": "Mozilla/5.0"})
        with urllib.request.urlopen(req, timeout=10) as r:
            if r.status == 200:
                ok("Google Fonts svarar (Geist och Fraunces går att hämta)")
                return
        fall("Google Fonts svarar inte", "utan nät mot fonts.googleapis.com ritas allt i Arial: ta inga bilder")
    except OSError as e:
        fall(f"Google Fonts går inte att nå ({e})", "utan nät mot fonts.googleapis.com ritas allt i Arial: ta inga bilder")


def maskinen() -> None:
    print("6. Maskinen")
    for paket in ("gsap", "lenis"):
        p = ROT / "node_modules" / paket
        if p.is_symlink() or (p.exists() and os.path.normcase(os.path.realpath(p)) != os.path.normcase(os.path.abspath(p))):
            fall(f"node_modules/{paket} är en länk", f"ersätt länken med en riktig kopia (se ui-gemensamt.md § Bilderna)")
        elif not p.exists():
            fall(f"node_modules/{paket} saknas", "`npm ci`")
        else:
            ok(f"node_modules/{paket} är en riktig mapp")
    for env in (".env", ".env.local", ".env.development.local"):
        f = ROT / env
        if f.exists():
            innehall = f.read_text(encoding="utf-8", errors="replace")
            if re.search(r"rlwy\.net|railway\.internal|railway\.app", innehall):
                fall(f"{env} pekar mot Railway", "development är en spegel av produktionen: peka aldrig en lokal server dit. Förhandsvisningen behöver ingen databas")
    if not any("Railway" in f for f in fel):
        ok("ingen lokal miljöfil pekar mot Railway")


def main() -> int:
    try:
        sys.stdout.reconfigure(encoding="utf-8")
    except AttributeError:
        pass
    print(f"Förkontroll för Snajp CRM i {ROT}\n")
    for steg in (grenen, astryx, referenserna, verktygen, typsnitten, maskinen):
        steg()
        print()
    if fel:
        print(f"STOPP: {len(fel)} kontroll(er) föll. Påbörja inget arbete förrän alla är gröna.")
        return 1
    print("Alla kontroller gröna. Arbetet får börja.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
