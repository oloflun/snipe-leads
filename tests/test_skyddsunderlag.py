"""Underlaget "Så skyddar vi er data" (docs/SA-SKYDDAR-VI-ER-DATA.md, planen P10 steg 10).

Varje påstående är en punkt under en rubrik, och raden `Belägg:` under den pekar på
filer i repot: `` `fil::testets namn` `` eller `` `fil` ``. Testet fäller:

* ett påstående utan belägg (utom under rubriken Saknas, där det som inte finns står);
* ett belägg som pekar på en fil som inte finns;
* ett belägg med ett testnamn som inte finns i filen (`def namn(` i Python,
  `test("namn"` i ett nodtest, annars texten ordagrant).

Så kan ingen stryka ett test som underlaget lovar en kund utan att underlaget fäller.
"""

from __future__ import annotations

import re
from pathlib import Path

ROT = Path(__file__).resolve().parents[1]
UNDERLAG = ROT / "docs" / "SA-SKYDDAR-VI-ER-DATA.md"

_BELAGG = re.compile(r"^\s*Belägg:\s*(.+)$")
_REF = re.compile(r"`([^`]+)`")


def paståenden(text: str) -> list[tuple[str, str, list[str]]]:
    """(rubrik, påståendets första rad, beläggen) för varje punkt under en ##-rubrik."""
    ut: list[tuple[str, str, list[str]]] = []
    rubrik = ""
    aktuell: tuple[str, str, list[str]] | None = None
    for rad in text.splitlines():
        if rad.startswith("## "):
            rubrik = rad[3:].strip()
            aktuell = None
            continue
        if not rubrik:
            continue
        if rad.startswith("- "):
            aktuell = (rubrik, rad[2:].strip(), [])
            ut.append(aktuell)
            continue
        traff = _BELAGG.match(rad)
        if traff and aktuell is not None:
            aktuell[2].extend(_REF.findall(traff.group(1)))
    return ut


def fel_i_belagg(ref: str, rot: Path = ROT) -> str | None:
    """None när belägget håller, annars vad som är fel."""
    fil, _, namn = ref.partition("::")
    vag = rot / fil
    if not vag.is_file():
        return f"{fil} finns inte"
    if not namn:
        return None
    kalla = vag.read_text(encoding="utf-8")
    if vag.suffix == ".py":
        hittad = re.search(rf"^\s*(async\s+)?def {re.escape(namn)}\(", kalla, re.MULTILINE)
    elif vag.suffix in {".ts", ".tsx", ".mjs"}:
        hittad = re.search(rf"\btest\(\s*[\"']{re.escape(namn)}[\"']", kalla)
    else:
        hittad = namn in kalla
    return None if hittad else f"{fil} har inget test {namn!r}"


def _text() -> str:
    return UNDERLAG.read_text(encoding="utf-8")


def test_underlaget_har_pastaenden_och_en_rubrik_for_det_som_saknas():
    text = _text()
    punkter = paståenden(text)
    assert len([p for p in punkter if p[0] != "Saknas"]) >= 20
    assert "## Saknas" in text
    saknas = [p for p in punkter if p[0] == "Saknas"]
    for ord_ in ("Säkerhetskopian", "biträdesavtalet", "029"):
        assert any(ord_ in p[1] for p in saknas), f"Saknas nämner inte {ord_}"


def test_varje_pastaende_har_ett_belagg():
    utan = [f"{r}: {p}" for r, p, belagg in paståenden(_text()) if r != "Saknas" and not belagg]
    assert not utan, f"Påståenden utan belägg: {utan}"


def test_varje_belagg_pekar_pa_nagot_som_finns():
    fel = []
    for rubrik, pastaende, belagg in paståenden(_text()):
        for ref in belagg:
            orsak = fel_i_belagg(ref)
            if orsak:
                fel.append(f"{rubrik} / {pastaende[:50]}: {orsak}")
    assert not fel, "Belägg som inte håller:\n" + "\n".join(fel)


def test_kontrollen_faller_det_den_ska(tmp_path):
    (tmp_path / "a.py").write_text("async def test_finns():\n    pass\n", encoding="utf-8")
    (tmp_path / "b.test.ts").write_text('test("ett namn", () => {});\n', encoding="utf-8")
    assert fel_i_belagg("a.py::test_finns", tmp_path) is None
    assert fel_i_belagg("a.py::test_saknas", tmp_path)
    assert fel_i_belagg("b.test.ts::ett namn", tmp_path) is None
    assert fel_i_belagg("b.test.ts::ett annat namn", tmp_path)
    assert fel_i_belagg("c.py", tmp_path)
    punkter = paståenden(
        "# T\n\n## Del\n\n- Ett påstående.\n  Belägg: `a.py::test_finns`; `b.test.ts`\n"
        "- Utan belägg.\n\n## Saknas\n\n- Något.\n"
    )
    assert punkter == [
        ("Del", "Ett påstående.", ["a.py::test_finns", "b.test.ts"]),
        ("Del", "Utan belägg.", []),
        ("Saknas", "Något.", []),
    ]
