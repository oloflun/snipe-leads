"""Grinden följer med api-tjänstens avbild (fas 5:s rester).

Dirigenten kör i api-tjänsten och läser grinden som modulen `app.ka.grind`. Avbilden byggs från
repots rot med `snajp-support/Dockerfile` och dess allowlist `snajp-support/Dockerfile.dockerignore`.
Kommer grindens kod inte med, eller filerna den läser (package.json för gränssnittets beroenden och
requirements.txt för backendens), fäller dirigenten i drift varje ändring som "grinden saknas", eller
varje ny import som ett nytt beroende. Proven läser de två filerna och fäller då.
"""

from __future__ import annotations

import ast
import re
import sys
from pathlib import Path

from app.ka import dirigent, grind

ROT = Path(__file__).resolve().parents[3]
DOCKERFILE = ROT / "snajp-support" / "Dockerfile"
IGNOREFIL = ROT / "snajp-support" / "Dockerfile.dockerignore"
GRINDEN = "snajp-support/app/ka/grind.py"
#: Grindens kod och filerna den läser, med sökvägen i repot. Avbilden speglar repot under /srv.
GRINDENS_FILER = (GRINDEN, "package.json", "snajp-support/requirements.txt")


def _monster(monster: str) -> re.Pattern[str]:
    """Ett mönster i en ignorefil som reguljärt uttryck: `**` är vilka delar som helst, `*` och `?`
    håller sig inom en del, och ett mönster som träffar en mapp träffar allt under den."""
    ut, i = "", 0
    while i < len(monster):
        if monster.startswith("**/", i):
            ut, i = ut + "(?:.*/)?", i + 3
        elif monster.startswith("**", i):
            ut, i = ut + ".*", i + 2
        elif monster[i] == "*":
            ut, i = ut + "[^/]*", i + 1
        elif monster[i] == "?":
            ut, i = ut + "[^/]", i + 1
        else:
            ut, i = ut + re.escape(monster[i]), i + 1
    return re.compile(ut + "(?:/.*)?")


def ignoreras(sokvag: str, text: str) -> bool:
    """Lämnas filen utanför byggkontexten? Sista träffen gäller, och `!` tar med."""
    ute = False
    for rad in text.splitlines():
        rad = rad.strip()
        if not rad or rad.startswith("#"):
            continue
        tar_med = rad.startswith("!")
        monster = rad.removeprefix("!").strip().strip("/")
        if _monster(monster).fullmatch(sokvag):
            ute = not tar_med
    return ute


def i_avbilden(sokvag: str, text: str) -> str | None:
    """Filens sökväg i avbilden enligt Dockerfilens COPY-rader, eller None när ingen kopierar den."""
    arbetskatalog, ut = "/", None
    for rad in text.splitlines():
        delar = rad.split()
        if len(delar) >= 2 and delar[0] == "WORKDIR":
            arbetskatalog = delar[1] if delar[1].startswith("/") else f"{arbetskatalog.rstrip('/')}/{delar[1]}"
        if len(delar) == 3 and delar[0] == "COPY":
            kalla, mal = delar[1].strip("/"), delar[2]
            if sokvag == kalla or sokvag.startswith(kalla + "/"):
                mal = mal if mal.startswith("/") else f"{arbetskatalog.rstrip('/')}/{mal.removeprefix('./')}"
                ut = mal.rstrip("/") + sokvag[len(kalla):]
    return ut


def test_monstren_laser_ignorefilen_som_docker():
    text = "**\n!snajp-support/app\n**/__pycache__\n"
    assert ignoreras("package.json", text)
    assert not ignoreras("snajp-support/app/ka/grind.py", text)
    assert ignoreras("snajp-support/app/ka/__pycache__/grind.cpython-312.pyc", text)
    assert ignoreras("scripts/ka_grind.py", text)
    assert i_avbilden("scripts/ka_grind.py", "WORKDIR /srv\nCOPY snajp-support/app ./snajp-support/app\n") is None


def test_grindens_kod_och_filerna_den_laser_kommer_med_i_avbilden():
    """Varje fil står i byggkontexten och kopieras till samma sökväg under /srv som i repot."""
    ignore = IGNOREFIL.read_text(encoding="utf-8")
    dockerfile = DOCKERFILE.read_text(encoding="utf-8")
    for sokvag in GRINDENS_FILER:
        assert (ROT / sokvag).is_file(), sokvag
        assert not ignoreras(sokvag, ignore), f"{sokvag} lämnas utanför api-tjänstens byggkontext"
        assert i_avbilden(sokvag, dockerfile) == f"/srv/{sokvag}", f"{sokvag} kopieras inte till /srv/{sokvag}"


def test_grinden_raknar_repots_rot_som_avbilden():
    """Grinden läser package.json och requirements.txt under sin rot, som i avbilden är /srv."""
    assert Path(grind.__file__).resolve() == ROT / GRINDEN
    assert grind.ROT == ROT
    assert grind._beroenden(), "package.json gick inte att läsa under grindens rot"
    assert "fastapi" in grind._py_beroenden()


def test_grinden_behover_bara_standardbiblioteket():
    """Avbilden bär bara appen och dess beroenden: grinden får inte läsa in något annat."""
    trad = ast.parse((ROT / GRINDEN).read_text(encoding="utf-8"))
    moduler = {a.name.split(".")[0] for n in ast.walk(trad) if isinstance(n, ast.Import) for a in n.names}
    moduler |= {n.module.split(".")[0] for n in ast.walk(trad) if isinstance(n, ast.ImportFrom) and n.module}
    assert not any(isinstance(n, ast.ImportFrom) and n.level for n in ast.walk(trad))
    assert moduler <= set(sys.stdlib_module_names) | {"__future__"}, moduler - set(sys.stdlib_module_names)


def test_dirigenten_laser_grinden_ur_appen():
    assert dirigent.las_grind() is grind.prova
    assert dirigent.las_kunskapens_grind() is grind.prova_kunskap


def test_grinden_ar_sparrad_for_agenten():
    for profil in grind.PROFILER:
        assert grind._sparr(GRINDEN, profil) is not None, profil
        assert grind._sparr("scripts/ka_grind.py", profil) is not None, profil
