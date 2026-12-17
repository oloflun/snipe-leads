#!/usr/bin/env python
"""Appens vokabulär för den strikta kontrollen (planen 2026-12-13, uppgift 3.3).

Med `KA_MASKNING_PA` på går ett underlag bara vidare om varje ord i det är känt: en
platshållare, ett vanligt ord eller ett ord ur appens egen vokabulär
(`snajp-support/app/ka/underlag.py`). Vokabulären är de ord som kunder och admin ser i
appen, och den byggs bara ur repots egna texter:

- gränssnittets svenska och engelska strängar (`sv:` och `en:` i appen och adminen
  `app/(app)/`, appens API-vägar `app/api/`, `components/` och `lib/`, med `lib/i18n.tsx`
  och `lib/admin/sprak.ts`), bara ur filer som git följer (`git ls-files`),
- funktionsgrafen (`snajp-support/app/tenants/funktionsgraf.json`),
- hjälpartiklarna (`snajp_hjalp.KB_ARTICLES`: Snajps egna och produkthjälpen).

Aldrig ur `docs/`, handoffs, sessionsloggar, prov, förhandsvisningar eller demo- och
exempeldata: där står påhittade och riktiga namn. Inte heller ur marknadssidorna (sidorna
under `app/` utanför appen och adminen, `components/marketing/` och landningssidornas
texter i `lib/`): vokabulären är appens egna texter, och marknadssidorna nämner andra bolag.
En lokal fil som git inte följer läses aldrig, så att vokabulären blir densamma hos alla.

Ett ord tas inte med om det ser ut som ett namn: ett vanligt förnamn, ett efternamns
eller en gatas slut (samma regler som kontrollen), eller ett ord som i källorna bara står
med versal mitt i en mening (ett egennamn). Bara bokstäver: aldrig siffror, @ eller punkt.

Körs för hand när gränssnittets texter ändrats, och utfallet committas:

    python scripts/ka_vokabular.py            # skriver om filen
    python scripts/ka_vokabular.py --kontrollera   # slutkod 1 om filen inte stämmer

`tests/ka/test_vokabular.py` fäller när filen ligger mer än 200 ord efter källorna, åt
något håll. En fil som ligger lite efter är ofarlig: ett nytt ord som saknas stoppar
underlaget hos en människa. Bygg ändå om filen inför varje släpp till main.
"""

from __future__ import annotations

import argparse
import re
import subprocess
import sys
import unicodedata
from pathlib import Path
from typing import Iterable, Iterator

ROT = Path(__file__).resolve().parents[1]
STODET = ROT / "snajp-support"
FIL = STODET / "app" / "ka" / "vokabular.txt"

#: Gränssnittets mappar. Bara TypeScript och TSX.
KALLMAPPAR: tuple[str, ...] = ("app", "components", "lib")
#: Under `app/` läses bara appen och adminen och appens API-vägar. Övriga sidor där är
#: marknadssidor, inloggning och andra sidor utanför appen.
APPENS_SIDOR: tuple[str, ...] = ("app/(app)/", "app/api/")
#: Marknadssidornas texter utanför `app/`: komponenterna och landningssidornas innehåll.
_MARKNAD = re.compile(
    r"^components/marketing/"
    r"|^lib/(landningssidor|landningar|jamforelser|faq|llms|seo)\.ts$"
)
#: Sökvägar som aldrig läses: prov, förhandsvisningar och påhittad data.
_UTESLUTNA = re.compile(
    r"(^|/)(__tests__|tests?|fixtures?)(/|$)"
    r"|(^|/)app/a/prov(/|$)"
    r"|\.(test|spec)\.tsx?$"
    r"|(forhandsvisning|demo|exempel|mock|fixture|provdata|testdata)",
    re.IGNORECASE,
)
#: Ett lokaliserat värde: `sv: "..."` eller `en: '...'` eller en mall utan uttryck.
_LOKALISERAD = re.compile(
    r"\b(?:sv|en)\s*:\s*(\"(?:[^\"\\\n]|\\.)*\"|'(?:[^'\\\n]|\\.)*'|`(?:[^`\\]|\\.)*`)"
)
_UTTRYCK = re.compile(r"\$\{[^{}]*\}")
#: Ett ord: bara bokstäver. Siffror, @, punkt och bindestreck delar ord.
_ORD = re.compile(r"[^\W\d_]+")
#: Där en mening börjar: en versal där är ingen egennamnssignal. Inte efter kolon eller
#: parentes, där ett namn ofta står ("Foto: ...").
_MENINGSSLUT = frozenset(".!?›»•*|\n")
#: En förkortning med punkt sist ("t.ex.", "e.g."): punkten avslutar ingen mening, och ett
#: namn står ofta direkt efter den.
_FORKORTNING_MED_PUNKT = re.compile(
    r"(?<![^\W\d_])(?:t\.\s?ex|e\.\s?g|bl\.\s?a|i\.\s?e|s\.\s?k|ex|dvs|d\.v\.s|inkl|exkl|ca|jfr|resp|kl|nr|st|vs)\.$",
    re.IGNORECASE,
)
#: En förkortning med versaler ("CSV", "GDPR") är inget namn.
_FORKORTNING = re.compile(r"^[A-ZÅÄÖ]{2,6}$")


def _latinskt(ord_: str) -> bool:
    return all(unicodedata.name(c, "").startswith("LATIN") for c in ord_)


def _js_strang(literal: str) -> str:
    """Värdet i en JS-sträng, utan citattecken och med vanliga escapes lösta."""
    inre = literal[1:-1]
    if literal[0] == "`":
        inre = _UTTRYCK.sub(" ", inre)
    return re.sub(r"\\u([0-9a-fA-F]{4})", lambda m: chr(int(m.group(1), 16)),
                  re.sub(r"\\([nrt])", " ", inre)).replace("\\", "")


def _foljda_filer() -> list[str]:
    """Filerna under källmapparna som git följer, relativt repots rot."""
    ut = subprocess.run(["git", "ls-files", "-z", "--", *KALLMAPPAR], cwd=ROT, capture_output=True, check=True)
    return sorted(f for f in ut.stdout.decode("utf-8").split("\0") if f)


def _ts_filer() -> Iterator[Path]:
    for namn in _foljda_filer():
        fil = ROT / namn
        if fil.suffix not in (".ts", ".tsx") or not fil.is_file():
            continue
        if _UTESLUTNA.search(namn) or _MARKNAD.search(namn):
            continue
        if namn.startswith("app/") and not namn.startswith(APPENS_SIDOR):
            continue
        yield fil


def granssnittets_texter() -> Iterator[str]:
    """Gränssnittets lokaliserade strängar, svenska och engelska."""
    for fil in _ts_filer():
        for m in _LOKALISERAD.finditer(fil.read_text(encoding="utf-8")):
            yield _js_strang(m.group(1))


def funktionsgrafens_texter() -> Iterator[str]:
    import json

    def samla(varde: object) -> Iterator[str]:
        if isinstance(varde, str):
            yield varde
        elif isinstance(varde, dict):
            for v in varde.values():
                yield from samla(v)
        elif isinstance(varde, list):
            for v in varde:
                yield from samla(v)

    graf = json.loads((STODET / "app" / "tenants" / "funktionsgraf.json").read_text(encoding="utf-8"))
    yield from samla(graf.get("noder"))


def hjalpartiklarnas_texter() -> Iterator[str]:
    _stodet()
    from app.tenants import snajp_hjalp

    for artikel in snajp_hjalp.KB_ARTICLES:
        yield str(artikel.get("title") or "")
        yield str(artikel.get("content") or "")


def _stodet() -> None:
    if str(STODET) not in sys.path:
        sys.path.insert(0, str(STODET))


def kallornas_texter() -> Iterator[str]:
    yield from granssnittets_texter()
    yield from funktionsgrafens_texter()
    yield from hjalpartiklarnas_texter()


def vokabular(texter: Iterable[str]) -> list[str]:
    """Orden i texterna, i gemener och sorterade, utan det som ser ut som ett namn."""
    _stodet()
    from app.ka.underlag import _namnlikt

    gemen: set[str] = set()  # står någon gång med gemen, eller först i en mening
    versal: set[str] = set()  # står bara med versal mitt i en mening: ett möjligt egennamn
    for text in texter:
        text = unicodedata.normalize("NFKC", text)
        for m in _ORD.finditer(text):
            ord_ = m.group()
            if len(ord_) < 2 or not _latinskt(ord_):
                continue
            lag = ord_.lower()
            fore = text[:m.start()].rstrip(" \t ")
            meningsstart = not fore or (fore[-1] in _MENINGSSLUT and not _FORKORTNING_MED_PUNKT.search(fore))
            if ord_ == lag or meningsstart or _FORKORTNING.match(ord_):
                gemen.add(lag)
            else:
                versal.add(lag)
    return sorted(o for o in gemen if not _namnlikt(o))


def bygg() -> list[str]:
    return vokabular(kallornas_texter())


_HUVUD = (
    "# Appens vokabulär för den strikta kontrollen (uppgift 3.3). Genererad av\n"
    "# scripts/ka_vokabular.py ur gränssnittets strängar, funktionsgrafen och hjälpartiklarna.\n"
    "# Redigeras aldrig för hand: kör skriptet och committa utfallet.\n"
)


def text(ord_: list[str]) -> str:
    return _HUVUD + "".join(o + "\n" for o in ord_)


def las(fil: Path = FIL) -> list[str]:
    return [r for r in fil.read_text(encoding="utf-8").splitlines() if r and not r.startswith("#")]


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--kontrollera", action="store_true", help="slutkod 1 om filen inte stämmer med källorna")
    args = parser.parse_args(argv)
    ord_ = bygg()
    if args.kontrollera:
        aktuell = las() if FIL.exists() else []
        if aktuell == ord_:
            print(f"vokabulären stämmer ({len(ord_)} ord)")
            return 0
        nya, borta = set(ord_) - set(aktuell), set(aktuell) - set(ord_)
        print(f"vokabulären stämmer inte: {len(nya)} nya ord, {len(borta)} borta. Kör scripts/ka_vokabular.py")
        return 1
    FIL.write_bytes(text(ord_).encode("utf-8"))
    print(f"skrev {FIL.relative_to(ROT).as_posix()} ({len(ord_)} ord)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
