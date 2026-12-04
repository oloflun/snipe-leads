#!/usr/bin/env python
"""Grinden för den kodande agentens ändringar (planen 2026-12-04, del L steg L3).

Vanlig kod utan modell, utan nät och utan hemligheter. Den prövar en ändring som
den kodande agenten föreslår, innan granskaren ser den och innan något slås ihop:

  1. **Tillåtna filer.** Första versionen tar bara ändringar i gränssnittet:
     `components/`, `app/` utom `app/api/`, och `lib/crm/` utom serverdelarna.
  2. **Alltid spärrade filer.** `.github/`, `CODEOWNERS`, `db/`, `lib/auth*`,
     `proxy.ts`, `scripts/`, `snajp-support/`, beroendefilerna, `next.config*`,
     invarianterna, `waivers.yml`, projektreglerna, miljöfiler och allt som rör
     inloggningen. En spärrad fil fäller även om den ligger under ett tillåtet prefix.
  3. **Förbjudna konstruktioner** i de tillagda raderna: läsning av miljövariabler,
     serveråtgärder, import av databas-, inloggnings- eller servermoduler,
     absoluta adresser och nya värdar, `eval`, `new Function`, dynamisk import,
     och ett beroende som inte redan står i `package.json`.
  4. **Tak** på antal filer och ändrade rader. Bilder och binärer tas aldrig.
  5. **Kundens ord.** Inget av ärendets råa text får stå i ändringen, i
     commitraderna eller i ändringsbegärans text: repot är publikt. Prövas på
     fyra ord i följd och på varje adress, nummer och länk i ärendet.

Grindens regler ligger i samma publika repo som allt annat. Skyddet vilar därför
inte på att reglerna är hemliga, utan på att de håller.

Användning (CI eller lokalt):

    python scripts/ka_grind.py --diff andring.diff --arende arende.txt \
        [--commits commitrader.txt] [--text pr.txt] [--json]

`--arende` är ärendets råa text som dirigenten läst ur databasen; den skrivs
aldrig ut. Utfallet säger bara vilken regel som föll och var, aldrig vilken text
ur ärendet som träffade. Slutkod 0 = godkänd, 1 = fälld, 2 = fel i anropet.
"""

from __future__ import annotations

import argparse
import json
import re
import sys
from dataclasses import asdict, dataclass, field
from pathlib import Path

ROT = Path(__file__).resolve().parents[1]

#: Tak i första versionen. En ändring som behöver mer är inte en liten rättning.
MAX_FILER = 15
MAX_RADER = 400
#: Antal ord i följd ur ärendet som räknas som en träff.
ORD_I_FOLJD = 4

TILLATNA_PREFIX: tuple[str, ...] = ("components/", "app/", "lib/crm/")

#: (beskrivning, mönster mot sökvägen). Prövas före de tillåtna prefixen.
SPARRADE: list[tuple[str, re.Pattern[str]]] = [
    ("arbetsflödena och repots inställningar", re.compile(r"^\.github/")),
    ("ägarfilen", re.compile(r"(^|/)CODEOWNERS$")),
    ("databasen och migrationerna", re.compile(r"^db/")),
    ("inloggningen", re.compile(r"^lib/auth|(^|/)(auth|login|logga-in|inloggning|losenord|aterstall)(/|\.|$)|^lib/actions/auth")),
    ("proxyn och mellanlagret", re.compile(r"^(proxy|middleware)\.(ts|js)$")),
    ("skripten", re.compile(r"^scripts/")),
    ("backenden", re.compile(r"^snajp-support/")),
    ("serverns API-vägar", re.compile(r"^app/api/")),
    ("serverdelar i lib/crm", re.compile(r"^lib/crm/.*-server\.(ts|tsx)$")),
    (
        "beroendefilerna",
        re.compile(
            r"(^|/)(package\.json|package-lock\.json|pnpm-lock\.yaml|yarn\.lock|requirements[^/]*\.txt|"
            r"pyproject\.toml|poetry\.lock|\.npmrc)$"
        ),
    ),
    ("Next-inställningen", re.compile(r"^next\.config")),
    ("invarianterna", re.compile(r"(^|/)tests/invariants/|^ARCHITECTURE_INVARIANTS\.md$")),
    ("undantagen", re.compile(r"^waivers\.yml$")),
    (
        "projektreglerna",
        re.compile(r"^(CLAUDE|AGENTS?|GEMINI|DESIGN|SECURITY|DEPLOY)\.md$|^\.claude/|^\.agent-context/|/CLAUDE\.md$"),
    ),
    ("miljöfilerna", re.compile(r"(^|/)\.env")),
    ("bilder och binärer", re.compile(r"\.(png|jpe?g|gif|webp|avif|ico|svg|pdf|zip|woff2?|ttf|mp4|mov)$", re.IGNORECASE)),
]

#: (beskrivning, mönster mot en tillagd rad).
FORBJUDNA: list[tuple[str, re.Pattern[str]]] = [
    ("läser en miljövariabel", re.compile(r"\bprocess\s*\.\s*env\b|\bimport\.meta\.env\b")),
    ("serveråtgärd", re.compile(r"""^\s*["']use server["']""")),
    (
        "importerar en databas-, inloggnings- eller servermodul",
        re.compile(
            r"""(from|import|require\()\s*\(?\s*["'](@/lib/(db|auth|workspace|actions|data/|felrapport-server|vy)\b"""
            r"""|@/app/api/|server-only|next/headers|next-auth|pg|postgres|node:|fs|child_process|net|http|https)"""
        ),
    ),
    ("absolut adress eller ny värd", re.compile(r"""\b(?:https?|wss?|ftp)://|["'`]//[a-z0-9.-]+\.[a-z]{2,}""", re.IGNORECASE)),
    ("eval eller new Function", re.compile(r"\beval\s*\(|\bnew\s+Function\s*\(")),
    ("dynamisk import", re.compile(r"(?<![\w.])import\s*\(")),
    ("skriver rå HTML", re.compile(r"dangerouslySetInnerHTML")),
    ("läser kakor", re.compile(r"document\s*\.\s*cookie")),
]

_IMPORT = re.compile(r"""(?:\bfrom\s+|^\s*import\s+|\brequire\s*\(\s*)["']([^"']+)["']""")
_ADRESS = re.compile(r"[\w.+-]+@[\w-]+(?:\.[\w-]+)+")
_LANK = re.compile(r"(?:https?://|www\.)\S+", re.IGNORECASE)
_NUMMER = re.compile(r"\d[\d \-]{4,}\d")
_ORD = re.compile(r"[0-9a-zåäöéü]+", re.IGNORECASE)


@dataclass
class Fil:
    sokvag: str
    gammal_sokvag: str | None = None
    tillagda: list[tuple[int, str]] = field(default_factory=list)
    borttagna: int = 0
    binar: bool = False


@dataclass
class Brist:
    regel: str
    var: str
    vad: str


def tolka_diff(text: str) -> list[Fil]:
    """En enhetlig diff (git diff) som filer med sina tillagda rader."""
    filer: list[Fil] = []
    aktuell: Fil | None = None
    radnr = 0
    for rad in text.splitlines():
        if rad.startswith("diff --git "):
            m = re.match(r"diff --git a/(.+?) b/(.+)$", rad)
            aktuell = Fil(sokvag=m.group(2) if m else rad[11:])
            if m and m.group(1) != m.group(2):
                aktuell.gammal_sokvag = m.group(1)
            filer.append(aktuell)
            continue
        if aktuell is None:
            continue
        if rad.startswith("Binary files") or rad.startswith("GIT binary patch"):
            aktuell.binar = True
        elif rad.startswith("rename from "):
            aktuell.gammal_sokvag = rad[len("rename from "):]
        elif rad.startswith("+++ ") or rad.startswith("--- "):
            continue
        elif rad.startswith("@@"):
            m = re.match(r"@@ -\d+(?:,\d+)? \+(\d+)", rad)
            radnr = int(m.group(1)) if m else 0
        elif rad.startswith("+"):
            aktuell.tillagda.append((radnr, rad[1:]))
            radnr += 1
        elif rad.startswith("-"):
            aktuell.borttagna += 1
        elif rad.startswith(" "):
            radnr += 1
    return filer


def _sparr(sokvag: str) -> str | None:
    for vad, monster in SPARRADE:
        if monster.search(sokvag):
            return vad
    return None


def _beroenden(rot: Path = ROT) -> set[str]:
    try:
        paket = json.loads((rot / "package.json").read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return set()
    return {*paket.get("dependencies", {}), *paket.get("devDependencies", {})}


def _paketnamn(specifierare: str) -> str | None:
    """Paketets namn för en import, eller None för en lokal import."""
    if specifierare.startswith((".", "/", "@/", "#")):
        return None
    delar = specifierare.split("/")
    return "/".join(delar[:2]) if specifierare.startswith("@") else delar[0]


def _normalisera(text: str) -> list[str]:
    return [o.lower() for o in _ORD.findall(text or "")]


def _foljder(ord: list[str], n: int = ORD_I_FOLJD) -> set[tuple[str, ...]]:
    return {tuple(ord[i : i + n]) for i in range(0, max(0, len(ord) - n + 1))}


def _arendets_spar(arende: str) -> tuple[set[tuple[str, ...]], set[str]]:
    """Ärendets ordföljder, och de enskilda uppgifter som aldrig får stå någonstans."""
    enskilda: set[str] = set()
    for m in _ADRESS.findall(arende or ""):
        enskilda.add(m.lower())
    for m in _LANK.findall(arende or ""):
        enskilda.add(m.lower().rstrip(".,)"))
    for m in _NUMMER.findall(arende or ""):
        siffror = re.sub(r"\D", "", m)
        if len(siffror) >= 6:
            enskilda.add(siffror)
    return _foljder(_normalisera(arende)), enskilda


def _bar_arendet(text: str, foljder: set[tuple[str, ...]], enskilda: set[str]) -> bool:
    if not text:
        return False
    lag = text.lower()
    if any(e in lag or (e.isdigit() and e in re.sub(r"\D", "", lag)) for e in enskilda):
        return True
    return bool(foljder & _foljder(_normalisera(text)))


def prova(
    diff: str,
    arende: str,
    *,
    commits: str = "",
    text: str = "",
    beroenden: set[str] | None = None,
) -> list[Brist]:
    """Alla brister i ändringen. Tom lista = godkänd av grinden."""
    brister: list[Brist] = []
    filer = tolka_diff(diff)
    if not filer:
        return [Brist("tom", "-", "ändringen innehåller inga filer")]
    beroenden = _beroenden() if beroenden is None else beroenden

    if len(filer) > MAX_FILER:
        brister.append(Brist("storlek", "-", f"{len(filer)} filer, taket är {MAX_FILER}"))
    rader = sum(len(f.tillagda) + f.borttagna for f in filer)
    if rader > MAX_RADER:
        brister.append(Brist("storlek", "-", f"{rader} ändrade rader, taket är {MAX_RADER}"))

    for fil in filer:
        for sokvag in filter(None, (fil.sokvag, fil.gammal_sokvag)):
            sparr = _sparr(sokvag)
            if sparr:
                brister.append(Brist("spärrad fil", sokvag, sparr))
            elif not sokvag.startswith(TILLATNA_PREFIX):
                brister.append(Brist("otillåten fil", sokvag, "utanför de tillåtna mapparna"))
        if fil.binar:
            brister.append(Brist("binär", fil.sokvag, "bilder och binärer tas aldrig"))
        for radnr, rad in fil.tillagda:
            for vad, monster in FORBJUDNA:
                if monster.search(rad):
                    brister.append(Brist("förbjuden konstruktion", f"{fil.sokvag}:{radnr}", vad))
            for spec in _IMPORT.findall(rad):
                paket = _paketnamn(spec)
                if paket and paket not in beroenden:
                    brister.append(Brist("nytt beroende", f"{fil.sokvag}:{radnr}", f"{paket} står inte i package.json"))

    foljder, enskilda = _arendets_spar(arende)
    for fil in filer:
        for radnr, rad in fil.tillagda:
            if _bar_arendet(rad, foljder, enskilda):
                brister.append(Brist("kundens ord", f"{fil.sokvag}:{radnr}", "raden bär text ur ärendet"))
        if _bar_arendet(fil.sokvag, foljder, enskilda):
            brister.append(Brist("kundens ord", fil.sokvag, "sökvägen bär text ur ärendet"))
    # Fönstret över radgränser: en mening ur ärendet uppdelad på två rader.
    hela = "\n".join(r for f in filer for _, r in f.tillagda)
    if foljder & _foljder(_normalisera(hela)) and not any(b.regel == "kundens ord" for b in brister):
        brister.append(Brist("kundens ord", "-", "ändringen bär text ur ärendet över flera rader"))
    if _bar_arendet(commits, foljder, enskilda):
        brister.append(Brist("kundens ord", "commitraderna", "en commitrad bär text ur ärendet"))
    if _bar_arendet(text, foljder, enskilda):
        brister.append(Brist("kundens ord", "ändringsbegäran", "texten bär text ur ärendet"))
    return brister


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--diff", type=Path, required=True)
    parser.add_argument("--arende", type=Path, required=True)
    parser.add_argument("--commits", type=Path)
    parser.add_argument("--text", type=Path)
    parser.add_argument("--json", action="store_true")
    args = parser.parse_args(argv)
    for strom in (sys.stdout, sys.stderr):
        if hasattr(strom, "reconfigure"):
            strom.reconfigure(encoding="utf-8")

    def las(p: Path | None) -> str:
        return p.read_text(encoding="utf-8") if p else ""

    try:
        brister = prova(las(args.diff), las(args.arende), commits=las(args.commits), text=las(args.text))
    except OSError as fel:
        print(f"Kunde inte läsa indata: {fel.__class__.__name__}", file=sys.stderr)
        return 2
    if args.json:
        print(json.dumps({"godkand": not brister, "brister": [asdict(b) for b in brister]}, ensure_ascii=False))
    else:
        for b in brister:
            print(f"::error::{b.regel}: {b.var}: {b.vad}")
        if not brister:
            print("Grinden godkänner ändringen.")
    return 1 if brister else 0


if __name__ == "__main__":
    sys.exit(main())
