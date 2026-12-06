"""INV-SEC-020: rollerna gäller varje skrivväg, och ett jobb som en begäran
startar bär inte begärans filter (planen P11 steg 4).

1. Varje skrivväg (POST, PUT, PATCH, DELETE) som tar `require_tenant` eller
   `require_crm_nyckel` (CRM-API:t, granskningen M1; app/vagregister.py) hör till
   en handling i rolltabellen genom `roller.SKRIVHANDLINGAR`. En ny väg utan
   handling når bara ägare och admin (`api/deps.py:_prova_skrivratt`), men
   testet kräver att den klassas, så att säljarens rätt är ett beslut och inte
   en följd av en glömska.
2. Varje `create_task` i app/ säger vilket omfång jobbet har: `omfang.bakgrund(...)`
   (motorns arbete, hela kunden: en säljares körning hade annars sett bara
   säljarens leads, och dubblettskyddet hade släppt igenom en kollegas bolag)
   eller `omfang.med_omfang(...)` (arbete på begärans data, med begärans roll
   och insyn: granskningen RM1, kampanjens utskick som jobb). Annars står
   filen i `omfang.BAKGRUND_REGISTER` med skäl.
"""

from __future__ import annotations

import ast
from pathlib import Path

from app import omfang, roller
from app.main import app
from app.vagregister import alla_vagar, kundvagar

APP = Path(__file__).resolve().parents[2] / "app"


def test_varje_skrivvag_har_en_handling():
    skriv = [v for v in kundvagar(app) if v.metod != "GET"]
    assert len(skriv) > 150
    # CRM-API:t räknas mekaniskt: varje väg under /api/crm/v1 finns i registret.
    crm = {(v.metod, v.sokvag) for v in skriv if v.sokvag.startswith("/api/crm/v1/")}
    alla_crm = {(v.metod, v.sokvag) for v in alla_vagar(app) if v.sokvag.startswith("/api/crm/v1/") and v.metod != "GET"}
    assert len(crm) > 40 and crm == alla_crm, sorted(alla_crm - crm)
    # Mejlvägarnas egen grind (require_mejlratt) räknas också (granskningen av samlat, småsak 4).
    mejl = {(v.metod, v.sokvag) for v in skriv}
    assert {("PUT", "/api/mejl/val"), ("PUT", "/api/mejl/avsandare/{avsandare_id}")} <= mejl
    for v in skriv:
        if v.sokvag.startswith(("/api/mejl", "/api/sending-domain")):
            assert roller.skrivhandling(v.metod, v.sokvag) == "mejl", (v.metod, v.sokvag)
    utan = [(v.metod, v.sokvag) for v in skriv if roller.skrivhandling(v.metod, v.sokvag) is None]
    assert not utan, f"Skrivvägar utan handling i roller.SKRIVHANDLINGAR: {utan}"
    for v in skriv:
        assert roller.skrivhandling(v.metod, v.sokvag) in roller.HANDLINGAR


def test_varje_bakgrundsjobb_gar_genom_bakgrund():
    glomda = []
    for fil in sorted(APP.rglob("*.py")):
        rel = "app/" + fil.relative_to(APP).as_posix()
        if rel in omfang.BAKGRUND_REGISTER:
            continue
        trad = ast.parse(fil.read_text(encoding="utf-8"))
        for n in ast.walk(trad):
            if not (isinstance(n, ast.Call) and isinstance(n.func, ast.Attribute)
                    and n.func.attr in ("create_task", "ensure_future")):
                continue
            forsta = n.args[0] if n.args else None
            if not (isinstance(forsta, ast.Call)
                    and ast.unparse(forsta.func) in ("omfang.bakgrund", "bakgrund", "omfang.med_omfang")):
                glomda.append(f"{rel}:{n.lineno}")
    assert not glomda, (
        f"Jobb utan omfång: {glomda}. Skriv asyncio.create_task(omfang.bakgrund(jobb(...))) för motorns "
        "arbete eller omfang.med_omfang(jobb(...)) för arbete på begärans data, eller lägg filen i "
        "omfang.BAKGRUND_REGISTER med skälet."
    )


def test_registret_har_bara_levande_filer():
    for rel, skal in omfang.BAKGRUND_REGISTER.items():
        fil = APP.parent / rel
        assert fil.exists(), rel
        assert "create_task(" in fil.read_text(encoding="utf-8"), f"{rel} startar inga jobb: stryk raden"
        assert len(skal) > 15
