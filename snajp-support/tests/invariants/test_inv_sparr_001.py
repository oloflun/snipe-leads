"""INV-SPARR-001: varje regel som stoppar eller håller ett utskick står i
beredskapens register.

Två register i `app/leads/beredskap.py`: `SPARR_KRAV` (regeln beror på kundens
uppgifter, parad med kravet och fältet som åtgärdar den) och `UTAN_KRAV`
(regeln beror uttryckligen inte på kundens uppgifter, med skälet). En regel
utan rad fälls här: annars stoppas kundens utskick av något som varken Kom
igång, Godkänn-knappen eller felraden kan peka på (Buddy 2026-12-04), och P4
vet inte om stoppet ska bli ett plattformsärende.

Testet läser källan med `ast`, så att en regel i en gren som inga tester når
ändå räknas. Det läser tre former (utökat efter granskningen av P1,
2026-12-05, som visade att bara en form fångades och bara två filer lästes):

1. `GuardBeslut(...)`, med åtgärd, regel och orsak som positions- eller
   nyckelordsargument. Går åtgärden, regeln eller orsaken inte att läsa ut
   (en variabel, ett villkor, ett anrop) fälls testet: skriv dem som text.
2. Regeln som skrivs på köposten, `{"send_guard_regel": …}`: en textkonstant
   eller en namngiven konstant i en av källorna. Ett annat uttryck får bara
   stå där om det är ett av de uppräknade genomsläppen nedan, som alla bär en
   regel ur punkt 1 eller 3.
3. Reglerna i testläget (`app/testlage.py`) och kalenderinbjudan
   (`app/kalender/utskick.py`), som når köposten genom ett genomsläpp.

Planterade varianter visar att kontrollen fäller.
"""

from __future__ import annotations

import ast
from pathlib import Path

import pytest

from app.leads import beredskap

APP = Path(__file__).resolve().parents[2] / "app"
KALLOR = (
    APP / "leads" / "send_guard.py",
    APP / "leads" / "scheduler.py",
    APP / "leads" / "motesautomatik.py",
    APP / "testlage.py",
    APP / "kalender" / "utskick.py",
)
BLOCKERANDE = {"BLOCKERA", "SG_BLOCKERA"}
#: Varje åtgärd ett GuardBeslut kan ha. Något annat i åtgärdens plats går inte
#: att läsa ut och fäller testet.
ATGARDER = BLOCKERANDE | {"GRANSKA", "SG_GRANSKA", "KOLA_OM", "SG_KOLA_OM", "SKICKA", "SG_SKICKA"}
SLAPPER = {"SKICKA", "SG_SKICKA"}
FALT = ("atgard", "regel", "skal", "orsak")

#: Uttryck som får stå som `send_guard_regel` utan att vara en konstant, och
#: varifrån regeln då kommer. Ett nytt genomsläpp ska peka på en källa som
#: testet läser.
GENOMSLAPP = {
    "guard.regel": "GuardBeslut ur de sex spärrarna (punkt 1)",
    "sparr.regel": "GuardBeslut ur avsändarens spärr (punkt 1)",
    "kalenderinbjudan.regel": "kalender/utskick.py (punkt 3)",
    "regel": "testlage.halls_vid_sandning (punkt 3)",
}


def _namn(nod: ast.AST) -> str | None:
    if isinstance(nod, ast.Name):
        return nod.id
    if isinstance(nod, ast.Attribute):
        return nod.attr
    return None


def _strangar(nod: ast.AST, vad: str) -> list[str | None]:
    """Textkonstanten (eller None), eller båda grenarna i ett villkorsuttryck."""
    if isinstance(nod, ast.Constant) and (nod.value is None or isinstance(nod.value, str)):
        return [nod.value]
    if isinstance(nod, ast.IfExp):
        return _strangar(nod.body, vad) + _strangar(nod.orelse, vad)
    raise AssertionError(f"Spärrens {vad} på rad {getattr(nod, 'lineno', '?')} går inte att läsa ut: skriv den som text.")


def beslut(kalla: str) -> list[tuple[str, str | None, str | None]]:
    """(åtgärd, regel, orsak) för varje GuardBeslut i källan."""
    ut: list[tuple[str, str | None, str | None]] = []
    for nod in ast.walk(ast.parse(kalla)):
        if not (isinstance(nod, ast.Call) and _namn(nod.func) == "GuardBeslut"):
            continue
        assert not any(isinstance(a, ast.Starred) for a in nod.args) and all(kw.arg for kw in nod.keywords), (
            f"GuardBeslut på rad {nod.lineno} byggs med * eller **: argumenten går inte att läsa ut."
        )
        arg: dict[str, ast.AST] = dict(zip(FALT, nod.args))
        arg.update({kw.arg: kw.value for kw in nod.keywords})
        assert "atgard" in arg and "regel" in arg, f"GuardBeslut på rad {nod.lineno} saknar åtgärd eller regel"
        atgard = _namn(arg["atgard"])
        assert atgard in ATGARDER, (
            f"Åtgärden i GuardBeslut på rad {nod.lineno} går inte att läsa ut: skriv den som en av {sorted(ATGARDER)}."
        )
        orsaker = _strangar(arg["orsak"], "orsak") if "orsak" in arg else [None]
        for regel in _strangar(arg["regel"], "regel"):
            assert regel is not None or atgard in SLAPPER, f"GuardBeslut på rad {nod.lineno} stoppar utan regel"
            for orsak in orsaker:
                ut.append((atgard, regel, orsak))
    return ut


def stoppande_par(kalla: str) -> set[tuple[str, str | None]]:
    """(regel, orsak) för varje blockerande GuardBeslut i källan."""
    return {(regel, orsak) for atgard, regel, orsak in beslut(kalla) if atgard in BLOCKERANDE}


def konstanter(kallor: list[str]) -> dict[str, str]:
    """Namngivna textkonstanter på modulnivå i källorna (`FORE_SVARET_REGEL = "…"`)."""
    ut: dict[str, str] = {}
    for kalla in kallor:
        for nod in ast.parse(kalla).body:
            if isinstance(nod, ast.Assign) and isinstance(nod.value, ast.Constant) and isinstance(nod.value.value, str):
                for mal in nod.targets:
                    if isinstance(mal, ast.Name):
                        ut[mal.id] = nod.value.value
    return ut


def statusregler(kalla: str, kanda: dict[str, str]) -> set[str]:
    """Reglerna som skrivs som `send_guard_regel` i källan."""
    ut: set[str] = set()
    for nod in ast.walk(ast.parse(kalla)):
        if not isinstance(nod, ast.Dict):
            continue
        for nyckel, varde in zip(nod.keys, nod.values):
            if not (isinstance(nyckel, ast.Constant) and nyckel.value == "send_guard_regel"):
                continue
            if isinstance(varde, ast.Constant) and isinstance(varde.value, str):
                ut.add(varde.value)
            elif isinstance(varde, ast.Name) and varde.id in kanda:
                ut.add(kanda[varde.id])
            elif ast.unparse(varde) in GENOMSLAPP:
                continue
            else:
                raise AssertionError(
                    f"send_guard_regel på rad {varde.lineno} är `{ast.unparse(varde)}`: regeln går inte att läsa ut. "
                    "Skriv den som text eller en namngiven konstant, eller lägg uttrycket i GENOMSLAPP med källan."
                )
    return ut


def reglerna_i_testlaget(kalla: str) -> set[str]:
    return {varde for namn, varde in konstanter([kalla]).items() if namn.startswith("REGEL")}


def kalenderns_regler(kalla: str) -> set[str]:
    """Reglerna en inbjudan kan stoppas av: nycklarna i `SKAL`, det `_sparrar`
    och `sparrande_regel` lämnar och första argumentet till `_nej`."""
    ut: set[str] = set()
    trad = ast.parse(kalla)
    for nod in trad.body:
        mal = nod.targets[0] if isinstance(nod, ast.Assign) else getattr(nod, "target", None)
        if isinstance(mal, ast.Name) and mal.id == "SKAL" and isinstance(getattr(nod, "value", None), ast.Dict):
            ut |= {k.value for k in nod.value.keys if isinstance(k, ast.Constant) and isinstance(k.value, str)}
        if isinstance(nod, (ast.FunctionDef, ast.AsyncFunctionDef)) and nod.name in ("_sparrar", "sparrande_regel"):
            for inre in ast.walk(nod):
                if isinstance(inre, ast.Return) and inre.value is not None:
                    ut |= {s.value for s in ast.walk(inre.value) if isinstance(s, ast.Constant) and isinstance(s.value, str)}
    for nod in ast.walk(trad):
        if isinstance(nod, ast.Call) and _namn(nod.func) == "_nej" and nod.args:
            # `_nej(regel)` med regeln ur `_sparrar` är redan räknad ovan.
            if not (isinstance(nod.args[0], ast.Name) and nod.args[0].id == "regel"):
                ut |= {r for r in _strangar(nod.args[0], "regel") if r}
    return ut


def _kallor() -> dict[str, str]:
    return {f.name: f.read_text(encoding="utf-8") for f in KALLOR}


def _alla_par() -> set[tuple[str, str | None]]:
    return set().union(*(stoppande_par(k) for k in _kallor().values()))


def alla_regler() -> set[str]:
    """Varje regelnamn som kan hamna på en köpost."""
    kallor = _kallor()
    kanda = konstanter(list(kallor.values()))
    ut = {regel for k in kallor.values() for atgard, regel, _ in beslut(k) if atgard not in SLAPPER and regel}
    for kalla in kallor.values():
        ut |= statusregler(kalla, kanda)
    return ut | reglerna_i_testlaget(kallor["testlage.py"]) | kalenderns_regler(kallor["utskick.py"])


def oparade(par: set[tuple[str, str | None]]) -> set[tuple[str, str | None]]:
    kanda = {(k.regel, k.orsak) for k in beredskap.SPARR_KRAV} | set(beredskap.UTAN_KRAV)
    return par - kanda


def oregistrerade(regler: set[str]) -> set[str]:
    return regler - {k.regel for k in beredskap.SPARR_KRAV} - {regel for regel, _ in beredskap.UTAN_KRAV}


def test_varje_stoppande_sparr_har_ett_par():
    saknas = oparade(_alla_par())
    assert not saknas, (
        f"Stoppande spärrar utan par i beredskap.SPARR_KRAV eller UTAN_KRAV: {sorted(saknas, key=str)}. "
        "Beror spärren på kundens uppgifter: lägg ett Sparrkrav med kravet och fältet. Annars: lägg den i "
        "UTAN_KRAV med skälet."
    )


def test_varje_regel_pa_en_kopost_star_i_ett_register():
    saknas = oregistrerade(alla_regler())
    assert not saknas, (
        f"Regler som kan skrivas på en köpost men inte står i SPARR_KRAV eller UTAN_KRAV: {sorted(saknas)}. "
        "Beror regeln på kundens uppgifter: lägg ett Sparrkrav. Annars: lägg den i UTAN_KRAV med skälet."
    )


def test_varje_par_i_registret_finns_i_koden():
    par, regler = _alla_par(), alla_regler()

    def finns(regel: str, orsak: str | None) -> bool:
        return (regel, orsak) in par or (orsak is None and regel in regler)

    doda = [k for k in beredskap.SPARR_KRAV if not finns(k.regel, k.orsak)]
    assert not doda, f"SPARR_KRAV pekar på spärrar som inte finns i koden: {doda}"
    doda_utan = [n for n in beredskap.UTAN_KRAV if not finns(*n)]
    assert not doda_utan, f"UTAN_KRAV pekar på spärrar som inte finns i koden: {doda_utan}"


def test_ingen_regel_star_i_bada_registren():
    dubbla = {(k.regel, k.orsak) for k in beredskap.SPARR_KRAV} & set(beredskap.UTAN_KRAV)
    assert not dubbla, f"Samma spärr står som både kundens krav och inte kundens: {sorted(dubbla, key=str)}"


def test_varje_krav_i_registret_finns_bland_kraven():
    for k in beredskap.SPARR_KRAV:
        assert k.krav in beredskap.KRAV, f"{k} pekar på ett krav som inte finns i beredskap.KRAV"
        if k.falt is not None:
            assert beredskap.KRAV[k.krav].falt == k.falt, f"{k}: fältet skiljer sig från kravets"


def test_regel_1_och_2_bar_sin_orsak():
    """Regel 1 och 2 kan stoppa av flera skäl: varje stopp bär sin orsak."""
    for regel, orsak in _alla_par():
        if regel in ("1_avsandaridentifikation", "2_avregistrering", "avsandare"):
            assert orsak, f"{regel} stoppar utan orsak: kravet går inte att peka ut"


def test_en_planterad_sparr_utan_par_falls():
    planterad = 'GuardBeslut(BLOCKERA, "9_ny_sparr", "Något saknas.", orsak="nytt_falt")\n'
    assert oparade(stoppande_par(planterad)) == {("9_ny_sparr", "nytt_falt")}
    villkor = 'GuardBeslut(SG_BLOCKERA, "a" if x else "exempelbolag", "skäl")\n'
    assert oparade(stoppande_par(villkor)) == {("a", None)}
    # En spärr som bara köar om eller granskar är inget stoppande par, men regeln räknas.
    assert stoppande_par('GuardBeslut(KOLA_OM, "5_volymtak", "vänta")\n') == set()
    assert beslut('GuardBeslut(KOLA_OM, "ny_koregel", "vänta")\n') == [("KOLA_OM", "ny_koregel", None)]


def test_nyckelordsformen_fangas():
    """Granskningen 2026-12-05: `GuardBeslut(atgard=BLOCKERA, regel=…)` gav tom mängd."""
    med_nyckelord = 'GuardBeslut(atgard=BLOCKERA, regel="9_ny", skal="Något saknas.", orsak="nytt_falt")\n'
    assert oparade(stoppande_par(med_nyckelord)) == {("9_ny", "nytt_falt")}
    blandat = 'GuardBeslut(SG_BLOCKERA, regel="9_ny", skal="s")\n'
    assert oparade(stoppande_par(blandat)) == {("9_ny", None)}
    orsak_i_position = 'GuardBeslut(BLOCKERA, "9_ny", "s", "nytt_falt")\n'
    assert stoppande_par(orsak_i_position) == {("9_ny", "nytt_falt")}


@pytest.mark.parametrize(
    "kalla",
    [
        'GuardBeslut(atgard, "9_ny", "s")\n',                       # en variabel som åtgärd
        'GuardBeslut(BLOCKERA if x else SKICKA, "9_ny", "s")\n',     # ett villkor som åtgärd
        'GuardBeslut(valj_atgard(), "9_ny", "s")\n',                 # ett anrop som åtgärd
        'GuardBeslut(BLOCKERA, regelnamn, "s")\n',                   # en variabel som regel
        'GuardBeslut(BLOCKERA, "9_ny", "s", orsak=orsaken)\n',       # en variabel som orsak
        'GuardBeslut(*delar)\n',
        'GuardBeslut(**delar)\n',
        'GuardBeslut(BLOCKERA, None, "s")\n',                        # stopp utan regel
    ],
)
def test_ett_beslut_som_inte_gar_att_lasa_ut_falls(kalla):
    with pytest.raises(AssertionError):
        beslut(kalla)


def test_ett_stopp_skrivet_direkt_pa_koposten_fangas():
    """Granskningen 2026-12-05: `satt_status(status="blocked", gate_checks={"send_guard_regel": …})`
    gick förbi, och "leverans" stod i inget register."""
    direkt = 'await satt_status(status="blocked", gate_checks={"send_guard_regel": "9_ny_direkt", "x": 1})\n'
    assert oregistrerade(statusregler(direkt, {})) == {"9_ny_direkt"}
    med_konstant = 'NY_REGEL = "9_ny_konstant"\nf(gate_checks={"send_guard_regel": NY_REGEL})\n'
    assert statusregler(med_konstant, konstanter([med_konstant])) == {"9_ny_konstant"}
    assert statusregler('f({"send_guard_regel": guard.regel})\n', {}) == set()
    for olaslig in ('f({"send_guard_regel": hamta()})\n', 'f({"send_guard_regel": okand})\n',
                    'f({"send_guard_regel": annan.regel})\n'):
        with pytest.raises(AssertionError):
            statusregler(olaslig, {})
    assert "leverans" in alla_regler() and not oregistrerade({"leverans"})


def test_testlagets_och_kalenderns_regler_lases():
    regler = alla_regler()
    assert {"testlage", "testlage_fore_lyft"} <= regler
    assert {"spegel", "ingen_mottagare", "kalender_fel", "sparr_okand"} <= regler
    assert kalenderns_regler('SKAL = {"ny_kalenderregel": ("a", "b")}\n') == {"ny_kalenderregel"}
    assert kalenderns_regler('def f():\n    return _nej("ny_nej", x=1)\n') == {"ny_nej"}
