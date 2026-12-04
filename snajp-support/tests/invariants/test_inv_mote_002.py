"""INV-MOTE-002 — ett möte blir bekräftat bara genom leads/moten.py, av koden
eller av en människa (planen 2026-12-04, del E).

Tre lås:
1. Ingen modul utanför lagringen och `app/leads/moten.py` skriver mötet
   (`skapa_mote`, `uppdatera_mote`), så att ingen annan väg kan sätta läget.
2. I moten.py sätts `"bekraftad"` på ett enda ställe, `_bekrafta`, med ett av
   de fyra sätten i migration 179.
3. Beteendet: ett svar med en tid som modellen och koden tolkar olika, eller
   ett utkast som inte skickats, gör inte mötet bekräftat; modellens egen
   säkerhet finns inte ens som fält i det koden läser.
"""

from __future__ import annotations

import ast
import re
from datetime import datetime, timedelta
from pathlib import Path
from zoneinfo import ZoneInfo

import pytest

from app.leads import moten

APP = Path(__file__).resolve().parents[2] / "app"
SKRIVARE = {APP / "leads" / "moten.py"}


def test_ingen_annan_modul_skriver_motet():
    traffar = []
    for fil in APP.rglob("*.py"):
        if fil in SKRIVARE or fil.parent.name == "storage":
            continue
        text = fil.read_text(encoding="utf-8")
        if re.search(r"\.(?:skapa_mote|uppdatera_mote)\s*\(", text):
            traffar.append(str(fil.relative_to(APP)))
    assert not traffar, f"skriver mötet utanför leads/moten.py: {traffar}"


def test_bekraftad_satts_bara_i_bekrafta():
    kalla = (APP / "leads" / "moten.py").read_text(encoding="utf-8")
    trad = ast.parse(kalla)
    # registrera_svar rapporterar läget i sitt utfall efter _bekrafta; det är
    # utfallet, inte en skrivning. Skrivningen med läget finns bara i _bekrafta.
    skrivningar = []
    for funktion in ast.walk(trad):
        if isinstance(funktion, (ast.FunctionDef, ast.AsyncFunctionDef)):
            for nod in ast.walk(funktion):
                if (
                    isinstance(nod, ast.Call) and isinstance(nod.func, ast.Attribute)
                    and nod.func.attr == "uppdatera_mote"
                    and "bekraftad" in ast.unparse(nod)
                ):
                    skrivningar.append(funktion.name)
    assert skrivningar == ["_bekrafta"], skrivningar
    assert set(moten.SATT) == {"exakt_tid", "fonster", "prospektets_inbjudan", "manuell"}


def test_modellens_sakerhet_ar_inget_falt_koden_laser():
    assert "sakerhet" not in moten.MotesUtlasning.model_fields
    assert "confidence" not in moten.MotesUtlasning.model_fields
    with pytest.raises(Exception):
        moten.MotesUtlasning.model_validate({"tider": [], "confidence": 0.99})


@pytest.mark.anyio
async def test_isar_gaende_tolkningar_och_osant_utkast_bekraftar_inte():
    from app.storage.memory import MemoryStorage

    storage = MemoryStorage()
    tenant = "t-inv-mote"
    storage.tenants[tenant] = {"id": tenant, "name": "Prov"}
    prospekt = await storage.create_prospect(tenant, company_name="Låtsas AB", contact_email="info@latsas.se")
    trad = await storage.ensure_outreach_thread(tenant, prospect_id=prospekt["id"])
    trad = await storage.get_outreach_thread(tenant, trad["id"])
    mottaget = datetime(2026, 12, 7, 10, 15, tzinfo=ZoneInfo("Europe/Stockholm"))
    utfall = await moten.registrera_svar(
        storage, tenant, thread=trad, klass="positivt", body="Onsdag kl 14 passar.",
        utlasning=moten.MotesUtlasning(tider=[moten.UtlastTid(uttryck="Onsdag kl 14", start="2026-12-09T15:00")]),
        mottaget=mottaget, meddelande_id=None,
    )
    assert utfall["godkand"] is False and utfall["lage"] == "forhandlas"
    # En godtagen tid är fortfarande bara förhandlad tills bekräftelsen gått ut.
    utfall = await moten.registrera_svar(
        storage, tenant, thread=trad, klass="positivt", body="Onsdag kl 14 passar.",
        utlasning=moten.MotesUtlasning(tider=[moten.UtlastTid(uttryck="Onsdag kl 14", start="2026-12-09T14:00")]),
        mottaget=mottaget + timedelta(minutes=1), meddelande_id=None,
    )
    assert utfall["godkand"] is True and utfall["lage"] == "forhandlas"
    assert all(m["lage"] != "bekraftad" for m in storage.lead_moten)


@pytest.fixture
def anyio_backend():
    return "asyncio"
