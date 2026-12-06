"""Rolltabellen (planen P11): fyra roller, en handling per rad, och samma
tabell i backenden (app/roller.py) som i webben (lib/auth/roller.ts)."""

from __future__ import annotations

import json
import re
from pathlib import Path

from app import roller

ROT = Path(__file__).resolve().parents[2]


def test_tabellen_foljer_planen_rad_for_rad():
    ja = {
        "betalning": {"agare"},
        "team": {"agare", "admin"},
        "mejl": {"agare", "admin"},
        "foretag": {"agare", "admin"},
        "produkter": {"agare", "admin"},
        "kora_iris": {"agare", "admin"},
        "arbeta": {"agare", "admin", "saljare"},
        "ansvarig": {"agare", "admin"},
    }
    assert set(roller.HANDLINGAR) == set(ja)
    for handling, roller_som_far in ja.items():
        for roll in roller.ROLLER:
            assert roller.far(roll, handling) is (roll in roller_som_far), (roll, handling)


def test_saljaren_kor_iris_bara_med_ratten():
    assert roller.far("saljare", "kora_iris") is False
    assert roller.far("saljare", "kora_iris", kor_iris=True) is True
    # Rätten gäller bara säljaren: en läsare kör aldrig, vad som än står i insynen.
    assert roller.far("lasare", "kora_iris", kor_iris=True) is False


def test_lagrade_varden_blir_roller_och_okant_ar_lasare():
    assert roller.roll_ur("owner") == "agare"
    assert roller.roll_ur("admin") == "admin"
    assert roller.roll_ur("member") == "admin"
    assert roller.roll_ur("saljare") == "saljare"
    assert roller.roll_ur("viewer") == "lasare"
    for okant in (None, "", "root", "OWNER "):
        assert roller.roll_ur(okant) == "lasare", okant
    assert roller.far("agare", "finns_inte") is False


def test_webbens_tabell_ar_samma_som_backendens():
    text = (ROT / "lib" / "auth" / "roller.ts").read_text(encoding="utf-8")
    block = re.search(r"// <rolltabell>\s*export const ROLLTABELL = (\{.*?\}) as const;\s*// </rolltabell>", text, re.S)
    assert block, "lib/auth/roller.ts saknar blocket mellan markörerna"
    webben = json.loads(block.group(1))
    assert webben == {"roller": list(roller.ROLLER), "lagrat": roller.LAGRAT, "tabell": {h: sorted(r) for h, r in roller.TABELL.items()}}


def test_det_som_startar_utkastkedjan_ar_kora_iris_inte_arbeta():
    """Granskningen av samlingsgrenen, S2: en väg som lägger ett utkastjobb
    (kostar modellanrop) kräver körrätt, som `processa-om`. Fångaren
    `arbeta` gäller säljarens eget arbete: godkänna, ringa, svara."""
    for metod, sokvag in (
        ("POST", "/api/leads/prospects/processa-om"),
        ("POST", "/api/leads/prospects/{prospect_id}/gor-till-lead"),
        ("POST", "/api/leads/prospects/{id}/gor-till-lead"),
        ("POST", "/api/leads/outreach/draft"),
        ("POST", "/api/leads/korningar/{job_id}/utkast/skriv"),
        ("POST", "/api/leads/listor/{list_id}/utkast"),
    ):
        assert roller.skrivhandling(metod, sokvag) == "kora_iris", sokvag
    # Säljarens eget arbete står kvar under arbeta.
    for metod, sokvag in (
        ("POST", "/api/leads/queue/{item_id}/approve"),
        ("POST", "/api/leads/konversationer/{thread_id}/utkast/generera"),
        ("POST", "/api/leads/listor/{list_id}/items/{item_id}/koa"),
    ):
        assert roller.skrivhandling(metod, sokvag) == "arbeta", sokvag
